"""Build entries from reviewed sources; no network or writes to GitHub."""
import re
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
version = re.search(r'\*\*(v\d+\.\d+\.\d+)', (root/'README.md').read_text(encoding='utf-8')).group(1)
def read(name):
    return (root/name).read_text(encoding='utf-8').strip()
header = read('docs/dot-header.md')
if version not in header.splitlines()[0]:
    raise SystemExit('DOT header version mismatch')
market = read('docs/market.md')
start, end = '<!-- MARKET START -->', '<!-- MARKET END -->'
principles = read('docs/principles.md')
principles_start, principles_end = '<!-- PRINCIPLES START -->', '<!-- PRINCIPLES END -->'
principles_block = principles_start+'\n'+principles+'\n'+principles_end
parts = [header.split('\n',1)[0]+'\n\n'+principles_block+'\n'+header.split('\n',1)[1], start+'\n'+market+'\n'+end]
parts += [read(name) for name in ('docs/research.md','docs/heat.md','docs/screen.md','docs/risk.md','templates/report.md')]
body = '\n\n'.join(parts)+'\n\n<!-- END DOT '+version+' -->\n'
targets = {'DOT.md': body}
for filename in ('INTRADAY','WEEKEND'):
    path=filename+'.md'
    raw=(root/path).read_text(encoding='utf-8')
    if raw.count(start)!=1 or raw.count(end)!=1 or start not in raw.split(end)[0]:
        raise SystemExit(path+' market markers invalid')
    if raw.count(principles_start)!=1 or raw.count(principles_end)!=1 or principles_start not in raw.split(principles_end)[0]:
        raise SystemExit(path+' principles markers invalid')
    raw=raw.split(principles_start,1)[0]+principles_block+raw.split(principles_end,1)[1]
    updated=raw.split(start)[0]+start+'\n'+market+'\n'+end+raw.split(end)[1]
    if version not in updated.splitlines()[0] or not updated.strip().endswith(f'<!-- END {filename} {version} -->'):
        raise SystemExit(path+' version mismatch')
    research = read('docs/research.md')
    research_start = '## 全市场扫描、热点生命周期与证据分级'
    research_end = '## 这次要回答什么' if filename == 'INTRADAY' else '## 时间与范围'
    if updated.count(research_start)!=1 or updated.count(research_end)!=1:
        raise SystemExit(path+' research markers invalid')
    research_text = research if filename == 'INTRADAY' else research.split('## 独立潜力研究模块',1)[0].strip()
    updated = updated.split(research_start,1)[0]+research_text+'\n\n'+research_end+updated.split(research_end,1)[1]
    if filename == 'INTRADAY':
        report = read('templates/report.md')
        report_start = '## 极简对话图表报告'
        report_end = '<!-- END INTRADAY'
        if updated.count(report_start)!=1 or updated.count(report_end)!=1:
            raise SystemExit(path+' report markers invalid')
        shared_report = report[report.index(report_start):report.index('## 上线前自检')].strip()
        updated = updated.split(report_start,1)[0]+shared_report+'\n\n'+report_end+updated.split(report_end,1)[1]
    targets[path]=updated
for path, value in targets.items():
    file=root/path
    if '--check' in sys.argv:
        if not file.exists() or file.read_text(encoding='utf-8')!=value:
            raise SystemExit(path+' out of date')
    else:
        file.write_text(value,encoding='utf-8')
