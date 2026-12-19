"""Check the rule entry points and their configuration, without live quotes."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class SwingRules(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(read("PARAMETERS.json"))
        self.swing = self.config["swing_v100"]

    def test_entry_scope(self):
        for name in ("DOT", "INTRADAY", "WEEKEND"):
            entry = read(name + ".md")
            self.assertIn(read("docs/principles.md").strip(), entry)
            self.assertTrue(entry.strip().endswith(
                f"<!-- END {name} {self.config['version']} -->"))
            self.assertEqual(entry.count("### 波段潜力股持续跟踪"), int(name != "WEEKEND"))
        self.assertIn("未来1–3周产业与事件日历", read("WEEKEND.md"))

    def test_overnight_archived(self):
        self.assertNotIn("O1", self.config["shadow_v090"]["strategies"])
        self.assertEqual(self.swing["overnight_O1"], "historical_only")
        intraday = read("INTRADAY.md")
        self.assertNotIn("## 14:30尾盘隔夜高开研究", intraday)
        self.assertIn("## 14:30 尾盘波段筛查", intraday)
        self.assertIn("隔夜美股与外围市场传导", intraday)

    def test_scoring(self):
        self.assertEqual(sum(self.swing["weights"].values()), 100)
        self.assertEqual(len(self.swing["weights"]), 7)
        self.assertIsNone(self.swing["incomplete_score"])
        self.assertEqual(self.swing["grade_min"], {"S":90,"A+":85,"A":80,"B":75,"C":0})
        self.assertFalse(self.swing["changes_formal_rules"])
        self.assertFalse(self.swing["automatic_promotion"])
        self.assertFalse(self.config["authorization"]["automatic_rule_changes"])

    def test_exit_isolation(self):
        risk = read("docs/risk.md")
        for day in self.swing["baseline_time_checks"]:
            self.assertIn(f"第 {day} 个交易日", risk)
        self.assertEqual(self.swing["shadow_time_checks"], [5, 10, 15])
        self.assertTrue(self.swing["hard_exits_override"])
        self.assertEqual(self.swing["shadow_max_planned_holding_days"], 15)
        self.assertIn("模拟不覆盖正式退出", read("templates/report.md"))

    def test_followup(self):
        self.assertEqual(self.swing["signal_return_days"], [5, 10, 15])
        self.assertEqual(self.swing["risk_calendar_end_days"], [5, 10, 15, 20])
        for name in ("EVOLUTION.md", "DOT.md", "INTRADAY.md"):
            for marker in ("延迟止损代价", "过早卖出", "5/10/15"):
                self.assertIn(marker, read(name))
        self.assertIn("early_exit_rebound", read("DATA_SCHEMA.md"))
        self.assertIn("09:00、周末仍为 stocks=[]", read("DATA_SCHEMA.md"))
