"""v1.2 第一轮：在搜到的新方法上做样本外回测（行情 + 宏观阶段）。
候选（不含已被 v1.1 否定的 HMM/ACI/ML/ERP 短期/1M 收缩）：
A. 三分类事后校准：向气候收缩、极端读数收缩、温度缩放、保序回归、衰退阶段改用气候/阶段条件分布
B. 日历/季节性：扩展窗口同月基准率、11–4 vs 5–10
C. 库存周期：统计局产成品存货同比、收入同比四阶段；PMI 原材料库存标准分、PMI 四阶段；并尝试加入 3M Rapach 组合
所有校准只使用已结算样本，工业企业经营数据滞后一个月。"""
import pandas as pd, numpy as np, os, sys, warnings, json, re
warnings.filterwarnings('ignore')
from sklearn.isotonic import IsotonicRegression
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sys.path.insert(0, B)

# ---------- 数据 ----------
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':'2026-11-10']
c = sh['close']; lr = np.log(c).diff()
v20 = lr.rolling(20).std() * np.sqrt(252)
v250 = lr.rolling(250, min_periods=120).std() * np.sqrt(252)
mix = np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
mc_obs = M['mc_regime'].shift(1); clk_obs = M['clock'].shift(1)
ENT = pd.read_csv(f'{D}/nbs_industrial_inventory.csv'); ENT['Unnamed: 0'] = pd.PeriodIndex(ENT['Unnamed: 0'], freq='M'); ENT = ENT.set_index('Unnamed: 0')
PMI = pd.read_csv(f'{D}/nbs_pmi_sub.csv'); PMI['Unnamed: 0'] = pd.PeriodIndex(PMI['Unnamed: 0'], freq='M'); PMI = PMI.set_index('Unnamed: 0')
# 企业经营数据：发布约在次月下旬，滞后 1 个月后才能用
for col in ['fg_inv_yoy', 'stock_yoy', 'rev_yoy', 'profit_yoy', 'fg_inv_chg3', 'rev_chg3']:
    if col in ENT: M[col] = ENT[col].shift(1)
M['inv_phase'] = ENT['inv_phase'].shift(1)
for col in ['pmi_new_orders', 'pmi_fg_inv', 'pmi_rm_inv', 'pmi_rm_z36', 'pmi_fg_chg3', 'pmi_no_chg3']:
    M[col] = PMI[col]   # PMI 月末当月可得
M['pmi_phase'] = PMI['pmi_phase']
phase_score = {'被动去库': 1.0, '主动补库': 0.5, '主动去库': 0.0, '被动补库': -1.0}
M['inv_phase_score'] = M['inv_phase'].map(phase_score)
M['pmi_phase_score'] = M['pmi_phase'].map(phase_score)

def b3(P, y):
    Y = np.eye(3)[y]; return float(np.mean(np.sum((P - Y) ** 2, 1)))
def skill(P, C, y):
    bc = b3(C, y); return np.nan if bc == 0 else 1 - b3(P, y) / bc
def brier_up(p, y):
    return float(np.mean((p - y) ** 2))
def apply_T(P, T):
    z = np.log(np.clip(P, 1e-6, 1.0)); z = z / T; z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z); return e / e.sum(axis=-1, keepdims=True)
def fit_T(P, y, grid=np.linspace(0.5, 3.0, 26)):
    if len(y) < 40: return 1.0
    best, bestT = 1e9, 1.0
    for T in grid:
        s = b3(apply_T(P, T), y)
        if s < best: best, bestT = s, T
    return float(bestT)
def shrink(P, C, lam):
    return (1 - lam) * P + lam * C
