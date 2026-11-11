"""第二轮独立验证：换标的、换起点、块 bootstrap、宏观阶段。
重点复核第一轮站得住的候选：
  1) extreme40：仅当 P(震荡)<35% 或 >65% 时向气候收缩 40%
  2) recession_clim：增长-通胀象限为「衰退」时改用气候基准
  3) combo：衰退用气候，否则 extreme40
  4) 3M Rapach17 加入产成品存货同比 / PMI 原材料库存标准分
日历效应、保序回归、温度缩放、库存四阶段频率在第一轮已为负或不稳，本轮不再作为采纳对象，只把库存连续因子并入 Rapach 做复核。"""
import pandas as pd, numpy as np, os, warnings, json
warnings.filterwarnings('ignore')
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'

M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
mc_obs = M['mc_regime'].shift(1); clk_obs = M['clock'].shift(1)
ENT = pd.read_csv(f'{D}/nbs_industrial_inventory.csv'); ENT.index = pd.PeriodIndex(ENT['Unnamed: 0'], freq='M')
PMI = pd.read_csv(f'{D}/nbs_pmi_sub.csv'); PMI.index = pd.PeriodIndex(PMI['Unnamed: 0'], freq='M')
for col in ['fg_inv_yoy', 'fg_inv_chg3']:
    M[col] = ENT[col].shift(1)
M['pmi_rm_z36'] = PMI['pmi_rm_z36']

def b3(P, y):
    Y = np.eye(3)[y]; return float(np.mean(np.sum((P - Y) ** 2, 1)))
def skill(P, C, y):
    bc = b3(C, y); return np.nan if bc == 0 else 1 - b3(P, y) / bc
def brier_up(p, y):
    return float(np.mean((p - y) ** 2))
def cbb_pair(e_new, e_old, e_clim, reps=2000, blk=26, seed=2):
    """bootstrap：相对气候的技能，以及相对旧模型的增量技能。"""
    rng = np.random.default_rng(seed); n = len(e_new); sk, dsk = [], []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk)))
        ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        sk.append(1 - e_new[ix].mean() / e_clim[ix].mean())
        dsk.append(e_old[ix].mean() - e_new[ix].mean())  # >0 表示新模型 Brier 更低
    sk, dsk = np.array(sk), np.array(dsk)
    return dict(sk5=round(np.percentile(sk, 5), 4), sk95=round(np.percentile(sk, 95), 4),
                p_sk_pos=round((sk > 0).mean(), 3),
                d5=round(np.percentile(dsk, 5), 4), d95=round(np.percentile(dsk, 95), 4),
                p_better=round((dsk > 0).mean(), 3))

def load(name):
    x = pd.read_csv(f'{D}/{name}.csv', parse_dates=['date']).set_index('date').sort_index()
    return x.loc[:'2026-11-10']
IDX = {'上证综指': load('sh_index_daily_em').loc['2002':], '沪深300': load('hs300_daily_em'),
       '中证500': load('csi500'), '创业板指': load('cyb')}

def apply_rules(P, C, clk):
    ext = P.copy(); rec = P.copy(); combo = P.copy()
    for i in range(len(P)):
        if P[i, 1] < 0.35 or P[i, 1] > 0.65:
            ext[i] = 0.6 * P[i] + 0.4 * C[i]
        if clk[i] == '衰退':
            rec[i] = C[i]
            combo[i] = C[i]
        else:
            combo[i] = ext[i]
    return {'v11': P, 'extreme40': ext, 'recession_clim': rec, 'combo': combo}

def weekly_probs(px, h, band):
    c, lr = px['close'], np.log(px['close']).diff()
    v20 = lr.rolling(20).std() * np.sqrt(252)
    v250 = lr.rolling(250, min_periods=120).std() * np.sqrt(252)
    mix = np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)
    f = pd.DataFrame({'s': mix * np.sqrt(h / 252), 'ret': c.shift(-h) / c - 1, 'vol': mix})
    f['z'] = np.log(1 + f['ret']) / f['s']
    f = f.dropna(subset=['s']).iloc[::5]
    rows = []
    for i in range(len(f)):
        t = f.index[i]
        if i < 80 or pd.isna(f['ret'].iloc[i]): continue
        gap_days = int(h * 1.5) + 2
        cal = f.loc[:t - pd.Timedelta(days=gap_days)].dropna(subset=['z']).iloc[-520:]
        if len(cal) < 80: continue
        s = float(f['s'].iloc[i]); zz = cal['z'].values
        pu = float(np.mean(zz > np.log(1 + band) / s)); pdn = float(np.mean(zz < np.log(1 - band) / s))
        pf = 1 - pu - pdn
        if pf < 0: pu += pf / 2; pdn += pf / 2; pf = 0
        hist = cal['ret'].dropna()
        clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()])
        y3 = 2 if f['ret'].iloc[i] > band else (0 if f['ret'].iloc[i] < -band else 1)
        rows.append({'t': t, 'pv': np.array([pdn, pf, pu]), 'pc': clim, 'y3': y3,
                     'clk': clk_obs.get(t.to_period('M'), np.nan), 'mc': mc_obs.get(t.to_period('M'), np.nan)})
    return pd.DataFrame(rows).set_index('t')

