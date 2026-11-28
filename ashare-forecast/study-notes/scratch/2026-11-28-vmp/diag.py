#!/usr/bin/env python3
"""Quick diagnostic: lagged realized vol vs subsequent A-share index returns.
Not a formal backtest. Data cutoff is whatever is in local CSVs.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path("/workspace/ashare-forecast/study-notes/scratch/2026-11-28-vmp")
OUT.mkdir(parents=True, exist_ok=True)
DATA = Path("/workspace/ashare-forecast/data")


def newey_west_t(x: np.ndarray, lags: int) -> float:
    """t-stat for mean of x with NW HAC."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 8:
        return np.nan
    mu = x.mean()
    u = x - mu
    gamma0 = np.dot(u, u) / n
    var = gamma0
    L = min(lags, n - 1)
    for lag in range(1, L + 1):
        w = 1.0 - lag / (L + 1)
        g = np.dot(u[lag:], u[:-lag]) / n
        var += 2 * w * g
    se = np.sqrt(max(var, 0.0) / n)
    return mu / se if se > 0 else np.nan


def ols_hac(y: np.ndarray, X: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """y = X b + e, HAC se. Returns beta, se, t."""
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    n, k = X.shape
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ beta
    meat = np.zeros((k, k))
    # lag 0
    xe = X * e[:, None]
    meat += xe.T @ xe
    L = min(lags, n - 1)
    for lag in range(1, L + 1):
        w = 1.0 - lag / (L + 1)
        g = xe[lag:].T @ xe[:-lag]
        meat += w * (g + g.T)
    xtx = X.T @ X
    try:
        xtx_inv = np.linalg.inv(xtx)
    except np.linalg.LinAlgError:
        return beta, np.full(k, np.nan), np.full(k, np.nan)
    vcov = xtx_inv @ meat @ xtx_inv
    se = np.sqrt(np.maximum(np.diag(vcov), 0.0))
    t = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    return beta, se, t


def load_index(path: Path, date_col="date", close_col="close") -> pd.DataFrame:
    df = pd.read_csv(path)
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.sort_values(date_col).drop_duplicates(date_col)
    out = pd.DataFrame({"date": df[date_col].to_numpy(), "close": df[close_col].astype(float).to_numpy()})
    out["ret"] = out["close"].pct_change()
    return out.dropna(subset=["ret"]).reset_index(drop=True)


def load_rf() -> pd.Series:
    b = pd.read_csv(DATA / "bond_cn_us_rate.csv")
    b["日期"] = pd.to_datetime(b["日期"])
    # Prefer 2Y China treasury when available, else 10Y (worse, only as fallback)
    s2 = pd.to_numeric(b["中国国债收益率2年"], errors="coerce")
    s10 = pd.to_numeric(b["中国国债收益率10年"], errors="coerce")
    rf_ann = s2.fillna(s10)
    s = pd.Series(rf_ann.to_numpy() / 100.0, index=b["日期"])
    s = s[s.notna()].sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s


def monthly_panel(daily: pd.DataFrame, rf: pd.Series) -> pd.DataFrame:
    d = daily.copy()
    d["ym"] = d["date"].dt.to_period("M")
    rows = []
    for ym, g in d.groupby("ym"):
        g = g.dropna(subset=["ret"])
        if len(g) < 8:
            continue
        r = g["ret"].to_numpy()
        # Cederburg-style realized variance, monthly, then annualized vol
        rv_m = (22.0 / len(r)) * np.sum(r ** 2)
        vol_ann = np.sqrt(252.0 * np.mean(r ** 2))
        mret = float(g["close"].iloc[-1] / g["close"].iloc[0] * (1 + r[0]) - 1) if False else float(
            (1 + pd.Series(r)).prod() - 1
        )
        end = g["date"].iloc[-1]
        # risk-free: last available annualized yield before/on month end, monthly
        rf_avail = rf.loc[:end]
        if len(rf_avail):
            rf_m = float(rf_avail.iloc[-1]) / 12.0
        else:
            rf_m = np.nan
        rows.append(
            {
                "ym": str(ym),
                "end": end,
                "n_days": int(len(g)),
                "mret": mret,
                "mret_ex": mret - rf_m if np.isfinite(rf_m) else np.nan,
                "rf_m": rf_m,
                "rv": rv_m,
                "vol_ann": vol_ann,
            }
        )
    m = pd.DataFrame(rows)
    m["lag_rv"] = m["rv"].shift(1)
    m["lag_vol_ann"] = m["vol_ann"].shift(1)
    m["next_vol_ann"] = m["vol_ann"].shift(-1)  # not used
    return m.dropna(subset=["lag_rv", "mret"]).reset_index(drop=True)


def quintile_table(m: pd.DataFrame, ret_col="mret", lag_col="lag_vol_ann") -> pd.DataFrame:
    x = m.copy()
    x["q"] = pd.qcut(x[lag_col], 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"], duplicates="drop")
    rows = []
    for q, g in x.groupby("q", observed=True):
        r = g[ret_col].to_numpy()
        v_next = g["vol_ann"].to_numpy()  # contemporaneous month vol (the realization after lag vol)
        # lag vol is previous month; this month's vol and return
        mu = float(np.mean(r))
        var = float(np.var(r, ddof=1)) if len(r) > 1 else np.nan
        rows.append(
            {
                "q": str(q),
                "n": int(len(g)),
                "lag_vol_mean": float(g[lag_col].mean()),
                "this_vol_mean": float(np.mean(v_next)),
                "mean_ret": mu,
                "mean_ret_ann": mu * 12,
                "std_ret": float(np.std(r, ddof=1)) if len(r) > 1 else np.nan,
                "mv_tradeoff": mu / var if var and var > 0 else np.nan,
                "p_down3": float(np.mean(r < -0.03)),
                "p_up3": float(np.mean(r > 0.03)),
                "p_flat3": float(np.mean((r >= -0.03) & (r <= 0.03))),
                "t_mean": newey_west_t(r, 2),
            }
        )
    return pd.DataFrame(rows)


def vmp_stats(m: pd.DataFrame, ret_col="mret") -> dict:
    r = m[ret_col].to_numpy()
    rv = m["lag_rv"].to_numpy()
    ok = np.isfinite(r) & np.isfinite(rv) & (rv > 0)
    r, rv = r[ok], rv[ok]
    raw_std = np.std(r, ddof=1)
    # in-sample c so managed has same uncond std (same convention as MM; mild look-ahead on c only)
    raw_scale = r / rv
    c = raw_std / np.std(raw_scale, ddof=1)
    vmp = c / rv * r
    # Sharpes annualized
    def sharpe(x):
        return (np.mean(x) * 12) / (np.std(x, ddof=1) * np.sqrt(12))

    # spanning: vmp = a + b * r + e, monthly, NW lag 2, alpha annualized *12
    X = np.column_stack([np.ones(len(r)), r])
    beta, se, t = ols_hac(vmp, X, lags=2)
    return {
        "n": int(len(r)),
        "c": float(c),
        "raw_mean_ann": float(np.mean(r) * 12),
        "raw_vol_ann": float(np.std(r, ddof=1) * np.sqrt(12)),
        "raw_sharpe": float(sharpe(r)),
        "vmp_mean_ann": float(np.mean(vmp) * 12),
        "vmp_vol_ann": float(np.std(vmp, ddof=1) * np.sqrt(12)),
        "vmp_sharpe": float(sharpe(vmp)),
        "dsharpe": float(sharpe(vmp) - sharpe(r)),
        "alpha_ann": float(beta[0] * 12),
        "alpha_t": float(t[0]),
        "beta": float(beta[1]),
        "beta_t": float(t[1]),
    }


def ic_stats(m: pd.DataFrame, ret_col="mret", lag_col="lag_vol_ann") -> dict:
    x = m[lag_col].to_numpy()
    y = m[ret_col].to_numpy()
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    ic = float(np.corrcoef(x, y)[0, 1])
    # IC t via OLS y = a + b x, t on b is not IC t; report both Pearson and OLS
    X = np.column_stack([np.ones(len(x)), x])
    beta, se, t = ols_hac(y, X, lags=2)
    # Fisher-ish simple t for corr
    n = len(x)
    t_ic = ic * np.sqrt((n - 2) / max(1 - ic**2, 1e-12)) if n > 2 else np.nan
    return {
        "n": int(n),
        "ic": ic,
        "t_ic_simple": float(t_ic),
        "ols_b": float(beta[1]),
        "ols_t": float(t[1]),
        "ols_a": float(beta[0]),
    }


def add_sigma20(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.copy()
    # 20-day realized vol, annualized, using last 20 daily returns ending today
    d["var20"] = d["ret"].rolling(20).apply(lambda r: float(np.mean(r**2)), raw=True)
    d["sig20"] = np.sqrt(252.0 * d["var20"])
    # next 5 and 20 day close-to-close returns
    d["fwd5"] = d["close"].shift(-5) / d["close"] - 1
    d["fwd20"] = d["close"].shift(-20) / d["close"] - 1
    return d


def weekly_like_table(d: pd.DataFrame, fwd="fwd5", band=0.015) -> pd.DataFrame:
    # use Friday or last trading day of week to reduce overlap a bit; still overlap in fwd20
    x = d.dropna(subset=["sig20", fwd]).copy()
    x["dow"] = x["date"].dt.dayofweek
    # last trading day of ISO week
    x["week"] = x["date"].dt.to_period("W-FRI")
    last = x.groupby("week", sort=True).tail(1)
    last = last.copy()
    last["q"] = pd.qcut(last["sig20"], 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"], duplicates="drop")
    rows = []
    for q, g in last.groupby("q", observed=True):
        r = g[fwd].to_numpy()
        rows.append(
            {
                "q": str(q),
                "n": int(len(g)),
                "sig20_mean": float(g["sig20"].mean()),
                "mean_fwd": float(np.mean(r)),
                "p_down": float(np.mean(r < -band)),
                "p_flat": float(np.mean((r >= -band) & (r <= band))),
                "p_up": float(np.mean(r > band)),
                "t_mean": newey_west_t(r, 4 if fwd == "fwd5" else 8),
            }
        )
    return pd.DataFrame(rows), last


def sample_mask(m: pd.DataFrame, start: str | None, end: str | None) -> pd.Series:
    s = pd.Series(True, index=m.index)
    if start:
        s &= m["end"] >= pd.Timestamp(start)
    if end:
        s &= m["end"] <= pd.Timestamp(end)
    return s


def fmt_pct(x, nd=2):
    if x is None or not np.isfinite(x):
        return "NA"
    return f"{100*x:.{nd}f}%"


def fmt(x, nd=3):
    if x is None or not np.isfinite(x):
        return "NA"
    return f"{x:.{nd}f}"


# --------- load ----------
rf = load_rf()
print("RF dates", rf.index.min().date(), rf.index.max().date(), "n", len(rf), "last", float(rf.iloc[-1]))

indexes = {
    "SH": load_index(DATA / "sh_index_daily_em.csv"),
    "HS300": load_index(DATA / "hs300_daily_em.csv"),
    "CSI500": load_index(DATA / "csi500.csv"),
    "CYB": load_index(DATA / "cyb.csv"),
}
for k, v in indexes.items():
    print(k, v["date"].min().date(), v["date"].max().date(), "n", len(v))

windows = [
    ("full_avail", None, None),
    ("1991-2004", "1991-01-01", "2004-12-31"),
    ("2005-2014", "2005-01-01", "2014-12-31"),
    ("2015-2019", "2015-01-01", "2019-12-31"),
    ("2020-2026", "2020-01-01", "2026-12-31"),
    ("2013-2026", "2013-01-01", "2026-12-31"),  # official backtest start-ish
]

# monthly diagnostics
all_q = []
all_vmp = []
all_ic = []
monthly = {}
for name, daily in indexes.items():
    m = monthly_panel(daily, rf)
    monthly[name] = m
    m.to_csv(OUT / f"monthly_{name}.csv", index=False)
    for wname, a, b in windows:
        mask = sample_mask(m, a, b)
        sub = m.loc[mask].copy()
        if name != "SH" and wname == "1991-2004":
            continue
        if len(sub) < 24:
            continue
        qtab = quintile_table(sub, ret_col="mret")
        qtab.insert(0, "index", name)
        qtab.insert(1, "window", wname)
        all_q.append(qtab)
        # also excess if enough rf
        if sub["mret_ex"].notna().sum() >= 24:
            qex = quintile_table(sub.dropna(subset=["mret_ex"]), ret_col="mret_ex")
            qex.insert(0, "index", name + "_ex")
            qex.insert(1, "window", wname)
            all_q.append(qex)
        st = vmp_stats(sub, ret_col="mret")
        st.update({"index": name, "window": wname, "ret_col": "mret"})
        all_vmp.append(st)
        if sub["mret_ex"].notna().sum() >= 24:
            stex = vmp_stats(sub.dropna(subset=["mret_ex"]), ret_col="mret_ex")
            stex.update({"index": name, "window": wname, "ret_col": "mret_ex"})
            all_vmp.append(stex)
        ic = ic_stats(sub, ret_col="mret")
        ic.update({"index": name, "window": wname, "ret_col": "mret"})
        all_ic.append(ic)
        if sub["mret_ex"].notna().sum() >= 24:
            icx = ic_stats(sub.dropna(subset=["mret_ex"]), ret_col="mret_ex")
            icx.update({"index": name, "window": wname, "ret_col": "mret_ex"})
            all_ic.append(icx)

qdf = pd.concat(all_q, ignore_index=True)
vdf = pd.DataFrame(all_vmp)
idf = pd.DataFrame(all_ic)
qdf.to_csv(OUT / "quintiles_monthly.csv", index=False)
vdf.to_csv(OUT / "vmp_monthly.csv", index=False)
idf.to_csv(OUT / "ic_monthly.csv", index=False)

# weekly-like using Friday/week-end sigma20
week_rows = []
week_ic = []
current = []
for name, daily in indexes.items():
    d = add_sigma20(daily)
    last_ok = d.dropna(subset=["sig20"]).iloc[-1]
    current.append(
        {
            "index": name,
            "last_date": str(last_ok["date"].date()),
            "close": float(last_ok["close"]),
            "sig20": float(last_ok["sig20"]),
            "sig20_pct_full": float((d["sig20"].dropna() <= last_ok["sig20"]).mean()),
            "sig20_pct_2013": float(
                (d.loc[d["date"] >= "2013-01-01", "sig20"].dropna() <= last_ok["sig20"]).mean()
            ),
        }
    )
    for fwd, band, wname in [("fwd5", 0.015, "1W"), ("fwd20", 0.03, "1M")]:
        # full and 2013+
        for label, sl in [
            ("full_avail", d),
            ("2013-2026", d[d["date"] >= "2013-01-01"]),
            ("2005-2014", d[(d["date"] >= "2005-01-01") & (d["date"] <= "2014-12-31")]),
            ("2015-2019", d[(d["date"] >= "2015-01-01") & (d["date"] <= "2019-12-31")]),
            ("2020-2026", d[d["date"] >= "2020-01-01"]),
        ]:
            tab, last = weekly_like_table(sl, fwd=fwd, band=band)
            if last is None or len(last) < 30:
                continue
            tab.insert(0, "index", name)
            tab.insert(1, "window", label)
            tab.insert(2, "horizon", wname)
            week_rows.append(tab)
            ic = ic_stats(
                last.rename(columns={"sig20": "lag_vol_ann", fwd: "mret"}),
                ret_col="mret",
                lag_col="lag_vol_ann",
            )
            # fix t lags: reuse ols already lag 2; ok as rough
            ic.update({"index": name, "window": label, "horizon": wname})
            week_ic.append(ic)

wdf = pd.concat(week_rows, ignore_index=True)
widf = pd.DataFrame(week_ic)
cdf = pd.DataFrame(current)
wdf.to_csv(OUT / "quintiles_weekend.csv", index=False)
widf.to_csv(OUT / "ic_weekend.csv", index=False)
cdf.to_csv(OUT / "current_sig20.csv", index=False)

# write a compact summary
lines = []
lines.append("VMP / lagged-vol diagnostic  (NOT a formal backtest)")
lines.append("Price indexes, no dividends. RF = China 2Y treasury (fallback 10Y), /12.")
lines.append("Monthly RV: (22/J)*sum(r^2). VMP c chosen in-sample to match uncond vol.")
lines.append("")
lines.append("=== DATA COVERAGE ===")
for name, daily in indexes.items():
    lines.append(f"{name}: {daily['date'].min().date()} to {daily['date'].max().date()}, n={len(daily)}")
lines.append(f"RF: {rf.index.min().date()} to {rf.index.max().date()}")
lines.append("")
lines.append("=== CURRENT sig20 ===")
lines.append(cdf.to_string(index=False))
lines.append("")
lines.append("=== MONTHLY IC (lag vol -> this month return) ===")
show = idf[idf["ret_col"] == "mret"][["index", "window", "n", "ic", "t_ic_simple", "ols_t"]]
lines.append(show.to_string(index=False))
lines.append("")
lines.append("=== MONTHLY VMP vs raw (simple returns) ===")
show = vdf[vdf["ret_col"] == "mret"][
    ["index", "window", "n", "raw_mean_ann", "raw_sharpe", "vmp_mean_ann", "vmp_sharpe", "dsharpe", "alpha_ann", "alpha_t", "beta"]
]
lines.append(show.to_string(index=False))
lines.append("")
lines.append("=== MONTHLY QUINTILES SH simple returns ===")
show = qdf[(qdf["index"] == "SH")]
lines.append(show.to_string(index=False))
lines.append("")
lines.append("=== WEEKEND-SAMPLED sig20 IC ===")
lines.append(widf[["index", "window", "horizon", "n", "ic", "t_ic_simple", "ols_t"]].to_string(index=False))
lines.append("")
lines.append("=== WEEKEND-SAMPLED QUINTILES SH ===")
show = wdf[wdf["index"] == "SH"]
lines.append(show.to_string(index=False))
text = "\n".join(lines)
(OUT / "summary.txt").write_text(text)
print(text)
