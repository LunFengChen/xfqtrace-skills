from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from kitutil import write_min_kit, zip_kit
from xfqtrace_skills.bundle import (
    XfqError,
    install_bundle,
    list_versions,
    load_active_bundle,
    resolve_host_tool,
    uninstall_version,
    use_version,
    validate_bundle_root,
)
from xfqtrace_skills.paths import (
    read_global_version,
    selected_version,
    set_data_root_override,
    versions_dir,
)


class BundleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.data = self.home / "data"
        self.config = self.home / "config"
        self._saved = {
            key: os.environ.get(key) for key in ("XFQTRACE_HOME", "XFQ_CONFIG_HOME", "XFQ_VERSION")
        }
        os.environ["XFQTRACE_HOME"] = str(self.data)
        os.environ["XFQ_CONFIG_HOME"] = str(self.config)
        os.environ.pop("XFQ_VERSION", None)
        set_data_root_override(None)

    def tearDown(self) -> None:
        set_data_root_override(None)
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_install_without_default_sample(self) -> None:
        kit = write_min_kit(self.home / "kit", "2.2", with_sample=False)
        zpath = zip_kit(kit, self.home / "kit.zip")
        bundle = install_bundle(zpath, password="", activate=True)
        self.assertEqual(bundle.version, "2.2")
        self.assertEqual(read_global_version(), "2.2")
        self.assertEqual(load_active_bundle().version, "2.2")
        self.assertEqual(list_versions(), ["2.2"])

    def test_install_no_use_does_not_switch(self) -> None:
        first = write_min_kit(self.home / "kit-a", "2.1")
        second = write_min_kit(self.home / "kit-b", "2.2")
        install_bundle(zip_kit(first, self.home / "a.zip"), password="", activate=True)
        install_bundle(zip_kit(second, self.home / "b.zip"), password="", activate=False)
        self.assertEqual(read_global_version(), "2.1")
        self.assertEqual(list_versions(), ["2.1", "2.2"])

    def test_nested_zip_root(self) -> None:
        kit = write_min_kit(self.home / "xfqtrace-kit-2.2", "2.2")
        bundle = install_bundle(zip_kit(kit, self.home / "nested.zip", nested=True), password="")
        self.assertEqual(bundle.version, "2.2")
        self.assertTrue((bundle.root / "manifest.json").exists())

    def test_zip_slip_rejected(self) -> None:
        kit = write_min_kit(self.home / "kit", "2.2")
        zpath = zip_kit(kit, self.home / "slip.zip", slip="../escape.txt")
        with self.assertRaises(XfqError):
            install_bundle(zpath, password="")
        self.assertFalse((self.data.parent / "escape.txt").exists())
        self.assertFalse((self.data / "escape.txt").exists())

    def test_uninstall_current_clears_selection(self) -> None:
        kit = write_min_kit(self.home / "kit", "2.2")
        install_bundle(zip_kit(kit, self.home / "kit.zip"), password="")
        uninstall_version("2.2")
        self.assertEqual(list_versions(), [])
        self.assertEqual(selected_version(), (None, "none"))
        with self.assertRaises(XfqError):
            load_active_bundle()

    def test_use_missing_version(self) -> None:
        with self.assertRaises(XfqError):
            use_version("9.9")

    def test_resolve_host_tool_prefers_kit_bin(self) -> None:
        kit = write_min_kit(self.home / "kit", "2.2")
        bundle = validate_bundle_root(kit)
        info = resolve_host_tool("lz4", bundle)
        self.assertTrue(info["exists"])
        self.assertEqual(info["source"], "kit")
        self.assertEqual(Path(info["path"]), bundle.bin_dir / "lz4")

    def test_junk_dir_is_not_a_version(self) -> None:
        (versions_dir() / "tmp-extract").mkdir(parents=True)
        self.assertEqual(list_versions(), [])


if __name__ == "__main__":
    unittest.main()
