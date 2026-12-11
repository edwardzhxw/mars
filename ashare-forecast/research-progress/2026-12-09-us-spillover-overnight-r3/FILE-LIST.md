# 建议同步的本轮产物

纳入同步（本轮新增，不覆盖他人文件，不改 ashare-sim/ 与顶层 learning/，不改 methodology 与 predictions）：

- `research-progress/2026-12-09-us-spillover-overnight-r3/README.md`
- `research-progress/2026-12-09-us-spillover-overnight-r3/edward-summary.md`
- `research-progress/2026-12-09-us-spillover-overnight-r3/FILE-LIST.md`
- `research-progress/2026-12-09-us-spillover-overnight-r3/protocol.json`
- `research-progress/2026-12-09-us-spillover-overnight-r3/requirements.txt`
- `research-progress/2026-12-09-us-spillover-overnight-r3/run_experiment.py`
- `research-progress/2026-12-09-us-spillover-overnight-r3/source-urls.json`
- `research-progress/2026-12-09-us-spillover-overnight-r3/artifact-sha256.json`
- `research-progress/2026-12-09-us-spillover-overnight-r3/inputs/`（11-24 冻结面板与预测、新浪 A 股日线、Yahoo ^GSPC JSON）
- `research-progress/2026-12-09-us-spillover-overnight-r3/results/` 下的 csv / csv.gz / json
- `research-progress/README.md`（只在末尾追加本轮一条）
- `study-notes/2026-12-09-weekday-us-spillover-overnight-r3.md`
- `study-notes/README.md`（只追加本轮表格一行与更正段一条）

不要同步：

- `scratch/`（论文 PDF 与第三方 grtest.m；来源已写在 source-urls.json）
- `__pycache__/`、`run.log`、`check-results/`
- `ashare-sim/`、顶层 `learning/`、`methodology/`、`predictions/`
- 既有尚未在 main 上的目录（11-27 / 12-04 / 12-07 / 12-08），本轮不补传
