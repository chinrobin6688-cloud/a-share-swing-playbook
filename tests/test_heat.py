import unittest
from copy import deepcopy
from tools.heat import board,path

def make(n=1):
    d=dict(date='2026-12-15',board='行业甲',phase='close',verified=True,shared=True,
           count=6,pct=2,benchmark=.5,amount_ratio=1.1,members=[])
    for i in range(6):
        c=11 if i<n else (10.4 if i<4 else 9.9)
        d['members'].append(dict(code=f'{i:06}',close=c,upper=11,pct=round(10*(c-10),2)))
    return d

def pair(n=1,prior=0):
    return dict(make(prior),date='2026-12-14'),make(n)

def stock():
    return dict(code='000003',board='行业甲',linked=True,
                d=dict(date='2026-12-15',pct=4,sector_pct=2,vol_ratio=1.6,high=10.5,low=10,close=10.4,ma5=10.2),
                y=dict(date='2026-12-14',pct=2,sector_pct=1,vol_ratio=1.8,high=10.1,low=9.7,close=10),
                event=dict(verified=True,offset=3,source='模拟公告',link_evidence='模拟产品',invalid_if='取消'))

class Heat(unittest.TestCase):
    def test_board(self):
        for n,m,want in [(0,0,'无涨停'),(0,2,'仅昨日涨停'),(1,0,'新出现'),(2,1,'连续活跃')]:
            with self.subTest(n=n,m=m):
                self.assertEqual(board(*pair(n,m))['reason'],want)
    def test_broken(self):
        y,d=pair(0)
        d['members'][0].update(high=11,close=10.99,pct=9.9)
        self.assertEqual(board(y,d)['status'],'exclude')
    def test_resealed(self):
        y,d=pair()
        d['members'][0].update(broken_times=1,upper='11.00')
        d['members'].append(deepcopy(d['members'][0]))
        self.assertEqual(board(y,d)['d'],['000000'])
    def test_conflict(self):
        y,d=pair()
        d['members'].append(dict(d['members'][0],close=10.8))
        self.assertEqual(board(y,d)['status'],'unknown')
    def test_incomplete(self):
        for k,v in [('verified',False),('phase','live'),('count',7),('board','甲乙'),('date','2026-12-14'),('shared',None)]:
            y,d=pair()
            d[k]=v
            self.assertEqual(board(y,d)['status'],'unknown',k)
    def test_no_limit(self):
        y,d=pair()
        d['members'][0]['upper']=None
        self.assertEqual(board(y,d)['status'],'unknown')
    def test_independent(self):
        y,d=pair()
        self.assertEqual(board(y,dict(d,shared=False))['status'],'exclude')
    def test_peers(self):
        y,d=pair()
        for i in [1,2]: d['members'][i].update(pct=2,close=10.2)
        self.assertEqual(board(y,d)['reason'],'单股封板缺乏跟涨')
    def test_breadth(self):
        y,d=pair(2)
        self.assertEqual(board(y,dict(d,pct=-1))['reason'],'联动不足')
        self.assertEqual(board(y,d)['points'],10)
    def test_no_bypass(self):
        for s in [stock(), self.future()]:
            self.assertEqual(path(board(*pair(0,2)),s),'板块未通过')
    def test_hot(self):
        passed=board(*pair())
        s=stock()
        self.assertEqual(path(passed,s),'近期热门·D')
        self.assertEqual(path(passed,dict(s,code='999999')),'不在板块或关联未核实')
        s['d']['vol_ratio']=1.1
        s['y']['pct']=4
        self.assertEqual(path(passed,s),'近期热门·Y')
        s['d'].update(close=9.8,low=9.7)
        self.assertEqual(path(passed,s),'缺乏个股热度')
    def future(self):
        s=stock()
        s['d']['vol_ratio']=1.2
        return s
    def test_future(self):
        for i in [0,1,5,6]:
            s=self.future()
            s['event']['offset']=i
            self.assertEqual(path(board(*pair()),s),'未来事件' if 1<=i<=5 else '缺乏个股热度')
    def test_future_invalid(self):
        for k,v in [('verified',False),('source',''),('invalid_if',''),('link_evidence','')]:
            s=self.future()
            s['event'][k]=v
            self.assertEqual(path(board(*pair()),s),'缺乏个股热度')
    def test_no_market_response(self):
        s=self.future()
        s['d']['vol_ratio']=.7
        self.assertEqual(path(board(*pair()),s),'缺乏个股热度')
        self.assertEqual(path(board(*pair()),dict(s,pullback=True)),'未来事件')
