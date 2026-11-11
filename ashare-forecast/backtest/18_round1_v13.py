"""v1.3 第一轮：新方法样本外回测（检索完成后）。

区间（上证，1 周/1 月）：
  - cp_sym：现行分裂保形（|z| 分位，σ20，N=520）
  - asymm：左右尾分别校准（ASACI / 非对称保形）
  - nexcp_099 / nexcp_0995：对 |z| 做近端加权分位（NexCP）
  - asymm_nexcp_0995：非对称 + 轻度近端加权

3 个月方向（Rapach 17 因子上的组合改写，不改因子池除非另注）：
  - R17：等权（现行）
  - median / trim2：中位数、切尾均值
  - vote / vote_shrink：投票（p>0.5 的因子占比；再向基准收缩 50%）
  - R17+ci：加入 credit_imp 水平（面板已有、现行 17 因子只用了 chg3）
  - state_credit / state_reces / state_mom：可观测两状态三分位（Mathematics 2025 思路，状态可观测、非 HMM）
  - pca1：17 因子第一主成分的三分位概率
  - csr2：完全子集回归 k=2，点预测再转 P(涨)
  - beta_r17：对 R17 概率做扩展窗 Beta 变换校准（BLP/Ranjan-Gneiting）
"""
import pandas as pd, numpy as np, os, warnings, json
from itertools import combinations
from scipy.optimize import minimize
from scipy.special import betainc
warnings.filterwarnings('ignore')

B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':'2026-11-10']
c, hi, lo = sh['close'], sh['high'], sh['low']
lr = np.log(c).diff()
v20 = lr.rolling(20).std() * np.sqrt(252)
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
clk_obs = M['clock'].shift(1); mc_obs = M['mc_regime'].shift(1)

def conf_q(arr, level, w=None):
    """经验分位；level 为覆盖目标（如 0.8）。无权重时与 v1.1 相同：ceil((n+1)*level)/n。"""
    arr = np.asarray(arr, float); arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n < 20:
        return np.nan
    if w is None:
        p = min(1.0, np.ceil((n + 1) * level) / n)
        return float(np.quantile(arr, p))
    w = np.asarray(w, float)[-n:]
    order = np.argsort(arr)
    s, ww = arr[order], w[order]
    cw = np.cumsum(ww)
    total = cw[-1] + 1.0  # 测试点质量 1（NexCP）
    target = level * total
    idx = int(np.searchsorted(cw, target, side='left'))
    if idx >= n:
        return float(s[-1])
    return float(s[idx])

def winkler(y, L, U, alpha):
    w = U - L
    over = np.maximum(y - U, 0)
    under = np.maximum(L - y, 0)
    return w + (2 / alpha) * (over + under)

def frame(h):
    s = v20 * np.sqrt(h / 252)
    f = pd.DataFrame({
        's': s,
        'end': np.log(c.shift(-h) / c),
        'up': np.log(hi.rolling(h).max().shift(-h) / c),
        'dn': -np.log(lo.rolling(h).min().shift(-h) / c),
    })
    w = f.loc['2005':].iloc[::5].copy()
    p = w.index.to_period('M')
    w['clk'] = clk_obs.reindex(p).values
    w['mc'] = mc_obs.reindex(p).values
    return w

METHODS = ['cp_sym', 'asymm', 'nexcp_099', 'nexcp_0995', 'asymm_nexcp_0995']

