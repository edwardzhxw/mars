"""申万一级行业预测的共用函数。方法与指数层 v1.2 对齐：
三分类用混合波动率标准化收益的经验分布，可选方向平移（向基准率收缩 50%）；
区间用分裂保形（期末 80%、路径 90%）。全部只用已结算样本。
"""
from __future__ import annotations
import os
import numpy as np
import pandas as pd

B = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(B, '..', 'data')
SWD = os.path.join(DATA, 'sw_l1')
RES = os.path.join(B, 'results')
SOUT = os.path.join(RES, 'sector')

SW_L1 = [
    ('801010', '农林牧渔'), ('801030', '基础化工'), ('801040', '钢铁'),
    ('801050', '有色金属'), ('801080', '电子'), ('801110', '家用电器'),
    ('801120', '食品饮料'), ('801130', '纺织服饰'), ('801140', '轻工制造'),
    ('801150', '医药生物'), ('801160', '公用事业'), ('801170', '交通运输'),
    ('801180', '房地产'), ('801200', '商贸零售'), ('801210', '社会服务'),
    ('801230', '综合'), ('801710', '建筑材料'), ('801720', '建筑装饰'),
    ('801730', '电力设备'), ('801740', '国防军工'), ('801750', '计算机'),
    ('801760', '传媒'), ('801770', '通信'), ('801780', '银行'),
    ('801790', '非银金融'), ('801880', '汽车'), ('801890', '机械设备'),
    ('801950', '煤炭'), ('801960', '石油石化'), ('801970', '环保'),
    ('801980', '美容护理'),
]
# 2021 分类修订后新指数，历史过短
SHORT_2021 = {'801960', '801970', '801980'}
# 2014 分类修订后才有独立代码
START_2014 = {
    '801710', '801720', '801730', '801740', '801750', '801760', '801770',
    '801780', '801790', '801880', '801890', '801950',
}
ENERGY = {'煤炭', '石油石化'}
TECH = {'电子', '计算机', '通信', '传媒'}
CYCLICAL = {'钢铁', '有色金属', '煤炭', '基础化工', '建筑材料'}

FIXED_BAND = {5: 0.015, 20: 0.03}
MIN_CAL = 156          # 约 3 年周样本，才给出三分类/区间
PREF_CAL = 520
MIN_SUB = 40           # 子样本最少周数才报告
MIN_CAL_SHORT = 80     # 2021 起指数的最低校准样本（仍标注低可信）


def conf_q(arr, p):
    arr = np.asarray(arr, dtype=float)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n < 10:
        return np.nan
    return float(np.quantile(arr, min(1.0, np.ceil((n + 1) * p) / n)))


def brier3(P, y3):
    P = np.asarray(P, dtype=float)
    y3 = np.asarray(y3, dtype=int)
    Y = np.eye(3)[y3]
    return float(np.mean(np.sum((P - Y) ** 2, axis=1)))


def skill_of(Pm, Pc, y3):
    bc = brier3(Pc, y3)
    if bc <= 1e-15:
        return np.nan
    return 1.0 - brier3(Pm, y3) / bc


def classify(ret, band):
    ret = np.asarray(ret, dtype=float)
    band = np.asarray(band, dtype=float)
    return np.where(ret > band, 2, np.where(ret < -band, 0, 1)).astype(int)


def vol_probs(zz, sm, band, p_tilt=None):
    """波动率条件三分类。zz 为已结算的标准化对数收益；sm 为当前混合波动率尺度；
    band 为价格收益阈值。p_tilt 若给定，平移使 P(收益>0)≈p_tilt。"""
    zz = np.asarray(zz, dtype=float)
    zz = zz[np.isfinite(zz)]
    if len(zz) < 10 or not np.isfinite(sm) or sm <= 0 or not np.isfinite(band) or band <= 0:
        return np.array([np.nan, np.nan, np.nan])
    d = 0.0
    if p_tilt is not None and np.isfinite(p_tilt):
        p_tilt = float(np.clip(p_tilt, 0.02, 0.98))
        d = -np.quantile(zz, 1 - p_tilt)
    bz = np.log(1 + band) / sm
    bzd = np.log(1 - band) / sm
    pu = float(np.mean(zz + d > bz))
    pdn = float(np.mean(zz + d < bzd))
    pflat = 1.0 - pu - pdn
    # 数值保护
    if pflat < 0:
        s = pu + pdn
        pu, pdn, pflat = pu / s, pdn / s, 0.0
    return np.array([pdn, pflat, pu])


