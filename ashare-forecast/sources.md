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


### 2026-11-11 检索（v1.2）

- Makridakis, Spiliotis & Michailidis (2025), Avoiding overconfidence: Evidence from the M6 financial competition, International Journal of Forecasting. https://doi.org/10.1016/j.ijforecast.2024.10.001
- scikit-learn：概率校准（Platt、保序回归、温度缩放）。https://sklearn.org/stable/modules/calibration.html
- Van der Laan & Alaa (2025), Generalized Venn and Venn-Abers Calibration with Applications in Conformal Prediction, ICML. https://proceedings.mlr.press/v267/van-der-laan25a.html
- Gustafsson 等 (2026), Well-calibrated probabilities for prediction sets, COPA/PMLR 329. https://proceedings.mlr.press/v329/gustafsson26a.html
- Oancea, Dynamic Regime-Aware Conformal Calibration for Reliable Economic Forecast Intervals, arXiv:2608.17079. https://arxiv.org/abs/2608.17079
- 国信证券：A 股日历效应还有效吗？https://cn.investing.com/news/stock-market-news/article-3358161
- 国家统计局月度数据（工业企业主要经济指标、制造业采购经理指数分项）。https://data.stats.gov.cn ；本仓库经 akshare `macro_china_nbs_nation` 拉取。
- 库存周期文献：CFA 中期协研究 https://www.cfachina.org/servicesupport/analygarden/jrl/fxszh6/202311/P020231121395046020423.pdf
- X 线索（只作线索，已用本仓库数据或原文复核）：@predict_addict https://x.com/predict_addict/status/2054226779468923144 ；组条件在线保形 https://x.com/StatsPapers/status/2061728546763014415 ；日历效应讨论 https://x.com/techeconomyana/status/1887697034628767778 https://x.com/BoosKrabs/status/2051609331372834960


### 2026-11-11 下午检索（v1.2 三轮复核，未升版本）

- Lin & Lin (2025), Asymmetric and Self-Adaptive Conformal Inference for Time-Series Forecasting with Distribution Shift, TAAI. https://www.csie.ntu.edu.tw/~htlin/paper/doc/taai25asaci.pdf
- Barber, Candès, Ramdas & Tibshirani (2023), Conformal prediction beyond exchangeability, Annals of Statistics. https://doi.org/10.1214/23-aos2276 ；PDF https://www.stat.cmu.edu/~ryantibs/papers/nexcp.pdf
- Denk & Löffler (2024), Predicting the Equity Premium with Combination Forecasts: A Reappraisal, Review of Asset Pricing Studies. https://doi.org/10.1093/rapstu/raae009
- Ali & Naz (2025), Out-of-sample equity premium prediction: A voting approach to forecast combination, Annals of Finance. https://doi.org/10.1007/s10436-025-00466-9
- Cenesizoglu 等 (2025), Out-of-Sample Predictability of the Equity Risk Premium, Mathematics 13(2):257. https://doi.org/10.3390/math13020257 ；PDF https://openaccess.city.ac.uk/id/eprint/34608/8/mathematics-13-00257.pdf
- Yang, Wu, Kuo & Ma (2026), Forecasting Chinese equity premium: A dimensionality reduction combination approach, Journal of Economic Dynamics and Control 186:105308. https://doi.org/10.1016/j.jedc.2026.105308
- Ranjan & Gneiting (2010), Combining Probability Forecasts, JRSS-B. https://academic.oup.com/jrsssb/article/72/1/71/7076442
- Peker & Wilkening (2025), Robust recalibration of aggregate probability forecasts using meta-beliefs, International Journal of Forecasting. https://doi.org/10.1016/j.ijforecast.2024.09.005
- 中邮证券（2025-08）：市场脉搏——基于隐马尔科夫链与动态调制的量化择时（PMI+信贷脉冲调制；HMM 本身已否定，只测可观测状态部分）。https://pdf.dfcfw.com/pdf/H3_AP202508201731109321_1.pdf
- 招商证券（2025-08）：A 股趋势与风格定量观察（信贷脉冲、Beta 离散度、交易量能）。https://www.nxny.com/report/view_6047691.html
- X 线索（只作线索，已用本仓库数据或原文复核）：非对称保形论文转发 https://x.com/mathSTb/status/2018195437191410170 ；@ml4trading 关于 ACI 的介绍 https://x.com/ml4trading/status/2116575937047195898 ；中国信贷脉冲讨论 https://x.com/mmiaosen/status/2032119736407064852

## 四、每月方法论检索清单

- 关键词：A 股择时 新框架、ERP 修正、信用脉冲 中国、库存周期、日历效应、概率校准、温度缩放、Venn-Abers、regime-aware conformal、forecast combination equity premium、NexCP、asymmetric conformal、complete subset regression、voting combination、beta-transformed linear pool。
- 渠道：Google、X、SSRN/知网、券商金工与策略报告。
- 候选方法写入 `lessons/errors-and-fixes.md` 的观察项，通过验证门槛才进入模型。
