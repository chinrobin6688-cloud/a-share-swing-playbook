# 免费A股行情底座 v0.1.0

独立于选股规则和交易任务，不自动改 DOT.md，不下单。零商业行情订阅依赖不等于零服务器成本、无授权限制或实时保证。免费源变更、限流、数据延迟均可能导致失败；遵守各源条款，确认可存储/私用后再启用，不绕过访问限制、不公开转售或再分发。行情数据库只留服务器本地，不入 GitHub、learning-data 或公共网页。

## 快速启动（Python 3.10+，Linux建议）
在仓库根目录：
```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r market_data/requirements.txt
python -m market_data init
python -m unittest discover -s market_data/tests -v
python -m market_data probe
python -m market_data snapshot --pools
python -m market_data history --code 600000 --start 2025-01-01 --end 2025-12-31
python -m market_data backfill --start 2025-01-01 --end 2025-01-07
python -m market_data daily
```
所有请求串行、默认2秒间隔、单次子进程45秒超时；API访问不触发外部采集。先少量测试，源条款要求更低频则增加 --pause。实际网络/依赖版本在部署环境验证后固定。bulk历史接口是BaoStock新版能力，旧版本缺失明确失败；单股历史另有东财备源。历史批量按交易日下载并保存检查点，已达到供应商同口径覆盖的日期跳过，失败/部分日期重试；首次5年宜分月运行，先评估服务访问规则。daily默认补过去7个自然日，北京时间19:00后可尝试当日日线；未发布或部分数据次日重试；不能替代当日盘中/收盘快照。前复权会随未来分红改变，回测需独立点时复权因子与历史成分，不能直接把当前前复权称为无未来函数数据。

## 数据源及独立性
- 东方财富：AKShare stock_zh_a_spot_em、stock_zt_pool_em/stock_zt_pool_dtgc_em、stock_zh_a_hist_em（兼容旧名）、stock_zh_a_hist_min_em；成交量手转换成股。
- 新浪：AKShare stock_zh_a_spot_sina（兼容旧名），成交量股。不是东方财富的重复包装。
- BaoStock：query_all_stock、query_trade_dates、query_history_k_data_plus、query_daily_history_k_AStock；日线和5/15/30/60分钟线。成交量股、金额元。
- 依据：https://github.com/akfamily/akshare/tree/main/docs 、https://baostock.com/mainContent?file=DailyUpdates.md 、https://www.baostock.com/mainContent?file=localdatafactorInfo.md 。未宣称已实测网络接口；真实数据和各源版本需部署验收。

## 口径与缺数
仅沪深常见A股代码范围，不包括北交所、ETF、B股、指数；指数与个股证券标识不可混用。完整全市场分母必须来自独立同日证券清单，默认BaoStock清单只是未认证参考。可传 --universe-json 路径，格式 {"date":"2026-12-17","codes":["600000","000001"],"source":"actual independent source","evidence_url":"https://...","verified":false}；仅经人工核实真实全量范围后才设verified=true，示例两只绝非全量。报价无完整供应商时间戳时 quote_at=null，observed_at只是抓取时间。缺明确交易状态、限价适用性或实际限价则严格 W/U/L=null（不以固定10%/20%推断），正成交量样本仅作proxy。涨跌停供应商池只作旁证。停牌、平盘、缺失分开。99%覆盖是运营目标，不是严格广度通行证。双源按同时间报价比较，不拼接。重复/冲突/过期/缺失保留原因。暂不提供指数、行业概念、公告适配或Level-2；不影响原报告备用公开来源。免费spot适配通常缺完整时间戳/状态，系统可能长期只输出partial，这是预期安全行为，不能据此改灰档。
SQLite WAL，快照追加保存，K线按证券/周期/复权/时间/来源/获取时点保存版本；API查询不混合不同来源。数据库默认 market-data-local/market.sqlite3；勿将数据库、令牌或原始受限数据提交。定期备份及保留周期由部署方配置。

## 只读 API（供 dot 后续接入）
```sh
export MARKET_DATA_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m market_data serve
```
默认仅监听127.0.0.1:8765；每个接口必须 Bearer token。生产请使用 HTTPS 反代、IP/速率限制及私密凭据管理，禁止直接暴露公网或把token放URL/GitHub/对话。远程 dot 必须有经授权的连接器或安全代理、服务器域名及认证配置；本提交不创建连接器，不声称已连接。
```sh
curl -H "Authorization: Bearer $MARKET_DATA_TOKEN" http://127.0.0.1:8765/v1/market
```
GET /health：最新时间、质量。
GET /v1/market?snapshot_id=1 或 at=带时区ISO时间：风险字段、缺口、来源、快照ID、年龄。
GET /v1/quotes?snapshot_id=1&codes=600000,000001&limit=500&offset=0：固定快照分页，勿翻页时切换ID。
GET /v1/limits?snapshot_id=1：严格U/L或null及独立供应商池。
GET /v1/history?code=600000&start=2025-01-01&end=2025-12-31&period=daily&adjustment=raw&source=baostock：历史OHLCV；可指定as_of限制获取时间，覆盖不保证。
GET /v1/sources：最近成功/失败和耗时；probe主动测试两个独立spot源，双源一致率仅计算同日期/近时点有效样本。
dot应先读 /health 和 /v1/market，检查日期、时点、范围、quote_at及质量，再按快照ID读取；partial、null、过时不能放行原风控。盘后可使用真实15:00快照（如实际采集）；不得把18:30抓取时间冒充15:00。

## 自动运行（仅示例，未部署）
```sh
python -m market_data loop --interval 300
```
查询BaoStock交易日历，只有交易日交易时段才采集；日历失效不猜，按下次循环重试。默认5分钟为目标采样间隔，不保证准点或14:45/15:00；用实测时间与快照核验，必要时部署独立定时器。建议服务管理器重启策略与单实例锁，盘后独立运行daily补历史。先试运行5个交易日，核查分母覆盖≥99%、真实报价时间延迟≤60s、双源可比一致率≥99%、成功率≥99%；未达到说明缺口，不伪报达标。新增 stability --days 7 和 GET /v1/stability 汇总响应率、耗时、覆盖、同时间双源一致率、完整快照数；按自然日滚动，不能替代实际交易日计划成功率；没有样本则null。数据授权审核和5个实际交易日的网络验收仍需部署。
