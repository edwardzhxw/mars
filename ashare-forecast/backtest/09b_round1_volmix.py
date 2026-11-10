"""第一轮补充：三分类波动率条件用“混合波动率”(20日与250日各半) 作尺度，检验能否修复衰退/低波动阶段的负技能。"""
import pandas as pd, numpy as np, os, warnings
warnings.filterwarnings('ignore')
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':]
c = sh['close']; lr = np.log(c).diff()
v20 = lr.rolling(20).std() * np.sqrt(252); v250 = lr.rolling(250).std() * np.sqrt(252)
SC = {'v20': v20, 'mix': np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)}
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
def b3(P, y): Y = np.eye(3)[y]; return np.mean(np.sum((P - Y) ** 2, 1))
def run_obj(name, r, te, h, band, sc, N=520):
    vol = SC[sc]; f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's': vol * np.sqrt(h / 252)}); f['z'] = np.log(1 + f['ret']) / f['s']; f = f.loc['2005':].iloc[::5]
    P = []
    for t in te:
        cal = f.loc[:t - pd.Timedelta(days=int(h * 1.5) + 2)].dropna().iloc[-N:]; s = vol.loc[:t].iloc[-1] * np.sqrt(h / 252); zz = cal['z'].values
        pu = np.mean(zz > np.log(1 + band) / s); pdn = np.mean(zz < np.log(1 - band) / s); P.append([pdn, 1 - pu - pdn, pu])
    return np.array(P)
objs = []
for name, fn, h, band in [('1M宏观层', 'v1_macro_1m_oos.csv', 20, .03), ('3M宏观层', 'v1_macro_3m_oos.csv', 60, .06)]:
    r = pd.read_csv(f'{R}/{fn}'); r['t'] = pd.PeriodIndex(r['t'], freq='M'); r = r.set_index('t')
    te = [c.loc[:p.end_time].index[-1] for p in r.index]; objs.append((name, r, te, h, band, r.index))
for name, fn, h, band in [('1W日度5日层', 'r1_daily5_oos.csv', 5, .015), ('1M日度20日层', 'v1_daily_oos.csv', 20, .03)]:
    r = pd.read_csv(f'{R}/{fn}', parse_dates=['t']).set_index('t'); objs.append((name, r, list(r.index), h, band, r.index.to_period('M')))
rows = []
for name, r, te, h, band, per in objs:
    y = np.where(r['y'] > band, 2, np.where(r['y'] < -band, 0, 1)); Pc = r[['c_dn3', 'c_flat3', 'c_up3']].values
    mc = M['mc_regime'].shift(1).reindex(per).values; ck = M['clock'].shift(1).reindex(per).values; yr = np.array([p.year for p in per])
    Ps = {sc: run_obj(name, r, te, h, band, sc) for sc in SC}
    groups = [('全', yr > 0), ('2014-19', yr < 2020), ('2020-26', yr >= 2020)] + [(k, mc == k) for k in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']] + [(k, ck == k) for k in ['复苏', '过热', '滞胀', '衰退']]
    for g, m in groups:
        if m.sum() < 12: continue
        bc = b3(Pc[m], y[m]); rows.append({'对象': name, '分组': g, 'N': int(m.sum()), **{f'技能_{sc}': round(1 - b3(P[m], y[m]) / bc, 3) for sc, P in Ps.items()}})
T = pd.DataFrame(rows); T.to_csv(f'{R}/r1_three_class_volmix.csv', index=False); print(T.to_string())
