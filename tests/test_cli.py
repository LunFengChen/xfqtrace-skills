from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from kitutil import write_min_kit, zip_kit
from typer.testing import CliRunner

from xfqtrace_skills.cli import app
from xfqtrace_skills.paths import (
    current_link,
    read_config,
    read_global_version,
    set_data_root_override,
    versions_dir,
    write_config,
)


class CliTest(unittest.TestCase):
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
        self.runner = CliRunner()

    def tearDown(self) -> None:
        set_data_root_override(None)
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _zip(self, version: str) -> Path:
        kit = write_min_kit(self.home / f"kit-{version}", version)
        return zip_kit(kit, self.home / f"{version}.zip")

    def test_install_init_alias_and_versions(self) -> None:
        zpath = self._zip("2.2")
        result = self.runner.invoke(app, ["install", str(zpath), "-p", ""])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(read_global_version(), "2.2")
        listed = self.runner.invoke(app, ["versions"])
        self.assertEqual(listed.exit_code, 0, listed.output)
        self.assertIn("* 2.2", listed.output)
        aliased = self.runner.invoke(app, ["init", str(zpath), "-p", "", "--force"])
        self.assertEqual(aliased.exit_code, 0, aliased.output)

    def test_global_and_prefix(self) -> None:
        self.runner.invoke(app, ["install", str(self._zip("2.1")), "-p", ""])
        self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", "", "--no-use"])
        switched = self.runner.invoke(app, ["use", "2.2"])
        self.assertEqual(switched.exit_code, 0, switched.output)
        prefix = self.runner.invoke(app, ["prefix"])
        self.assertEqual(prefix.exit_code, 0, prefix.output)
        self.assertEqual(prefix.output.strip(), str(versions_dir() / "2.2"))
        which = self.runner.invoke(app, ["which", "lz4"])
        self.assertEqual(which.exit_code, 0, which.output)
        self.assertEqual(Path(which.output.strip()), versions_dir() / "2.2" / "bin" / "lz4")

    def test_clean_without_flag_errors(self) -> None:
        result = self.runner.invoke(app, ["clean"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("--traces", result.output)

    def test_clean_version_still_uninstalls(self) -> None:
        self.assertEqual(self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", ""]).exit_code, 0)
        result = self.runner.invoke(app, ["clean", "--version", "2.2", "-y"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("uninstall", result.output)
        self.assertIsNone(read_global_version())

    def test_uninstall_yes(self) -> None:
        self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", ""])
        result = self.runner.invoke(app, ["uninstall", "2.2", "-y"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIsNone(read_global_version())

    def test_dir_conflict_with_env(self) -> None:
        other = self.home / "other"
        result = self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", "", "--dir", str(other)])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("XFQTRACE_HOME", result.output)

    def test_failed_install_does_not_persist_dir(self) -> None:
        os.environ.pop("XFQTRACE_HOME", None)
        target = self.home / "kits"
        bad = self.home / "bad.zip"
        bad.write_bytes(b"not-a-zip")
        failed = self.runner.invoke(app, ["install", str(bad), "-p", "", "--dir", str(target)])
        self.assertNotEqual(failed.exit_code, 0)
        self.assertNotIn("install_root", read_config())
        ok = self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", "", "--dir", str(target)])
        self.assertEqual(ok.exit_code, 0, ok.output)
        self.assertEqual(read_config().get("install_root"), str(target.resolve()))
        self.assertTrue((target / "versions" / "2.2" / "manifest.json").exists())

    def test_run_dry_run(self) -> None:
        kit = write_min_kit(self.home / "kit-sample", "2.2", with_sample=True)
        zpath = zip_kit(kit, self.home / "sample.zip")
        self.assertEqual(self.runner.invoke(app, ["install", str(zpath), "-p", ""]).exit_code, 0)
        result = self.runner.invoke(app, ["run", "test", "--dry-run"])
        self.assertEqual(result.exit_code, 0, result.output)
        payload = json.loads(result.output)
        self.assertIn("--inject-backend", payload["command"])
        self.assertIn("xfinject", payload["command"])
        self.assertEqual(payload["package"], "com.shopee.vn")

    def test_exec_requires_command(self) -> None:
        result = self.runner.invoke(app, ["exec"])
        self.assertNotEqual(result.exit_code, 0)

    def test_legacy_016_layout_cli(self) -> None:
        root = write_min_kit(versions_dir() / "2.2", "2.2")
        write_config({"active_version": "2.2", "active_root": str(root)})
        current_link().symlink_to(root)
        result = self.runner.invoke(app, ["paths", "--json"])
        self.assertEqual(result.exit_code, 0, result.output)
        payload = json.loads(result.output)
        self.assertEqual(payload["selected_version"], "2.2")
        self.assertEqual(payload["selected_source"], "legacy")
        prefix = self.runner.invoke(app, ["prefix"])
        self.assertEqual(prefix.exit_code, 0, prefix.output)
        self.assertEqual(prefix.output.strip(), str(root.resolve()))
        init_alias = self.runner.invoke(app, ["init", "--help"])
        self.assertEqual(init_alias.exit_code, 0, init_alias.output)

    def test_paths_json(self) -> None:
        self.runner.invoke(app, ["install", str(self._zip("2.2")), "-p", ""])
        result = self.runner.invoke(app, ["paths", "--json"])
        self.assertEqual(result.exit_code, 0, result.output)
        payload = json.loads(result.output)
        self.assertEqual(payload["selected_version"], "2.2")
        self.assertEqual(payload["selected_source"], "global")


if __name__ == "__main__":
    unittest.main()
