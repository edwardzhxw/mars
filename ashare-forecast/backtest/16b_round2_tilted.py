"""第二轮补充：用与 v1.1 发布版相同的「混合波动率 + 方向收缩 50% 平移」概率，
对上证综指做块 bootstrap，避免第二轮主脚本用无平移波动率条件而低估/高估改动。"""
import pandas as pd, numpy as np, os, warnings
warnings.filterwarnings('ignore')
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':'2026-11-10']
c = sh['close']; lr = np.log(c).diff()
mix = np.sqrt(.5 * (lr.rolling(20).std() * np.sqrt(252)) ** 2 + .5 * (lr.rolling(250, min_periods=120).std() * np.sqrt(252)) ** 2)
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
clk_obs = M['clock'].shift(1); mc_obs = M['mc_regime'].shift(1)
r5 = pd.read_csv(f'{R}/r1_daily5_oos.csv', parse_dates=['t']).set_index('t')
r20 = pd.read_csv(f'{R}/v1_daily_oos.csv', parse_dates=['t']).set_index('t')

def b3row(P, y):
    Y = np.eye(3)[y]; return np.sum((P - Y) ** 2, 1)
def skill(P, C, y):
    return 1 - b3row(P, y).mean() / b3row(C, y).mean()
def cbb(e_new, e_old, eC, reps=2000, blk=26, seed=4):
    rng = np.random.default_rng(seed); n = len(e_new); sk, dsk = [], []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk)))
        ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        sk.append(1 - e_new[ix].mean() / eC[ix].mean())
        dsk.append(e_old[ix].mean() - e_new[ix].mean())
    sk, dsk = np.array(sk), np.array(dsk)
    return dict(sk5=round(np.percentile(sk, 5), 4), sk95=round(np.percentile(sk, 95), 4),
                p_sk_pos=round(float((sk > 0).mean()), 3),
                p_better=round(float((dsk > 0).mean()), 3),
                dmean=round(float(dsk.mean()), 5))

def build(r, h, band, dir_shrink):
    f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's': mix * np.sqrt(h / 252)})
    f['z'] = np.log(1 + f['ret']) / f['s']; f = f.loc['2005':].iloc[::5]
    P, C, y, clk, mc, tlist = [], [], [], [], [], []
    for t, rec in r.iterrows():
        if pd.isna(rec['y']): continue
        p_dir = dir_shrink * rec['p_up'] + (1 - dir_shrink) * rec['base']
        p_tilt = .5 * p_dir + .5 * rec['base']
        cal = f.loc[:t - pd.Timedelta(days=int(h * 1.5) + 2)].dropna().iloc[-520:]
        s = float(mix.loc[:t].iloc[-1]) * np.sqrt(h / 252); zz = cal['z'].values
        d = -np.quantile(zz, 1 - p_tilt)
        pu = float(np.mean(zz + d > np.log(1 + band) / s)); pdn = float(np.mean(zz + d < np.log(1 - band) / s))
        pf = 1 - pu - pdn
        if pf < 0: pu += pf / 2; pdn += pf / 2; pf = 0
        hist = cal['ret'].dropna()
        clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()])
        P.append(np.array([pdn, pf, pu])); C.append(clim)
        y.append(2 if rec['y'] > band else (0 if rec['y'] < -band else 1))
        per = t.to_period('M'); clk.append(clk_obs.get(per, np.nan)); mc.append(mc_obs.get(per, np.nan)); tlist.append(t)
    return np.stack(P), np.stack(C), np.array(y), np.array(clk), np.array(mc), pd.DatetimeIndex(tlist)

def rules(P, C, clk):
    ext, recs, combo, clk40 = P.copy(), P.copy(), P.copy(), P.copy()
    for i in range(len(P)):
        if P[i, 1] < 0.35 or P[i, 1] > 0.65:
            ext[i] = 0.6 * P[i] + 0.4 * C[i]
        if clk[i] == '衰退':
            recs[i] = C[i]; combo[i] = C[i]
            # 衰退用气候，非衰退 extreme —— already
        else:
            combo[i] = ext[i]
    return {'v11': P, 'extreme40': ext, 'recession_clim': recs, 'combo': combo}

rows = []
for name, r, h, band, shk in [('1W', r5, 5, .015, .3), ('1M', r20, 20, .03, 1.0)]:
    P, C, y, clk, mc, idx = build(r, h, band, shk)
    meth = rules(P, C, clk)
    eC = b3row(C, y); ev = b3row(meth['v11'], y)
    for sub, m in [('全', np.ones(len(y), bool)), ('2013-19', idx.year < 2020), ('2020-26', idx.year >= 2020)]:
        for k, Pk in meth.items():
            if k == 'v11' and sub != '全':
                pass
            rows.append({'对象': name, '分组': sub, '方法': k, 'N': int(m.sum()),
                         '技能': round(skill(Pk[m], C[m], y[m]), 4)})
    for k, Pk in meth.items():
        if k == 'v11': continue
        st = cbb(b3row(Pk, y), ev, eC)
        rows.append({'对象': name, '分组': 'bootstrap相对v11', '方法': k, 'N': len(y), '技能': round(skill(Pk, C, y), 4), **st})
    for g in ['复苏', '过热', '滞胀', '衰退']:
        m = clk == g
        for k, Pk in meth.items():
            rows.append({'对象': name, '分组': g, '方法': k, 'N': int(m.sum()), '技能': round(skill(Pk[m], C[m], y[m]), 4)})
    for g in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']:
        m = mc == g
        if m.sum() < 12: continue
        for k, Pk in meth.items():
            rows.append({'对象': name, '分组': g, '方法': k, 'N': int(m.sum()), '技能': round(skill(Pk[m], C[m], y[m]), 4)})

T = pd.DataFrame(rows)
T.to_csv(f'{R}/r4_tilted_sh_bootstrap.csv', index=False)
pd.set_option('display.width', 200)
print(T.to_string(index=False))
