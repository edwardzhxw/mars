"""以 2026-11-12 收盘为基准，生成申万一级 31 行业的当前 1 周 / 1 个月预测。
采纳规则与 22 的回测一致，并加入方法层决定：
- 1 周：通过三轮验证的行业用「固定阈值 + 波动率条件 + 基准率平移」，否则退回气候基准；
- 1 个月：方法层中位技能接近 0、FDR 无一拒绝，全部退回气候基准（机械通过的 7 个行业在报告中注明）；
- 区间：所有行业都给分裂保形 80% 期末 / 90% 路径；2021 起指数标注校准样本不足。
不改动指数层预测文件。
"""
import os, json, sys, warnings
warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay

B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B)
from sectorlib import (
    SW_L1, SHORT_2021, MIN_CAL, MIN_CAL_SHORT, FIXED_BAND,
    load_externals, build_daily, current_point, SOUT,
)

sh, spx, brent, reg = load_externals()
AD = pd.read_csv(os.path.join(SOUT, 'adoption.csv'))
# 方法层覆盖：1 个月三分类一律气候基准
AD = AD.copy()
AD['机械采纳'] = AD['采纳']
AD.loc[AD['期限'] == '1M', '采纳'] = False
AD.loc[AD['期限'] == '1M', '可信度'] = '低'
AD.loc[(AD['期限'] == '1M') & (AD['机械采纳'] == True), '原因'] = (
    '单行业机械规则曾通过，但 1 个月方法层中位技能接近 0、块 bootstrap 在 10% FDR 下无一拒绝，'
    '按多重检验纪律全部退回气候基准，仍给保形区间'
)
AD.loc[(AD['期限'] == '1M') & (AD['机械采纳'] == False) & (~AD['代码'].astype(str).isin(SHORT_2021)), '原因'] = (
    AD.loc[(AD['期限'] == '1M') & (AD['机械采纳'] == False) & (~AD['代码'].astype(str).isin(SHORT_2021)), '原因']
    .astype(str) + '；方法层亦未通过，维持气候基准'
)
AD.to_csv(os.path.join(SOUT, 'adoption_final.csv'), index=False)

base = pd.Timestamp('2026-11-12')
# 结算日：11-12 之后第 5 / 第 20 个工作日（2026 年 11–12 月无法定节假日）
bdays = pd.bdate_range(base + pd.Timedelta(days=1), periods=25, freq='B')
settle = {'1W': bdays[4], '1M': bdays[19]}  # 2026-11-19 / 2026-12-10
assert str(settle['1W'].date()) == '2026-11-19'
assert str(settle['1M'].date()) == '2026-12-10'

rows = []
detail = {}
for code, name in SW_L1:
    d = build_daily(code, sh, spx, brent, reg)
    d = d[d.index <= base]
    if d.empty or d.index[-1] != base:
        # 仍尝试用该行业最后可用收盘，并标注
        last = d.index[-1] if len(d) else None
        print('WARN missing 11-12', name, last)
    min_cal = MIN_CAL_SHORT if code in SHORT_2021 else MIN_CAL
    recs = {'name': name, 'code': code, 'base': str(d.index[-1].date()),
            'base_close': float(d['close'].iloc[-1]), 'short': code in SHORT_2021}
    for hz, h in [('1W', 5), ('1M', 20)]:
        cur = current_point(d, h, factors=[], min_cal=min_cal)
        ad = AD[(AD['代码'].astype(str) == str(code)) & (AD['期限'] == hz)]
        adopt = bool(ad['采纳'].iloc[0]) if len(ad) else False
        conf = ad['可信度'].iloc[0] if len(ad) else '低'
        reason = ad['原因'].iloc[0] if len(ad) else ''
        mech = bool(ad['机械采纳'].iloc[0]) if len(ad) else False
        if cur is None or not cur.get('ok'):
            recs[hz] = {'ok': False, 'reason': None if cur is None else cur.get('reason'),
                        '可信度': '低', '采纳': False}
            continue
        clim = [round(float(x), 3) for x in cur['clim_fixed']]
        volp = [round(float(x), 3) for x in cur['vol_basetilt']]
        used = volp if (adopt and hz == '1W') else clim
        used_name = 'vol_basetilt_fixed' if (adopt and hz == '1W') else 'climate'
        recs[hz] = {
            'ok': True,
            'h': h,
            'settle': str(settle[hz].date()),
            'band': cur['band_fixed'],
            'P0': cur['P0'],
            'vol20': round(cur['vol20'], 4),
            'vol250': round(cur['vol250'], 4),
            'mix': round(cur['mix'], 4),
            'ncal': cur['ncal'],
            'base_up': round(cur['base'], 3),
            'clk': cur['clk'],
            'mc': cur['mc'],
            'clim': clim,
            'vol_basetilt': volp,
            'used': used,
            'used_model': used_name,
            '采纳': adopt,
            '机械采纳': mech,
            '可信度': conf,
            '原因': reason,
            'range80': [round(x, 2) for x in cur['range80']],
            'range90': [round(x, 2) for x in cur['range90']],
            'flat_band': [round(x, 2) for x in cur['flat_band_fixed']],
            'q80': round(cur['q80'], 3),
            'q90': round(cur['q90'], 3),
        }
    detail[name] = recs
    print(name, recs['base'], recs['base_close'],
          '1W', recs.get('1W', {}).get('used'), recs.get('1W', {}).get('used_model'), recs.get('1W', {}).get('可信度'),
          '1M', recs.get('1M', {}).get('used'), recs.get('1M', {}).get('可信度'))

