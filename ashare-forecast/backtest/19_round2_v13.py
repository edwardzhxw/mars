"""v1.3 第二轮：换标的、换起点、滚动窗口、块 bootstrap、宏观阶段。
复核第一轮站得住的候选：trim2、csr2，以及 csr2 向 R17 收缩 50%（缓解近期概率偏高）。
对照：median（第一轮 2014–19 已变差）、ols1（经典 Rapach 单因子回归等权，作为 CSR 家族对照）。
区间方法第一轮无实质改进，本轮不再作为采纳对象。
"""
import pandas as pd, numpy as np, os, warnings
from itertools import combinations
warnings.filterwarnings('ignore')

B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
clk_obs = M['clock'].shift(1); mc_obs = M['mc_regime'].shift(1)
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')

def load(name):
    x = pd.read_csv(f'{D}/{name}.csv', parse_dates=['date']).set_index('date').sort_index()
    return x.loc[:'2026-11-10']

IDX_PX = {
    '上证': load('sh_index_daily_em').loc['2002':]['close'],
    '沪深300': load('hs300_daily_em')['close'],
    '中证500': load('csi500')['close'],
}

Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG:
    if col in Mm:
        Mm[col] = Mm[col].shift(1)
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
for nm, px in IDX_PX.items():
    s = px.resample('ME').last(); s.index = s.index.to_period('M')
    Mm[f'{nm}_fwd3m'] = s.shift(-3) / s - 1
Mm = Mm.loc['2008-01':]
F17 = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3', 'dy_spread_pct']

def brier(p, y):
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))

def cbb_pair(e_new, e_old, e_clim, reps=2000, blk=12, seed=5):
    rng = np.random.default_rng(seed); n = len(e_new); sk, dsk = [], []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk)))
        ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        sk.append(1 - e_new[ix].mean() / e_clim[ix].mean())
        dsk.append(e_old[ix].mean() - e_new[ix].mean())
    sk, dsk = np.array(sk), np.array(dsk)
    return dict(sk5=round(float(np.percentile(sk, 5)), 4),
                sk95=round(float(np.percentile(sk, 95)), 4),
                p_sk_pos=round(float((sk > 0).mean()), 3),
                d5=round(float(np.percentile(dsk, 5)), 4),
                d95=round(float(np.percentile(dsk, 95)), 4),
                p_better=round(float((dsk > 0).mean()), 3))

def tertile_ps(tr, facs, now, ycol, k=10, min_train=30):
    base = float((tr[ycol] > 0).mean())
    ps, ok = [], []
    for f in facs:
        if f not in tr.columns or pd.isna(now[f]):
            continue
        x = tr[f]; m = x.notna() & tr[ycol].notna()
        if m.sum() < min_train:
            continue
        up = (tr.loc[m, ycol] > 0).astype(int)
        qq = x[m].quantile([1 / 3, 2 / 3]).values
        v = now[f]
        sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & m
        ps.append((up[sel].sum() + k * base) / (sel.sum() + k))
        ok.append(f)
    return np.array(ps), ok, base

def ols1_p(tr, facs, now, ycol):
    y = tr[ycol].values.astype(float)
    mus = []
    for f in facs:
        x = tr[f].astype(float)
        m = x.notna().values & np.isfinite(y)
        if m.sum() < 40 or pd.isna(now[f]):
            continue
        xv = x.values[m]; yv = y[m]
        A = np.column_stack([np.ones(len(xv)), xv])
        try:
            coef, *_ = np.linalg.lstsq(A, yv, rcond=None)
        except np.linalg.LinAlgError:
            continue
        mus.append(float(coef[0] + coef[1] * now[f]))
    if len(mus) < 5:
        return np.nan
    mu = float(np.mean(mus))
    ytr = tr[ycol].dropna()
    return float(np.clip(np.mean((ytr - ytr.mean() + mu) > 0), 0.05, 0.95))

def csr_p(tr, facs, now, ycol, k=2):
    y = tr[ycol].values.astype(float)
    preds = []
    for subset in combinations(facs, k):
        X = tr[list(subset)].astype(float)
        m = X.notna().all(axis=1).values & np.isfinite(y)
        if m.sum() < 40:
            continue
        xv = X.values[m]; yv = y[m]
        A = np.column_stack([np.ones(len(xv)), xv])
        try:
            coef, *_ = np.linalg.lstsq(A, yv, rcond=None)
        except np.linalg.LinAlgError:
            continue
        vs = [now[f] for f in subset]
        if any(pd.isna(v) for v in vs):
            continue
        preds.append(float(coef[0] + np.dot(coef[1:], vs)))
    if len(preds) < 8:
        return np.nan
    mu = float(np.mean(preds))
    ytr = tr[ycol].dropna()
    return float(np.clip(np.mean((ytr - ytr.mean() + mu) > 0), 0.05, 0.95))

