"""Adapters; network calls are isolated by the collector with a hard deadline."""
from contextlib import contextmanager
from datetime import datetime
from .core import code, exchange, number, quote, stamp, now, day, valid_bar

def _method(lib,*names):
    for n in names:
        f=getattr(lib,n,None)
        if callable(f): return f
    raise RuntimeError("installed package does not expose required method")

def spot(source):
    import akshare as ak
    if source=="eastmoney":
        df=_method(ak,"stock_zh_a_spot_em")()
        multiplier=100  # Eastmoney spot documented in lots
    elif source=="sina":
        df=_method(ak,"stock_zh_a_spot_sina","stock_zh_a_spot")()
        multiplier=1  # Sina spot documented in shares
    else: raise ValueError("unsupported spot source")
    t=now()
    if not {"代码","名称","最新价","昨收","成交量","成交额"}<=set(df.columns):
        raise RuntimeError("unexpected spot schema")
    rows=[quote(r,source,t,multiplier) for r in df.to_dict("records")]
    return {"rows":[r for r in rows if r],"observed_at":stamp(t),
            "provider":source,"timestamp_note":"quote_at only when source supplied full timestamp; observed_at is not quote_at"}

@contextmanager
def _bao():
    import baostock as bs
    lg=bs.login()
    if lg.error_code!="0": raise RuntimeError("BaoStock login failed: "+lg.error_code)
    try: yield bs
    finally: bs.logout()

def _records(rs):
    if rs.error_code!="0": raise RuntimeError("BaoStock query failed: "+rs.error_code)
    out=[]
    while rs.next(): out.append(dict(zip(rs.fields,rs.get_row_data())))
    if rs.error_code!="0": raise RuntimeError("BaoStock incomplete response")
    return out

def calendar(start,end):
    with _bao() as bs:
        return [r["calendarDate"] for r in _records(bs.query_trade_dates(start_date=start,end_date=end)) if r["isTradingDay"]=="1"]

def universe(date):
    with _bao() as bs:
        rows=_records(bs.query_all_stock(day=date))
    # BaoStock daily security list may lag intraday or be incomplete. Never self-certify full scope.
    return {"date":date,"codes":sorted({c for r in rows if (c:=code(r["code"]))}),
            "source":"baostock.query_all_stock","verified":False,"note":"daily provider universe; independent scope reference, not official completeness certification"}

def _bar(r,c,source,adjustment,period):
    b={"code":c,"ts":str(r.get("date") or r.get("日期") or r.get("时间")),
       "period":period,"adjustment":adjustment,"source":source,"retrieved_at":stamp(),
       "open":number(r.get("open",r.get("开盘"))),"high":number(r.get("high",r.get("最高"))),
       "low":number(r.get("low",r.get("最低"))),"close":number(r.get("close",r.get("收盘"))),
       "volume_shares":number(r.get("volume",r.get("成交量"))),
       "amount_cny":number(r.get("amount",r.get("成交额"))),
       "prev_close":number(r.get("preclose")),"status":{"1":"trading","0":"suspended"}.get(r.get("tradestatus"),"unknown")}
    if source=="eastmoney" and b["volume_shares"] is not None: b["volume_shares"]*=100
    if period!="daily" and r.get("time"):
        s=str(r["time"])
        b["ts"]=datetime.strptime(s[:14],"%Y%m%d%H%M%S").isoformat()
    elif period!="daily":
        b["ts"]=datetime.fromisoformat(b["ts"]).isoformat()
    else: b["ts"]=day(b["ts"][:10])
    if not valid_bar(b): raise RuntimeError("invalid OHLC/volume/amount for "+c)
    return b

def history(source,c,start,end,adjustment="raw",period="daily"):
    if source=="baostock":
        flag={"raw":"3","qfq":"2","hfq":"1"}[adjustment]
        freq={"daily":"d","5m":"5","15m":"15","30m":"30","60m":"60"}[period]
        fields="date,code,open,high,low,close,preclose,volume,amount,tradestatus" if period=="daily" else "date,time,code,open,high,low,close,volume,amount"
        with _bao() as bs:
            rows=_records(bs.query_history_k_data_plus(exchange(c)+"."+c,fields,start_date=start,end_date=end,frequency=freq,adjustflag=flag))
    elif source=="eastmoney":
        import akshare as ak
        adj="" if adjustment=="raw" else adjustment
        if period=="daily":
            df=_method(ak,"stock_zh_a_hist_em","stock_zh_a_hist")(symbol=c,period="daily",start_date=start.replace("-",""),end_date=end.replace("-",""),adjust=adj)
        else:
            df=_method(ak,"stock_zh_a_hist_min_em")(symbol=c,period=period[:-1],start_date=start+" 09:30:00",end_date=end+" 15:00:00",adjust=adj)
        rows=df.to_dict("records")
    else: raise ValueError("unsupported history source")
    return [_bar(r,c,source,adjustment,period) for r in rows]

def daily_batch(date):
    with _bao() as bs:
        rows=_records(_method(bs,"query_daily_history_k_AStock")(date=date))
    return [_bar(r,c,"baostock","raw","daily") for r in rows if (c:=code(r["code"]))]

def pools(date):
    import akshare as ak
    result={}
    for key,n in (("upper","stock_zt_pool_em"),("lower","stock_zt_pool_dtgc_em")):
        df=_method(ak,n)(date=date.replace("-",""))
        if "代码" not in df.columns: raise RuntimeError("unknown pool schema")
        result[key]=sorted({c for v in df["代码"] if (c:=code(v))})
    return {"date":date,"source":"eastmoney","observed_at":stamp(),
            "scope":"vendor pools, not proven same universe/status/time; counts not strict U/L",
            "upper":result["upper"],"lower":result["lower"]}

OPERATIONS={"spot":spot,"calendar":calendar,"universe":universe,"history":history,"daily_batch":daily_batch,"pools":pools}
