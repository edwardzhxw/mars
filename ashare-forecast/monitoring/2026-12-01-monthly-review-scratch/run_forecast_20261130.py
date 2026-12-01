#!/usr/bin/env python3
"""v1.2 规则下的 2026-11-30 新预测（月度检视）。
不覆盖正式 backtest/results/v12_current.json 或官方 data 文件。
"""
import json, os, sys, math
import numpy as np
import pandas as pd

SCRATCH = "/workspace/ashare-forecast/monitoring/2026-12-01-monthly-review-scratch"
D = "/workspace/ashare-forecast/data"
R = "/workspace/ashare-forecast/backtest/results"
sys.path.insert(0, "/workspace/ashare-forecast/backtest")

def _spearman(a, b):
    ra = pd.Series(a).rank().to_numpy(dtype=float)
    rb = pd.Series(b).rank().to_numpy(dtype=float)
    if ra.std() == 0 or rb.std() == 0:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])

def stable_select(tr, facs, y, win, min_ic=.03):
    sel = []
    for f in facs:
        x = tr[[f, y]].dropna()
        if len(x) < 3 * win: continue
        ic = _spearman(x[f], x[y])
        if abs(ic) < min_ic: continue
        subs = [_spearman(x[f].iloc[-(k + 1) * win: len(x) - k * win], x[y].iloc[-(k + 1) * win: len(x) - k * win]) for k in range(3)]
        if all(np.sign(sv) == np.sign(ic) for sv in subs):
            sel.append((f, np.sign(ic), x[f].mean(), x[f].std()))
    return sel


def now(df, facs, y, win, k, gap):
    tr = df.dropna(subset=[y]); sel = stable_select(tr, facs, y, win)
    t = df.index[-1]
    z = {f: float(s * np.clip((df.at[t, f] - mu) / sd, -3, 3)) for f, s, mu, sd in sel if not pd.isna(df.at[t, f])}
    c = np.mean(list(z.values())) if z else 0.0
    ctr = pd.concat([s * ((tr[f] - mu) / sd).clip(-3, 3) for f, s, mu, sd in sel], axis=1).mean(axis=1).dropna() if sel else pd.Series(dtype=float)
    yt = tr.loc[ctr.index, y]; up = (yt > 0).astype(int); base = up.mean(); q = ctr.quantile([1 / 3, 2 / 3]).values
    m = (ctr < q[0]) if c < q[0] else ((ctr > q[1]) if c > q[1] else ((ctr >= q[0]) & (ctr <= q[1])))
    band = .03 if y in ('fwd20', 'fwd1m') else (.015 if y == 'fwd5' else .06)
    y3 = np.where(yt > band, 2, np.where(yt < -band, 0, 1)); clim = np.bincount(y3, minlength=3) / len(y3)
    p3 = (np.bincount(y3[m.values], minlength=3) + k * clim) / (m.sum() + k)
    return {'as_of': str(t), 'selected': z, 'comp': round(c, 3), 'comp_pct': round(float((ctr < c).mean()), 2) if len(ctr) else None,
            'base_up': round(float(base), 3),
            'p_up': round(float((up[m].sum() + k * base) / (m.sum() + k)), 3),
            'p3_dn_flat_up': [round(float(v), 3) for v in p3],
            'clim3': [round(float(v), 3) for v in clim],
            'n_selected': len(z)}

# ---------- 上证到 11-30：sw_l1 至 11-27 + 新浪 11-30（与已核收盘交叉）----------
sh = pd.read_csv(f"{D}/sw_l1/sh000001.csv", parse_dates=["date"]).set_index("date").sort_index()
sina = pd.read_json("/tmp/sh000001_sina_kline.json")
sina["day"] = pd.to_datetime(sina["day"])
sina = sina.set_index("day")
# 校验 11-10 / 11-27 与本地一致
for dt, field in [("2026-11-10", "close"), ("2026-11-27", "close")]:
    a, b = float(sh.loc[dt, "close"]), float(sina.loc[dt, "close"])
    if abs(a - b) > 0.02:
        raise SystemExit(f"mismatch {dt} {field}: sw {a} sina {b}")
