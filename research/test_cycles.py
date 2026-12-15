"""Run from the project root with python -m unittest research.test_cycles."""
import unittest
import pandas as pd
import numpy as np
from research.cycles import study, stats, switch_stress

def series():
    c = np.arange(100.,180.)
    return pd.DataFrame(dict(open=c-.5,close=c,low=c-1,high=c+1),
                        index=pd.bdate_range('2013-01-04',periods=len(c)))

class Study(unittest.TestCase):
    def test_forward_window(self):
        t=series()
        s=study(t,t)
        self.assertAlmostEqual(s.r10.iloc[40],150/140.5-1)
        self.assertAlmostEqual(s.l10.iloc[40],140/140.5-1)
        self.assertTrue(s.r10.iloc[-10:].isna().all())
        self.assertEqual(stats(s,s.index==s.index)[0],70)

    def test_no_lookahead(self):
        t=series()
        u=t.copy()
        u.iloc[42:]*=.5
        cols=['up','down','weak','shock','red','block','fast','price_break','trend_start']
        pd.testing.assert_frame_equal(study(t,t)[cols].iloc[:42],study(t,u)[cols].iloc[:42])

    def test_cooldown(self):
        t=series()
        t.loc[t.index[40],'low']=130
        s=study(t,t)
        self.assertEqual(list(s.block.iloc[39:43]),[False,True,True,False])

    def test_constant_exposure(self):
        t=series()
        s=study(t,t)
        s['block']=False
        a,b,c=switch_stress(s,t)
        self.assertEqual(a[1:],c[1:])
        self.assertEqual(b[-1],0)
