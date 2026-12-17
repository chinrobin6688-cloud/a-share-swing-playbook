import unittest
import tempfile
import threading
import urllib.request
import urllib.error
import json
from datetime import datetime
from pathlib import Path
from http.server import ThreadingHTTPServer
from market_data.core import TZ,quote,assess,compare,code,valid_bar
from market_data.store import Store
from market_data.collector import Collector
from market_data.api import handler

T=datetime(2026,12,17,14,30,tzinfo=TZ)
def q(c="600000",p=11,source="eastmoney",**kwargs):
    r={"代码":c,"名称":"sample","最新价":p,"昨收":10,"成交量":100,"成交额":10000,
       "行情时间":T.isoformat(),"交易状态":"正常交易","涨停价":11,"跌停价":9,"limit_applicable":True}
    r.update(kwargs)
    return quote(r,source,T,100)
class Core(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(code("sh.600000"),"600000")
        self.assertIsNone(code("sh000001")); self.assertIsNone(code("920001"))
    def test_complete(self):
        a=assess([q(),q("000001",9)],["600000","000001"],T,universe_verified=True)
        self.assertEqual((a["quality"],a["W"],a["U"],a["L"]),("complete",.5,1,1))
    def test_missing_and_duplicate(self):
        for rows in ([q()],[q(),q()]):
            a=assess(rows,["600000","000001"],T,universe_verified=True)
            self.assertIsNone(a["W"]); self.assertEqual(a["quality"],"partial")
    def test_unverified_time_status_limits(self):
        a=assess([q(行情时间="14:30:00",交易状态="")],["600000"],T,universe_verified=True)
        self.assertIsNone(a["W"]); self.assertIsNone(a["U"])
        self.assertEqual(a["proxy_breadth"]["W"],1)
        a=assess([q(limit_applicable=None)],["600000"],T,universe_verified=True)
        self.assertEqual(a["W"],1); self.assertIsNone(a["U"])
    def test_independent_denominator(self):
        self.assertIsNone(assess([q()],None,T)["coverage"])
        self.assertIsNone(assess([q()],["600000"],T)["W"])
    def test_units_and_comparison(self):
        self.assertEqual(q()["volume_shares"],10000)
        self.assertEqual(compare([q()],[q(p=10.98,source="sina")])["agreement"],0)
        self.assertIsNone(compare([q()],[q(行情时间="14:30")])["agreement"])
    def test_flat_and_invalid(self):
        a=assess([q(p=10)],["600000"],T,universe_verified=True)
        self.assertIsNone(a["W"]); self.assertEqual(a["breadth"]["flat"],1)
        self.assertFalse(valid_bar(dict(open=10,high=9,low=8,close=10,volume_shares=1,amount_cny=10)))
class Storage(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.path=Path(self.temp.name)/"test.db"; self.s=Store(self.path)
    def tearDown(self): self.temp.cleanup()
    def test_snapshot_and_api(self):
        a=assess([q()],["600000"],T,universe_verified=True)
        i=self.s.snapshot({"observed_at":T.isoformat(),"provider":"test","audit":a},[q()])
        self.assertEqual(self.s.get_snapshot()["id"],i)
        token="x"*32
        srv=ThreadingHTTPServer(("127.0.0.1",0),handler(Store(self.path,readonly=True),token))
        th=threading.Thread(target=srv.serve_forever,daemon=True); th.start()
        url="http://127.0.0.1:"+str(srv.server_port)
        def get(path,auth=True):
            req=urllib.request.Request(url+path,headers={"Authorization":"Bearer "+token} if auth else {})
            with urllib.request.urlopen(req,timeout=3) as r: return json.load(r)
        try:
            with self.assertRaises(urllib.error.HTTPError) as ctx: get("/health",False)
            self.assertEqual(ctx.exception.code,401)
            self.assertEqual(get("/v1/quotes?codes=600000")["rows"][0]["price"],11)
            self.assertEqual(get("/v1/market")["audit"]["W"],1)
            with self.assertRaises(urllib.error.HTTPError): get("/v1/quotes?limit=9999")
        finally: srv.shutdown(); srv.server_close(); th.join()
    def test_fallback_and_no_merge(self):
        from market_data.core import now,stamp
        t=now()
        def run(op,*args):
            if op=="universe": return {"date":t.date().isoformat(),"codes":["600000"],"verified":False}
            if args[0]=="eastmoney": raise RuntimeError("fixture")
            a=q(source="sina"); a["quote_at"]=stamp(t)
            return {"rows":[a],"observed_at":stamp(t),"provider":"sina"}
        result=Collector(self.s,pause=0,runner=run).snapshot()
        self.assertEqual(result["provider"],"sina")
        self.assertIsNone(result["audit"]["W"])
        self.assertTrue(any(not a["ok"] for a in self.s.sources()))
    def test_stability_empty_and_failure(self):
        self.assertIsNone(self.s.stability()["median_coverage"])
        self.s.attempt("spot","sina",True,1,"fixture")
        self.s.attempt("spot","sina",False,2,"fixture")
        r=self.s.stability()
        self.assertEqual(r["attempts_by_source"][0]["response_rate"],.5)
        self.assertIsNone(r["quote_agreement"])
    def test_bars_and_asof(self):
        b={"code":"600000","period":"daily","adjustment":"raw","ts":"2026-12-01","source":"baostock","retrieved_at":"2026-12-02T18:00:00+08:00","close":10}
        self.s.bars([b,{**b,"retrieved_at":"2026-12-03T18:00:00+08:00","close":11}])
        self.assertEqual(self.s.history("600000","daily","raw","2026-12-01","2026-12-01","baostock")[0]["close"],11)
        self.assertEqual(self.s.history("600000","daily","raw","2026-12-01","2026-12-01","baostock",as_of=b["retrieved_at"])[0]["close"],10)
if __name__=="__main__": unittest.main()
