"""第二轮补充：1M 方向“向基准收缩 50%”分宏观阶段与不同起点检验（第二轮新发现，需单独过宏观阶段门槛）。"""
import pandas as pd, numpy as np, os
B = os.path.dirname(os.path.abspath(__file__)); R = f'{B}/results'
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
r = pd.read_csv(f'{R}/v1_macro_1m_oos.csv'); r['t'] = pd.PeriodIndex(r['t'], freq='M'); r = r.set_index('t')
def sk(x, p):
    u = (x['y'] > 0).astype(int); return 1 - np.mean((p - u) ** 2) / np.mean((x['base'] - u) ** 2)
rows = []
groups = [('全样本', r.index == r.index), ('2014-19', r.index.year < 2020), ('2020-26', r.index.year >= 2020), ('起点2017', r.index.year >= 2017), ('起点2022', r.index.year >= 2022)]
for col in ['mc_regime', 'clock']:
    g = M[col].shift(1).reindex(r.index).values
    groups += [(k, g == k) for k in pd.unique(g) if (g == k).sum() >= 12]
for nm, m in groups:
    x = r[m]
    for lam in [1.0, .5, .3]:
        rows.append({'分组': nm, 'N': int(m.sum()), '模型权重λ': lam, 'Brier技能': round(sk(x, lam * x['p_up'] + (1 - lam) * x['base']), 4)})
T = pd.DataFrame(rows).pivot_table(index=['分组', 'N'], columns='模型权重λ', values='Brier技能', sort=False)
T.to_csv(f'{R}/r2b_1m_shrink_by_regime.csv'); print(T.to_string())
