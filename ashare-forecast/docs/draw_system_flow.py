"""绘制系统运行流程图 docs/system-flow.png（中文字体：Noto Sans CJK SC）。"""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import os
fp = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
fm.fontManager.addfont(fp); plt.rcParams['font.family'] = fm.FontProperties(fname=fp).get_name()
plt.rcParams['axes.unicode_minus'] = False
W, H = 20, 26
fig, ax = plt.subplots(figsize=(W * 0.8, H * 0.8), dpi=110); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')
C = {'in': '#E8F0FE', 'ver': '#FFF4E5', 'ana': '#E6F4EA', 'pred': '#F3E8FD', 'out': '#E0F7FA', 'eval': '#FCE8E6', 'rev': '#FEF7E0', 'edge': '#3C4043'}
def box(x, y, w, h, text, color, fs=12, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.18', fc=color, ec=C['edge'], lw=1.3))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, fontweight='bold' if bold else 'normal', linespacing=1.35, wrap=True)
    return (x, y, w, h)
def arrow(x1, y1, x2, y2, style='-|>', color='#3C4043', lw=1.6, ls='-', rad=0.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=16, color=color, lw=lw, linestyle=ls, connectionstyle=f'arc3,rad={rad}'))
def band(y, label):
    ax.text(0.15, y, label, fontsize=13, fontweight='bold', color='#5F6368', va='center')
