# 文件清单与同步边界

仅同步 `ashare-forecast/research-progress/` 下列研究文件；不要带入 methodology/、predictions/、ashare-sim/ 或顶层 learning/。

## 应同步

- `research-progress/README.md`：加速流入口。
- `research-progress/2026-11-24-interval-round1/README.md`（11619 bytes）
- `research-progress/2026-11-24-interval-round1/edward-summary.md`（1148 bytes）
- `research-progress/2026-11-24-interval-round1/input-manifest.json`（8761 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801010.csv.gz`（189787 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801030.csv.gz`（194003 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801040.csv.gz`（191431 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801050.csv.gz`（195889 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801080.csv.gz`（192941 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801110.csv.gz`（190689 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801120.csv.gz`（196671 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801130.csv.gz`（187419 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801140.csv.gz`（188255 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801150.csv.gz`（196368 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801160.csv.gz`（190251 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801170.csv.gz`（190369 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801180.csv.gz`（193619 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801200.csv.gz`（191865 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801210.csv.gz`（190510 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801230.csv.gz`（187931 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801710.csv.gz`（92914 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801720.csv.gz`（91170 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801730.csv.gz`（95916 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801740.csv.gz`（90188 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801750.csv.gz`（94727 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801760.csv.gz`（88278 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801770.csv.gz`（92319 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801780.csv.gz`（91346 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801790.csv.gz`（91506 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801880.csv.gz`（93742 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801890.csv.gz`（91007 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801950.csv.gz`（90613 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801960.csv.gz`（34018 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801970.csv.gz`（33709 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/801980.csv.gz`（34191 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/csi500.csv.gz`（126562 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/cyb.csv.gz`（95865 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/hs300_daily_em.csv.gz`（149361 bytes）
- `research-progress/2026-11-24-interval-round1/inputs/sh_index_daily_em.csv.gz`（232744 bytes）
- `research-progress/2026-11-24-interval-round1/next-stream-data-audit.json`（8522 bytes）
- `research-progress/2026-11-24-interval-round1/protocol-amendment-calendar.json`（1128 bytes）
- `research-progress/2026-11-24-interval-round1/protocol.json`（2530 bytes）
- `research-progress/2026-11-24-interval-round1/reproduction-check.json`（771 bytes）
- `research-progress/2026-11-24-interval-round1/requirements.txt`（27 bytes）
- `research-progress/2026-11-24-interval-round1/results/coverage_audit.csv`（5032 bytes）
- `research-progress/2026-11-24-interval-round1/results/oos_predictions.csv.gz`（1634419 bytes）
- `research-progress/2026-11-24-interval-round1/results/paired_score_tests.csv`（13048 bytes）
- `research-progress/2026-11-24-interval-round1/results/paired_summary.csv`（34818 bytes）
- `research-progress/2026-11-24-interval-round1/results/run-metadata.json`（786 bytes）
- `research-progress/2026-11-24-interval-round1/results/summary.csv`（93542 bytes）
- `research-progress/2026-11-24-interval-round1/run.log`（3178 bytes）
- `research-progress/2026-11-24-interval-round1/run_experiment.py`（12153 bytes）
- `research-progress/2026-11-24-interval-round1/session-calendar-audit.json`（14966 bytes）
- `research-progress/2026-11-24-interval-round1/us-spillover-data-correction-and-next.md`（4164 bytes）
- `research-progress/2026-11-24-interval-round1/write_report.py`（12598 bytes）
- 同目录 `FILE-LIST.md`、`artifact-sha256.json`：交接索引与摘要校验。

## 不需同步的本地审计副本

- `invalid-rowcalendar-results/`、`first-run.log`：在发现缺交易日后隔离的按行日历结果；不作为研究证据。
- `replay-results/`、`replay.log`：重复运行副本，已核实与 canonical `results/` 数值完全一致，结论见 `reproduction-check.json`。

全量数值以 `results/` 为准。数据快照必须保留，否则离开当前 box 无法无网络复现。
后续父代理通过 cloud agent 做 GitHub 同步；本轮没有创建提交、推送、PR、Page 或任何对外消息。
