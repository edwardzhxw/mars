"""从国家统计局官方接口清洗：产成品存货同比、营业收入同比、制造业PMI分项。
来源：ak.macro_china_nbs_nation → data.stats.gov.cn。工业企业经营数据按惯例滞后一个月再用。"""
import pandas as pd, numpy as np, re, os
B = os.path.dirname(os.path.abspath(__file__)); D = f'{B}/../data'; R = f'{B}/results'
os.makedirs(R, exist_ok=True)

def to_p(x):
    m = re.match(r'(\d{4})年(\d{1,2})月', str(x))
    if not m:
        m = re.match(r'(\d{4})-(\d{1,2})', str(x))
    return pd.Period(f'{m.group(1)}-{int(m.group(2)):02d}', 'M')

inv = pd.read_csv(f'{D}/nbs_industrial_enterprise_raw.csv', index_col=0)
cols = pd.PeriodIndex([to_p(c) for c in inv.columns])
inv.columns = cols
inv = inv.apply(pd.to_numeric, errors='coerce')
# 营业收入口径 2019 年起改名；2019 年主营业务收入累计增长出现 0 占位，改用营业收入
rev_old = inv.loc['主营业务收入累计增长(%)']
rev_new = inv.loc['营业收入累计增长(%)']
rev = rev_new.combine_first(rev_old.mask(rev_old == 0))
fg = inv.loc['产成品存货增减(%)']
stock = inv.loc['存货增减(%)']
# 完整月度索引，1 月通常不单独公布，用前值填充（仅用于对齐，回测时再滞后）
idx = pd.period_range(fg.dropna().index.min(), max(fg.dropna().index.max(), rev.dropna().index.max()), freq='M')
ent = pd.DataFrame({
    'fg_inv_yoy': fg.reindex(idx),
    'stock_yoy': stock.reindex(idx),
    'rev_yoy': rev.reindex(idx),
    'profit_yoy': inv.loc['利润总额累计增长(%)'].reindex(idx),
}).sort_index()
ent[['fg_inv_yoy', 'stock_yoy', 'rev_yoy', 'profit_yoy']] = ent[['fg_inv_yoy', 'stock_yoy', 'rev_yoy', 'profit_yoy']].ffill()
ent['fg_inv_chg3'] = ent['fg_inv_yoy'] - ent['fg_inv_yoy'].shift(3)
ent['rev_chg3'] = ent['rev_yoy'] - ent['rev_yoy'].shift(3)
# 四阶段（存货同比方向 × 收入同比方向的 3 个月变化）
ent['inv_phase'] = np.where(ent['fg_inv_chg3'] > 0,
                            np.where(ent['rev_chg3'] > 0, '主动补库', '被动补库'),
                            np.where(ent['rev_chg3'] > 0, '被动去库', '主动去库'))
ent.to_csv(f'{D}/nbs_industrial_inventory.csv')

pmi = pd.read_csv(f'{D}/nbs_pmi_sub_raw.csv', index_col=0)
pcols = pd.PeriodIndex([to_p(c) for c in pmi.columns])
pmi.columns = pcols
pmi = pmi.apply(pd.to_numeric, errors='coerce')
P = pd.DataFrame({
    'pmi': pmi.loc['制造业采购经理指数(%)'],
    'pmi_new_orders': pmi.loc['新订单指数(%)'],
    'pmi_fg_inv': pmi.loc['产成品库存指数(%)'],
    'pmi_rm_inv': pmi.loc['原材料库存指数(%)'],
    'pmi_output': pmi.loc['生产指数(%)'],
    'pmi_export': pmi.loc['新出口订单指数(%)'],
}).sort_index()
# 广发：原材料库存滚动 36 个月标准分；左尾缩尾到 45（文献做法）
rm = P['pmi_rm_inv'].clip(lower=45)
P['pmi_rm_z36'] = (rm - rm.rolling(36, min_periods=24).mean()) / rm.rolling(36, min_periods=24).std()
P['pmi_fg_chg3'] = P['pmi_fg_inv'] - P['pmi_fg_inv'].shift(3)
P['pmi_no_chg3'] = P['pmi_new_orders'] - P['pmi_new_orders'].shift(3)
P['pmi_phase'] = np.where(P['pmi_fg_chg3'] > 0,
                          np.where(P['pmi_no_chg3'] > 0, '主动补库', '被动补库'),
                          np.where(P['pmi_no_chg3'] > 0, '被动去库', '主动去库'))
P.to_csv(f'{D}/nbs_pmi_sub.csv')
print('industrial', ent.dropna(subset=['fg_inv_yoy']).index.min(), '→', ent.dropna(subset=['fg_inv_yoy']).index.max(), 'n', ent['fg_inv_yoy'].notna().sum())
print(ent.tail(6).to_string())
print('pmi', P.dropna().index.min(), '→', P.dropna(subset=['pmi_rm_inv']).index.max())
print(P.tail(4).to_string())
print('latest fg_inv_yoy', ent['fg_inv_yoy'].dropna().iloc[-1], ent['fg_inv_yoy'].dropna().index[-1])
print('latest pmi_rm', P['pmi_rm_inv'].iloc[-1], 'z', P['pmi_rm_z36'].iloc[-1], 'phase', P['pmi_phase'].iloc[-1])
