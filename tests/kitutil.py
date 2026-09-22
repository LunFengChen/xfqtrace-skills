from __future__ import annotations

import json
import zipfile
from pathlib import Path


def write_min_kit(root: Path, version: str = "2.2", *, with_sample: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "bin").mkdir(exist_ok=True)
    (root / "manifest.json").write_text(
        json.dumps({"bundle_version": version, "entry": "全自动化trace.py", "default_test": "com.shopee.vn"}),
        encoding="utf-8",
    )
    (root / "全自动化trace.py").write_text("print('kit')\n", encoding="utf-8")
    (root / "bin" / "libxfqtrace.so").write_bytes(b"so")
    (root / "bin" / "xfinjectd").write_bytes(b"d")
    (root / "bin" / "lz4").write_bytes(b"lz4")
    if with_sample:
        sample = root / "examples" / "com.shopee.vn"
        sample.mkdir(parents=True)
        (sample / "recipe.json").write_text("{}", encoding="utf-8")
    return root


def zip_kit(kit_root: Path, zip_path: Path, *, nested: bool = False, slip: str | None = None) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w") as zf:
        if slip:
            zf.writestr(slip, "escaped")
        prefix = f"{kit_root.name}/" if nested else ""
        for path in kit_root.rglob("*"):
            if path.is_dir():
                continue
            arc = prefix + str(path.relative_to(kit_root)).replace("\\", "/")
            zf.write(path, arcname=arc)
    return zip_path
