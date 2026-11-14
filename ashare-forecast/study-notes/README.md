# ashare-forecast 学习笔记索引

本目录只放与预测方法论有关的学习笔记，不等于已采用的方法。正式方法仍以 `/workspace/ashare-forecast/methodology/` 与 `sources.md` 为准。不要把本目录与 `ashare-sim/` 或顶层 `learning/` 混用。

## 本目录条目

| 日期（北京时间） | 文件 | 性质 | 说明 |
|---|---|---|---|
| 2026-11-11 晚间 | [2026-11-11-evening-valuation-horizons.md](./2026-11-11-evening-valuation-horizons.md) | 论文 / 理论学习，**不是**完整视频观看 | 估值为何难以预测短期涨跌，以及宏观阶段如何影响它；对照 v1.2 边界，不改模型。文首第 0 节有最终结论与累计真实活跃时长。正文分四阶段：原理论与期限结构、RSZ/Henkel 与 A 股两篇、表 5–6 与 Farmer 附录、以及 Croushore-Stark 1999 年工作论文关于实时数据与修订。阶段时间、来源与修正痕迹保留在同一文件中。 |
| 2026-11-14 周末 | [2026-11-14-weekend-interval-calibration.md](./2026-11-14-weekend-interval-calibration.md) | 论文学习 + 快速诊断，**不是**正式回测，未看视频 | 区间预测的条件覆盖：保形分数的波动率归一化、HAR/Parkinson、自适应保形 ACI/AgACI。诊断发现现行 σ20 口径低波档覆盖 72.8%、高波档 90.9%，σmix 可拉平；列为候选 C-2026-11-14-a 待三轮回测，未改 v1.2。 |

## 子目录

- [`youtube/`](./youtube/)：另一次学习线的 YouTube / 官方课程材料索引与笔记。其内部状态（含「仅文本学习」「内容分析完成但 1× 播放未确认」等）以该子目录既有 README 为准。本文件只做入口，**不修改**那些既有状态。
