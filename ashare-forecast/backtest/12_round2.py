"""第二轮独立验证（换验证方法）：
A 区间：换标的（沪深300/中证500/创业板）、换样本外起点（2010/2016/2020）、逐年最差覆盖；
B 波动率条件三分类：换标的、换起点、块 bootstrap P(技能>0)；
C 3M Rapach 组合：滚动窗口(96 月)代替扩展窗口、逐个剔除因子、换标的(沪深300)、k 敏感性；
D HMM 1 周方向：块 bootstrap、分宏观阶段、换标的；
E 1M：v1 与 Rapach 50/50 混合。"""
import pandas as pd, numpy as np, os, sys, warnings
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sys.path.insert(0, B)
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
mc_obs = M['mc_regime'].shift(1); clk_obs = M['clock'].shift(1)
def load(name):
    x = pd.read_csv(f'{D}/{name}.csv', parse_dates=['date']).set_index('date').sort_index()
    return x.loc[:'2026-11-10']
IDX = {'上证综指': load('sh_index_daily_em').loc['2002':], '沪深300': load('hs300_daily_em'), '中证500': load('csi500'), '创业板指': load('cyb')}
def b3(P, y): Y = np.eye(3)[y]; return np.mean(np.sum((P - Y) ** 2, 1))
def cbb(e1, e0, reps=2000, blk=26, seed=1):
    rng = np.random.default_rng(seed); n = len(e1); o = []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk))); ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]; o.append(1 - e1[ix].mean() / e0[ix].mean())
    o = np.array(o); return round(np.percentile(o, 5), 4), round(np.percentile(o, 95), 4), round((o > 0).mean(), 3)

# ---------- A + B ----------
def weekly(px, h, start):
    c, hi, lo = px['close'], px['high'], px['low']; lr = np.log(c).diff()
    v20 = lr.rolling(20).std() * np.sqrt(252); v250 = lr.rolling(250, min_periods=120).std() * np.sqrt(252); mix = np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)
    f = pd.DataFrame({'s20': v20 * np.sqrt(h / 252), 'smix': mix * np.sqrt(h / 252), 'ret': c.shift(-h) / c - 1})
    f['zend'] = np.log(1 + f['ret']) / f['s20']; f['zmix'] = np.log(1 + f['ret']) / f['smix']
    f['zpath'] = np.maximum(np.log(hi.rolling(h).max().shift(-h) / c), -np.log(lo.rolling(h).min().shift(-h) / c)) / f['s20']
    return f.dropna(subset=['s20', 'smix']).iloc[::5]
recA, recB, bootB = [], [], []
for nm, px in IDX.items():
    for h, band in [(5, .015), (20, .03)]:
        f = weekly(px, h, None); gap = h // 5; rows = []
        for i in range(len(f)):
            t = f.index[i]
            if i - gap < 300 or pd.isna(f['ret'].iloc[i]): continue
            cal = f.iloc[max(0, i - gap - 520): i - gap]
            ze = cal['zend'].abs().dropna().values; zp = cal['zpath'].dropna().values; zm = cal['zmix'].dropna().values
            qe = np.quantile(ze, min(1, np.ceil((len(ze) + 1) * .8) / len(ze))); qp = np.quantile(zp, min(1, np.ceil((len(zp) + 1) * .9) / len(zp)))
            sm = f['smix'].iloc[i]; pu = np.mean(zm > np.log(1 + band) / sm); pdn = np.mean(zm < np.log(1 - band) / sm)
            yy = f['ret'].iloc[i]; y3 = 2 if yy > band else (0 if yy < -band else 1)
            hist = cal['ret'].dropna(); clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()])
            rows.append({'t': t, 'in_end': abs(f['zend'].iloc[i]) <= qe, 'in_path': f['zpath'].iloc[i] <= qp, 'in_path_v1': f['zpath'].iloc[i] <= 1.645,
                         'pv': [pdn, 1 - pu - pdn, pu], 'pc': list(clim), 'y3': y3})
        o = pd.DataFrame(rows).set_index('t')
        for st in ['2010-01-01', '2016-01-01', '2020-01-01']:
            x = o.loc[st:]
            if len(x) < 100: continue
            yrcov = x.groupby(x.index.year)['in_path'].mean()
            recA.append({'标的': nm, 'h': h, '起点': st[:4], 'N': len(x), '期末80%覆盖': round(x['in_end'].mean(), 3), '路径90%覆盖(盘中)': round(x['in_path'].mean(), 3),
                         'v1路径覆盖': round(x['in_path_v1'].mean(), 3), '逐年最差路径覆盖': round(yrcov.min(), 3), '最差年份': int(yrcov.idxmin())})
            P = np.array(x['pv'].tolist()); C = np.array(x['pc'].tolist()); y = x['y3'].values.astype(int)
            recB.append({'标的': nm, 'h': h, '起点': st[:4], 'N': len(x), 'Brier3技能(波动率条件 vs 气候)': round(1 - b3(P, y) / b3(C, y), 4)})
            if st == '2010-01-01' or (nm == '创业板指' and st == '2016-01-01'):
                Y = np.eye(3)[y]; e1 = np.sum((P - Y) ** 2, 1); e0 = np.sum((C - Y) ** 2, 1)
                lo5, hi95, pp = cbb(e1, e0); bootB.append({'标的': nm, 'h': h, '起点': st[:4], 'bootstrap5%': lo5, 'bootstrap95%': hi95, 'P(技能>0)': pp})
