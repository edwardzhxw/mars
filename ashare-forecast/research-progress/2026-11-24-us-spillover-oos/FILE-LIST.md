# 本轮建议同步的文件

全部位于 `ashare-forecast/` 下。不要修改 `ashare-sim/`、顶层 `learning/`、`methodology/`、`predictions/` 或上午的 `research-progress/2026-11-24-interval-round1/`、`study-notes/youtube/`。

## 新增目录：`research-progress/2026-11-24-us-spillover-oos/`

必须纳入：

- `README.md`
- `edward-summary.md`
- `FILE-LIST.md`
- `protocol.json`
- `run_experiment.py`
- `requirements.txt`
- `input-manifest.json`
- `alignment-audit.json`
- `run.log`
- `inputs/*.csv.gz`（四份行情快照）
- `results/summary.csv`
- `results/bh_family.csv`
- `results/run-metadata.json`
- `results/artifact-sha256.json`（若存在）
- `results/panel_*.csv.gz`（8 个对齐面板）
- `results/pred_sh__*__main_*.csv.gz`（上证、主规格的逐次预测，共 8 个）

可选（体积较大，可用脚本重放得到；摘要数字已在 `summary.csv`）：

- `results/pred_hs300__*.csv.gz`
- `results/pred_*__lastday_*.csv.gz`

若体积允许，完整纳入更好。不要改写 CSV 内容，只同步已有字节。

## 索引更新

- `research-progress/README.md`（追加本轮条目，保留上午区间条目）
- `study-notes/README.md`（仅在 11-21 条目下增加指向本目录的后续说明，不改其他学习状态）
