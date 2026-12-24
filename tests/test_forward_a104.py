"""A104 configuration and entry consistency, not a live signal or return test."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT / path).read_text(encoding="utf-8")

class ForwardA104(unittest.TestCase):
    def setUp(self):
        self.p = json.loads(read("PARAMETERS.json"))
        self.a = self.p["forward_a104"]

    def test_shadow_isolation(self):
        self.assertTrue(self.a["shadow_only"])
        for key in ("changes_formal_rules", "changes_j_rank", "changes_trade_permission",
                    "automatic_promotion", "changes_schedule"):
            self.assertFalse(self.a[key])
        self.assertFalse(self.p["authorization"]["automatic_rule_changes"])
        self.assertEqual(self.a["priority_review_max_within_original"], 3)
        self.assertEqual(self.a["research_effort_pct"],
                         {"preheat": 50, "pullback": 30, "continuation": 20})

    def test_watch_parameters(self):
        p = self.a["preheat"]
        self.assertEqual(p["return_5d_pct_inclusive"], [-3, 5])
        self.assertEqual(p["return_10d_max_pct"], 10)
        self.assertEqual(p["close_limit_up_count_5d"], 0)
        self.assertEqual(p["ma20_deviation_pct_inclusive"], [-5, 5])
        self.assertEqual((p["volume_recent_days"], p["volume_previous_nonoverlap_days"]), (3, 5))
        self.assertEqual(p["volume_mean_relation"], "strictly_less")
        self.assertEqual(p["missing_required"], "pending")
        self.assertEqual(self.a["catalyst_max_trading_days"], 15)
        self.assertEqual(self.a["outcome_days"], [5, 10, 15])
        self.assertEqual(self.a["initial_shadow_trading_days"], [20, 30])

    def test_shared_source_and_scope(self):
        research = read("docs/research.md")
        block = research.split("### A104 前瞻潜伏选股", 1)[1].split("### 研究资格及统一计算", 1)[0]
        self.assertIn("不等于买入", block)
        for name in ("DOT", "INTRADAY"):
            self.assertIn(block.strip(), read(name + ".md"))
            self.assertIn("A104 前瞻潜伏研究展示", read(name + ".md"))
        weekend = read("WEEKEND.md")
        self.assertIn("前瞻事件优先（A104）", weekend)
        self.assertNotIn("### A104 前瞻潜伏选股", weekend)
        self.assertEqual(self.a["weekend"], "industry_news_only")
        self.assertIn("09:00及周末stocks仍空", read("DATA_SCHEMA.md"))
        self.assertIn("20–30", read("EVOLUTION.md"))

if __name__ == "__main__":
    unittest.main()