A = pd.DataFrame(recA); Bt = pd.DataFrame(recB); BB = pd.DataFrame(bootB)
A.to_csv(f'{R}/r2_interval_cross_index.csv', index=False); Bt.to_csv(f'{R}/r2_three_class_cross_index.csv', index=False); BB.to_csv(f'{R}/r2_three_class_bootstrap.csv', index=False)
pd.set_option('display.width', 250); print(A.to_string()); print(Bt.pivot_table(index=['标的', 'h'], columns='起点', values='Brier3技能(波动率条件 vs 气候)').to_string()); print(BB.to_string())

# ---------- C: 3M Rapach 组合 ----------
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG: Mm[col] = Mm[col].shift(1)
MF = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3']
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
hs = IDX['沪深300']['close'].resample('ME').last(); hs.index = hs.index.to_period('M')
Mm['hs_fwd3m'] = hs.shift(-3) / hs - 1; Mm['hs_fwd1m'] = hs.shift(-1) / hs - 1
Mm = Mm.loc['2008-01':]; F = MF + ['dy_spread_pct']
def rapach(df, facs, y, gap, k=10, window=None, start=pd.Period('2014-01', 'M'), min_train=60):
    rec = []
    for i, t in enumerate(df.index):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[y])
        if window: tr = tr.iloc[-window:]
        if len(tr) < min_train or pd.isna(df.at[t, y]): continue
        up = (tr[y] > 0).astype(int); base = up.mean(); ps = []
        for f in facs:
            x = tr[f]; m = x.notna(); v = df.at[t, f]
            if m.sum() < min_train or pd.isna(v): continue
            q = x[m].quantile([1 / 3, 2 / 3]).values
            sel = ((x < q[0]) if v < q[0] else ((x > q[1]) if v > q[1] else ((x >= q[0]) & (x <= q[1])))) & m
            ps.append((up[sel].sum() + k * base) / (sel.sum() + k))
        rec.append({'t': t, 'p_up': np.mean(ps), 'base': base, 'y': df.at[t, y]})
    return pd.DataFrame(rec).set_index('t')
def sk(r):
    u = (r['y'] > 0).astype(int); return 1 - np.mean((r['p_up'] - u) ** 2) / np.mean((r['base'] - u) ** 2)
def full(lab, r):
    u = (r['y'] > 0).astype(int).values; e1 = (r['p_up'].values - u) ** 2; e0 = (r['base'].values - u) ** 2
    lo5, hi95, pp = cbb(e1, e0, blk=12)
    return {'配置': lab, 'N': len(r), 'Brier技能': round(sk(r), 4), '2014-19': round(sk(r[r.index.year < 2020]), 4), '2020-26': round(sk(r[r.index.year >= 2020]), 4), 'bootstrap5%': lo5, 'P(技能>0)': pp}
recC = [full('3M 扩展窗口(第一轮口径)', rapach(Mm, F, 'fwd3m', 3)), full('3M 滚动96月窗口', rapach(Mm, F, 'fwd3m', 3, window=96)),
        full('3M k=5', rapach(Mm, F, 'fwd3m', 3, k=5)), full('3M k=20', rapach(Mm, F, 'fwd3m', 3, k=20)),
        full('3M 起点2017', rapach(Mm, F, 'fwd3m', 3, start=pd.Period('2017-01', 'M'))),
        full('3M 换标的:沪深300', rapach(Mm, F, 'hs_fwd3m', 3))]
lofo = []
for f in F:
    lofo.append({'剔除因子': f, 'Brier技能': round(sk(rapach(Mm, [x for x in F if x != f], 'fwd3m', 3)), 4)})
