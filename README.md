# mars

私有仓库，两块内容互不改写：Vivy 的 A 股纸面模拟盘，和阿童木的 A 股中期预测体系（策略）。

## Vivy · A股纸面模拟盘

记录纸面账本、盘中工具，以及选股/交易学习总结。

目标：把选股胜率往 **70%** 推；每笔写明理由与复盘，少追高、严止损。

### 目录

- `ashare-sim/` — 账本（`account.json` / `trades.jsonl` / `notes.md` / `watchlist.json`）与盯盘脚本
- `learning/` — 经验总结与交易复盘

规则摘要：仅上证/深证 A 股及场内 ETF；佣金双边 0.025%（最低 5 元）；卖出印花税 0.05%（ETF 通常免）；T+1；纸面账户。

初始资金：20000 CNY · 复盘目标约 2026-12-05。

## 阿童木 · A股预测体系（策略）

目录：`ashare-forecast/`。周度到月度的 A 股大势与板块预测。外部信息只是输入，不等于结论；每条预测都写明概率、区间、证伪条件与结算日，事后打分、归因、修订。

- 版本：指数层 v1.2（2026-11-11，三轮复核后未改）；行业层 v1.0（2026-11-13，申万一级 31 行业，不改指数预测数字）
- 预测对象：上证综指（主）、沪深 300（辅）、申万一级行业
- 预测期限：1 周（5 个交易日）、1 个月（20 个交易日）、宏观阶段 1–3 个月与 6–12 个月
- 当前预测：[`ashare-forecast/predictions/current-forecast.md`](ashare-forecast/predictions/current-forecast.md)；行业层见 [`ashare-forecast/predictions/sector-current.md`](ashare-forecast/predictions/sector-current.md)
- 体系总览与复现步骤：[`ashare-forecast/README.md`](ashare-forecast/README.md)
- 系统流程图：[`ashare-forecast/docs/system-flow.png`](ashare-forecast/docs/system-flow.png)

### 核心思路

1. **基准率先行**：先问历史上同类情形涨/跌/震荡各占多少，再用当前证据调整。
2. **分层合成，不押单一指标**：宏观阶段 → 估值与风险溢价 → 资金与情绪 → 事件与外部冲击 → 指数与板块分开映射。
3. **只用样本外站得住的东西**：改方法必须同时通过历史行情样本外和历史宏观阶段验证，再经独立第三轮复核，才升版本并写入方法论。
4. **输出始终是概率 + 区间 + 证伪条件**，不给单点结论；到期用 Brier、方向命中率和区间覆盖率结算。

### 分层与合成（v1.2）

| 层 | 内容 | v1 权重 |
|---|---|---|
| L1 宏观阶段 | 货币-信用、增长-通胀、库存/地产/债务/外部周期 | 0.5（与 L2 合成为“月度层”） |
| L2 估值与风险溢价 | 股息率-10Y 利差、ERP、PE 分位 | 并入月度层 |
| L3 资金与情绪 | 成交、融资、量价、波动率 | 0.2 |
| L4 事件与外部冲击 | 政策日程、地缘、油价、美股、美联储 | 人工调整上限 ±10 个百分点，必须写理由 |
| 历史类比 | 宏观状态最近邻、同类阶段统计 | 0.3 |
| L5 指数/板块映射 | 外部变量对综指和板块的不同 β | 用于板块，不改指数概率 |

方向：1 个月 = 0.5 × 月度层 + 0.2 × 日度层 + 0.3 × 历史类比；1 周 = 0.3 × 5 日层 + 0.7 × 基准率；3 个月方向用 Rapach 等权组合。

三分类：用波动率条件分布给出跌/震荡/涨（震荡带：1 周 ±1.5%，1 个月 ±3%）。若可观测（上月）增长-通胀象限为「衰退」，上证综指三分类改用气候基准。区间用分裂保形预测（期末 80%、盘中路径 90%）。

### 方法论文件

| 路径 | 内容 |
|---|---|
| `ashare-forecast/methodology/01-overview.md` | 体系总览、分层结构、合成规则、输出格式 |
| `ashare-forecast/methodology/02-macro-regime.md` | 宏观周期与历史演变层 |
| `ashare-forecast/methodology/03-valuation-erp.md` | 估值与风险溢价层 |
| `ashare-forecast/methodology/04-flows-sentiment.md` | 资金与情绪层 |
| `ashare-forecast/methodology/05-events-policy.md` | 事件、政策与外部冲击层 |
| `ashare-forecast/methodology/06-index-vs-sector.md` | 指数与板块分开映射 |
| `ashare-forecast/methodology/07-scoring-and-error-taxonomy.md` | 校准评分、错误归因分类、修正规则 |
| `ashare-forecast/methodology/08-sector-forecast.md` | 行业层方法、验证门槛与采纳纪律 |
| `ashare-forecast/CHANGELOG.md` | 版本记录 |
| `ashare-forecast/sources.md` | 信息源清单与交叉核实规则 |
