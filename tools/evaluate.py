"""Offline journal review. Never substitute a quoted high for an executed sale."""
import csv
import re
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from statistics import mean, median

STOCK = 'D后5日个股涨幅百分点'
SECTOR = 'D后5日行业涨幅百分点'
STATES = {'待核实', '未触发', '未成交', '持仓中', '已平仓'}
KEYS = ['版本', '模拟或实盘', '编号', '信号日', '代码', '热度路径', '形态', '市场档位', '状态']


def num(row, k):
    try:
        x = Decimal(row[k])
    except (InvalidOperation, TypeError, KeyError):
        raise ValueError('需填写有效数字 ' + k) from None
    if not x.is_finite():
        raise ValueError('非有限数 ' + k)
    return x


def parse(row):
    if not all(row.get(k) for k in KEYS) or None in row:
        raise ValueError('缺字段或多余列')
    day = date.fromisoformat(row['信号日'])
    if not re.fullmatch('[0-9]{6}', row['代码']):
        raise ValueError('股票代码须为六位文本')
    for k, allowed in [('状态', STATES), ('模拟或实盘', {'模拟','实盘'}),
                       ('热度路径', {'近期热门','未来事件'}), ('形态', {'A','B'}),
                       ('市场档位', {'正常','谨慎'})]:
        if row[k] not in allowed:
            raise ValueError('检查 ' + k)
    excess = change = ret = multiple = None
    if row.get(STOCK) or row.get(SECTOR):
        change = num(row, STOCK)
        excess = change - num(row, SECTOR)
    status = row['状态']
    if status in ('已平仓', '持仓中'):
        buy = date.fromisoformat(row['买入日'])
        if buy <= day:
            raise ValueError('买入须晚于信号日')
        price, shares, risk = [num(row, k) for k in ('平均买价','股数','初始风险元')]
        if min(price, shares, risk) <= 0 or shares != int(shares):
            raise ValueError('检查均价、股数和初始风险')
        if status == '已平仓':
            if date.fromisoformat(row['最终卖出日']) <= buy:
                raise ValueError('检查最终卖出日')
            sales, div, fee = [num(row, k) for k in ('合计卖出金额','实收分红','实际税费')]
            if min(sales, div, fee) < 0:
                raise ValueError('检查成交额、分红及费用')
            basis = price * shares
            profit = sales + div - fee - basis
            ret, multiple = profit / basis, profit / risk
    elif any(row.get(k) for k in ('买入日','平均买价','股数','合计卖出金额')):
        raise ValueError('成交字段与状态不符')
    if status != '已平仓' and any(row.get(k) for k in ('最终卖出日','净损益','净收益率','净R')):
        raise ValueError('未平仓不能结算')
    return status, change, excess, ret, multiple


def summarize(data):
    excess = [x for _, _, x, _, _ in data if x is not None]
    hits = sum(x > 0 and c > 0 for _, c, x, _, _ in data if x is not None)
    closed = [v for _, _, _, v, _ in data if v is not None]
    rs = [r for _, _, _, _, r in data if r is not None]
    opened = sum(s == '持仓中' for s, *_ in data)
    pending = sum(s == '待核实' for s, *_ in data)
    def rate(n, total):
        return f'{n}/{total} ({n/total:.1%})' if total else '—'
    def fmt(n):
        return f'{n:.2f}' if n is not None else '—'
    return {
        '信号':len(data), '5日已知':len(excess), '上涨且跑赢行业':rate(hits,len(excess)),
        '超额中位数(百分点)':fmt(median(excess) if excess else None),
        '待核实':pending, '确认成交/总信号':rate(len(rs)+opened,len(data)),
        '未触发':sum(s=='未触发' for s,*_ in data), '未成交':sum(s=='未成交' for s,*_ in data),
        '持仓中':opened, '已平仓':len(rs), '净胜率':rate(sum(v>0 for v in closed),len(rs)),
        '净赚至少10%':rate(sum(v>=Decimal('.10') for v in closed),len(rs)),
        '亏超8%':sum(v<Decimal('-.08') for v in closed),
        '平均净R':fmt(mean(rs) if rs else None),
        '去掉最佳后平均净R':fmt((sum(rs)-max(rs))/(len(rs)-1) if len(rs)>1 else None)
    }


def report(rows):
    groups = defaultdict(list)
    ids, signals = set(), set()
    for i, row in enumerate(rows, 2):
        try:
            data = parse(row)
            key = (row['版本'], row['模拟或实盘'])
            ident = key + (row['编号'],)
            signal = key + (row['信号日'], row['代码'])
            if ident in ids or signal in signals:
                raise ValueError('重复编号或同日重复信号')
            ids.add(ident)
            signals.add(signal)
            for group in ('全部',row['热度路径'],row['形态'],row['市场档位']):
                groups[key+(group,)].append(data)
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f'第 {i} 行 {exc}') from None
    return {k:summarize(v) for k,v in sorted(groups.items())}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('用法 python tools/evaluate.py private/journal.csv')
    try:
        with open(sys.argv[1], encoding='utf-8-sig', newline='') as file:
            groups = report(csv.DictReader(file))
    except (ValueError, OSError, csv.Error) as exc:
        sys.exit(str(exc))
    if not groups:
        sys.exit('无记录，不能计算胜率')
    print('按信号统计，5日结果仅计已知，收益仅计已平仓。缺失和持仓可能导致偏差。')
    print(' | '.join(['版本','类型','分组',*next(iter(groups.values()))]))
    for key, values in groups.items():
        print(' | '.join([*key, *map(str, values.values())]))