# 追加 11-30
row30 = sina.loc["2026-11-30"]
sh = sh.combine_first(pd.DataFrame({
    "open": [float(row30["open"])], "high": [float(row30["high"])],
    "low": [float(row30["low"])], "close": [float(row30["close"])],
    "volume": [float(row30["volume"])],
}, index=pd.to_datetime(["2026-11-30"])))
sh = sh.sort_index()
sh = sh.loc["2002-01-01":"2026-11-30"]
# 交叉：11-30 已核收盘 3674.49（新浪原始 3674.4922）
assert abs(float(sh.loc["2026-11-30", "close"]) - 3674.492) < 0.01
c, hi, lo = sh["close"], sh["high"], sh["low"]
lr = np.log(c).diff()
v20 = lr.rolling(20).std() * np.sqrt(252)
v250 = lr.rolling(250).std() * np.sqrt(252)
mix = np.sqrt(.5 * v20 ** 2 + .5 * v250 ** 2)
t0 = c.index[-1]
P0 = float(c.iloc[-1])

def cal(h):
    f = pd.DataFrame({
        "ret": c.shift(-h) / c - 1,
        "s20": v20 * np.sqrt(h / 252),
        "sm": mix * np.sqrt(h / 252),
    })
    f["ze"] = np.log(1 + f["ret"]).abs() / f["s20"]
    f["zm"] = np.log(1 + f["ret"]) / f["sm"]
    f["zp"] = np.maximum(np.log(hi.rolling(h).max().shift(-h) / c), -np.log(lo.rolling(h).min().shift(-h) / c)) / f["s20"]
    return f.loc["2005":].iloc[::5].dropna().iloc[-520:]

def qtile(a, p):
    return float(np.quantile(a, min(1, np.ceil((len(a) + 1) * p) / len(a))))

# ---------- 月度面板工作副本：补 10 月信用，加 11 月 PMI / 美债 / 中债 ----------
M = pd.read_csv(f"{R}/monthly_panel.csv")
M["p"] = pd.PeriodIndex(M["p"], freq="M")
M = M.set_index("p")

# 官方：央行 2026-10 金融统计（2026-11-13）
# 对实体经济人民币贷款前十月累计 10.91 万亿元；库内 9 月累计 114995 亿元 → 10 月约 -5895 亿元
oct_loans = 109100.0 - 114995.0  # -5895
oct_m1, oct_m2 = 4.4, 7.1
# 填 10 月货币与贷款（此前为 NaN）
M.at[pd.Period("2026-10", "M"), "m1"] = oct_m1
M.at[pd.Period("2026-10", "M"), "m2"] = oct_m2
M.at[pd.Period("2026-10", "M"), "loans"] = oct_loans

# 11 月行
p11 = pd.Period("2026-11", "M")
if p11 not in M.index:
    M.loc[p11] = np.nan
M.at[p11, "pmi"] = 49.4  # 国家统计局 2026-11-30
M.at[p11, "sh"] = P0
# 美 10Y：财政部官方日曲线 11-30 收盘 4.93
M.at[p11, "us10"] = 4.93
# 中债 10Y：ChinaBond 11-30 报 1.584（china-snapshot 转引，未直接抓到中债官网页面；11-09 本地序列已是 1.5874）
M.at[p11, "cn10"] = 1.584