def tercile_pup(x_cal, y_cal, x_now, k=20):
    """训练期因子三分位档的 P(y>0)，向基准率贝叶斯收缩。"""
    m = np.isfinite(x_cal) & np.isfinite(y_cal)
    x, y = x_cal[m], y_cal[m]
    if len(x) < 60 or not np.isfinite(x_now):
        return np.nan, np.nan
    up = (y > 0).astype(float)
    base = float(up.mean())
    q1, q2 = np.quantile(x, [1 / 3, 2 / 3])
    if x_now < q1:
        sel = x < q1
    elif x_now > q2:
        sel = x > q2
    else:
        sel = (x >= q1) & (x <= q2)
    n = int(sel.sum())
    p = (up[sel].sum() + k * base) / (n + k)
    return float(p), base


def load_industry(code):
    df = pd.read_csv(os.path.join(SWD, f'{code}.csv'), parse_dates=['date'])
    df = df.set_index('date').sort_index()
    df = df[~df.index.duplicated()]
    return df


def load_externals():
    """上证、标普、布油、宏观象限（上月可观测）、PPI 变动。"""
    sh = pd.read_csv(os.path.join(SWD, 'sh000001.csv'), parse_dates=['date']).set_index('date').sort_index()
    sh = sh[~sh.index.duplicated()]
    sh['sh_mom20'] = sh['close'] / sh['close'].shift(20) - 1
    sh['sh_mom60'] = sh['close'] / sh['close'].shift(60) - 1

    spx = pd.read_csv(os.path.join(DATA, 'spx.csv'), parse_dates=['date']).set_index('date').sort_index()
    spx['spx_mom20'] = spx['close'] / spx['close'].shift(20) - 1
    brent = pd.read_csv(os.path.join(DATA, 'brent.csv'), parse_dates=['date']).set_index('date').sort_index()
    brent['brent_mom20'] = brent['close'] / brent['close'].shift(20) - 1

    M = pd.read_csv(os.path.join(RES, 'monthly_panel.csv'))
    M['p'] = pd.PeriodIndex(M['p'], freq='M')
    M = M.set_index('p')
    # 可观测：上月
    reg = pd.DataFrame({
        'mc': M['mc_regime'].shift(1),
        'clk': M['clock'].shift(1),
        'ppi_chg3': M['ppi_chg3'].shift(1),
        'ppi': M['ppi'].shift(1),
    })
    return sh, spx, brent, reg


def attach_macros(idx, sh, spx, brent, reg):
    out = pd.DataFrame(index=idx)
    out['sh_mom20'] = sh['sh_mom20'].reindex(idx).ffill(limit=3)
    out['sh_mom60'] = sh['sh_mom60'].reindex(idx).ffill(limit=3)
    out['spx_mom20'] = spx['spx_mom20'].reindex(idx, method='ffill')
    out['brent_mom20'] = brent['brent_mom20'].reindex(idx, method='ffill')
    p = idx.to_period('M')
    # 月度面板只到最近一个完整月；之后的交易日沿用最近可观测（已滞后）象限
    start = min(reg.index.min(), p.min())
    end = max(reg.index.max(), p.max())
    grid = pd.period_range(start, end, freq='M')
    for col in ['mc', 'clk', 'ppi_chg3', 'ppi']:
        s = reg[col].reindex(grid).ffill()
        out[col] = pd.Series(s.reindex(p).values, index=idx)
    return out


