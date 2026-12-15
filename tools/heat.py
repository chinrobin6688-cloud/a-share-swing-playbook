"""Offline cross-check for the two heat gates. Inputs are verified snapshots, not live quotes."""
from math import isfinite
from datetime import date
from decimal import Decimal, InvalidOperation

def number(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value):
        raise ValueError("missing number")
    return value

def price(value):
    p = Decimal(str(value))
    if not p.is_finite() or p <= 0 or p != p.quantize(Decimal(".01")):
        raise ValueError("invalid unadjusted price")
    return p

def summarize(day):
    # members 已按当日名单剔除停牌、风险警示、退市整理及无价格限制证券。
    if day.get('verified') is not True or day['phase'] != 'close':
        raise ValueError('unverified snapshot')
    members = {}
    for row in day["members"]:
        code = row["code"]
        if not isinstance(code,str) or len(code)!=6 or not code.isdigit():
            raise ValueError("code")
        close, upper = price(row["close"]), price(row["upper"])
        change = number(row["pct"])
        if close > upper or (code in members and members[code] != (close,upper,change)):
            raise ValueError("contradictory quote")
        members[code] = (close,upper,change)
    if not members or len(members)!=number(day["count"]):
        raise ValueError("incomplete set")
    seals = sorted(k for k,(c,u,_) in members.items() if c==u)
    peers = sorted(k for k,(c,u,r) in members.items() if c<u and r>=3)
    breadth = sum(r>0 for c,u,r in members.values()) / len(members)
    return seals,peers,breadth,sorted(members)

def board(y,d):
    """Same board, consecutive exchange dates confirmed by caller. pct is in points."""
    try:
        if not y['board'] or y['board']!=d['board'] or date.fromisoformat(y['date'])>=date.fromisoformat(d['date']):
            raise ValueError("date/board")
        today,peers,breadth,members=summarize(d)
        before=summarize(y)[0]
        out=dict(y=before,d=today,peers=peers,breadth=breadth,members=members,
                 board=d["board"],date=d["date"],prev=y["date"])
        if not today:
            return dict(out,status='exclude',reason='仅昨日涨停' if before else '无涨停')
        if d['shared'] is False:
            return dict(out,status='exclude',reason='仅个股独立事件')
        if d['shared'] is not True:
            raise ValueError('driver')
        if len(today)==1 and len(peers)<2:
            return dict(out,status='exclude',reason='单股封板缺乏跟涨')
        change,benchmark,ratio=[number(d[k]) for k in ('pct','benchmark','amount_ratio')]
        if ratio<=0:
            raise ValueError('amount')
        checks=sum((change>max(0,benchmark),breadth>=.55,ratio>=1.2))
        if checks<2:
            return dict(out,status='exclude',reason='联动不足')
        return dict(out,status='pass',points=(10 if checks==3 else 5)+5*(len(today)>=2)+5*bool(before),
                    reason='连续活跃' if before else '新出现')
    except (KeyError,TypeError,ValueError,InvalidOperation,AttributeError,OverflowError):
        return dict(status='unknown',reason='板块数据缺失或冲突')

def recent(row):
    pct,sector,vol,close,high,low=[number(row[k]) for k in ('pct','sector_pct','vol_ratio','close','high','low')]
    if not (0<low<=close<=high and vol>=0):
        raise ValueError("bad bar")
    return high>low and pct>=3 and pct>sector and vol>=1.5 and 2*close>=high+low

def path(result,stock):
    """Checks heat only. Dates and sources must be verified independently."""
    if result.get("status")!='pass':
        return '板块未通过'
    try:
        if stock['code'] not in result['members'] or stock['board']!=result['board'] or stock['linked'] is not True:
            return '不在板块或关联未核实'
        d,y=stock['d'],stock['y']
        if d['date']!=result['date'] or y['date']!=result['prev']:
            return '待核实'
        if number(d['high'])==number(d['low']):
            return '一字线不入选'
        if recent(d):
            return '近期热门·D'
        if recent(y) and 2*d['close']>=y['high']+y['low']:
            return '近期热门·Y'
        event=stock.get("event")
        if not event:
            return '缺乏个股热度'
        if (event['verified'] is True and type(event['offset']) is int and 1<=event['offset']<=5
            and event['source'] and event['link_evidence'] and event['invalid_if']
            and d['close']>max(y['close'],number(d['ma5']))
            and (d['vol_ratio']>=1.2 or stock.get('pullback') is True)):
            return '未来事件'
        return '缺乏个股热度'
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        return '待核实'
