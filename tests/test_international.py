"""Synthetic A103 boundary cases. No market data or strategy-performance claims."""
import unittest
from pathlib import Path
from tools import opportunity as o

POLICY = o.CONFIG["international_risk_a103"]
CUTOFF = "2026-12-22T10:00:00+08:00"


def event(stage="advocacy", impact="limited", **updates):
    data = dict(stage=stage, impact=impact, published_at="2026-12-21T20:30:00-05:00",
                sources=["mock-first-publication"], reason="Reviewed affected products",
                verified=True, official=stage!="advocacy", conflict=False)
    return {**data, **updates}


def record(*events, **updates):
    return dict(checked_at=CUTOFF, complete=True, sources=["mock-filings"],
                reason="Customer, supplier and policy review", events=list(events)) | updates


def level(*events, **changes):
    return o.international_level(record(*events, **changes), CUTOFF, POLICY)


def row(*events):
    return dict(code="000001", as_of=CUTOFF, international=record(*events),
                gate="pass", market_permits=True, formal=True, research_ok=True,
                priority=True, overheated=False, qualified_B=True, J=90)


class InternationalChecks(unittest.TestCase):
    def test_optical_module_advocacy_no_penalty(self):
        self.assertEqual(level(event()), "watch")
        self.assertEqual(level(event("proposal")), "watch")
        self.assertEqual(o.delivery([row(event())], market="green")["unique"], 1)
        self.assertFalse(POLICY["score_adjustment"])

    def test_proposal_is_not_proof_of_loss(self):
        for stage in ("proposal", "advocacy"):
            self.assertEqual(level(event(stage, "material")), "pending")
            self.assertEqual(level(event(stage, "unresolved")), "pending")
        self.assertEqual(level(event("proposal", official=False)), "pending")

    def test_applicability_and_supplier_interruption(self):
        self.assertEqual(level(event("effective", "none")), "clear")
        self.assertEqual(level(event("effective", "limited")), "watch")
        for stage in ("disruption", "effective", "announced"):
            self.assertEqual(level(event(stage, "material")), "exclude")
        self.assertEqual(level(event("effective", "material", official=False)), "pending")

    def test_freshness_and_future_leaks(self):
        for t in ("2026-12-21T21:01:00-05:00", "2026-12-21", "bad", None):
            self.assertEqual(level(event(published_at=t)), "pending")
        self.assertEqual(level(event(), checked_at="2026-12-22T09:00:00+08:00"), "pending")
        self.assertEqual(level(event(), checked_at="2026-12-22T02:00:00Z"), "watch")

    def test_incomplete_or_conflicting_inputs(self):
        self.assertEqual(level(), "clear")
        for update in (dict(sources=[]), dict(complete=False), dict(events=None), dict(reason="")):
            self.assertEqual(level(**update), "pending")
        for e in (None, {}, event(verified=False), event(conflict=True),
                  event(sources=[]), event("rumor"), event(impact=None)):
            self.assertEqual(level(e), "pending")

    def test_partial_waiver_does_not_clear_other_events(self):
        relief = event("relief", "none", fully_resolved=True)
        self.assertEqual(level(relief), "clear")
        self.assertEqual(level(event("relief", "none")), "pending")
        self.assertEqual(level(relief, event()), "watch")
        self.assertEqual(level(relief, event("effective", "unresolved")), "pending")
        self.assertEqual(level(None, relief, event("disruption", "material"),
                               complete=False), "exclude")

    def test_existing_risk_wins(self):
        for status in ("excluded", "pending"):
            self.assertEqual(o.effective_gate(dict(row(), gate=status)), status)
        self.assertEqual(o.effective_gate(dict(row(), international=None)), "pending")
        self.assertEqual(o.effective_gate(dict(row(), international=record(status="pending"))), "pending")
        self.assertEqual(o.delivery([row(event())], market="grey")["groups"]["formal"], [])

    def test_no_ranking_or_quota_bypass(self):
        for impact, group in (("material", "excluded"), ("unresolved", "pending")):
            item = row(event("effective", impact))
            for flags in ({}, {"formal":False}, {"strength_only":True}, {"reference_only":True}):
                out = o.delivery([dict(item, **flags)], market="green")
                self.assertEqual(out["unique"], 0)
                self.assertEqual(out["groups"][group], ["000001"])
            self.assertEqual(o.cohorts([item]), ([], []))
            self.assertIsNone(o.shadow_score(item))

    def test_entry_scope_and_version(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("DOT", "INTRADAY", "WEEKEND"):
            content = (root / (name+".md")).read_text()
            self.assertIn("国际局势与跨境经营风险（A103）", content)
            self.assertEqual("国际风险如何影响入围（A103" in content, name != "WEEKEND")
            self.assertEqual("国际局势核验在五区" in content, name != "WEEKEND")
            self.assertIn(o.CONFIG["version"], content.splitlines()[0])
        self.assertEqual(POLICY["review_days"], [5, 10, 15])