# 重算派生列（全样本，避免只改月末）
M = M.sort_index()
M["loans12"] = M["loans"].rolling(12).sum()
M["credit_imp"] = M["loans12"] / M["loans12"].shift(12) - 1
M["credit_imp_chg3"] = M["credit_imp"] - M["credit_imp"].shift(3)
M["m1_chg3"] = M["m1"] - M["m1"].shift(3)
M["m1m2"] = M["m1"] - M["m2"]
M["m1m2_chg3"] = M["m1m2"] - M["m1m2"].shift(3)
M["pmi3"] = M["pmi"].rolling(3).mean()
M["pmi_chg3"] = M["pmi3"] - M["pmi3"].shift(3)
M["ppi_chg3"] = M["ppi"] - M["ppi"].shift(3)
M["cpi_chg3"] = M["cpi"] - M["cpi"].shift(3)
M["ppi_cpi"] = M["ppi"] - M["cpi"]
M["cn10_chg3"] = M["cn10"] - M["cn10"].shift(3)
M["cn10_pct"] = M["cn10"].rolling(120, min_periods=36).rank(pct=True)
M["us10_chg3"] = M["us10"] - M["us10"].shift(3)
M["money"] = np.where(M["cn10_chg3"] < 0, "宽货币", "紧货币")
M["credit"] = np.where(M["credit_imp_chg3"] > 0, "宽信用", "紧信用")
M["mc_regime"] = M["money"] + M["credit"]
M["growth"] = np.where(M["pmi_chg3"] > 0, "增长↑", "增长↓")
M["infl"] = np.where(M["ppi_chg3"] > 0, "通胀↑", "通胀↓")
clock_map = {"增长↑通胀↓": "复苏", "增长↑通胀↑": "过热", "增长↓通胀↑": "滞胀", "增长↓通胀↓": "衰退"}
M["clock"] = (M["growth"] + M["infl"]).map(clock_map)
for h in [1, 3, 6, 12]:
    M[f"fwd{h}m"] = M["sh"].shift(-h) / M["sh"] - 1
M["ret3m_past"] = M["sh"] / M["sh"].shift(3) - 1

# 可观测时钟：与 17_forecast 相同，shift(1) 在 tnow=2026-11 → 用 10 月时钟
tnow = pd.Period("2026-11", "M")
clk_now = M["clock"].shift(1).loc[tnow]
mc_now = M["mc_regime"].shift(1).loc[tnow]  # 10 月货币信用（已含 10 月贷款）

# 滞后对齐后的“现在”行（与 17_forecast 一致：货币/物价/IP 滞后 1 个月，PMI 不滞后）
LAG = ["m1", "m1_chg3", "m1m2", "m1m2_chg3", "m2", "credit_imp", "credit_imp_chg3", "ppi", "ppi_chg3", "cpi", "cpi_chg3", "ppi_cpi", "ip"]
Mm = M.copy()
for col in LAG:
    Mm[col] = Mm[col].shift(1)
d_old = pd.read_csv(f"{R}/daily_panel.csv", parse_dates=["date"]).set_index("date")
dd = d_old["dy_spread_pct"].resample("ME").last()
dd.index = dd.index.to_period("M")
Mm["dy_spread_pct"] = dd
Mm = Mm.loc["2008-01":]

MF = ["m1", "m1_chg3", "m1m2", "m1m2_chg3", "m2", "credit_imp_chg3", "pmi", "pmi_chg3", "ppi", "ppi_chg3", "cpi", "cpi_chg3", "ppi_cpi", "cn10_chg3", "cn10_pct", "us10_chg3"]
# 月度 now 用到 11 月行（fwd1m 对 11 月尚不可知，now() 用 dropna(subset=y) 的训练期）
m1 = now(Mm, MF + ["dy_spread_pct"], "fwd1m", 24, 10, 1)
m3 = now(Mm, MF + ["dy_spread_pct"], "fwd3m", 24, 10, 3)

# 日度层保持 11-10 读数（融资/股息/ERP 等未更新到 11-30）
S = json.load(open(f"{R}/v1_summary.json"))["current"]
daily20_p = S["daily20"]["p_up"]
daily20_asof = S["daily20"]["as_of"]
daily5_p = S["daily5"]["p_up"]
daily5_base = S["daily5"]["base_up"]

