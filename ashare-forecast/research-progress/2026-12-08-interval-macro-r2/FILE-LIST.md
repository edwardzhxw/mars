# 建议同步的本轮产物

纳入同步（本轮新增，不覆盖他人文件，不改 ashare-sim/ 与顶层 learning/，不改 methodology 与 predictions）：

- `research-progress/2026-12-08-interval-macro-r2/README.md`
- `research-progress/2026-12-08-interval-macro-r2/edward-summary.md`
- `research-progress/2026-12-08-interval-macro-r2/FILE-LIST.md`
- `research-progress/2026-12-08-interval-macro-r2/protocol.json`
- `research-progress/2026-12-08-interval-macro-r2/requirements.txt`
- `research-progress/2026-12-08-interval-macro-r2/run_experiment.py`
- `research-progress/2026-12-08-interval-macro-r2/source-urls.json`
- `research-progress/2026-12-08-interval-macro-r2/artifact-sha256.json`
- `research-progress/2026-12-08-interval-macro-r2/inputs/daily_point_in_time_regimes.csv`
- `research-progress/2026-12-08-interval-macro-r2/results/` 下的 csv / json / txt
- `research-progress/README.md`（只在末尾追加本轮一条；远端 12-03 那条的引号样式与本地不同，保留远端原样）
- `study-notes/2026-12-08-weekday-interval-macro-r2.md`
- `study-notes/README.md`（只追加本轮表格一行与文末更正段一条）

不要同步：

- `scratch/`（论文 PDF 与抽取文本；来源已写在 source-urls.json）
- `__pycache__/`、`run.log`、`check-results/`
- `ashare-sim/`、顶层 `learning/`、`methodology/`、`predictions/`
- 既有 11-27 / 12-04 / 12-07 等尚未在 main 上的目录（本轮不补传）
