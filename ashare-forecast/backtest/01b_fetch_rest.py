import akshare as ak, pandas as pd, sys, os
D=os.path.join(os.path.dirname(__file__),'..','data')
name=sys.argv[1]
fns={'real_estate':lambda: ak.macro_china_real_estate(),'lpr':lambda: ak.macro_china_lpr(),
'us_fed_rate':lambda: ak.macro_bank_usa_interest_rate(),'enterprise_boom':lambda: ak.macro_china_enterprise_boom_index(),
'us_cpi':lambda: ak.macro_usa_cpi_monthly(),'stock_market_cap':lambda: ak.macro_china_stock_market_cap(),
'fx_reserves':lambda: ak.macro_china_fx_reserves_yearly(),'m2_yearly':lambda: ak.macro_china_m2_yearly(),
'hs300_daily_sina':lambda: ak.stock_zh_index_daily(symbol='sh000300'),
'csi_all_pe':lambda: ak.stock_market_pe_lg(symbol='上证'),
'industrial_profit_yoy':lambda: ak.macro_china_industrial_production_yoy(),
'bdi':lambda: ak.macro_shipping_bdi(),
'energy_index':lambda: ak.stock_zh_index_daily(symbol='sh000032'),
'csi500':lambda: ak.stock_zh_index_daily(symbol='sh000905'),
'cyb':lambda: ak.stock_zh_index_daily(symbol='sz399006'),
'sh_bank':lambda: ak.stock_zh_index_daily(symbol='sh000134'),
'consumer':lambda: ak.stock_zh_index_daily(symbol='sh000036'),
'it':lambda: ak.stock_zh_index_daily(symbol='sh000039'),
'materials':lambda: ak.stock_zh_index_daily(symbol='sh000034'),
'financials':lambda: ak.stock_zh_index_daily(symbol='sh000038'),
'industrials':lambda: ak.stock_zh_index_daily(symbol='sh000035'),
'usdcny':lambda: ak.currency_boc_sina(symbol='美元', start_date='20060101', end_date='20261110'),
'brent':lambda: ak.futures_foreign_hist(symbol='OIL'),
'spx':lambda: ak.index_us_stock_sina(symbol='.INX'),
'ndx':lambda: ak.index_us_stock_sina(symbol='.NDX'),
}
df=fns[name](); df.to_csv(f'{D}/{name}.csv',index=False); print('OK',name,df.shape, list(df.columns)[:8])