# 类比：用已补齐的 10 月向量（m1/credit_imp 现已是 10 月官方数），方法同 03_backtest
vec = ["ppi", "ppi_chg3", "cpi", "m1", "pmi3", "cn10_pct", "us10_chg3", "ret3m_past", "credit_imp"]
Z = M[vec].copy()
cur_p = pd.Period("2026-10", "M")
# 不再用 9 月 m1/credit 替换；10 月这两项现已公布
Zs = (Z - Z.loc["2009":"2024"].mean()) / Z.loc["2009":"2024"].std()
hist = Zs.loc["2009-01":"2024-10"].dropna()
dist = np.sqrt(((hist - Zs.loc[cur_p]) ** 2).sum(axis=1)).sort_values()
an_rows, seen = [], []
for p, dv in dist.items():
    if any(abs((p - s).n) < 6 for s in seen):
        continue
    seen.append(p)
    an_rows.append({
        "类比月份": str(p), "距离": round(float(dv), 2),
        "PPI": None if pd.isna(M.at[p, "ppi"]) else float(M.at[p, "ppi"]),
        "CPI": None if pd.isna(M.at[p, "cpi"]) else float(M.at[p, "cpi"]),
        "M1": None if pd.isna(M.at[p, "m1"]) else float(M.at[p, "m1"]),
        "PMI3": None if pd.isna(M.at[p, "pmi3"]) else round(float(M.at[p, "pmi3"]), 1),
        "10Y分位": None if pd.isna(M.at[p, "cn10_pct"]) else round(float(M.at[p, "cn10_pct"]), 2),
        "后1月%": None if pd.isna(M.at[p, "fwd1m"]) else round(float(M.at[p, "fwd1m"]) * 100, 1),
        "后3月%": None if pd.isna(M.at[p, "fwd3m"]) else round(float(M.at[p, "fwd3m"]) * 100, 1),
        "后6月%": None if pd.isna(M.at[p, "fwd6m"]) else round(float(M.at[p, "fwd6m"]) * 100, 1),
    })
    if len(an_rows) == 8:
        break
ant = pd.DataFrame(an_rows)
analog_up = float((ant["后1月%"] > 0).mean())
analog_shrunk = analog_up * .3 + .7 * m1["base_up"]
p_dir_1m = .5 * m1["p_up"] + .2 * daily20_p + .3 * analog_shrunk
# 1 周方向：30% 日度 5 日 + 70% 基准（v1.2/v1.1 口径），日度仍为 11-10 读数
p_dir_1w = .3 * daily5_p + .7 * daily5_base

# 3M Rapach，tnow=2026-11，滞后规则使货币/物价用 10 月，PMI 用 11 月
F = ["m1", "m1_chg3", "m1m2", "m1m2_chg3", "m2", "credit_imp_chg3", "pmi", "pmi_chg3", "ppi", "ppi_chg3", "cpi", "cpi_chg3", "ppi_cpi", "cn10_chg3", "cn10_pct", "us10_chg3", "dy_spread_pct"]
tr = Mm.loc[: tnow - 3].dropna(subset=["fwd3m"])
up = (tr["fwd3m"] > 0).astype(int)
base3 = float(up.mean())
ps = {}
ps_src = {}
for f in F:
    x = tr[f]; msk = x.notna(); v = Mm.at[tnow, f]
    if pd.isna(v):
        ps_src[f] = "skip_na"
        continue
    qq = x[msk].quantile([1 / 3, 2 / 3]).values
    sel = ((x < qq[0]) if v < qq[0] else ((x > qq[1]) if v > qq[1] else ((x >= qq[0]) & (x <= qq[1])))) & msk
    ps[f] = round(float((up[sel].sum() + 10 * base3) / (sel.sum() + 10)), 3)
    ps_src[f] = {"value": None if pd.isna(v) else round(float(v), 4), "p": ps[f]}
rapach = float(np.mean(list(ps.values())))

