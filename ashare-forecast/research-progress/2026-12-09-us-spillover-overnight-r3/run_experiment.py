#!/usr/bin/env python3
"""2026-12-09 third-round-style stability checks for the C-2026-11-21-a overnight linear channel.

Research only. Reads frozen 11-24 panels and predictions plus alternative-source snapshots in inputs/.
Writes to --output (default results/). No network.
"""
import argparse, gzip, json, math, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
INP = HERE / "inputs"
CUTOFF = pd.Timestamp("2026-11-09")
MIN_TRAIN = 504
NW = 5
NY = ZoneInfo("America/New_York")
SH = ZoneInfo("Asia/Shanghai")

PAIRS = {
    "sh_spx": dict(panel="panel_sh__spx__main.csv.gz", frozen="frozen_pred_sh__spx__main_on.csv.gz",
                   sina="sh_index_daily_sina.csv", us="spx"),
    "hs300_spx": dict(panel="panel_hs300__spx__main.csv.gz", frozen="frozen_pred_hs300__spx__main_on.csv.gz",
                      sina="hs300_daily_sina.csv", us="spx"),
    "sh_ndx": dict(panel="panel_sh__ndx__main.csv.gz", frozen="frozen_pred_sh__ndx__main_on.csv.gz",
                   sina="sh_index_daily_sina.csv", us=None),
}


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def one_sided_p_positive(t):
    return float("nan") if not np.isfinite(t) else 1.0 - norm_cdf(t)


def nw_lrv(x, lags):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    u = x - x.mean()
    g0 = float(u @ u / n)
    s = g0
    for lag in range(1, int(lags) + 1):
        w = 1.0 - lag / (lags + 1.0)
        s += 2.0 * w * float(u[lag:] @ u[:-lag] / n)
    return s if s > 0 else g0


def cw_test(y, yhat_mean, yhat_lin, lags=NW):
    """Clark-West adjusted loss differential, HAC t, one-sided p for skill > 0; and OOS R2."""
    y = np.asarray(y, float)
    em = y - np.asarray(yhat_mean, float)
    el = y - np.asarray(yhat_lin, float)
    d = em ** 2 - el ** 2 + (np.asarray(yhat_lin, float) - np.asarray(yhat_mean, float)) ** 2
    n = len(d)
    if n < 10:
        return dict(n=n, oos_r2=np.nan, cw_t=np.nan, cw_p=np.nan)
    lrv = nw_lrv(d, lags)
    t = d.mean() / math.sqrt(lrv / n)
    r2 = 1.0 - np.sum(el ** 2) / np.sum(em ** 2)
    return dict(n=int(n), oos_r2=float(r2), cw_t=float(t), cw_p=one_sided_p_positive(t))


def bh(p):
    p = np.asarray(p, float)
    q = np.full(p.shape, np.nan)
    idx = np.where(np.isfinite(p))[0]
    m = len(idx)
    order = idx[np.argsort(p[idx], kind="mergesort")]
    prev = 1.0
    for i, j in enumerate(order[::-1]):
        rank = m - i
        prev = min(prev, p[j] * m / rank)
        q[j] = min(1.0, prev)
    return q


def ols2(x, y):
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return b


def expanding_oos(y, x, window=None, min_train=MIN_TRAIN):
    """Forecast at each origin t using settled origins u < t (optionally last `window`)."""
    n = len(y)
    yhat_m = np.full(n, np.nan)
    yhat_l = np.full(n, np.nan)
    b1 = np.full(n, np.nan)
    for t in range(n):
        lo = 0 if window is None else max(0, t - window)
        yt = y[lo:t]
        xt = x[lo:t]
        ok = np.isfinite(yt) & np.isfinite(xt)
        yt, xt = yt[ok], xt[ok]
        if len(yt) < min_train or not np.isfinite(y[t]):
            continue
        yhat_m[t] = yt.mean()
        b = ols2(xt, yt)
        yhat_l[t] = b[0] + b[1] * x[t]
        b1[t] = b[1]
    return yhat_m, yhat_l, b1


def load_panel(name):
    p = pd.read_csv(INP / name, parse_dates=["cn_date", "prev_cn_date"])
    p = p[p.cn_date <= CUTOFF].reset_index(drop=True)
    return p


def sina_overnight(sina_file, panel):
    s = pd.read_csv(INP / sina_file, parse_dates=["date"]).sort_values("date")
    s = s[s.date <= CUTOFF]
    op = s.set_index("date")["open"]
    cl = s.set_index("date")["close"]
    o = panel.cn_date.map(op)
    pc = panel.prev_cn_date.map(cl)
    return np.log(o / pc).to_numpy(float)


