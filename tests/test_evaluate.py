import csv
import unittest
from pathlib import Path
from tools.evaluate import report, STOCK, SECTOR

def example(n=1, **kw):
    row = dict(编号=str(n),版本='v试验',模拟或实盘='模拟',信号日='2026-12-07',
               代码=f'{n:06}',热度路径='近期热门',形态='A',市场档位='正常',
               状态='已平仓',买入日='2026-12-08',最终卖出日='2026-12-10',
               平均买价='50',股数='400',初始风险元='860',合计卖出金额='21600',
               实收分红='0',实际税费='60')
    row.update(kw)
    return row

def total(*rows):
    return report(rows)[('v试验','模拟','全部')]

class Review(unittest.TestCase):
    def test_example(self):
        out=total(example(净R='999'))
        self.assertEqual(out['平均净R'],'1.79')
        self.assertEqual(out['净赚至少10%'],'0/1 (0.0%)')
        self.assertEqual(out['去掉最佳后平均净R'],'—')
    def test_nontrades(self):
        rows=[]
        for n, state in enumerate(['未成交','待核实','持仓中','未触发']):
            r=example(n,状态=state,最终卖出日='',合计卖出金额='')
            if state!='持仓中':
                r.update(买入日='',平均买价='',股数='')
            rows.append(r)
        rows[0].update({STOCK:'4',SECTOR:'1'})
        rows[1].update({STOCK:'-2',SECTOR:'-3'})
        out=total(*rows)
        self.assertEqual(out['净胜率'],'—')
        self.assertEqual(out['上涨且跑赢行业'],'1/2 (50.0%)')
        self.assertEqual(out['确认成交/总信号'],'1/4 (25.0%)')
    def test_thresholds(self):
        out=total(example(1,合计卖出金额='22060'),example(2,合计卖出金额='18460'),
                  example(3,合计卖出金额='18459'),example(4,合计卖出金额='20060'))
        self.assertEqual(out['亏超8%'],1)
        self.assertEqual(out['净胜率'],'1/4 (25.0%)')
        self.assertEqual(out['净赚至少10%'],'1/4 (25.0%)')
        self.assertEqual(out['去掉最佳后平均净R'],'-1.24')
    def test_duplicate(self):
        for r in (example(编号='2'),example(2,编号='1')):
            with self.assertRaises(ValueError): total(example(),r)
    def test_separation(self):
        out=report([example(),example(模拟或实盘='实盘'),example(版本='旧版')])
        self.assertEqual(len(out),12)
    def test_bad(self):
        for kw in [dict(实际税费=''),dict(初始风险元='0'),dict(买入日='2026-12-07'),
                   dict(最终卖出日='2026-12-08'),dict(股数='NaN'),{STOCK:'1'},
                   dict(状态='未成交'),dict(状态='持仓中'),dict(代码='123')]:
            with self.assertRaises(ValueError): total(example(**kw))
    def test_template(self):
        with (Path(__file__).resolve().parents[1]/'templates/journal.csv').open() as file:
            header=next(csv.reader(file))
        self.assertFalse(set(example())-set(header))
        self.assertIn(STOCK,header)
        self.assertIn(SECTOR,header)