ax.text(W / 2, 25.4, 'A股预测体系 指数层 v1.2 · 行业层 v1.0 · 系统运行流程（输入 → 核实 → 分层分析 → 概率预测 → 输出 → 评分 → 归因 → 修订 → 回到分析层）', ha='center', fontsize=15, fontweight='bold')
# 1 输入
band(24.1, '① 多源输入')
ins = ['官方一手\n统计局/央行/财政部\n证监会/交易所', '国内财经媒体\n财联社/一财/证券时报\n上证报/东财', '海外媒体\n路透/CNBC/彭博/FT', '行情数据\n指数/成交/融资/ETF\nA50/美股/大宗', 'X 公开内容\n交易员/官方账号\n（仅作线索）', '阿基拉补充\n华尔街见闻早午报\n会员文章']
xs = [2.2, 5.15, 8.1, 11.05, 14.0, 16.95]
for x, t in zip(xs, ins): box(x, 23.2, 2.75, 1.8, t, C['in'], fs=10.5)
# 2 交叉核实
band(21.6, '② 交叉核实')
box(4.5, 21.0, 11.5, 1.2, '交叉核实：关键数字/事件 ≥2 个独立来源，官方一手优先；单一来源标注“未核实”；输入≠结论', C['ver'], fs=12)
for x in xs: arrow(x + 1.375, 23.2, min(max(x + 1.375, 5.0), 15.5), 22.2)
# 3 分层分析
band(19.3, '③ 分层分析')
lay = ['L1 宏观阶段\n货币-信用 / 增长-通胀\n库存·地产·债务·外部周期', 'L2 估值与风险溢价\n股息率-10Y利差\nERP / PE 分位', 'L3 资金与情绪\n成交/融资/ETF/北向\n波动率/宽度', 'L4 事件与外部冲击\n政策日程/地缘/油价\n美联储/美股', 'L5 指数与板块分开映射\n行业层：三分类+保形区间\n（仅通过验证的行业采用）']
lx = [2.2, 5.75, 9.3, 12.85, 16.4]
for x, t in zip(lx, lay): box(x, 18.2, 3.2, 2.0, t, C['ana'], fs=10.5)
arrow(10.25, 21.0, 10.25, 20.25)
# 4 概率预测
band(16.6, '④ 概率预测')
box(3.0, 15.7, 14.5, 1.9, '概率预测：方向 = 基准率先行 → 分层加权（3 个月用 17 因子等权组合）\n三分类 = 波动率条件分布 + 方向平移；上证在衰退象限改用气候基准\n区间 = 保形（期末 80% / 路径 90%）；行业层独立输出，不回写指数', C['pred'], fs=11.5, bold=True)
for x in lx: arrow(x + 1.6, 18.2, 10.25, 17.4)
# 5 输出
band(14.1, '⑤ 输出')
outs = ['每日 8:30 盯盘\n（重大变化才推送）', '周五收盘后周报\n先复盘再展望', '紧急报告\n突发/重大变化', '参考版给 Vivy\n（仅供参考，自行判断）']
ox = [2.2, 6.6, 11.0, 15.4]
for x, t in zip(ox, outs): box(x, 13.2, 3.9, 1.5, t, C['out'], fs=11)
for x in ox: arrow(10.25, 15.9, x + 1.95, 14.7)
# 6 评分
band(11.6, '⑥ 对照评分')
box(3.0, 10.9, 14.5, 1.3, '实际结果对照与评分：predictions_log.csv 逐条结算 · Brier 分数 · 方向命中率 vs 基准率 · 区间覆盖率', C['eval'], fs=12)
for x in ox: arrow(x + 1.95, 13.2, 10.25, 12.2)
# 7 归因
band(9.2, '⑦ 错误归因')
errs = ['变量遗漏', '权重错误', '数据错误', 'regime 切换\n未识别', '事件冲击', '情绪/资金\n误判']
ex = [2.6, 5.05, 7.5, 9.95, 12.4, 14.85]
for x, t in zip(ex, errs): box(x, 8.4, 2.2, 1.3, t, C['eval'], fs=11)
arrow(10.25, 10.9, 10.25, 9.75)
# 8 修订
band(6.8, '⑧ 方法论修订')
box(2.2, 5.6, 4.6, 1.9, '修订候选\n（规则/权重/新因子）\n写入 lessons/errors-and-fixes.md', C['rev'], fs=11)
box(7.6, 5.4, 5.4, 2.3, '验证门槛（三轮）\n①行情样本外+宏观阶段\n②换标的/起点/bootstrap/剔除因子\n③换设计推翻脆弱结论\n（非重叠/逐年剔除/换实现）', C['rev'], fs=10.5, bold=True)
box(13.8, 5.6, 4.0, 1.9, '采纳 → 版本号+1\n更新 methodology/\n记录 CHANGELOG.md', C['rev'], fs=11)
arrow(10.25, 8.4, 4.5, 7.5); arrow(6.8, 6.55, 7.6, 6.55); arrow(13.0, 6.55, 13.8, 6.55)
box(7.6, 3.2, 5.4, 1.4, '未通过 / 后两轮推翻 → 回退为观察项\n不改变模型', '#F1F3F4', fs=11)
arrow(10.3, 5.4, 10.3, 4.6)
# 每月方法论检索
box(2.2, 3.0, 4.6, 1.7, '每月新方法论检索\nGoogle / X / 学术与卖方研报\n（候选方法同样走验证门槛）', C['in'], fs=11)
arrow(4.5, 4.7, 4.5, 5.6)
# 反馈闭环：采纳 -> 回到分析层（右侧）
ax.add_patch(FancyArrowPatch((17.8, 6.55), (19.6, 6.55), arrowstyle='-', color='#C5221F', lw=2.2))
ax.add_patch(FancyArrowPatch((19.6, 6.55), (19.6, 19.2), arrowstyle='-', color='#C5221F', lw=2.2))
ax.add_patch(FancyArrowPatch((19.6, 19.2), (19.62, 19.2), arrowstyle='-', color='#C5221F', lw=2.2))
arrow(19.6, 19.2, 19.6, 19.2)
ax.add_patch(FancyArrowPatch((19.6, 19.2), (19.0, 19.2), arrowstyle='-|>', mutation_scale=18, color='#C5221F', lw=2.2))
ax.text(19.75, 12.8, '反馈闭环：新版本方法论回到分析层', rotation=90, color='#C5221F', fontsize=12, va='center', ha='left', fontweight='bold')
ax.text(W / 2, 1.9, '说明：外部信息只是输入，不等于结论；每条预测都必须有概率、区间、证伪条件与结算日，事后用 Brier/命中率/覆盖率打分。', ha='center', fontsize=11.5, color='#3C4043')
ax.text(W / 2, 1.2, '指数层 v1.2 不变 · 行业层 v1.0 · 2026-11-13', ha='center', fontsize=10.5, color='#5F6368')
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'system-flow.png')
plt.savefig(out, dpi=110, bbox_inches='tight', facecolor='white'); print(out)
