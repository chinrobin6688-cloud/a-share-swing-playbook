import argparse
import json
import os
import sys
import time
from datetime import timedelta
from .store import Store,dump
from .core import now
from .collector import Collector
from .api import serve

def main():
    p=argparse.ArgumentParser(description="Independent A-share market data collector")
    p.add_argument("--db",default=os.environ.get("MARKET_DATA_DB","market-data-local/market.sqlite3"))
    p.add_argument("--timeout",type=int,default=45)
    p.add_argument("--pause",type=float,default=2)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("init")
    s=sub.add_parser("snapshot"); s.add_argument("--universe-json"); s.add_argument("--probe",action="store_true"); s.add_argument("--pools",action="store_true")
    h=sub.add_parser("history"); h.add_argument("--code",required=True); h.add_argument("--start",required=True); h.add_argument("--end",required=True); h.add_argument("--period",choices=["daily","5m","15m","30m","60m"],default="daily"); h.add_argument("--adjustment",choices=["raw","qfq","hfq"],default="raw")
    b=sub.add_parser("backfill"); b.add_argument("--start",required=True); b.add_argument("--end",required=True)
    d=sub.add_parser("daily"); d.add_argument("--lookback",type=int,default=7)
    l=sub.add_parser("loop"); l.add_argument("--interval",type=int,default=300); l.add_argument("--universe-json"); l.add_argument("--pools",action="store_true")
    a=sub.add_parser("serve"); a.add_argument("--port",type=int,default=8765)
    sub.add_parser("probe")
    v=sub.add_parser("stability"); v.add_argument("--days",type=int,default=5)
    args=p.parse_args()
    if not (5<=args.timeout<=300 and 1<=args.pause<=60): p.error("timeout/pause outside safe range")
    if args.cmd=="serve": serve(args.db,args.port); return 0
    store=Store(args.db); c=Collector(store,args.timeout,args.pause)
    def universe():
        path=getattr(args,"universe_json",None)
        if path:
            with open(path,encoding="utf-8") as f: return json.load(f)
        return None
    if args.cmd=="init": result={"initialized":True}
    elif args.cmd in ("snapshot","probe"): result=c.snapshot(universe(),args.cmd=="probe" or args.probe,getattr(args,"pools",False))
    elif args.cmd=="stability":
        if not 1<=args.days<=90: p.error("days 1..90")
        result=store.stability(args.days)
    elif args.cmd=="history": result=c.backfill(args.code,args.start,args.end,args.adjustment,args.period)
    elif args.cmd=="backfill": result=c.batch(args.start,args.end)
    elif args.cmd=="daily":
        if not 1<=args.lookback<=30: p.error("lookback 1..30")
        t=now(); today=t.date(); end=today if t.hour>=19 else today-timedelta(days=1)
        result=c.batch((today-timedelta(days=args.lookback)).isoformat(),end.isoformat())
    elif args.cmd=="loop":
        if not 60<=args.interval<=3600: p.error("interval 60..3600 seconds")
        checked=None; allowed=False
        while True:
            t=now(); d=t.date().isoformat()
            if checked!=d:
                try: allowed=d in c.call("calendar","baostock",d,d); checked=d
                except Exception: allowed=False
            hhmm=t.strftime("%H:%M")
            if allowed and ("09:30"<=hhmm<="11:30" or "13:00"<=hhmm<="15:00"):
                try: print(dump(c.snapshot(universe(),False,args.pools)),flush=True)
                except Exception as e: print(dump({"error":type(e).__name__}),file=sys.stderr,flush=True)
            time.sleep(args.interval)
    print(dump(result))
    return 0
if __name__=="__main__":
    try: raise SystemExit(main())
    except (ValueError,RuntimeError) as e:
        print(dump({"error":str(e)}),file=sys.stderr); raise SystemExit(1)
