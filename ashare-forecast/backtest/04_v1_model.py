"""v1 正式模型：带“稳定性门槛”的合成信号（解决 03 中等权合成样本外失效的问题）。
规则（全部只用训练期数据，扩展窗口）：
 因子入选 = 训练期最近三个不重叠 3 年窗口的 IC 同号 且 |全训练期IC|>=0.03；方向取训练期 IC 符号。
 日度层（20日）：估值/资金/量价/外部候选因子；月度层（1月/3月）：宏观候选因子。
 概率 = 合成值所在训练期三分位档的经验频率，向基准率做贝叶斯收缩（先验强度 k=20）。"""
import pandas as pd, numpy as np, os, json, warnings
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
B = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(B, 'results')
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')

def stable_select(tr, facs, y, win, min_ic=.03):
    sel = []
    for f in facs:
        x = tr[[f, y]].dropna()
        if len(x) < 3 * win: continue
        ic = spearmanr(x[f], x[y])[0]
        if abs(ic) < min_ic: continue
        subs = [spearmanr(x[f].iloc[-(k + 1) * win: len(x) - k * win], x[y].iloc[-(k + 1) * win: len(x) - k * win])[0] for k in range(3)]
        if all(np.sign(s) == np.sign(ic) for s in subs): sel.append((f, np.sign(ic), x[f].mean(), x[f].std()))
    return sel

def run(df, facs, y, start, gap, win, k=20, min_train=150, band=.03):
    # v1.1 修正：三分类阈值 band 由调用方传入（v1 在此处写死 ±3%，导致 5 日层与 3 个月层的三分类训练标签与评分口径不一致）
    rec = []
    for i, t in enumerate(df.index):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)]
        if len(tr) < min_train: continue
        sel = stable_select(tr, facs, y, win)
        def comp_of(frame):
            z = [s * ((frame[f] - mu) / sd).clip(-3, 3) for f, s, mu, sd in sel]
            return pd.concat(z, axis=1).mean(axis=1) if z else pd.Series(0, index=frame.index)
        ctr = comp_of(tr).dropna(); c = comp_of(df.loc[[t]]).iloc[0] if sel else 0.0
        yt = tr.loc[ctr.index, y]
        up = (yt > 0).astype(int); base = up.mean()
        if sel and not pd.isna(c):
            q = ctr.quantile([1 / 3, 2 / 3]).values
            m = (ctr < q[0]) if c < q[0] else ((ctr > q[1]) if c > q[1] else ((ctr >= q[0]) & (ctr <= q[1])))
            p = (up[m].sum() + k * base) / (m.sum() + k)
            y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3)
            p3 = (np.bincount(y3[m.values], minlength=3) + k * clim) / (m.sum() + k)
        else:
            p = base; y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3); p3 = clim
        rec.append({'t': t, 'comp': c, 'nsel': len(sel), 'sel': '|'.join(f for f, *_ in sel), 'p_up': p, 'base': base,
                    'p_dn3': p3[0], 'p_flat3': p3[1], 'p_up3': p3[2], 'c_dn3': clim[0], 'c_flat3': clim[1], 'c_up3': clim[2], 'y': df.at[t, y]})
    return pd.DataFrame(rec).set_index('t').dropna(subset=['y'])

def score(r, name, band=.03):
    up = (r['y'] > 0).astype(int)
    y3 = np.where(r['y'] > band, 2, np.where(r['y'] < -band, 0, 1)); Y = np.eye(3)[y3]
    b = np.mean((r['p_up'] - up) ** 2); bb = np.mean((r['base'] - up) ** 2)
    b3 = np.mean(np.sum((r[['p_dn3', 'p_flat3', 'p_up3']].values - Y) ** 2, 1)); b3c = np.mean(np.sum((r[['c_dn3', 'c_flat3', 'c_up3']].values - Y) ** 2, 1))
    pred3 = r[['p_dn3', 'p_flat3', 'p_up3']].values.argmax(1); pred3c = r[['c_dn3', 'c_flat3', 'c_up3']].values.argmax(1)
    out = {'模型': name, '样本外': f"{r.index[0]}~{r.index[-1]}", 'N': len(r), '实际上涨率': round(up.mean(), 3),
           '方向命中率': round(((r['p_up'] > .5).astype(int) == up).mean(), 3), '基准命中率': round(((r['base'] > .5).astype(int) == up).mean(), 3),
           'Brier': round(b, 4), 'Brier基准': round(bb, 4), 'Brier技能': round(1 - b / bb, 4),
           '三分类命中': round((pred3 == y3).mean(), 3), '三分类基准命中': round((pred3c == y3).mean(), 3),
           'Brier3': round(b3, 4), 'Brier3基准': round(b3c, 4), 'Brier3技能': round(1 - b3 / b3c, 4),
           'IC(合成,未来收益)': round(spearmanr(r['comp'], r['y'])[0], 3), '平均入选因子数': round(r['nsel'].mean(), 1)}
    strong = r[(r['p_up'] - .5).abs() > .08]
    out['强信号占比'] = round(len(strong) / len(r), 3)
    out['强信号命中'] = round(((strong['p_up'] > .5).astype(int) == (strong['y'] > 0)).mean(), 3) if len(strong) else None
    return out

