# 2026-11-24 YouTube 投资理论学习（观看未完成）

> **2026-12-01 补记：** 这两支已下载视频已在 2026-12-01 的每周学习中完成全时间轴音画内容分析（约 12 分钟分段、段间重叠，无分析跳段），但仍**不能记作经核实的 1x 实时播放**。学习摘要、交叉核对与候选 C-2026-12-01-a 见 [2026-12-01-shiller-shleifer-watched.md](./2026-12-01-shiller-shleifer-watched.md)。本文件保留当日检索、下载校验与当时失败记录，内容不改为“已完整观看”。

- 学习时间：2026-11-24 上午（Asia/Shanghai）
- 性质：理论知识学习，不是再跑一轮模型验证
- 结论先行：**两支选定视频的文件都已完整获取并校验时长，但支持的视频内容分析工具反复返回 `resource_exhausted`，全片播放与内容分析均未完成。不得记作已完整观看。** 已下载的官方转写稿与论文只留作日后核对，本次没有用来代替看视频，也没有从中提炼“已学到的理论”或列出待验证候选。
- 约束：未修改现行 v1.2 预测或回测方法，未强行跑回测，未改 `methodology/`、`predictions/`、`ashare-sim/`，未写入仓库顶层 `learning/`。视频文件只保存在本机 `/workspace/ytlearn/2026-11-24/`，不进入仓库。

## 1. 检索与去重

先核对本目录既有记录，避免重复：

| 日期 | 笔记 | 已覆盖的视频 / 材料 | 观看状态 |
|---|---|---|---|
| 2026-11-11 | [2026-11-11-first-session.md](./2026-11-11-first-session.md) | Harvey 2017 AFA、Bailey 2022 CDAR、Damodaran NYU Session 8 | 仅字幕与论文/讲义，不能写成已完整观看 |
| 2026-11-11 | [2026-11-11-implied-erp-video.md](./2026-11-11-implied-erp-video.md) | Damodaran《Valuation Tools Webcast #4: Implied Equity Risk Premiums》（NYU 官方 MP4，不是原三条 YouTube） | 全片内容分析完成；1x 完整播放未完成 |
| 2026-11-17 | [2026-11-17-mit-var-portfolio.md](./2026-11-17-mit-var-portfolio.md) | MIT 18.S096 第 7 讲 VaR（92WaNz9mPeY）、第 16 讲组合管理（8TJQhQ2GZ0Y） | 全片音画内容分析完成，但不是 1x 实时播放 |

尚未作为 YouTube 学习主线覆盖的优先主题包括：**行为金融、宏观与经济周期、资金流动**。本次因此选择行为金融方向的一支官方大学课程，再加一支有 2024 年正式论文的研究讲座，而不是再学估值或 VaR。

中文检索也看过：付鹏“看透周期”一类更接近实务宣传，未选；徐高《宏观经济学二十五讲：中国视角》是北大课程，但本次命中的是消费与储蓄基础讲次，与本周要补的行为金融缺口不如下面两支直接；清华朱宁行为金融四讲在 B 站，不在 YouTube.com。

## 2. 选定的两支视频（均已确认仍有效）

### 视频一：Shiller，行为金融与心理学

- **真实标题：** 11. Behavioral Finance and the Role of Psychology
- **课程：** Yale ECON 252 *Financial Markets*（2011）；主讲 Robert J. Shiller
- **频道：** YaleCourses（@YaleCourses），官方课程频道
- **URL：** https://www.youtube.com/watch?v=chSHqogx2CI
- **课堂日期：** 2011-02-21（官方文件名 `econ252_11_022111` 与配套测验 PDF 首页均如此；测验 PDF 页眉误写为“Lecture 10”，以 Open Yale 与 YouTube 标题的 Lecture 11 为准）
- **YouTube 上传：** 时间戳 1333637639，即 UTC 2012-04-05 14:53:59，**北京时间 2012-04-05 22:53（Asia/Shanghai）**
- **时长：** YouTube 元数据 1:18:03（4683 秒）；官方 Open Yale m4v 为 01:18:02.92（4682.916 秒）；YaleCourses 720p 文件为 01:18:02.98（4682.977 秒），二者相差约 0.06 秒
- **官方课程页：** https://oyc.yale.edu/economics/econ-252-11/lecture-11
- **获取方式：** 本次 YouTube 直连下载成功，没有遇到上次的机器人验证，也没有用 cookie 或其他手段绕过。同时从 Yale Open Media 下载了官方 iPhone 版 m4v（HTTPS），文件大小与服务器 `Content-Range` 声明的 411,936,879 字节一致，时长与 YouTube 一致，作为同一堂课的官方对照拷贝。没有用 2008 年 ECON 252 第 7 讲（同名主题、不同学年）替换。

### 视频二：Shleifer，信念过度反应与股市之谜

