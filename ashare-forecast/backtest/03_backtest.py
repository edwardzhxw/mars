"""v1 回测：因子 IC/命中率、样本外合成信号、宏观阶段、拐点预测、区间覆盖、历史类比、当前读数。
所有样本外估计只用 t-20（日度）或 t-1（月度）之前的数据。"""
import pandas as pd, numpy as np, os, json, warnings
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
B = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(B, 'results')
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
out = {}
FACT = ['mom20', 'mom60', 'mom120', 'ma_trend', 'dist_ma60', 'vol_pct', 'amt_ratio', 'amt_chg', 'margin_chg20', 'margin_rel',
        'dy_spread_pct', 'erp_pct', 'pe_pct', 'cn10_chg60', 'spx_mom20', 'us10_chg20', 'brent_mom20']
LAB = {'mom20': '20日动量', 'mom60': '60日动量', 'mom120': '120日动量', 'ma_trend': '收盘>MA120', 'dist_ma60': '偏离MA60',
       'vol_pct': '波动率分位', 'amt_ratio': '异常成交(20/250日)', 'amt_chg': '短期放量(5/20日)', 'margin_chg20': '融资余额20日变化',
       'margin_rel': '融资相对价格', 'dy_spread_pct': '股息率-10Y利差分位', 'erp_pct': 'ERP分位(HS300)', 'pe_pct': 'PE分位(HS300)',
       'cn10_chg60': '10Y国债60日变化', 'spx_mom20': '标普20日动量', 'us10_chg20': '美10Y 20日变化', 'brent_mom20': '布油20日动量'}
w = d[d.index >= '2005-01-01'].iloc[::5].copy()          # 周度采样
w = w.dropna(subset=['fwd20'])
w['up'] = (w['fwd20'] > 0).astype(int)
# ---------- A. 单因子 ----------
rows = []
periods = [('2005-2012', '2005', '2012'), ('2013-2019', '2013', '2019'), ('2020-2026', '2020', '2026')]
for f in FACT:
    x = w[[f, 'fwd20', 'up']].dropna()
    if len(x) < 100: continue
    ic = spearmanr(x[f], x['fwd20'])[0]
    r = {'因子': LAB[f], 'code': f, '样本起点': x.index[0].strftime('%Y-%m'), 'N周': len(x), 'IC全样本': round(ic, 3)}
    for nm, a, b in periods:
        y = x.loc[a:b]
        r[f'IC_{nm}'] = round(spearmanr(y[f], y['fwd20'])[0], 3) if len(y) > 50 else np.nan
    s = np.sign(ic) * (x[f] - x[f].median())          # 全样本方向（仅描述用）
    r['分位上下组20日收益差%'] = round((x.loc[x[f] >= x[f].quantile(.8), 'fwd20'].mean() - x.loc[x[f] <= x[f].quantile(.2), 'fwd20'].mean()) * 100, 2)
    rows.append(r)
fac = pd.DataFrame(rows).sort_values('IC全样本', key=abs, ascending=False)
fac['稳定性'] = fac[[c for c in fac.columns if c.startswith('IC_')]].apply(lambda r: '三段同号' if (np.sign(r.dropna()) == np.sign(r.dropna().iloc[0])).all() and len(r.dropna()) == 3 else '不稳定', axis=1)
fac.to_csv(f'{R}/factor_ic.csv', index=False)
print(fac.to_string())

# ---------- B. 样本外合成（日度/20日） ----------
def oos_composite(w, facs, start='2012-01-01', lag=4, min_n=200):
    preds = []
    idx = w.index
    for i, t in enumerate(idx):
        if t < pd.Timestamp(start): continue
        tr = w.iloc[:max(0, i - lag)]                  # 去掉最近 20 日（4 周）重叠
        if len(tr) < min_n: continue
        zs = []; used = []
        for f in facs:
            xx = tr[[f, 'fwd20']].dropna()
            if len(xx) < 150 or pd.isna(w.at[t, f]): continue
            ic = spearmanr(xx[f], xx['fwd20'])[0]
            if abs(ic) < 0.03: continue                 # 训练期不显著的不用
            mu, sd = xx[f].mean(), xx[f].std()
            zs.append(np.sign(ic) * np.clip((w.at[t, f] - mu) / sd, -3, 3)); used.append(f)
        comp = np.mean(zs) if zs else 0.0
        # 训练期合成值 -> P(up)：按合成值分箱的经验频率（贝叶斯平滑到基准率）
        preds.append((t, comp, len(used), tr['up'].mean()))
    p = pd.DataFrame(preds, columns=['date', 'comp', 'nfac', 'base']).set_index('date')
    return p
