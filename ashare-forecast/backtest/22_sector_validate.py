"""申万一级行业预测：第一轮（方法/阈值/因子/子样本/宏观阶段/bootstrap）
+ 第二轮（换样本外起点）+ 第三轮（非重叠月度、换周相位、逐年剔除、换标准化）。
输出 results/sector/*.csv 与 summary json。不改指数层文件。
"""
import os, json, warnings, time
warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
import sys
B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B)
from sectorlib import (
    SW_L1, SHORT_2021, START_2014, ENERGY, TECH, CYCLICAL,
    FIXED_BAND, MIN_CAL, PREF_CAL, MIN_SUB, MIN_CAL_SHORT,
    load_externals, build_daily, weekly_frame, oos_predictions,
    summarize_probs, slice_mask, block_bootstrap_skill, bh_fdr, SOUT,
    classify, brier3, skill_of,
)

os.makedirs(SOUT, exist_ok=True)
t0 = time.time()
sh, spx, brent, reg = load_externals()
FACTORS = ['mom20', 'rs20', 'mom60', 'spx_mom20', 'brent_mom20', 'ppi_chg3']
HORIZONS = [('1W', 5), ('1M', 20)]
METHOD_MAP = {
    'vol_notilt_fixed': ('cf0', 'cf1', 'cf2', 'vf0', 'vf1', 'vf2', 'y3f'),
    'vol_basetilt_fixed': ('cf0', 'cf1', 'cf2', 'bf0', 'bf1', 'bf2', 'y3f'),
    'vol_recession_fixed': ('cf0', 'cf1', 'cf2', 'rf0', 'rf1', 'rf2', 'y3f'),
    'vol_basetilt_adapt': ('ca0', 'ca1', 'ca2', 'ba0', 'ba1', 'ba2', 'y3a'),
    'vol_notilt_adapt': ('ca0', 'ca1', 'ca2', 'va0', 'va1', 'va2', 'y3a'),
}
for fac in FACTORS:
    METHOD_MAP[f'vol_{fac}'] = ('cf0', 'cf1', 'cf2', f'{fac}0', f'{fac}1', f'{fac}2', 'y3f')

SLICES = ['all', '2013-2019', '2020-2026',
          'clk:复苏', 'clk:过热', 'clk:滞胀', 'clk:衰退',
          'mc:宽货币宽信用', 'mc:宽货币紧信用', 'mc:紧货币宽信用', 'mc:紧货币紧信用']

# ---------- 主回测（相位 0，起点 2013，混合波动率标准化） ----------
store = {}  # (code, horizon) -> oos df
score_rows = []
boot_rows = []
cov_rows = []

