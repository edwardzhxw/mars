# 文件清单与同步边界（2026-11-30）

仅同步本轮新增或本轮更新的 `ashare-forecast/` 文件；不要带入 methodology/、predictions/、ashare-sim/ 或顶层 learning/。不要改 2026-11-24-interval-round1 目录。不要在本轮补传 2026-11-27-us-composite-sox-17c（该目录目前不在仓库中，属既有缺口，不是本轮产物）。

## 应同步

- `research-progress/README.md`：在既有 11-24 条目后追加 11-27 进度说明（与学习笔记索引已有表述一致）和 11-30 诊断入口。
- `research-progress/2026-11-30-interval-lower-tail/`：本轮协议、脚本、结果、论文副本与说明。
- `study-notes/2026-11-30-weekday-interval-lower-tail.md`
- `study-notes/README.md`：仅追加 11-30 行和后续实验一句，不改既有条目状态。

内容文件 SHA256 见同目录 `artifact-sha256.json`。本轮脚本依赖已在仓库中的 `research-progress/2026-11-24-interval-round1/results/oos_predictions.csv.gz`，不要覆盖该文件。

## 不需同步

- 第一轮 `2026-11-24-interval-round1/**`（只读）
- 其他研究目录、正式方法、预测、监测
- 本机 `/tmp` 草稿
