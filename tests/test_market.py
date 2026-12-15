import unittest
from dataclasses import replace
from tools.market import Index, Snapshot, raw, assess

up=Index(1,-.5,101,100,99,102)
good=Snapshot(up,up,55)
history=[good,good]

class Market(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(assess(good,history),('绿',3))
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
        self.assertEqual(raw(Snapshot(replace(weak,price=92),up,75)),'红')
    def test_no_mixed_indices(self):
        weak=replace(up,price=98,ma=99,old_ma=101,peak=102)
        volatile=replace(up,peak=115)
        self.assertEqual(raw(Snapshot(weak,volatile,80)),'橙')
    def test_low_remains(self):
        self.assertEqual(assess(replace(good,sh=replace(up,low=-1.5)),history),('橙',0))
    def test_breadth(self):
        for w,c in [(25,'橙'),(25.01,'黄'),(49.99,'黄'),(50,'绿')]:
            self.assertEqual(raw(replace(good,breadth=w)),c)
    def test_no_loosening_prior_rule(self):
        self.assertEqual(raw(Snapshot(up,replace(up,price=100),49)),'橙')
        self.assertEqual(assess(Snapshot(up,replace(up,price=100),60),history),('黄',1))
    def test_missing(self):
        for w in (None,'nan',False,-1,101):
            self.assertEqual(assess(replace(good,breadth=w),history),('灰',0))
        self.assertEqual(assess(good,[good]),('灰',0))
    def test_partial_emergency(self):
        self.assertEqual(assess(Snapshot(sh=Index(change=-3)),[]),('红',0))
        self.assertEqual(assess(Snapshot(breadth=19),[]),('橙',0))
    def test_cooling(self):
        danger=replace(good,breadth=10)
        for prior in ([good,danger],[danger,good]):
            self.assertEqual(assess(good,prior),('橙',0))
        self.assertEqual(assess(good,history,earlier_alert=True),('橙',0))
        self.assertEqual(assess(good,history),('绿',3))