def yahoo_shock(panel):
    j = json.load(open(INP / "us_yahoo_gspc.json"))
    r = j["chart"]["result"][0]
    days = [dt.datetime.fromtimestamp(t, NY).date() for t in r["timestamp"]]
    y = pd.DataFrame({"us_date": pd.to_datetime(days), "close": r["indicators"]["quote"][0]["close"]})
    y = y.dropna().drop_duplicates("us_date", keep="last").sort_values("us_date")
    y = y[y.us_date <= CUTOFF].copy()
    y["lr"] = np.log(y.close / y.close.shift())

    def ts(day, h, m, tz):
        return pd.Timestamp(dt.datetime.combine(day, dt.time(h, m), tzinfo=tz)).tz_convert("UTC")

    y["cts"] = [ts(d.date(), 16, 0, NY) for d in y.us_date]
    yv = y.dropna(subset=["lr"])
    cts = pd.DatetimeIndex(yv.cts)
    cum = np.concatenate([[0.0], np.cumsum(yv.lr.to_numpy())])
    out = []
    for row in panel.itertuples():
        po = ts(row.prev_cn_date.date(), 15, 0, SH)
        to = ts(row.cn_date.date(), 9, 30, SH)
        a = cts.searchsorted(po, side="right")
        b = cts.searchsorted(to, side="left")
        out.append(cum[b] - cum[a])
    return np.array(out)


# Giacomini-Rossi critical values, two-sided, from public grtest.m (Viselli), rows mu=0.1..0.9
GR_TWO = {0.1: (3.393, 3.170), 0.2: (3.179, 2.948), 0.3: (3.012, 2.766), 0.4: (2.890, 2.626),
          0.5: (2.779, 2.500), 0.6: (2.634, 2.356), 0.7: (2.560, 2.252), 0.8: (2.433, 2.130),
          0.9: (2.248, 1.950)}


def fluctuation(d, dates, mu):
    d = np.asarray(d, float)
    P = len(d)
    m = int(round(mu * P))
    mh = math.ceil(m / 2)
    bw = math.floor(max(1, P ** 0.3)) + 1
    lrv = nw_lrv(d, bw)
    stats, centers = [], []
    for t in range(mh, P - mh + 1):
        w = d[t - mh: t + mh]
        stats.append(w.sum() / math.sqrt(len(w)) / math.sqrt(lrv))
        centers.append(dates.iloc[t])
    stats = np.array(stats)
    cv5, cv10 = GR_TWO[mu]
    imin, imax = int(np.argmin(stats)), int(np.argmax(stats))
    return dict(mu=mu, m=m, hac_bw=bw, n_windows=len(stats), min_stat=float(stats[imin]),
                min_center=str(pd.Timestamp(centers[imin]).date()), max_stat=float(stats[imax]),
                max_center=str(pd.Timestamp(centers[imax]).date()), crit_5pct_two_sided=cv5,
                n_windows_below_neg_crit5=int((stats < -cv5).sum()),
                n_windows_above_pos_crit5=int((stats > cv5).sum()),
                share_windows_negative=float((stats < 0).mean())), pd.DataFrame(
        {"center_date": [str(pd.Timestamp(c).date()) for c in centers], "stat": stats})


def run_pair(key, out):
    cfg = PAIRS[key]
    p = load_panel(cfg["panel"])
    y = p["log_on"].to_numpy(float)
    x = p["us_log"].to_numpy(float)
    ym, yl, b1 = expanding_oos(y, x)
    oos = np.isfinite(ym) & np.isfinite(yl) & np.isfinite(y)
    frozen = pd.read_csv(INP / cfg["frozen"], parse_dates=["cn_date"])
    fz = frozen.set_index("cn_date")
    mine = pd.DataFrame({"cn_date": p.cn_date[oos], "ym": ym[oos], "yl": yl[oos], "y": y[oos]})
    j = mine.merge(fz[["hist_mean_yhat_log", "linear_yhat_log", "y_log"]], left_on="cn_date", right_index=True)
    rep = dict(pair=key, n_oos_mine=int(oos.sum()), n_oos_frozen=int(len(frozen)), n_matched=int(len(j)),
               max_abs_diff_hist_mean=float((j.ym - j.hist_mean_yhat_log).abs().max()),
               max_abs_diff_linear=float((j.yl - j.linear_yhat_log).abs().max()),
               max_abs_diff_y=float((j.y - j.y_log).abs().max()))
    base = cw_test(y[oos], ym[oos], yl[oos])
    rep.update({f"reimpl_{k}": v for k, v in base.items()})
    fz_r2 = 1 - np.sum(frozen.linear_err_log ** 2) / np.sum(frozen.hist_mean_err_log ** 2)
    rep["frozen_oos_r2"] = float(fz_r2)

    D = pd.DataFrame({"cn_date": p.cn_date[oos].values, "y": y[oos], "x": x[oos], "ym": ym[oos],
                      "yl": yl[oos], "b1": b1[oos], "new_info": p.new_info[oos].values})
    D["year"] = pd.to_datetime(D.cn_date).dt.year
    D["oos_idx"] = np.arange(len(D))
    D.to_csv(out / f"oos_predictions_{key}.csv", index=False)
    return rep, D, p


