"""第一轮：两状态马尔可夫切换（HMM 型）模型，周度对数收益，方差切换。
每 26 周扩展窗口重估参数，用“滤波概率”（只用 t 及以前数据），避免平滑概率的前视偏差。输出 results/r1_hmm_filtered.csv"""
import pandas as pd, numpy as np, os, warnings
warnings.filterwarnings('ignore')
from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':]
c = sh['close']; wk = c.iloc[::5]; y = (np.log(wk).diff() * 100).dropna()
out = pd.Series(index=y.index, dtype=float); sig = pd.Series(index=y.index, dtype=float)
refits = [t for t in y.index if t >= pd.Timestamp('2012-07-01')][::26]
params_log = []
for j, t0 in enumerate(refits):
    t1 = refits[j + 1] if j + 1 < len(refits) else y.index[-1] + pd.Timedelta(days=1)
    tr = y.loc[:t0]
    try:
        m = MarkovRegression(tr, k_regimes=2, trend='c', switching_variance=True).fit(disp=False, search_reps=5)
    except Exception as e:
        print('fit fail', t0, e); continue
    v = m.params.filter(like='sigma2').values; hi = int(np.argmax(v))
    # 用固定参数对截至 t1 的数据滤波（滤波概率只依赖当期及以前）
    mm = MarkovRegression(y.loc[:t1], k_regimes=2, trend='c', switching_variance=True)
    f = mm.filter(m.params)
    fp = f.filtered_marginal_probabilities
    fp = fp.iloc[:, hi] if isinstance(fp, pd.DataFrame) else pd.Series(fp[:, hi], index=y.loc[:t1].index)
    seg = fp.loc[(fp.index > t0 - pd.Timedelta(days=1)) & (fp.index < t1)]
    out.loc[seg.index] = seg.values
    # 下一周条件方差（周度 %²）→ 年化
    P = m.regime_transition if hasattr(m, 'regime_transition') else None
    s2 = seg.values * v[hi] + (1 - seg.values) * v[1 - hi]
    sig.loc[seg.index] = np.sqrt(s2 * 52) / 100
    params_log.append({'refit': t0.date(), 'sigma_lo_ann': round(np.sqrt(v[1 - hi] * 52) / 100, 3), 'sigma_hi_ann': round(np.sqrt(v[hi] * 52) / 100, 3)})
res = pd.DataFrame({'p_hi': out, 'sig_hmm': sig}).dropna()
res.to_csv(f'{R}/r1_hmm_filtered.csv'); pd.DataFrame(params_log).to_csv(f'{R}/r1_hmm_params.csv', index=False)
print(res.describe()); print(pd.DataFrame(params_log).tail())
