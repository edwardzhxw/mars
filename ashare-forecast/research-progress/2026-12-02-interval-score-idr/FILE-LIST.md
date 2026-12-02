# 文件清单与同步边界（2026-12-02）

仅同步本轮新增或本轮更新的 `ashare-forecast/` 文件；不要带入 methodology/、predictions/、ashare-sim/ 或顶层 learning/。不要改 2026-11-24-interval-round1、2026-11-30-interval-lower-tail、2026-12-01-interval-exception-tests 或其他研究目录。不要在本轮补传 2026-11-27-us-composite-sox-17c（该目录目前如仍不在仓库中，属既有缺口，不是本轮产物）。不要改既有月度检视和 YouTube 笔记正文，只允许在研究进度索引和学习笔记索引末尾追加本轮条目。

若 2026-12-01 工作日笔记因当时云端代理额度不足仍未进仓库，不要在本轮顺手补传，以免把两轮范围混在一起；在同步报告里如实说明即可。

## 应同步

- `research-progress/README.md`：在既有 12-01 工作日条目后追加本轮入口，不改前面各条。
- `research-progress/2026-12-02-interval-score-idr/`：本轮协议、脚本、结果与说明。不要把 `scratch/` 空目录或 `/tmp` 草稿算进同步范围。
- `study-notes/2026-12-02-weekday-interval-score-idr.md`
- `study-notes/README.md`：仅追加 12-02 工作日行和后续实验一句，不改既有条目状态。

内容文件 SHA256 见同目录 `artifact-sha256.json`。本轮脚本依赖已在仓库中的 `research-progress/2026-11-24-interval-round1/results/oos_predictions.csv.gz`，不要覆盖该文件。论文 PDF 已在 12-01 目录中，本轮不重复拷贝。

## 不需同步

- 第一轮 `2026-11-24-interval-round1/**`（只读）
- `2026-11-30-interval-lower-tail/**`、`2026-12-01-interval-exception-tests/**`（只读）
- 其他研究目录、正式方法、预测、监测、既有 YouTube 笔记正文
- 本机 `/tmp` 草稿