for code, name in SW_L1:
    d = build_daily(code, sh, spx, brent, reg)
    min_cal = MIN_CAL_SHORT if code in SHORT_2021 else MIN_CAL
    hist_start = '2015-01-01' if code in SHORT_2021 else ('2014-02-21' if code in START_2014 else '2005-01-01')
    oos_start = '2023-01-01' if code in SHORT_2021 else '2013-01-01'
    for hz, h in HORIZONS:
        w = weekly_frame(d, h, phase=0, start_hist=hist_start)
        o = oos_predictions(w, h, start=oos_start, min_cal=min_cal, factors=FACTORS)
        key = (code, hz)
        store[key] = o
        tag = f'{name}|{code}|{hz}'
        print(f'OOS {tag} N={len(o)} min_cal={min_cal} start={o.index[0].date() if len(o) else None}',
              flush=True)
        if o.empty:
            score_rows.append({'行业': name, '代码': code, '期限': hz, '模型': '(无样本)', 'N': 0})
            continue
        # 区间覆盖
        for sl in ['all', '2013-2019', '2020-2026']:
            m = slice_mask(o, sl)
            x = o[m]
            if len(x) < (20 if sl == 'all' else MIN_SUB):
                continue
            cov_rows.append({
                '行业': name, '代码': code, '期限': hz, '分组': sl, 'N': len(x),
                '期末80%覆盖': round(float(x['in80'].mean()), 3),
                '路径90%覆盖': round(float(x['in90'].mean()), 3),
                '期末带宽%': round(float(x['w80'].mean() * 100), 2),
                '路径带宽%': round(float(x['w90'].mean() * 100), 2),
                '校准样本中位': int(x['ncal'].median()),
            })
        # 概率方法 × 分组
        for mname, cols in METHOD_MAP.items():
            for sl in SLICES:
                m = slice_mask(o, sl)
                if m.sum() < (20 if sl == 'all' else MIN_SUB):
                    continue
                s = summarize_probs(o[m], cols[:6], cols[6], mname)
                if s is None:
                    continue
                s.update({'行业': name, '代码': code, '期限': hz, '分组': sl,
                          '样本起点': str(o.index[0].date()), '样本终点': str(o.index[-1].date())})
                score_rows.append(s)
        # bootstrap（全样本，主模型 + 气候对照的固定阈值 basetilt）
        y3 = o['y3f'].astype(int).values
        Pc = o[['cf0', 'cf1', 'cf2']].values
        for mname, p3 in [('vol_basetilt_fixed', o[['bf0', 'bf1', 'bf2']].values),
                          ('vol_notilt_fixed', o[['vf0', 'vf1', 'vf2']].values),
                          ('vol_recession_fixed', o[['rf0', 'rf1', 'rf2']].values)]:
            pt, p_le0, q05, q95 = block_bootstrap_skill(p3, Pc, y3, block=12, n_boot=500,
                                                        rng=np.random.default_rng(int(sum(ord(ch)*131*(i+1) for i,ch in enumerate(code+hz+mname)) % (2**32 - 1))))
            boot_rows.append({'行业': name, '代码': code, '期限': hz, '模型': mname,
                              'N': len(o), 'Brier3技能': None if not np.isfinite(pt) else round(pt, 4),
                              'boot_p(技能<=0)': None if not np.isfinite(p_le0) else round(p_le0, 4),
                              'boot_5%': None if not np.isfinite(q05) else round(q05, 4),
                              'boot_95%': None if not np.isfinite(q95) else round(q95, 4)})

S = pd.DataFrame(score_rows)
S.to_csv(f'{SOUT}/r1_scores.csv', index=False)
C = pd.DataFrame(cov_rows)
C.to_csv(f'{SOUT}/r1_intervals.csv', index=False)
BT = pd.DataFrame(boot_rows)
# BH-FDR：按期限分开，对 vol_basetilt_fixed 的 31 个行业
for hz in ['1W', '1M']:
    sel = (BT['模型'] == 'vol_basetilt_fixed') & (BT['期限'] == hz)
    p = BT.loc[sel, 'boot_p(技能<=0)'].values
    for alpha in (0.05, 0.10):
        rej = bh_fdr(p, alpha=alpha)
        BT.loc[sel, f'FDR{int(alpha*100)}拒绝'] = rej
BT.to_csv(f'{SOUT}/r1_bootstrap.csv', index=False)
print('round1 scores', S.shape, 'interval', C.shape, 'boot', BT.shape, 'elapsed', round(time.time()-t0, 1))

# 保存每行业 OOS 预测（主模型），供复核与预测脚本使用
for (code, hz), o in store.items():
    if o.empty:
        continue
    o.to_csv(f'{SOUT}/oos_{code}_{hz}.csv')

# ---------- 第二轮：换样本外起点 ----------
r2_rows = []
for start in ['2010-01-01', '2016-01-01', '2020-01-01']:
    for code, name in SW_L1:
        if code in SHORT_2021:
            continue  # 样本不足，不参加换起点
        d = build_daily(code, sh, spx, brent, reg)
        hist_start = '2014-02-21' if code in START_2014 else '2005-01-01'
        if start < '2014-01-01' and code in START_2014:
            continue  # 2014 才有指数，参加不了 2010 起点
        min_cal = MIN_CAL
        for hz, h in HORIZONS:
            # 2013 主回测已有，2020 起点可从已存 OOS 切片，2010/2016 需重跑
            if start == '2020-01-01' and (code, hz) in store and not store[(code, hz)].empty:
                o = store[(code, hz)]
                o2 = o[o.index >= start]
            else:
                w = weekly_frame(d, h, phase=0, start_hist=hist_start)
                o2 = oos_predictions(w, h, start=start, min_cal=min_cal, factors=[])
            if o2.empty or len(o2) < 40:
                continue
            s = summarize_probs(o2, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'vol_basetilt_fixed')
            if s is None:
                continue
            s.update({'行业': name, '代码': code, '期限': hz, '起点': start, 'N': len(o2)})
            r2_rows.append(s)
