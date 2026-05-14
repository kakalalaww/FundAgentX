from __future__ import annotations

import unittest

from fund_agent.workspace_map import build_workspace_map, format_workspace_map_text


class WorkspaceMapTest(unittest.TestCase):
    def test_workspace_map_contains_core_routes(self) -> None:
        payload = build_workspace_map()
        command_names = {item["name"] for item in payload["commands"]}
        self.assertIn("workspace-map", command_names)
        self.assertIn("trade-execution", command_names)
        self.assertIn("doctor", command_names)
        self.assertIn("execution-review", command_names)

        routes = {item["intent"]: item["preferred"] for item in payload["routing_matrix"]}
        self.assertIn("新线程启动与自检", routes)
        self.assertIn("workspace-map --json", routes["新线程启动与自检"])

    def test_workspace_map_marks_tushare_layers(self) -> None:
        payload = build_workspace_map()
        tushare_map = payload["tushare_integration"]
        active = {item["endpoint"] for item in tushare_map["integrated_execution_gate"]}
        probe_only = {item["endpoint"] for item in tushare_map["probe_only"]}
        self.assertIn("moneyflow_mkt_dc", active)
        self.assertIn("moneyflow_hsgt", active)
        self.assertIn("fund_share", probe_only)
        self.assertIn("ths_member", probe_only)

    def test_format_workspace_map_text(self) -> None:
        text = format_workspace_map_text(build_workspace_map())
        self.assertIn("Fund Agent Workspace Map", text)
        self.assertIn("trade-execution", text)
        self.assertIn("No Improvisation", text)


if __name__ == "__main__":
    unittest.main()
