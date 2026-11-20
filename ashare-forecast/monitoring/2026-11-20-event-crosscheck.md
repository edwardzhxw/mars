# 2026-11-20 盘前事件交叉核验（纳指收盘跌超 2%）

记录时间：2026-11-20 约 08:46（Asia/Shanghai）。只读研究，不改模型、不同步 GitHub、不交易。

阿基拉早报 `/workspace/wscn-20261120-am/brief.md` 仅作单源线索。本记录数字均来自独立公开来源。截至写入时，`monitoring/2026-11-20-preopen-check.md` 仍不存在；若 08:30 盘前例程随后写出或已向 Edward 推送同一事件，应视为同一条警戒，避免重复处理。

## 结论

**已触发既有事件警戒：11-19（美国交易日）纳斯达克综指收盘跌 2.25%，超过「纳指收盘跌超 2%」阈值。** 这是继 11-16（-2.49%）后本周第二次触及该警戒。标普、道指亦均收跌超过 2%。

不改 v1.2 / 行业层概率，不启用候选 C-2026-11-17-c。费城半导体（SOX）收跌约 2.41%，未到候选 -4%。布油结算与今晨报价仍在预测假设的 85–100 带内。上证 11-19 收盘仍在 1 个月震荡带 3554–3774 内，距下沿约 24 点，未到 80% 区间下沿 3457 的复盘线。

盘前影响：富时中国 A50 连续夜盘收跌 1.12%，隔夜指数层已有明显重定价，开盘偏压；按已采纳的美股→A 股映射，压力更可能落在科技/成长，而不是与美股 1:1。

## 1. 纳指及美股三大指数（已核，阈值已触发）

| 指数 | 收盘 | 涨跌 | 来源 |
|---|---:|---:|---|
| 纳斯达克综指 | 23879.20 | -550.69 点，**-2.25%** | CNBC、道琼斯/晨星；Investing.com 与 Motley Fool 百分比一致 |
| 标普 500 | 7175.83 | -2.02% | CNBC；Investing.com 百分比一致 |
| 道琼斯工业平均 | 49097.06 | -1101.11 点，-2.19% | CNBC；Investing.com 百分比一致 |

道琼斯市场数据稿按初步收盘值，写纳指「down 550.69 points or 2.25% today to 23879.20」。以 23879.20+550.69=24429.89 回算，跌幅为 2.25%，与 11-18 收盘 24429.885 衔接。

来源与时间（均换算为 Asia/Shanghai）：

- CNBC《Stock market news for Nov. 19, 2026》，页面更新 Thu, Nov 19 2026 5:20 PM EST（北京时间 11-20 06:20）：https://www.cnbc.com/2026/11/18/stock-market-today-live-updates.html
- 道琼斯/晨星 Data Talk，页面标注 Nov 19, 2026, 9:28:00 PM（时区未标明；若为 UTC 则对应北京时间 11-20 05:28）：https://www.morningstar.com/news/dow-jones/202611199618/nasdaq-composite-falls-225-to-2387920-data-talk
- Investing.com 收盘稿，Published / Updated Nov 19, 2026, 04:30–04:31 PM（按美东理解则为北京时间 11-20 05:30–05:31），写纳指 declined 2.25%、标普 fell 2.02%、道指 lost 2.19%：https://www.investing.com/news/stock-market-news/us-stocks-lower-at-close-of-trade-dow-jones-industrial-average-down-219-5040081
- Motley Fool，Nov 19, 2026 at 5:00 PM EST（北京时间 11-20 06:00），纳指 closed at 23,879, down 2.25%；标普 closed at 7,176, down 2.02%（点位四舍五入）：https://www.fool.com/coverage/stock-market-today/2026/11/19/stock-market-today-nov-19-nvidia-slides-as-investors-weigh-ceo-transition-fallout-despite-strong-q3-results/
- AP 稿 Updated 4:50 PM EST, November 19, 2026（北京时间 11-20 05:50）确认三大指数下跌，但对纳指写作 “sank 2.3%”（四舍五入），本记录不以 AP 为精确点位来源：https://apnews.com/article/wall-street-stocks-dow-nasdaq-2f178054aea79d282e5ccf8d62f26a28

新浪 `int_nasdaq` / `int_dji` / `int_sp500` 今晨打印值（纳指 22484 等）与上述已核收盘明显不符，判定为陈旧或错价，不采用。

## 2. 英伟达、VIX、SOX（核对阿基拉线索，不改规则）

**英伟达（已核，与线索一致）：** 常规交易收 **145.98 美元，-4.98 美元，-3.30%**（前收 150.96）。Motley Fool 标注 As of 4:00 PM ET 11/19/26（北京时间 11-20 05:00）：同上 Fool 链接。Yahoo Finance 日线与 NVIDIA IR 历史价同为 11-19 收 145.98：https://finance.yahoo.com/quote/NVDA/history/ ；https://investor.nvidia.com/stock-info/stock-quote-and-chart/

**VIX（与线索有 0.03 点差异，以官方收盘为准）：**

- Cboe 官网「as of November 19, 2026」：VIX Spot **28.44**，Change +15.80%（+3.88），Prev. Close 24.56。https://www.cboe.com/tradable-products/vix/
- Yahoo ^VIX 日线收 **28.44**（高 29.13 / 低 21.84），页面写 At close: November 19 at 3:15:01 PM CST（VIX 常规收盘时点；北京时间 11-20 05:15）：https://finance.yahoo.com/quote/%5EVIX/history/