def iso_flat(Ptr, ytr, Pnew):
    if len(ytr) < 80: return Pnew.copy()
    ir = IsotonicRegression(out_of_bounds='clip')
    ir.fit(Ptr[:, 1], (ytr == 1).astype(float))
    x = Pnew[:, 1] if Pnew.ndim == 2 else np.array([Pnew[1]])
    pf = np.clip(ir.predict(x), 0.01, 0.98)
    if Pnew.ndim == 1:
        pf = float(np.asarray(pf).reshape(-1)[0]); rest = 1 - pf; s = Pnew[0] + Pnew[2]
        return np.array([rest * Pnew[0] / max(s, 1e-9), pf, rest * Pnew[2] / max(s, 1e-9)])
    rest = 1 - pf; s = Pnew[:, 0] + Pnew[:, 2]
    return np.column_stack([rest * Pnew[:, 0] / s, pf, rest * Pnew[:, 2] / s])

def zframe(h):
    f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's': mix * np.sqrt(h / 252), 'vol': mix})
    f['z'] = np.log(1 + f['ret']) / f['s']
    return f.loc['2005':].iloc[::5]

def vol3_row(t, h, band, p_tilt, f, vol=None, mask=None, N=520):
    gap_days = int(h * 1.5) + 2
    cal = f.loc[:t - pd.Timedelta(days=gap_days)].dropna(subset=['z'])
    if mask is not None:
        m = mask.reindex(cal.index).fillna(False)
        cal2 = cal[m.values]
        if len(cal2) >= 40: cal = cal2
        elif len(cal2) >= 16: cal = cal2
    cal = cal.iloc[-N:]
    vv = (vol if vol is not None else mix)
    s = float(vv.loc[:t].iloc[-1]) * np.sqrt(h / 252)
    zz = cal['z'].values
    d = 0.0
    if p_tilt is not None:
        d = -np.quantile(zz, 1 - p_tilt)
    pu = float(np.mean(zz + d > np.log(1 + band) / s)); pdn = float(np.mean(zz + d < np.log(1 - band) / s))
    pf = 1 - pu - pdn
    if pf < 0:  # 数值边界
        pu += pf / 2; pdn += pf / 2; pf = 0
    hist = cal['ret'].dropna()
    clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()], dtype=float)
    return np.array([pdn, pf, pu], dtype=float), clim

# ---------- 构造 v1.1 周样本三分类（1 周 / 1 月）----------
r5 = pd.read_csv(f'{R}/r1_daily5_oos.csv', parse_dates=['t']).set_index('t')
r20 = pd.read_csv(f'{R}/v1_daily_oos.csv', parse_dates=['t']).set_index('t')

def build_weekly(r, h, band, dir_shrink):
    f = zframe(h)
    rows = []
    for t, rec in r.iterrows():
        if pd.isna(rec['y']) or t not in mix.index: continue
        p_dir = dir_shrink * rec['p_up'] + (1 - dir_shrink) * rec['base']
        p_tilt = .5 * p_dir + .5 * rec['base']
        P, C = vol3_row(t, h, band, p_tilt, f)
        P0, _ = vol3_row(t, h, band, None, f)  # 无平移
        per = t.to_period('M')
        rows.append({
            't': t, 'y': rec['y'], 'y3': 2 if rec['y'] > band else (0 if rec['y'] < -band else 1),
            'p_dir': p_dir, 'p_tilt': p_tilt, 'base': rec['base'],
            'pv': P, 'pv0': P0, 'pc': C,
            'mc': mc_obs.get(per, np.nan), 'clk': clk_obs.get(per, np.nan),
            'vol': float(mix.loc[:t].iloc[-1]), 'month': t.month, 'year': t.year,
        })
    return pd.DataFrame(rows).set_index('t')

print('building 1W / 1M weekly v1.1 probabilities ...')
W1 = build_weekly(r5, 5, .015, .3)
W2 = build_weekly(r20, 20, .03, 1.0)
print('N 1W', len(W1), '1M', len(W2), '1W skill vol+tilt', round(skill(np.stack(W1['pv']), np.stack(W1['pc']), W1['y3'].astype(int)), 4))

