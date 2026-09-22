from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bundle import Bundle, XfqError, load_active_bundle

SMOKE_PACKAGE = "com.shopee.vn"
DEFAULT_SCRIPT = "半自动化trace.js"
DEFAULT_RUN_ARGS = ["--inject-backend", "xfinject", "--clear-logs", "target", "--no-decompress"]


def _merge_run_args(defaults: list[str], extra_args: list[str] | None) -> list[str]:
    extra = list(extra_args or [])
    merged: list[str] = []
    i = 0
    while i < len(defaults):
        flag = defaults[i]
        takes_value = (
            flag.startswith("--")
            and i + 1 < len(defaults)
            and not defaults[i + 1].startswith("-")
        )
        if flag in extra:
            i += 2 if takes_value else 1
            continue
        merged.append(flag)
        if takes_value:
            merged.append(defaults[i + 1])
            i += 2
        else:
            i += 1
    return merged + extra


@dataclass(frozen=True)
class TraceTarget:
    name: str
    package: str
    root: Path
    recipe: Path | None
    script: Path | None
    apk: Path | None
    default_args: list[str]


def _first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _first_app_package(root: Path) -> Path | None:
    for pattern in ("*.apk", "*.xapk"):
        matches = sorted(root.glob(pattern))
        if matches:
            return matches[0]
    return None


def load_recipe(name: str, bundle: Bundle | None = None) -> TraceTarget:
    """Resolve a CLI target to the kit entry script inputs.

    Kept as load_recipe for old imports. 2.1+ kits prefer recipe.json;
    2.0-style 半自动化trace.js samples remain supported.
    """
    bundle = bundle or load_active_bundle()
    target = bundle.default_test if name == "test" else name
    if target in {"shp", "shopee"}:
        target = SMOKE_PACKAGE

    root = bundle.examples_dir / target
    if not root.exists() and target == SMOKE_PACKAGE:
        legacy = bundle.examples_dir / "shp"
        if legacy.exists():
            root = legacy
    if not root.exists():
        known = ", ".join(item["name"] for item in list_recipes(bundle)) or "<none>"
        raise XfqError(f"未知样本 {target!r}；已安装: {known}")

    package = SMOKE_PACKAGE if target == SMOKE_PACKAGE else target
    recipe = root / "recipe.json"
    if not recipe.exists():
        recipe = None

    script: Path | None = root / DEFAULT_SCRIPT
    if script is not None and not script.exists() and target == SMOKE_PACKAGE:
        script = _first_existing([
            root / "半自动化trace_3.71.31.js",
            root / "半自动化trace_3.66.26.js",
        ])
    if script is not None and not script.exists():
        script = None

    apk = _first_app_package(root)
    return TraceTarget(
        name=name,
        package=package,
        root=root,
        recipe=recipe,
        script=script,
        apk=apk,
        default_args=list(DEFAULT_RUN_ARGS),
    )


def _adb(serial: str | None, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += list(args)
    env = os.environ.copy()
    env["MSYS_NO_PATHCONV"] = "1"
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)


def ensure_apk_installed(target: TraceTarget, serial: str | None) -> bool:
    if target.apk is None:
        return False
    if not target.apk.exists():
        raise XfqError(f"apk not found: {target.apk}")
    if target.apk.suffix.lower() != ".apk":
        raise XfqError(f"only .apk auto-install is supported currently: {target.apk}")
    r = _adb(serial, "shell", "pm", "path", target.package, timeout=15)
    if r.returncode == 0 and r.stdout.strip():
        return False
    install = _adb(serial, "install", "-r", str(target.apk), timeout=180)
    if install.returncode != 0:
        raise XfqError(f"adb install failed: {install.stderr.strip() or install.stdout.strip()}")
    return True


def build_run_command(
    target_name: str,
    serial: str | None = None,
    extra_args: list[str] | None = None,
    bundle: Bundle | None = None,
) -> list[str]:
    bundle = bundle or load_active_bundle()
    target = load_recipe(target_name, bundle)
    if not bundle.entry.exists():
        raise XfqError(f"kit entry not found: {bundle.entry}")
    cmd = [
        sys.executable,
        "-u",
        str(bundle.entry),
        "-p",
        target.package,
    ]
    if target.recipe is not None and target.recipe.exists():
        cmd += ["--recipe", str(target.recipe)]
    elif target.script is not None and target.script.exists():
        cmd += ["--script", str(target.script)]
    else:
        raise XfqError(f"sample recipe/script not found: {target.root}")
    if serial:
        cmd += ["--serial", serial]
    cmd += _merge_run_args(target.default_args, extra_args)
    return cmd


def run_recipe(
    recipe_name: str,
    serial: str | None = None,
    extra_args: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    bundle = load_active_bundle()
    target = load_recipe(recipe_name, bundle)
    installed_apk = False
    if not dry_run:
        installed_apk = ensure_apk_installed(target, serial)
    cmd = build_run_command(target.name, serial=serial, extra_args=extra_args, bundle=bundle)
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["XFQTRACE_KIT_ROOT"] = str(bundle.root)
    env["PATH"] = str(bundle.bin_dir) + os.pathsep + env.get("PATH", "")
    result: dict[str, Any] = {
        "bundle_version": bundle.version,
        "target": target.name,
        "package": target.package,
        "apk_installed": installed_apk,
        "command": cmd,
        "dry_run": dry_run,
    }
    if dry_run:
        return result
    proc = subprocess.run(cmd, env=env, cwd=str(bundle.root))
    result["returncode"] = proc.returncode
    result["ok"] = proc.returncode == 0
    return result


def list_recipes(bundle: Bundle | None = None) -> list[dict[str, Any]]:
    """List runnable sample directories. Kept name for CLI compatibility."""
    bundle = bundle or load_active_bundle()
    if not bundle.examples_dir.exists():
        return []
    out = []
    for child in sorted(bundle.examples_dir.iterdir()):
        if not child.is_dir():
            continue
        if (
            not (child / "recipe.json").exists()
            and not (child / DEFAULT_SCRIPT).exists()
            and not any(child.glob("半自动化trace_*.js"))
        ):
            continue
        package = SMOKE_PACKAGE if child.name in {"shp", "shopee"} else child.name
        out.append({"name": child.name, "package": package, "default": package == bundle.default_test or child.name == bundle.default_test})
    return out
