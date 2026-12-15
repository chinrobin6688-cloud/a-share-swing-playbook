"""Offline risk checks. Caller verifies timestamps, exchange calendar and data provenance."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

@dataclass(frozen=True)
class Index:
    change: object = None  # signed percentage points vs prior close
    low: object = None     # signed intraday low vs prior close
    price: object = None
    ma: object = None      # MA20 at last completed close
    old_ma: object = None  # MA20 five sessions before that
    peak: object = None    # max of last 20 completed closes

@dataclass(frozen=True)
class Snapshot:
    sh: Index = Index()
    all_share: Index = Index()
    breadth: object = None  # percentage points, not a fraction

LIMIT = {'红':0,'橙':0,'灰':0,'黄':1,'绿':3}

def value(x):
    try:
        n=Decimal(str(x))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None

def raw(s):
    """Use verified fields only. Never infer a safe state from partial evidence."""
    if s is None:
        return '灰'
    w=value(s.breadth)
    if w is not None and not 0<=w<=100:
        w=None
    orange=w is not None and w<=25
    yellow=w is not None and w<50
    missing=w is None
    for bench, idx in enumerate((s.sh,s.all_share)):
        r,lo,p,m,old,peak=map(value,(idx.change,idx.low,idx.price,idx.ma,idx.old_ma,idx.peak))
        if lo is not None and r is not None and lo>r:
            lo=None
        if r is not None and (r<=-3 or (r<=-2 and w is not None and w<=20)):
            return '红'
        if any(x is not None and x<=Decimal('-1.5') for x in (lo,r)):
            orange=True
        p,m,old,peak=[x if x is not None and x>0 else None for x in (p,m,old,peak)]
        missing |= None in (r,lo,p,m,old,peak)
        if p is not None and m is not None and p<=m:
            yellow=True
            if bench==1 and w is not None and w<50:
                orange=True
            if p<m and old is not None and m<old:
                orange=True
                if peak is not None and p<=Decimal('.92')*peak:
                    return '红'
        if m is not None and old is not None and m<old:
            yellow=True
    return '橙' if orange else '灰' if missing else '黄' if yellow else '绿'

def assess(now, completed, *, earlier_alert=False):
    """Two raw completed snapshots, including today only for post-close reviews."""
    current=raw(now)
    last=[raw(s) for s in completed]
    if current=='红':
        level='红'
    elif earlier_alert or current=='橙' or any(s in ('红','橙') for s in last):
        level='橙'
    elif len(last)!=2 or '灰' in last or current=='灰':
        level='灰'
    else:
        level=current
    return level, LIMIT[level]
