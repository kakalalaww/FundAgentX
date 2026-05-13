from __future__ import annotations

import unittest

from fund_agent.config import load_settings


class ConfigTest(unittest.TestCase):
    def test_load_settings(self) -> None:
        settings = load_settings()
        self.assertEqual(settings["workspace_root"], ".")
        self.assertEqual(settings["cache_dir"], ".cache")
        self.assertIn("eastmoney_fundgz", settings["data_sources"]["default_public_stack"])
        self.assertEqual(settings["data_sources"]["max_workers"], 6)
        self.assertIn("fund-core-knowledge", settings["skills"]["required"])
        self.assertIn("fund-portfolio-diagnosis", settings["skills"]["required"])
        self.assertIn("fund-tactical-allocation", settings["skills"]["required"])
        self.assertIn("TUSHARE_HTTP_URL", settings["environment"]["optional_env_vars"])
        self.assertEqual(settings["skills"]["root"], "skills")


if __name__ == "__main__":
    unittest.main()
