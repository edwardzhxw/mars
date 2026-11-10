"""第一轮：HMM 滤波高波动状态概率能否预测 20 日/5 日方向？与简单波动率分位规则对比（Quantpedia 2026 结论的 A 股复核）。"""
import pandas as pd, numpy as np, os, sys, warnings
warnings.filterwarnings('ignore')
B = os.path.dirname(os.path.abspath(__file__)); R = f'{B}/results'
sys.path.insert(0, B); from v1lib import run, score
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
h = pd.read_csv(f'{R}/r1_hmm_filtered.csv', parse_dates=[0], index_col=0)
w = d[d.index >= '2005-01-01'].iloc[::5].copy()
w['hmm_p_hi'] = h['p_hi'].reindex(w.index, method='ffill', tolerance=pd.Timedelta(days=7))
out = []
for y, gap, band in [('fwd20', 4, .03), ('fwd5', 1, .015)]:
    for f in ['hmm_p_hi', 'vol_pct']:
        # 直接用单因子三分位档 + 收缩（不经过稳定性门槛，给 HMM 最宽松的机会）
        import v1lib
        orig = v1lib.stable_select
        v1lib.stable_select = lambda tr, facs, yy, win, min_ic=.03, _f=f: [(_f, -1.0, tr[_f].mean(), tr[_f].std())]
        r = v1lib.run(w.dropna(subset=['hmm_p_hi']) if f == 'hmm_p_hi' else w.loc['2012-07':], [f], y, pd.Timestamp('2014-01-01'), gap=gap, win=156, min_train=60, band=band)
        v1lib.stable_select = orig
        s = score(r, f'{f}->{y}', band=band)
        sub = {k: round(1 - np.mean((g['p_up'] - (g['y'] > 0)) ** 2) / np.mean((g['base'] - (g['y'] > 0)) ** 2), 4) for k, g in [('2014-19', r[r.index.year < 2020]), ('2020-26', r[r.index.year >= 2020])]}
        out.append({**{k: s[k] for k in ['模型', 'N', 'Brier技能', 'Brier3技能', 'IC(合成,未来收益)']}, **sub})
T = pd.DataFrame(out); T.to_csv(f'{R}/r1_hmm_direction.csv', index=False); print(T.to_string())