# ---- 日度层（周采样，20日） ----
w = d[d.index >= '2005-01-01'].iloc[::5].copy()
DF = ['mom20', 'mom60', 'mom120', 'ma_trend', 'dist_ma60', 'vol_pct', 'amt_ratio', 'amt_chg', 'margin_chg20', 'margin_rel',
      'dy_spread_pct', 'erp_pct', 'pe_pct', 'cn10_chg60', 'spx_mom20', 'us10_chg20', 'brent_mom20']
rd = run(w, DF, 'fwd20', pd.Timestamp('2013-01-01'), gap=4, win=156, min_train=300)
rd.to_csv(f'{R}/v1_daily_oos.csv')
# 估值单层对照
rv = run(w, ['dy_spread_pct', 'erp_pct', 'pe_pct'], 'fwd20', pd.Timestamp('2013-01-01'), gap=4, win=156, min_train=300)
# 5日（周度预测）
w5 = d[d.index >= '2005-01-01'].iloc[::5].copy()
r5 = run(w5, DF, 'fwd5', pd.Timestamp('2013-01-01'), gap=1, win=156, min_train=300, band=.015)
# ---- 月度宏观层 ----
Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for c in LAG: Mm[c] = Mm[c].shift(1)
MF = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3']
# 月度加入估值（月末股息率利差分位）
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
Mm = Mm.loc['2008-01':]
rm1 = run(Mm, MF + ['dy_spread_pct'], 'fwd1m', pd.Period('2014-01', 'M'), gap=1, win=24, min_train=60, k=10)
rm3 = run(Mm, MF + ['dy_spread_pct'], 'fwd3m', pd.Period('2014-01', 'M'), gap=3, win=24, min_train=60, k=10, band=.06)
rm1.to_csv(f'{R}/v1_macro_1m_oos.csv'); rm3.to_csv(f'{R}/v1_macro_3m_oos.csv')
sc = pd.DataFrame([score(rd, '日度层v1(稳定性门槛,20日)'), score(rv, '仅估值层(20日)'), score(r5, '日度层v1(5日)', band=.015),
                   score(rm1, '宏观+估值月度层(1个月)'), score(rm3, '宏观+估值月度层(3个月)', band=.06)])
sc.to_csv(f'{R}/v1_oos_scores.csv', index=False)
print(sc.T.to_string())
# 入选频率
for nm, r in [('daily', rd), ('macro1m', rm1), ('macro3m', rm3)]:
    s = pd.Series('|'.join(r['sel']).split('|')).value_counts() / len(r)
    s.round(3).to_csv(f'{R}/v1_selection_freq_{nm}.csv'); print(nm, s.round(2).to_dict())
# 分年命中
rd['yr'] = rd.index.year
yr = rd.groupby('yr').apply(lambda g: pd.Series({'N': len(g), '命中': ((g['p_up'] > .5) == (g['y'] > 0)).mean(), '基准': ((g['base'] > .5) == (g['y'] > 0)).mean(), 'IC': spearmanr(g['comp'], g['y'])[0]})).round(3)
yr.to_csv(f'{R}/v1_daily_by_year.csv'); print(yr)
# 当前
def now(df, facs, y, win, k, gap):
    tr = df.dropna(subset=[y]); sel = stable_select(tr, facs, y, win)
    t = df.index[-1]
    z = {f: float(s * np.clip((df.at[t, f] - mu) / sd, -3, 3)) for f, s, mu, sd in sel if not pd.isna(df.at[t, f])}
    c = np.mean(list(z.values()))
    ctr = pd.concat([s * ((tr[f] - mu) / sd).clip(-3, 3) for f, s, mu, sd in sel], axis=1).mean(axis=1).dropna()
    yt = tr.loc[ctr.index, y]; up = (yt > 0).astype(int); base = up.mean(); q = ctr.quantile([1 / 3, 2 / 3]).values
    m = (ctr < q[0]) if c < q[0] else ((ctr > q[1]) if c > q[1] else ((ctr >= q[0]) & (ctr <= q[1])))
    band = .03 if y in ('fwd20', 'fwd1m') else (.015 if y == 'fwd5' else .06)
    y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3)
    p3 = (np.bincount(y3[m.values], minlength=3) + k * clim) / (m.sum() + k)
    return {'as_of': str(t), 'selected': z, 'comp': round(c, 3), 'comp_pct': round((ctr < c).mean(), 2), 'base_up': round(base, 3),
            'p_up': round((up[m].sum() + k * base) / (m.sum() + k), 3), 'p3_dn_flat_up': [round(v, 3) for v in p3], 'clim3': [round(v, 3) for v in clim]}
wl = pd.concat([w, d.loc[[d.index[-1]]]]); wl = wl[~wl.index.duplicated()]
cur = {'daily20': now(wl, DF, 'fwd20', 156, 20, 4), 'daily5': now(wl, DF, 'fwd5', 156, 20, 1),
       'macro1m': now(Mm, MF + ['dy_spread_pct'], 'fwd1m', 24, 10, 1), 'macro3m': now(Mm, MF + ['dy_spread_pct'], 'fwd3m', 24, 10, 3)}
print(json.dumps(cur, ensure_ascii=False, indent=1, default=str))
json.dump({'scores': sc.to_dict('records'), 'current': cur}, open(f'{R}/v1_summary.json', 'w'), ensure_ascii=False, indent=1, default=str)