# 宏观阶段（可观测上月）
clk = None
for name in detail:
    if detail[name].get('1W', {}).get('clk'):
        clk = detail[name]['1W']['clk']
        mc = detail[name]['1W']['mc']
        break

out = {
    '版本': '行业层 v1.0（依附指数层 v1.2，不改变指数预测）',
    '基准日': '2026-11-12',
    '结算日': {'1W': '2026-11-19', '1M': '2026-12-10'},
    '数据截止': '申万一级日线至 2026-11-12（akshare.index_hist_sw）；11-13 当日未收盘，不纳入',
    '可观测宏观阶段(上月)': {'clock': clk, 'mc': mc},
    '方法': {
        '三分类阈值': '固定：1周±1.5%，1月±3%（自适应±0.5σ已回测，未采纳）',
        '1周采纳模型': '通过三轮验证的行业：波动率条件分布 + 基准率平移；否则气候基准',
        '1月采纳模型': '全部气候基准（方法层无显著技能）',
        '区间': '分裂保形，期末80%、路径90%，校准窗口最多520个已结算周样本',
        '未采纳': ['行业动量/相对强弱', '标普动量（科技组）', '布油动量（能源组）', 'PPI 变动（周期组）',
                 '行业层衰退改气候规则', '自适应阈值'],
    },
    'industries': detail,
}
json.dump(out, open(os.path.join(SOUT, 'current_forecast.json'), 'w'), ensure_ascii=False, indent=1, default=str)
# 扁平表，便于写报告
flat = []
for name, rec in detail.items():
    for hz in ['1W', '1M']:
        x = rec.get(hz, {})
        if not x.get('ok'):
            flat.append({'行业': name, '代码': rec['code'], '期限': hz, 'ok': False})
            continue
        p = x['used']
        flat.append({
            '行业': name, '代码': rec['code'], '期限': hz,
            '基准日': rec['base'], '基准收盘': round(rec['base_close'], 2),
            '结算日': x['settle'], '阈值': x['band'],
            'vol20': x['vol20'], 'mix': x['mix'], 'ncal': x['ncal'],
            'p_down': p[0], 'p_flat': p[1], 'p_up': p[2],
            '模型': x['used_model'], '可信度': x['可信度'], '采纳': x['采纳'],
            'r80_low': x['range80'][0], 'r80_high': x['range80'][1],
            'r90_low': x['range90'][0], 'r90_high': x['range90'][1],
            'flat_low': x['flat_band'][0], 'flat_high': x['flat_band'][1],
            'clim_dn': x['clim'][0], 'clim_flat': x['clim'][1], 'clim_up': x['clim'][2],
            'vol_dn': x['vol_basetilt'][0], 'vol_flat': x['vol_basetilt'][1], 'vol_up': x['vol_basetilt'][2],
        })
F = pd.DataFrame(flat)
F.to_csv(os.path.join(SOUT, 'current_forecast.csv'), index=False)
print('settlement', settle)
print('clk', clk, mc)
print(F[F['期限']=='1W'][['行业','p_down','p_flat','p_up','模型','可信度','r80_low','r80_high']].to_string(index=False))