def comp_hist(w, facs, upto_i):
    pass
pc = oos_composite(w, FACT)
pc = pc.join(w[['fwd20', 'up', 'fwd_max20', 'fwd_min20', 'close', 'vol20']])
# 概率映射：扩展窗口 logistic（只用过去的 comp 与结果）
from sklearn.linear_model import LogisticRegression
probs = []
for i, t in enumerate(pc.index):
    tr = pc.iloc[:max(0, i - 4)]
    if len(tr) < 52: probs.append(np.nan); continue
    lr = LogisticRegression(C=1.0).fit(tr[['comp']], tr['up'])
    probs.append(lr.predict_proba(pc.loc[[t], ['comp']])[0, 1])
pc['p_up'] = probs
pc = pc.dropna(subset=['p_up'])
pc['pred'] = (pc['p_up'] > 0.5).astype(int)
def brier(p, y): return float(np.mean((p - y) ** 2))
res = {
 '样本外区间': f"{pc.index[0]:%Y-%m}~{pc.index[-1]:%Y-%m}", '周数': len(pc),
 '实际上涨占比': round(pc['up'].mean(), 3),
 '基准率命中(总猜训练期多数方向)': round(((pc['base'] > .5).astype(int) == pc['up']).mean(), 3),
 '合成信号命中率': round((pc['pred'] == pc['up']).mean(), 3),
 'Brier_合成': round(brier(pc['p_up'], pc['up']), 4), 'Brier_基准率': round(brier(pc['base'], pc['up']), 4),
 'IC_合成vs未来20日': round(spearmanr(pc['comp'], pc['fwd20'])[0], 3),
}
res['Brier技能分(1-B/Bref)'] = round(1 - res['Brier_合成'] / res['Brier_基准率'], 4)
for nm, a, b in [('2012-2016', '2012', '2016'), ('2017-2020', '2017', '2020'), ('2021-2026', '2021', '2026')]:
    y = pc.loc[a:b]
    res[f'命中率_{nm}'] = round((y['pred'] == y['up']).mean(), 3)
    res[f'IC_{nm}'] = round(spearmanr(y['comp'], y['fwd20'])[0], 3)
# 强信号
strong = pc[(pc['p_up'] > .6) | (pc['p_up'] < .4)]
res['强信号占比'] = round(len(strong) / len(pc), 3)
res['强信号命中率'] = round((strong['pred'] == strong['up']).mean(), 3) if len(strong) else None
# 分档收益
pc['bucket'] = pd.qcut(pc['comp'], 5, labels=['Q1最弱', 'Q2', 'Q3', 'Q4', 'Q5最强'])
bk = pc.groupby('bucket', observed=True).agg(周数=('fwd20', 'size'), 平均20日收益=('fwd20', 'mean'), 上涨概率=('up', 'mean')).round(4)
bk.to_csv(f'{R}/composite_quintiles.csv')
# 校准表
pc['pbin'] = pd.cut(pc['p_up'], [0, .4, .45, .5, .55, .6, 1])
cal = pc.groupby('pbin', observed=True).agg(N=('up', 'size'), 预测均值=('p_up', 'mean'), 实际频率=('up', 'mean')).round(3)
cal.to_csv(f'{R}/calibration.csv')
out['composite'] = res; print(res); print(bk); print(cal)
# 三分类（±3%）
def cls(r): return np.where(r > .03, 2, np.where(r < -.03, 0, 1))
pc['y3'] = cls(pc['fwd20'])
p3 = []
for i, t in enumerate(pc.index):
    tr = pc.iloc[:max(0, i - 4)]
    if len(tr) < 104: p3.append([np.nan] * 3); continue
    clim = np.bincount(tr['y3'], minlength=3) / len(tr)
    q = tr['comp'].quantile([1 / 3, 2 / 3]).values
    b = 0 if pc.at[t, 'comp'] < q[0] else (2 if pc.at[t, 'comp'] > q[1] else 1)
    trb = tr[(tr['comp'] < q[0]) if b == 0 else ((tr['comp'] > q[1]) if b == 2 else ((tr['comp'] >= q[0]) & (tr['comp'] <= q[1])))]
    cond = (np.bincount(trb['y3'], minlength=3) + 5 * clim) / (len(trb) + 5)
    p3.append(list(cond) + list(clim))
