"""构建月度面板与日度因子。所有宏观数据按发布滞后对齐（避免前视偏差）。"""
import pandas as pd, numpy as np, os, re
B = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(B, '..', 'data'); R = os.path.join(B, 'results')

def ym(s):
    m = re.match(r'(\d{4})年(\d{2})月', str(s)); return pd.Period(f'{m.group(1)}-{m.group(2)}', 'M')

# ---------- 日度行情 ----------
sh = pd.read_csv(f'{D}/sh_index_daily_em.csv', parse_dates=['date']).set_index('date').sort_index()
sh = sh[sh.index <= '2026-11-10']            # v1.1：11-10 已替换为全日收盘（新浪，3663.72）
sh = sh[sh.index >= '2002-01-01']
px = sh['close']; amt = sh['amount']
d = pd.DataFrame({'close': px, 'amount': amt})
d['ret1'] = px.pct_change()
d['fwd20'] = px.shift(-20) / px - 1
d['fwd5'] = px.shift(-5) / px - 1
d['fwd_max20'] = px[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1) / px - 1
d['fwd_min20'] = px[::-1].rolling(20, min_periods=1).min()[::-1].shift(-1) / px - 1
d['mom20'] = px / px.shift(20) - 1
d['mom60'] = px / px.shift(60) - 1
d['mom120'] = px / px.shift(120) - 1
d['ma_trend'] = (px > px.rolling(120).mean()).astype(float) * 2 - 1     # 收盘在 MA120 上方=+1
d['dist_ma60'] = px / px.rolling(60).mean() - 1
d['vol20'] = d['ret1'].rolling(20).std() * np.sqrt(252)
d['vol_pct'] = d['vol20'].rolling(750, min_periods=250).rank(pct=True)
d['amt_ratio'] = np.log(amt.rolling(20).mean() / amt.rolling(250).mean())   # 异常成交（换手）
d['amt_chg'] = np.log(amt.rolling(5).mean() / amt.rolling(20).mean())

# 融资余额（沪+深）
ms = pd.read_csv(f'{D}/margin_sh.csv', parse_dates=['日期']).set_index('日期')['融资余额']
mz = pd.read_csv(f'{D}/margin_sz.csv', parse_dates=['日期']).set_index('日期')['融资余额']
mar = pd.concat([ms, mz], axis=1).sort_index().ffill().sum(axis=1, min_count=2)
mar = mar.reindex(d.index).ffill(limit=5)
d['margin_chg20'] = np.log(mar / mar.shift(20))
d['margin_rel'] = d['margin_chg20'] - np.log(px / px.shift(20))     # 融资相对价格的增速

# 股息率与10Y国债：股债利差
gx = pd.read_csv(f'{D}/a_gxl_lg.csv', parse_dates=['日期']).set_index('日期')['股息率']
bd = pd.read_csv(f'{D}/bond_cn_us_rate.csv', parse_dates=['日期']).set_index('日期')
cn10 = bd['中国国债收益率10年']; us10 = bd['美国国债收益率10年']
d['dy'] = gx.reindex(d.index).ffill(limit=5)
d['cn10'] = cn10.reindex(d.index).ffill(limit=10)
d['us10'] = us10.reindex(d.index).ffill(limit=10)
d['dy_spread'] = d['dy'] - d['cn10']
d['dy_spread_pct'] = d['dy_spread'].rolling(1250, min_periods=500).rank(pct=True)   # 5年滚动分位
d['cn10_chg60'] = d['cn10'] - d['cn10'].shift(60)
d['us10_chg20'] = d['us10'] - d['us10'].shift(20)
# HS300 PE（月度）-> ERP = 1/PE - 10Y
pe = pd.read_csv(f'{D}/hs300_pe_lg.csv', parse_dates=['日期']).set_index('日期')['滚动市盈率']
d['pe300'] = pe.reindex(d.index, method='ffill')
d['erp'] = 100 / d['pe300'] - d['cn10']
d['erp_pct'] = d['erp'].rolling(1250, min_periods=500).rank(pct=True)
d['pe_pct'] = d['pe300'].rolling(1250, min_periods=500).rank(pct=True)
# 外部
spx = pd.read_csv(f'{D}/spx.csv', parse_dates=['date']).set_index('date')['close']
brent = pd.read_csv(f'{D}/brent.csv', parse_dates=['date']).set_index('date')['close']
d['spx_mom20'] = (spx / spx.shift(20) - 1).reindex(d.index, method='ffill')
d['brent_mom20'] = (brent / brent.shift(20) - 1).reindex(d.index, method='ffill')
# 板块（上证行业指数）用于指数 vs 板块分离
for nm in ['energy_index', 'financials', 'it', 'consumer', 'materials']:
    s = pd.read_csv(f'{D}/{nm}.csv', parse_dates=['date']).set_index('date')['close']
    d[f'{nm}_fwd20'] = (s.shift(-20) / s - 1).reindex(d.index)
    d[f'{nm}_ret20'] = (s / s.shift(20) - 1).reindex(d.index)
