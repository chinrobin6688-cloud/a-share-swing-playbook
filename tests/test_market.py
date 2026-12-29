import unittest
from dataclasses import replace
from tools.market import Index, Snapshot, raw, assess

up=Index(1,-.5,101,100,99,102)
good=Snapshot(up,up,55,down=10)
history=[good,good]

class Market(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(assess(good,history),('绿',4))
    def test_crash_despite_stocks_up(self):
        for key in ('sh','all_share'):
            s=replace(good,**{key:replace(up,change=-3,low=-3)})
            self.assertEqual(assess(s,history),('红',0))
    def test_joint_crash(self):
        s=Snapshot(up,replace(up,change=-2,low=-2),20)
        self.assertEqual(raw(s),'红')
        self.assertEqual(raw(replace(s,breadth=20.01)),'橙')
    def test_rebound_in_downtrend(self):
        weak=replace(up,price=93,ma=96,old_ma=99,peak=100)
        self.assertEqual(raw(Snapshot(weak,up,75)),'橙')
        self.assertEqual(assess(Snapshot(weak,up,75),history),('橙',1))
        self.assertEqual(raw(Snapshot(replace(weak,price=92),up,75)),'红')
    def test_no_mixed_indices(self):
        weak=replace(up,price=98,ma=99,old_ma=101,peak=102)
        volatile=replace(up,peak=115)
        self.assertEqual(raw(Snapshot(weak,volatile,80)),'橙')
    def test_low_without_confirmation(self):
        self.assertEqual(assess(replace(good,sh=replace(up,low=-1.5)),history),('橙',1))
    def test_breadth(self):
        for w,c in [(25,'橙'),(25.01,'黄'),(49.99,'黄'),(50,'绿')]:
            self.assertEqual(raw(replace(good,breadth=w)),c)
    def test_no_loosening_prior_rule(self):
        self.assertEqual(raw(Snapshot(up,replace(up,price=100),49)),'橙')
        self.assertEqual(assess(Snapshot(up,replace(up,price=100),60),history),('黄',2))
    def test_missing_counts_vs_core(self):
        # Count-only missing with valid indices allows limited-gray proxy trial (1).
        for w in (None,'nan',False,-1,101):
            self.assertEqual(assess(replace(good,breadth=w),history),('受限灰',1))
        # Missing core index fields strictly block entries.
        self.assertEqual(assess(Snapshot(breadth=55),history),('灰',0))
        self.assertEqual(assess(good,[]),('灰',0))
    def test_partial_emergency(self):
        self.assertEqual(assess(Snapshot(sh=Index(change=-3)),[]),('红',0))
        self.assertEqual(assess(Snapshot(breadth=19),[]),('橙',1))
    def test_one_day_recovery(self):
        danger=replace(good,breadth=10)
        # 2 sessions ago orange, latest completed session good -> recovered!
        self.assertEqual(assess(good,[danger,good]),('绿',4))
        # Latest completed session orange -> capped at yellow (2)
        self.assertEqual(assess(good,[good,danger]),('黄',2))
        # Latest completed session red -> orange (0)
        red_day=replace(good,sh=replace(up,change=-3,low=-3))
        self.assertEqual(assess(good,[good,red_day]),('橙',0))
        self.assertEqual(assess(good,history,earlier_alert=True),('橙',0))
        self.assertEqual(assess(good,history),('绿',4))

    def test_intraday_recovery_and_close(self):
        low=replace(good,sh=replace(up,low=-1.5))
        healed=replace(low,prior15=low,clean_window=True)
        self.assertEqual(raw(healed),'橙')
        self.assertEqual(assess(healed,history),('黄',2))
        self.assertEqual(assess(healed,[good,healed]),('黄',2))
        self.assertEqual(assess(good,[healed,good]),('绿',4))
        self.assertEqual(assess(healed,[good,low]),('黄',2))
        self.assertEqual(assess(healed,[]),('灰',0))

    def test_breadth_or_emotion_can_recover(self):
        a=replace(good,breadth=45,down=None,earlier='橙')
        b=replace(a,prior15=a,clean_window=True)
        self.assertEqual(assess(b,history),('黄',2))
        for x in (replace(b,clean_window=False),replace(b,prior15=None),
                  replace(b,breadth=44.99),replace(b,prior15=replace(a,breadth=44.99)),
                  replace(b,sh=replace(up,low=-1,change=-1)),
                  replace(b,all_share=replace(up,price=97,old_ma=101)),
                  replace(b,breadth=None),
                  replace(b,sh=replace(up,low=-1.51))):
            self.assertEqual(assess(x,history)[0],'橙')
        self.assertEqual(assess(replace(b,earlier='红'),history),('橙',0))
        self.assertEqual(assess(replace(b,sh=replace(up,low=-3,change=-3)),history),('红',0))

    def test_red_floor_and_fresh_lows(self):
        prev=replace(good,sh=replace(up,low=-3))
        now=replace(good,sh=replace(up,low=-3),prior15=prev,clean_window=True)
        self.assertEqual(assess(now,history),('橙',0))
        for low,new in [(-1.6,-1.7),(-1.6,-1.5)]:
            prev=replace(good,sh=replace(up,low=low))
            now=replace(good,sh=replace(up,low=new),prior15=prev,clean_window=True)
            self.assertEqual(assess(now,history),('橙',1))

    def test_emotion_boundaries(self):
        s=replace(good,breadth=44.99,down=30,up=40,prev_down=0)
        self.assertEqual(raw(s),'橙')
        self.assertEqual(assess(s,history),('橙',0))  # extreme E strictly blocks new entries
        self.assertEqual(raw(replace(s,up=0)),'橙')
        self.assertEqual(raw(replace(s,up=41)),'黄')
        self.assertEqual(raw(replace(s,prev_down=8)),'黄')
        self.assertEqual(raw(replace(s,prev_down=None)),'受限灰')
        self.assertEqual(raw(replace(s,down=None,breadth=45)),'黄')
        self.assertEqual(assess(good,[s,good]),('绿',4))
        self.assertEqual(assess(good,[good,s]),('黄',2))
        self.assertEqual(assess(replace(s,earlier='橙',prior15=good,clean_window=True),history),('橙',0))