LOFO = pd.DataFrame(lofo)
recC.append({'配置': '逐个剔除因子：最小/最大技能', 'Brier技能': f"{LOFO['Brier技能'].min()} / {LOFO['Brier技能'].max()}"})
# E: 1M 混合
import v1lib
r1v = pd.read_csv(f'{R}/v1_macro_1m_oos.csv'); r1v['t'] = pd.PeriodIndex(r1v['t'], freq='M'); r1v = r1v.set_index('t')
r1c = rapach(Mm, F, 'fwd1m', 1)
j = r1v[['p_up', 'base', 'y']].join(r1c[['p_up']].rename(columns={'p_up': 'pc'}), how='inner')
recC.append(full('1M v1(对照)', j[['p_up', 'base', 'y']]))
recC.append(full('1M Rapach', j.assign(p_up=j['pc'])[['p_up', 'base', 'y']]))
recC.append(full('1M v1×0.5+Rapach×0.5', j.assign(p_up=.5 * j['p_up'] + .5 * j['pc'])[['p_up', 'base', 'y']]))
recC.append(full('1M v1 收缩50%向基准', j.assign(p_up=.5 * j['p_up'] + .5 * j['base'])[['p_up', 'base', 'y']]))
r1h = rapach(Mm, F, 'hs_fwd1m', 1); recC.append(full('1M Rapach 换标的:沪深300', r1h))
C = pd.DataFrame(recC); C.to_csv(f'{R}/r2_macro_combo.csv', index=False); LOFO.to_csv(f'{R}/r2_rapach3m_leave_one_factor_out.csv', index=False)
print(C.to_string()); print(LOFO.to_string())
# 留一宏观阶段：在每个货币-信用阶段内的技能（滚动窗口版本）
r3w = rapach(Mm, F, 'fwd3m', 3, window=96)
rg = [{'阶段': g, 'N': len(x), 'Brier技能': round(sk(x), 3)} for g, x in r3w.groupby(mc_obs.reindex(r3w.index).values) if len(x) >= 12]
rg += [{'阶段': g, 'N': len(x), 'Brier技能': round(sk(x), 3)} for g, x in r3w.groupby(clk_obs.reindex(r3w.index).values) if len(x) >= 12]
pd.DataFrame(rg).to_csv(f'{R}/r2_rapach3m_rolling_by_regime.csv', index=False); print(pd.DataFrame(rg).to_string())

# ---------- D: HMM 1 周方向 ----------
h = pd.read_csv(f'{R}/r1_hmm_filtered.csv', parse_dates=[0], index_col=0)['p_hi']
recD = []
for nm in ['上证综指', '沪深300', '中证500']:
    c = IDX[nm]['close']; f = pd.DataFrame({'y': c.shift(-5) / c - 1}).iloc[::5]
    f['x'] = h.reindex(f.index, method='ffill', tolerance=pd.Timedelta(days=7)); f = f.dropna()
    rec = []
    for i, t in enumerate(f.index):
        if t < pd.Timestamp('2014-01-01'): continue
        tr = f.iloc[:max(0, i - 1)]
        if len(tr) < 60: continue
        up = (tr['y'] > 0).astype(int); base = up.mean(); q = tr['x'].quantile([1 / 3, 2 / 3]).values; v = f.at[t, 'x']
        sel = (tr['x'] < q[0]) if v < q[0] else ((tr['x'] > q[1]) if v > q[1] else ((tr['x'] >= q[0]) & (tr['x'] <= q[1])))
        rec.append({'t': t, 'p_up': (up[sel].sum() + 20 * base) / (sel.sum() + 20), 'base': base, 'y': f.at[t, 'y']})
    r = pd.DataFrame(rec).set_index('t'); u = (r['y'] > 0).astype(int).values
    lo5, hi95, pp = cbb((r['p_up'].values - u) ** 2, (r['base'].values - u) ** 2)
    per = r.index.to_period('M'); reg = mc_obs.reindex(per).values
    regsk = {g: round(sk(r[reg == g]), 3) for g in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']}
    recD.append({'标的': nm, 'N': len(r), 'Brier技能': round(sk(r), 4), '2014-19': round(sk(r[r.index.year < 2020]), 4), '2020-26': round(sk(r[r.index.year >= 2020]), 4),
                 'bootstrap5%': lo5, 'P(技能>0)': pp, **regsk})
Dd = pd.DataFrame(recD); Dd.to_csv(f'{R}/r2_hmm_1w_direction.csv', index=False); print(Dd.to_string())
