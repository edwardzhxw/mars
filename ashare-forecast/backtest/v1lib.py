"""v1 核心函数（从 04_v1_model.py 抽出，供验证脚本复用；逻辑与 04 完全一致）。"""
import pandas as pd, numpy as np
from scipy.stats import spearmanr
def stable_select(tr, facs, y, win, min_ic=.03):
    sel = []
    for f in facs:
        x = tr[[f, y]].dropna()
        if len(x) < 3 * win: continue
        ic = spearmanr(x[f], x[y])[0]
        if abs(ic) < min_ic: continue
        subs = [spearmanr(x[f].iloc[-(k + 1) * win: len(x) - k * win], x[y].iloc[-(k + 1) * win: len(x) - k * win])[0] for k in range(3)]
        if all(np.sign(s) == np.sign(ic) for s in subs): sel.append((f, np.sign(ic), x[f].mean(), x[f].std()))
    return sel

def run(df, facs, y, start, gap, win, k=20, min_train=150, band=.03):
    # v1.1 修正：三分类阈值 band 由调用方传入（v1 在此处写死 ±3%，导致 5 日层与 3 个月层的三分类训练标签与评分口径不一致）
    rec = []
    for i, t in enumerate(df.index):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)]
        if len(tr) < min_train: continue
        sel = stable_select(tr, facs, y, win)
        def comp_of(frame):
            z = [s * ((frame[f] - mu) / sd).clip(-3, 3) for f, s, mu, sd in sel]
            return pd.concat(z, axis=1).mean(axis=1) if z else pd.Series(0, index=frame.index)
        ctr = comp_of(tr).dropna(); c = comp_of(df.loc[[t]]).iloc[0] if sel else 0.0
        yt = tr.loc[ctr.index, y]
        up = (yt > 0).astype(int); base = up.mean()
        if sel and not pd.isna(c):
            q = ctr.quantile([1 / 3, 2 / 3]).values
            m = (ctr < q[0]) if c < q[0] else ((ctr > q[1]) if c > q[1] else ((ctr >= q[0]) & (ctr <= q[1])))
            p = (up[m].sum() + k * base) / (m.sum() + k)
            y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3)
            p3 = (np.bincount(y3[m.values], minlength=3) + k * clim) / (m.sum() + k)
        else:
            p = base; y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3); p3 = clim
        rec.append({'t': t, 'comp': c, 'nsel': len(sel), 'sel': '|'.join(f for f, *_ in sel), 'p_up': p, 'base': base,
                    'p_dn3': p3[0], 'p_flat3': p3[1], 'p_up3': p3[2], 'c_dn3': clim[0], 'c_flat3': clim[1], 'c_up3': clim[2], 'y': df.at[t, y]})
    return pd.DataFrame(rec).set_index('t').dropna(subset=['y'])

def score(r, name, band=.03):
    up = (r['y'] > 0).astype(int)
    y3 = np.where(r['y'] > band, 2, np.where(r['y'] < -band, 0, 1)); Y = np.eye(3)[y3]
    b = np.mean((r['p_up'] - up) ** 2); bb = np.mean((r['base'] - up) ** 2)
    b3 = np.mean(np.sum((r[['p_dn3', 'p_flat3', 'p_up3']].values - Y) ** 2, 1)); b3c = np.mean(np.sum((r[['c_dn3', 'c_flat3', 'c_up3']].values - Y) ** 2, 1))
    pred3 = r[['p_dn3', 'p_flat3', 'p_up3']].values.argmax(1); pred3c = r[['c_dn3', 'c_flat3', 'c_up3']].values.argmax(1)
    out = {'模型': name, '样本外': f"{r.index[0]}~{r.index[-1]}", 'N': len(r), '实际上涨率': round(up.mean(), 3),
           '方向命中率': round(((r['p_up'] > .5).astype(int) == up).mean(), 3), '基准命中率': round(((r['base'] > .5).astype(int) == up).mean(), 3),
           'Brier': round(b, 4), 'Brier基准': round(bb, 4), 'Brier技能': round(1 - b / bb, 4),
           '三分类命中': round((pred3 == y3).mean(), 3), '三分类基准命中': round((pred3c == y3).mean(), 3),
           'Brier3': round(b3, 4), 'Brier3基准': round(b3c, 4), 'Brier3技能': round(1 - b3 / b3c, 4),
           'IC(合成,未来收益)': round(spearmanr(r['comp'], r['y'])[0], 3), '平均入选因子数': round(r['nsel'].mean(), 1)}
    strong = r[(r['p_up'] - .5).abs() > .08]
    out['强信号占比'] = round(len(strong) / len(r), 3)
    out['强信号命中'] = round(((strong['p_up'] > .5).astype(int) == (strong['y'] > 0)).mean(), 3) if len(strong) else None
    return out