d.to_csv(f'{R}/daily_panel.csv')

# ---------- 月度宏观 ----------
def mon(file, col, key='月份'):
    x = pd.read_csv(f'{D}/{file}.csv'); x['p'] = x[key].map(ym); return x.set_index('p')[col].sort_index()
M = pd.DataFrame({
 'm1': mon('money_supply', '货币(M1)-同比增长'), 'm2': mon('money_supply', '货币和准货币(M2)-同比增长'),
 'pmi': mon('pmi', '制造业-指数'), 'cpi': mon('cpi', '全国-同比增长'), 'ppi': mon('ppi', '当月同比增长'),
 'loans': mon('new_credit', '当月')})
g = pd.read_csv(f'{D}/gyzjz.csv'); g['p'] = g['月份'].map(ym); M['ip'] = g.set_index('p')['同比增长']
M = M.sort_index()
M['loans12'] = M['loans'].rolling(12).sum()
M['credit_imp'] = M['loans12'] / M['loans12'].shift(12) - 1            # 信贷脉冲代理：12个月新增贷款同比
M['credit_imp_chg3'] = M['credit_imp'] - M['credit_imp'].shift(3)
M['m1_chg3'] = M['m1'] - M['m1'].shift(3); M['m1m2'] = M['m1'] - M['m2']; M['m1m2_chg3'] = M['m1m2'] - M['m1m2'].shift(3)
M['pmi3'] = M['pmi'].rolling(3).mean(); M['pmi_chg3'] = M['pmi3'] - M['pmi3'].shift(3)
M['ppi_chg3'] = M['ppi'] - M['ppi'].shift(3); M['cpi_chg3'] = M['cpi'] - M['cpi'].shift(3)
M['ppi_cpi'] = M['ppi'] - M['cpi']
# 10Y（月末）
cn10m = cn10.resample('ME').last(); cn10m.index = cn10m.index.to_period('M')
M['cn10'] = cn10m; M['cn10_chg3'] = M['cn10'] - M['cn10'].shift(3)
M['cn10_pct'] = M['cn10'].rolling(120, min_periods=36).rank(pct=True)
us10m = us10.resample('ME').last(); us10m.index = us10m.index.to_period('M'); M['us10'] = us10m
M['us10_chg3'] = M['us10'] - M['us10'].shift(3)
# 宏观阶段（同期，用于“识别”）
M['money'] = np.where(M['cn10_chg3'] < 0, '宽货币', '紧货币')
M['credit'] = np.where(M['credit_imp_chg3'] > 0, '宽信用', '紧信用')
M['mc_regime'] = M['money'] + M['credit']
M['growth'] = np.where(M['pmi_chg3'] > 0, '增长↑', '增长↓')
M['infl'] = np.where(M['ppi_chg3'] > 0, '通胀↑', '通胀↓')
M['clock'] = M['growth'].str.cat(M['infl'])
clock_map = {'增长↑通胀↓': '复苏', '增长↑通胀↑': '过热', '增长↓通胀↑': '滞胀', '增长↓通胀↓': '衰退'}
M['clock'] = M['clock'].map(clock_map)
# 指数月末与未来收益
shm = px.resample('ME').last(); shm.index = shm.index.to_period('M')
M['sh'] = shm
for h in [1, 3, 6, 12]:
    M[f'fwd{h}m'] = M['sh'].shift(-h) / M['sh'] - 1
M['ret3m_past'] = M['sh'] / M['sh'].shift(3) - 1
M.to_csv(f'{R}/monthly_panel.csv')
print(d.tail(3).T.iloc[:40]); print(M.tail(4).T)
