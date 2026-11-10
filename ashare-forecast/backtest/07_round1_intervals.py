"""第一轮验证（区间与三分类）：v1 波动率区间 vs 保形预测(split/ACI) vs HMM 波动尺度；波动率条件三分类。
全部严格样本外：t 时刻只用已结算（t-h 之前）样本的分数。输出 results/r1_*.csv。"""
import pandas as pd, numpy as np, os, warnings, json
warnings.filterwarnings('ignore')
from scipy.stats import norm
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':]
c, hi, lo = sh['close'], sh['high'], sh['low']
lr = np.log(c).diff()
vol20 = lr.rolling(20).std() * np.sqrt(252)
ewma = np.sqrt((lr ** 2).ewm(alpha=0.06).mean() * 252)            # RiskMetrics λ=0.94
vol250 = lr.rolling(250).std() * np.sqrt(252)
mix = np.sqrt(0.5 * vol20 ** 2 + 0.5 * vol250 ** 2)                 # 向长期波动率收缩一半（波动率均值回归）
_h = pd.read_csv(f'{R}/r1_hmm_filtered.csv', parse_dates=[0], index_col=0)['sig_hmm']
hmm = _h.reindex(c.index, method='ffill')                            # 滤波 HMM 波动率（as-of 对齐）
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
reg_mc = M['mc_regime'].shift(1); reg_clk = M['clock'].shift(1)        # 可观测阶段（上月）

def frame(h):
    f = pd.DataFrame({'c': c, 'v20': vol20, 'ew': ewma, 'mix': mix, 'hmm': hmm})
    f['end'] = np.log(c.shift(-h) / c)
    f['up'] = np.log(hi.rolling(h).max().shift(-h) / c)               # 未来 h 日盘中最高
    f['dn'] = -np.log(lo.rolling(h).min().shift(-h) / c)              # 未来 h 日盘中最低
    f['upc'] = np.log(c.rolling(h).max().shift(-h) / c); f['dnc'] = -np.log(c.rolling(h).min().shift(-h) / c)
    w = f.loc['2005':].iloc[::5].copy()
    p = w.index.to_period('M'); w['mc'] = reg_mc.reindex(p).values; w['clk'] = reg_clk.reindex(p).values
    return w

def evaluate(h, scale='v20', N=260, alpha_end=.2, alpha_path=.1, gamma=.005, start='2013-01-01'):
    w = frame(h); gap = h // 5
    s = w[scale] * np.sqrt(h / 252)
    w['z_end'] = w['end'] / s; w['z_path'] = np.maximum(w['up'], w['dn']) / s; w['z_pathc'] = np.maximum(w['upc'], w['dnc']) / s
    rows = []; a_e, a_p = alpha_end, alpha_path
    idx = list(w.index)
    for i, t in enumerate(idx):
        if t < pd.Timestamp(start) or i - gap < 300: continue
        cal = w.iloc[max(0, i - gap - N): i - gap]
        ze, zp = cal['z_end'].abs().dropna().values, cal['z_path'].dropna().values
        if pd.isna(w.at[t, 'end']): continue
        n = len(ze)
        q = lambda arr, a: np.quantile(arr, min(1, np.ceil((len(arr) + 1) * (1 - a)) / len(arr))) if a > 0 else np.inf
        # ACI：用刚结算的样本（i-gap）更新 α（延迟反馈）
        if rows and len(rows) > gap:
            prev = rows[-gap - 1] if len(rows) > gap else None
        r = {'t': t, 'ret': w.at[t, 'end'], 'zp': w.at[t, 'z_path'], 'ze': abs(w.at[t, 'z_end']), 'zpc': w.at[t, 'z_pathc'], 's': s.loc[t],
             'mc': w.at[t, 'mc'], 'clk': w.at[t, 'clk'],
             'q_end_v1': norm.ppf(1 - alpha_end / 2), 'q_path_v1': norm.ppf(1 - alpha_path / 2),
             'q_end_cp': q(ze, alpha_end), 'q_path_cp': q(zp, alpha_path),
             'q_end_aci': q(ze, np.clip(a_e, 0.001, .999)), 'q_path_aci': q(zp, np.clip(a_p, 0.001, .999))}
        rows.append(r)
        # 延迟反馈：样本 j=len(rows)-1-gap 此刻已结算
        j = len(rows) - 1 - gap
        if j >= 0:
            rj = rows[j]
            a_e += gamma * (alpha_end - float(rj['ze'] > rj['q_end_aci']))
            a_p += gamma * (alpha_path - float(rj['zp'] > rj['q_path_aci']))
    o = pd.DataFrame(rows).set_index('t')
    for k in ['v1', 'cp', 'aci']:
        o[f'in_end_{k}'] = o['ze'] <= o[f'q_end_{k}']; o[f'in_path_{k}'] = o['zp'] <= o[f'q_path_{k}']
        o[f'in_pathc_{k}'] = o['zpc'] <= o[f'q_path_{k}']
        o[f'w_end_{k}'] = 2 * o[f'q_end_{k}'] * o['s']; o[f'w_path_{k}'] = 2 * o[f'q_path_{k}'] * o['s']
    return o

