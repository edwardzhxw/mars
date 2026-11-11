"""v1.3 第三轮：独立覆核角度，专门用来推翻脆弱结论。

与第二轮（换标的 / 起点 / 滚动窗 / 块=12 bootstrap）不同，本轮用：
  1) 非重叠季度起点（只保留 1/4/7/10 月），消除 3 个月收益的重叠样本
  2) 逐年剔除（jackknife year）：技能是否集中在某一年
  3) 块长 3 / 6 / 24 个月的 bootstrap（第二轮固定 12）
  4) 逐个剔除因子后重跑 R17 与 csr2，看增量是否被单个因子驱动
  5) CSR 概率的另一种转换（逻辑斯蒂），检查“复苏变差”是否来自残差转概率的实现细节

对象：上证为主，非重叠与逐年剔除同时报告沪深300、中证500。
"""
import pandas as pd, numpy as np, os, warnings
from itertools import combinations
warnings.filterwarnings('ignore')

B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
# 复用第二轮已保存的上证明细，并重算跨指数扩展窗 2014（与 19 相同函数的精简版）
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

def cbb_pair(e_new, e_old, e_clim, reps=2000, blk=12, seed=7):
    rng = np.random.default_rng(seed); n = len(e_new); sk, dsk = [], []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk)))
        ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        sk.append(1 - e_new[ix].mean() / e_clim[ix].mean())
        dsk.append(e_old[ix].mean() - e_new[ix].mean())
    sk, dsk = np.array(sk), np.array(dsk)
    return dict(sk5=round(float(np.percentile(sk, 5)), 4), sk95=round(float(np.percentile(sk, 95)), 4),
                p_sk_pos=round(float((sk > 0).mean()), 3),
                d5=round(float(np.percentile(dsk, 5)), 4), d95=round(float(np.percentile(dsk, 95)), 4),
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
        ps.append((up[sel].sum() + k * base) / (sel.sum() + k)); ok.append(f)
    return np.array(ps), ok, base

def csr_mu(tr, facs, now, ycol, k=2):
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
    return float(np.mean(preds))

def to_p_resid(tr, ycol, mu):
    ytr = tr[ycol].dropna()
    return float(np.clip(np.mean((ytr - ytr.mean() + mu) > 0), 0.05, 0.95))

def to_p_logit(tr, ycol, mu):
    sd = float(tr[ycol].std())
    if not np.isfinite(sd) or sd < 1e-8:
        return np.nan
    # 逻辑斯蒂：μ/σ 映射到 (0,1)
    return float(1 / (1 + np.exp(-mu / sd)))

def run(df, ycol, facs=None, start=pd.Period('2014-01', 'M'), gap=3, min_train=60):
    facs = facs or F17
    recs = []
    for i, t in enumerate(df.index):
        if t < start:
            continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[ycol])
        if len(tr) < min_train or pd.isna(df.at[t, ycol]):
            continue
        now = df.loc[t]
        ps, ok, base = tertile_ps(tr, facs, now, ycol)
        if len(ps) < 8:
            continue
        p_r17 = float(ps.mean())
        srt = np.sort(ps)
        p_trim = float(srt[2:-2].mean()) if len(ps) >= 8 else p_r17
        mu = csr_mu(tr, ok, now, ycol, k=2)
        if np.isfinite(mu):
            p_csr = to_p_resid(tr, ycol, mu)
            p_csr_logit = to_p_logit(tr, ycol, mu)
        else:
            p_csr = p_r17; p_csr_logit = p_r17
        recs.append({'t': t, 'y': float(df.at[t, ycol]), 'base': base,
                     'clk': clk_obs.get(t, np.nan),
                     'R17': p_r17, 'trim2': p_trim, 'csr2': p_csr, 'csr2_logit': p_csr_logit})
    return pd.DataFrame(recs).set_index('t')

# 读第二轮上证明细作对照（N 可能差 1，本轮重算保证一致）
print('=== recompute expanding 2014 ===')
cache = {}
for idxn in ['上证', '沪深300', '中证500']:
    cache[idxn] = run(Mm, f'{idxn}_fwd3m')
    print(idxn, 'N', len(cache[idxn]))

MODELS = ['R17', 'trim2', 'csr2', 'csr2_logit']

# 1) 非重叠季度
print('\n=== non-overlapping quarters (month in 1,4,7,10) ===')
qrows = []
for idxn, r in cache.items():
    m = np.array([t.month in (1, 4, 7, 10) for t in r.index])
    yb = (r['y'] > 0).astype(int).values
    b0 = brier(r['base'].values[m], yb[m])
    row = {'标的': idxn, '设计': '非重叠季度', 'N': int(m.sum())}
    for mod in MODELS:
        row[f'技能_{mod}'] = round(1 - brier(r[mod].values[m], yb[m]) / b0, 4)
    # 也按 2/5/8/11 和 3/6/9/12 两个错开起点，避免只盯一个日历
    for tag, months in [('错开2/5/8/11', (2, 5, 8, 11)), ('错开3/6/9/12', (3, 6, 9, 12))]:
        m2 = np.array([t.month in months for t in r.index])
        b02 = brier(r['base'].values[m2], yb[m2])
        for mod in MODELS:
            row[f'{tag}_{mod}'] = round(1 - brier(r[mod].values[m2], yb[m2]) / b02, 4)
        row[f'N_{tag}'] = int(m2.sum())
    qrows.append(row)
    print(idxn, row)

