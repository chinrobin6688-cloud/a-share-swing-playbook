# 怎样给 dot 更新规则

0. 所有规则变更（含报告、参数和回退）须先有用户对具体提案的明确确认；定时任务不得写main。核对 EVOLUTION.md。
1. 修改[热点规则](heat.md)、[个股形态](screen.md)、[风险规则](risk.md)或[日报格式](../templates/report.md)。只改 README 不会改变 dot 的筛选规则。
2. 调整版本时一起改首页版本、版本记录与相关示例。若改热度条件，请同步核对 [Python 检查函数](../tools/heat.py) 与 [边界测试](../tests/test_heat.py)。若改仓位公式，检查离线计算器。
3. 在根目录运行以下命令，连同生成的 DOT.md 一起提交。可直接让助手按这套流程完成。dot 每次读取同一main提交上的入口、EVOLUTION.md与DATA_SCHEMA.md，不依赖Python。构建头部源为docs/dot-header.md，维护时同步README版本及三个入口末尾。

```sh
python tools/build_dot.py
python tools/build_dot.py --check
python -m unittest discover -s tests
node --test tests/risk.test.cjs
```

## 盘中与周末任务

三个入口共用 docs/market.md。收盘与盘中研究共用docs/research.md；周末仅同步扫描前缀、仅做新闻。更新它后运行构建并提交三个入口。盘中、周末特有内容编辑根目录 INTRADAY.md 与 WEEKEND.md 的 MARKET 标记之外部分，首尾版本须与 README 一致。构建自动同步MARKET、交易日研究/对话图表及周末扫描前缀。盘中原条件观察须当前封板、收盘正式须收盘封板；不限制独立研究。调整运行时点时需同步更新定时任务。

## 离线验证的范围

`tools/heat.py` 只检查板块涨停、联动及个股热度路径，不下载行情，不检查完整形态、公告与组合风险。使用 Python 3 标准库，调用与模拟数据见测试文件。测试代码均为虚构标识，禁止用于真实交易。

- `board(y,d)` 接受同一板块相邻两个交易日的数据。交易日是否相邻、成分是否完整、共享产业驱动是否真实均由上游核验。date 为 YYYY-MM-DD，board 为板块代码，phase 必须是 close，verified 为布尔值。count 为剔除不适用证券后的成分总数。members 内按六位字符串 code 给出未复权 close、实际 upper、涨跌幅 pct（3 表示 3%）。两日都需给出板块涨幅 pct。D 还需给出共同驱动 shared、基准涨幅 benchmark 和成交额相对前五日倍数 amount_ratio。返回 pass、exclude 或 unknown 以及证据。rest 为剔除封板后的 up、down、flat 家数，previous 为昨日有效代码。
- `path(result,stock)` 检查代码及板块归属、直接业务证据 linked、两日量价与未来事件。技术价格字段使用可比口径；sector_pct 为同期板块涨幅，vol_ratio 为相对前 5 日均量倍数。event.offset 须由实际日历算出，外部核实原文、时间与业务关系后才标记 verified。两日个股涨幅和板块涨幅须与对应行情核对，函数不验证外部来源和实时事件是否已发生。pullback 仅在完整 B 形态通过后为真。
- 单元测试只测判断一致性，模拟数据不验证行情渠道、收益或 dot 的访问权。完整回测另按[复盘方法](review.md)执行。

[风险核验函数](../tools/market.py)只处理已核实的快照，不抓行情。示例见[边界测试](../tests/test_market.py)。涨跌幅、最低点相对昨收变幅和上涨占比按百分数值填入，跌 2% 填 -2，上涨家数占 40% 填 40。未核实或过时字段传入 None。传给 assess 的 completed 为最近两个完整交易日各自的快照，盘中不含今天，收盘后包含今天。每个 Snapshot 的 down、up、prev_down 分别填同口径 L、U、Lprev。earlier 填当日此前最严的原始触发（红、橙或空字符串）。有未分级的预警时可继续传 earlier_alert=True，保守不降级。prior15 为同日向前15个交易分钟的实测快照。仅在能核实两点时序、最近触发早于两点且期间未见再触发时传 clean_window=True。包括历史收盘在内，逐日单独提供这些证据。raw 记录原始信号，independent 复核当日，assess 再叠加两日限制。函数返回颜色与新候选上限，周末另强制为零。定时任务只读对应 Markdown，不要求运行 Python。