P3 = pd.DataFrame([x if len(x) == 6 else x + [np.nan] * 3 for x in p3], index=pc.index, columns=['pd', 'pf', 'pu', 'cd', 'cf', 'cu']).dropna()
Y = np.eye(3)[pc.loc[P3.index, 'y3'].astype(int)]
b3 = np.mean(np.sum((P3[['pd', 'pf', 'pu']].values - Y) ** 2, axis=1)); b3c = np.mean(np.sum((P3[['cd', 'cf', 'cu']].values - Y) ** 2, axis=1))
out['three_class'] = {'Brier3_合成': round(b3, 4), 'Brier3_基准率': round(b3c, 4), '技能分': round(1 - b3 / b3c, 4),
                      '实际分布_跌/震荡/涨': [round(v, 3) for v in Y.mean(0)]}
print(out['three_class'])
pc.to_csv(f'{R}/oos_composite_weekly.csv')

# ---------- C. 区间覆盖 ----------
cov = {}
for z, nm in [(1.28, '80%'), (1.645, '90%')]:
    hw = z * pc['vol20'] * np.sqrt(20 / 252)
    inside_end = ((pc['fwd20'] <= np.exp(hw) - 1) & (pc['fwd20'] >= np.exp(-hw) - 1)).mean()
    inside_path = ((pc['fwd_max20'] <= np.exp(hw) - 1) & (pc['fwd_min20'] >= np.exp(-hw) - 1)).mean()
    cov[nm] = {'期末落在区间内': round(inside_end, 3), '整段路径都在区间内': round(inside_path, 3)}
out['range_coverage'] = cov; print(cov)

# ---------- D. 月度宏观因子与阶段 ----------
Mm = M.copy()
macro_f = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip', 'cn10_chg3', 'cn10_pct', 'us10_chg3']
mlab = {'m1': 'M1同比', 'm1_chg3': 'M1同比3月变化', 'm1m2': 'M1-M2剪刀差', 'm1m2_chg3': '剪刀差3月变化', 'm2': 'M2同比', 'credit_imp': '信贷脉冲(12M新增贷款同比)',
        'credit_imp_chg3': '信贷脉冲3月变化', 'pmi': '制造业PMI', 'pmi_chg3': 'PMI(3MA)3月变化', 'ppi': 'PPI同比', 'ppi_chg3': 'PPI同比3月变化', 'cpi': 'CPI同比',
        'cpi_chg3': 'CPI同比3月变化', 'ppi_cpi': 'PPI-CPI', 'ip': '工业增加值同比', 'cn10_chg3': '10Y国债3月变化', 'cn10_pct': '10Y国债10年分位', 'us10_chg3': '美10Y 3月变化'}
LAGGED = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for c in LAGGED: Mm[c] = Mm[c].shift(1)          # 发布滞后 1 个月（PMI 月末当日发布，不滞后；利率为市场数据）
for c in ['mc_regime', 'clock']: Mm[c + '_obs'] = Mm[c].shift(1)
mr = []
for f in macro_f:
    for h in ['fwd1m', 'fwd3m', 'fwd6m']:
        x = Mm[[f, h]].dropna()
        x = x.loc['2009-01':]
        if len(x) < 60: continue
        mr.append({'因子': mlab[f], 'code': f, '期限': h, 'N月': len(x), 'IC': round(spearmanr(x[f], x[h])[0], 3),
                   'IC_2009-2016': round(spearmanr(x.loc[:'2016', f], x.loc[:'2016', h])[0], 3),
                   'IC_2017-2026': round(spearmanr(x.loc['2017':, f], x.loc['2017':, h])[0], 3)})
