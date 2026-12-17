"""Token-protected read-only JSON API. Bind loopback; HTTPS reverse proxy required for remote clients."""
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from .core import code, day, quote_time, stamp, now
from .store import Store, dump

def handler(store,token):
    if len(token)<32: raise ValueError("MARKET_DATA_TOKEN must contain at least 32 characters")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass  # never log credentials or query parameters
        def send_json(self,status,data):
            raw=dump(data).encode("utf-8")
            self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff"); self.end_headers(); self.wfile.write(raw)
        def do_GET(self):
            auth=self.headers.get("Authorization","")
            if not hmac.compare_digest(auth.encode(),("Bearer "+token).encode()):
                self.send_json(401,{"error":"unauthorized"}); return
            try:
                if len(self.path)>4096: raise ValueError("request too long")
                u=urlsplit(self.path); p=parse_qs(u.query,max_num_fields=20)
                def get(k,default=None):
                    a=p.get(k,[])
                    if len(a)>1: raise ValueError("duplicate parameter")
                    return a[0] if a else default
                def integer(k,default,lo,hi):
                    v=int(get(k,str(default)))
                    if not lo<=v<=hi: raise ValueError("out of bounds")
                    return v
                if u.path=="/health":
                    s=store.get_snapshot()
                    self.send_json(200,{"service":"market-data","version":"0.1.0","latest":s["observed_at"] if s else None,"quality":s["audit"]["quality"] if s else "empty"}); return
                if u.path in ("/v1/market","/v1/quotes","/v1/limits"):
                    i=get("snapshot_id"); at=get("at")
                    if i and at: raise ValueError("choose snapshot_id or at")
                    if at and not quote_time(at): raise ValueError("invalid timestamp")
                    s=store.get_snapshot(int(i) if i else None,stamp(quote_time(at)) if at else None)
                    if not s: self.send_json(404,{"error":"no snapshot"}); return
                    age=(now()-quote_time(s["observed_at"])).total_seconds()
                    meta={"snapshot_id":s["id"],"observed_at":s["observed_at"],"source":s["provider"],"age_seconds":age,
                          "live_usable":s["audit"]["quality"]=="complete" and 0<=age<=60,
                          "historical_only":age>60,"quality":s["audit"]["quality"]}
                    if u.path=="/v1/market": data={**meta,"audit":s["audit"],"comparison":s.get("comparison"),"universe":s.get("universe")}
                    elif u.path=="/v1/limits": data={**meta,"U":s["audit"]["U"],"L":s["audit"]["L"],"vendor_pools":s.get("pools")}
                    else:
                        codes=get("codes"); cs=codes.split(",") if codes else None
                        if cs and (len(cs)>100 or any(code(c)!=c for c in cs)): raise ValueError("invalid codes")
                        limit=integer("limit",500,1,1000); offset=integer("offset",0,0,100000)
                        rows=store.quotes(s["id"],cs,limit,offset)
                        data={**meta,"rows":rows,"limit":limit,"offset":offset,"next_offset":offset+len(rows) if len(rows)==limit else None}
                    self.send_json(200,data); return
                if u.path=="/v1/history":
                    c=get("code"); period=get("period","daily"); adj=get("adjustment","raw"); source=get("source","baostock")
                    start=day(get("start","")); end=day(get("end","")); as_of=get("as_of")
                    if not c or code(c)!=c or period not in ("daily","5m","15m","30m","60m") or adj not in ("raw","qfq","hfq") or source not in ("baostock","eastmoney") or start>end: raise ValueError("invalid history params")
                    if as_of and not quote_time(as_of): raise ValueError("invalid as_of")
                    rows=store.history(c,period,adj,start,end,source,integer("limit",10000,1,10000),stamp(quote_time(as_of)) if as_of else None)
                    self.send_json(200,{"rows":rows,"source":source,"adjustment":adj,"period":period,"coverage":"not certified","point_in_time_warning":"current qfq is not automatically valid for historical backtests; as_of filters retrieval not corporate-action availability"}); return
                if u.path=="/v1/stability":
                    self.send_json(200,store.stability(integer("days",5,1,90))); return
                if u.path=="/v1/sources":
                    self.send_json(200,{"attempts":store.sources(integer("limit",100,1,500))}); return
                self.send_json(404,{"error":"not found"})
            except (ValueError,TypeError,OverflowError): self.send_json(400,{"error":"invalid request"})
            except Exception: self.send_json(503,{"error":"data unavailable"})
    return Handler

def serve(path,port=8765):
    token=os.environ.get("MARKET_DATA_TOKEN","")
    store=Store(path,readonly=True)
    server=ThreadingHTTPServer(("127.0.0.1",port),handler(store,token))
    try: server.serve_forever()
    finally: server.server_close()
