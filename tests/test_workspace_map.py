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

    def test_workspace_map_contains_briefing_contract(self) -> None:
        payload = build_workspace_map()
        sections = {item["section"]: item for item in payload["briefing_contract"]}

        self.assertIn("成本线与仓位纪律", sections)
        self.assertIn("QDII 专项", sections)
        self.assertIn("confirmed_nav", sections["成本线与仓位纪律"]["required_fields"])
        self.assertIn("estimated_nav", sections["成本线与仓位纪律"]["required_fields"])
        self.assertIn("etf_premium_or_discount", sections["QDII 专项"]["required_fields"])
        matrix = sections["主口径与趋势量能矩阵"]["primary_matrix"]
        self.assertIn("931994", matrix["025832"])
        self.assertIn("C级代理", matrix["270042"])

    def test_execution_contract_prevents_tool_path_lock_in(self) -> None:
        with open("docs/trade_execution_contract.md", "r", encoding="utf-8") as handle:
            text = handle.read()

        self.assertIn("Tools are preferred routes, not the only truth", text)
        self.assertIn("Evidence Quality Grades", text)
        self.assertIn("Primary signal is unavailable across reasonable routes", text)


if __name__ == "__main__":
    unittest.main()
