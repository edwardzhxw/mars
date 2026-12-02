# 研究加速流进度（学习与正式采纳分开）

- 2026-11-24（Asia/Shanghai）：[C-2026-11-14-a 区间尺度第一轮执行记录](./2026-11-24-interval-round1/README.md)。4指数+16行业的可用数据范围已完成逐时样本外比较，原始快照、协议、逐次预测、失败项和重放核验均可复现；不是完整31行业通过，也不是正式采纳。
- 同轮：[美股线的指数身份校正与下一实验](./2026-11-24-interval-round1/us-spillover-data-correction-and-next.md)。NDX实际为Nasdaq-100；C-2026-11-21-a / C-2026-11-17-c 不能以该序列代验综合指数/SOX阈值。
- 宏观第二轮、参数/起点敏感性和后续独立第三轮未完成。正式 methodology 与 predictions 不改。

- 2026-11-24 下午（Asia/Shanghai）：[C-2026-11-21-a 美股冲击第一轮扩展窗口样本外](./2026-11-24-us-spillover-oos/README.md)。标普与 NASDAQ-100（不是综合指数），时区/假日对齐后完成隔夜、当日、含跳空 5 日与反面检验；隔夜线性技能成立，二元阈值弱于线性，一周三分类与一个月平移不成立。C-2026-11-17-c 仍缺综合指数/SOX，未测。正式 methodology 与 predictions 不改。

- 2026-11-27 下午（Asia/Shanghai）：[C-2026-11-17-c 纳斯达克综合指数与 SOX 第一轮扩展窗口样本外](./2026-11-27-us-composite-sox-17c/README.md)。已补齐并交叉核验综合指数（FRED NASDAQCOM）与费城半导体（Yahoo ^SOX）历史，硬截 2026-11-09。事件日后上证低开约 93%、一周跌档频率更高，但主规格（或规则 + 非触发日 vol-mix）相对 vol-mix 的 Brier 技能全样本外为负，2020 年后更差，第一轮不支持写入正式事件层。没有宏观第二轮，没有第三轮。正式 methodology 与 predictions 不改。

- 2026-11-30 下午（Asia/Shanghai）：[C-2026-11-14-a 上证下沿与早期路径评分诊断](./2026-11-30-interval-lower-tail/README.md)。只分解 11-24 冻结预测，无新行情、无新尺度。上证 5 日期末下沿 9.54%→10.13%，新增漏检全部是 σmix 收窄后把本可被 σ20 盖住的实现切开；低波档下沿改善，中高波档恶化。20 日期末总覆盖变好来自上沿少漏、下沿多漏。2013–2019 的 5 日路径评分变差，是剩下漏检被更窄区间放大，不是那段下沿变差。候选仍不通过。没有宏观第二轮，没有第三轮。正式 methodology 与 predictions 不改。

- 2026-12-01（Asia/Shanghai）：月度检视检索。建议新候选 [C-2026-12-01-b Golden Criterion](../monitoring/2026-12-01-monthly-review.md)、C-2026-12-01-c Rare replay；C-2026-12-01-a 已由 12-01 YouTube 学习登记为长期盈利增长预期。下一步仍先做已有 C-2026-11-17-a。正式 methodology 与 11-10 的 v12_current.json 不改。新起点预测在 `../backtest/results/v12_current_2026-11-30.json`。

- 2026-12-01 下午（Asia/Shanghai）：[C-2026-11-17-a 区间下沿例外的 Kupiec / Christoffersen 检验](./2026-12-01-interval-exception-tests/README.md)。只使用 11-24 冻结预测，无新行情、无重调 σmix。上证 5 日不重叠窗口下沿例外 σ20 为 9.54%、σmix 为 10.13%，无条件覆盖、独立性与条件覆盖在 5% 水平均不拒绝；这不能证明下沿已校准，也不能把 C-2026-11-14-a 改判为通过。20 日重叠序列的独立性拒绝是机械重叠，抽稀后不再拒绝。没有宏观第二轮，没有第三轮。正式 methodology 与 predictions 不改。

- 2026-12-02 下午（Asia/Shanghai）：[Allen–Burnello–Ziegel 区间评分的 IDR 分解](./2026-12-02-interval-score-idr/README.md)。只使用 11-24 冻结预测，无新行情、无重调 σmix。原文乘积偏序对现行对称区间不可用（上证 5 日可比较对 0/224785）。尺度适配分解上，σmix 全样本平均 Winkler 评分更好、校准偏差更小，但分辨力略差；改善主要来自高波档收窄 σ20 的偏宽，低波档和中波档平均评分没有变好。不能把 C-2026-11-14-a 改判为通过。没有宏观第二轮，没有第三轮。正式 methodology 与 predictions 不改。
