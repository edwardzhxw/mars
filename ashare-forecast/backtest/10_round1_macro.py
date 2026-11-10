"""第一轮：v1 月度宏观层稳健性 + 预测组合候选。
B1 参数敏感性（一次只改一个参数）；B2 块 bootstrap 技能置信区间；B3 分宏观阶段技能。
C  Rapach 等权组合 / Stock-Watson 折扣 MSFE 加权组合（每个宏观因子单独做三分位档概率，再组合），对比 v1。"""
import pandas as pd, numpy as np, os, sys, warnings
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
B = os.path.dirname(os.path.abspath(__file__)); R = f'{B}/results'
sys.path.insert(0, B); import v1lib
from v1lib import run, score
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
Mm = M.copy()
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG: Mm[col] = Mm[col].shift(1)
MF = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3']
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
Mm = Mm.loc['2008-01':]; F = MF + ['dy_spread_pct']
mc_obs = M['mc_regime'].shift(1); clk_obs = M['clock'].shift(1)

def bskill(r):
    up = (r['y'] > 0).astype(int); return 1 - np.mean((r['p_up'] - up) ** 2) / np.mean((r['base'] - up) ** 2)
def boot(r, reps=2000, blk=12, seed=0):
    rng = np.random.default_rng(seed); up = (r['y'] > 0).astype(int).values; e1 = (r['p_up'].values - up) ** 2; e0 = (r['base'].values - up) ** 2
    n = len(up); out = []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk))); ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        out.append(1 - e1[ix].mean() / e0[ix].mean())
    return np.percentile(out, [5, 50, 95]), np.mean(np.array(out) > 0)

base_kw = dict(gap=1, win=24, min_train=60, k=10)
rows = []
def add(label, r):
    ci, pp = boot(r)
    sub = {s: round(bskill(r[(r.index.year < 2020) if s == 'a' else (r.index.year >= 2020)]), 4) for s in ['a', 'b']}
    rows.append({'配置': label, 'N': len(r), 'Brier技能': round(bskill(r), 4), '2014-19': sub['a'], '2020-26': sub['b'],
                 'bootstrap5%': round(ci[0], 4), 'bootstrap95%': round(ci[2], 4), 'P(技能>0)': round(pp, 3), 'IC': round(spearmanr(r['comp'], r['y'])[0], 3) if 'comp' in r else None})
    print(rows[-1])
r0 = run(Mm, F, 'fwd1m', pd.Period('2014-01', 'M'), **base_kw); add('v1 基准(k=10,win=24,min_ic=.03,起点2014)', r0)
for k in [5, 20]: add(f'k={k}', run(Mm, F, 'fwd1m', pd.Period('2014-01', 'M'), **{**base_kw, 'k': k}))
for win in [18, 36]: add(f'win={win}', run(Mm, F, 'fwd1m', pd.Period('2014-01', 'M'), **{**base_kw, 'win': win}))
orig = v1lib.stable_select
for mi in [.02, .05]:
    v1lib.stable_select = lambda tr, facs, y, win, min_ic=mi, _o=orig: _o(tr, facs, y, win, min_ic)
    add(f'min_ic={mi}', v1lib.run(Mm, F, 'fwd1m', pd.Period('2014-01', 'M'), **base_kw))
v1lib.stable_select = orig
for st in ['2012-01', '2016-01', '2018-01']:
    r = run(Mm, F, 'fwd1m', pd.Period(st, 'M'), **base_kw); add(f'起点{st}', r)
add('去掉股息率利差(纯宏观)', run(Mm, MF, 'fwd1m', pd.Period('2014-01', 'M'), **base_kw))
# 3 个月层同样做 bootstrap
r3 = run(Mm, F, 'fwd3m', pd.Period('2014-01', 'M'), gap=3, win=24, min_train=60, k=10, band=.06); add('3M v1 基准', r3)

# ---- C. 预测组合 ----
def combo(df, facs, y, start, gap, k=10, min_train=60, theta=.95):
    rec = []; hist = {f: [] for f in facs}
    idx = list(df.index)
    for i, t in enumerate(idx):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[y])
        if len(tr) < min_train: continue
        up = (tr[y] > 0).astype(int); base = up.mean(); ps = {}
        for f in facs:
            x = tr[f]; m = x.notna()
            if m.sum() < min_train or pd.isna(df.at[t, f]): continue
            q = x[m].quantile([1 / 3, 2 / 3]).values; v = df.at[t, f]
            sel = (x < q[0]) if v < q[0] else ((x > q[1]) if v > q[1] else ((x >= q[0]) & (x <= q[1])))
            sel = sel & m; ps[f] = (up[sel].sum() + k * base) / (sel.sum() + k)
        if not ps: continue
        # 折扣 MSFE 权重：只用已结算的历史误差
        w = {}
        for f in ps:
            hh = [e for (tt, e) in hist[f] if tt <= i - gap]
            w[f] = 1 / (sum(theta ** (len(hh) - 1 - j) * e for j, e in enumerate(hh)) / max(1e-9, sum(theta ** (len(hh) - 1 - j) for j in range(len(hh))))) if len(hh) >= 12 else 1.0
        ws = np.array([w[f] for f in ps]); pv = np.array(list(ps.values()))
        yt = df.at[t, y]
        if pd.isna(yt): continue
        for f in ps: hist[f].append((i, (ps[f] - float(yt > 0)) ** 2))
        rec.append({'t': t, 'p_up_eq': pv.mean(), 'p_up_dmsfe': (ws * pv).sum() / ws.sum(), 'base': base, 'y': yt, 'comp': pv.mean() - base})
    return pd.DataFrame(rec).set_index('t')
rc = combo(Mm, F, 'fwd1m', pd.Period('2014-01', 'M'), 1)
add('Rapach 等权组合(17因子)', rc.assign(p_up=rc['p_up_eq']))
add('折扣MSFE加权组合(θ=0.95)', rc.assign(p_up=rc['p_up_dmsfe']))
rc3 = combo(Mm, F, 'fwd3m', pd.Period('2014-01', 'M'), 3)
add('3M Rapach 等权组合', rc3.assign(p_up=rc3['p_up_eq'])); add('3M 折扣MSFE组合', rc3.assign(p_up=rc3['p_up_dmsfe']))
S = pd.DataFrame(rows); S.to_csv(f'{R}/r1_macro_robustness.csv', index=False)
# 分宏观阶段
rg = []
for lab, r in [('1M v1', r0), ('1M Rapach等权', rc.assign(p_up=rc['p_up_eq'])), ('3M v1', r3), ('3M Rapach等权', rc3.assign(p_up=rc3['p_up_eq']))]:
    for col, ser in [('货币信用', mc_obs), ('时钟', clk_obs)]:
        g = ser.reindex(r.index)
        for k_, m in r.groupby(g.values).groups.items():
            x = r.loc[m]
            if len(x) >= 12: rg.append({'模型': lab, '框架': col, '阶段': k_, 'N': len(x), 'Brier技能': round(bskill(x), 3)})
pd.DataFrame(rg).to_csv(f'{R}/r1_macro_by_regime.csv', index=False)
pd.set_option('display.width', 250); print(S.to_string()); print(pd.DataFrame(rg).to_string())
r0.to_csv('/tmp/r1_rm1.csv'); rc.to_csv(f'{R}/r1_combo_1m_oos.csv'); rc3.to_csv(f'{R}/r1_combo_3m_oos.csv'); r3.to_csv('/tmp/r1_rm3.csv')