# 三分类 + 区间
out = {
    "版本": "v1.2",
    "预测日": "2026-11-30",
    "基准日": str(t0.date()),
    "基准收盘": round(P0, 3),
    "vol20": round(float(v20.iloc[-1]), 4),
    "vol250": round(float(v250.iloc[-1]), 4),
    "vol_mix": round(float(mix.iloc[-1]), 4),
    "可观测clock(上月)": str(clk_now),
    "可观测货币信用(上月)": str(mc_now),
    "日度层vintage": daily20_asof,
    "数据说明": {
        "上证": "sw_l1 至 11-27，11-30 用新浪 K 线 3674.492，与 11-30 收盘核验（新浪/腾讯 3674.49）一致",
        "10月金融": "央行官网 2026-10 金融统计：M1 同比 4.4%，M2 同比 7.1%；社融口径对实体人民币贷款累计 10.91 万亿 − 库内 9 月累计 114995 亿 = −5895 亿",
        "11月PMI": "国家统计局 2026-11-30：制造业 49.4%",
        "美10Y": "US Treasury Daily Treasury Yield Curve 2026-11-30，10 Yr = 4.93%",
        "中10Y": "ChinaBond 10 年 2026-11-30 = 1.584%（china-snapshot 转引中债登，未直接打开中债曲线页）；11-09 本地序列 1.5874，变动约 0.3bp",
        "日度因子": "融资/股息率/ERP/股债利差仍截至 2026-11-05 至 11-10，未更新，1 月方向层 daily20 沿用该读数",
        "事件层": "新预测不再沿用 11-10 美国 10 月 CPI 的涨-2/跌+2；该冲击已反映在 11 月路径中。政策托底与国常会已部分计入 11-27 至 11-30 价格，无新的已验证事件调整，事件层为 0。",
    },
}

for name, h, band, p_dir, base in [
    ("1W", 5, .015, p_dir_1w, daily5_base),
    ("1M", 20, .03, p_dir_1m, m1["base_up"]),
]:
    f = cal(h)
    s20 = float(v20.iloc[-1]) * np.sqrt(h / 252)
    sm = float(mix.iloc[-1]) * np.sqrt(h / 252)
    qe, qp = qtile(f["ze"].values, .8), qtile(f["zp"].values, .9)
    p_tilt = .5 * p_dir + .5 * base
    zz = f["zm"].values
    dlt = -np.quantile(zz, 1 - p_tilt)
    pu = float(np.mean(zz + dlt > np.log(1 + band) / sm))
    pdn = float(np.mean(zz + dlt < np.log(1 - band) / sm))
    p_raw = np.array([pdn, 1 - pu - pdn, pu])
    hist = f["ret"].dropna()
    clim = np.array([(hist < -band).mean(), ((hist >= -band) & (hist <= band)).mean(), (hist > band).mean()])
    if clk_now == "衰退":
        p_cal, rule = clim, "recession_clim"
    else:
        p_cal, rule = p_raw, "none"
    # 事件层 = 0
    p_evt = p_cal.copy()
    # 结算日：基准日后第 h 个交易日。这里用上证交易日历。
    future = pd.bdate_range(t0 + pd.Timedelta(days=1), periods=40)
    # 用已知指数日历周末除外；中国法定假日 12 月通常无长假（元旦是 1-1）
    # 更稳妥：从 12-01 起数交易日，剔除周末即可（2026-12 无已知长假）
    cal_days = pd.bdate_range("2026-12-01", "2027-01-15", freq="C")
    # 若有 12-31 交易、1-1 休市：bdate_range 已剔除周末，需剔除 2027-01-01
    cal_days = cal_days.difference(pd.to_datetime(["2027-01-01"]))
    resolve = cal_days[h - 1]
    out[name] = {
        "h交易日": h,
        "结算日": str(resolve.date()),
        "三分类阈值": band,
        "P(收盘高于基准)_v1方向": round(float(p_dir), 3),
        "平移用方向(收缩50%)": round(float(p_tilt), 3),
        "气候基准": [round(float(x), 3) for x in clim],
        "跌/震荡/涨(校准前)": [round(float(x), 3) for x in p_raw],
        "校准规则": rule,
        "跌/震荡/涨(v1.2校准后,未含事件层)": [round(float(x), 3) for x in p_cal],
        "80%期末区间_保形": [int(round(P0 * np.exp(-qe * s20))), int(round(P0 * np.exp(qe * s20)))],
        "90%路径区间(含盘中)_保形": [int(round(P0 * np.exp(-qp * s20))), int(round(P0 * np.exp(qp * s20)))],
        "震荡带": [int(round(P0 * (1 - band))), int(round(P0 * (1 + band)))],
        "跌/震荡/涨(含事件层)": [round(float(x), 3) for x in p_evt],
        "事件层调整": {"涨": 0.0, "跌": 0.0},
        "qe80": round(qe, 4), "qp90": round(qp, 4),
        "s20": round(s20, 4), "sm": round(sm, 4),
        "conformal_n": int(len(f)),
        "conformal_last_origin": str(f.index[-1].date()),
    }

