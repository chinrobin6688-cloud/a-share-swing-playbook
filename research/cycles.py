"""A-share index event study. Requires Python 3.10+, pandas and numpy.
Run python research/cycles.py [cache_directory]. No stock picks or orders.
"""
from pathlib import Path
import json
import sys
import urllib.request

import numpy as np
import pandas as pd

START = '2006-12-15'
END = '2026-12-14'
URL = ('https://www.csindex.com.cn/csindex-home/perf/index-perf?'
       'indexCode={}&startDate=20060101&endDate=20261215')


def load(code, cache):
    file = Path(cache) / code
    if file.is_file():
        raw = file.read_bytes()
    else:
        with urllib.request.urlopen(URL.format(code), timeout=60) as response:
            raw = response.read()
    data = pd.DataFrame(json.loads(raw)['data'])
    assert data.indexCode.eq(code).all()
    data.index = pd.to_datetime(data.tradeDate, format='%Y%m%d')
    data = data.loc[:END, ['open', 'high', 'low', 'close']].astype(float)
    data = data.loc[(data.index.dayofweek < 5) & data.open.notna()]
    assert data.index.is_monotonic_increasing and data.index.is_unique
    assert data.notna().all().all() and (data.low > 0).all()
    assert (data.low <= data[['open','close']].min(axis=1)).all()
    assert (data.high >= data[['open','close']].max(axis=1)).all()
    assert data.index[-1] == pd.Timestamp(END)
    return data


def signals(a):
    c = a.close
    ma = c.rolling(20).mean()
    below = (c < ma) & (ma < ma.shift(5))
    above = (c > ma) & (ma >= ma.shift(5))
    drop = a.low <= c.shift(1) * .985
    red = (c <= c.shift(1)*.97) | (below & (c <= c.rolling(20).max()*.92))
    return pd.DataFrame(dict(below=below, above=above, drop=drop, red=red,
                             ma=ma, change=c.pct_change()))


def study(sh, allshare):
    assert sh.index.equals(allshare.index)
    x, y = signals(sh), signals(allshare)
    s = pd.DataFrame(index=sh.index)
    s['up'] = x.above & y.above
    s['down'] = x.below & y.below
    s['mixed'] = ~(s.up | s.down)
    s['shock'] = x['drop'] | y['drop']
    s['weak'] = x.below | y.below
    s['red'] = x.red | y.red
    s['raw'] = s.weak | s.shock | s.red
    s['block'] = s.raw | s.raw.shift(1,fill_value=False)
    s['both_rebound'] = s.down & (x.change > 0) & (y.change > 0)
    s['reversal'] = s.up & ~s.up.shift(1,fill_value=False)
    s['price_break'] = s.up & (sh.close > sh.close.shift().rolling(20).max()) & (
        allshare.close > allshare.close.shift().rolling(20).max())
    s['fast'] = s.up & (allshare.close.pct_change(10) >= .10)
    s['trend_start'] = s.down & ~s.down.shift(1,fill_value=False)
    s['shock_only'] = s.shock & ~s.weak
    s['blocked_first'] = s.block & ~s.block.shift(1,fill_value=False)
    s['released'] = (~s.block) & s.block.shift(1,fill_value=False)
    # Date t is a signal at the close. Window starts with t+1 open, never t close.
    base = allshare.open.shift(-1)
    for n in (5, 10, 20):
        s[f'r{n}'] = allshare.close.shift(-n)/base - 1
        s[f'l{n}'] = allshare.low.rolling(n).min().shift(-n)/base - 1
        s[f'h{n}'] = allshare.high.rolling(n).max().shift(-n)/base - 1
    return s.loc[START:END].copy()


def stats(table, mask, days=10):
    r, lo, hi = ['%s%d' % (key, days) for key in 'rlh']
    sample = table.loc[mask].dropna(subset=[r,lo,hi])
    return [len(sample)] + [round(float(x)*100, 2) for x in (
        (sample[r]>0).mean(), sample[r].median(), sample[r].mean(),
        (sample[lo]<=-.05).mean(), (sample[hi]>=.05).mean(), (sample[hi]>=.10).mean())]


def output(s, days=10):
    print('days',days,'n | close>open | median | mean | low<=-5% | high>=5% | high>=10%')
    for key in ('all','up','mixed','down','both_rebound','price_break','fast','reversal',
                'trend_start','shock_only','red','block','pass','blocked_first','released'):
        mask = (s.index==s.index) if key=='all' else (~s.block if key=='pass' else s[key])
        print(key,*stats(s,mask,days))


def switch_stress(table, asset, fee=0.0):
    """Extreme binary switching experiment. The playbook never requires this."""
    pos = (~table.block).astype(float).iloc[:-1]
    prices = asset.open.reindex(table.index).shift(-1).iloc[:-1]
    change = prices.shift(-1).fillna(asset.close.loc[table.index[-1]]) / prices - 1
    assert not change.isna().any()
    years = (table.index[-1] - table.index[1]).days/365.25
    rows = []
    for mode, w in [('switch',pos),('constant',pos*0 + pos.mean()),('hold',pos*0+1)]:
        # Constant-weight comparator is costless. For full/zero weights the absolute
        # change is the full notional traded. Mark last exposure at last close.
        cost = 0 if mode=='constant' else fee*(w-w.shift(1,fill_value=0)).abs()
        nav = ((1-cost)*(1+w*change)).cumprod()
        drawdown = nav/nav.cummax().clip(lower=1)-1
        rows.append((mode,round(w.mean()*100,2),int((w.diff().fillna(w.iloc[0])>0).sum()),
                     round(100*(nav.iloc[-1]**(1/years)-1),2),round(drawdown.min()*100,2)))
    return rows


if __name__ == '__main__':
    cache = sys.argv[1] if len(sys.argv)>1 else 'private'
    sh, broad = (load(k,cache) for k in ('000001','000985'))
    s = study(sh,broad)
    print('N',len(s),'from',s.index[0],'to',s.index[-1])
    output(s)
    for a,b in [('2006','2011'),('2012','2019'),('2020','2026'),('2011-08-02','2026')]:
        # Include only signals whose entire forward window falls within the interval.
        p = s.loc[a:b].copy()
        p.iloc[-10:, p.columns.get_indexer(['r10','l10','h10'])] = np.nan
        print(a,b)
        for key in ['up','down']:
            print(key,*stats(p,p[key]))
    print('Every tenth trading day, first offset')
    for key in ['up','down']:
        print(key,*stats(s.iloc[::10],s.iloc[::10][key]))

    for key, mask in [('steady',s.up & ~s.fast),('break_restrained',s.price_break & ~s.block & ~s.fast),
                      ('no_break',s.up & ~s.price_break & ~s.block & ~s.fast)]:
        print(key,stats(s,mask),stats(s.loc['2020':],mask.loc['2020':]))
    print('Every tenth day, offsets 0-9, blocked vs unblocked low <= -5%')
    for i in range(10):
        t = s.iloc[i::10]
        print(i,stats(t,t.block)[4],stats(t,~t.block)[4])
    for window in [5,10,20]:
        print(window, stats(s,s.block,window), stats(s,~s.block,window))
    print('Stress only: mode, avg weight %, entries, annualized %, worst mark-to-mark drawdown %')
    for cost in [0,.0005,.0015]:
        print(cost,switch_stress(s,broad,cost))