mfac = pd.DataFrame(mr); mfac.to_csv(f'{R}/macro_factor_ic.csv', index=False)
print(mfac.pivot(index='因子', columns='期限', values='IC'))
# 阶段 -> 后续表现（可观测版本，滞后1月）
reg = []
for col, nm in [('mc_regime_obs', '货币-信用'), ('clock_obs', '增长-通胀(中国版美林时钟)')]:
    for k, g in Mm.loc['2009-01':].groupby(col):
        reg.append({'框架': nm, '阶段': k, '月数': len(g), '后1月均值%': round(g['fwd1m'].mean() * 100, 2), '后1月胜率': round((g['fwd1m'] > 0).mean(), 2),
                    '后3月均值%': round(g['fwd3m'].mean() * 100, 2), '后6月均值%': round(g['fwd6m'].mean() * 100, 2), '后6月胜率': round((g['fwd6m'] > 0).mean(), 2)})
regt = pd.DataFrame(reg); regt.to_csv(f'{R}/macro_regime_returns.csv', index=False); print(regt.to_string())
# 阶段持续时间与转移
def runs(s):
    s = s.dropna(); r = []; cur = s.iloc[0]; n = 0; st = s.index[0]
    for t, v in s.items():
        if v == cur: n += 1
        else: r.append((cur, st, n)); cur = v; n = 1; st = t
    r.append((cur, st, n)); return pd.DataFrame(r, columns=['阶段', '起点', '月数'])
dur = []
for col, nm in [('mc_regime', '货币-信用'), ('clock', '增长-通胀')]:
    rr = runs(M.loc['2009-01':, col])
    for k, g in rr.groupby('阶段'): dur.append({'框架': nm, '阶段': k, '出现次数': len(g), '平均持续月': round(g['月数'].mean(), 1), '最长': g['月数'].max()})
    tm = pd.crosstab(M.loc['2009-01':, col], M.loc['2009-01':, col].shift(-1), normalize='index').round(2)
    tm.to_csv(f'{R}/transition_{"mc" if nm=="货币-信用" else "clock"}.csv')
pd.DataFrame(dur).to_csv(f'{R}/regime_durations.csv', index=False)
print(pd.DataFrame(dur))
# 阶段识别一致性：与文献/卖方公认的信用扩张起点对照
known_credit_turns = ['2008-11', '2012-04', '2016-07', '2018-12', '2020-02']  # 方正/德邦等
chk = []
for k in known_credit_turns:
    p = pd.Period(k, 'M'); win = M.loc[p - 2:p + 3, 'credit']
    chk.append({'公认信用扩张起点': k, '模型在±3个月内识别为宽信用': bool((win == '宽信用').any()), '模型首个宽信用月': str(win[win == '宽信用'].index[0]) if (win == '宽信用').any() else '无'})
pd.DataFrame(chk).to_csv(f'{R}/credit_turn_check.csv', index=False); print(pd.DataFrame(chk))

# ---------- E. 宏观拐点预测：领先指标 -> 未来3个月 PMI / PPI 方向 ----------
tp = []
Mx = M.copy()
Mx['pmi_fwd3'] = Mx['pmi3'].shift(-3) - Mx['pmi3']
Mx['ppi_fwd3'] = Mx['ppi'].shift(-3) - Mx['ppi']
Mx['ip_fwd6'] = Mx['ip'].shift(-6) - Mx['ip']
for tgt, tl in [('pmi_fwd3', '未来3月PMI方向'), ('ppi_fwd3', '未来3月PPI方向'), ('ip_fwd6', '未来6月工业增加值方向')]:
    for f in ['credit_imp_chg3', 'm1_chg3', 'm1m2_chg3', 'cn10_chg3', 'pmi_chg3', 'ppi_chg3']:
        x = pd.DataFrame({'f': Mx[f].shift(1) if f in LAGGED else Mx[f], 'y': Mx[tgt]}).loc['2009-01':].dropna()
        x = x[(x['y'] != 0)]
        hit = (np.sign(x['f']) == np.sign(x['y'])).mean()
        base = max((x['y'] > 0).mean(), 1 - (x['y'] > 0).mean())
        tp.append({'预测目标': tl, '领先指标': mlab[f], 'N': len(x), '方向命中率': round(hit, 3), '基准率(多数类)': round(base, 3), 'IC': round(spearmanr(x['f'], x['y'])[0], 3)})
