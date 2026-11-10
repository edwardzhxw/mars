"""用 v1 样本外输出复盘历史关键阶段（日度层20日 + 宏观月度层1个月）。"""
import pandas as pd, numpy as np, os
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')
rd = pd.read_csv(f'{R}/v1_daily_oos.csv', parse_dates=['t']).set_index('t')
rm = pd.read_csv(f'{R}/v1_macro_1m_oos.csv').set_index('t')
M = pd.read_csv(f'{R}/monthly_panel.csv', index_col=0)
eps = [('2015股灾前夜', '2015-06-12'), ('2015股灾中', '2015-07-08'), ('2016熔断首周', '2016-01-04'), ('2016熔断后底部', '2016-01-28'),
       ('2018贸易战开始', '2018-03-23'), ('2018年底', '2018-12-28'), ('2020疫情开市', '2020-02-03'), ('2020疫情全球冲击', '2020-03-23'),
       ('2024-09政策急转前', '2024-09-13'), ('2024-09-24后', '2024-09-30'), ('2024-10-08高点后', '2024-10-08')]
rows = []
for nm, dt in eps:
    t = rd.index[rd.index.get_indexer([pd.Timestamp(dt)], method='nearest')[0]]
    pm = (pd.Period(dt, 'M') - 1).strftime('%Y-%m')
    r = {'阶段': nm, '信号日': t.strftime('%Y-%m-%d'), '日度层P(20日涨)': round(rd.at[t, 'p_up'], 2), '实际20日%': round(rd.at[t, 'y'] * 100, 1)}
    r['日度层判断'] = '中性' if abs(rd.at[t, 'p_up'] - .5) < .03 else ('对' if (rd.at[t, 'p_up'] > .5) == (rd.at[t, 'y'] > 0) else '错')
    if pm in rm.index:
        r['宏观层P(1月涨)'] = round(rm.at[pm, 'p_up'], 2); r['该月后1月实际%'] = round(rm.at[pm, 'y'] * 100, 1)
        r['宏观层判断'] = '中性' if abs(rm.at[pm, 'p_up'] - .5) < .03 else ('对' if (rm.at[pm, 'p_up'] > .5) == (rm.at[pm, 'y'] > 0) else '错')
    r['宏观阶段(货币信用)'] = M.at[pm, 'mc_regime'] if pm in M.index else ''; r['宏观阶段(时钟)'] = M.at[pm, 'clock'] if pm in M.index else ''
    rows.append(r)
e = pd.DataFrame(rows); e.to_csv(f'{R}/episodes_v1.csv', index=False); print(e.to_string())
