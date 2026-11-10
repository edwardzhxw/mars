# 信息源清单与交叉核实规则

## 一、日常信息源

| 类别 | 来源 | 用途 |
|---|---|---|
| 官方一手 | 国家统计局 https://www.stats.gov.cn/sj/zxfb/ ；中国人民银行 http://www.pbc.gov.cn/ ；财政部关税司 https://gss.mof.gov.cn/ ；证监会 http://www.csrc.gov.cn/ ；商务部 http://www.mofcom.gov.cn/ ；外汇局 https://www.safe.gov.cn/ ；上交所 https://www.sse.com.cn/ ；深交所 https://www.szse.cn/ ；港交所披露易 https://www.hkexnews.hk/ | 数据、政策、公告的最终依据 |
| 国内财经媒体 | 财联社 https://www.cls.cn/ ；第一财经 https://www.yicai.com/ ；东方财富 https://www.eastmoney.com/ ；新浪财经 https://finance.sina.com.cn/ ；证券时报 https://www.stcn.com/ ；上海证券报 https://www.cnstock.com/ | 盘面、资金、ETF 申赎、板块异动 |
| 海外媒体 | 路透 https://www.reuters.com/markets/ ；CNBC https://www.cnbc.com/markets/ ；彭博 https://www.bloomberg.com/markets ；联合早报 https://www.zaobao.com.sg/news/china | 美股、美联储、油价、中东、中美 |
| 行情数据 | 英为财情 A50 https://cn.investing.com/indices/china-a50-historical-data ；东方财富行情中心 https://quote.eastmoney.com/center/ ；akshare（本仓库回测用） | 自行核对数字 |
| X 公开内容 | 交易员、分析师、官方账号 | 只作线索，必须再核实 |
| 队友补充 | 阿基拉转来的华尔街见闻早报、午报、会员文章 https://wallstreetcn.com/ | 一路信源，不是唯一来源 |

## 二、交叉核实规则

1. 关键数字和事件至少两个独立来源；官方一手优先。
2. 只有单一来源的，在汇报里标注“未核实”，并且不进入模型输入。
3. 两个来源口径不一致时（如北向资金实时数据），写明差异，不引用。
4. 媒体转述的卖方观点注明机构名，只作参考。
5. 汇报里附来源链接。

## 三、方法论来源（v1 搭建时检索，2026-11-10）

### 学术

- Welch & Goyal (2008), A Comprehensive Look at the Empirical Performance of Equity Premium Prediction, RFS. https://faculty.washington.edu/ezivot/econ589/goyalWelchRFS2008.pdf —— 多数预测变量样本外不如历史均值；样本外检验是必要诊断。
- Campbell & Thompson (2008), Predicting the Equity Premium Out of Sample. https://conference.nber.org/confer/2005/apf05/campbell.pdf —— 符号与非负约束能改善样本外表现。
- Rapach, Strauss & Zhou (2010), Out-of-Sample Equity Premium Prediction: Combination Forecasts. https://academic.oup.com/rfs/article-abstract/23/2/821/1604687 —— 合成预测稳定优于单一预测。
- Rapach & Zhou, Forecasting Stock Returns (survey). https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4403635 —— 经济约束、合成、扩散指数、状态切换。
- Jiang 等, How Predictable Is the Chinese Stock Market? https://graduatestudies.smu.edu.sg/sites/graduatestudies.smu.edu.sg/files/pgr/papers/business/2011-Paper-Fuwei-Jiang-PhD-Business-Finance-Chinese-stock-market.pdf —— 股息率与换手率可预测中国股市月度收益。
- Sun (2022), Can technical indicators predict the Chinese equity risk premium? https://onlinelibrary.wiley.com/doi/10.1111/irfi.12344 —— 技术指标周度强于月度。
- Speculative Trading and Stock Returns (ATR), Review of Finance. https://doi.org/10.1093/rof/rfv059
- 江宇、方先明，基于马尔可夫转换模型的中国股市状态识别。https://ces.xmu.edu.cn/CN/article/downloadArticleFile.do?attachType=PDF&id=91 —— 上证 5 状态。
- Decoding Chinese stock market returns: Three-state hidden semi-Markov model. https://orca.cardiff.ac.uk/id/eprint/103285/1/1-s2.0-S0927538X16301494-main.pdf

### 卖方与买方框架

