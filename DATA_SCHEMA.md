# 脱敏研究记录规范 · v0.9.2
唯一自动数据写入目标：私有仓库 learning-data 分支。main永不由定时任务写入。采用UTF-8 JSON单文件追加，原记录不可覆盖。路径白名单：
- data/signals/YYYY-MM-DD/0900.json、1000.json、1100.json、1330.json、1430.json、1830.json 或 weekend.json（按实际北京时间日期；盘中时点以计划轮次命名，不冒充准时）。
- data/outcomes/YYYY-MM-DD/<observed-date>-<slot>.json（目录为原信号交易日，观测日与轮次确定；一个文件含该次全部可核成熟标签）。
- data/reviews/YYYY-MM-DD/proposal.json（周期末交易日）；data/reviews/YYYY-MM-DD/delivery-<observed-date>.json（仅已确认交付状态，失败不造）。
- data/corrections/YYYY-MM-DD/<slot>-<unique-id>.json（只能新增，引用原记录路径与SHA、具体纠错字段及来源；不得修改冻结决策）。
每个文件根为对象：schema_version=1，kind=signal/outcome/review/delivery/correction，record_id唯一（与相对路径对应），date（北京时间YYYY-MM-DD），slot，created_at（ISO8601带时区），as_of（证据截止ISO8601带时区），rules_commit（40位main提交SHA），rules_blob（入口文件blob SHA），rules_version，coverage对象（expected/verified/missing或null、原因），sources数组（公开URL、发布时间/行情时点及口径），status（complete/partial/blocked/not_applicable），data对象。
信号data：market（已知指数、风险档、广度、量能、外围），boards（代码、供应商、真实成员覆盖、分数及缺口），stocks数组（六位代码、板块、角色、T/R/S/N通过状态、原始行情、指标、各研究分、拒绝条件、研究/正式状态；含全部实际初筛，缺数null），news（仅公开已核实摘要及来源），audit（失败原因、待验证假设、数据覆盖）。盘前与周末stocks为空；持仓分析不得混入。无新候选仍存空数组及原因。
结果data：original_record_id/原文件路径及SHA，逐证券原信号时点、观测时点、到期窗口、真实可比收益、板块/基准超额、开盘、封板/触板、最大不利波动、缺失/未到期状态；模拟结果须有独立明确成交规则及证据，不等于实际交易。未到期不填0。允许同一观测文件包含多个原信号引用。
周期data：周期起止、10个实际交易日列表、各时段应有/实际快照数、缺报、成熟/未到期/缺失样本、分版本及路径统计、已核经验/待验证线索、最多3项提案（ID、基线SHA、旧值/新值、风险、证据、实验计划、状态pending_user_approval）、总体建议。交付记录仅交付确认与原提案路径，不存聊天内容。
兼容schema_version=1的可选字段：data.market.outlook（阶段、情景、触发/失效、验证时点），data.boards（hot/potential、持续性、催化原文/时间、扩散覆盖与反证），data.stocks（qualification=A/B/C/reference/rejected/pending、独立正式资格、原S/J、S2/J2及分项可空、技术缺项/失败、企业证据、复核条件），data.audit（漏斗分母、复用与恢复范围及失败）。outcome可附情景、板块验证和日期。旧记录不改，个人持仓数据禁止入库。
v0.9.2兼容schema_version=1可选扩展：boards/stocks.metrics含V5/A5（各自分子、前5日分母或合法可存来源索引、单位、时间窗口、计算值及用途），不能同名混用；原追高风险的换手率倍数单独记录turnover_ratio及同口径前5日均换手率，禁止以V5或A5替代；boards.opportunity_type及stocks/boards.lifecycle_state含当前资格、前状态、首次可核信号ID、连续轮次数/交易日数、可比收益或null、继续/移除理由；stocks.checks含为何关注、待核、确认/失效；audit.history_recovery含原日期/版本/轮次、原始N、恢复R、有效M、缺失代码及来源类型（不得存私人链接）、V5/A5验证状态；data.market.next_checks含公开研究方向、时点、条件（不含持仓/账户）。不覆盖旧记录，未获资格素材标pending，非A/B/C。用户私人资料只在私报。
可选stocks字段delivery_watchlist（布尔）、delivery_role（qualified/reference/relative_research）、business（核心产品、收入分部/期/占比、利润或毛利贡献/口径/来源或null）、qualification_gap及checks；补充研究仍为真实pending/rejected等资格，不冒充A/B/C。audit记录10只交付数与缺额；独立追踪，不计正式收益。
可选stocks.basic_risk_gate字段：status=pass/excluded/pending，checked_at、sources、近10交易日公告检查、仍有效减持及非重复上限/总股本比例、近10交易日实际减持比例、未来5交易日解禁比例、报告预约、重大风险事项、排除/待核原因；未知null，未通过不得标delivery_watchlist=true。audit记录排雷通过数、排除数、待核数及10只缺额。旧记录保留。
所有数字有可核出处；单位显式（涨跌百分点、量比、元/股、成交额元等）；未知null并给原因。不存用户名、持仓、成本、账户、股数、个人实盘交易、私人链接、完整原报告、密钥、截图、原始受限数据。不要直接把整份报告或任务提示写入分支。
写入前核对路径白名单、JSON解析、记录唯一性、脱敏、数据时序、规则SHA。先查learning-data目标路径，已存在且一致则跳过；不同则只走新增纠错记录，冲突重新读取分支，不覆盖不force。新建文件使用连接器指定branch=learning-data，或基于该分支HEAD创建树/提交并非强制更新该分支；不得使用main作为写入目标。写完读回精确路径及SHA验证；失败报告缺口，不声称已写。读取历史时明确旧分支中的规则副本不得用于执行。
v0.9.2兼容schema_version=1可选字段（只存合法公开派生事实/索引，旧记录不改）：
- data.audit.source_attempts[]：field/source_type/public_url/as_of/scope/unit/adjustment/expected/verified/status/reason；不存受限原始行情整库或凭据。data.market.risk_snapshots[]：交易日/真实时点/来源及同口径W分子分母、U/L/Lprev/E、指数实值/MA20、触发/独立档/最终档、缺项；未知null，历史补证标recovered_at及原记录引用，禁止倒填原判断。data.market.trend_axes含短/中期证据、原阶段与辅助情景状态。
- data.boards可附独立驱动、生命周期、今日主线/未来方向角色、跨行业覆盖和反证；data.stocks可附delivery_priority（priority/watch/pending_technical）、priority_reasons、technical_metrics（MA、相对收益、V5/A5、尾段/高点/均线偏离、各自时点/单位/缺项）、research_roles、priority_review（布尔，非原B TOP3）。风险未知不得入榜。
- data.stocks.shadow_strategies[]：strategy_id O1/P1/L1/B1/E1/T1、experiment_version、参数、signal_as_of、原池/角色、pass/fail/pending、各项实值、缺项/拒绝原因；data.audit.strategy_counts/overlap/control（事前固定种子、池及匹配口径）、chart_checks（标的、末日、正文/图表同口径一致性、真实数据类型、检查结果/降级/浏览器实测状态）。outcome可附策略/对照组同窗收益、基准超额、真实可成交状态、费用及模拟规则ID；未冻结交易模型只存观察收益。review可附分策略成熟对照、数据和图表质量指标。全部可选，不写个人账户/交易/报告。

v0.9.2 可选兼容扩展（schema_version=1，原记录不可改）：data.stocks[].basic_risk_gate.checks 逐项记录 status(pass/fail/pending/not_applicable)、as_of、scope、sources、value/unit、reason及原始复核时点；unresolved_material_events 列最初公告/最新进展/影响/解除证据。data.audit.source_attempts 记录免费来源、查询条件、覆盖及失败；data.audit.slot_delta 记录原轮ID、added/retained/downgraded/removed/pending代码及原因；data.stocks[].opportunity_group（continuation/catch_up/new_start或未知）及intraday_observations记录15/30分钟同窗指标和缺项；data.boards可附盘前预判及确认/失效证据。outcome可附同日原N/R/M、均值/中位数、超额、极端贡献及去重；仅观察收益，未到期与缺数不写0。所有新字段可选，不倒填旧记录，不含个人账户/报告。
<!-- END DATA_SCHEMA v0.9.2 -->
