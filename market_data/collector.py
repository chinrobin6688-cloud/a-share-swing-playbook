import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from .core import now, stamp, quote_time, assess, compare, code, day
from .store import dump

class Collector:
    def __init__(self,store,timeout=45,pause=2,runner=None):
        self.store=store; self.timeout=timeout; self.pause=pause; self.runner=runner
    def call(self,op,source,*args):
        started=time.monotonic()
        try:
            if self.runner: result=self.runner(op,*args)
            else:
                p=subprocess.run([sys.executable,"-m","market_data.worker"],input=dump([op,*args]),
                                 text=True,capture_output=True,timeout=self.timeout,check=True)
                result=json.loads(p.stdout)
            self.store.attempt(op,source,True,time.monotonic()-started,"response received; quality checked separately")
            return result
        except Exception as e:
            # no secrets/raw responses in logs
            self.store.attempt(op,source,False,time.monotonic()-started,type(e).__name__)
            raise
        finally:
            if self.pause: time.sleep(self.pause)
    def snapshot(self,universe=None,probe=False,with_pools=False):
        # universe supplied by operator only with dated evidence; never infer denominator from same quotes.
        d=now().date().isoformat()
        if universe is None:
            try: universe=self.call("universe","baostock",d)
            except Exception: universe={}
        if universe.get("date")!=d: universe={}
        expected=universe.get("codes")
        if expected is not None:
            if not isinstance(expected,list) or not expected or any(code(c)!=c for c in expected) or len(set(expected))!=len(expected):
                raise ValueError("invalid universe codes")
        verified=bool(universe.get("verified") is True and universe.get("source") and universe.get("evidence_url"))
        available=[]
        for source in ("eastmoney","sina"):
            try:
                result=self.call("spot",source,source)
                t=quote_time(result["observed_at"])
                if not t or t.date().isoformat()!=d: raise ValueError("invalid snapshot observation time")
                rows=result.pop("rows")
                if not rows: raise ValueError("empty quote response")
                audit=assess(rows,expected,t,universe_verified=verified)
                result.update(audit=audit,universe=universe)
                available.append((result,rows))
                if audit["quality"]=="complete" and not probe: break
            except Exception as e:
                self.store.attempt("spot_quality",source,False,0,type(e).__name__)
        if not available: raise RuntimeError("all spot sources failed; no fabricated snapshot")
        # never merge cross-source quotes; keep complete primary or best coverage whole response
        available.sort(key=lambda a:(a[0]["audit"]["quality"]=="complete",
                       a[0]["audit"]["coverage"] if a[0]["audit"]["coverage"] is not None else -1,
                       -len(a[0]["audit"]["stale_or_unverified_time"]),a[0]["audit"]["valid"]),reverse=True)
        result,rows=available[0]
        result["comparison"]=compare(*[a[1] for a in available]) if len(available)==2 else None
        if result["comparison"] and result["comparison"]["disagreements"]:
            result["audit"].update(quality="partial",W=None,breadth=None,U=None,L=None)
            result["audit"]["cross_source_conflict"]=True
        result["pools"]=None
        if with_pools:
            try: result["pools"]=self.call("pools","eastmoney",d)
            except Exception: pass
        result["id"]=self.store.snapshot(result,rows)
        return result
    def backfill(self,c,start,end,adjustment="raw",period="daily"):
        if not c or code(c)!=c or day(start)>day(end) or end>=now().date().isoformat():
            raise ValueError("invalid code/range; historical end must precede today")
        # whole requested series per source; no false guarantee of completeness.
        days=set(self.call("calendar","baostock",start,end))
        if not days: return {"status":"no_trading_days","code":c}
        for source in ("baostock","eastmoney"):
            try:
                rows=self.call("history",source,source,c,start,end,adjustment,period)
                keys=[b["ts"] for b in rows]
                if not rows or len(keys)!=len(set(keys)) or any(b["ts"][:10] not in days for b in rows):
                    raise ValueError("empty/duplicate/out-of-calendar history")
                self.store.bars(rows)
                missing=sorted(days-{b["ts"][:10] for b in rows})
                result={"code":c,"source":source,"rows":len(rows),"missing_dates":missing,
                        "status":"partial" if missing or period!="daily" else "date_coverage_complete",
                        "note":"missing dates may precede listing or be suspended; intraday bar coverage not certified"}
                self.store.checkpoint("history:"+c+":"+period+":"+adjustment+":"+start+":"+end,result)
                if not missing or source=="eastmoney": return result
            except Exception as e:
                self.store.attempt("history_quality",source,False,0,type(e).__name__)
        return {"code":c,"status":"partial_or_failed","note":"inspect source attempts and retained data"}
    def batch(self,start,end):
        today=now()
        if day(start)>day(end) or end>today.date().isoformat() or (end==today.date().isoformat() and today.hour<19):
            raise ValueError("use past dates or today after 19:00 Beijing")
        days=self.call("calendar","baostock",start,end)
        out=[]
        for d in days:
            key="daily_batch:"+d
            old=self.store.checkpoint(key)
            if old and old.get("status")=="provider_coverage_complete": out.append(old); continue
            try:
                u=self.call("universe","baostock",d)
                rows=self.call("daily_batch","baostock",d)
                codes=[b["code"] for b in rows]
                if not rows or len(set(codes))!=len(codes) or any(b["ts"]!=d for b in rows): raise ValueError("bad batch")
                self.store.bars(rows)
                expected=set(u["codes"])
                missing=sorted(expected-set(codes)); extra=sorted(set(codes)-expected)
                result={"date":d,"rows":len(rows),"expected":len(expected),"missing":missing,"extra":extra,
                        "status":"provider_coverage_complete" if expected and not missing and not extra else "partial",
                        "note":"BaoStock provider universe, not independently certified full exchange universe"}
            except Exception as e: result={"date":d,"status":"failed","reason":type(e).__name__}
            self.store.checkpoint(key,result); out.append(result)
        return out
