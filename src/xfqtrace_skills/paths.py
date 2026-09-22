from __future__ import annotations

import json
import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "xfq"
DATA_APP_NAME = "xfqtrace"
CONFIG_FILE = "config.json"
INSTALL_ROOT_KEY = "install_root"
VERSION_FILENAME = "version"
LEGACY_ACTIVE_VERSION_KEY = "active_version"
LEGACY_ACTIVE_ROOT_KEY = "active_root"

_data_root_override: Path | None = None


class XfqError(RuntimeError):
    pass


def home() -> Path:
    return Path.home()


def _windows_local_appdata() -> Path:
    if value := os.environ.get("LOCALAPPDATA"):
        return Path(value).expanduser()
    return home() / "AppData" / "Local"


def set_data_root_override(path: Path | None) -> None:
    """Process-local data root. Used by `xfq install --dir` before config is persisted."""
    global _data_root_override
    if path is None:
        _data_root_override = None
        return
    _data_root_override = path.expanduser().resolve()


def data_root() -> Path:
    if _data_root_override is not None:
        return _data_root_override
    if value := os.environ.get("XFQTRACE_HOME"):
        return Path(value).expanduser().resolve()
    cfg = read_config()
    if value := cfg.get(INSTALL_ROOT_KEY):
        return Path(str(value)).expanduser().resolve()
    if platform.system().lower() == "windows":
        return _windows_local_appdata() / DATA_APP_NAME
    if value := os.environ.get("XDG_DATA_HOME"):
        return Path(value).expanduser() / DATA_APP_NAME
    return home() / ".local" / "share" / DATA_APP_NAME


def config_dir() -> Path:
    if value := os.environ.get("XFQ_CONFIG_HOME"):
        return Path(value).expanduser().resolve()
    if platform.system().lower() == "windows":
        return _windows_local_appdata() / APP_NAME
    if value := os.environ.get("XDG_CONFIG_HOME"):
        return Path(value).expanduser() / APP_NAME
    return home() / ".config" / APP_NAME


def versions_dir() -> Path:
    return data_root() / "versions"


def current_link() -> Path:
    return data_root() / "current"


def version_file() -> Path:
    return data_root() / VERSION_FILENAME


def config_path() -> Path:
    return config_dir() / CONFIG_FILE


def ensure_base_dirs() -> None:
    versions_dir().mkdir(parents=True, exist_ok=True)
    config_dir().mkdir(parents=True, exist_ok=True)


def read_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise XfqError(f"invalid config.json: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise XfqError(f"invalid config.json: {path}: expected a JSON object")
    return data


def write_config(config: dict) -> None:
    config_dir().mkdir(parents=True, exist_ok=True)
    config_path().write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def set_install_root(path: Path) -> Path:
    root = path.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    cfg = read_config()
    cfg[INSTALL_ROOT_KEY] = str(root)
    write_config(cfg)
    return root


def begin_install_root(path: Path) -> Path:
    """Use `path` as data_root for this process. Does not persist.

    `XFQTRACE_HOME` wins when it is already set; a different `--dir` is an error.
    """
    root = path.expanduser().resolve()
    env = os.environ.get("XFQTRACE_HOME")
    if env:
        env_root = Path(env).expanduser().resolve()
        if env_root != root:
            raise XfqError(
                f"--dir {root} 与 XFQTRACE_HOME={env_root} 冲突；"
                "先 unset XFQTRACE_HOME，或把 --dir 设成同一路径"
            )
        return env_root
    root.mkdir(parents=True, exist_ok=True)
    set_data_root_override(root)
    return root


def persist_install_root(path: Path) -> Path:
    if os.environ.get("XFQTRACE_HOME"):
        return Path(os.environ["XFQTRACE_HOME"]).expanduser().resolve()
    return set_install_root(path)


def end_install_root_override() -> None:
    set_data_root_override(None)


def read_global_version() -> str | None:
    path = version_file()
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return text or None


def _scrub_legacy_active_keys() -> None:
    cfg = read_config()
    changed = False
    for key in (LEGACY_ACTIVE_VERSION_KEY, LEGACY_ACTIVE_ROOT_KEY):
        if key in cfg:
            del cfg[key]
            changed = True
    if changed:
        write_config(cfg)


def _refresh_current_link(version: str) -> None:
    target = (versions_dir() / version).resolve()
    link = current_link()
    if link.exists() or link.is_symlink():
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.is_dir():
            shutil.rmtree(link)
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        # Version file is authoritative; the link is a convenience cache.
        pass


def write_global_version(version: str) -> None:
    name = version.strip()
    if not name:
        raise XfqError("version name is empty")
    ensure_base_dirs()
    version_file().write_text(name + "\n", encoding="utf-8")
    _refresh_current_link(name)
    _scrub_legacy_active_keys()


def clear_global_version() -> None:
    path = version_file()
    if path.is_file():
        path.unlink()
    link = current_link()
    if link.is_symlink() or link.is_file():
        link.unlink()
    elif link.is_dir() and not link.is_symlink():
        shutil.rmtree(link)
    _scrub_legacy_active_keys()


def _version_from_resolved_path(path: Path) -> str | None:
    try:
        rel = path.resolve().relative_to(versions_dir().resolve())
    except (OSError, ValueError):
        return None
    if not rel.parts:
        return None
    name = rel.parts[0]
    if (versions_dir() / name).is_dir():
        return name
    return None


def migrate_legacy_version() -> str | None:
    """One-time import of old current symlink / config.json absolute paths."""
    if read_global_version():
        return read_global_version()
    cfg = read_config()
    ver = str(cfg.get(LEGACY_ACTIVE_VERSION_KEY) or "").strip()
    if ver and (versions_dir() / ver).is_dir():
        write_global_version(ver)
        return ver
    link = current_link()
    if link.exists() or link.is_symlink():
        try:
            name = _version_from_resolved_path(link)
        except OSError:
            name = None
        if name:
            write_global_version(name)
            return name
    root = cfg.get(LEGACY_ACTIVE_ROOT_KEY)
    if root:
        name = _version_from_resolved_path(Path(str(root)).expanduser())
        if name:
            write_global_version(name)
            return name
    return None


def selected_version() -> tuple[str | None, str]:
    """Return (version_name, source) where source is env|global|legacy|none."""
    env = os.environ.get("XFQ_VERSION", "").strip()
    if env:
        return env, "env"
    ver = read_global_version()
    if ver:
        return ver, "global"
    migrated = migrate_legacy_version()
    if migrated:
        return migrated, "legacy"
    return None, "none"


def active_root() -> Path | None:
    ver, _source = selected_version()
    if ver:
        return versions_dir() / ver
    cfg = read_config()
    if value := cfg.get(LEGACY_ACTIVE_ROOT_KEY):
        p = Path(str(value)).expanduser()
        if p.is_dir() and (p / "manifest.json").exists():
            return p
    return None


def set_global_version(version: str) -> Path:
    name = version.strip()
    root = versions_dir() / name
    if not root.is_dir():
        raise XfqError(f"bundle version not installed: {name}")
    write_global_version(name)
    return root


def set_active_bundle(version: str, path: Path) -> None:
    """Back-compat wrapper. The path argument is ignored; version name is stored."""
    del path
    set_global_version(version)


@dataclass(frozen=True)
class SkillTarget:
    name: str
    path: Path


def skill_targets() -> dict[str, SkillTarget]:
    return {
        "claude": SkillTarget("claude", home() / ".claude" / "skills"),
        "codex": SkillTarget("codex", home() / ".codex" / "skills"),
    }
