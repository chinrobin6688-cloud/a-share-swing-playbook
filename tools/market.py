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
    down: object = None  # L
    up: object = None  # U
    prev_down: object = None  # Lprev at same phase
    earlier: str = ''  # strongest verified earlier raw trigger: 红, 橙, or empty
    prior15: 'Snapshot | None' = None  # verified same-session snapshot 15 trading minutes ago
    clean_window: bool = False  # latest trigger precedes both samples, no observed relapse

LIMIT = {'红': 0, '橙': 1, '受限灰': 1, '灰': 0, '黄': 2, '绿': 4}

def value(x):
    try:
        n=Decimal(str(x))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None

def count(x):
    n=value(x)
    return n if n is not None and n>=0 and n==n.to_integral_value() else None

def emotion(s,w):
    """Independent orange E. A single verified false clause rules it out."""
    down,up,prev=map(count,(s.down,s.up,s.prev_down))
    if w is not None and w>=45:
        return False
    if down is not None and (down<30 or
                             (prev is not None and down<4*max(1,prev)) or
                             (up is not None and 4*down<3*up)):
        return False
    return None if None in (w,down,up,prev) else True

def raw(s, *, include_low=True):
    """Use verified fields only. Separate core index missing ('灰') from count-only missing ('受限灰')."""
    if s is None:
        return '灰'
    w=value(s.breadth)
    if w is not None and not 0<=w<=100:
        w=None
    e=emotion(s,w)
    orange=(w is not None and w<=25) or e is True
    yellow=w is not None and w<50
    missing_core=False
    missing_counts=(w is None or e is None)
    for bench, idx in enumerate((s.sh,s.all_share)):
        r,lo,p,m,old,peak=map(value,(idx.change,idx.low,idx.price,idx.ma,idx.old_ma,idx.peak))
        if lo is not None and r is not None and lo>r:
            lo=None
        if r is not None and (r<=-3 or (r<=-2 and w is not None and w<=20)):
            return '红'
        if any(x is not None and x<=Decimal('-1.5') for x in ((lo,r) if include_low else (r,))):
            orange=True
        p,m,old,peak=[x if x is not None and x>0 else None for x in (p,m,old,peak)]
        missing_core |= None in (r,lo,p,m,old,peak)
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
    if orange:
        return '橙'
    if missing_core:
        return '灰'
    if missing_counts:
        return '受限灰'
    return '黄' if yellow else '绿'

def red_low(s):
    return s is not None and any(value(i.low) is not None and value(i.low)<=-3 for i in (s.sh,s.all_share))

def blocked_orange(s, *, earlier_alert=False):
    """Orange states that strictly forbid new entries (extreme emotion E or prior red trigger)."""
    if s is None:
        return True
    w=value(s.breadth)
    if w is not None and not 0<=w<=100:
        w=None
    return bool(earlier_alert or s.earlier=='红' or red_low(s) or emotion(s,w) is True)

def recovered_point(s):
    if s is None:
        return False
    w=value(s.breadth)
    sh_c, all_c = value(s.sh.change), value(s.all_share.change)
    if None in (w, sh_c, all_c):
        return False
    return (raw(s,include_low=False) in ('黄','绿') and not red_low(s)
            and w>=45 and min(sh_c,all_c)>-1)

def independent(s, *, earlier_alert=False):
    """One session only. A legacy untyped alert cannot certify a downgrade."""
    result=raw(s)
    if s is None or result=='红':
        return result
    prev=s.prior15
    if (earlier_alert or s.earlier not in ('','橙') or red_low(s) or
            (prev is not None and (raw(prev)=='红' or red_low(prev) or prev.earlier not in ('','橙')))):
        return '橙'
    if result!='橙' and not s.earlier and not (prev and (raw(prev)=='橙' or prev.earlier)):
        return result
    if s.clean_window is not True or not recovered_point(s) or not recovered_point(prev):
        return '橙'
    for a,b in ((prev.sh,s.sh),(prev.all_share,s.all_share)):
        # The cumulative low cannot increase. A fresh breach restarts the clock.
        if value(b.low)>value(a.low) or (value(b.low)<value(a.low) and value(b.low)<=Decimal('-1.5')):
            return '橙'
    return '黄'

def assess(now, completed, *, earlier_alert=False):
    """v1.1.0: 1-day recovery window, orange non-E defensive trial (1), count-only gray proxy (1)."""
    current=independent(now,earlier_alert=earlier_alert)
    if current=='红':
        return '红', 0
    if current=='灰':
        return '灰', 0
    if current=='橙':
        if blocked_orange(now, earlier_alert=earlier_alert) or (
            now.prior15 is not None and (raw(now.prior15)=='红' or red_low(now.prior15) or now.prior15.earlier=='红')
        ):
            return '橙', 0
        return '橙', LIMIT['橙']
    if current=='受限灰':
        return '受限灰', LIMIT['受限灰']
    if not completed:
        return '灰', 0
    prev_level=independent(completed[-1])
    if prev_level=='红':
        return '橙', 0
    if prev_level=='橙':
        return '黄', LIMIT['黄']
    if prev_level=='灰':
        return '受限灰', LIMIT['受限灰']
    if current=='绿' and prev_level=='受限灰':
        return '黄', LIMIT['黄']
    return current, LIMIT[current]
