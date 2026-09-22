from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from kitutil import write_min_kit
from xfqtrace_skills.bundle import load_active_bundle
from xfqtrace_skills.paths import (
    XfqError,
    active_root,
    begin_install_root,
    clear_global_version,
    config_path,
    current_link,
    data_root,
    end_install_root_override,
    persist_install_root,
    read_config,
    read_global_version,
    selected_version,
    set_data_root_override,
    set_global_version,
    version_file,
    versions_dir,
    write_config,
    write_global_version,
)


class PathsTest(unittest.TestCase):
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

    def _touch_version(self, name: str) -> Path:
        root = versions_dir() / name
        root.mkdir(parents=True, exist_ok=True)
        (root / "manifest.json").write_text("{}", encoding="utf-8")
        return root

    def test_env_home_is_data_root(self) -> None:
        self.assertEqual(data_root(), self.data.resolve())

    def test_version_file_is_authoritative(self) -> None:
        self._touch_version("2.2")
        write_global_version("2.2")
        ver, source = selected_version()
        self.assertEqual(ver, "2.2")
        self.assertEqual(source, "global")
        self.assertEqual(active_root(), versions_dir() / "2.2")
        self.assertTrue(version_file().is_file())

    def test_xfq_version_overrides_global_file(self) -> None:
        self._touch_version("2.1")
        self._touch_version("2.2")
        write_global_version("2.2")
        os.environ["XFQ_VERSION"] = "2.1"
        ver, source = selected_version()
        self.assertEqual((ver, source), ("2.1", "env"))
        self.assertEqual(active_root(), versions_dir() / "2.1")

    def test_migrate_legacy_active_version(self) -> None:
        self._touch_version("2.0")
        write_config({"active_version": "2.0", "active_root": "/old/absolute/2.0"})
        ver, source = selected_version()
        self.assertEqual(ver, "2.0")
        self.assertEqual(source, "legacy")
        self.assertEqual(read_global_version(), "2.0")
        cfg = read_config()
        self.assertNotIn("active_version", cfg)
        self.assertNotIn("active_root", cfg)

    def test_corrupt_config_raises(self) -> None:
        config_path().parent.mkdir(parents=True, exist_ok=True)
        config_path().write_text("{not json", encoding="utf-8")
        with self.assertRaises(XfqError):
            read_config()

    def test_dir_conflicts_with_env_home(self) -> None:
        other = self.home / "other"
        other.mkdir()
        with self.assertRaises(XfqError):
            begin_install_root(other)

    def test_dir_override_is_not_persisted_until_success(self) -> None:
        os.environ.pop("XFQTRACE_HOME")
        target = self.home / "kits"
        begin_install_root(target)
        self.assertEqual(data_root(), target.resolve())
        self.assertNotIn("install_root", read_config())
        end_install_root_override()
        persist_install_root(target)
        self.assertEqual(read_config().get("install_root"), str(target.resolve()))

    def test_legacy_016_layout_migrates(self) -> None:
        root = write_min_kit(versions_dir() / "2.2", "2.2")
        write_config({
            "active_version": "2.2",
            "active_root": str(root),
            "auto_update_check": True,
        })
        current_link().symlink_to(root)
        bundle = load_active_bundle()
        self.assertEqual(bundle.version, "2.2")
        self.assertEqual(read_global_version(), "2.2")
        cfg = read_config()
        self.assertNotIn("active_version", cfg)
        self.assertNotIn("active_root", cfg)
        self.assertTrue(cfg.get("auto_update_check"))

    def test_uninstall_current_clears_version_file(self) -> None:
        self._touch_version("2.2")
        set_global_version("2.2")
        self.assertEqual(read_global_version(), "2.2")
        clear_global_version()
        self.assertIsNone(read_global_version())
        self.assertEqual(selected_version(), (None, "none"))


if __name__ == "__main__":
    unittest.main()