def evaluate_intervals(h, N=520, start='2013-01-01', alpha_end=0.2, alpha_path=0.1):
    w = frame(h)
    gap = max(1, h // 5)
    rows = []
    idx = list(w.index)
    for i, t in enumerate(idx):
        if t < pd.Timestamp(start) or i - gap < 300:
            continue
        if pd.isna(w.at[t, 'end']) or pd.isna(w.at[t, 's']) or w.at[t, 's'] <= 0:
            continue
        cal = w.iloc[max(0, i - gap - N): i - gap]
        ze = (cal['end'] / cal['s']).replace([np.inf, -np.inf], np.nan).dropna()
        if len(ze) < 80:
            continue
        z_abs = ze.abs().values
        z_hi = ze.values
        z_lo = (-ze).values
        upz = (cal['up'] / cal['s']).replace([np.inf, -np.inf], np.nan).dropna().values
        dnz = (cal['dn'] / cal['s']).replace([np.inf, -np.inf], np.nan).dropna().values
        pathz = np.maximum(cal['up'] / cal['s'], cal['dn'] / cal['s']).replace([np.inf, -np.inf], np.nan).dropna().values
        n = len(z_abs)
        w099 = 0.99 ** np.arange(n - 1, -1, -1)
        w0995 = 0.995 ** np.arange(n - 1, -1, -1)
        nlo, nhi = len(z_lo), len(z_hi)
        # path weights aligned to available length
        wp = 0.995 ** np.arange(len(pathz) - 1, -1, -1)
        wu = 0.995 ** np.arange(len(upz) - 1, -1, -1)
        wd = 0.995 ** np.arange(len(dnz) - 1, -1, -1)
        q = {
            'cp_sym': dict(
                e_lo=conf_q(z_abs, 1 - alpha_end), e_hi=conf_q(z_abs, 1 - alpha_end),
                p_lo=conf_q(pathz, 1 - alpha_path), p_hi=conf_q(pathz, 1 - alpha_path)),
            'asymm': dict(
                e_lo=conf_q(z_lo, 1 - alpha_end / 2), e_hi=conf_q(z_hi, 1 - alpha_end / 2),
                p_lo=conf_q(dnz, 1 - alpha_path / 2), p_hi=conf_q(upz, 1 - alpha_path / 2)),
            'nexcp_099': dict(
                e_lo=conf_q(z_abs, 1 - alpha_end, w099), e_hi=conf_q(z_abs, 1 - alpha_end, w099),
                p_lo=conf_q(pathz, 1 - alpha_path, 0.99 ** np.arange(len(pathz) - 1, -1, -1)),
                p_hi=conf_q(pathz, 1 - alpha_path, 0.99 ** np.arange(len(pathz) - 1, -1, -1))),
            'nexcp_0995': dict(
                e_lo=conf_q(z_abs, 1 - alpha_end, w0995), e_hi=conf_q(z_abs, 1 - alpha_end, w0995),
                p_lo=conf_q(pathz, 1 - alpha_path, wp), p_hi=conf_q(pathz, 1 - alpha_path, wp)),
            'asymm_nexcp_0995': dict(
                e_lo=conf_q(z_lo, 1 - alpha_end / 2, 0.995 ** np.arange(nlo - 1, -1, -1)),
                e_hi=conf_q(z_hi, 1 - alpha_end / 2, 0.995 ** np.arange(nhi - 1, -1, -1)),
                p_lo=conf_q(dnz, 1 - alpha_path / 2, wd),
                p_hi=conf_q(upz, 1 - alpha_path / 2, wu)),
        }
        s = float(w.at[t, 's']); end = float(w.at[t, 'end'])
        up = float(w.at[t, 'up']); dn = float(w.at[t, 'dn'])
        rec = {'t': t, 'h': h, 's': s, 'end': end, 'up': up, 'dn': dn,
               'clk': w.at[t, 'clk'], 'mc': w.at[t, 'mc'], 'vol': s / np.sqrt(h / 252)}
        for m, qq in q.items():
            el, eh, pl, ph = qq['e_lo'], qq['e_hi'], qq['p_lo'], qq['p_hi']
            if not np.isfinite([el, eh, pl, ph]).all():
                continue
            rec[f'{m}_elo'] = el; rec[f'{m}_ehi'] = eh
            rec[f'{m}_plo'] = pl; rec[f'{m}_phi'] = ph
            rec[f'{m}_in_end'] = float((-el * s) <= end <= (eh * s))
            rec[f'{m}_in_path'] = float((dn <= pl * s) and (up <= ph * s))
            rec[f'{m}_w_end'] = (el + eh) * s
            rec[f'{m}_w_path'] = (pl + ph) * s
            rec[f'{m}_wk_end'] = winkler(end, -el * s, eh * s, alpha_end)
            rec[f'{m}_wk_path'] = winkler(0.0, -pl * s, ph * s, alpha_path)  # placeholder
            # 路径 Winkler：把实现的上/下偏离当作两个单边，用联合区间
            # 更干净：对期末收益做 Winkler；路径另报覆盖与宽度。覆盖用盘中高低估。
            rec[f'{m}_miss_lo'] = float(end < -el * s)
            rec[f'{m}_miss_hi'] = float(end > eh * s)
        # 路径正确的 Winkler：区间 [-p_lo*s, p_hi*s] 对照实现的下行 dn 与上行 up
        # 若突破任一侧，惩罚该侧超出。自定义联合分数：
        for m in list(q):
            if f'{m}_plo' not in rec:
                continue
            pl, ph = rec[f'{m}_plo'], rec[f'{m}_phi']
            L, U = -pl * s, ph * s
            # 用“路径最不利点”：若跌破下限用 -dn，若涨破上限用 up
            y_lo, y_hi = -dn, up
            rec[f'{m}_wk_path'] = (U - L) + (2 / alpha_path) * (max(0, L - y_lo) + max(0, y_hi - U))
        rows.append(rec)
    return pd.DataFrame(rows).set_index('t')

def summarize_int(o, h):
    out = []
    volp = o['vol'].rank(pct=True)
    groups = {
        '全样本': np.ones(len(o), bool),
        '2013-2019': o.index < '2020-01-01',
        '2020-2026': o.index >= '2020-01-01',
        '低波动': volp <= 1 / 3,
        '高波动': volp > 2 / 3,
    }
    for g in ['复苏', '过热', '滞胀', '衰退']:
        groups['时钟:' + g] = (o['clk'] == g).values
    for g in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']:
        groups['货币信用:' + g] = (o['mc'] == g).values
    for gn, m in groups.items():
        x = o[m]
        if len(x) < 20:
            continue
        for meth in METHODS:
            col_in = f'{meth}_in_end'
            if col_in not in x.columns:
                continue
            rec = {'h': h, '方法': meth, '分组': gn, 'N': int(m.sum()),
                   '期末80%覆盖': round(x[f'{meth}_in_end'].mean(), 4),
                   '路径90%覆盖': round(x[f'{meth}_in_path'].mean(), 4),
                   '期末宽度': round(x[f'{meth}_w_end'].mean(), 4),
                   '路径宽度': round(x[f'{meth}_w_path'].mean(), 4),
                   '期末Winkler': round(x[f'{meth}_wk_end'].mean(), 4),
                   '路径Winkler': round(x[f'{meth}_wk_path'].mean(), 4),
                   '下破率': round(x[f'{meth}_miss_lo'].mean(), 4),
                   '上破率': round(x[f'{meth}_miss_hi'].mean(), 4)}
            out.append(rec)
    return pd.DataFrame(out)

print('=== Round1 intervals ===')
all_int, all_sum = [], []
for h in [5, 20]:
    o = evaluate_intervals(h)
    o.to_csv(f'{R}/r5_interval_h{h}_detail.csv')
    all_int.append(o)
    S = summarize_int(o, h)
    all_sum.append(S)
    print(f'\n--- h={h} ---')
    print(S[S['分组'].isin(['全样本', '2013-2019', '2020-2026', '低波动', '高波动'])].to_string(index=False))

SUM = pd.concat(all_sum, ignore_index=True)
SUM.to_csv(f'{R}/r5_interval_round1.csv', index=False)
print('\n宏观阶段（上证）')
print(SUM[SUM['分组'].str.contains('时钟|货币')].to_string(index=False))

# ---------------- 3M combination ----------------
print('\n=== Round1 3M combinations ===')
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG:
    if col in Mm:
        Mm[col] = Mm[col].shift(1)
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
Mm = Mm.loc['2008-01':]
F17 = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3', 'dy_spread_pct']
F18 = F17 + ['credit_imp']

def tertile_p(tr, f, v, ycol, k=10, min_n=20, mask=None):
    x = tr[f]
    m = x.notna() & tr[ycol].notna()
    if mask is not None:
        m = m & mask
    if m.sum() < min_n or pd.isna(v):
        return np.nan, np.nan
    up = (tr.loc[m, ycol] > 0).astype(int)
    base = up.mean()
    qq = x[m].quantile([1 / 3, 2 / 3]).values
    sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & m
    p = (up[sel].sum() + k * base) / (sel.sum() + k)
    return float(p), float(base)

def first_pc_value(tr, facs, nowrow):
    X = tr[facs].astype(float)
    mu, sd = X.mean(), X.std().replace(0, np.nan)
    Z = ((X - mu) / sd).dropna()
    if len(Z) < 40 or Z.shape[1] < 5:
        return np.nan, None, None
    # SVD
    A = Z.values
    A = A - A.mean(axis=0)
    try:
        _, s, vh = np.linalg.svd(A, full_matrices=False)
    except np.linalg.LinAlgError:
        return np.nan, None, None
    load = vh[0]
    znow = []
    load_used = []
    cols = list(Z.columns)
    for i, f in enumerate(cols):
        v = nowrow[f]
        if pd.isna(v) or pd.isna(sd[f]) or sd[f] == 0:
            continue
        znow.append((v - mu[f]) / sd[f])
        load_used.append(load[i])
    if len(znow) < 5:
        return np.nan, None, None
    score_now = float(np.dot(znow, load_used))
    scores_tr = A @ load
    return score_now, pd.Series(scores_tr, index=Z.index), load

def csr2_mu(tr, facs, ycol, nowrow):
    y = tr[ycol].values.astype(float)
    preds = []
    for f1, f2 in combinations(facs, 2):
        X = tr[[f1, f2]].astype(float)
        m = X.notna().all(axis=1) & np.isfinite(y)
        if m.sum() < 40:
            continue
        xv = X.loc[m].values
        yv = y[m.values]
        A = np.column_stack([np.ones(len(xv)), xv])
        try:
            coef, _, _, _ = np.linalg.lstsq(A, yv, rcond=None)
        except np.linalg.LinAlgError:
            continue
        v1, v2 = nowrow[f1], nowrow[f2]
        if pd.isna(v1) or pd.isna(v2):
            continue
        preds.append(float(coef[0] + coef[1] * v1 + coef[2] * v2))
    if len(preds) < 10:
        return np.nan
    return float(np.mean(preds))

def beta_cal(p_hist, y_hist, p_now):
    p_hist = np.clip(np.asarray(p_hist, float), 1e-4, 1 - 1e-4)
    y_hist = np.asarray(y_hist, float)
    if len(p_hist) < 40:
        return float(p_now)
    def nll(ab):
        a, b = np.exp(ab[0]), np.exp(ab[1])
        H = np.clip(betainc(a, b, p_hist), 1e-6, 1 - 1e-6)
        return -np.sum(y_hist * np.log(H) + (1 - y_hist) * np.log(1 - H))
    try:
        res = minimize(nll, x0=[0.0, 0.0], method='Nelder-Mead', options={'maxiter': 200})
        a, b = np.exp(res.x[0]), np.exp(res.x[1])
        if not np.isfinite([a, b]).all() or a < 0.05 or b < 0.05 or a > 50 or b > 50:
            return float(p_now)
        return float(np.clip(betainc(a, b, np.clip(p_now, 1e-4, 1 - 1e-4)), 1e-4, 1 - 1e-4))
    except Exception:
        return float(p_now)

# 逐月收集各因子概率，再合成
start = pd.Period('2014-01', 'M')
gap = 3
recs = []
p_r17_hist, y_hist = [], []
for i, t in enumerate(Mm.index):
    if t < start:
        continue
    tr = Mm.iloc[:max(0, i - gap)].dropna(subset=['fwd3m'])
    if len(tr) < 60 or pd.isna(Mm.at[t, 'fwd3m']):
        continue
    now = Mm.loc[t]
    base = float((tr['fwd3m'] > 0).mean())
    ps17, fac_ok = [], []
    for f in F17:
        p, _ = tertile_p(tr, f, now[f] if f in Mm.columns else np.nan, 'fwd3m')
        if np.isfinite(p):
            ps17.append(p); fac_ok.append(f)
    if len(ps17) < 8:
        continue
    ps17 = np.array(ps17)
    p_mean = float(ps17.mean())
    p_med = float(np.median(ps17))
    if len(ps17) >= 8:
        srt = np.sort(ps17)
        p_trim = float(srt[2:-2].mean())
    else:
        p_trim = p_mean
    vote = float((ps17 > 0.5).mean())
    vote_sh = 0.5 * vote + 0.5 * base
    # + credit_imp
    p_ci, _ = tertile_p(tr, 'credit_imp', now['credit_imp'] if 'credit_imp' in Mm.columns else np.nan, 'fwd3m')
    p_r18 = float(np.mean(list(ps17) + [p_ci])) if np.isfinite(p_ci) else p_mean
    # two-state: credit sign (observable lagged credit_imp_chg3 already lagged in Mm)
    st_c = now['credit_imp_chg3']
    if pd.isna(st_c):
        p_state_c = p_mean
    else:
        sign = st_c > 0
        mask = (tr['credit_imp_chg3'] > 0) if sign else (tr['credit_imp_chg3'] <= 0)
        ps = []
        for f in fac_ok:
            p, _ = tertile_p(tr, f, now[f], 'fwd3m', min_n=16, mask=mask.values)
            ps.append(p if np.isfinite(p) else tertile_p(tr, f, now[f], 'fwd3m')[0])
        p_state_c = float(np.nanmean(ps))
    # two-state recession vs other (observable last month clock: use tr index clock, current clock shifted already in clk_obs)
    clk_t = clk_obs.get(t, np.nan)
    reces = (clk_t == '衰退')
    if pd.isna(clk_t):
        p_state_r = p_mean
    else:
        # training clock must be the observable (shifted) clock as of each training month
        tr_clk = clk_obs.reindex(tr.index)
        mask = (tr_clk == '衰退') if reces else (tr_clk != '衰退')
        mask = mask.fillna(False).values
        ps = []
        for f in fac_ok:
            p, _ = tertile_p(tr, f, now[f], 'fwd3m', min_n=16, mask=mask)
            ps.append(p if np.isfinite(p) else tertile_p(tr, f, now[f], 'fwd3m')[0])
        p_state_r = float(np.nanmean(ps))
    # two-state momentum: sign of past 3m return (already known at t)
    mom = now['ret3m_past'] if 'ret3m_past' in Mm.columns else np.nan
    if pd.isna(mom):
        p_state_m = p_mean
    else:
        mask = (tr['ret3m_past'] > 0) if mom > 0 else (tr['ret3m_past'] <= 0)
        mask = mask.fillna(False).values
        ps = []
        for f in fac_ok:
            p, _ = tertile_p(tr, f, now[f], 'fwd3m', min_n=16, mask=mask)
            ps.append(p if np.isfinite(p) else tertile_p(tr, f, now[f], 'fwd3m')[0])
        p_state_m = float(np.nanmean(ps))
    # PCA
    score_now, scores_tr, _ = first_pc_value(tr[fac_ok + ['fwd3m']].dropna(subset=['fwd3m']), fac_ok, now)
    if scores_tr is None or not np.isfinite(score_now):
        p_pca = p_mean
    else:
        tmp = pd.DataFrame({'pc': scores_tr, 'fwd3m': tr.loc[scores_tr.index, 'fwd3m']})
        p_pca, _ = tertile_p(tmp, 'pc', score_now, 'fwd3m', min_n=30)
        if not np.isfinite(p_pca):
            p_pca = p_mean
    # CSR k=2
    mu = csr2_mu(tr, fac_ok, 'fwd3m', now)
    if not np.isfinite(mu):
        p_csr = p_mean
    else:
        ytr = tr['fwd3m'].dropna()
        p_csr = float(np.mean((ytr - ytr.mean() + mu) > 0))
        p_csr = float(np.clip(p_csr, 0.05, 0.95))
    # beta calib of R17 using only past OOS (p,y) already collected — strictly expanding
    if len(p_r17_hist) >= 40:
        p_beta = beta_cal(p_r17_hist, y_hist, p_mean)
    else:
        p_beta = p_mean

    y = float(now['fwd3m'])
    recs.append({
        't': t, 'y': y, 'base': base, 'clk': clk_t,
        'mc': mc_obs.get(t, np.nan),
        'R17': p_mean, 'median': p_med, 'trim2': p_trim,
        'vote': vote, 'vote_shrink': vote_sh, 'R17_ci': p_r18,
        'state_credit': p_state_c, 'state_reces': p_state_r, 'state_mom': p_state_m,
        'pca1': p_pca, 'csr2': p_csr, 'beta_r17': p_beta,
    })
    p_r17_hist.append(p_mean)
    y_hist.append(float(y > 0))

C = pd.DataFrame(recs).set_index('t')
C.to_csv(f'{R}/r5_combo_detail.csv')

def brier(p, y):
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))

