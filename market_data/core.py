import math
import re
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")

def now():
    return datetime.now(TZ)

def stamp(t=None):
    return (t or now()).astimezone(TZ).isoformat(timespec="seconds")

def number(v):
    try:
        n = float(v)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def code(v):
    s = str(v).strip().lower().replace(".", "")
    prefix = s[:2] if s.startswith(("sh", "sz")) else None
    if prefix:
        s = s[2:]
        if (prefix == "sh" and not s.startswith("6")) or (prefix == "sz" and s.startswith("6")):
            return None
    if not re.fullmatch(r"(?:60[0135]|688|00[0123]|30[01])\d{3}", s):
        return None
    return s

def exchange(c):
    if not c or code(c) != c:
        raise ValueError("invalid A-share code")
    return "sh" if c.startswith("6") else "sz"

def day(v):
    return date.fromisoformat(v).isoformat()

def quote_time(v):
    # Time-only values are not evidence of a date.
    try:
        if isinstance(v, (int, float)) and 1e9 < v < 4e9:
            return datetime.fromtimestamp(v, TZ)
        s = str(v)
        if not re.match(r"^\d{4}-\d\d-\d\d[T ]\d\d:\d\d", s):
            return None
        t = datetime.fromisoformat(s)
        return t.replace(tzinfo=TZ) if t.tzinfo is None else t.astimezone(TZ)
    except (ValueError, TypeError, OverflowError):
        return None

def quote(row, source, observed, volume_multiplier):
    c = code(row.get("代码"))
    if not c:
        return None
    price = number(row.get("最新价"))
    prev = number(row.get("昨收"))
    vol = number(row.get("成交量"))
    amount = number(row.get("成交额"))
    t = quote_time(row.get("行情时间")) or quote_time(row.get("时间戳"))
    status = row.get("交易状态")
    status = {"正常交易":"trading", "停牌":"suspended",
              "trading":"trading", "suspended":"suspended"}.get(status, "unknown")
    # Missing explicit status stays unknown; positive cumulative volume is not proof of current tradability.
    return {"code":c, "name":str(row.get("名称") or ""), "source":source,
            "observed_at":stamp(observed), "quote_at":stamp(t) if t else None,
            "price":price, "prev_close":prev,
            "volume_shares":vol*volume_multiplier if vol is not None else None,
            "amount_cny":amount, "open":number(row.get("今开")),
            "high":number(row.get("最高")), "low":number(row.get("最低")),
            "turnover_pct":number(row.get("换手率")), "status":status,
            "upper":number(row.get("涨停价")), "lower":number(row.get("跌停价")),
            "limit_applicable":row.get("limit_applicable") if isinstance(row.get("limit_applicable"),bool) else None,
            "adjustment":"raw"}

def valid_quote(q):
    p, prev, vol, amt = (q.get(k) for k in ("price","prev_close","volume_shares","amount_cny"))
    return (all(isinstance(x,(int,float)) and math.isfinite(x) for x in (p,prev,vol,amt))
            and p > 0 and prev > 0 and vol >= 0 and amt >= 0
            and (q.get("high") is None or q["high"] >= p-.011)
            and (q.get("low") is None or q["low"] <= p+.011))