- **真实标题：** Belief Overreaction and Stock Market Puzzles - Andrei Shleifer
- **演讲人：** Andrei Shleifer（Harvard University）；合作者在演讲中的具体提名须以看完视频为准，本次未能观看，故不在此转述
- **主持：** Cesario Mateus（Aalborg University Business School；视频简介与频道页如此写）
- **频道：** Financial Management Association International（@financialmanagementassocia5338）
- **系列：** Research Seminars in Finance, Economics and Banking（FMA 与 FEB-RN 合作的线上研讨，公开说明为约 45 分钟报告加 15 分钟问答）
- **URL：** https://www.youtube.com/watch?v=BnxMpjG_8Qk
- **YouTube 上传：** 时间戳 1708375426，即 UTC 2024-02-19 20:43:46，**北京时间 2024-02-20 04:43（Asia/Shanghai）**；上传日期字段为 20240219
- **时长：** YouTube 元数据 1:03:26（3806 秒）；本地下载文件 ffprobe 为 01:03:25.56（3805.565 秒），相差不足 1 秒
- **获取方式：** 本次 YouTube 直连下载成功（720p + 英文原声），没有机器人验证，没有绕过。文件无内嵌字幕轨。
- **对应论文（仅作日后核对，不是本次观看依据）：** Pedro Bordalo、Nicola Gennaioli、Rafael La Porta、Andrei Shleifer，*Belief Overreaction and Stock Market Puzzles*，*Journal of Political Economy* 2024 年 132 卷 5 期。已从牛津大学研究库下载到 PDF；Harvard 学者页上的 `bgls_june16.pdf` 返回 Access Denied，未作为替代文本。

两条链接当日均可通过 YouTube oEmbed 取到真实标题与频道名，判定为有效、未失效。

## 3. 实际观看情况（必须先读）

**不能写成已完整观看，也不能写成已完成全片内容分析。**

支持的视频内容分析工具在本次运行中持续失败，错误为 `[resource_exhausted] Error`。失败发生在任务启动后数秒内，包括 4.9 MB、仅 3 分钟的试片段，说明不是单支视频过大，而是该分析能力当时不可用。中间等待约 12 分钟后再次尝试 3 分钟片段，仍然同样失败。没有改用字幕、官方转写稿、讲义、论文或抽帧浏览来声称看过。

| 尝试 | 文件 | 大小 / 时长 | 结果 |
|---|---|---|---|
| Shleifer 全片，第一次 | `shleifer-belief-overreaction.mp4`（1280×694，无内嵌字幕） | 129,542,307 字节（约 123.5 MiB），01:03:25.56 | `resource_exhausted`，约 9.7 秒后失败 |
| Shiller 720p 全片 | `shiller-econ252-2011-lec11-yt720p.mp4` | 433,667,584 字节（约 413.6 MiB），01:18:02.98 | 工具声明单文件上限为 200 MB，未能载入 |
| Shiller 为不超过 200 MB 而做的对流拷贝分段（只为文件体积，未删内容；段间约 10 秒重叠）第 1 段 | `shiller-lec11-part1.mp4` | 148,094,135 字节（141.2 MiB），00:26:10 | `resource_exhausted`，约 6.8 秒后失败 |
| Shleifer 全片，第二次 | 同上全片 | 同上 | `resource_exhausted`，约 6.7 秒后失败 |
| 3 分钟诊断片段（Shleifer 片头对流拷贝） | `shleifer-test-3min.mp4` | 4,889,333 字节，00:03:00 | 两次短片尝试及一次诊断复查均 `resource_exhausted`（约 0.4 秒）；约 12 分钟后再试，仍同样失败 |

因此：

- 分析覆盖起止：**无**（0 秒有效内容分析）
- 是否 1x 实时播放：**未做**
- 是否有跳段或缺失：**整片都未进入内容分析**
- 文本材料：官方转写稿、测验 PDF、JPE 论文已保存到本机，**只供以后看完视频再核对，不作为本次学习依据**

本机校验（不进仓库）：

| 文件 | 时长 | sha256 | 说明 |
|---|---|---|---|
| `shiller-econ252-2011-lec11-yt720p.mp4` | 01:18:02.98 | `beb6eb76a63d81797dccef15ec632d1d5bc6c902e5a38e18bf1262baec2e16de` | YaleCourses 官方 720p + 英文原声 |
| `shiller-econ252-2011-lec11.m4v` | 01:18:02.92 | `c061d6d35f42d0b36af34bc1e862d5cd8d9dad4466b7f503c74c8c40d618995e` | Yale Open Media 官方 m4v，320×180，字节数与服务器声明一致 |
| `shleifer-belief-overreaction.mp4` | 01:03:25.56 | `fd29b991ab019742d600689da82c610cae1af6d27ef8dc795e7082489044dad0` | FMA 频道 YouTube 720p + 英文原声 |

## 4. 本次不写的内容

因为没有完成全片播放和内容分析，以下全部从缺：

- 核心理论、机制与假设的课堂/讲座表述
- 适用条件、讲者自己承认的局限
- 可验证推论或待回测候选
- 任何把视频观点当成事实或已验证投资结论的写法

若后续运行中视频分析能力恢复，应优先把这两支已下载且未观看的视频补看完，再根据实际观看结果写补记；在那之前不要把它们标成已学完。

## 5. 文件

- 本笔记：`study-notes/youtube/2026-11-24-shiller-shleifer.md`
- 视频与官方材料放在本机 `/workspace/ytlearn/2026-11-24/`，不进仓库