def slice_table(D, key):
    rows = []
    for yr, d in D.groupby("year"):
        r = cw_test(d.y, d.ym, d.yl)
        X = np.column_stack([np.ones(len(d)), d.x])
        b = np.linalg.lstsq(X, d.y, rcond=None)[0]
        res = d.y - X @ b
        se = math.sqrt(np.sum(res ** 2) / (len(d) - 2) / np.sum((d.x - d.x.mean()) ** 2))
        contrib = np.sum(d.ym ** 2 * 0)  # placeholder
        gain = np.sum((d.y - d.ym) ** 2 - (d.y - d.yl) ** 2)
        rows.append(dict(pair=key, slice=f"year_{yr}", **r, in_year_slope=float(b[1]), in_year_slope_t=float(b[1] / se),
                         frozen_expanding_b1_mean=float(d.b1.mean()), sse_gain=float(gain),
                         start=str(pd.Timestamp(d.cn_date.min()).date()), end=str(pd.Timestamp(d.cn_date.max()).date())))
    tot = sum(r["sse_gain"] for r in rows)
    for r in rows:
        r["share_of_total_sse_gain"] = r["sse_gain"] / tot
    return rows


def loyo_table(D, key):
    rows = []
    for yr in sorted(D.year.unique()):
        d = D[D.year != yr]
        rows.append(dict(pair=key, dropped_year=int(yr), **cw_test(d.y, d.ym, d.yl)))
    return rows


