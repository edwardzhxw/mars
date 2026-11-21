#!/usr/bin/env python3
"""Quick diagnostic: US close-to-close -> next China session (overnight / daytime / CTC).
Not a formal three-round backtest. Exploratory only.
Alignment: for China date t, use the latest US trading day with calendar date < t
(US close on t-1 is ~05:00 Beijing on t, before the 09:30 open).
"""
from pathlib import Path
import numpy as np
import pandas as pd

import math

class _OLSResult:
    def __init__(self, params, tvalues, pvalues, rsquared, rsquared_adj, nobs):
        self.params = params
        self.tvalues = tvalues
        self.pvalues = pvalues
        self.rsquared = rsquared
        self.rsquared_adj = rsquared_adj
        self.nobs = nobs

def _ols_hac(y, X, lags=5):
    yv = np.asarray(y, dtype=float)
    Xv = np.asarray(X, dtype=float)
    mask = np.isfinite(yv) & np.all(np.isfinite(Xv), axis=1)
    yv, Xv = yv[mask], Xv[mask]
    n, k = Xv.shape
    xtx = Xv.T @ Xv
    xtx_inv = np.linalg.pinv(xtx)
    beta = xtx_inv @ (Xv.T @ yv)
    resid = yv - Xv @ beta
    sst = np.sum((yv - yv.mean()) ** 2)
    ssr = np.sum(resid ** 2)
    r2 = 1 - ssr / sst if sst > 0 else np.nan
    r2_adj = 1 - (1 - r2) * (n - 1) / (n - k) if n > k else np.nan
    u = resid[:, None] * Xv
    S = u.T @ u
    L = int(lags)
    for lag in range(1, L + 1):
        w = 1 - lag / (L + 1)
        G = u[lag:].T @ u[:-lag]
        S += w * (G + G.T)
    cov = xtx_inv @ S @ xtx_inv
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    t = beta / np.where(se == 0, np.nan, se)
    p = np.array([
        (2 * (1 - 0.5 * (1 + math.erf(abs(tt) / math.sqrt(2))))) if np.isfinite(tt) else np.nan
        for tt in t
    ])
    names = list(X.columns)
    return _OLSResult(
        pd.Series(beta, index=names),
        pd.Series(t, index=names),
        pd.Series(p, index=names),
        r2, r2_adj, n,
    )

class _SM:
    @staticmethod
    def add_constant(X):
        X = pd.DataFrame(X).copy()
        if "const" not in X.columns:
            X.insert(0, "const", 1.0)
        return X

    class OLS:
        def __init__(self, y, X, missing="drop"):
            self.y = y
            self.X = X
        def fit(self, cov_type="HAC", cov_kwds=None):
            lags = (cov_kwds or {}).get("maxlags", 5)
            return _ols_hac(self.y, self.X, lags=lags)

sm = _SM()

DATA = Path("/workspace/ashare-forecast/data")
OUT = Path("/tmp/weekend-study-20261121/diag")
OUT.mkdir(parents=True, exist_ok=True)

