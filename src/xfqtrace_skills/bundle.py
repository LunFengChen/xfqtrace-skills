from __future__ import annotations

import getpass
import json
import platform
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyzipper

from .paths import (
    XfqError,
    active_root,
    clear_global_version,
    ensure_base_dirs,
    selected_version,
    set_global_version,
    versions_dir,
)


@dataclass(frozen=True)
class Bundle:
    root: Path
    manifest: dict[str, Any]

    @property
    def version(self) -> str:
        return str(self.manifest.get("bundle_version") or "")

    @property
    def entry(self) -> Path:
        return self.root / str(self.manifest.get("entry", "全自动化trace.py"))

    @property
    def examples_dir(self) -> Path:
        return self.root / "examples"

    @property
    def helpers_dir(self) -> Path:
        return self.root / "helpers"

    @property
    def scripts_dir(self) -> Path:
        # Backward-compatible name for old callers; new kits use helpers/.
        return self.helpers_dir

    @property
    def bin_dir(self) -> Path:
        return self.root / "bin"

    @property
    def lz4_path(self) -> Path | None:
        if platform.system().lower() == "windows":
            return _first_existing([self.bin_dir / "lz4.exe", self.bin_dir / "lz4"])
        return _first_existing([self.bin_dir / "lz4", self.bin_dir / "lz4.exe"])

    @property
    def pidcat_path(self) -> Path | None:
        if platform.system().lower() == "windows":
            return _first_existing([self.bin_dir / "pidcat.exe", self.bin_dir / "pidcat"])
        return _first_existing([self.bin_dir / "pidcat", self.bin_dir / "pidcat.exe"])

    @property
    def xfvmahide_kpm(self) -> Path:
        return self.bin_dir / "xfvmahide.kpm"

    @property
    def xfqtrace_hide_kpm(self) -> Path:
        return self.bin_dir / "xfqtrace-hide.kpm"

    @property
    def xfinjectd_path(self) -> Path:
        return self.bin_dir / "xfinjectd"

    @property
    def seven_zip_path(self) -> Path | None:
        if platform.system().lower() == "windows":
            return _first_existing([self.bin_dir / "7z.exe", self.bin_dir / "7z"])
        return _first_existing([self.bin_dir / "7z", self.bin_dir / "7z.exe"])

    @property
    def default_test(self) -> str:
        return str(self.manifest.get("default_test", "com.shopee.vn"))


def _first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def default_sample_entry(bundle: Bundle) -> Path | None:
    root = bundle.examples_dir / bundle.default_test
    return _first_existing([
        root / "recipe.json",
        root / "半自动化trace.js",
        root / "半自动化trace_3.71.31.js",
        root / "半自动化trace_3.66.26.js",
    ])