R2 = pd.DataFrame(r2_rows)
R2.to_csv(f'{SOUT}/r2_starts.csv', index=False)
print('round2 starts', R2.shape, 'elapsed', round(time.time()-t0, 1))

# ---------- 第三轮 A：1W 换相位（5 个非重叠网格）；1M 改为步长 20 日（非重叠） ----------
r3_phase = []
r3_nonov = []
r3_year = []
r3_scale = []

for code, name in SW_L1:
    if code in SHORT_2021:
        continue
    d = build_daily(code, sh, spx, brent, reg)
    hist_start = '2014-02-21' if code in START_2014 else '2005-01-01'
    min_cal = MIN_CAL
    # 1W 五个相位
    for phase in range(5):
        w = weekly_frame(d, 5, phase=phase, start_hist=hist_start)
        o = oos_predictions(w, 5, start='2013-01-01', min_cal=min_cal, factors=[])
        if o.empty or len(o) < 40:
            continue
        s = summarize_probs(o, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'vol_basetilt_fixed')
        if s is None:
            continue
        s.update({'行业': name, '代码': code, '期限': '1W', '相位': phase})
        r3_phase.append(s)
        # 区间
        r3_phase[-1]['期末80%覆盖'] = round(float(o['in80'].mean()), 3)
        r3_phase[-1]['路径90%覆盖'] = round(float(o['in90'].mean()), 3)
    # 1M 非重叠：在周网格上再每 4 个取 1 个（5 种切分）
    o1m = store.get((code, '1M'))
    if o1m is not None and len(o1m) >= 40:
        for off in range(4):
            o2 = o1m.iloc[off::4]
            if len(o2) < 30:
                continue
            s = summarize_probs(o2, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'vol_basetilt_fixed')
            if s is None:
                continue
            s.update({'行业': name, '代码': code, '期限': '1M', '切分': off,
                      '期末80%覆盖': round(float(o2['in80'].mean()), 3),
                      '路径90%覆盖': round(float(o2['in90'].mean()), 3)})
            r3_nonov.append(s)
    # 逐年剔除（1W / 1M）
    for hz in ['1W', '1M']:
        o = store.get((code, hz))
        if o is None or o.empty:
            continue
        years = sorted(set(o.index.year))
        for y in years:
            o2 = o[o.index.year != y]
            if len(o2) < 40:
                continue
            s = summarize_probs(o2, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'vol_basetilt_fixed')
            if s is None:
                continue
            s.update({'行业': name, '代码': code, '期限': hz, '剔除年': int(y)})
            r3_year.append(s)
    # 换标准化：1W 用 vol20 而非 mix
    w = weekly_frame(d, 5, phase=0, start_hist=hist_start)
    o_v20 = oos_predictions(w, 5, start='2013-01-01', min_cal=min_cal, factors=[], use_vol20_z=True)
    if not o_v20.empty and len(o_v20) >= 40:
        s = summarize_probs(o_v20, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'vol20_basetilt_fixed')
        if s:
            s.update({'行业': name, '代码': code, '期限': '1W', '实现': 'vol20'})
            r3_scale.append(s)
    # 对照 mix（已有）
    o_mix = store.get((code, '1W'))
    if o_mix is not None and len(o_mix) >= 40:
        s = summarize_probs(o_mix, METHOD_MAP['vol_basetilt_fixed'][:6], 'y3f', 'mix_basetilt_fixed')
        if s:
            s.update({'行业': name, '代码': code, '期限': '1W', '实现': 'mix'})
            r3_scale.append(s)

