"""拉取历史数据。每个数据源独立 try/except，失败写入 data/fetch_log.csv。"""
import akshare as ak, pandas as pd, traceback, time, os
D = os.path.join(os.path.dirname(__file__), '..', 'data'); os.makedirs(D, exist_ok=True)
log = []
def get(name, fn):
    t = time.time()
    try:
        df = fn()
        df.to_csv(f'{D}/{name}.csv', index=False)
        log.append((name, 'ok', len(df), ';'.join(map(str, df.columns[:12])), round(time.time()-t,1)))
        print('OK', name, df.shape)
    except Exception as e:
        log.append((name, 'fail', 0, repr(e)[:200], round(time.time()-t,1)))
        print('FAIL', name, repr(e)[:200])
jobs = {
 'sh_index_daily_em': lambda: ak.stock_zh_index_daily_em(symbol='sh000001'),
 'hs300_daily_em': lambda: ak.stock_zh_index_daily_em(symbol='sh000300'),
 'sh_index_daily_sina': lambda: ak.stock_zh_index_daily(symbol='sh000001'),
 'hs300_pe_lg': lambda: ak.stock_index_pe_lg(symbol='沪深300'),
 'sz50_pe_lg': lambda: ak.stock_index_pe_lg(symbol='上证50'),
 'a_ttm_lyr': lambda: ak.stock_a_ttm_lyr(),
 'a_all_pb': lambda: ak.stock_a_all_pb(),
 'a_gxl_lg': lambda: ak.stock_a_gxl_lg(symbol='上证A股'),
 'bond_cn_us_rate': lambda: ak.bond_zh_us_rate(start_date='20020101'),
 'margin_sh': lambda: ak.macro_china_market_margin_sh(),
 'margin_sz': lambda: ak.macro_china_market_margin_sz(),
 'money_supply': lambda: ak.macro_china_money_supply(),
 'shrzgm': lambda: ak.macro_china_shrzgm(),
 'new_credit': lambda: ak.macro_china_new_financial_credit(),
 'pmi': lambda: ak.macro_china_pmi(),
 'cpi': lambda: ak.macro_china_cpi(),
 'ppi': lambda: ak.macro_china_ppi(),
 'cpi_yearly': lambda: ak.macro_china_cpi_yearly(),
 'ppi_yearly': lambda: ak.macro_china_ppi_yearly(),
 'gyzjz': lambda: ak.macro_china_gyzjz(),
 'exports_yoy': lambda: ak.macro_china_exports_yoy(),
 'real_estate': lambda: ak.macro_china_real_estate(),
 'gdp': lambda: ak.macro_china_gdp(),
 'lpr': lambda: ak.macro_china_lpr(),
 'shibor': lambda: ak.macro_china_shibor_all(),
 'us_fed_rate': lambda: ak.macro_bank_usa_interest_rate(),
 'enterprise_boom': lambda: ak.macro_china_enterprise_boom_index(),
 'industrial_profit': lambda: ak.macro_china_industrial_production_yoy(),
 'stock_market_cap': lambda: ak.macro_china_stock_market_cap(),
 'us_cpi': lambda: ak.macro_usa_cpi_monthly(),
 'm2_yearly': lambda: ak.macro_china_m2_yearly(),
 'fx_reserves': lambda: ak.macro_china_fx_reserves_yearly(),
}
for k, f in jobs.items(): get(k, f)
pd.DataFrame(log, columns=['name','status','rows','cols_or_error','sec']).to_csv(f'{D}/fetch_log.csv', index=False)
