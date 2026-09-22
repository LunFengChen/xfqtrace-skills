from __future__ import annotations

import unittest

from xfqtrace_skills.runner import DEFAULT_RUN_ARGS, _merge_run_args


class RunnerArgsTest(unittest.TestCase):
    def test_appends_defaults_then_extra(self) -> None:
        self.assertEqual(
            _merge_run_args(DEFAULT_RUN_ARGS, ["--quiet"]),
            DEFAULT_RUN_ARGS + ["--quiet"],
        )

    def test_skips_default_when_user_passed_flag(self) -> None:
        merged = _merge_run_args(DEFAULT_RUN_ARGS, ["--inject-backend", "frida-server"])
        self.assertEqual(merged.count("--inject-backend"), 1)
        self.assertIn("frida-server", merged)
        self.assertNotIn("xfinject", merged)
        self.assertIn("--clear-logs", merged)
        self.assertIn("--no-decompress", merged)


if __name__ == "__main__":
    unittest.main()