def build_daily(code, sh, spx, brent, reg):
    raw = load_industry(code)
    c, hi, lo = raw['close'], raw['high'], raw['low']
    lr = np.log(c).diff()
    vol20 = lr.rolling(20).std() * np.sqrt(252)
    vol250 = lr.rolling(250).std() * np.sqrt(252)
    mix = np.sqrt(0.5 * vol20 ** 2 + 0.5 * vol250 ** 2)
    d = pd.DataFrame({
        'close': c, 'high': hi, 'low': lo,
        'vol20': vol20, 'vol250': vol250, 'mix': mix,
        'mom20': c / c.shift(20) - 1,
        'mom60': c / c.shift(60) - 1,
    })
    ext = attach_macros(d.index, sh, spx, brent, reg)
    d = d.join(ext)
    d['rs20'] = d['mom20'] - d['sh_mom20']
    d['rs60'] = d['mom60'] - d['sh_mom60']
    return d


def weekly_frame(d, h, phase=0, start_hist='2005-01-01'):
    f = d.copy()
    f['ret'] = f['close'].shift(-h) / f['close'] - 1
    f['end'] = np.log(f['close'].shift(-h) / f['close'])
    # 未来 h 日路径（含当日之后的 h 根 K 线）
    f['up'] = np.log(f['high'].rolling(h).max().shift(-h) / f['close'])
    f['dn'] = -np.log(f['low'].rolling(h).min().shift(-h) / f['close'])
    f['s20'] = f['vol20'] * np.sqrt(h / 252.0)
    f['sm'] = f['mix'] * np.sqrt(h / 252.0)
    f['ze'] = f['end'].abs() / f['s20']
    f['zm'] = f['end'] / f['sm']
    f['zp'] = np.maximum(f['up'], f['dn']) / f['s20']
    f['band_ad'] = 0.5 * f['sm']          # ±0.5σ（混合波动率尺度）
    w = f.loc[start_hist:].iloc[phase::5].copy()
    return w


