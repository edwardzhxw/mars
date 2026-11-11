"""v1.2 当前预测。相对 v1.1 唯一采纳的改动：
若可观测（上月）增长-通胀象限为「衰退」，三分类改用气候基准；否则保持 v1.1。
区间与 3 个月 17 因子 Rapach 不变。基准 2026-11-10 收盘 3663.72。
extreme40 与库存因子已回测，未采纳，不在本脚本生效。"""
import pandas as pd, numpy as np, os, json, warnings
warnings.filterwarnings('ignore')
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index().loc['2002':'2026-11-10']
c, hi, lo = sh['close'], sh['high'], sh['low']; lr = np.log(c).diff()
v20 = lr.rolling(20).std() * np.sqrt(252); v250 = lr.rolling(250).std() * np.sqrt(252); mix = np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)
t0 = c.index[-1]; P0 = float(c.iloc[-1]); S = json.load(open(f'{R}/v1_summary.json'))['current']
M = pd.read_csv(f'{R}/monthly_panel.csv'); M['p'] = pd.PeriodIndex(M['p'], freq='M'); M = M.set_index('p')
clk_now = M['clock'].shift(1).loc['2026-10']

def cal(h):
    f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's20': v20 * np.sqrt(h / 252), 'sm': mix * np.sqrt(h / 252)})
    f['ze'] = np.log(1 + f['ret']).abs() / f['s20']; f['zm'] = np.log(1 + f['ret']) / f['sm']
    f['zp'] = np.maximum(np.log(hi.rolling(h).max().shift(-h) / c), -np.log(lo.rolling(h).min().shift(-h) / c)) / f['s20']
    return f.loc['2005':].iloc[::5].dropna().iloc[-520:]
def q(a, p): return float(np.quantile(a, min(1, np.ceil((len(a) + 1) * p) / len(a))))

out = {'版本': 'v1.2', '基准日': str(t0.date()), '基准收盘': P0, 'vol20': round(float(v20.iloc[-1]), 4),
       'vol250': round(float(v250.iloc[-1]), 4), 'vol_mix': round(float(mix.iloc[-1]), 4),
       '可观测clock(上月)': str(clk_now)}
an = pd.read_csv(f'{R}/macro_analogs.csv')
for name, h, band, p_dir, base in [('1W', 5, .015, .3 * S['daily5']['p_up'] + .7 * S['daily5']['base_up'], S['daily5']['base_up']),
                                   ('1M', 20, .03, .5 * S['macro1m']['p_up'] + .2 * S['daily20']['p_up'] + .3 * float((an['后1月%'] > 0).mean() * .3 + .7 * S['macro1m']['base_up']), S['macro1m']['base_up'])]:
    f = cal(h); s20 = float(v20.iloc[-1]) * np.sqrt(h / 252); sm = float(mix.iloc[-1]) * np.sqrt(h / 252)
    qe, qp = q(f['ze'].values, .8), q(f['zp'].values, .9)
    p_tilt = .5 * p_dir + .5 * base
    zz = f['zm'].values; dlt = -np.quantile(zz, 1 - p_tilt)
    pu = float(np.mean(zz + dlt > np.log(1 + band) / sm)); pdn = float(np.mean(zz + dlt < np.log(1 - band) / sm))
    p_raw = np.array([pdn, 1 - pu - pdn, pu])
    hist = f['ret'].dropna()
    clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()])
    if clk_now == '衰退':
        p_cal, rule = clim, 'recession_clim'
    else:
        p_cal, rule = p_raw, 'none'
    out[name] = {'h交易日': h, '三分类阈值': band, 'P(收盘高于基准)_v1方向': round(p_dir, 3), '平移用方向(收缩50%)': round(p_tilt, 3),
                 '气候基准': [round(float(x), 3) for x in clim],
                 '跌/震荡/涨(校准前)': [round(float(x), 3) for x in p_raw],
                 '校准规则': rule,
                 '跌/震荡/涨(v1.2校准后,未含事件层)': [round(float(x), 3) for x in p_cal],
                 '80%期末区间_保形': [round(P0 * np.exp(-qe * s20)), round(P0 * np.exp(qe * s20))],
                 '90%路径区间(含盘中)_保形': [round(P0 * np.exp(-qp * s20)), round(P0 * np.exp(qp * s20))],
                 '震荡带': [round(P0 * (1 - band)), round(P0 * (1 + band))]}
# 3M 仍用 17 因子（库存因子未采纳）
d = pd.read_csv(f'{R}/daily_panel.csv', parse_dates=['date']).set_index('date')
Mm = M.copy()
for col in ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp', 'credit_imp_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'ip']:
    Mm[col] = Mm[col].shift(1)
dd = d['dy_spread_pct'].resample('ME').last(); dd.index = dd.index.to_period('M'); Mm['dy_spread_pct'] = dd
F = ['m1', 'm1_chg3', 'm1m2', 'm1m2_chg3', 'm2', 'credit_imp_chg3', 'pmi', 'pmi_chg3', 'ppi', 'ppi_chg3', 'cpi', 'cpi_chg3', 'ppi_cpi', 'cn10_chg3', 'cn10_pct', 'us10_chg3', 'dy_spread_pct']
Mm = Mm.loc['2008-01':]; tnow = pd.Period('2026-10', 'M')
tr = Mm.loc[:tnow - 3].dropna(subset=['fwd3m']); up = (tr['fwd3m'] > 0).astype(int); base = up.mean(); ps = {}
for f in F:
    x = tr[f]; m = x.notna(); v = Mm.at[tnow, f]
    if pd.isna(v): continue
    qq = x[m].quantile([1 / 3, 2 / 3]).values
    sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & m
    ps[f] = round(float((up[sel].sum() + 10 * base) / (sel.sum() + 10)), 3)
out['3M'] = {'截至': '2026-10 月末数据（金融数据用 9 月）',
             'Rapach组合P(3个月后高于10月末)': round(float(np.mean(list(ps.values()))), 3),
             '基准率': round(float(base), 3), '因子数': len(ps), '各因子概率': ps}
out['事件层'] = {'1W': {'涨': -0.03, '跌': +0.03}, '1M': {'涨': -0.02, '跌': +0.02}, '说明': '美国10月CPI偏热，与 v1.1 相同'}
for name in ['1W', '1M']:
    p = np.array(out[name]['跌/震荡/涨(v1.2校准后,未含事件层)'], dtype=float)
    adj = out['事件层'][name]
    p[2] = max(0, p[2] + adj['涨']); p[0] = max(0, p[0] + adj['跌']); p = p / p.sum()
    out[name]['跌/震荡/涨(含事件层)'] = [round(float(x), 3) for x in p]
json.dump(out, open(f'{R}/v12_current.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] if k not in ('1W', '1M', '3M') else {kk: out[k][kk] for kk in out[k] if '因子' not in kk} for k in out}, ensure_ascii=False, indent=1))
print('3M P', out['3M']['Rapach组合P(3个月后高于10月末)'], 'n', out['3M']['因子数'])
