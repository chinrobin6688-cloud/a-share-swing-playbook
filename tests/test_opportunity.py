"""Synthetic point-in-time boundary checks. These are not a market backtest."""
import unittest
from pathlib import Path
from tools import opportunity as o

def sample(code="000001"):
    cutoff = "2026-12-22T10:00:00+08:00"
    review = dict(checked_at=cutoff, complete=True, sources=["mock-annual-report"],
                  reason="Sector and suppliers reviewed, no relevant event", events=[])
    return dict(code=code, as_of=cutoff, international=review, gate="pass", research_ok=True, qualified_B=True, J=80,
                phase="base", signals=dict.fromkeys(o.C["volume_checks"], True),
                benefit={"profit_and_orders": True},
                sector=dict(trend=True, breadth=True, industry_driver=True),
                setup=dict(structure=True, volume_phase=True, support_held=True),
                earnings=dict(core_profit=True, core_improving=True, forward=True),
                space=dict.fromkeys(o.C["space_axes"], True),
                relative=dict(beats_sector5=True, beats_market5=True),
                catalyst=dict(fresh=True, unrealized=True))


class OpportunityReview(unittest.TestCase):
    def test_advocacy_keeps_score_and_rank_until_material_risk(self):
        candidate = sample()
        score = o.shadow_score(candidate)
        self.assertIsNotNone(score)
        event = dict(stage="advocacy", impact="limited", published_at=candidate["as_of"],
                     verified=True, official=False, conflict=False,
                     sources=["mock-advocacy"], reason="Optical modules, no binding measure")
        candidate["international"]["events"] = [event]
        self.assertEqual(o.shadow_score(candidate), score)
        self.assertEqual(o.cohorts([candidate])[0], [candidate["code"]])
        event.update(stage="effective", official=True, impact="material")
        self.assertIsNone(o.shadow_score(candidate))
        self.assertEqual(o.cohorts([candidate]), ([], []))

    def test_01_leader_is_not_daily_winner(self):
        a = dict.fromkeys(o.C["leader_weights"], 1)
        a.update(comparable=True, company_source=True, peer_source=True, risk_clear=True)
        self.assertEqual(o.industry_score(dict(a, price_return=-10)), 100)
        self.assertEqual(o.industry_score(dict(a, price_return=20)), 100)
        self.assertEqual(o.industry_score(dict(a, share=0)), 75)
        for name in ("technology", "peer_source", "risk_clear", "comparable"):
            self.assertIsNone(o.industry_score(dict(a, **{name: None})))

    def test_02_future_and_hot_are_distinct(self):
        flags = dict.fromkeys(["fading", *o.C["lanes"]], False)
        for k in o.C["lanes"]:
            self.assertEqual(o.lane(dict(flags, **{k: True})), k)
        self.assertEqual(o.lane(dict(flags, preparing=True, fading=True)), "fading")
        self.assertIsNone(o.lane(dict(flags, preparing=True, accelerating=None)))

    def test_03_only_one_breach(self):
        a = dict(gates="pass", other_rules=True, breaches=["day"],
                 first_breakout=True, intact=True, fading=False)
        self.assertTrue(o.expansion(**a))
        for change in (dict(gates="pending"), dict(other_rules=None), dict(fading=True),
                       dict(breaches=[]), dict(breaches=["day","ten"]),
                       dict(first_breakout=False), dict(intact=False), dict(breaches=["risk"])):
            self.assertFalse(o.expansion(**dict(a, **change)))

    def test_04_separate_volume_rules(self):
        self.assertTrue(o.phase_volume("base", recent3=90, prior5=100))
        self.assertFalse(o.phase_volume("near", v5=1.19))
        self.assertTrue(o.phase_volume("breakout", v5=1.5))
        self.assertTrue(o.phase_volume("pullback", v5=.8, breakout_v5=1.5,
                                       breakout_volume=100, after_volume=70))
        self.assertFalse(o.phase_volume("pullback", breakout_v5=1.5,
                                        breakout_volume=100, after_volume=71))
        self.assertIsNone(o.phase_volume("pullback", v5=1.8))

    def test_05_eight_observations(self):
        bars = [dict(prev=10+i, open=10+i, high=12+i, low=9+i, close=11+i,
                     market=-.01, sector=-.01, ma10=10+i, volume=12, amount=100+i)
                for i in range(10)]
        s = o.daily_signals(bars, support=13, late_support=None,
                            breakout_volume=100, after_volume=70)
        self.assertEqual(set(s), set(o.C["volume_checks"]))
        self.assertIsNone(o.volume_evidence("pullback", s))
        self.assertTrue(s["higher_lows"] and s["volume_hold"])
        self.assertFalse(s["amount_support"] or s["up_volume"])
        s["late_support"] = True
        self.assertEqual(o.volume_evidence("pullback", s), 6/8)
        self.assertEqual(o.volume_evidence("pullback", s, for_score=True), 5/7)
        self.assertTrue(o.daily_signals(bars, support=17, late_support=True,
                        restart=True, consolidation=70, pre_consolidation=90)["volume_hold"])
        with self.assertRaises(ValueError):
            o.daily_signals(bars[:-1], support=16, late_support=True)

    def test_06_verified_benefit(self):
        flags = dict.fromkeys(("profit_and_orders", "delivered_revenue", "validated",
                               "pilot", "indirect"), False)
        for name, grade in zip(flags, "SABCD"):
            self.assertEqual(o.benefit(dict(flags, **{name: True})), grade)
        self.assertIsNone(o.benefit({"validated": True}))
        self.assertIsNone(o.shadow_score(dict(sample(), benefit=dict(flags, indirect=True))))

    def test_07_heat_has_in_pool_resolution(self):
        x = dict(close=100, high60=110, low60=90, start=98, support=96, ma20=97, atr14=2,
                 amount=50, prior_amounts=[50]*120, prior_closes=[110]*60+[95]*60,
                 breadth_then=.7, breadth_now=.6, weaker_leaders=[False,True,False])
        a = o.congestion_inputs(**x)
        self.assertEqual(set(a), set(o.C["heat_inputs"]))
        self.assertEqual((a["overhead"], a["amount_rank"]), (.5, .5))
        self.assertGreater(o.heat(dict(a, stretch_atr=2)), o.heat(a))
        self.assertIsNone(o.congestion_inputs(**dict(x, support=101)))
        self.assertIsNone(o.congestion_inputs(**dict(x, atr14=0)))
        self.assertIsNone(o.heat(dict(a, leaders_weak=None)))

    def test_08_no_infinite_target(self):
        self.assertEqual(o.space(100,96,115)["ratio"], 3.75)
        self.assertAlmostEqual(o.space(100,88,120)["ratio"], 20/12)
        self.assertIsNone(o.space(100,96,None)["upside"])
        self.assertIsNone(o.space(100,100,110))
        self.assertIsNone(o.space(100,105,115))

    def test_09_verification_expiry(self):
        self.assertEqual(o.window("near"), (1,3))
        self.assertEqual(o.window("pullback"), (2,5))
        for k in ("base", "restart"):
            self.assertEqual(o.window(k), (3,10))
        self.assertEqual(o.window("event",15), (15,15))
        self.assertEqual(o.window("event",16), "long_term")
        self.assertIsNone(o.window("event"))

    def test_10_count_no_padding(self):
        cases = [dict(sample(), formal=True, market_permits=True, leader=True),
                 dict(sample("000002"), gate="pending"),
                 dict(sample("000003"), gate="excluded"),
                 dict(sample("000004"), research_ok=False, leader=True),
                 dict(sample("000005"), priority=True, overheated=True)]
        a = o.delivery(cases, market="green")
        self.assertEqual((a["unique"], a["shortfall"]), (2,8))
        self.assertEqual(a["groups"]["strength"], ["000005"])
        self.assertFalse(o.delivery(cases, market="grey")["groups"]["formal"])
        with self.assertRaises(ValueError):
            o.delivery([sample(), sample()])
        with self.assertRaises(ValueError):
            o.delivery([dict(sample(str(i)), formal=True, market_permits=True)
                        for i in range(2)], market="yellow")

    def test_scores_and_missing(self):
        self.assertEqual(sum(o.C["score_weights"].values()), 100)
        self.assertEqual(o.shadow_score(sample())["score"], 100)
        self.assertEqual(o.shadow_score(dict(sample(), phase="pullback", path="S"))["score"], 100)
        self.assertEqual(o.shadow_score(dict(sample(), sector=dict(
            trend=False, breadth=False, industry_driver=False)))["grade"], "A+")
        for key in ("signals", "space", "sector", "earnings"):
            self.assertIsNone(o.shadow_score(dict(sample(), **{key: {}})))
        for gate in ("excluded", "pending"):
            self.assertIsNone(o.shadow_score(dict(sample(), gate=gate)))

    def test_matched_cohorts(self):
        rows=[dict(sample(str(i)), J=85-i, patterns={"base":"pass" if i else "pending"})
              for i in range(4)]
        rows[0]["earnings"]["forward"]=False
        self.assertEqual(o.cohorts(rows), (["0","1","2"], ["1","2","3"]))
        self.assertEqual(o.score_pair(rows), o.cohorts(rows))
        rows[0]["space"]={}
        self.assertEqual(o.score_pair(rows), (["1","2","3"], ["1","2","3"]))
        self.assertIsNone(o.paired_excess(["0"],["1"],{"0":1}))
        self.assertIsNone(o.paired_excess([],[],{}))
        self.assertEqual(o.paired_excess(["0"],["1"],{"0":1,"1":4}),3)
        self.assertAlmostEqual(o.drawdown([100,110,99,104],3), .10)
        self.assertIsNone(o.drawdown([100,110,None,104],3))
        self.assertIsNone(o.drawdown([100,110,99],3))

    def test_generated_scope_and_versions(self):
        version=o.CONFIG["version"]
        for name in ["DOT","INTRADAY","WEEKEND","DATA_SCHEMA","EVOLUTION"]:
            doc=(Path(o.__file__).resolve().parents[1]/(name+".md")).read_text()
            self.assertTrue(doc.strip().endswith(f"<!-- END {name} {version} -->"))
            if name in ("DOT","INTRADAY"):
                for i in range(1,11):
                    self.assertEqual(doc.count(f"**{i:02d} "),1)
                self.assertNotIn("个股角色分为龙头（",doc)
            elif name=="WEEKEND":
                self.assertNotIn("### 十项核验表",doc)

    def test_upper_caps_exact_and_counterfactual(self):
        self.assertEqual(o.cap_breaches(5,8,12,20,8), [])
        self.assertEqual(o.cap_breaches(5.2,7,10,15,6), ["day"])
        self.assertEqual(o.cap_breaches(5.001,8,12.001,20,8), ["day","five"])
        self.assertEqual(o.cap_breaches(5,9,12,20,5,validated_n2=True), [])
        self.assertIsNone(o.cap_breaches(5,None,12,20,8))
        self.assertIsNone(o.heat(None))

    def test_minute_evidence_and_volume_consistency(self):
        bars = [(.01,.005,12,12)]*2+[(0,.01,10,11)]*3
        self.assertTrue(o.late_check(bars))
        self.assertIsNone(o.late_check(bars[:-1]))
        self.assertFalse(o.late_check([bars[0]] + [bars[-1]]*4))
        r = dict(sample(),phase="pullback")
        r["signals"]["volume_hold"]=False
        self.assertIsNone(o.shadow_score(r))

    def test_counterfactual_excluded_from_denominators(self):
        a = [dict(sample(), experiment_only=True),dict(sample("000002"),reference_only=True)]
        self.assertEqual(o.delivery(a)["unique"], 0)
        self.assertEqual(o.cohorts(a), ([],[]))
        self.assertEqual(o.score_pair(a), ([],[]))
        self.assertIsNone(o.shadow_score(a[0]))