def assess(rows, expected, observed, max_age=60, min_coverage=.99, universe_verified=False):
    # expected is an independent, dated security universe, not the quote response itself.
    groups = {}
    for q in rows:
        groups.setdefault(q["code"], []).append(q)
    duplicate = sorted(c for c, a in groups.items() if len(a)!=1)
    expected = set(expected) if expected is not None else None
    unique = {c:a[0] for c,a in groups.items() if len(a)==1}
    eligible = set(unique) if expected is None else expected
    missing = sorted(eligible-set(unique))
    extra = sorted(set(unique)-eligible)
    good = {}
    invalid, suspended, unknown, stale = [], [], [], []
    for c in sorted(eligible & set(unique)):
        q = unique[c]
        t = quote_time(q.get("quote_at"))
        fresh = bool(t and t.date()==observed.date() and -2 <= (observed-t).total_seconds() <= max_age)
        if not fresh:
            stale.append(c)
        if q["status"] == "suspended":
            suspended.append(c)
            continue
        if not valid_quote(q):
            invalid.append(c)
            continue
        if q["status"] != "trading":
            unknown.append(c)
        good[c] = q
    denom = len(eligible) if expected is not None else None
    coverage = (len(good)+len(suspended))/denom if denom else None
    # Proxy is explicitly based only on observed valid quotes with positive volume.
    proxy = [q for q in good.values() if q["volume_shares"] > 0]
    strict = [q for q in good.values() if q["status"]=="trading"]
    def counts(a):
        up=sum(q["price"]>q["prev_close"]+.00001 for q in a)
        down=sum(q["price"]<q["prev_close"]-.00001 for q in a)
        return {"up":up,"down":down,"flat":len(a)-up-down,
                "W":up/(up+down) if up+down else None}
    complete=bool(universe_verified and denom and not (missing or duplicate or extra or invalid or unknown or stale))
    # 99% is an operational target, not proof of complete W.
    c=counts(strict)
    limits_missing=[]; u=[]; l=[]
    for q in strict:
        if q.get("limit_applicable") is False:
            continue
        if q.get("limit_applicable") is not True or not (q.get("upper") and q.get("lower") and q["upper"]>q["lower"]>0):
            limits_missing.append(q["code"]); continue
        if q["price"]>q["upper"]+.005 or q["price"]<q["lower"]-.005:
            limits_missing.append(q["code"]); continue
        if abs(q["price"]-q["upper"])<.005: u.append(q["code"])
        if abs(q["price"]-q["lower"])<.005: l.append(q["code"])
    limit_complete=complete and not limits_missing
    return {"expected":denom,"received":len(rows),"unique":len(unique),
            "valid":len(good),"coverage":coverage,"coverage_target_met":coverage is not None and coverage>=min_coverage,
            "universe_verified":universe_verified,"missing":missing,"extra":extra,"duplicates":duplicate,
            "invalid":invalid,"unknown_status":unknown,"stale_or_unverified_time":stale,"suspended":suspended,
            "quality":"complete" if complete else "partial",
            "W":c["W"] if complete else None,"breadth":c if complete else None,
            "proxy_breadth":counts(proxy),"proxy_scope":"valid observed positive-volume quotes; not official W",
            "U":len(u) if limit_complete else None,"L":len(l) if limit_complete else None,
            "limit_missing":limits_missing,"observed_upper_codes":u,"observed_lower_codes":l,
            "limit_scope":"explicit unadjusted limits and trading status only; never infer from fixed pct"}

def compare(a,b,tolerance=.01,max_seconds=60):
    aa={q["code"]:q for q in a if valid_quote(q)}
    bb={q["code"]:q for q in b if valid_quote(q)}
    common=sorted(aa.keys() & bb.keys())
    comparable=[]; disagreements=[]
    for c in common:
        x,y=aa[c],bb[c]
        tx,ty=quote_time(x["quote_at"]),quote_time(y["quote_at"])
        if not tx or not ty or tx.date()!=ty.date() or abs((tx-ty).total_seconds())>max_seconds: continue
        comparable.append(c)
        if abs(x["price"]-y["price"])>tolerance+.000001 or abs(x["prev_close"]-y["prev_close"])>tolerance+.000001:
            disagreements.append(c)
    return {"overlap":len(common),"comparable":len(comparable),"disagreements":disagreements,
            "agreement":1-len(disagreements)/len(comparable) if comparable else None,
            "note":"timestamp-compatible comparisons only; not a guarantee of quote correctness"}

def valid_bar(b):
    o,h,l,c,v,a=(b.get(k) for k in ("open","high","low","close","volume_shares","amount_cny"))
    return (all(isinstance(x,(int,float)) and math.isfinite(x) for x in (o,h,l,c,v,a))
            and h>=max(o,c)>=min(o,c)>=l>0 and v>=0 and a>=0)