tpd = pd.DataFrame(tp); tpd.to_csv(f'{R}/macro_turning_point.csv', index=False); print(tpd.to_string())
# 领先期：交叉相关
lead = []
for f in ['credit_imp', 'm1', 'm1m2']:
    for L in range(0, 13, 3):
        x = pd.DataFrame({'f': M[f].shift(L), 'y': M['pmi3']}).loc['2009':].dropna()
        lead.append({'指标': mlab[f], '领先月数': L, '与PMI(3MA)相关': round(x.corr().iloc[0, 1], 3)})
        x = pd.DataFrame({'f': M[f].shift(L), 'y': M['ppi']}).loc['2009':].dropna()
        lead[-1]['与PPI相关'] = round(x.corr().iloc[0, 1], 3)
pd.DataFrame(lead).to_csv(f'{R}/macro_lead_lag.csv', index=False); print(pd.DataFrame(lead))

# ---------- F. 历史阶段复盘 ----------
eps = [('2015股灾前', '2015-06-12'), ('2015股灾中', '2015-07-08'), ('2016熔断', '2016-01-04'), ('2016熔断后底部', '2016-01-28'),
       ('2018贸易战开始', '2018-03-23'), ('2018年底', '2018-12-28'), ('2020疫情开市', '2020-02-03'), ('2020疫情3月', '2020-03-23'),
       ('2024-09政策急转前', '2024-09-13'), ('2024-09-24后', '2024-09-30'), ('2024-10-08高点', '2024-10-08')]
er = []
for nm, dt in eps:
    t = pc.index[pc.index.get_indexer([pd.Timestamp(dt)], method='nearest')[0]]
    p = pd.Period(t, 'M') - 1
    er.append({'阶段': nm, '信号日': t.strftime('%Y-%m-%d'), '合成值': round(pc.at[t, 'comp'], 2), 'P(20日上涨)': round(pc.at[t, 'p_up'], 2),
               '实际20日%': round(pc.at[t, 'fwd20'] * 100, 1), '判断': '对' if (pc.at[t, 'p_up'] > .5) == (pc.at[t, 'fwd20'] > 0) else '错',
               '宏观阶段(货币信用)': M.at[p, 'mc_regime'] if p in M.index else '', '宏观阶段(时钟)': M.at[p, 'clock'] if p in M.index else ''})
ept = pd.DataFrame(er); ept.to_csv(f'{R}/episodes.csv', index=False); print(ept.to_string())

# ---------- G. 指数 vs 板块：外部变量的映射差异 ----------
x = d[['spx_mom20', 'brent_mom20', 'mom20', 'energy_index_ret20', 'financials_ret20', 'it_ret20', 'consumer_ret20']].iloc[::20].dropna().loc['2010':]
sec = []
import statsmodels.api as sm
for y, nm in [('mom20', '上证综指'), ('energy_index_ret20', '上证能源'), ('financials_ret20', '上证金融'), ('it_ret20', '上证信息'), ('consumer_ret20', '上证消费')]:
    m = sm.OLS(x[y], sm.add_constant(x[['spx_mom20', 'brent_mom20']])).fit()
    sec.append({'对象': nm, '标普20日β': round(m.params['spx_mom20'], 2), 't(标普)': round(m.tvalues['spx_mom20'], 1), '布油20日β': round(m.params['brent_mom20'], 2), 't(布油)': round(m.tvalues['brent_mom20'], 1), 'R2': round(m.rsquared, 2)})
sect = pd.DataFrame(sec); sect.to_csv(f'{R}/index_vs_sector_beta.csv', index=False); print(sect)

