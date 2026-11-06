# A股模拟盘盯盘工具（只发信号，不下单）

- `python3 fetch_quotes.py [代码...]` — 默认读 account.json 持仓；输出 JSON（as_of, source, quotes）。数据源顺序：腾讯 qt.gtimg.cn → 新浪 hq.sinajs.cn → 东财 push2；全部失败才非零退出。
- `python3 monitor_once.py` — 持仓 + `../watchlist.json`（`{"codes":["600519"]}`）取行情，计算市值/盈亏，标记：较成本回撤≥5%、盈利≥8%、日内涨跌≥3%、T+1可卖状态、现金占比。写入 `../last_monitor.json`，打印摘要和 `{"actionable","reasons","positions","cash"}`。
- 交易时段：工作日 9:30–11:30、13:00–15:00（Asia/Shanghai，未含节假日判断）。非交易时段价格为最近成交/收盘价。
- 只读 account.json，从不修改账本。