- 中金：先发制人——A 股左侧择时指标探讨（估值、情绪、资金十指标投票）。https://finance.sina.cn/2022-04-13/detail-imcwiwst1520773.d.html
- 中金：剩余流动性的测算与择时应用。https://mp.weixin.qq.com/s/-M5t_oGXEilgDwNh__K2pw
- 华泰：再论 A 股择时，多维度融合（左侧+右侧分层合成，PBO 过拟合检验）。http://m.hibor.com.cn/wap_detail.aspx?id=97f4ed055270ccea7962678158674f12
- 兴业金工择时研究汇报（修正 ERP、非对称信用扩张、拓扑结构、成交额均线）。https://www.fxbaogao.com/detail/5697505
- 申万：基于估值、情绪及流动性指标的市场底部分析。https://bigquant.com/square/paper/e683e353-fdfd-45e7-bf3d-a60d9ab9c7e5
- 华西：货币-信用框架再认识。https://www.fhyanbao.com/rpview/1333481
- 西部：基于信用周期的 A 股投资框架。https://hk.usmartglobal.com/zh-cn/news-detail/6915808520113881423
- 德邦：信用周期与社融脉冲。https://pdf.dfcfw.com/pdf/H3_AP202303171584331774_1.pdf
- 方正：历次宽信用周期的股市表现。https://www.jiemian.com/article/7102997.html
- 招商：A 股历史大底是如何炼成的。https://wallstreetcn.com/articles/3654692
- 五指标定量择时模型（中长贷、M1、美元、PB 分位、量价）。https://pdf.dfcfw.com/pdf/H3_AP202407121637838407_1.pdf
- 库存周期专题：基钦周期的定义、演化机制与历史规律 https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/lastest/rptid/757013806872/index.phtml ；库存周期的历史经验 https://pdf.dfcfw.com/pdf/H3_AP202309281600185292_1.pdf ；历史上的库存周期如何影响大类资产配置 https://wallstreetcn.com/articles/3693171
- PPI 周期：全面复盘史上 5 轮 PPI 回升的股债表现 https://wallstreetcn.com/articles/3762197 ；平安：PPI 同比转正后 A 股如何定价 https://www.sgpjbg.com.cn/baogao/1245207.html ；信达：PPI 转正过程中的投资机会 https://news.qq.com/rain/a/20251103A03SD200
- 债务周期：中邮债务周期专题 https://fxbaogao.com/detail/4638596 ；辜朝明访谈 https://www.yicai.com/video/102098835.html
- Dalio, How Countries Go Broke（短/长债务周期）https://economicprinciples.org/downloads/How-Countries-Go-Broke.pdf ；Principles for Navigating Big Debt Crises https://www.linkedin.com/pulse/understanding-big-debt-crises-ray-dalio

### 预测方法与评分

- Tetlock & Gardner, Superforecasting（基准率、贝叶斯更新、Brier 分数）。https://xiaolong-y.github.io/bookwiki/01_Books/Philip-E.-Tetlock-and-Dan-Gardner---Superforecasting

### X 与公开交易员观点（只作线索）

- Saxo：中国信贷脉冲领先 PMI 约 10–12 个月。https://www.home.saxo/en-gb/content/articles/macro/china-update---cyclical-economic-upturn-02122022
- @TeddyVallee：中国 M1/信贷与全球 PMI 的领先关系。https://threadreaderapp.com/thread/1121393242417913861.html
- @macrotradecn（杰克船长）关于 A 股对外部变量过度敏感的反讽帖，提醒不要把一切外部噪音都当信号。https://twiscan.com/zh_CN/x/macrotradecn/2108550018840039889

## 三-补、2026-11-10 两轮验证时新增的方法论来源

- Gibbs & Candès (2021), Adaptive Conformal Inference Under Distribution Shift. https://arxiv.org/html/2106.00170v3
- Zaffran et al. (2022), Adaptive Conformal Predictions for Time Series (AgACI). https://proceedings.mlr.press/v162/zaffran22a.html
- tsbootstrap：时间序列保形区间（ACI / NexCP）教程。https://tsbootstrap.readthedocs.io/en/latest/tutorials/adaptive_drift_aci_nexcp.html
- Quantpedia (2026-10-14), Does More History Help? A Market-Regime HMM and the Trouble with Out-of-Sample Evaluation. https://quantpedia.com/does-more-history-help-a-market-regime-hmm-and-the-trouble-with-out-of-sample-evaluation/
- Goyal, Welch & Zafirov (2024), A Comprehensive 2022 Look at the Empirical Performance of Equity Premium Prediction, RFS. https://academic.oup.com/rfs/article/37/11/3490/7749383
- Lin, Wu, Zhou & Zhu (2025), Equity Risk Premium Predictability: Return Decomposition and Forecast Combination. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5497858
- Yang, Wu, Kuo & Ma (2026), Forecasting Chinese equity premium: A dimensionality reduction combination approach, JEDC. https://ideas.repec.org/a/eee/dyncon/v186y2026ics0165188926000540.html
- Ma & Cao (2023), The Chinese equity premium predictability: Evidence from a long historical data. https://ideas.repec.org/a/eee/finlet/v53y2023ics1544612323000429.html
- 动态模型平均综述（J. Econ. Surveys）。https://doi.org/10.1111/joes.12410
- Buncic (2025), Simplified: A Closer Look at the Virtue of Complexity in Return Prediction. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5239006
- (Mis)Understanding Benign Overfitting in Equity Return Prediction. https://arxiv.org/html/2608.23761
- 广发宏观：股债性价比择时的宏观改进。https://m.hibor.com.cn/wap_detail.aspx?id=e9b70934e248dfd7a51ec7bccab4f4b5
- 借鉴历史看风险溢价极值时的胜率。https://pdf.dfcfw.com/pdf/H3_AP202310121601268328_1.pdf
- 天风：A 股动静框架之静态指标。https://pdf.dfcfw.com/pdf/H3_AP202502031642741259_1.pdf
- 华泰金工：A 股多维择时框架（2025）。https://finance.sina.com.cn/roll/2025-05-31/doc-ineynauf4664903.shtml
- 华西：货币信用环境如何驱动权益行情。https://www.fxbaogao.com/detail/4472982
- X 线索（只作线索，已回到原文核对）：@quantpedia https://x.com/quantpedia/status/2110290912932667854 ；@predict_addict https://x.com/predict_addict/status/2022725171367329851 ；@texttoquant https://x.com/texttoquant/status/2119792793883209879

## 四、每月方法论检索清单

- 关键词：A 股择时 新框架、ERP 修正、信用脉冲 中国、库存周期 2026、regime switching China equity、forecast combination equity premium、superforecasting finance、conformal prediction finance、HMM market regime out-of-sample。
- 渠道：Google、X、SSRN/知网、券商金工与策略报告。
- 候选方法写入 `lessons/errors-and-fixes.md` 的观察项，通过验证门槛才进入模型。
