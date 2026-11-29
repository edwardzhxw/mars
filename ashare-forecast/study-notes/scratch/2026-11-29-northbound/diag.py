#!/usr/bin/env python3
"""Weekend diagnostic: northbound net flow vs SH / HS300 forward returns.
Not a formal backtest. Data: East Money RPT_MUTUAL_DEAL_HISTORY.
Net flow ends 2024-08-16 (exchanges stopped publishing buy/sell on 2024-08-19).
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

OUT = Path("/workspace/ashare-forecast/study-notes/scratch/2026-11-29-northbound")
OUT.mkdir(parents=True, exist_ok=True)
RAW = OUT / "raw"
RAW.mkdir(exist_ok=True)

UA = {"User-Agent": "Mozilla/5.0 (research; diagnostic)"}


def fetch_page(typ: str, page: int, size: int = 50) -> dict:
    filt = urllib.parse.quote(f'(MUTUAL_TYPE="{typ}")')
    url = (
        "https://datacenter-web.eastmoney.com/api/data/v1/get"
        "?sortColumns=TRADE_DATE&sortTypes=-1"
        f"&pageSize={size}&pageNumber={page}"
        "&reportName=RPT_MUTUAL_DEAL_HISTORY&columns=ALL"
        "&source=WEB&client=WEB"
        f"&filter={filt}"
    )
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def download_type(typ: str) -> pd.DataFrame:
    dest = RAW / f"mutual_{typ}.csv"
    if dest.exists() and dest.stat().st_size > 1000:
        df = pd.read_csv(dest)
        print(f"cache {typ}: {len(df)} rows {df['TRADE_DATE'].min()}..{df['TRADE_DATE'].max()}")
        return df
    first = fetch_page(typ, 1)
    pages = int((first.get("result") or {}).get("pages") or 0)
    rows = list((first.get("result") or {}).get("data") or [])
    print(f"type {typ}: pages={pages}, first batch={len(rows)}")
    for p in range(2, pages + 1):
        time.sleep(0.12)
        d = fetch_page(typ, p)
        batch = (d.get("result") or {}).get("data") or []
        if not batch:
            print(f"  empty page {p}")
            continue
        rows.extend(batch)
        if p % 10 == 0 or p == pages:
            print(f"  {typ} page {p}/{pages}, rows={len(rows)}")
    df = pd.DataFrame(rows)
    df.to_csv(dest, index=False)
    print(f"saved {dest} n={len(df)}")
    return df


def ic_corr(x, y):
    m = pd.concat([x, y], axis=1).dropna()
    if len(m) < 20:
        return np.nan, np.nan, len(m)
    r, p = stats.pearsonr(m.iloc[:, 0], m.iloc[:, 1])
    return float(r), float(p), int(len(m))


def tercile_stats(signal: pd.Series, ret: pd.Series):
    m = pd.concat({"s": signal, "r": ret}, axis=1).dropna()
    if len(m) < 30:
        return []
    try:
        m["g"] = pd.qcut(m["s"], 3, labels=["low", "mid", "high"], duplicates="drop")
    except ValueError:
        return []
    out = []
    for g, part in m.groupby("g", observed=True):
        out.append(
            {
                "group": str(g),
                "n": int(len(part)),
                "mean_ret": float(part["r"].mean()),
                "median_ret": float(part["r"].median()),
                "hit_up": float((part["r"] > 0).mean()),
            }
        )
    return out


def class_freq(ret: pd.Series, band: float):
    r = ret.dropna()
    if len(r) == 0:
        return {}
    return {
        "n": int(len(r)),
        "p_down": float((r < -band).mean()),
        "p_range": float(((r >= -band) & (r <= band)).mean()),
        "p_up": float((r > band).mean()),
    }


def oos_r2(y: pd.Series, x: pd.Series, min_train: int = 52):
    """Expanding-window univariate OOS R2 vs historical mean. Non-overlapping series."""
    df = pd.concat({"y": y, "x": x}, axis=1).dropna()
    if len(df) <= min_train + 10:
        return None
    ys, xs = df["y"].to_numpy(), df["x"].to_numpy()
    preds, benches, actual = [], [], []
    for t in range(min_train, len(df)):
        Xtr = np.column_stack([np.ones(t), xs[:t]])
        ytr = ys[:t]
        try:
            coef, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
        except np.linalg.LinAlgError:
            continue
        pred = coef[0] + coef[1] * xs[t]
        bench = ytr.mean()
        preds.append(pred)
        benches.append(bench)
        actual.append(ys[t])
    actual = np.asarray(actual)
    preds = np.asarray(preds)
    benches = np.asarray(benches)
    sse_m = np.sum((actual - preds) ** 2)
    sse_b = np.sum((actual - benches) ** 2)
    ros = 1 - sse_m / sse_b if sse_b > 0 else np.nan
    # sign hit of predicted direction vs actual
    sign_hit = float(np.mean(np.sign(preds) == np.sign(actual)))
    bench_up = float((actual > 0).mean())
    return {
        "n_oos": int(len(actual)),
        "R2_OOS": float(ros),
        "sign_hit": sign_hit,
        "actual_up_rate": bench_up,
        "mean_pred": float(preds.mean()),
        "mean_actual": float(actual.mean()),
    }


def main():
    d001 = download_type("001")
    d003 = download_type("003")
    d005 = download_type("005")

    def prep(df, prefix):
        d = df.copy()
        d["date"] = pd.to_datetime(d["TRADE_DATE"]).dt.normalize()
        d = d.sort_values("date").drop_duplicates("date", keep="last")
        out = d[["date"]].copy()
        out[f"{prefix}_net"] = pd.to_numeric(d["NET_DEAL_AMT"], errors="coerce")
        out[f"{prefix}_buy"] = pd.to_numeric(d["BUY_AMT"], errors="coerce")
        out[f"{prefix}_sell"] = pd.to_numeric(d["SELL_AMT"], errors="coerce")
        out[f"{prefix}_deal"] = pd.to_numeric(d["DEAL_AMT"], errors="coerce")
        return out

    a = prep(d001, "hgt")
    b = prep(d003, "sgt")
    c = prep(d005, "nb")
    flow = a.merge(b, on="date", how="outer").merge(c, on="date", how="outer")
    flow = flow.sort_values("date")
    # consistency: 005 vs 001+003 when both nets exist
    both = flow.dropna(subset=["hgt_net", "sgt_net", "nb_net"])
    if len(both):
        diff = (both["nb_net"] - both["hgt_net"] - both["sgt_net"]).abs()
        print(
            f"005 vs 001+003: n={len(both)} median_abs_diff={diff.median():.4f} "
            f"p95={diff.quantile(0.95):.4f} max={diff.max():.4f}"
        )
    last_net = flow.dropna(subset=["nb_net"]).iloc[-1]
    first_net = flow.dropna(subset=["nb_net"]).iloc[0]
    print(
        f"nb_net coverage: {first_net['date'].date()} .. {last_net['date'].date()} "
        f"n={flow['nb_net'].notna().sum()} last_net={last_net['nb_net']}"
    )

    # indices
    sh = pd.read_csv("/workspace/ashare-forecast/data/sh_index_daily_em.csv", parse_dates=["date"])
    hs = pd.read_csv("/workspace/ashare-forecast/data/hs300_daily_em.csv", parse_dates=["date"])
    sh = sh.sort_values("date").drop_duplicates("date")
    hs = hs.sort_values("date").drop_duplicates("date")
    for name, idx in [("SH", sh), ("HS300", hs)]:
        idx = idx.copy()
        idx["date"] = pd.to_datetime(idx["date"]).dt.normalize()
        idx[f"{name}_close"] = pd.to_numeric(idx["close"], errors="coerce")
        idx[f"{name}_ret1"] = np.log(idx[f"{name}_close"]).diff()
        for h in (2, 5, 10, 20):
            idx[f"{name}_fwd{h}"] = np.log(idx[f"{name}_close"]).shift(-h) - np.log(idx[f"{name}_close"])
        flow = flow.merge(
            idx[["date", f"{name}_close", f"{name}_ret1"] + [f"{name}_fwd{h}" for h in (2, 5, 10, 20)]],
            on="date",
            how="left",
        )

    # use official total when available; else 001+003 (pre-Shenzhen, 003 is na so equals 001 if we fill 0 after start? keep 005)
    flow["net"] = flow["nb_net"]
    flow["net_z60"] = (flow["net"] - flow["net"].rolling(60, min_periods=30).mean()) / flow["net"].rolling(
        60, min_periods=30
    ).std()
    flow["net_5d"] = flow["net"].rolling(5, min_periods=5).sum()
    # lagged signals already are day-t flow vs fwd return starting at close t
    flow.to_csv(OUT / "daily_merged.csv", index=False)

    # period splits
    periods = {
        "full_to_20240816": ("2014-11-17", "2024-08-16"),
        "pre_reform": ("2014-11-17", "2018-08-23"),
        "post_reform_to_2020": ("2018-08-24", "2020-12-31"),
        "fu_sample": ("2015-11-17", "2020-12-31"),
        "2021_to_end": ("2021-01-01", "2024-08-16"),
        "2019_2020": ("2019-01-01", "2020-12-31"),
    }

    rows_ic = []
    rows_terc = []
    rows_cls = []
    for pname, (a0, a1) in periods.items():
        sub = flow[(flow["date"] >= a0) & (flow["date"] <= a1)].copy()
        for idx in ("SH", "HS300"):
            # contemporaneous
            r, p, n = ic_corr(sub["net"], sub[f"{idx}_ret1"])
            rows_ic.append({"period": pname, "index": idx, "horizon": "same_day", "signal": "net", "ic": r, "pval": p, "n": n})
            for h, sig in [(2, "net"), (5, "net"), (10, "net"), (20, "net"), (5, "net_z60"), (20, "net_z60"), (5, "net_5d"), (20, "net_5d")]:
                r, p, n = ic_corr(sub[sig], sub[f"{idx}_fwd{h}"])
                rows_ic.append({"period": pname, "index": idx, "horizon": f"fwd{h}", "signal": sig, "ic": r, "pval": p, "n": n})
                if sig == "net" and h in (5, 20):
                    for g in tercile_stats(sub[sig], sub[f"{idx}_fwd{h}"]):
                        rows_terc.append({"period": pname, "index": idx, "horizon": h, "signal": sig, **g})
                    band = 0.015 if h == 5 else 0.03
                    # class freq by tercile
                    m = pd.concat({"s": sub[sig], "r": sub[f"{idx}_fwd{h}"]}, axis=1).dropna()
                    if len(m) >= 30:
                        m["g"] = pd.qcut(m["s"], 3, labels=["low", "mid", "high"], duplicates="drop")
                        base = class_freq(m["r"], band)
                        rows_cls.append({"period": pname, "index": idx, "horizon": h, "group": "all", **base})
                        for g, part in m.groupby("g", observed=True):
                            rows_cls.append({"period": pname, "index": idx, "horizon": h, "group": str(g), **class_freq(part["r"], band)})

    ic_df = pd.DataFrame(rows_ic)
    terc_df = pd.DataFrame(rows_terc)
    cls_df = pd.DataFrame(rows_cls)
    ic_df.to_csv(OUT / "ic_daily.csv", index=False)
    terc_df.to_csv(OUT / "terciles_daily.csv", index=False)
    cls_df.to_csv(OUT / "class_freq_daily.csv", index=False)

    # weekly (Fri close / last trading day of calendar week)
    w = flow.dropna(subset=["net", "SH_close"]).copy()
    w["week"] = w["date"].dt.to_period("W-FRI")
    weekly = w.groupby("week").agg(
        date=("date", "max"),
        net=("net", "sum"),
        days=("net", "count"),
        SH_close=("SH_close", "last"),
        HS300_close=("HS300_close", "last"),
    ).reset_index()
    weekly = weekly.sort_values("date")
    weekly["SH_fwd1w"] = np.log(weekly["SH_close"]).shift(-1) - np.log(weekly["SH_close"])
    weekly["SH_fwd4w"] = np.log(weekly["SH_close"]).shift(-4) - np.log(weekly["SH_close"])
    weekly["HS300_fwd1w"] = np.log(weekly["HS300_close"]).shift(-1) - np.log(weekly["HS300_close"])
    weekly["HS300_fwd4w"] = np.log(weekly["HS300_close"]).shift(-4) - np.log(weekly["HS300_close"])
    weekly["net_z52"] = (weekly["net"] - weekly["net"].rolling(52, min_periods=26).mean()) / weekly["net"].rolling(
        52, min_periods=26
    ).std()
    weekly.to_csv(OUT / "weekly_merged.csv", index=False)

    rows_wic = []
    rows_woos = []
    rows_wterc = []
    rows_wcls = []
    for pname, (a0, a1) in periods.items():
        sub = weekly[(weekly["date"] >= a0) & (weekly["date"] <= a1)].copy()
        for idx in ("SH", "HS300"):
            for hname, col in [("fwd1w", f"{idx}_fwd1w"), ("fwd4w", f"{idx}_fwd4w")]:
                for sig in ("net", "net_z52"):
                    r, p, n = ic_corr(sub[sig], sub[col])
                    rows_wic.append({"period": pname, "index": idx, "horizon": hname, "signal": sig, "ic": r, "pval": p, "n": n})
                if True:
                    for g in tercile_stats(sub["net"], sub[col]):
                        rows_wterc.append({"period": pname, "index": idx, "horizon": hname, "signal": "net", **g})
                    band = 0.015 if hname == "fwd1w" else 0.03
                    m = pd.concat({"s": sub["net"], "r": sub[col]}, axis=1).dropna()
                    if len(m) >= 30:
                        m["g"] = pd.qcut(m["s"], 3, labels=["low", "mid", "high"], duplicates="drop")
                        rows_wcls.append({"period": pname, "index": idx, "horizon": hname, "group": "all", **class_freq(m["r"], band)})
                        for g, part in m.groupby("g", observed=True):
                            rows_wcls.append({"period": pname, "index": idx, "horizon": hname, "group": str(g), **class_freq(part["r"], band)})

    # OOS R2 on weekly, expanding, min_train=52 (one year) and also 80
    for min_train in (52, 80):
        for idx in ("SH", "HS300"):
            for hname, col in [("fwd1w", f"{idx}_fwd1w"), ("fwd4w", f"{idx}_fwd4w")]:
                # full available sample
                res = oos_r2(weekly[col], weekly["net"], min_train=min_train)
                if res:
                    rows_woos.append({"min_train": min_train, "index": idx, "horizon": hname, "sample": "all_available", **res})
                # start OOS after 2016 like Chen et al., but using all history
                # also OOS only 2021-2024 by training through 2020
                cut = weekly[weekly["date"] <= "2020-12-31"]
                # custom: train through 2020, test 2021-2024
                df = pd.concat({"y": weekly[col], "x": weekly["net"], "date": weekly["date"]}, axis=1).dropna()
                train = df[df["date"] <= "2020-12-31"]
                test = df[(df["date"] >= "2021-01-01") & (df["date"] <= "2024-08-16")]
                if len(train) >= 40 and len(test) >= 20:
                    Xtr = np.column_stack([np.ones(len(train)), train["x"].to_numpy()])
                    ytr = train["y"].to_numpy()
                    coef, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
                    # expanding through test
                    hist = train.copy()
                    preds, benches, actual = [], [], []
                    for _, row in test.iterrows():
                        Xh = np.column_stack([np.ones(len(hist)), hist["x"].to_numpy()])
                        yh = hist["y"].to_numpy()
                        coef, *_ = np.linalg.lstsq(Xh, yh, rcond=None)
                        pred = coef[0] + coef[1] * row["x"]
                        bench = yh.mean()
                        preds.append(pred)
                        benches.append(bench)
                        actual.append(row["y"])
                        hist = pd.concat([hist, pd.DataFrame([row])], ignore_index=True)
                    actual = np.asarray(actual)
                    preds = np.asarray(preds)
                    benches = np.asarray(benches)
                    ros = 1 - np.sum((actual - preds) ** 2) / np.sum((actual - benches) ** 2)
                    rows_woos.append(
                        {
                            "min_train": "fixed_to_2020_then_expand",
                            "index": idx,
                            "horizon": hname,
                            "sample": "oos_2021_2024",
                            "n_oos": int(len(actual)),
                            "R2_OOS": float(ros),
                            "sign_hit": float(np.mean(np.sign(preds) == np.sign(actual))),
                            "actual_up_rate": float((actual > 0).mean()),
                            "mean_pred": float(preds.mean()),
                            "mean_actual": float(actual.mean()),
                        }
                    )

    wic = pd.DataFrame(rows_wic)
    woos = pd.DataFrame(rows_woos)
    wterc = pd.DataFrame(rows_wterc)
    wcls = pd.DataFrame(rows_wcls)
    wic.to_csv(OUT / "ic_weekly.csv", index=False)
    woos.to_csv(OUT / "oos_weekly.csv", index=False)
    wterc.to_csv(OUT / "terciles_weekly.csv", index=False)
    wcls.to_csv(OUT / "class_freq_weekly.csv", index=False)

    # print a compact summary
    def fmt_ic(df, title):
        print(f"\n==== {title} ====")
        show = df.copy()
        show["ic"] = show["ic"].map(lambda x: f"{x:.4f}" if pd.notna(x) else "")
        show["pval"] = show["pval"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "")
        print(show.to_string(index=False))

    fmt_ic(ic_df[(ic_df["signal"] == "net") & (ic_df["index"] == "SH")], "DAILY IC SH raw net")
    fmt_ic(wic[(wic["signal"] == "net")], "WEEKLY IC raw net")
    print("\n==== WEEKLY OOS ====")
    print(woos.to_string(index=False))
    print("\n==== WEEKLY TERCILES SH ====")
    print(wterc[wterc["index"] == "SH"].to_string(index=False))
    print("\n==== WEEKLY CLASS SH ====")
    print(wcls[wcls["index"] == "SH"].to_string(index=False))
    print("\n==== DAILY TERCILES SH net 5/20 ====")
    print(terc_df[(terc_df["index"] == "SH")].to_string(index=False))
    print("\n==== last available net dates ====")
    print(flow.dropna(subset=["net"])[["date", "net", "hgt_net", "sgt_net", "nb_net"]].tail(3).to_string(index=False))
    print("DONE")


if __name__ == "__main__":
    main()