Q = pd.DataFrame(qrows)
Q.to_csv(f'{R}/r7_nonoverlap.csv', index=False)

# 2) 逐年剔除
print('\n=== leave-one-year-out ===')
yrows = []
for idxn, r in cache.items():
    yb = (r['y'] > 0).astype(int).values
    years = sorted(set(t.year for t in r.index))
    for yr in years:
        m = np.array([t.year != yr for t in r.index])
        if m.sum() < 60:
            continue
        b0 = brier(r['base'].values[m], yb[m])
        row = {'标的': idxn, '剔除年': yr, 'N': int(m.sum())}
        for mod in MODELS:
            row[f'技能_{mod}'] = round(1 - brier(r[mod].values[m], yb[m]) / b0, 4)
        # 被剔除年自身技能
        m2 = np.array([t.year == yr for t in r.index])
        if m2.sum() >= 6:
            b02 = brier(r['base'].values[m2], yb[m2])
            for mod in MODELS:
                row[f'该年_{mod}'] = round(1 - brier(r[mod].values[m2], yb[m2]) / b02, 4) if b02 > 0 else np.nan
            row['该年N'] = int(m2.sum())
        yrows.append(row)
Y = pd.DataFrame(yrows)
Y.to_csv(f'{R}/r7_leave_year.csv', index=False)
print(Y[Y['标的'] == '上证'].to_string(index=False))

# 3) 不同块长 bootstrap（上证）
print('\n=== block-size bootstrap 上证 ===')
r = cache['上证']
yb = (r['y'] > 0).astype(int).values
e0 = (r['base'] - yb) ** 2
eR = (r['R17'] - yb) ** 2
brows = []
for blk in [3, 6, 12, 24]:
    for mod in ['trim2', 'csr2', 'csr2_logit']:
        eN = (r[mod] - yb) ** 2
        st = cbb_pair(eN.values, eR.values, e0.values, blk=blk, seed=10 + blk)
        brows.append({'块长': blk, '方法': mod, 'N': len(r),
                      '技能': round(1 - eN.mean() / e0.mean(), 4),
                      '技能_R17': round(1 - eR.mean() / e0.mean(), 4), **st})
BT = pd.DataFrame(brows)
BT.to_csv(f'{R}/r7_bootstrap_blocks.csv', index=False)
print(BT.to_string(index=False))

# 4) 逐个剔除因子（上证，只比 R17 vs csr2）
print('\n=== leave-one-factor-out 上证 ===')
frows = []
r_all = cache['上证']
yb_all = (r_all['y'] > 0).astype(int).values
b0_all = brier(r_all['base'], yb_all)
frows.append({'剔除因子': '(无)', 'N': len(r_all),
              '技能_R17': round(1 - brier(r_all['R17'], yb_all) / b0_all, 4),
              '技能_csr2': round(1 - brier(r_all['csr2'], yb_all) / b0_all, 4),
              '技能_trim2': round(1 - brier(r_all['trim2'], yb_all) / b0_all, 4)})
for drop in F17:
    facs = [f for f in F17 if f != drop]
    rr = run(Mm, '上证_fwd3m', facs=facs)
    # 对齐日期
    common = r_all.index.intersection(rr.index)
    yb = (rr.loc[common, 'y'] > 0).astype(int).values
    b0 = brier(rr.loc[common, 'base'], yb)
    frows.append({'剔除因子': drop, 'N': len(common),
                  '技能_R17': round(1 - brier(rr.loc[common, 'R17'], yb) / b0, 4),
                  '技能_csr2': round(1 - brier(rr.loc[common, 'csr2'], yb) / b0, 4),
                  '技能_trim2': round(1 - brier(rr.loc[common, 'trim2'], yb) / b0, 4)})
    print('drop', drop, frows[-1])
Ftab = pd.DataFrame(frows)
Ftab.to_csv(f'{R}/r7_leave_factor.csv', index=False)

# 5) csr2_logit 的宏观阶段（上证）
print('\n=== csr2_logit regimes 上证 ===')
r = cache['上证']
yb = (r['y'] > 0).astype(int).values
rg = []
for g in ['复苏', '过热', '滞胀', '衰退']:
    m = r['clk'].values == g
    if m.sum() < 10:
        continue
    b0 = brier(r['base'].values[m], yb[m])
    rg.append({'阶段': g, 'N': int(m.sum()),
               **{f'技能_{mod}': round(1 - brier(r[mod].values[m], yb[m]) / b0, 4) for mod in MODELS}})
RG = pd.DataFrame(rg)
RG.to_csv(f'{R}/r7_logit_regime.csv', index=False)
print(RG.to_string(index=False))
print('\nnonoverlap table\n', Q.to_string(index=False))