MODELS = ['R17', 'median', 'trim2', 'vote', 'vote_shrink', 'R17_ci',
          'state_credit', 'state_reces', 'state_mom', 'pca1', 'csr2', 'beta_r17']
yb = (C['y'] > 0).astype(int).values
rows = []
groups = {
    '全样本': np.ones(len(C), bool),
    '2014-2019': np.array([i.year < 2020 for i in C.index]),
    '2020-2026': np.array([i.year >= 2020 for i in C.index]),
}
for g in ['复苏', '过热', '滞胀', '衰退']:
    groups['时钟:' + g] = (C['clk'] == g).values
for g in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']:
    groups['货币信用:' + g] = (C['mc'] == g).values

for gn, m in groups.items():
    if m.sum() < 12:
        continue
    y = yb[m]; b0 = brier(C['base'].values[m], y)
    for mod in MODELS:
        sk = 1 - brier(C[mod].values[m], y) / b0 if b0 > 0 else np.nan
        hit = ((C[mod].values[m] > 0.5).astype(int) == y).mean()
        rows.append({'模型': mod, '分组': gn, 'N': int(m.sum()),
                     'Brier技能': round(float(sk), 4),
                     '命中率': round(float(hit), 3),
                     'P均值': round(float(C[mod].values[m].mean()), 3),
                     '实际上涨率': round(float(y.mean()), 3)})

# 起点 2017
m17 = np.array([i >= pd.Period('2017-01', 'M') for i in C.index])
y = yb[m17]; b0 = brier(C['base'].values[m17], y)
for mod in MODELS:
    sk = 1 - brier(C[mod].values[m17], y) / b0
    rows.append({'模型': mod, '分组': '起点2017', 'N': int(m17.sum()),
                 'Brier技能': round(float(sk), 4),
                 '命中率': round(float(((C[mod].values[m17] > 0.5).astype(int) == y).mean()), 3),
                 'P均值': round(float(C[mod].values[m17].mean()), 3),
                 '实际上涨率': round(float(y.mean()), 3)})

TAB = pd.DataFrame(rows)
TAB.to_csv(f'{R}/r5_combo_round1.csv', index=False)
pd.set_option('display.width', 220)
print(TAB[TAB['分组'].isin(['全样本', '2014-2019', '2020-2026', '起点2017'])].to_string(index=False))
print('\n宏观阶段')
print(TAB[TAB['分组'].str.contains('时钟|货币')].to_string(index=False))
print('\nN=', len(C), 'date range', C.index[0], C.index[-1])
