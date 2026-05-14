from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fund_agent.targets import generate_target_profiles_from_ledger, load_target_profiles, validate_target_profiles, write_target_profiles


class TargetsWorkflowTest(unittest.TestCase):
    def test_generate_and_validate_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path = Path(temp_dir) / "ledger.csv"
            output_path = Path(temp_dir) / "targets.csv"
            ledger_path.write_text(
                (
                    "fund_code,shares,cost_amount,platform,fund_name\n"
                    "270042,10,100,alipay,广发纳斯达克100ETF联接(QDII)A\n"
                    "000834,10,100,alipay,大成纳斯达克100ETF联接(QDII)A\n"
                ),
                encoding="utf-8",
            )
            profiles = generate_target_profiles_from_ledger(ledger_path, style="aggressive")
            write_target_profiles(output_path, profiles)
            loaded = load_target_profiles(output_path)
            warnings = validate_target_profiles(loaded, style="aggressive")

        self.assertEqual(len(loaded), 2)
        self.assertFalse(warnings)
        self.assertEqual(loaded[0].theme, "纳斯达克100")


if __name__ == "__main__":
    unittest.main()
