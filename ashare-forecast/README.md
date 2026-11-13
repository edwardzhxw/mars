# A 股中期走势预测体系（v1.2）

周度到月度的 A 股大势与板块预测体系，按预测误差持续迭代。外部信息只是输入，不等于结论；每条预测都写明概率、区间、证伪条件与结算日，事后打分、归因、修订。**不构成投资建议。**

- 版本：指数层 v1.2（2026-11-11，三轮复核后未改）；行业层 v1.0（2026-11-13，申万一级 31 行业，不改指数预测数字）
- Page：https://cursor.com/canvas/store-7d09e07a-b35c-408c-a6c1-c32c319e5b12/fdc7359e-fd89-4880-8dd6-08fbf1b5f7e1
- 预测对象：上证综指（主）、沪深 300（辅）、上证行业指数（板块映射）
- 预测期限：1 周（5 个交易日）、1 个月（20 个交易日）、宏观阶段 1–3 个月与 6–12 个月

## 目录

| 路径 | 内容 |
|---|---|
| `methodology/01-overview.md` | 体系总览、分层结构、合成规则、输出格式 |
| `methodology/02-macro-regime.md` | 宏观周期与历史演变层（中/美/日对照、阶段转换、政策反应函数、验证） |
| `methodology/03-valuation-erp.md` | 估值与风险溢价层 |
| `methodology/04-flows-sentiment.md` | 资金与情绪层 |
| `methodology/05-events-policy.md` | 事件、政策与外部冲击层 |
| `methodology/06-index-vs-sector.md` | 指数与板块分开映射（β 表仍适用；概率预测见 08） |
| `methodology/07-scoring-and-error-taxonomy.md` | 校准评分、错误归因分类、修正规则 |
| `methodology/08-sector-forecast.md` | 行业层（申万一级）方法、验证门槛与采纳纪律 |
| `history/macro-episodes.md` | 历史宏观案例复盘与当前类比 |
| `backtest/` | 数据拉取与回测脚本、`results/*.csv`、`backtest-report.md`；v1.1 验证 `07`–`14` 与 `validation-2026-11-10.md`；v1.2 验证 `15`–`17` 与 `validation-2026-11-11.md`；11-11 下午三轮复核 `18`–`20` 与 `validation-2026-11-11-pm.md`；行业层 `21`/`22`/`25`、`sectorlib.py` 与 `sector-validation-2026-11-13.md` |
| `predictions/current-forecast.md` | 指数层当前预测（v1.2 规则，数值与 v1.1 相同，基准 2026-11-10 收盘；11-11 下午三轮复核后未改）；v1 版存档 `archive-v1-2026-11-10.md` |
| `predictions/sector-current.md` | 行业层当前预测（基准 2026-11-12 收盘；指数数字不在此改写） |
| `predictions/predictions_log.csv` | 预测日志（逐条结算） |
| `lessons/errors-and-fixes.md` | 已知教训与修正 |
| `sources.md` | 信息源清单与交叉核实规则 |
| `CHANGELOG.md` | 版本记录 |
| `docs/system-flow.png` | 系统运行流程图（`docs/draw_system_flow.py` 生成） |

## 系统运行流程

![系统运行流程](docs/system-flow.png)