# Mondrian：同宏观阶段 / 同波动率三分位 / 同日历月 的条件 z 分布（无平移，先看分布本身）
def build_mondrian(r, h, band, dir_shrink):
    f = zframe(h)
    # 预先给每周样本打波动率三分位（用当时已实现的 mix 历史分位）
    out = []
    vols = mix.loc['2005':]
    for t, rec in r.iterrows():
        if pd.isna(rec['y']): continue
        p_dir = dir_shrink * rec['p_up'] + (1 - dir_shrink) * rec['base']
        p_tilt = .5 * p_dir + .5 * rec['base']
        per = t.to_period('M'); clk = clk_obs.get(per, np.nan)
        histv = vols.loc[:t].dropna().iloc[-750:]
        terc = 1 if len(histv) < 200 else int(pd.qcut(histv, 3, labels=False, duplicates='drop').iloc[-1])
        # masks on zframe index
        clk_mask = pd.Series({tt: (clk_obs.get(tt.to_period('M'), None) == clk) for tt in f.index[:f.index.get_indexer([t], method='pad')[0] + 1]}) if pd.notna(clk) else None
        # cheaper masks:
        fclk = pd.Series([clk_obs.get(tt.to_period('M'), np.nan) == clk for tt in f.index], index=f.index) if pd.notna(clk) else None
        # vol tercile mask: historical vol tercile at each past t vs current terc
        # use rolling 750d tercile of mix
        P_clk, C = vol3_row(t, h, band, p_tilt, f, mask=fclk)
        fmon = pd.Series(f.index.month == t.month, index=f.index)
        P_mon, _ = vol3_row(t, h, band, p_tilt, f, mask=fmon)
        out.append({'t': t, 'p_clk': P_clk, 'p_mon': P_mon, 'terc': terc, 'clk': clk})
    return pd.DataFrame(out).set_index('t')

# 波动率三分位 mask 单独做一次（避免过慢：用 mix 的历史分位序列）
def vol_tercile_series():
    s = mix.copy(); terc = pd.Series(index=s.index, dtype=float)
    # 滚动 750 日分位，每 5 日更新即可
    rnk = s.rolling(750, min_periods=200).rank(pct=True)
    terc = np.floor(rnk * 3).clip(0, 2)
    return terc

TERC = vol_tercile_series()

def build_mondrian_fast(base_df, h, band, r, dir_shrink):
    f = zframe(h)
    fterc = TERC.reindex(f.index).ffill()
    rows = []
    for t, rec in r.iterrows():
        if t not in base_df.index: continue
        p_tilt = base_df.at[t, 'p_tilt']
        clk = base_df.at[t, 'clk']
        cur_terc = TERC.loc[:t].dropna().iloc[-1] if t in TERC.index or True else np.nan
        cur_terc = TERC.loc[:t].dropna().iloc[-1]
        fclk = pd.Series([clk_obs.get(tt.to_period('M'), np.nan) == clk for tt in f.index], index=f.index) if pd.notna(clk) else None
        fvol = (fterc == cur_terc)
        fmon = pd.Series(f.index.month == t.month, index=f.index)
        P_clk, _ = vol3_row(t, h, band, p_tilt, f, mask=fclk)
        P_vol, _ = vol3_row(t, h, band, p_tilt, f, mask=fvol)
        P_mon, _ = vol3_row(t, h, band, p_tilt, f, mask=fmon)
        rows.append({'t': t, 'p_clk': P_clk, 'p_vol': P_vol, 'p_mon': P_mon})
    return pd.DataFrame(rows).set_index('t')

print('building Mondrian variants (may take a bit) ...')
MD1 = build_mondrian_fast(W1, 5, .015, r5, .3)
MD2 = build_mondrian_fast(W2, 20, .03, r20, 1.0)
W1 = W1.join(MD1); W2 = W2.join(MD2)

