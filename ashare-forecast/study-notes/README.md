# ashare-forecast 学习笔记索引

本目录只放与预测方法论有关的学习笔记，不等于已采用的方法。正式方法仍以 `/workspace/ashare-forecast/methodology/` 与 `sources.md` 为准。不要把本目录与 `ashare-sim/` 或顶层 `learning/` 混用。

## 本目录条目

| 日期（北京时间） | 文件 | 性质 | 说明 |
|---|---|---|---|
| 2026-11-11 晚间 | [2026-11-11-evening-valuation-horizons.md](./2026-11-11-evening-valuation-horizons.md) | 论文 / 理论学习，**不是**完整视频观看 | 估值为何难以预测短期涨跌，以及宏观阶段如何影响它；对照 v1.2 边界，不改模型。文首第 0 节有最终结论与累计真实活跃时长。正文分四阶段：原理论与期限结构、RSZ/Henkel 与 A 股两篇、表 5–6 与 Farmer 附录、以及 Croushore-Stark 1999 年工作论文关于实时数据与修订。阶段时间、来源与修正痕迹保留在同一文件中。 |
| 2026-11-14 周末 | [2026-11-14-weekend-interval-calibration.md](./2026-11-14-weekend-interval-calibration.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 区间预测的条件覆盖：保形分数的波动率归一化、HAR/Parkinson、自适应保形 ACI/AgACI。诊断发现现行 σ20 口径低波档覆盖 72.8%、高波档 90.9%，σmix 可拉平；列为候选 C-2026-11-14-a 待三轮回测，未改 v1.2。 |
| 2026-11-15 周末 | [2026-11-15-weekend-industry-momentum.md](./2026-11-15-weekend-industry-momentum.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 行业动量 / 反转与因子动量（Arnott-Kalesnik-Linnainmaa、A 股因子动量、残差动量及 A 股行业动量文献）。申万一级周频诊断：过去 4 周截面动量对下周相对收益 IC +0.026（t 2.6），前后 1/5 价差约 0.23%/周，三段子样本稳定但后两段不显著；对绝对三分类帮助很小。列为候选 C-2026-11-15-a 待三轮回测，未改行业层与 v1.2。 |
| 2026-11-21 周末 | [2026-11-21-weekend-us-ashare-spillover.md](./2026-11-21-weekend-us-ashare-spillover.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 美股对 A 股的隔夜溢出与现行「纳指跌超 2%」规则：溢出主要在次日开盘，白天部分回吐，次日收盘之后 5 日几乎没有剩余漂移；二元阈值是好的开盘警报，但不是好的月度平移。列为候选 C-2026-11-21-a 待三轮回测，未改 v1.2。 **2026-11-24 更正：** 该诊断的 `ndx.csv` 是 Nasdaq-100，不是 Nasdaq Composite。93.1% 低开等原数字保留为 Nasdaq-100 观察，不能验证综合指数跌超 2% 报警。见该笔记文首与第 6 节，以及 [研究校正](../research-progress/2026-11-24-interval-round1/us-spillover-data-correction-and-next.md)。 **2026-11-24 下午：** 第一轮扩展窗口样本外见 [research-progress/2026-11-24-us-spillover-oos](../research-progress/2026-11-24-us-spillover-oos/README.md)。隔夜线性技能成立，用同一信号改一周三分类或一个月概率不成立；仍不是正式采纳。 |
| 2026-11-22 周末 | [2026-11-22-weekend-epu-ashare.md](./2026-11-22-weekend-epu-ashare.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 经济政策不确定性（EPU）与贸易政策不确定性（TPU）对 A 股 1 周 / 1 个月方向、波动与下行尾部的条件作用；对照 GPR。大陆报 EPU/TPU 全样本无稳定下月技能，2020 年后符号翻转，当前滞胀与宽货币紧信用格子没有「高 EPU 加厚左尾」的证据。不建议进入正式回测，未改 v1.2。 |
| 2026-11-27 工作日 | [2026-11-27-weekday-sox-composite-spillover.md](./2026-11-27-weekday-sox-composite-spillover.md) | 论文阅读 + 同日第一轮扩展窗口样本外对照，**不是**完整视频观看，不是正式采纳 | 通读周新苗等（2025）《中国软科学》第 4 期全文 PDF（SOX 与纳斯达克综合指数对申万电子 / 上证）。同日完成 C-2026-11-17-c 第一轮：事件日低开与一周跌档频率更高，但主规格相对 vol-mix 的 Brier 技能为负，不支持写入正式事件层。未改 v1.2。 |
| 2026-11-28 周末 | [2026-11-28-weekend-vol-managed-portfolios.md](./2026-11-28-weekend-vol-managed-portfolios.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 波动率管理组合（Moreira–Muir 2017）与「高波动是否应改变方向概率」。美国市场上高波动后均值–方差权衡变差，但 Cederburg 等指出 spanning alpha 不能直接当样本外规则；A 股文献相互冲突。本地上证/沪深300/中证500/创业板诊断：波动会持续，高波档更常大涨也更常大跌，滞后波动对 1 周/1 月方向没有稳定技能。不设候选、不进入正式回测，未改 v1.2。 |
| 2026-11-29 周末 | [2026-11-29-weekend-northbound-flows.md](./2026-11-29-weekend-northbound-flows.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 北向资金净流入能否预测上证 1 周 / 1 个月方向。早期文献（至 2018/2020）有过短期指数预测力，但上证本身并不强；2018 年识别码改革后，个股可预测性很大一部分来自「伪外资」内部人。本地诊断：2015–2020 日频领先相关存在，2021 年以后消失，周频样本外 \(R^2\) 为负；2024-08-19 起官方不再公布每日净买额。不设候选、不进入正式回测，未改 v1.2。 |
| 2026-11-30 工作日 | [2026-11-30-weekday-interval-lower-tail.md](./2026-11-30-weekday-interval-lower-tail.md) | 论文阅读 + 同日下沿/早期路径诊断对照，**不是**完整视频观看，不是正式采纳 | 通读 Aich, Aich, Jain（2026）arXiv:2507.05470v7 全文 PDF（滚动共形区间；覆盖接近目标不等于下沿校准，覆盖与 Winkler 评分可分开）。同日完成 C-2026-11-14-a 诊断：σmix 新下沿漏检是收窄造成，早期路径评分变差来自漏检罚项被放大。候选仍不通过，未改 v1.2。 |

## 2026-11-24 事实更正与后续实验

11-21 笔记里的「纳指」统计来自 `data/ndx.csv`（抓取符号 `.NDX`，即 Nasdaq-100），不是纳斯达克综合指数。原研究数字不撤销，但不能用来验证现行综合指数跌超 2% 的报警，也不改一个月 28/56/16 或正式方法。校正全文：[`us-spillover-data-correction-and-next.md`](../research-progress/2026-11-24-interval-round1/us-spillover-data-correction-and-next.md)。同日上午研究归档是 σmix 区间第一轮（4 指数 + 16 行业，伪样本外，未全面通过，下沿未修复，不是采纳）：[`2026-11-24-interval-round1/README.md`](../research-progress/2026-11-24-interval-round1/README.md)。同日下午已按校正后的规格完成 C-2026-11-21-a 第一轮扩展窗口样本外：[`2026-11-24-us-spillover-oos/README.md`](../research-progress/2026-11-24-us-spillover-oos/README.md)。 **2026-11-27 工作日：** 已补齐可核验的纳斯达克综合指数与 SOX 历史，并完成 C-2026-11-17-c 第一轮扩展窗口样本外，见 [research-progress/2026-11-27-us-composite-sox-17c](../research-progress/2026-11-27-us-composite-sox-17c/README.md)；论文阅读见 [2026-11-27-weekday-sox-composite-spillover.md](./2026-11-27-weekday-sox-composite-spillover.md)。第一轮不支持写入正式事件层，未改其他学习状态。 **2026-11-30 工作日：** 已对 C-2026-11-14-a 第一轮冻结预测做下沿与早期路径评分诊断，见 [research-progress/2026-11-30-interval-lower-tail](../research-progress/2026-11-30-interval-lower-tail/README.md)；论文阅读见 [2026-11-30-weekday-interval-lower-tail.md](./2026-11-30-weekday-interval-lower-tail.md)。候选仍不通过，未改其他学习状态。

## 子目录

- [`youtube/`](./youtube/)：另一次学习线的 YouTube / 官方课程材料索引与笔记。其内部状态（含「仅文本学习」「内容分析完成但 1× 播放未确认」等）以该子目录既有 README 为准。本文件只做入口，**不修改**那些既有状态。