out["macro1m"] = m1
out["macro3m_now"] = m3
out["1M_分解"] = {
    "macro1m_p_up": m1["p_up"], "daily20_p_up": daily20_p, "daily20_as_of": daily20_asof,
    "analog_up_raw": round(analog_up, 3), "analog_shrunk": round(analog_shrunk, 3),
    "p_dir": round(float(p_dir_1m), 4),
}
out["analogs"] = an_rows
out["3M"] = {
    "截至": "tnow=2026-11；货币/信贷/CPI/PPI 用 10 月（发布滞后）；PMI 用 11 月 49.4；美 10Y 用 11-30 官方 4.93；中 10Y 用 1.584",
    "基准月末收盘": 3674.492,
    "目标": "P(2027-02 月末收盘高于 2026-11 月末 3674.49)",
    "Rapach组合P(3个月后高于11月末)": round(rapach, 3),
    "基准率": round(base3, 3),
    "因子数": len(ps),
    "各因子概率": ps,
    "因子取值": ps_src,
}
# 6 个月：无已采纳的定量层。给出类比 6 个月分布与气候，不作正式概率。
a6 = ant["后6月%"].dropna()
out["6M_非正式"] = {
    "说明": "体系尚未正式采纳 6–12 个月定量层（ERP 极值仍为观察项）。以下只是 8 个宏观近邻的历史 6 个月分布，不是 v1.2 正式概率。",
    "类比后6月均值%": None if a6.empty else round(float(a6.mean()), 2),
    "类比后6月胜率": None if a6.empty else round(float((a6 > 0).mean()), 2),
    "类比后6月明细": [None if pd.isna(x) else float(x) for x in ant["后6月%"].tolist()],
}

# 10 月关键行核对
def _cell(idx, k):
    v = M.at[idx, k]
    if pd.isna(v):
        return None
    if isinstance(v, str):
        return v
    return round(float(v), 4)
oct_row = {k: _cell(pd.Period("2026-10", "M"), k)
           for k in ["m1", "m1_chg3", "m1m2", "m1m2_chg3", "m2", "loans", "credit_imp", "credit_imp_chg3", "pmi", "ppi", "cpi", "clock", "mc_regime"]}
nov_row = {k: (None if (k not in M.columns or pd.isna(M.at[p11, k])) else (M.at[p11, k] if isinstance(M.at[p11, k], str) else round(float(M.at[p11, k]), 4)))
           for k in ["m1", "pmi", "pmi3", "pmi_chg3", "cn10", "cn10_chg3", "cn10_pct", "us10", "us10_chg3", "sh", "clock", "mc_regime"]}
out["panel_check"] = {"oct": oct_row, "nov": nov_row, "clk_now": str(clk_now), "mc_now": str(mc_now)}

os.makedirs(SCRATCH, exist_ok=True)
ant.to_csv(f"{SCRATCH}/analogs-2026-11-30.csv", index=False)
M.loc["2026-07":].to_csv(f"{SCRATCH}/monthly-panel-tail-2026-11.csv")
sh.loc["2026-11-01":].to_csv(f"{SCRATCH}/sh-november-2026.csv")
json.dump(out, open(f"{SCRATCH}/v12-forecast-2026-11-30.json", "w"), ensure_ascii=False, indent=2, default=str)
print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
