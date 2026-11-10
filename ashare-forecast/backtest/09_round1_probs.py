"""第一轮：三分类概率校准 + 月度层稳健性 + 预测组合。
A. 波动率条件三分类：P(涨>b)、P(跌<-b) 由“当前波动率 × 历史标准化收益经验分布”给出（只用已结算样本）。
   再用 v1 的二元 P(涨) 做位置平移（tilt），比较 Brier3。
B. v1 月度层稳健性：子样本、参数敏感性、块 bootstrap、分宏观阶段技能。
C. 预测组合（Rapach 等权组合 / 折扣 Brier 加权）对比 v1 稳定性门槛选因子。"""
import pandas as pd, numpy as np, os, sys, warnings, json
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sys.path.insert(0, B); from v1lib import stable_select, run, score
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':]
c = sh['close']; lr = np.log(c).diff(); vol20 = lr.rolling(20).std() * np.sqrt(252)
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')

def zframe(h):
    f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's': vol20 * np.sqrt(h / 252)}); f['z'] = np.log(1 + f['ret']) / f['s']
    return f.loc['2005':].iloc[::5]
Z = {h: zframe(h) for h in [5, 20, 60]}

def b3(P, y3):
    Y = np.eye(3)[y3]; return np.mean(np.sum((P - Y) ** 2, 1))
def vol3(t, h, band, p_up=None, N=520, k=0):
    """t 时刻的三分类：波动率条件 + 可选方向平移。"""
    f = Z[h]; gap_days = int(h * 1.5) + 2
    cal = f.loc[:t - pd.Timedelta(days=gap_days)].dropna().iloc[-N:]
    s = vol20.loc[:t].iloc[-1] * np.sqrt(h / 252); zz = cal['z'].values; bz = np.log(1 + band) / s; bzd = np.log(1 - band) / s
    d = 0.0
    if p_up is not None:   # 平移 δ 使 P(z+δ>0)=p_up
        d = -np.quantile(zz, 1 - p_up)
    pu = np.mean(zz + d > bz); pd_ = np.mean(zz + d < bzd); return np.array([pd_, 1 - pu - pd_, pu])

rows = []; detail = {}
# ---- 1 个月（月度宏观层 OOS）与 3 个月 ----
for name, fn, h, band in [('1M宏观层', 'v1_macro_1m_oos.csv', 20, .03), ('3M宏观层', 'v1_macro_3m_oos.csv', 60, .06)]:
    r = pd.read_csv(f'{R}/{fn}'); r['t'] = pd.PeriodIndex(r['t'], freq='M'); r = r.set_index('t')
    y3 = np.where(r['y'] > band, 2, np.where(r['y'] < -band, 0, 1))
    te = [c.loc[:p.end_time].index[-1] for p in r.index]
    P_clim = r[['c_dn3', 'c_flat3', 'c_up3']].values; P_v1 = r[['p_dn3', 'p_flat3', 'p_up3']].values
    P_vol = np.array([vol3(t, h, band) for t in te]); P_tilt = np.array([vol3(t, h, band, p) for t, p in zip(te, r['p_up'])])
    P_tilt_shr = np.array([vol3(t, h, band, .5 * p + .5 * bb) for t, p, bb in zip(te, r['p_up'], r['base'])])
    out = {'对象': name, 'N': len(r)}
    for k, P in [('气候基准', P_clim), ('v1三分类', P_v1), ('波动率条件', P_vol), ('波动率条件+v1方向', P_tilt), ('波动率条件+v1方向(收缩50%)', P_tilt_shr)]:
        out[f'Brier3_{k}'] = round(b3(P, y3), 4)
    for k in ['v1三分类', '波动率条件', '波动率条件+v1方向', '波动率条件+v1方向(收缩50%)']:
        out[f'技能_{k}'] = round(1 - out[f'Brier3_{k}'] / out['Brier3_气候基准'], 4)
    for sub, m in [('2014-2019', r.index.year < 2020), ('2020-2026', r.index.year >= 2020)]:
        for k, P in [('气候基准', P_clim), ('v1三分类', P_v1), ('波动率条件+v1方向', P_tilt)]:
            out[f'{sub}_{k}'] = round(b3(P[m], y3[m]), 4)
    rows.append(out)
    detail[name] = pd.DataFrame(np.c_[P_clim, P_v1, P_vol, P_tilt, y3], index=r.index.astype(str),
                                columns=['c_dn', 'c_fl', 'c_up', 'v_dn', 'v_fl', 'v_up', 'vc_dn', 'vc_fl', 'vc_up', 'vt_dn', 'vt_fl', 'vt_up', 'y3'])
    detail[name]['mc'] = M['mc_regime'].shift(1).reindex(r.index).values; detail[name]['clk'] = M['clock'].shift(1).reindex(r.index).values