```mermaid
flowchart TD
  subgraph IN[① 多源输入]
    A1[官方一手<br/>统计局/央行/财政部/证监会/交易所]
    A2[国内财经媒体<br/>财联社/一财/证券时报/上证报/东财]
    A3[海外媒体<br/>路透/CNBC/彭博/FT]
    A4[行情数据<br/>指数/成交/融资/ETF/A50/美股/大宗]
    A5[X 公开内容<br/>仅作线索]
    A6[阿基拉补充<br/>华尔街见闻早午报/会员文章]
  end
  IN --> V[② 交叉核实<br/>≥2 个独立来源，官方优先；单源标“未核实”]
  V --> L1[L1 宏观阶段<br/>货币-信用/增长-通胀/库存·地产·债务·外部]
  V --> L2[L2 估值与风险溢价<br/>股息率-10Y/ERP/PE 分位]
  V --> L3[L3 资金与情绪<br/>成交/融资/ETF/北向/波动率]
  V --> L4[L4 事件与外部冲击<br/>政策日程/地缘/油价/美联储]
  V --> L5[L5 指数与板块分开映射 / 行业层三分类与区间]
  L1 & L2 & L3 & L4 & L5 --> P[④ 概率预测<br/>方向：基准率先行→分层加权；3个月用等权组合<br/>三分类：波动率条件分布+方向平移；上证在衰退象限改用气候基准<br/>区间：保形预测（期末80%·盘中路径90%）；行业层独立输出]
  P --> O1[每日 8:30 盯盘] & O2[周五收盘后周报] & O3[紧急报告] & O4[参考版给 Vivy]
  O1 & O2 & O3 & O4 --> S[⑥ 实际结果对照与评分<br/>Brier/命中率 vs 基准/区间覆盖率]
  S --> E[⑦ 错误归因<br/>变量遗漏/权重错/数据错/regime 未识别/事件冲击/情绪资金误判]
  E --> C[⑧ 修订候选]
  R[每月新方法论检索<br/>Google/X/学术/卖方] --> C
  C --> G{验证门槛·两轮<br/>①历史行情样本外+宏观阶段回测<br/>②换方法复核：换标的/起点/bootstrap/剔除因子}
  G -- 通过 --> U[采纳：版本号+1<br/>更新 methodology + CHANGELOG]
  G -- 未通过或后两轮推翻 --> N[回退为观察项]
  U -. 反馈闭环 .-> L1
  U -. 反馈闭环 .-> L5
```

## 怎么复现

```bash
cd ashare-forecast
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python backtest/01_fetch_data.py        # 拉数据（单个源失败不影响其他）
python backtest/01b_fetch_rest.py brent # 单独补拉某个源，可选名见脚本
python backtest/02_build_panel.py       # 日度/月度面板（含发布滞后对齐）
python backtest/03_backtest.py          # 单因子、等权合成、宏观阶段、拐点、类比
python backtest/04_v1_model.py          # v1 正式模型样本外 + 当前读数
python backtest/05_episodes_v1.py       # 历史阶段复盘
python backtest/06_report.py            # 生成 backtest/backtest-report.md
python backtest/15a_prep_inventory.py  # 清洗统计局库存与 PMI 分项（可选）
python backtest/15_round1_v12.py       # v1.2 第一轮（校准/日历/库存）
python backtest/16_round2_v12.py       # v1.2 第二轮（换标的/bootstrap）
python backtest/17_forecast_v12.py     # v1.2 当前预测
python backtest/18_round1_v13.py       # 11-11 下午第一轮（区间/组合新方法）
python backtest/19_round2_v13.py       # 第二轮（换标的/起点/bootstrap）
python backtest/20_round3_v13.py       # 第三轮（非重叠/逐年剔除/换块长）
python backtest/21_fetch_sw_l1.py      # 申万一级 31 行业日线（截止 11-12，写入 data/sw_l1/）
python backtest/22_sector_validate.py  # 行业层三轮验证
python backtest/25_sector_forecast.py  # 行业层当前预测（不改指数层文件）
python docs/draw_system_flow.py         # 重画流程图
```

## 迭代节奏

- **每次预测**：写进 `predictions/predictions_log.csv`，到期按 07 号文件规则结算。
- **每周五**：结算到期预测，偏差大的写进 `lessons/errors-and-fixes.md`。
- **每月第一个周末**：检索新方法论（Google/X/学术/卖方），候选进入验证门槛；重跑回测。
- **采纳规则**：任何改动都要同时通过“历史行情样本外”和“历史宏观阶段/案例”两项验证，才升版本号并记入 `CHANGELOG.md`。