# ---------- H. 历史类比（宏观状态最近邻） ----------
vec = ['ppi', 'ppi_chg3', 'cpi', 'm1', 'pmi3', 'cn10_pct', 'us10_chg3', 'ret3m_past', 'credit_imp']
Z = M[vec].copy()
cur_p = pd.Period('2026-10', 'M')
Z.loc[cur_p, 'm1'] = M.loc[pd.Period('2026-09', 'M'), 'm1']; Z.loc[cur_p, 'credit_imp'] = M.loc[pd.Period('2026-09', 'M'), 'credit_imp']
Zs = (Z - Z.loc['2009':'2024'].mean()) / Z.loc['2009':'2024'].std()
hist = Zs.loc['2009-01':'2024-10'].dropna()
dist = np.sqrt(((hist - Zs.loc[cur_p]) ** 2).sum(axis=1)).sort_values()
an = []; seen = []
for p, dv in dist.items():
    if any(abs((p - s).n) < 6 for s in seen): continue
    seen.append(p)
    an.append({'类比月份': str(p), '距离': round(dv, 2), 'PPI': M.at[p, 'ppi'], 'CPI': M.at[p, 'cpi'], 'M1': M.at[p, 'm1'], 'PMI3': round(M.at[p, 'pmi3'], 1),
               '10Y分位': round(M.at[p, 'cn10_pct'], 2), '后1月%': round(M.at[p, 'fwd1m'] * 100, 1), '后3月%': round(M.at[p, 'fwd3m'] * 100, 1),
               '后6月%': round(M.at[p, 'fwd6m'] * 100, 1), '后12月%': round(M.at[p, 'fwd12m'] * 100, 1) if pd.notna(M.at[p, 'fwd12m']) else None})
    if len(an) == 8: break
ant = pd.DataFrame(an); ant.to_csv(f'{R}/macro_analogs.csv', index=False); print(ant.to_string())
out['analog_summary'] = {k: round(ant[k].mean(), 2) for k in ['后1月%', '后3月%', '后6月%']}
out['analog_summary'].update({'后1月胜率': round((ant['后1月%'] > 0).mean(), 2), '后6月胜率': round((ant['后6月%'] > 0).mean(), 2)})

# ---------- I. 当前读数 ----------
last = d.index[-1]
cur = {}
facs_used = []
tr = w
for f in FACT:
    xx = tr[[f, 'fwd20']].dropna(); ic = spearmanr(xx[f], xx['fwd20'])[0]
    if abs(ic) < 0.03 or pd.isna(d.at[last, f]): continue
    z = np.sign(ic) * np.clip((d.at[last, f] - xx[f].mean()) / xx[f].std(), -3, 3)
    facs_used.append({'因子': LAB[f], '当前值': round(d.at[last, f], 4), '训练IC': round(ic, 3), '贡献z': round(z, 2)})
comp_now = float(np.mean([r['贡献z'] for r in facs_used]))
lr = LogisticRegression().fit(pc[['comp']], pc['up'])
p_now = float(lr.predict_proba(pd.DataFrame({'comp': [comp_now]}))[0, 1])
q = pc['comp'].quantile([1 / 3, 2 / 3]).values
b = pc[(pc['comp'] < q[0])] if comp_now < q[0] else (pc[pc['comp'] > q[1]] if comp_now > q[1] else pc[(pc['comp'] >= q[0]) & (pc['comp'] <= q[1])])
cond3 = np.bincount(b['y3'], minlength=3) / len(b)
cur = {'日期': str(last.date()), '收盘': float(d.at[last, 'close']), '合成值': round(comp_now, 3), '合成值历史分位': round((pc['comp'] < comp_now).mean(), 2),
       'P(20日上涨)_logistic': round(p_now, 3), '同档历史三分类_跌/震荡/涨': [round(v, 3) for v in cond3],
       'vol20': round(float(d.at[last, 'vol20']), 4), '20日80%区间': [round(d.at[last, 'close'] * np.exp(-1.28 * d.at[last, 'vol20'] * np.sqrt(20 / 252))), round(d.at[last, 'close'] * np.exp(1.28 * d.at[last, 'vol20'] * np.sqrt(20 / 252)))],
       '5日80%区间': [round(d.at[last, 'close'] * np.exp(-1.28 * d.at[last, 'vol20'] * np.sqrt(5 / 252))), round(d.at[last, 'close'] * np.exp(1.28 * d.at[last, 'vol20'] * np.sqrt(5 / 252)))],
       '宏观阶段_货币信用(9月数据)': M.loc[pd.Period('2026-09', 'M'), 'mc_regime'], '宏观阶段_时钟(10月PMI/PPI)': M.loc[pd.Period('2026-10', 'M'), 'clock']}
pd.DataFrame(facs_used).to_csv(f'{R}/current_factor_readings.csv', index=False)
out['current'] = cur; print(json.dumps(cur, ensure_ascii=False, indent=1)); print(pd.DataFrame(facs_used))
json.dump(out, open(f'{R}/summary.json', 'w'), ensure_ascii=False, indent=1, default=str)