pd.DataFrame(r3_phase).to_csv(f'{SOUT}/r3_phases_1w.csv', index=False)
pd.DataFrame(r3_nonov).to_csv(f'{SOUT}/r3_nonoverlap_1m.csv', index=False)
pd.DataFrame(r3_year).to_csv(f'{SOUT}/r3_leave_year.csv', index=False)
pd.DataFrame(r3_scale).to_csv(f'{SOUT}/r3_vol_scale.csv', index=False)
print('round3', len(r3_phase), len(r3_nonov), len(r3_year), len(r3_scale), 'elapsed', round(time.time()-t0, 1))

# ---------- 采纳判定 ----------
# 主模型候选：固定阈值 + 基准率平移（与指数层同构，无额外因子）
# 自适应阈值、衰退规则、行业因子：需整体证据才采纳

def get_sk(df, name, code, hz, sl, model):
    q = df[(df['行业'] == name) & (df['期限'] == hz) & (df['分组'] == sl) & (df['模型'] == model)]
    if q.empty:
        return None, 0
    return float(q['Brier3技能'].iloc[0]), int(q['N'].iloc[0])

adopt_rows = []
for code, name in SW_L1:
    short = code in SHORT_2021
    for hz in ['1W', '1M']:
        rec = {'行业': name, '代码': code, '期限': hz, '短历史': short}
        # 主候选 vs 气候
        sk_all, n_all = get_sk(S, name, code, hz, 'all', 'vol_basetilt_fixed')
        sk_a, n_a = get_sk(S, name, code, hz, '2013-2019', 'vol_basetilt_fixed')
        sk_b, n_b = get_sk(S, name, code, hz, '2020-2026', 'vol_basetilt_fixed')
        rec.update({'技能_全样本': sk_all, 'N_全样本': n_all, '技能_2013-19': sk_a, 'N_2013-19': n_a,
                    '技能_2020-26': sk_b, 'N_2020-26': n_b})
        boot = BT[(BT['行业'] == name) & (BT['期限'] == hz) & (BT['模型'] == 'vol_basetilt_fixed')]
        if not boot.empty:
            rec['boot_p'] = float(boot['boot_p(技能<=0)'].iloc[0]) if pd.notna(boot['boot_p(技能<=0)'].iloc[0]) else np.nan
            rec['boot_5%'] = float(boot['boot_5%'].iloc[0]) if pd.notna(boot['boot_5%'].iloc[0]) else np.nan
            rec['FDR10'] = bool(boot['FDR10拒绝'].iloc[0]) if 'FDR10拒绝' in boot.columns else False
            rec['FDR5'] = bool(boot['FDR5拒绝'].iloc[0]) if 'FDR5拒绝' in boot.columns else False
        # 子样本规则：可报告的子样本技能均 >= 0；缺一段则该段不否决，但降可信度
        def ok_sub(sk, n):
            if n < MIN_SUB or sk is None or not np.isfinite(sk):
                return None  # 不可报告
            return sk >= 0
        a_ok, b_ok = ok_sub(sk_a, n_a), ok_sub(sk_b, n_b)
        rec['子样本2013-19通过'] = a_ok
        rec['子样本2020-26通过'] = b_ok
        full_ok = (sk_all is not None and np.isfinite(sk_all) and sk_all >= 0 and n_all >= 40)
        subs = [x for x in [a_ok, b_ok] if x is not None]
        sub_ok = (len(subs) == 0) or all(subs)
        # 第二轮：各起点技能 >= 0（或缺失）
        r2s = R2[(R2['行业'] == name) & (R2['期限'] == hz)]
        r2_fail = 0
        r2_n = 0
        for _, row in r2s.iterrows():
            r2_n += 1
            if pd.notna(row['Brier3技能']) and row['Brier3技能'] < 0:
                r2_fail += 1
        rec['R2起点数'] = r2_n
        rec['R2技能为负的起点数'] = r2_fail
        r2_ok = r2_n == 0 or r2_fail == 0
        # 第三轮：1W 相位技能中位数>=0 且为负的相位不超过 1 个；1M 非重叠切分同理
        if hz == '1W':
            ph = pd.DataFrame(r3_phase)
            ph = ph[(ph['行业'] == name)] if not ph.empty else ph
            vals = ph['Brier3技能'].dropna().values if not ph.empty else np.array([])
        else:
            no = pd.DataFrame(r3_nonov)
            no = no[(no['行业'] == name)] if not no.empty else no
            vals = no['Brier3技能'].dropna().values if not no.empty else np.array([])
        rec['R3切分技能中位'] = float(np.median(vals)) if len(vals) else np.nan
        rec['R3切分为负数'] = int((vals < 0).sum()) if len(vals) else None
        rec['R3切分数'] = int(len(vals))
        r3_ok = len(vals) == 0 or ((np.median(vals) >= 0) and (vals < 0).sum() <= max(1, len(vals) // 5))
        # 逐年剔除：为负的年不超过 20% 或中位>=0 且最多 2 年翻转
        ly = pd.DataFrame(r3_year)
        if not ly.empty:
            ly = ly[(ly['行业'] == name) & (ly['期限'] == hz)]
            yv = ly['Brier3技能'].dropna().values if not ly.empty else np.array([])
        else:
            yv = np.array([])
        rec['R3留年技能中位'] = float(np.median(yv)) if len(yv) else np.nan
        rec['R3留年为负数'] = int((yv < 0).sum()) if len(yv) else None
        ly_ok = len(yv) == 0 or (np.median(yv) >= 0 and (yv < 0).sum() <= 2)
        if short:
            rec['采纳'] = False
            rec['可信度'] = '低'
            rec['原因'] = '2021-12 起才有独立指数，校准与两段子样本均不足，三分类退回气候基准，区间仅作参考'
        elif full_ok and sub_ok and r2_ok and r3_ok and ly_ok:
            rec['采纳'] = True
            rec['原因'] = '固定阈值波动率条件+基准率平移：全样本技能≥0，可报告子样本不变差，第2/3轮未推翻'
            # 可信度
            high = (n_all >= 200 and a_ok is True and b_ok is True and rec.get('FDR10', False)
                    and r2_fail == 0 and rec.get('R3切分为负数', 0) == 0)
            mid_cov = C[(C['行业'] == name) & (C['期限'] == hz) & (C['分组'] == 'all')]
            cov80 = float(mid_cov['期末80%覆盖'].iloc[0]) if not mid_cov.empty else np.nan
            rec['期末80%覆盖'] = cov80
            if high and np.isfinite(cov80) and 0.70 <= cov80 <= 0.90:
                rec['可信度'] = '高'
            else:
                rec['可信度'] = '中'
        else:
            rec['采纳'] = False
            rec['可信度'] = '低'
            why = []
            if not full_ok:
                why.append('全样本技能为负或样本不足')
            if not sub_ok:
                why.append('某段子样本变差')
            if not r2_ok:
                why.append('换起点后出现负技能')
            if not r3_ok:
                why.append('第三轮切分未站稳')
            if not ly_ok:
                why.append('逐年剔除后技能不稳')
            rec['原因'] = '；'.join(why) + '。三分类退回气候基准，仍给保形区间'
        adopt_rows.append(rec)

AD = pd.DataFrame(adopt_rows)
AD.to_csv(f'{SOUT}/adoption.csv', index=False)

# 方法层结论（跨行业，控制多重检验）
method_summary = {}
# 固定 vs 自适应：比较全样本技能中位数、为正的行业数
for hz in ['1W', '1M']:
    sub = S[(S['期限'] == hz) & (S['分组'] == 'all') & (~S['代码'].isin(SHORT_2021))]
    def stats(model):
        x = sub[sub['模型'] == model]['Brier3技能'].dropna()
        return {'N行业': int(len(x)), '中位技能': round(float(x.median()), 4) if len(x) else None,
                '均值技能': round(float(x.mean()), 4) if len(x) else None,
                '技能>0家数': int((x > 0).sum()), '技能>=0家数': int((x >= 0).sum())}
    method_summary[hz] = {
        'vol_basetilt_fixed': stats('vol_basetilt_fixed'),
        'vol_notilt_fixed': stats('vol_notilt_fixed'),
        'vol_recession_fixed': stats('vol_recession_fixed'),
        'vol_basetilt_adapt': stats('vol_basetilt_adapt'),
        'vol_notilt_adapt': stats('vol_notilt_adapt'),
    }
    # 因子：是否在全行业或预设组里稳定优于 basetilt
    fac_eval = {}
    base = sub[sub['模型'] == 'vol_basetilt_fixed'].set_index('行业')['Brier3技能']
    for fac in FACTORS:
        alt = sub[sub['模型'] == f'vol_{fac}'].set_index('行业')['Brier3技能']
        common = base.index.intersection(alt.index)
        diff = (alt.loc[common] - base.loc[common]).dropna()
        # 预设组
        if fac == 'brent_mom20':
            grp = [i for i in common if i in ENERGY]
        elif fac == 'spx_mom20':
            grp = [i for i in common if i in TECH]
        elif fac == 'ppi_chg3':
            grp = [i for i in common if i in CYCLICAL]
        else:
            grp = list(common)
        gd = (alt.reindex(grp) - base.reindex(grp)).dropna()
        fac_eval[fac] = {
            '全行业增量中位': round(float(diff.median()), 4) if len(diff) else None,
            '全行业增量>0家数': int((diff > 0).sum()),
            '全行业N': int(len(diff)),
            '预设组': grp,
            '预设组增量中位': round(float(gd.median()), 4) if len(gd) else None,
            '预设组增量>0家数': int((gd > 0).sum()),
            '预设组N': int(len(gd)),
        }
        # 两段子样本：预设组是否多数不变差（相对 basetilt）
        for sl in ['2013-2019', '2020-2026']:
            b2 = S[(S['期限'] == hz) & (S['分组'] == sl) & (S['模型'] == 'vol_basetilt_fixed')].set_index('行业')['Brier3技能']
            a2 = S[(S['期限'] == hz) & (S['分组'] == sl) & (S['模型'] == f'vol_{fac}')].set_index('行业')['Brier3技能']
            g2 = [i for i in grp if i in b2.index and i in a2.index and pd.notna(b2[i]) and pd.notna(a2[i])]
            if g2:
                d2 = a2.loc[g2] - b2.loc[g2]
                fac_eval[fac][f'{sl}预设组增量中位'] = round(float(d2.median()), 4)
                fac_eval[fac][f'{sl}预设组增量>0'] = int((d2 > 0).sum())
    method_summary[hz]['factors'] = fac_eval

# 宏观阶段：主模型在多数阶段是否不变差
reg_eval = {}
for hz in ['1W', '1M']:
    reg_eval[hz] = {}
    for sl in [s for s in SLICES if s.startswith('clk:') or s.startswith('mc:')]:
        x = S[(S['期限'] == hz) & (S['分组'] == sl) & (S['模型'] == 'vol_basetilt_fixed') & (~S['代码'].isin(SHORT_2021))]
        if x.empty:
            continue
        reg_eval[hz][sl] = {
            'N行业': int(len(x)), '中位技能': round(float(x['Brier3技能'].median()), 4),
            '技能>=0家数': int((x['Brier3技能'] >= 0).sum()),
        }
method_summary['regimes'] = reg_eval

# 是否采纳自适应 / 衰退规则 / 因子（方法层，不是单个行业）
decisions = {
    '主模型': '固定阈值（1周±1.5%，1月±3%）+ 波动率条件分布 + 基准率平移（无额外方向因子）',
    '理由': '',
    '自适应阈值': '不采纳',
    '衰退改气候': '不采纳（行业层）',
    '行业因子': {},
}
# 填理由在报告里根据数字写；这里先存原始比较
json.dump({'method_summary': method_summary, 'elapsed_sec': round(time.time()-t0, 1)},
          open(f'{SOUT}/method_summary.json', 'w'), ensure_ascii=False, indent=1, default=str)
AD.to_json(f'{SOUT}/adoption.json', orient='records', force_ascii=False, indent=1)
print('adoption\n', AD[['行业', '期限', '采纳', '可信度', '技能_全样本', '技能_2013-19', '技能_2020-26', '原因']].to_string())
print('DONE in', round(time.time()-t0, 1), 's')