# ---------- 事后校准（扩展窗口，按期限留出重叠缺口）----------
def walk_calibrate(df, h):
    gap = max(1, h // 5)
    Pv = np.stack(df['pv']); Pc = np.stack(df['pc']); y = df['y3'].astype(int).values
    n = len(df)
    methods = {k: np.zeros((n, 3)) for k in
               ['v11', 'shrink20', 'shrink30', 'shrink40', 'shrink50',
                'extreme40', 'temp', 'isotonic', 'recession_clim', 'recession_shrink60', 'clk_cond']}
    methods['v11'] = Pv
    Ts = np.full(n, np.nan)
    for i in range(n):
        tr = slice(0, max(0, i - gap))
        Ptr, ytr, Ctr = Pv[tr], y[tr], Pc[tr]
        p, c = Pv[i], Pc[i]
        clk = df['clk'].iloc[i]
        for lam, name in [(0.2, 'shrink20'), (0.3, 'shrink30'), (0.4, 'shrink40'), (0.5, 'shrink50')]:
            methods[name][i] = shrink(p, c, lam)
        # 极端读数才收缩：P(震荡)<35% 或 >65%
        if p[1] < 0.35 or p[1] > 0.65:
            methods['extreme40'][i] = shrink(p, c, 0.4)
        else:
            methods['extreme40'][i] = p
        if ytr.size >= 80:
            T = fit_T(Ptr, ytr); Ts[i] = T
            methods['temp'][i] = apply_T(p, T)
            methods['isotonic'][i] = iso_flat(Ptr, ytr, p)
        else:
            methods['temp'][i] = p; methods['isotonic'][i] = p
        # 衰退：改用气候，或更强收缩
        if clk == '衰退':
            methods['recession_clim'][i] = c
            methods['recession_shrink60'][i] = shrink(p, c, 0.6)
        else:
            methods['recession_clim'][i] = p
            methods['recession_shrink60'][i] = p
        # 阶段条件气候：该阶段历史频率替换气候后做 40% 收缩
        if ytr.size >= 80 and pd.notna(clk):
            m = (df['clk'].iloc[tr] == clk).values
            if m.sum() >= 20:
                fr = np.bincount(ytr[m], minlength=3) / m.sum()
                methods['clk_cond'][i] = shrink(p, fr, 0.4)
            else:
                methods['clk_cond'][i] = shrink(p, c, 0.4)
        else:
            methods['clk_cond'][i] = p
    # Mondrian 原始概率
    for col, name in [('p_clk', 'mondrian_clk'), ('p_vol', 'mondrian_vol'), ('p_mon', 'mondrian_month')]:
        if col in df:
            methods[name] = np.stack(df[col])
    methods['Ts'] = Ts
    return methods, y, Pc

def eval_methods(name, df, methods, y, Pc, h):
    rec = []
    groups = [('全', np.ones(len(df), bool))]
    groups += [('2013-19', df.index.year < 2020), ('2020-26', df.index.year >= 2020)]
    for k in ['宽货币宽信用', '宽货币紧信用', '紧货币宽信用', '紧货币紧信用']:
        groups.append((k, df['mc'].values == k))
    for k in ['复苏', '过热', '滞胀', '衰退']:
        groups.append((k, df['clk'].values == k))
    # 按预测震荡概率分档（校准诊断）
    pflat = methods['v11'][:, 1]
    groups += [('预测震荡<35%', pflat < 0.35), ('预测震荡35-65%', (pflat >= 0.35) & (pflat <= 0.65)), ('预测震荡>65%', pflat > 0.65)]
    for g, m in groups:
        if m.sum() < 12: continue
        bc = b3(Pc[m], y[m])
        row = {'对象': name, '分组': g, 'N': int(m.sum())}
        for k, P in methods.items():
            if k == 'Ts': continue
            row[f'技能_{k}'] = round(skill(P[m], Pc[m], y[m]), 4)
        rec.append(row)
    return pd.DataFrame(rec)

print('walk-forward calibration 1W ...')
M1, y1, C1 = walk_calibrate(W1, 5)
E1 = eval_methods('1W', W1, M1, y1, C1, 5)
print('walk-forward calibration 1M ...')
M2, y2, C2 = walk_calibrate(W2, 20)
E2 = eval_methods('1M', W2, M2, y2, C2, 20)
E = pd.concat([E1, E2], ignore_index=True)
E.to_csv(f'{R}/r3_calib_skill.csv', index=False)
print(E[E['分组'].isin(['全', '2013-19', '2020-26', '衰退', '预测震荡<35%', '预测震荡>65%'])].to_string())

# 可靠性表（v1.1 vs shrink40 vs isotonic vs temp）
def reliability(df, methods, y, bins=(0, .35, .5, .65, 1), col=1, label='flat'):
    rec = []
    for name, P in methods.items():
        if name == 'Ts': continue
        x = P[:, col]
        for a, b in zip(bins[:-1], bins[1:]):
            m = (x >= a) & (x < b) if b < 1 else (x >= a) & (x <= b)
            if m.sum() < 15: continue
            rec.append({'方法': name, '档': f'{a:.2f}-{b:.2f}', 'N': int(m.sum()),
                        '预测均值': round(float(x[m].mean()), 3), '实际频率': round(float((y[m] == (1 if label=="flat" else (2 if label=="up" else 0))).mean()), 3)})
    return pd.DataFrame(rec)

Rel = pd.concat([
    reliability(W1, {k: M1[k] for k in ['v11', 'shrink40', 'extreme40', 'temp', 'isotonic', 'recession_clim']}, y1).assign(对象='1W'),
    reliability(W2, {k: M2[k] for k in ['v11', 'shrink40', 'extreme40', 'temp', 'isotonic', 'recession_clim']}, y2).assign(对象='1M'),
], ignore_index=True)
Rel.to_csv(f'{R}/r3_reliability.csv', index=False)
print('reliability\n', Rel.to_string())
print('median T 1W', np.nanmedian(M1['Ts']), '1M', np.nanmedian(M2['Ts']))

# ---------- 日历效应 ----------
def calendar_oos(px_ret_name='fwd'):
    rec, det = [], []
    # 日度：每个交易日的未来 5 日 / 20 日，用扩展窗口同月或冬夏基准
    d = pd.DataFrame({'ret5': c.shift(-5) / c - 1, 'ret20': c.shift(-20) / c - 1, 'month': c.index.month}, index=c.index).loc['2005':'2026-11-10']
    # 周采样评估，避免重叠夸大
    for h, col, band, start in [(5, 'ret5', .015, '2013-01-01'), (20, 'ret20', .03, '2013-01-01')]:
        w = d.iloc[::5].dropna(subset=[col])
        w = w.loc[start:]
        p_month, p_season, p_base = [], [], []
        for t, row in w.iterrows():
            hist = d.loc[:t - pd.Timedelta(days=int(h * 1.5) + 2), [col, 'month']].dropna()
            base = (hist[col] > 0).mean()
            same = hist[hist['month'] == row['month'], col] if False else hist.loc[hist['month'] == row['month'], col]
            winter = row['month'] in (11, 12, 1, 2, 3, 4)
            seas = hist.loc[hist['month'].isin([11, 12, 1, 2, 3, 4] if winter else [5, 6, 7, 8, 9, 10]), col]
            p_m = (same > 0).mean() if len(same) >= 24 else base
            p_s = (seas > 0).mean() if len(seas) >= 40 else base
            p_month.append(p_m); p_season.append(p_s); p_base.append(base)
            det.append({'h': h, 't': t, 'y': row[col], 'p_month': p_m, 'p_season': p_s, 'p_base': base, 'month': row['month']})
        y = (w[col] > 0).astype(int).values
        pm, ps, pb = np.array(p_month), np.array(p_season), np.array(p_base)
        def sk(p, b, y):
            bb = brier_up(b, y); return 1 - brier_up(p, y) / bb
        rec.append({'期限': h, 'N': len(w), '技能_同月基准': round(sk(pm, pb, y), 4),
                    '技能_冬夏': round(sk(ps, pb, y), 4),
                    '2013-19_同月': round(sk(pm[w.index.year < 2020], pb[w.index.year < 2020], y[w.index.year < 2020]), 4),
                    '2020-26_同月': round(sk(pm[w.index.year >= 2020], pb[w.index.year >= 2020], y[w.index.year >= 2020]), 4),
                    '2013-19_冬夏': round(sk(ps[w.index.year < 2020], pb[w.index.year < 2020], y[w.index.year < 2020]), 4),
                    '2020-26_冬夏': round(sk(ps[w.index.year >= 2020], pb[w.index.year >= 2020], y[w.index.year >= 2020]), 4)})
    return pd.DataFrame(rec), pd.DataFrame(det)

print('calendar OOS ...')
Cal, CalDet = calendar_oos()
Cal.to_csv(f'{R}/r3_calendar_oos.csv', index=False)
CalDet.to_csv(f'{R}/r3_calendar_detail.csv', index=False)
print(Cal.to_string())
# 全样本描述（只作背景，不作采纳依据）
desc = []
dd = pd.DataFrame({'ret20': (c.shift(-20) / c - 1), 'ret5': (c.shift(-5) / c - 1)}, index=c.index).loc['2005':'2026-11-10']
for h, col in [(5, 'ret5'), (20, 'ret20')]:
    x = dd[col].dropna().iloc[::5]
    for m in range(1, 13):
        z = x[x.index.month == m]
        desc.append({'h': h, '月': m, 'N': len(z), '上涨率': round((z > 0).mean(), 3), '均收益': round(z.mean(), 4)})
Desc = pd.DataFrame(desc); Desc.to_csv(f'{R}/r3_calendar_insample.csv', index=False)

# 把同月基准并入 1W/1M 方向平移，看三分类是否变好（扩展窗口，已在 CalDet）
def merge_calendar_tilt(df, h, band, caldet):
    sub = caldet[caldet['h'] == h].set_index('t')
    f = zframe(h)
    recP = []
    for t, row in df.iterrows():
        if t not in sub.index:
            recP.append(row['pv']); continue
        p_month = sub.at[t, 'p_month']
        # 方向改为 0.5*原方向 + 0.5*同月基准，再按 v1.1 规则收缩 50% 后平移
        p_dir = .5 * row['p_dir'] + .5 * p_month
        p_tilt = .5 * p_dir + .5 * row['base']
        P, _ = vol3_row(t, h, band, p_tilt, f)
        recP.append(P)
    return np.stack(recP)

print('calendar tilt into three-class ...')
Pcal1 = merge_calendar_tilt(W1, 5, .015, CalDet)
Pcal2 = merge_calendar_tilt(W2, 20, .03, CalDet)
cal3 = pd.DataFrame([
    {'对象': '1W', '技能_v11': round(skill(np.stack(W1['pv']), C1, y1), 4), '技能_同月平移': round(skill(Pcal1, C1, y1), 4),
     '2013-19_同月平移': round(skill(Pcal1[W1.index.year < 2020], C1[W1.index.year < 2020], y1[W1.index.year < 2020]), 4),
     '2020-26_同月平移': round(skill(Pcal1[W1.index.year >= 2020], C1[W1.index.year >= 2020], y1[W1.index.year >= 2020]), 4)},
    {'对象': '1M', '技能_v11': round(skill(np.stack(W2['pv']), C2, y2), 4), '技能_同月平移': round(skill(Pcal2, C2, y2), 4),
     '2013-19_同月平移': round(skill(Pcal2[W2.index.year < 2020], C2[W2.index.year < 2020], y2[W2.index.year < 2020]), 4),
     '2020-26_同月平移': round(skill(Pcal2[W2.index.year >= 2020], C2[W2.index.year >= 2020], y2[W2.index.year >= 2020]), 4)},
])
# 分宏观阶段
cal_rg = []
for obj, Pnew, df, y, C in [('1W', Pcal1, W1, y1, C1), ('1M', Pcal2, W2, y2, C2)]:
    for k in ['复苏', '过热', '滞胀', '衰退']:
        m = df['clk'].values == k
        if m.sum() < 12: continue
        cal_rg.append({'对象': obj, '阶段': k, 'N': int(m.sum()), '技能_v11': round(skill(np.stack(df['pv'])[m], C[m], y[m]), 4),
                       '技能_同月平移': round(skill(Pnew[m], C[m], y[m]), 4)})
cal3.to_csv(f'{R}/r3_calendar_tilt3.csv', index=False)
pd.DataFrame(cal_rg).to_csv(f'{R}/r3_calendar_tilt3_regime.csv', index=False)
print(cal3.to_string()); print(pd.DataFrame(cal_rg).to_string())

# ---------- 库存周期：1M/3M 方向 ----------
print('inventory cycle direction tests ...')
Mm = M.copy()
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
# 已在上面把库存/PMI 对好
INV_F = ['fg_inv_yoy', 'fg_inv_chg3', 'rev_yoy', 'pmi_rm_inv', 'pmi_rm_z36', 'pmi_fg_inv', 'inv_phase_score', 'pmi_phase_score']
F17 = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3', 'dy_spread_pct']
# 宏观层已对 m1 等做了与 12_round2 相同的滞后？ monthly_panel 里这些是同期值，Rapach 脚本会再 shift。库存我已经 shift 过企业经营，PMI 不 shift。
# 为与 Rapach 一致：对原 17 因子中需滞后的再 shift（库存不再二次滞后）
LAG = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']
for col in LAG:
    if col in Mm: Mm[col] = Mm[col].shift(1)
Mm = Mm.loc['2008-01':]

def rapach(df, facs, y, gap, k=10, window=None, start=pd.Period('2014-01', 'M'), min_train=60):
    rec = []
    for i, t in enumerate(df.index):
        if t < start: continue
        tr = df.iloc[:max(0, i - gap)].dropna(subset=[y])
        if window: tr = tr.iloc[-window:]
        if len(tr) < min_train or pd.isna(df.at[t, y]): continue
        up = (tr[y] > 0).astype(int); base = up.mean(); ps = []
        for f in facs:
            if f not in tr or pd.isna(df.at[t, f]): continue
            x = tr[f]; m = x.notna();
            if m.sum() < min_train // 2: continue
            qq = x[m].quantile([1 / 3, 2 / 3]).values; v = df.at[t, f]
            sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & m
            ps.append((up[sel].sum() + k * base) / (sel.sum() + k))
        if not ps: continue
        rec.append({'t': t, 'p': float(np.mean(ps)), 'base': float(base), 'y': df.at[t, y],
                    'clk': clk_obs.get(t, np.nan), 'mc': mc_obs.get(t, np.nan), 'n': len(ps)})
    return pd.DataFrame(rec).set_index('t')

def score_dir(r, name):
    y = (r['y'] > 0).astype(int).values; p, b = r['p'].values, r['base'].values
    out = {'模型': name, 'N': len(r), 'Brier技能': round(1 - brier_up(p, y) / brier_up(b, y), 4),
           '命中': round(((p > .5).astype(int) == y).mean(), 3), '基准命中': round(((b > .5).astype(int) == y).mean(), 3)}
    for sub, m in [('2014-19', r.index.year < 2020), ('2020-26', r.index.year >= 2020)]:
        if m.sum() < 12: continue
        out[f'{sub}技能'] = round(1 - brier_up(p[m], y[m]) / brier_up(b[m], y[m]), 4)
    for k in ['复苏', '过热', '滞胀', '衰退']:
        m = r['clk'].values == k
        if m.sum() < 10: continue
        out[f'{k}技能'] = round(1 - brier_up(p[m], y[m]) / brier_up(b[m], y[m]), 4)
    return out

rows = []
# 单因子等权组合里的“只有库存”
for y, gap, lab in [('fwd1m', 1, '1M'), ('fwd3m', 3, '3M')]:
    r17 = rapach(Mm, F17, y, gap)
    rows.append(score_dir(r17, f'{lab}_Rapach17'))
    for extra, lab2 in [(['pmi_rm_z36'], 'rmz'), (['fg_inv_yoy'], 'fgyoy'), (['inv_phase_score'], 'invphase'),
                        (['pmi_phase_score'], 'pmiphase'), (['pmi_rm_z36', 'fg_inv_yoy'], 'rmz+fg'),
                        (['pmi_rm_z36', 'pmi_phase_score'], 'rmz+pmiphase')]:
        r = rapach(Mm, F17 + extra, y, gap)
        rows.append(score_dir(r, f'{lab}_Rapach17+{lab2}'))
    # 只用库存因子
    for facs, lab2 in [(['pmi_rm_z36'], 'only_rmz'), (['fg_inv_yoy'], 'only_fgyoy'),
                       (['inv_phase_score'], 'only_invphase'), (['pmi_phase_score'], 'only_pmiphase'),
                       (['pmi_rm_z36', 'fg_inv_yoy', 'inv_phase_score', 'pmi_phase_score'], 'only_allinv')]:
        r = rapach(Mm, facs, y, gap)
        if len(r) >= 40: rows.append(score_dir(r, f'{lab}_{lab2}'))

InvS = pd.DataFrame(rows)
InvS.to_csv(f'{R}/r3_inventory_direction.csv', index=False)
print(InvS.to_string())

# 阶段样本描述（全样本，作背景）+ 扩展窗口阶段频率作为 P(up)
phase_rows = []
for y, lab, gap in [('fwd1m', '1M', 1), ('fwd3m', '3M', 3)]:
    for col, pname in [('inv_phase', 'NBS四阶段'), ('pmi_phase', 'PMI四阶段')]:
        rec = []
        for i, t in enumerate(Mm.index):
            if t < pd.Period('2014-01', 'M'): continue
            if pd.isna(Mm.at[t, y]) or pd.isna(Mm.at[t, col]): continue
            tr = Mm.iloc[:max(0, i - gap)].dropna(subset=[y, col])
            cur = Mm.at[t, col]
            same = tr[tr[col] == cur][y]
            base = (tr[y] > 0).mean()
            p = ((same > 0).sum() + 10 * base) / (len(same) + 10) if len(same) else base
            rec.append({'t': t, 'p': p, 'base': base, 'y': Mm.at[t, y], 'phase': cur,
                        'clk': clk_obs.get(t, np.nan), 'mc': mc_obs.get(t, np.nan)})
        r = pd.DataFrame(rec).set_index('t')
        rows_ph = score_dir(r, f'{lab}_{pname}频率')
        phase_rows.append(rows_ph)
        # 各阶段实现
        for g, part in r.groupby('phase'):
            yy = (part['y'] > 0).astype(int)
            phase_rows.append({'模型': f'{lab}_{pname}_{g}', 'N': len(part), '实际上涨率': round(yy.mean(), 3),
                               '均收益': round(part['y'].mean(), 4)})
PhS = pd.DataFrame(phase_rows)
PhS.to_csv(f'{R}/r3_inventory_phase_oos.csv', index=False)
print(PhS.to_string())

# 当前读数
now = {
    'fg_inv_yoy_2026-09(滞后后用于11月预测的是9月)': float(ENT['fg_inv_yoy'].loc['2026-09']),
    'inv_phase_2026-09': str(ENT['inv_phase'].loc['2026-09']),
    'pmi_rm_inv_2026-10': float(PMI['pmi_rm_inv'].loc['2026-10']),
    'pmi_rm_z36_2026-10': float(PMI['pmi_rm_z36'].loc['2026-10']),
    'pmi_phase_2026-10': str(PMI['pmi_phase'].loc['2026-10']),
}
json.dump(now, open(f'{R}/r3_current_cycle.json', 'w'), ensure_ascii=False, indent=1)
print('current', now)
print('DONE round1')