rec, boot, rg = [], [], []
print('cross-index three-class ...')
for nm, px in IDX.items():
    for h, band in [(5, .015), (20, .03)]:
        o = weekly_probs(px, h, band)
        P = np.stack(o['pv']); C = np.stack(o['pc']); y = o['y3'].astype(int).values
        meth = apply_rules(P, C, o['clk'].values)
        Y = np.eye(3)[y]
        e = {k: np.sum((meth[k] - Y) ** 2, 1) for k in meth}
        eC = np.sum((C - Y) ** 2, 1)
        for st in ['2010-01-01', '2016-01-01', '2020-01-01']:
            m = o.index >= st
            if m.sum() < 100: continue
            row = {'标的': nm, 'h': h, '起点': st[:4], 'N': int(m.sum())}
            for k in meth:
                row[f'技能_{k}'] = round(skill(meth[k][m], C[m], y[m]), 4)
            rec.append(row)
        # bootstrap on 2013-start (aligned with v1.1 evaluation) and 2010-start
        for st, tag in [('2013-01-01', '2013'), ('2010-01-01', '2010')]:
            m = o.index >= st
            if m.sum() < 100: continue
            for k in ['extreme40', 'recession_clim', 'combo']:
                stt = cbb_pair(e[k][m], e['v11'][m], eC[m])
                boot.append({'标的': nm, 'h': h, '起点': tag, '方法': k, 'N': int(m.sum()),
                             '技能': round(skill(meth[k][m], C[m], y[m]), 4),
                             '技能_v11': round(skill(meth['v11'][m], C[m], y[m]), 4), **stt})
        # 宏观阶段，2013 起
        m0 = o.index >= '2013-01-01'
        for gcol, keys in [('clk', ['复苏', '过热', '滞胀', '衰退']),
                           ('mc', ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用'])]:
            for g in keys:
                m = m0 & (o[gcol].values == g)
                if m.sum() < 12: continue
                row = {'标的': nm, 'h': h, '阶段': g, 'N': int(m.sum())}
                for k in meth:
                    row[f'技能_{k}'] = round(skill(meth[k][m], C[m], y[m]), 4)
                rg.append(row)

A = pd.DataFrame(rec); Btab = pd.DataFrame(boot); RG = pd.DataFrame(rg)
A.to_csv(f'{R}/r4_calib_cross_index.csv', index=False)
Btab.to_csv(f'{R}/r4_calib_bootstrap.csv', index=False)
RG.to_csv(f'{R}/r4_calib_regime.csv', index=False)
pd.set_option('display.width', 220)
print(A.to_string(index=False))
print('\nbootstrap (P_better = P(新模型 Brier < v11))\n', Btab.to_string(index=False))
print('\nregime (上证)\n', RG[RG['标的'] == '上证综指'].to_string(index=False))

# ---------- 库存因子加入 3M Rapach：换标的、滚动窗口、起点、bootstrap ----------
print('\ninventory + Rapach 3M ...')
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG:
    if col in Mm: Mm[col] = Mm[col].shift(1)
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
hs = IDX['沪深300']['close'].resample('ME').last(); hs.index = hs.index.to_period('M')
csi = IDX['中证500']['close'].resample('ME').last(); csi.index = csi.index.to_period('M')
Mm['hs_fwd3m'] = hs.shift(-3) / hs - 1
Mm['csi_fwd3m'] = csi.shift(-3) / csi - 1
Mm = Mm.loc['2008-01':]
F17 = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3', 'dy_spread_pct']

def rapach(df, facs, y, gap=3, k=10, window=None, start=pd.Period('2014-01', 'M'), min_train=60):
    recs = []
    for i, t in enumerate(df.index):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[y])
        if window: tr = tr.iloc[-window:]
        if len(tr) < min_train or pd.isna(df.at[t, y]): continue
        up = (tr[y] > 0).astype(int); base = up.mean(); ps = []
        for f in facs:
            if f not in df.columns or pd.isna(df.at[t, f]): continue
            x = tr[f]; m = x.notna()
            if m.sum() < min_train // 2: continue
            qq = x[m].quantile([1 / 3, 2 / 3]).values; v = df.at[t, f]
            sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & m
            ps.append((up[sel].sum() + k * base) / (sel.sum() + k))
        if not ps: continue
        recs.append({'t': t, 'p': float(np.mean(ps)), 'base': float(base), 'y': df.at[t, y], 'clk': clk_obs.get(t, np.nan)})
    return pd.DataFrame(recs).set_index('t')

def dir_boot(p_new, p_old, base, y, reps=2000, blk=12, seed=3):
    e_new = (p_new - y) ** 2; e_old = (p_old - y) ** 2; e0 = (base - y) ** 2
    return cbb_pair(e_new, e_old, e0, reps=reps, blk=blk, seed=seed)

inv_rows, inv_boot, inv_rg = [], [], []
specs = [
    ('上证', 'fwd3m', F17, 'R17'),
    ('上证', 'fwd3m', F17 + ['fg_inv_yoy'], 'R17+fg'),
    ('上证', 'fwd3m', F17 + ['pmi_rm_z36'], 'R17+rmz'),
    ('上证', 'fwd3m', F17 + ['fg_inv_yoy', 'pmi_rm_z36'], 'R17+fg+rmz'),
    ('沪深300', 'hs_fwd3m', F17, 'R17'),
    ('沪深300', 'hs_fwd3m', F17 + ['fg_inv_yoy'], 'R17+fg'),
    ('沪深300', 'hs_fwd3m', F17 + ['fg_inv_yoy', 'pmi_rm_z36'], 'R17+fg+rmz'),
    ('中证500', 'csi_fwd3m', F17, 'R17'),
    ('中证500', 'csi_fwd3m', F17 + ['fg_inv_yoy'], 'R17+fg'),
]
# 先算上证 R17 作为对照
cache = {}
for idxn, y, facs, lab in specs:
    for window, wlab in [(None, '扩展'), (96, '滚动96')]:
        for start, slab in [(pd.Period('2014-01', 'M'), '2014'), (pd.Period('2017-01', 'M'), '2017')]:
            key = (idxn, y, tuple(facs), window, str(start))
            r = rapach(Mm, facs, y, window=window, start=start)
            cache[key] = r
            yb = (r['y'] > 0).astype(int).values
            sk = 1 - brier_up(r['p'], yb) / brier_up(r['base'], yb)
            row = {'标的': idxn, '模型': lab, '窗口': wlab, '起点': slab, 'N': len(r), '技能': round(sk, 4)}
            for sub, m in [('2014-19', r.index.year < 2020), ('2020-26', r.index.year >= 2020)]:
                if m.sum() < 12: continue
                row[f'{sub}'] = round(1 - brier_up(r['p'].values[m], yb[m]) / brier_up(r['base'].values[m], yb[m]), 4)
            inv_rows.append(row)

# bootstrap 增量：同一 y/窗口/起点下，新模型 vs R17
pairs = [
    ('上证', 'fwd3m', 'R17+fg', F17 + ['fg_inv_yoy']),
    ('上证', 'fwd3m', 'R17+fg+rmz', F17 + ['fg_inv_yoy', 'pmi_rm_z36']),
    ('沪深300', 'hs_fwd3m', 'R17+fg', F17 + ['fg_inv_yoy']),
    ('中证500', 'csi_fwd3m', 'R17+fg', F17 + ['fg_inv_yoy']),
]
for idxn, y, lab, facs in pairs:
    for window, wlab in [(None, '扩展'), (96, '滚动96')]:
        r0 = cache[(idxn, y, tuple(F17), window, '2014-01')]
        r1 = cache[(idxn, y, tuple(facs), window, '2014-01')]
        common = r0.index.intersection(r1.index)
        yb = (r1.loc[common, 'y'] > 0).astype(int).values
        stt = dir_boot(r1.loc[common, 'p'].values, r0.loc[common, 'p'].values, r1.loc[common, 'base'].values, yb)
        inv_boot.append({'标的': idxn, '模型': lab, '窗口': wlab, 'N': len(common),
                         '技能': round(1 - brier_up(r1.loc[common, 'p'], yb) / brier_up(r1.loc[common, 'base'], yb), 4),
                         '技能_R17': round(1 - brier_up(r0.loc[common, 'p'], yb) / brier_up(r0.loc[common, 'base'], yb), 4), **stt})
        # 分阶段增量
        for g in ['复苏', '过热', '滞胀', '衰退']:
            m = r1.loc[common, 'clk'].values == g
            if m.sum() < 10: continue
            inv_rg.append({'标的': idxn, '模型': lab, '窗口': wlab, '阶段': g, 'N': int(m.sum()),
                           '技能': round(1 - brier_up(r1.loc[common, 'p'].values[m], yb[m]) / brier_up(r1.loc[common, 'base'].values[m], yb[m]), 4),
                           '技能_R17': round(1 - brier_up(r0.loc[common, 'p'].values[m], yb[m]) / brier_up(r0.loc[common, 'base'].values[m], yb[m]), 4)})

Inv = pd.DataFrame(inv_rows); IB = pd.DataFrame(inv_boot); IR = pd.DataFrame(inv_rg)
Inv.to_csv(f'{R}/r4_inventory_rapach.csv', index=False)
IB.to_csv(f'{R}/r4_inventory_bootstrap.csv', index=False)
IR.to_csv(f'{R}/r4_inventory_regime.csv', index=False)
print(Inv.to_string(index=False))
print('\ninventory bootstrap vs R17\n', IB.to_string(index=False))
print('\ninventory regime\n', IR.to_string(index=False))
print('DONE round2')