阿基拉所报 28.47，与 Investing.com 收盘稿「up 15.92% to 28.47」一致，应视为收盘附近快照，不是 Cboe/Yahoo 官方收盘 28.44。差异不影响本次事件判定。

**费城半导体 SOX（已核，未到候选 -4%）：** 收 **9419.72**，前收 9652.80，跌约 233 点、**-2.41%**（9419.72/9652.80-1=-2.41%）。CNBC 报价页 Last | 5:15 PM EST（北京时间 11-20 06:15）为 9,419.722 −233.074，百分比打印 -2.42%（四舍五入差异），点位一致：https://www.cnbc.com/quotes/.SOX 。Yahoo ^SOX 日线收 9,419.72（高 10,109.88 / 低 9,412.19）：https://finance.yahoo.com/quote/%5ESOX/history/ 。**未达到候选 C-2026-11-17-c 的 SOX≤−4%；该候选不是已采纳概率规则，不启用、不改模型。**

## 3. A50、布油、上证 11-19 收盘

**富时中国 A50 连续夜盘（已核）：收 12553 点，-1.12%。**

- 同花顺 7x24，2026-11-20 05:16:50：https://news.10jqka.com.cn/20261120/c682020229.shtml
- 每日经济新闻，2026-11-20 05:31:42：https://www.nbd.com.cn/articles/2026-11-20/4653264.html
- 财联社电报，ctime 对应北京时间 11-20 05:16:18：https://www.cls.cn/detail/2539538
- 新浪期货 `hf_CHA50CFD` 05:14:54（2026-11-20）最新价 12552.450，昨结算 12695.000，（12553-12695）/12695=-1.12%，与快讯一致。

较 11-19 盘前例程所记夜盘仅 -0.42%，本次隔夜重定价更明显，但仍远小于美股现金跌幅。

**布油（已核，仍在 85–100 带内）：** 1 月 ICE 布伦特结算 **91.98 美元，+0.03 美元 / +0.03%**。

- 路透（Yahoo 转载），Thu, November 19, 2026 at 3:42 p.m. EST（北京时间 11-20 04:42）：Brent settled up 3 cents, or 0.03%, at $91.98；WTI settled at $83.21（-0.06%，8 月 26 日以来最低）。https://ca.finance.yahoo.com/news/oil-settles-flat-hormuz-disruptions-204200455.html
- 道琼斯/晨星 Data Talk，页面标注 Nov 19, 2026, 8:13:00 PM（时区未标明；若为 UTC 则对应北京时间 11-20 04:13）：Front Month ICE Brent for Jan. delivery ... to $91.98。https://www.morningstar.com/news/dow-jones/202611198337/front-month-ice-brent-crude-rose-003-to-settle-at-9198-data-talk

今晨新浪 `hf_OIL` 07:00:00（2026-11-20）最新价 92.681，昨结算字段 91.950（与官方结算 91.98 差 0.03，今晨点位仅作带内观察），仍在 85–100。WTI 低于 85 是能源板块观察项，不触发指数层油价假设证伪。

**上证 11-19 收盘（已核）：3577.62，-0.28%。** 仍在 1 个月震荡带 **3554–3774** 内，距下沿约 23.6 点。

- 新华社英文，2026-11-19 15:29:30（按北京时间理解）：down 0.28 percent to 3,577.62 points；深成指 10583.20，-0.71%。https://english.news.cn/20261119/740d4ca4dd66429c9d637125004287b3/c.html
- 新浪行情 `s_sh000001`：3577.6174，-10.2143，-0.28%。
- 汇通财经 2026-11-19 15:01、21 世纪经济报道 17:40 收评与上述点位一致。

1 个月层 80% 区间下沿 3457 未触及，无需因收盘跌出震荡带而紧急复盘。今日尚未开盘，11-20 收盘另计。

## 4. 盘前影响与规则处置

1. **事件层：** 「纳指收盘跌超 2%」已触发，应作重大变化警戒，而不是静默。本周 11-16 已触发过一次（-2.49%）。按既有纪律：事件事实两路核实后可汇报，但对已发布概率的调整须符合事件层上限，且**本次核验不改模型、不改已发布 1 个月概率**。新一周预测仍待周五收盘后周报更新。
2. **映射：** 已采纳口径为标普 20 日对沪指 β 约 0.39、对上证信息约 0.93。A50 夜盘 -1.12% 与「指数层有压力、但小于美股跌幅，结构上更伤成长」一致，不能把纳指 -2.25% 直接平移为上证同等跌幅。
3. **候选规则：** C-2026-11-17-c（SOX≤−4% 或纳指≤−2%）中，纳指条件与已采纳警戒重叠，但 SOX -2.41% 未达 -4%。候选未经完整回测，不写入正式预测。
4. **未采用的单源/补充：** 新浪今晨 NQ 08:44:07 最新 26429.57、昨结算 26600.25，约 -0.64%，仅单源，只说明美股收盘之后亚洲早盘未见大幅回补；不作为第二条独立触发。新浪国际指数接口点位作废。

## 5. 与阿基拉早报的差异

- 「三大指数跌超 2%」：已核，成立（标普恰好 -2.02%）。
- NVDA 145.98（-3.30%）：已核，一致。
- VIX 28.47：与官方收盘 28.44 不符，见第 2 节。
- SOX -2.41%：已核，成立；未到 -4%。
- 费半「未到模拟盘 3% 硬否决线」是模拟盘口径，与本预测层已采纳阈值不是同一条规则，此处不沿用。