def parity_table(D, key):
    rows = []
    for name, mask in [("odd_index", D.oos_idx % 2 == 1), ("even_index", D.oos_idx % 2 == 0)]:
        rows.append(dict(pair=key, split=name, **cw_test(D.y[mask], D.ym[mask], D.yl[mask])))
    for ph in range(5):
        mask = D.oos_idx % 5 == ph
        rows.append(dict(pair=key, split=f"every5_phase{ph}", **cw_test(D.y[mask], D.ym[mask], D.yl[mask])))
    odd_years = D.year % 2 == 1
    rows.append(dict(pair=key, split="odd_calendar_years", **cw_test(D.y[odd_years], D.ym[odd_years], D.yl[odd_years])))
    rows.append(dict(pair=key, split="even_calendar_years", **cw_test(D.y[~odd_years], D.ym[~odd_years], D.yl[~odd_years])))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(HERE / "results"))
    a = ap.parse_args()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    summary = {"replication": [], "calendar_year": [], "leave_one_year_out": [], "non_overlapping": [],
               "alternative_source": [], "rolling_window": [], "rolling_window_by_year": [], "fluctuation": [],
               "fluctuation_unadjusted": [], "influence": []}
    for key in PAIRS:
        rep, D, p = run_pair(key, out)
        summary["replication"].append(rep)
        summary["calendar_year"] += slice_table(D, key)
        summary["leave_one_year_out"] += loyo_table(D, key)
        summary["non_overlapping"] += parity_table(D, key)

        # rolling windows
        y = p["log_on"].to_numpy(float)
        x = p["us_log"].to_numpy(float)
        oos_dates = set(pd.to_datetime(D.cn_date))
        for w in (504, 1260):
            ym, yl, _ = expanding_oos(y, x, window=w)
            m = p.cn_date.isin(oos_dates).to_numpy() & np.isfinite(ym) & np.isfinite(yl)
            summary["rolling_window"].append(dict(pair=key, window=w, **cw_test(y[m], ym[m], yl[m])))
            t = pd.DataFrame(dict(cn_date=p.cn_date[m].values, y=y[m], ym=ym[m], yl=yl[m]))
            t["year"] = pd.to_datetime(t.cn_date).dt.year
            for yr, dd in t.groupby("year"):
                summary["rolling_window_by_year"].append(dict(pair=key, window=w, year=int(yr), **cw_test(dd.y, dd.ym, dd.yl)))

        # alternative sources
        ys = sina_overnight(PAIRS[key]["sina"], p)
        ym_s, yl_s, _ = expanding_oos(ys, x)
        m = p.cn_date.isin(oos_dates).to_numpy() & np.isfinite(ym_s) & np.isfinite(yl_s) & np.isfinite(ys)
        diff_cn = np.abs(ys - y)
        summary["alternative_source"].append(dict(pair=key, alt="cn_sina_target", n_dates_target_diff_gt_1bp=int((diff_cn[p.cn_date.isin(oos_dates).to_numpy()] > 1e-4).sum()),
                                                  max_abs_target_diff=float(np.nanmax(diff_cn[p.cn_date.isin(oos_dates).to_numpy()])),
                                                  **cw_test(ys[m], ym_s[m], yl_s[m])))
        if PAIRS[key]["us"] == "spx":
            xy = yahoo_shock(p)
            ym_y, yl_y, _ = expanding_oos(y, xy)
            m = p.cn_date.isin(oos_dates).to_numpy() & np.isfinite(ym_y) & np.isfinite(yl_y)
            dxu = np.abs(xy - x)[p.cn_date.isin(oos_dates).to_numpy()]
            summary["alternative_source"].append(dict(pair=key, alt="us_yahoo_gspc_shock", n_dates_shock_diff_gt_1bp=int((dxu > 1e-4).sum()),
                                                      max_abs_shock_diff=float(np.nanmax(dxu)),
                                                      **cw_test(y[m], ym_y[m], yl_y[m])))

        # fluctuation test on CW-adjusted differential
        d = (D.y - D.ym) ** 2 - (D.y - D.yl) ** 2 + (D.yl - D.ym) ** 2
        for mu in (0.1, 0.2, 0.3):
            f, path = fluctuation(d.to_numpy(), pd.to_datetime(D.cn_date), mu)
            f["pair"] = key
            summary["fluctuation"].append(f)
            path.to_csv(out / f"fluctuation_path_{key}_mu{int(mu*10)}.csv", index=False)

        # diagnostic (not pre-registered): same fluctuation statistic on the UNADJUSTED squared-error differential
        du = ((D.y - D.ym) ** 2 - (D.y - D.yl) ** 2).to_numpy()
        for mu in (0.1, 0.2, 0.3):
            f, _ = fluctuation(du, pd.to_datetime(D.cn_date), mu)
            f["pair"] = key
            f["note"] = "diagnostic only; unadjusted loss differential; critical values assume the CW-type statistic"
            summary["fluctuation_unadjusted"].append(f)

        # influence: largest negative daily contributions
        g = (D.y - D.ym) ** 2 - (D.y - D.yl) ** 2
        D2 = D.assign(sse_gain=g)
        worst = D2.nsmallest(5, "sse_gain")[["cn_date", "x", "y", "yl", "ym", "sse_gain"]]
        for r in worst.itertuples(index=False):
            summary["influence"].append(dict(pair=key, cn_date=str(pd.Timestamp(r.cn_date).date()), us_log=float(r.x),
                                             y_log=float(r.y), linear_yhat=float(r.yl), hist_mean_yhat=float(r.ym),
                                             sse_gain=float(r.sse_gain), total_sse_gain=float(g.sum())))
        # drop single most damaging day
        k = int(np.argmin(g.to_numpy()))
        keep = np.ones(len(D), bool)
        keep[k] = False
        summary["influence"].append(dict(pair=key, drop_single_day=str(pd.Timestamp(D.cn_date.iloc[k]).date()),
                                         **{f"after_drop_{kk}": v for kk, v in cw_test(D.y[keep], D.ym[keep], D.yl[keep]).items()}))

    # BH family: primary pair calendar-year CW + odd/even
    cy = pd.DataFrame(summary["calendar_year"])
    no = pd.DataFrame(summary["non_overlapping"])
    fam = pd.concat([
        cy[cy.pair == "sh_spx"][["slice", "cw_p"]].rename(columns={"slice": "test"}),
        no[(no.pair == "sh_spx") & (no.split.isin(["odd_index", "even_index"]))][["split", "cw_p"]].rename(columns={"split": "test"}),
    ])
    fam["bh_q"] = bh(fam.cw_p.to_numpy())
    fam.to_csv(out / "primary_bh_family.csv", index=False)

    for k, v in summary.items():
        pd.DataFrame(v).to_csv(out / f"{k}.csv", index=False)
    with open(out / "summary.json", "w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(summary["replication"], indent=1, default=str))


if __name__ == "__main__":
    main()