def summarize(o, label):
    out = []
    groups = {'全样本': o.index == o.index, '2013-2019': o.index < '2020-01-01', '2020-2026': o.index >= '2020-01-01'}
    vt = o['s'].rank(pct=True)
    groups.update({'低波动三分位': vt <= 1 / 3, '高波动三分位': vt > 2 / 3})
    for g in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']: groups[g] = (o['mc'] == g).values
    for g in ['复苏', '过热', '滞胀', '衰退']: groups['时钟:' + g] = (o['clk'] == g).values
    for gn, m in groups.items():
        x = o[m]
        if len(x) < 20: continue
        rec = {'配置': label, '分组': gn, 'N': len(x)}
        for k in ['v1', 'cp', 'aci']:
            rec[f'期末80%覆盖_{k}'] = round(x[f'in_end_{k}'].mean(), 3)
            rec[f'路径90%覆盖(盘中)_{k}'] = round(x[f'in_path_{k}'].mean(), 3)
            rec[f'路径90%覆盖(收盘)_{k}'] = round(x[f'in_pathc_{k}'].mean(), 3)
            rec[f'路径带宽%_{k}'] = round(x[f'w_path_{k}'].mean() * 100, 2)
        out.append(rec)
    return out

res = []; store = {}
for h in [5, 20]:
    for scale in ['v20', 'ew', 'mix', 'hmm']:
        for N in [260, 520]:
            o = evaluate(h, scale, N); store[(h, scale, N)] = o
            res += summarize(o, f'h={h} scale={scale} N={N}')
S = pd.DataFrame(res); S.to_csv(f'{R}/r1_interval_coverage.csv', index=False)
pd.set_option('display.width', 250)
print(S[S['分组'].isin(['全样本', '2013-2019', '2020-2026', '高波动三分位', '低波动三分位'])].to_string())
# 宏观阶段离散度：各阶段覆盖率的最大偏离
disp = []
for (h, scale, N), o in store.items():
    sub = S[(S['配置'] == f'h={h} scale={scale} N={N}') & (S['分组'].str.contains('货币|时钟'))]
    for k in ['v1', 'cp', 'aci']:
        disp.append({'配置': f'h={h} scale={scale} N={N}', '方法': k,
                     '路径覆盖_阶段最小': sub[f'路径90%覆盖(盘中)_{k}'].min(), '路径覆盖_阶段最大': sub[f'路径90%覆盖(盘中)_{k}'].max(),
                     '期末覆盖_阶段最小': sub[f'期末80%覆盖_{k}'].min(), '期末覆盖_阶段最大': sub[f'期末80%覆盖_{k}'].max()})
pd.DataFrame(disp).to_csv(f'{R}/r1_interval_regime_dispersion.csv', index=False); print(pd.DataFrame(disp).to_string())
pd.to_pickle(store, '/tmp/r1_store.pkl')
