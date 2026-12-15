# 怎样给 dot 更新规则

1. 修改[热点规则](heat.md)、[个股形态](screen.md)、[风险规则](risk.md)或[日报格式](../templates/report.md)。只改 README 不会改变 dot 的筛选规则。
2. 调整版本时一起改首页版本、版本记录与相关示例。若改热度条件，请同步核对 [Python 检查函数](../tools/heat.py) 与 [边界测试](../tests/test_heat.py)。若改仓位公式，检查离线计算器。
3. 在根目录运行以下命令，连同生成的 DOT.md 一起提交。可直接让助手按这套流程完成。dot 每次只需读取 main 上的 DOT.md，不依赖 Python 或本地环境。

```sh
python tools/build_dot.py
python tools/build_dot.py --check
python -m unittest discover -s tests
node --test tests/risk.test.cjs
```

## 盘中与周末任务

直接编辑根目录 INTRADAY.md 与 WEEKEND.md，分别维护文件首尾的同一版本号。两份文件独立读取，不会随构建 DOT.md 被覆盖。盘中必须有当前封板，新闻不作为选股凭证，收盘继续使用正式封板。调整运行时点时需同步更新定时任务。

## 离线验证的范围

`tools/heat.py` 只检查板块涨停、联动及个股热度路径，不下载行情，不检查完整形态、公告与组合风险。使用 Python 3 标准库，调用与模拟数据见测试文件。测试代码均为虚构标识，禁止用于真实交易。

- `board(y,d)` 接受同一板块相邻两个交易日的数据。交易日是否相邻、成分是否完整、共享产业驱动是否真实均由上游核验。date 为 YYYY-MM-DD，board 为板块代码，phase 必须是 close，verified 为布尔值。count 为剔除不适用证券后的成分总数。members 内按六位字符串 code 给出未复权 close、实际 upper、涨跌幅 pct（3 表示 3%）。两日都需给出板块涨幅 pct。D 还需给出共同驱动 shared、基准涨幅 benchmark 和成交额相对前五日倍数 amount_ratio。返回 pass、exclude 或 unknown 以及证据。rest 为剔除封板后的 up、down、flat 家数，previous 为昨日有效代码。
- `path(result,stock)` 检查代码及板块归属、直接业务证据 linked、两日量价与未来事件。技术价格字段使用可比口径；sector_pct 为同期板块涨幅，vol_ratio 为相对前 5 日均量倍数。event.offset 须由实际日历算出，外部核实原文、时间与业务关系后才标记 verified。两日个股涨幅和板块涨幅须与对应行情核对，函数不验证外部来源和实时事件是否已发生。pullback 仅在完整 B 形态通过后为真。
- 单元测试只测判断一致性，模拟数据不验证行情渠道、收益或 dot 的访问权。完整回测另按[复盘方法](review.md)执行。