# ---- 1 周（日度 5 日层：重跑 v1 5 日层拿到逐期概率）----
dp = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
w5 = dp[dp.index >= '2005-01-01'].iloc[::5].copy()
DF = ['mom20', 'mom60', 'mom120', 'ma_trend', 'dist_ma60', 'vol_pct', 'amt_ratio', 'amt_chg', 'margin_chg20', 'margin_rel',
      'dy_spread_pct', 'erp_pct', 'pe_pct', 'cn10_chg60', 'spx_mom20', 'us10_chg20', 'brent_mom20']
r5 = run(w5, DF, 'fwd5', pd.Timestamp('2013-01-01'), gap=1, win=156, min_train=300, band=.015)
r5.to_csv(f'{R}/r1_daily5_oos.csv')
for name, r, h, band, shrink in [('1W日度5日层', r5, 5, .015, .3), ('1M日度20日层', pd.read_csv(f'{R}/v1_daily_oos.csv', parse_dates=['t']).set_index('t'), 20, .03, 1.0)]:
    # v1 线上口径：1W 用 30% 模型 + 70% 基准
    y3 = np.where(r['y'] > band, 2, np.where(r['y'] < -band, 0, 1))
    P_clim = r[['c_dn3', 'c_flat3', 'c_up3']].values; P_mod = r[['p_dn3', 'p_flat3', 'p_up3']].values
    P_v1 = shrink * P_mod + (1 - shrink) * P_clim
    P_vol = np.array([vol3(t, h, band) for t in r.index]); P_tilt = np.array([vol3(t, h, band, shrink * p + (1 - shrink) * bb) for t, p, bb in zip(r.index, r['p_up'], r['base'])])
    out = {'对象': name, 'N': len(r)}
    for k, P in [('气候基准', P_clim), ('v1三分类', P_v1), ('波动率条件', P_vol), ('波动率条件+v1方向', P_tilt)]:
        out[f'Brier3_{k}'] = round(b3(P, y3), 4)
    for k in ['v1三分类', '波动率条件', '波动率条件+v1方向']:
        out[f'技能_{k}'] = round(1 - out[f'Brier3_{k}'] / out['Brier3_气候基准'], 4)
    for sub, m in [('2014-2019', r.index.year < 2020), ('2020-2026', r.index.year >= 2020)]:
        for k, P in [('气候基准', P_clim), ('v1三分类', P_v1), ('波动率条件+v1方向', P_tilt)]:
            out[f'{sub}_{k}'] = round(b3(P[m], y3[m]), 4)
    rows.append(out)
    dd = pd.DataFrame(np.c_[P_clim, P_v1, P_vol, P_tilt, y3], index=r.index.astype(str), columns=detail['1M宏观层'].columns[:13])
    p = r.index.to_period('M'); dd['mc'] = M['mc_regime'].shift(1).reindex(p).values; dd['clk'] = M['clock'].shift(1).reindex(p).values
    detail[name] = dd
A = pd.DataFrame(rows); A.to_csv(f'{R}/r1_three_class.csv', index=False); print(A.T.to_string())
# 分宏观阶段的 Brier3（宏观阶段回测）
rg = []
for name, dd in detail.items():
    y3 = dd['y3'].astype(int).values
    for col in ['mc', 'clk']:
        for g, m in dd.groupby(col).groups.items():
            ix = dd.index.get_indexer(m); 
            if len(ix) < 12: continue
            bc = b3(dd[['c_dn', 'c_fl', 'c_up']].values[ix].astype(float), y3[ix]); bv = b3(dd[['v_dn', 'v_fl', 'v_up']].values[ix].astype(float), y3[ix])
            bt = b3(dd[['vt_dn', 'vt_fl', 'vt_up']].values[ix].astype(float), y3[ix])
            rg.append({'对象': name, '阶段': g, 'N': len(ix), '技能_v1三分类': round(1 - bv / bc, 3), '技能_波动率条件+v1方向': round(1 - bt / bc, 3)})
RG = pd.DataFrame(rg); RG.to_csv(f'{R}/r1_three_class_by_regime.csv', index=False); print(RG.to_string())
pd.to_pickle(detail, '/tmp/r1_detail.pkl')