def load_ohlc(path, date_col="date"):
    df = pd.read_csv(path, parse_dates=[date_col])
    df = df.rename(columns={date_col: "date"})
    df = df.sort_values("date").drop_duplicates("date")
    df = df.set_index("date")
    for c in ["open", "high", "low", "close"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

sh = load_ohlc(DATA / "sh_index_daily_em.csv")
spx = load_ohlc(DATA / "spx.csv")
ndx = load_ohlc(DATA / "ndx.csv")
it = load_ohlc(DATA / "it.csv")
cyb = load_ohlc(DATA / "cyb.csv")

def add_cn_rets(df):
    prev_close = df["close"].shift(1)
    df = df.copy()
    df["prev_close"] = prev_close
    df["on"] = np.log(df["open"] / prev_close)
    df["day"] = np.log(df["close"] / df["open"])
    df["ctc"] = np.log(df["close"] / prev_close)
    # next 5 trading-day close-to-close starting at t (includes day t)
    df["fwd5_incl"] = np.log(df["close"].shift(-4) / prev_close)
    # after day t has closed (days t+1..t+5)
    df["fwd5_excl"] = np.log(df["close"].shift(-5) / df["close"])
    df["fwd1_after"] = np.log(df["close"].shift(-1) / df["close"])
    return df

def add_us_rets(df):
    df = df.copy()
    df["us_ctc"] = np.log(df["close"] / df["close"].shift(1))
    return df

sh = add_cn_rets(sh)
it = add_cn_rets(it)
cyb = add_cn_rets(cyb)
spx = add_us_rets(spx)
ndx = add_us_rets(ndx)

def attach_us(cn, us, prefix):
    us_ret = us["us_ctc"].dropna().sort_index()
    # merge_asof: latest US date strictly before China date
    left = cn.reset_index().sort_values("date")
    right = us_ret.rename(prefix).reset_index().rename(columns={"date": "us_date"})
    out = pd.merge_asof(
        left, right, left_on="date", right_on="us_date",
        direction="backward", allow_exact_matches=False,
    )
    out["us_lag_days"] = (out["date"] - out["us_date"]).dt.days
    return out.set_index("date")

# Primary sample: valid overnight, US lag not stale (>5 calendar days = holiday gap too long still ok up to 5? use 10)
# Friday to Monday is 3 days; China Golden Week can be 7-10.

def clean(df, us_col, start, end=None):
    x = df.copy()
    x = x[x.index >= start]
    if end:
        x = x[x.index <= end]
    x = x.replace([np.inf, -np.inf], np.nan)
    need = ["on", "day", "ctc", us_col, "open", "prev_close", "close"]
    x = x.dropna(subset=need)
    # drop pathological opens (halt / bad print): |on| > 20%
    x = x[x["on"].abs() < 0.20]
    x = x[x["ctc"].abs() < 0.25]
    x = x[x[us_col].abs() < 0.25]
    # keep lags up to 10 calendar days (covers long holidays)
    x = x[x["us_lag_days"].between(1, 10)]
    return x

sh_spx = attach_us(sh, spx, "spx_lag")
sh_ndx = attach_us(sh, ndx, "ndx_lag")
it_ndx = attach_us(it, ndx, "ndx_lag")
it_spx = attach_us(it, spx, "spx_lag")
cyb_ndx = attach_us(cyb, ndx, "ndx_lag")
cyb_spx = attach_us(cyb, spx, "spx_lag")

PERIODS = {
    "2005-2012": ("2005-01-01", "2012-12-31"),
    "2013-2019": ("2013-01-01", "2019-12-31"),
    "2020-2026": ("2020-01-01", "2026-11-10"),
    "full_2005": ("2005-01-01", "2026-11-10"),
    "full_2010": ("2010-01-01", "2026-11-10"),
    "full_2014_ndx": ("2014-02-19", "2026-11-10"),
}

def ols(y, X, lags=5):
    X = sm.add_constant(X)
    res = sm.OLS(y, X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return res

def row_from_res(res, name, n, yname, xnames):
    out = {"spec": name, "y": yname, "n": int(n), "r2": res.rsquared, "r2_adj": res.rsquared_adj}
    for xn in xnames:
        if xn in res.params.index:
            out[f"b_{xn}"] = res.params[xn]
            out[f"t_{xn}"] = res.tvalues[xn]
            out[f"p_{xn}"] = res.pvalues[xn]
    if "const" in res.params.index:
        out["a"] = res.params["const"]
        out["t_a"] = res.tvalues["const"]
    return out

rows = []

def run_linear(df, us_col, label, period_name, start, end, ys=("on", "day", "ctc", "fwd5_incl", "fwd5_excl")):
    d = clean(df, us_col, start, end)
    for y in ys:
        dd = d.dropna(subset=[y])
        if len(dd) < 50:
            continue
        res = ols(dd[y], dd[[us_col]])
        rows.append(row_from_res(res, f"{label}|{period_name}|linear", len(dd), y, [us_col]))
        # asymmetry
        dd = dd.copy()
        down = (dd[us_col] < 0).astype(float)
        dd["us_down"] = dd[us_col] * down
        dd["us_up"] = dd[us_col] * (1 - down)
        res2 = ols(dd[y], dd[["us_down", "us_up"]])
        rows.append(row_from_res(res2, f"{label}|{period_name}|asym", len(dd), y, ["us_down", "us_up"]))
        # threshold dummy: I(us<=-0.02) and continuous residual
        dd["i_m2"] = (dd[us_col] <= -0.02).astype(float)
        dd["i_p2"] = (dd[us_col] >= 0.02).astype(float)
        res3 = ols(dd[y], dd[[us_col, "i_m2", "i_p2"]])
        rows.append(row_from_res(res3, f"{label}|{period_name}|thresh", len(dd), y, [us_col, "i_m2", "i_p2"]))

# Main grids
for pname, (s, e) in PERIODS.items():
    if "ndx" in pname:
        continue
    run_linear(sh_spx, "spx_lag", "SH~SPX", pname, s, e)

for pname, (s, e) in PERIODS.items():
    if pname in ("2005-2012",) and pname != "full_2014_ndx":
        # ndx starts 2014
        if s < "2014-02-19":
            s = "2014-02-19"
        if pname == "2005-2012":
            continue
    run_linear(sh_ndx, "ndx_lag", "SH~NDX", pname if not pname.startswith("full_2005") and not pname.startswith("full_2010") else "full_2014_ndx" if "full" in pname else pname, s, e)

# avoid duplicate full_2014 from the loop above - it's ok, we'll dedup in report

for pname, (s, e) in {
    "2014-2019": ("2014-02-19", "2019-12-31"),
    "2020-2026": ("2020-01-01", "2026-11-10"),
    "full_2014": ("2014-02-19", "2026-11-10"),
}.items():
    run_linear(it_ndx, "ndx_lag", "IT~NDX", pname, s, e)
    run_linear(cyb_ndx, "ndx_lag", "CYB~NDX", pname, s, e)
    run_linear(it_spx, "spx_lag", "IT~SPX", pname, s, e)

# Bucket means
def buckets(df, us_col, label, start, end):
    d = clean(df, us_col, start, end)
    edges = [-np.inf, -0.04, -0.02, -0.01, 0.0, 0.01, 0.02, 0.04, np.inf]
    names = ["<=-4%", "-4~-2%", "-2~-1%", "-1~0%", "0~1%", "1~2%", "2~4%", ">4%"]
    d = d.copy()
    d["bucket"] = pd.cut(d[us_col], bins=edges, labels=names, right=True)
    recs = []
    for b, g in d.groupby("bucket", observed=True):
        rec = {"label": label, "start": start, "bucket": str(b), "n": int(len(g)),
               "us_mean": g[us_col].mean(),
               "on_mean": g["on"].mean(), "on_med": g["on"].median(),
               "day_mean": g["day"].mean(), "ctc_mean": g["ctc"].mean(),
               "fwd5_incl": g["fwd5_incl"].mean(), "fwd5_excl": g["fwd5_excl"].mean(),
               "on_pos": (g["on"] > 0).mean(), "ctc_pos": (g["ctc"] > 0).mean(),
               "gap_same_sign": (np.sign(g["on"]) == np.sign(g[us_col])).mean()}
        recs.append(rec)
    # special: us <= -2%
    g = d[d[us_col] <= -0.02]
    recs.append({"label": label, "start": start, "bucket": "I(<=-2%)", "n": int(len(g)),
                 "us_mean": g[us_col].mean() if len(g) else np.nan,
                 "on_mean": g["on"].mean() if len(g) else np.nan,
                 "on_med": g["on"].median() if len(g) else np.nan,
                 "day_mean": g["day"].mean() if len(g) else np.nan,
                 "ctc_mean": g["ctc"].mean() if len(g) else np.nan,
                 "fwd5_incl": g["fwd5_incl"].mean() if len(g) else np.nan,
                 "fwd5_excl": g["fwd5_excl"].mean() if len(g) else np.nan,
                 "on_pos": (g["on"] > 0).mean() if len(g) else np.nan,
                 "ctc_pos": (g["ctc"] > 0).mean() if len(g) else np.nan,
                 "gap_same_sign": (np.sign(g["on"]) == np.sign(g[us_col])).mean() if len(g) else np.nan})
    return pd.DataFrame(recs)

bkt_list = [
    buckets(sh_spx, "spx_lag", "SH~SPX 2005+", "2005-01-01", "2026-11-10"),
    buckets(sh_spx, "spx_lag", "SH~SPX 2013-19", "2013-01-01", "2019-12-31"),
    buckets(sh_spx, "spx_lag", "SH~SPX 2020+", "2020-01-01", "2026-11-10"),
    buckets(sh_ndx, "ndx_lag", "SH~NDX 2014+", "2014-02-19", "2026-11-10"),
    buckets(sh_ndx, "ndx_lag", "SH~NDX 2020+", "2020-01-01", "2026-11-10"),
    buckets(it_ndx, "ndx_lag", "IT~NDX 2014+", "2014-02-19", "2026-11-10"),
    buckets(cyb_ndx, "ndx_lag", "CYB~NDX 2014+", "2014-02-19", "2026-11-10"),
]
bkts = pd.concat(bkt_list, ignore_index=True)

# Correlations
def corr_block(df, us_col, label, start, end):
    d = clean(df, us_col, start, end)
    rec = {"label": label, "n": len(d)}
    for y in ["on", "day", "ctc", "fwd5_incl", "fwd5_excl"]:
        rec[f"corr_{y}"] = d[y].corr(d[us_col])
        rec[f"n_{y}"] = d[y].notna().sum()
    return rec

corrs = pd.DataFrame([
    corr_block(sh_spx, "spx_lag", "SH~SPX 2005+", "2005-01-01", "2026-11-10"),
    corr_block(sh_spx, "spx_lag", "SH~SPX 2013-19", "2013-01-01", "2019-12-31"),
    corr_block(sh_spx, "spx_lag", "SH~SPX 2020+", "2020-01-01", "2026-11-10"),
    corr_block(sh_ndx, "ndx_lag", "SH~NDX 2014+", "2014-02-19", "2026-11-10"),
    corr_block(sh_ndx, "ndx_lag", "SH~NDX 2020+", "2020-01-01", "2026-11-10"),
    corr_block(it_ndx, "ndx_lag", "IT~NDX 2014+", "2014-02-19", "2026-11-10"),
    corr_block(cyb_ndx, "ndx_lag", "CYB~NDX 2014+", "2014-02-19", "2026-11-10"),
    corr_block(it_spx, "spx_lag", "IT~SPX 2014+", "2014-02-19", "2026-11-10"),
])

# Unconditional baselines
base_rows = []
for label, df, us_col, s, e in [
    ("SH 2005+", sh_spx, "spx_lag", "2005-01-01", "2026-11-10"),
    ("SH 2014+", sh_ndx, "ndx_lag", "2014-02-19", "2026-11-10"),
    ("IT 2014+", it_ndx, "ndx_lag", "2014-02-19", "2026-11-10"),
    ("CYB 2014+", cyb_ndx, "ndx_lag", "2014-02-19", "2026-11-10"),
]:
    d = clean(df, us_col, s, e)
    base_rows.append({
        "label": label, "n": len(d),
        "on": d["on"].mean(), "day": d["day"].mean(), "ctc": d["ctc"].mean(),
        "fwd5_incl": d["fwd5_incl"].mean(), "fwd5_excl": d["fwd5_excl"].mean(),
        "on_pos": (d["on"]>0).mean(), "ctc_pos": (d["ctc"]>0).mean(),
        "ctc_std": d["ctc"].std(), "on_std": d["on"].std(),
    })
base = pd.DataFrame(base_rows)

# Event-study: NDX <= -2%, subsequent SH 5-day three-class from prev close
# 1-week thresholds in the system are ±1.5% for 1 week. Use simple return not log for this table.

def event_study(cn, us, us_name, thresh=-0.02, start="2014-02-19", end="2026-11-10"):
    d = clean(attach_us(cn, us, "us_lag") if "us_lag" not in cn.columns else cn, "us_lag" if "us_lag" in cn.columns else us_name, start, end)
    # re-attach consistently
    return d

# Use already attached frames
def events(df, us_col, start, end, name):
    d = clean(df, us_col, start, end).copy()
    # simple 5-day return from prev close: close_{t+4}/prev_close - 1
    # we have log fwd5_incl; also compute simple
    d["simple_on"] = d["open"]/d["prev_close"] - 1
    d["simple_ctc"] = d["close"]/d["prev_close"] - 1
    # need close t+4
    # reconstruct from log is approx; better merge close.shift
    ev = d[d[us_col] <= -0.02]
    out = {
        "name": name, "n_events": int(len(ev)),
        "us_mean": ev[us_col].mean(),
        "gap_down_share": float((ev["simple_on"] < 0).mean()),
        "same_sign_gap": float((np.sign(ev["on"]) == np.sign(ev[us_col])).mean()),
        "mean_on": ev["simple_on"].mean(),
        "mean_day_log": ev["day"].mean(),
        "mean_ctc": ev["simple_ctc"].mean(),
        "mean_fwd5_incl_log": ev["fwd5_incl"].mean(),
        "mean_fwd5_excl_log": ev["fwd5_excl"].mean(),
        "ctc_down_share": float((ev["simple_ctc"] < 0).mean()),
        # 1-week three-class from prev close using log~simple: exp(fwd5_incl)-1
        "w_down_1p5": float((np.exp(ev["fwd5_incl"]) - 1 < -0.015).mean()),
        "w_up_1p5": float((np.exp(ev["fwd5_incl"]) - 1 > 0.015).mean()),
        "m_down_3p": float((np.exp(ev["fwd5_excl"]) - 1 < -0.03).mean()) if ev["fwd5_excl"].notna().any() else np.nan,
    }
    # unconditional 5-day three-class
    out["uncond_w_down_1p5"] = float((np.exp(d["fwd5_incl"]) - 1 < -0.015).mean())
    out["uncond_w_up_1p5"] = float((np.exp(d["fwd5_incl"]) - 1 > 0.015).mean())
    out["uncond_mean_fwd5_incl"] = d["fwd5_incl"].mean()
    out["uncond_mean_on"] = (d["open"]/d["prev_close"]-1).mean()
    return out

ev_rows = [
    events(sh_ndx, "ndx_lag", "2014-02-19", "2026-11-10", "SH NDX<=-2% 2014+"),
    events(sh_ndx, "ndx_lag", "2020-01-01", "2026-11-10", "SH NDX<=-2% 2020+"),
    events(sh_spx, "spx_lag", "2005-01-01", "2026-11-10", "SH SPX<=-2% 2005+"),
    events(sh_spx, "spx_lag", "2020-01-01", "2026-11-10", "SH SPX<=-2% 2020+"),
    events(it_ndx, "ndx_lag", "2014-02-19", "2026-11-10", "IT NDX<=-2% 2014+"),
    events(cyb_ndx, "ndx_lag", "2014-02-19", "2026-11-10", "CYB NDX<=-2% 2014+"),
]
# also SPX <= -1% and continuous comparison already in buckets

# Beta comparison: is 2% special? residual after linear
# Already in thresh specs.

res_df = pd.DataFrame(rows)
res_df.to_csv(OUT / "ols.csv", index=False)
bkts.to_csv(OUT / "buckets.csv", index=False)
corrs.to_csv(OUT / "corrs.csv", index=False)
base.to_csv(OUT / "baseline.csv", index=False)
pd.DataFrame(ev_rows).to_csv(OUT / "events.csv", index=False)

# Pretty print key results
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
pd.set_option("display.float_format", lambda v: f"{v:.4f}")

print("===== BASELINE =====")
print(base.to_string(index=False))
print("\n===== CORRELATIONS =====")
print(corrs.to_string(index=False))
print("\n===== EVENTS I(US<=-2%) =====")
print(pd.DataFrame(ev_rows).to_string(index=False))

print("\n===== OLS linear key (on/day/ctc) =====")
key = res_df[res_df["spec"].str.contains("linear") & res_df["y"].isin(["on","day","ctc","fwd5_incl","fwd5_excl"])].copy()
# keep unique-ish main ones
cols = [c for c in key.columns if c.startswith("b_") or c.startswith("t_") or c in ("spec","y","n","r2","a")]
print(key[cols].to_string(index=False))

print("\n===== OLS asym on/ctc =====")
key2 = res_df[res_df["spec"].str.contains("asym") & res_df["y"].isin(["on","ctc","fwd5_incl","fwd5_excl"])].copy()
cols2 = [c for c in key2.columns if c.startswith("b_") or c.startswith("t_") or c in ("spec","y","n","r2")]
print(key2[cols2].to_string(index=False))

print("\n===== OLS thresh on/ctc (linear + I(<=-2%) + I(>=+2%)) =====")
key3 = res_df[res_df["spec"].str.contains("thresh") & res_df["y"].isin(["on","ctc","fwd5_incl"])].copy()
cols3 = [c for c in key3.columns if c.startswith("b_") or c.startswith("t_") or c in ("spec","y","n","r2")]
print(key3[cols3].to_string(index=False))

print("\n===== BUCKETS =====")
show = bkts.copy()
for c in ["us_mean","on_mean","on_med","day_mean","ctc_mean","fwd5_incl","fwd5_excl","on_pos","ctc_pos","gap_same_sign"]:
    if c in show.columns:
        show[c] = show[c] * (100 if c not in ("on_pos","ctc_pos","gap_same_sign") else 1)
print(show.to_string(index=False))

# Sample sizes / date coverage
print("\n===== COVERAGE =====")
d = clean(sh_spx, "spx_lag", "2005-01-01", "2026-11-10")
print("SH~SPX 2005+", d.index.min().date(), d.index.max().date(), "n", len(d), "us<=-2%", int((d.spx_lag<=-0.02).sum()), "us<=-4%", int((d.spx_lag<=-0.04).sum()))
d2 = clean(sh_ndx, "ndx_lag", "2014-02-19", "2026-11-10")
print("SH~NDX 2014+", d2.index.min().date(), d2.index.max().date(), "n", len(d2), "us<=-2%", int((d2.ndx_lag<=-0.02).sum()), "us<=-4%", int((d2.ndx_lag<=-0.04).sum()))
print("NDX last date in file", ndx.index.max().date(), "SPX", spx.index.max().date(), "SH", sh.index.max().date())