def run_combo(df, ycol, window=None, start=pd.Period('2014-01', 'M'), gap=3, min_train=60):
    recs = []
    for i, t in enumerate(df.index):
        if t < start:
            continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[ycol])
        if window:
            tr = tr.iloc[-window:]
        if len(tr) < min_train or pd.isna(df.at[t, ycol]):
            continue
        now = df.loc[t]
        ps, ok, base = tertile_ps(tr, F17, now, ycol)
        if len(ps) < 8:
            continue
        p_r17 = float(ps.mean())
        p_med = float(np.median(ps))
        srt = np.sort(ps)
        p_trim = float(srt[2:-2].mean()) if len(ps) >= 8 else p_r17
        p_ols = ols1_p(tr, ok, now, ycol)
        p_csr = csr_p(tr, ok, now, ycol, k=2)
        if not np.isfinite(p_ols):
            p_ols = p_r17
        if not np.isfinite(p_csr):
            p_csr = p_r17
        p_blend = 0.5 * p_csr + 0.5 * p_r17
        recs.append({'t': t, 'y': float(df.at[t, ycol]), 'base': base,
                     'clk': clk_obs.get(t, np.nan), 'mc': mc_obs.get(t, np.nan),
                     'R17': p_r17, 'median': p_med, 'trim2': p_trim,
                     'ols1': p_ols, 'csr2': p_csr, 'csr2_blend': p_blend})
    return pd.DataFrame(recs).set_index('t')

MODELS = ['R17', 'median', 'trim2', 'ols1', 'csr2', 'csr2_blend']
cache = {}
skill_rows, boot_rows, rg_rows = [], [], []

print('=== Round2 cross-index / window / start ===')
for idxn in ['上证', '沪深300', '中证500']:
    ycol = f'{idxn}_fwd3m'
    for window, wlab in [(None, '扩展'), (96, '滚动96')]:
        for start, slab in [(pd.Period('2014-01', 'M'), '2014'), (pd.Period('2017-01', 'M'), '2017')]:
            key = (idxn, wlab, slab)
            r = run_combo(Mm, ycol, window=window, start=start)
            cache[key] = r
            yb = (r['y'] > 0).astype(int).values
            b0 = brier(r['base'], yb)
            row = {'标的': idxn, '窗口': wlab, '起点': slab, 'N': len(r)}
            for mod in MODELS:
                row[f'技能_{mod}'] = round(1 - brier(r[mod], yb) / b0, 4)
            for sub, m in [('2014-19', np.array([i.year < 2020 for i in r.index])),
                           ('2020-26', np.array([i.year >= 2020 for i in r.index]))]:
                if m.sum() < 12:
                    continue
                b0s = brier(r['base'].values[m], yb[m])
                for mod in MODELS:
                    row[f'{sub}_{mod}'] = round(1 - brier(r[mod].values[m], yb[m]) / b0s, 4)
            skill_rows.append(row)
            print(idxn, wlab, slab, 'N', len(r),
                  {mod: row[f'技能_{mod}'] for mod in MODELS})

# bootstrap vs R17 on expanding 2014 for each index; also rolling 96
print('\n=== bootstrap vs R17 ===')
for idxn in ['上证', '沪深300', '中证500']:
    for wlab in ['扩展', '滚动96']:
        r = cache[(idxn, wlab, '2014')]
        yb = (r['y'] > 0).astype(int).values
        e0 = (r['base'] - yb) ** 2
        eR = (r['R17'] - yb) ** 2
        for mod in ['median', 'trim2', 'ols1', 'csr2', 'csr2_blend']:
            eN = (r[mod] - yb) ** 2
            st = cbb_pair(eN.values, eR.values, e0.values)
            boot_rows.append({'标的': idxn, '窗口': wlab, '方法': mod, 'N': len(r),
                              '技能': round(1 - eN.mean() / e0.mean(), 4),
                              '技能_R17': round(1 - eR.mean() / e0.mean(), 4), **st})

# regime on expanding 2014
print('\n=== regimes ===')
for idxn in ['上证', '沪深300', '中证500']:
    r = cache[(idxn, '扩展', '2014')]
    yb = (r['y'] > 0).astype(int).values
    for gcol, keys in [('clk', ['复苏', '过热', '滞胀', '衰退']),
                       ('mc', ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用'])]:
        for g in keys:
            m = r[gcol].values == g
            if m.sum() < 10:
                continue
            b0 = brier(r['base'].values[m], yb[m])
            row = {'标的': idxn, '阶段': g, 'N': int(m.sum())}
            for mod in MODELS:
                row[f'技能_{mod}'] = round(1 - brier(r[mod].values[m], yb[m]) / b0, 4) if b0 > 0 else np.nan
            rg_rows.append(row)

SK = pd.DataFrame(skill_rows); BT = pd.DataFrame(boot_rows); RG = pd.DataFrame(rg_rows)
SK.to_csv(f'{R}/r6_combo_cross.csv', index=False)
BT.to_csv(f'{R}/r6_combo_bootstrap.csv', index=False)
RG.to_csv(f'{R}/r6_combo_regime.csv', index=False)
# 保存上证扩展 2014 明细供第三轮
cache[('上证', '扩展', '2014')].to_csv(f'{R}/r6_combo_sh_expand2014.csv')
pd.set_option('display.width', 240)
print('\nSKILL\n', SK.to_string(index=False))
print('\nBOOTSTRAP P(better than R17)\n', BT.to_string(index=False))
print('\nREGIME\n', RG.to_string(index=False))