def load_manifest(root: Path) -> dict[str, Any]:
    path = root / "manifest.json"
    if not path.exists():
        raise XfqError(f"manifest.json not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise XfqError(f"invalid manifest.json: {exc}") from exc


def load_active_bundle() -> Bundle:
    root = active_root()
    if not root:
        raise XfqError("尚未初始化 xfqtrace-kit，请先运行: xfq install <xfqtrace-kit.zip>")
    ver, source = selected_version()
    if ver and not root.is_dir():
        raise XfqError(f"bundle version not installed: {ver} (set by {source})")
    return validate_bundle_root(root)


def validate_bundle_root(root: Path, *, require_default_sample: bool = False) -> Bundle:
    manifest = load_manifest(root)
    version = str(manifest.get("bundle_version") or "").strip()
    if not version:
        raise XfqError("manifest.bundle_version is required")
    bundle = Bundle(root=root, manifest=manifest)
    required = [
        bundle.bin_dir / "libxfqtrace.so",
        bundle.xfinjectd_path,
        bundle.entry,
    ]
    missing = [str(p.relative_to(root)) for p in required if not p.exists()]
    if require_default_sample and default_sample_entry(bundle) is None:
        missing.append(f"examples/{bundle.default_test}/recipe.json 或 半自动化trace.js")
    if missing:
        raise XfqError("kit 缺少必要文件: " + ", ".join(missing))
    return bundle


def kit_tool_candidates(name: str, bundle: Bundle) -> list[Path]:
    base = Path(name).name
    if platform.system().lower() == "windows":
        ordered = [bundle.bin_dir / f"{base}.exe", bundle.bin_dir / base]
        if base.lower().endswith(".exe"):
            ordered = [bundle.bin_dir / base, bundle.bin_dir / base[:-4]]
        return ordered
    return [bundle.bin_dir / base, bundle.bin_dir / f"{base}.exe"]


def resolve_host_tool(name: str, bundle: Bundle | None = None) -> dict[str, Any]:
    """Resolve a host tool from the active kit bin, then PATH."""
    base = Path(name).name
    if bundle:
        for path in kit_tool_candidates(base, bundle):
            if path.exists():
                return {"name": base, "path": str(path), "source": "kit", "exists": True}
    which = shutil.which(base)
    if which is None and not base.lower().endswith(".exe"):
        which = shutil.which(f"{base}.exe")
    if which:
        return {"name": base, "path": which, "source": "path", "exists": True}
    return {"name": base, "path": None, "source": None, "exists": False}


def bundle_tool_status(bundle: Bundle) -> dict[str, Any]:
    """Return checks for the self-contained host/device tools under kit/bin."""
    lib = bundle.bin_dir / "libxfqtrace.so"
    lz4 = bundle.bin_dir / "lz4"
    lz4_exe = bundle.bin_dir / "lz4.exe"
    pidcat = bundle.bin_dir / "pidcat"
    pidcat_exe = bundle.bin_dir / "pidcat.exe"
    seven_zip = bundle.bin_dir / "7z"
    seven_zip_exe = bundle.bin_dir / "7z.exe"
    legacy_kpm = bundle.xfvmahide_kpm
    hide_kpm = bundle.xfqtrace_hide_kpm
    xfinjectd = bundle.xfinjectd_path
    tools = {
        "libxfqtrace": {"path": str(lib), "exists": lib.exists(), "required": True},
        "xfinjectd": {"path": str(xfinjectd), "exists": xfinjectd.exists(), "required": True},
        "lz4": {"path": str(lz4), "exists": lz4.exists(), "required": False},
        "lz4_exe": {"path": str(lz4_exe), "exists": lz4_exe.exists(), "required": False},
        "pidcat": {"path": str(pidcat), "exists": pidcat.exists(), "required": False},
        "pidcat_exe": {"path": str(pidcat_exe), "exists": pidcat_exe.exists(), "required": False},
        "7z": {"path": str(seven_zip), "exists": seven_zip.exists(), "required": False},
        "7z_exe": {"path": str(seven_zip_exe), "exists": seven_zip_exe.exists(), "required": False},
    }
    components = bundle.manifest.get("components") or {}
    if "xfqtrace-hide" in components or hide_kpm.exists():
        tools["xfqtrace_hide_kpm"] = {"path": str(hide_kpm), "exists": hide_kpm.exists(), "required": False}
    if "xfvmahide" in components or legacy_kpm.exists():
        tools["xfvmahide_kpm"] = {"path": str(legacy_kpm), "exists": legacy_kpm.exists(), "required": False}
    return tools


def chmod_bundle_tools(bundle: Bundle) -> None:
    """Make installed kit executables runnable on Unix-like systems."""
    for name in ("lz4", "lz4.exe", "pidcat", "pidcat.exe", "7z", "7z.exe", "xfinjectd"):
        path = bundle.bin_dir / name
        if not path.exists():
            continue
        try:
            path.chmod(path.stat().st_mode | 0o755)
        except OSError:
            pass
    if bundle.entry.exists():
        try:
            bundle.entry.chmod(bundle.entry.stat().st_mode | 0o755)
        except OSError:
            pass


def _zip_password(password: str | None) -> bytes | None:
    if password is None:
        password = getpass.getpass("Password for xfqtrace-kit zip (empty if none): ")
    if password == "":
        return None
    return password.encode("utf-8")


def _safe_zip_target(dest: Path, member_name: str) -> Path:
    name = member_name.replace("\\", "/")
    if name.startswith("/") or name.startswith("../") or "/../" in f"/{name}/":
        raise XfqError(f"zip 包含非法路径: {member_name}")
    parts = Path(name).parts
    if parts and (parts[0] in {"..", "/"} or (len(parts[0]) == 2 and parts[0][1] == ":")):
        raise XfqError(f"zip 包含非法路径: {member_name}")
    dest = dest.resolve()
    target = (dest / name).resolve()
    try:
        target.relative_to(dest)
    except ValueError as exc:
        raise XfqError(f"zip 包含非法路径: {member_name}") from exc
    return target


def _extract_all_safe(zf: zipfile.ZipFile, dest: Path) -> None:
    for info in zf.infolist():
        _safe_zip_target(dest, info.filename)
        zf.extract(info, dest)


def _extract_zip(zip_path: Path, dest: Path, password: bytes | None) -> None:
    # pyzipper supports AES and ZipCrypto.  Fall back to stdlib for plain zips.
    try:
        with pyzipper.AESZipFile(zip_path) as zf:
            if password:
                zf.pwd = password
            _extract_all_safe(zf, dest)
        return
    except XfqError:
        raise
    except RuntimeError as exc:
        raise XfqError(f"解压失败，可能是密码错误: {exc}") from exc
    except Exception:
        if password:
            raise
    try:
        with zipfile.ZipFile(zip_path) as zf:
            _extract_all_safe(zf, dest)
    except XfqError:
        raise
    except RuntimeError as exc:
        raise XfqError(f"解压失败，可能是密码错误: {exc}") from exc


def _find_extracted_root(dest: Path) -> Path:
    direct = dest / "manifest.json"
    if direct.exists():
        return dest
    dirs = [p for p in dest.iterdir() if p.is_dir()]
    if len(dirs) == 1 and (dirs[0] / "manifest.json").exists():
        return dirs[0]
    for p in dirs:
        if (p / "manifest.json").exists():
            return p
    raise XfqError("压缩包内未找到 manifest.json")


def _ensure_script_compat_links(bundle_root: Path) -> None:
    """Keep legacy scripts/ entry layouts working without reintroducing it for new kits."""
    scripts = bundle_root / "scripts"
    if not scripts.exists():
        return
    links = {
        scripts / "bin": Path("../bin"),
        scripts / "helpers": Path("../helpers"),
    }
    for link, target in links.items():
        if link.exists() or link.is_symlink():
            continue
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if link.name == "bin" and (bundle_root / "bin").exists():
                shutil.copytree(bundle_root / "bin", link)


def install_bundle(
    zip_file: str | Path,
    password: str | None = None,
    force: bool = False,
    *,
    activate: bool = True,
) -> Bundle:
    zip_path = Path(zip_file).expanduser().resolve()
    if not zip_path.exists():
        raise XfqError(f"zip not found: {zip_path}")
    ensure_base_dirs()
    pwd = _zip_password(password)
    with tempfile.TemporaryDirectory(prefix="xfq-kit-") as td:
        tmp = Path(td)
        _extract_zip(zip_path, tmp, pwd)
        extracted = _find_extracted_root(tmp)
        bundle = validate_bundle_root(extracted)
        version = bundle.version
        target = versions_dir() / version
        if target.exists():
            if not force:
                raise XfqError(f"bundle {version} 已存在；如需覆盖请加 --force")
            shutil.rmtree(target)
        shutil.copytree(extracted, target)
    _ensure_script_compat_links(target)
    installed = validate_bundle_root(target)
    chmod_bundle_tools(installed)
    if activate:
        set_global_version(installed.version)
    return installed


def list_versions() -> list[str]:
    root = versions_dir()
    if not root.exists():
        return []
    names: list[str] = []
    for path in sorted(root.iterdir()):
        if path.is_dir() and (path / "manifest.json").exists():
            names.append(path.name)
    return names


def use_version(version: str) -> Bundle:
    root = versions_dir() / version
    if not root.exists():
        raise XfqError(f"bundle version not installed: {version}")
    bundle = validate_bundle_root(root)
    set_global_version(bundle.version)
    return bundle


def uninstall_version(version: str) -> None:
    root = versions_dir() / version
    if not root.exists():
        raise XfqError(f"bundle version not installed: {version}")
    shutil.rmtree(root)
    current, source = selected_version()
    if source != "env" and current == version:
        clear_global_version()


def uninstall_unused_versions() -> list[str]:
    current, _source = selected_version()
    removed: list[str] = []
    for name in list_versions():
        if name == current:
            continue
        uninstall_version(name)
        removed.append(name)
    return removed