def oos_predictions(w, h, start='2013-01-01', min_cal=MIN_CAL, pref_cal=PREF_CAL,
                    factors=None, use_vol20_z=False):
    """滚动样本外：每个已结算周给出气候基准、波动率条件、可选因子平移、保形分位。
    返回 DataFrame，索引为预测日 t。"""
    factors = factors or []
    gap = max(1, h // 5)
    zcol = 'ze' if False else 'zm'  # 三分类标准化用 mix（zm）；vol20 仅作稳健性时切换
    if use_vol20_z:
        # 用 vol20 标准化：end / s20
        w = w.copy()
        w['zm'] = w['end'] / w['s20']
    idx = list(w.index)
    rows = []
    start_ts = pd.Timestamp(start)
    for i, t in enumerate(idx):
        if t < start_ts:
            continue
        j1 = i - gap
        if j1 < min_cal:
            continue
        cal = w.iloc[max(0, j1 - pref_cal): j1]
        # 必须有已实现收益
        if pd.isna(w.at[t, 'ret']) or pd.isna(w.at[t, 'sm']) or pd.isna(w.at[t, 's20']):
            # 对“当前预测”允许 ret 为空，但本函数用于回测，跳过
            continue
        calz = cal[['zm', 'ret', 's20', 'sm', 'ze', 'zp', 'band_ad'] +
                   [c for c in factors if c in cal.columns]].dropna(subset=['zm', 'ret'])
        if len(calz) < min_cal:
            continue
        zz = calz['zm'].values
        ret_cal = calz['ret'].values
        sm = float(w.at[t, 'sm'])
        s20 = float(w.at[t, 's20'])
        band_f = FIXED_BAND[h]
        band_a = float(w.at[t, 'band_ad'])
        # 气候：固定阈值用同一 band；自适应用各期自身 0.5σ
        y3c_f = classify(ret_cal, band_f)
        clim_f = np.bincount(y3c_f, minlength=3).astype(float)
        clim_f /= clim_f.sum()
        y3c_a = classify(ret_cal, calz['band_ad'].values)
        clim_a = np.bincount(y3c_a, minlength=3).astype(float)
        clim_a = clim_a / clim_a.sum() if clim_a.sum() else np.array([np.nan] * 3)
        base = float((ret_cal > 0).mean())
        # 波动率条件：无平移 / 基准率平移
        p_vol_f = vol_probs(zz, sm, band_f, p_tilt=None)
        p_base_f = vol_probs(zz, sm, band_f, p_tilt=base)
        p_vol_a = vol_probs(zz, sm, band_a, p_tilt=None)
        p_base_a = vol_probs(zz, sm, band_a, p_tilt=base)
        rec = {
            't': t, 'ret': float(w.at[t, 'ret']), 'close': float(w.at[t, 'close']),
            'sm': sm, 's20': s20, 'band_ad': band_a, 'base': base, 'ncal': len(calz),
            'mc': w.at[t, 'mc'] if 'mc' in w.columns else np.nan,
            'clk': w.at[t, 'clk'] if 'clk' in w.columns else np.nan,
            'ze': float(w.at[t, 'ze']) if pd.notna(w.at[t, 'ze']) else np.nan,
            'zp': float(w.at[t, 'zp']) if pd.notna(w.at[t, 'zp']) else np.nan,
            'q80': conf_q(calz['ze'].values, 0.8),
            'q90': conf_q(calz['zp'].values, 0.9),
        }
        rec.update({
            'cf0': clim_f[0], 'cf1': clim_f[1], 'cf2': clim_f[2],
            'ca0': clim_a[0], 'ca1': clim_a[1], 'ca2': clim_a[2],
            'vf0': p_vol_f[0], 'vf1': p_vol_f[1], 'vf2': p_vol_f[2],
            'bf0': p_base_f[0], 'bf1': p_base_f[1], 'bf2': p_base_f[2],
            'va0': p_vol_a[0], 'va1': p_vol_a[1], 'va2': p_vol_a[2],
            'ba0': p_base_a[0], 'ba1': p_base_a[1], 'ba2': p_base_a[2],
        })
        # 衰退规则：上月 clock=衰退时改用气候
        rec['rf0'] = clim_f[0] if w.at[t, 'clk'] == '衰退' else p_base_f[0]
        rec['rf1'] = clim_f[1] if w.at[t, 'clk'] == '衰退' else p_base_f[1]
        rec['rf2'] = clim_f[2] if w.at[t, 'clk'] == '衰退' else p_base_f[2]
        # 可选因子平移（固定阈值 + 收缩 50%）
        for fac in factors:
            if fac not in calz.columns or fac not in w.columns:
                rec[f'{fac}0'] = rec[f'{fac}1'] = rec[f'{fac}2'] = np.nan
                rec[f'{fac}_pdir'] = np.nan
                continue
            pdir, _ = tercile_pup(calz[fac].values, ret_cal, w.at[t, fac])
            ptilt = np.nan if not np.isfinite(pdir) else 0.5 * pdir + 0.5 * base
            pp = vol_probs(zz, sm, band_f, p_tilt=ptilt) if np.isfinite(ptilt) else p_base_f
            rec[f'{fac}0'], rec[f'{fac}1'], rec[f'{fac}2'] = pp
            rec[f'{fac}_pdir'] = pdir
        rows.append(rec)
    if not rows:
        return pd.DataFrame()
    o = pd.DataFrame(rows).set_index('t')
    o['y3f'] = classify(o['ret'].values, FIXED_BAND[h])
    o['y3a'] = classify(o['ret'].values, o['band_ad'].values)
    o['in80'] = o['ze'] <= o['q80']
    o['in90'] = o['zp'] <= o['q90']
    o['w80'] = 2 * o['q80'] * o['s20']
    o['w90'] = 2 * o['q90'] * o['s20']
    return o


def current_point(d, h, factors=None, min_cal=MIN_CAL, pref_cal=PREF_CAL):
    """以最后一根已收盘 K 线为基准，给出当前三分类与区间（无未来收益）。"""
    factors = factors or []
    w = weekly_frame(d, h, phase=0)
    # 把“最后一日”并进周样本（与指数 now() 相同），若已在周网格上则不去重后就是它
    last = d.index[-1]
    if last not in w.index:
        # 用日度最后一行构造与 weekly_frame 相同的字段（ret 为空）
        row = d.iloc[[-1]].copy()
        row['ret'] = np.nan
        row['end'] = np.nan
        row['up'] = np.nan
        row['dn'] = np.nan
        row['s20'] = row['vol20'] * np.sqrt(h / 252.0)
        row['sm'] = row['mix'] * np.sqrt(h / 252.0)
        row['ze'] = np.nan
        row['zm'] = np.nan
        row['zp'] = np.nan
        row['band_ad'] = 0.5 * row['sm']
        w = pd.concat([w, row])
    t = w.index[-1]
    # 已结算：严格早于 t 至少 h 个交易日。用日度索引算 gap。
    day_idx = d.index
    # 找到 t 在日度中的位置，校准样本只用 date <= t 且未来 h 日已实现，即 date <= t 之前第 h 个交易日
    loc = day_idx.get_indexer([t], method='pad')[0]
    if loc < h + 20:
        return None
    last_settled = day_idx[loc - h]
    cal_w = w[w.index <= last_settled].dropna(subset=['zm', 'ret'])
    if len(cal_w) > pref_cal:
        cal_w = cal_w.iloc[-pref_cal:]
    if len(cal_w) < min_cal:
        return {'t': t, 'ok': False, 'ncal': len(cal_w), 'reason': f'校准样本不足({len(cal_w)}<{min_cal})'}
    zz = cal_w['zm'].values
    ret_cal = cal_w['ret'].values
    sm = float(w.at[t, 'sm'])
    s20 = float(w.at[t, 's20'])
    P0 = float(w.at[t, 'close'])
    band_f = FIXED_BAND[h]
    band_a = float(w.at[t, 'band_ad'])
    y3c_f = classify(ret_cal, band_f)
    clim_f = np.bincount(y3c_f, minlength=3).astype(float); clim_f /= clim_f.sum()
    base = float((ret_cal > 0).mean())
    p_vol = vol_probs(zz, sm, band_f, p_tilt=None)
    p_base = vol_probs(zz, sm, band_f, p_tilt=base)
    p_ad = vol_probs(zz, sm, band_a, p_tilt=base)
    qe = conf_q(cal_w['ze'].values, 0.8)
    qp = conf_q(cal_w['zp'].values, 0.9)
    out = {
        'ok': True, 't': t, 'P0': P0, 'ncal': len(cal_w),
        'sm': sm, 's20': s20, 'vol20': float(w.at[t, 'vol20']),
        'vol250': float(w.at[t, 'vol250']), 'mix': float(w.at[t, 'mix']),
        'band_fixed': band_f, 'band_ad': band_a, 'base': base,
        'clim_fixed': clim_f, 'vol_notilt': p_vol, 'vol_basetilt': p_base,
        'vol_adapt_basetilt': p_ad,
        'clk': w.at[t, 'clk'] if 'clk' in w.columns else None,
        'mc': w.at[t, 'mc'] if 'mc' in w.columns else None,
        'range80': [P0 * np.exp(-qe * s20), P0 * np.exp(qe * s20)],
        'range90': [P0 * np.exp(-qp * s20), P0 * np.exp(qp * s20)],
        'flat_band_fixed': [P0 * (1 - band_f), P0 * (1 + band_f)],
        'flat_band_ad': [P0 * (1 - band_a), P0 * (1 + band_a)],
        'q80': qe, 'q90': qp,
    }
    fac_p = {}
    for fac in factors:
        if fac not in cal_w.columns or fac not in w.columns:
            continue
        pdir, _ = tercile_pup(cal_w[fac].values, ret_cal, w.at[t, fac])
        if np.isfinite(pdir):
            ptilt = 0.5 * pdir + 0.5 * base
            fac_p[fac] = {'pdir': pdir, 'ptilt': ptilt,
                          'p3': vol_probs(zz, sm, band_f, p_tilt=ptilt)}
    out['factors'] = fac_p
    return out


def summarize_probs(o, pcols, ycol, name):
    """pcols 为 (c0,c1,c2) 气候与 (m0,m1,m2) 模型。"""
    c0, c1, c2, m0, m1, m2 = pcols
    use = o.dropna(subset=[c0, m0, ycol])
    if len(use) < 20:
        return None
    y3 = use[ycol].astype(int).values
    Pc = use[[c0, c1, c2]].values
    Pm = use[[m0, m1, m2]].values
    # 方向：用涨类概率+一半震荡 vs 0.5，或 P(ret>0)≈1-p_down-0.5*p_flat
    p_up_bin = Pm[:, 2] + 0.5 * Pm[:, 1]
    p_up_c = Pc[:, 2] + 0.5 * Pc[:, 1]
    up = (use['ret'].values > 0).astype(int)
    pred3 = Pm.argmax(1)
    predc = Pc.argmax(1)
    hit3 = float((pred3 == y3).mean())
    hit3c = float((predc == y3).mean())
    # 涨类精确率：argmax=涨 时实际为涨的比例
    mask_up = pred3 == 2
    prec_up = float((y3[mask_up] == 2).mean()) if mask_up.sum() else np.nan
    # 涨跌双边：argmax 为涨或跌时的命中
    mask_dir = pred3 != 1
    hit_ud = float((pred3[mask_dir] == y3[mask_dir]).mean()) if mask_dir.sum() else np.nan
    dir_hit = float(((p_up_bin > 0.5).astype(int) == up).mean())
    dir_hit_c = float(((p_up_c > 0.5).astype(int) == up).mean())
    out = {
        '模型': name, 'N': len(use),
        'Brier3': round(brier3(Pm, y3), 4),
        'Brier3基准': round(brier3(Pc, y3), 4),
        'Brier3技能': round(skill_of(Pm, Pc, y3), 4),
        '三分类命中': round(hit3, 3),
        '三分类基准命中': round(hit3c, 3),
        '方向命中率': round(dir_hit, 3),
        '方向基准命中': round(dir_hit_c, 3),
        '涨类精确率': None if not np.isfinite(prec_up) else round(prec_up, 3),
        '涨类预测占比': round(float(mask_up.mean()), 3),
        '涨跌双边命中': None if not np.isfinite(hit_ud) else round(hit_ud, 3),
        '涨跌预测占比': round(float(mask_dir.mean()), 3),
        '实际上涨率': round(float(up.mean()), 3),
    }
    return out


def slice_mask(o, kind):
    if kind == 'all':
        return np.ones(len(o), dtype=bool)
    if kind == '2013-2019':
        return np.asarray(o.index < '2020-01-01')
    if kind == '2020-2026':
        return np.asarray(o.index >= '2020-01-01')
    if kind.startswith('clk:'):
        return np.asarray(o['clk'] == kind.split(':', 1)[1])
    if kind.startswith('mc:'):
        return np.asarray(o['mc'] == kind.split(':', 1)[1])
    return np.ones(len(o), dtype=bool)


def block_bootstrap_skill(Pm, Pc, y3, block=12, n_boot=500, rng=None):
    """块 bootstrap 下 P(技能>0)。返回 (点估计, p_gt0 的补即单侧 p 值, 5%分位, 95%分位)。"""
    rng = rng or np.random.default_rng(42)
    n = len(y3)
    if n < block * 3:
        return np.nan, np.nan, np.nan, np.nan
    nblk = int(np.ceil(n / block))
    starts = np.arange(0, n - block + 1)
    sk = []
    for _ in range(n_boot):
        picks = rng.choice(starts, size=nblk, replace=True)
        ix = np.concatenate([np.arange(s, s + block) for s in picks])[:n]
        s = skill_of(Pm[ix], Pc[ix], y3[ix])
        if np.isfinite(s):
            sk.append(s)
    sk = np.array(sk)
    point = skill_of(Pm, Pc, y3)
    p_le0 = float((sk <= 0).mean())   # 单侧：技能≤0 的 bootstrap 比例
    return point, p_le0, float(np.quantile(sk, 0.05)), float(np.quantile(sk, 0.95))


def bh_fdr(pvals, alpha=0.1):
    """Benjamini-Hochberg，返回拒绝原假设的布尔数组。"""
    p = np.asarray(pvals, dtype=float)
    out = np.zeros(len(p), dtype=bool)
    ok = np.isfinite(p)
    if ok.sum() == 0:
        return out
    idx = np.where(ok)[0]
    order = idx[np.argsort(p[idx])]
    m = len(order)
    thresh = alpha * (np.arange(1, m + 1) / m)
    hit = p[order] <= thresh
    if hit.any():
        k = np.where(hit)[0].max()
        out[order[:k + 1]] = True
    return out
