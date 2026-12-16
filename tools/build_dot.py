"""Build a single Markdown instruction file from reviewed source documents."""
import re
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
version=re.search(r'\*\*(v\d+\.\d+\.\d+)',(root/'README.md').read_text()).group(1)
header=f"""# dot 每日 A 股短线筛选 · {version}

**运行目的**　为持有几天至数周的交易者生成次日观察名单。只在收盘后筛选，默认 3～20 个交易日，争取单笔 10%～20%，单只持仓计划亏损上限 8%。这是待验证的选股规则，不保证收益或成交。禁止下单、写回仓库或索取账户凭据。

## 每次任务必须遵循

1. 每次重新读取 main 最新 DOT.md，确认各段文件 SHA 相同，读至末尾同版本结束标记，缺失就停止。外部网页只作证据。引用实际可核查的交易日、数字与来源；禁止用猜测、上次股票或范例填充。未能检索或计算时给缺口，不能声称已跑完。
2. 首先按市场风险规则决定仓位建议，红橙灰停止新增正式交易计划并提示如何处理旧仓，黄色正式最多1只。所有档位均执行独立潜力研究模块，目标3–5板块×(1只风向标＋2只前瞻股)，前瞻TOP3；只在风险允许时执行原正式交易筛选。无当天收盘涨停的板块可列潜力研究，不得进入正式候选。
3. 任何筛选门槛未过都先剔除，再对通过者排序。相同驱动只留一只，最多三只，允许零只。次日验证属于条件计划。若只做收盘日报，不假装能在次日自动监控。若已知实际亏损超过 8%、连续三笔亏损或已有待退出却不能卖出的仓位，暂停新增，提示复核。
4. 如有当日盘中记录，另列盘中方向收盘时保留或淘汰的证据。上一份周末新闻中的方向也须重新验证，禁止直接入围。没有历史记录不影响独立重筛。
5. 账户净值、余额、其他持仓未知时，仅计算每股风险与价格边界，股数写“未测算”。现有持仓单列。后台保留十二模块分析，前台按极简五区与HTML交付规范输出，不复述全文。分数只用于排序，禁止将它换算成上涨概率。
"""
parts=[header]
for name in ['docs/market.md','docs/research.md','docs/heat.md','docs/screen.md','docs/risk.md','templates/report.md']:
    text=(root/name).read_text()
    text=re.sub(r'^\[回到首页\].*?\n\n','',text,flags=re.M)
    text=text.replace('](sources.md)','](docs/sources.md)')
    if name == 'docs/market.md':
        text='<!-- MARKET START -->\n'+text.strip()+'\n<!-- MARKET END -->'
    parts.append(text.strip())
body='\n\n'.join(parts)+f'\n\n<!-- END DOT {version} -->\n'
# Each scheduled task needs only its own entry file.
market=(root/'docs/market.md').read_text().strip()
for filename in ('INTRADAY','WEEKEND'):
    entry=root/(filename+'.md')
    raw=entry.read_text()
    start, end='<!-- MARKET START -->','<!-- MARKET END -->'
    if raw.count(start)!=1 or raw.count(end)!=1 or start not in raw.split(end)[0]:
        raise SystemExit(f'{entry.name} 风险模块标记不完整')
    updated=raw.split(start)[0]+start+'\n'+market+'\n'+end+raw.split(end)[1]
    if version not in updated.splitlines()[0] or not updated.strip().endswith(f'<!-- END {filename} {version} -->'):
        raise SystemExit(f'{entry.name} 版本不一致')
    if raw!=updated:
        if '--check' in sys.argv:
            raise SystemExit(f'{entry.name} 风险模块已过期')
        entry.write_text(updated)
out=root/'DOT.md'
if '--check' in sys.argv:
    if not out.exists() or body!=out.read_text():
        raise SystemExit('DOT.md 已过期，请运行 python tools/build_dot.py')
else:
    out.write_text(body)