十交易日周期的自动化只允许追加learning-data脱敏记录；不自动执行构建发布、改规则或回退。

共享研究源docs/research.md：收盘/盘中全文同步，周末只同步扫描前缀并执行新闻限制。交易日对话图表规范源为templates/report.md；构建检查三个入口，禁止只改生成段。S2仅影子试验，旧S/J保留。

v0.8.2发布检查：V5/A5定义、字段绑定、五区模板、原历史分母、跨轮延续与同轮去重、四问及次日验证、周末禁选股；不得改风险/正式门槛或新增任务。既有构建器同步三个入口，无需新增构建逻辑。

v0.8.2仅文字整理，保护原门槛、评分、风险、时段及审批配置，版本变更不重置周期。

v0.9.2发布核验：三个入口与共享源同步，PARAMETERS版本及可选schema一致；风险/正式门槛、周期与权限不变。新增主备数据与风险历史快照审计、六类影子路径、原池对照、图表末日及价格验收。无授权行情或真实回测环境不得宣称已部署数据接口或验证收益。

v0.9.2：发布检查新增双层排雷及证据状态、分时职责、独立增量、同日观察统计；维持09:00/周末不选股、对话交付、原风控及任务时点。

v0.9.3：总纲唯一共享源为docs/principles.md；tools/build_dot.py自动同步三个入口的PRINCIPLES标记区，发布检查其完全一致。总纲只指导目标与评估，不授权修改交易阈值或排序。

v0.9.4：发布检查确保共用市场六项强制验收同步三入口；独立来源、统计口径、冲突、日终与纠错字段通过静态一致性核对。实际取数与纠错效果仍在运行时验证，不改原阈值。

v0.9.5：逐股题材及利润贡献业务的显式字段随共享研究及报告模板同步；仅展示与证据细化，不新增交易门槛。

v0.9.6：盘前专节取代早期盘前不列个股的限制。核对两入口五区、逐股排雷及原表复核，周末禁选股、盘前stocks为空、任务时间及正式门槛不变。

v0.9.7（A097）：更新共享研究、总纲、市场和报告，保持五区及周末无个股；核对逐项风险、现有硬门槛及原排序不变。PARAMETERS明确09:00观察股允许、正式选股禁止、原stocks为空；旧参数preopen_stock_selection仅指正式选股。四层1/3/5/10/20/60日及持续性影子假设须逐项证据、同窗、点时验证，不自动改变排名；新增可选schema不倒填历史。发布核查三入口共享内容、原分母及数据纪律、历史版本/回退；工作目标不作为硬阈值。

v0.9.8：A098风险作用域与影子研究同步执行入口；tools/risk.html按既有总仓80%/40%限制计算余量，并检查现金与已有市值、费用/风险/组别上限。测试含总仓已满/超限、边界手数、输入异常及不开仓档；仅本地离线测算，不收集账户。正式阈值不变。

v0.9.9：核对共享业绩优选纪律同步盘前/盘中/收盘，周末不选股；原评分及硬门槛不变，业绩双弱与催化例外作为明确推荐意见，核查时点、财报口径及预期证据。

v1.0.0 发布检查覆盖三入口版本、O1仅历史、波段模板和配置、原退出与新模拟隔离、15日标签和周末范围。运行tests 全套（含 test_swing_rules.py），禁止用静态测试代替真实收益验证。

v1.0.1 按 docs/a102-review.md 对照原始十项。核对 PARAMETERS.json 的 review_a102 与研究原文、试算工具、报告模板和生成入口。无实时数据的边界测试只验证实现，不宣称新规则有超额收益。

v1.0.2 A103 以 docs/market.md、docs/research.md、templates/report.md 为准。离线 tools/opportunity.py 的交付、对照与影子计分输入 row 增加 as_of 和 international（对应 basic_risk_gate.checks.international_risk 的已核证据对象）。调用 effective_gate(row) 汇总既有 gate 与国际项，低层函数的 gates/risk_clear 须传汇总结果。旧样本按原版本复现。工具只核结构和状态，不联网，不代替人工核查来源、时点、重大性、对象及是否完整。用 python -B -m unittest discover -s tests 验证。

v1.0.3 A104 发布核验：docs/research.md、templates/report.md、PARAMETERS.json 的 forward_a104 一致，盘前及周末范围不变，影子观察与原资格/J榜分离。运行构建和原全套离线测试，检查 A104 配置/入口/记录及原参数不变。初步观察不替代原样本外验证。
