#!/usr/bin/env python3
"""2026-12-11 post-cutoff holdout test of the C-2026-11-21-a overnight linear channel.

Research only. No network. Reads frozen 11-24 panels/predictions (copied from 12-09 inputs/)
and post-cutoff daily bars downloaded on 2026-12-11 (inputs/). Writes to --output (default results/).
"""
import argparse, json, math, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
INP = HERE / "inputs"
CUTOFF = pd.Timestamp("2026-11-09")
HOLD_START = pd.Timestamp("2026-11-10")
HOLD_END = pd.Timestamp("2026-12-10")
MIN_TRAIN = 504
NW = 5
NY = ZoneInfo("America/New_York")
SH = ZoneInfo("Asia/Shanghai")
RNG_SEED = 20261211

PAIRS = {
    "sh_spx": dict(panel="panel_sh__spx__main.csv.gz", frozen="frozen_pred_sh__spx__main_on.csv.gz",
                   cn_sina="sina_sh000001.json", cn_tq=("tencent_sh000001.json", "sh000001"), cn_em=None,
                   us_sina="sina_us_INX.js", us_tq=("tencent_usINX.json", "usINX")),
    "hs300_spx": dict(panel="panel_hs300__spx__main.csv.gz", frozen="frozen_pred_hs300__spx__main_on.csv.gz",
                      cn_sina="sina_sh000300.json", cn_tq=("tencent_sh000300.json", "sh000300"),
                      cn_em="em_33_1.000300.json",
                      us_sina="sina_us_INX.js", us_tq=("tencent_usINX.json", "usINX")),
    "sh_ndx": dict(panel="panel_sh__ndx__main.csv.gz", frozen="frozen_pred_sh__ndx__main_on.csv.gz",
                   cn_sina="sina_sh000001.json", cn_tq=("tencent_sh000001.json", "sh000001"), cn_em=None,
                   us_sina="sina_us_NDX.js", us_tq=("tencent_us.NDX.json", "us.NDX")),
}


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def nw_lrv(x, lags):
    x = np.asarray(x, float)
    n = len(x)
    u = x - x.mean()
    g0 = float(u @ u / n)
    s = g0
    for lag in range(1, int(lags) + 1):
        w = 1.0 - lag / (lags + 1.0)
        s += 2.0 * w * float(u[lag:] @ u[:-lag] / n)
    return s if s > 0 else g0


def cw_test(y, ym, yl, lags=NW):
    y, ym, yl = (np.asarray(v, float) for v in (y, ym, yl))
    em, el = y - ym, y - yl
    d = em ** 2 - el ** 2 + (yl - ym) ** 2
    n = len(d)
    r2 = 1.0 - np.sum(el ** 2) / np.sum(em ** 2)
    out = dict(n=int(n), oos_r2=float(r2), sse_mean=float(np.sum(em ** 2)), sse_lin=float(np.sum(el ** 2)),
               mean_sq_loss_diff=float(np.mean(em ** 2 - el ** 2)))
    if n >= 5:
        t = d.mean() / math.sqrt(nw_lrv(d, min(lags, n - 2)) / n)
        out.update(cw_t=float(t), cw_p_one_sided=float(1 - norm_cdf(t)))
    # descriptive sign hit rate: predicted deviation from hist mean vs realized deviation from hist mean
    pl = np.sign(yl - ym)
    rl = np.sign(y - ym)
    out["dir_hit_vs_histmean"] = float(np.mean(pl == rl))
    out["dir_hit_sign_linear"] = float(np.mean(np.sign(yl) == np.sign(y)))
    return out


def ols2(x, y):
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return b


def expanding_oos(y, x, min_train=MIN_TRAIN):
    n = len(y)
    ym = np.full(n, np.nan); yl = np.full(n, np.nan); b0 = np.full(n, np.nan); b1 = np.full(n, np.nan)
    nt = np.zeros(n, int)
    for t in range(n):
        yt, xt = y[:t], x[:t]
        ok = np.isfinite(yt) & np.isfinite(xt)
        yt, xt = yt[ok], xt[ok]
        nt[t] = len(yt)
        if len(yt) < min_train or not np.isfinite(y[t]):
            continue
        ym[t] = yt.mean()
        b = ols2(xt, yt)
        yl[t] = b[0] + b[1] * x[t]
        b0[t], b1[t] = b
    return ym, yl, b0, b1, nt


def jsonp(path):
    t = open(path, encoding="utf-8").read()
    s = t[t.index("(["):].strip()
    if s.endswith(";"):
        s = s[:-1]
    return json.loads(s[1:-1])


def load_cn(cfg, src):
    if src == "sina":
        d = pd.DataFrame(jsonp(INP / cfg["cn_sina"]))
        d = d.rename(columns={"day": "date"})
    elif src == "tencent":
        f, k = cfg["cn_tq"]
        j = json.load(open(INP / f))
        d = pd.DataFrame([r[:5] for r in j["data"][k]["day"]], columns=["date", "open", "close", "high", "low"])
    elif src == "eastmoney":
        if cfg["cn_em"] is None:
            return None
        j = json.load(open(INP / cfg["cn_em"]))
        rows = [r.split(",") for r in j["data"]["klines"]]
        d = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "vol", "amt"])
    d["date"] = pd.to_datetime(d["date"])
    for c in ["open", "high", "low", "close"]:
        d[c] = d[c].astype(float)
    return d[["date", "open", "high", "low", "close"]].sort_values("date").drop_duplicates("date").reset_index(drop=True)


def load_us(cfg, src):
    if src == "sina":
        d = pd.DataFrame(jsonp(INP / cfg["us_sina"])).rename(columns={"d": "date", "o": "open", "h": "high", "l": "low", "c": "close"})
    else:
        f, k = cfg["us_tq"]
        j = json.load(open(INP / f))
        rows = j["data"][k].get("day") or j["data"][k].get("qfqday")
        d = pd.DataFrame([r[:5] for r in rows], columns=["date", "open", "close", "high", "low"])
    d["date"] = pd.to_datetime(d["date"])
    for c in ["open", "high", "low", "close"]:
        d[c] = d[c].astype(float)
    return d[["date", "open", "high", "low", "close"]].sort_values("date").drop_duplicates("date").reset_index(drop=True)


def ts(day, h, m, tz):
    return pd.Timestamp(dt.datetime.combine(day, dt.time(h, m), tzinfo=tz)).tz_convert("UTC")


def us_shocks(us, cn_dates_prev):
    """Main alignment: accumulate US log returns whose 16:00 ET close is strictly after prev CN 15:00
    and strictly before CN t 09:30. cn_dates_prev: DataFrame with cn_date, prev_cn_date."""
    u = us.sort_values("date").copy()
    u["lr"] = np.log(u.close / u.close.shift())
    u = u.dropna(subset=["lr"])
    cts = pd.DatetimeIndex([ts(d.date(), 16, 0, NY) for d in u.date])
    cum = np.concatenate([[0.0], np.cumsum(u.lr.to_numpy())])
    out = []
    for r in cn_dates_prev.itertuples():
        po = ts(r.prev_cn_date.date(), 15, 0, SH)
        to = ts(r.cn_date.date(), 9, 30, SH)
        a = cts.searchsorted(po, side="right")
        b = cts.searchsorted(to, side="left")
        ud = u.date.iloc[a:b]
        out.append(dict(us_log=cum[b] - cum[a], n_us=int(b - a), new_info=bool(b > a),
                        first_us_date=str(ud.iloc[0].date()) if len(ud) else "",
                        last_us_date=str(ud.iloc[-1].date()) if len(ud) else "",
                        last_us_close_ts_sh=str(cts[b - 1].tz_convert(SH)) if b > a else "",
                        cn_open_ts_sh=str(to.tz_convert(SH)),
                        last_close_before_open=bool(cts[b - 1] < to) if b > a else True))
    return pd.DataFrame(out)


def boot_r2(y, ym, yl, B=5000):
    rng = np.random.default_rng(RNG_SEED)
    n = len(y)
    em2, el2 = (y - ym) ** 2, (y - yl) ** 2
    vals = []
    for _ in range(B):
        i = rng.integers(0, n, n)
        vals.append(1 - el2[i].sum() / em2[i].sum())
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def run_pair(key, out, summary):
    cfg = PAIRS[key]
    panel = pd.read_csv(INP / cfg["panel"], parse_dates=["cn_date", "prev_cn_date"])
    panel = panel[panel.cn_date <= CUTOFF].reset_index(drop=True)

    # ---------- replication gate ----------
    y0 = panel.log_on.to_numpy(float); x0 = panel.us_log.to_numpy(float)
    ym0, yl0, *_ = expanding_oos(y0, x0)
    oos0 = np.isfinite(ym0) & np.isfinite(yl0)
    frozen = pd.read_csv(INP / cfg["frozen"], parse_dates=["cn_date"])
    mine = pd.DataFrame({"cn_date": panel.cn_date[oos0], "ym": ym0[oos0], "yl": yl0[oos0]}).merge(
        frozen[["cn_date", "hist_mean_yhat_log", "linear_yhat_log"]], on="cn_date")
    rep = dict(pair=key, n_oos_mine=int(oos0.sum()), n_oos_frozen=int(len(frozen)), n_matched=int(len(mine)),
               max_abs_diff_linear=float((mine.yl - mine.linear_yhat_log).abs().max()),
               max_abs_diff_hist_mean=float((mine.ym - mine.hist_mean_yhat_log).abs().max()),
               reimpl_oos_r2=float(cw_test(y0[oos0], ym0[oos0], yl0[oos0])["oos_r2"]),
               frozen_oos_r2=float(1 - np.sum(frozen.linear_err_log ** 2) / np.sum(frozen.hist_mean_err_log ** 2)))
    summary["replication"].append(rep)

    # ---------- source comparison / splice check ----------
    cn_sources = {s: load_cn(cfg, s) for s in ["sina", "tencent", "eastmoney"]}
    us_sources = {s: load_us(cfg, s) for s in ["sina", "tencent"]}
    # overlap with frozen panel (<= cutoff): open and close
    for s, d in cn_sources.items():
        if d is None:
            continue
        dd = d.set_index("date")
        j = panel[["cn_date", "open", "close"]].merge(dd[["open", "close"]], left_on="cn_date", right_index=True,
                                                     suffixes=("_frozen", "_src"))
        j = j[j.cn_date >= "2026-01-01"]
        summary["source_overlap_precutoff"].append(dict(
            pair=key, series="cn", source=s, n=int(len(j)),
            max_abs_open_diff=float((j.open_frozen - j.open_src).abs().max()),
            max_abs_close_diff=float((j.close_frozen - j.close_src).abs().max()),
            last_date=str(d.date.max().date())))
    # rebuild US shock from each US source on frozen cn calendar and compare to frozen us_log
    for s, d in us_sources.items():
        rec = us_shocks(d, panel[["cn_date", "prev_cn_date"]])
        m = panel.cn_date >= "2026-01-01"
        diff = (rec.us_log[m].to_numpy() - panel.us_log[m].to_numpy())
        summary["source_overlap_precutoff"].append(dict(
            pair=key, series="us_shock", source=s, n=int(m.sum()),
            max_abs_shock_diff=float(np.abs(diff).max()), n_diff_gt_1bp=int((np.abs(diff) > 1e-4).sum()),
            last_date=str(d.date.max().date())))

    # primary sources: CN Sina (available for both indices; EM SSE download failed), US Sina
    cn = cn_sources["sina"]; us = us_sources["sina"]
    hold_cn = cn[(cn.date >= HOLD_START) & (cn.date <= HOLD_END)].reset_index(drop=True)
    cn_all_dates = cn[cn.date <= HOLD_END].date.reset_index(drop=True)
    rows = []
    for d in hold_cn.date:
        i = int(cn_all_dates[cn_all_dates == d].index[0])
        rows.append(dict(cn_date=d, prev_cn_date=cn_all_dates.iloc[i - 1]))
    H = pd.DataFrame(rows)
    o = hold_cn.set_index("date")
    H["open"] = H.cn_date.map(o.open)
    H["close"] = H.cn_date.map(o.close)
    prevc = cn.set_index("date").close
    H["prev_close"] = H.prev_cn_date.map(prevc)
    # splice: for 11-10 use frozen 11-09 close? check equality instead
    H["log_on"] = np.log(H.open / H.prev_close)
    sh = us_shocks(us, H)
    H = pd.concat([H, sh], axis=1)
    H["frozen_prev_close_1109"] = float(panel.close.iloc[-1])
    splice_ok = abs(float(prevc.loc[CUTOFF]) - float(panel.close.iloc[-1])) < 0.011
    summary["splice"].append(dict(pair=key, frozen_close_1109=float(panel.close.iloc[-1]),
                                  sina_close_1109=float(prevc.loc[CUTOFF]), splice_close_match_within_0p011=bool(splice_ok),
                                  n_holdout=int(len(H)), first=str(H.cn_date.min().date()), last=str(H.cn_date.max().date())))
    H.to_csv(out / f"holdout_rows_{key}.csv", index=False)

    # ---------- alternative source holdout variants ----------
    variants = {"primary_sina_cn_sina_us": (cn_sources["sina"], us_sources["sina"]),
                "alt_tencent_cn_tencent_us": (cn_sources["tencent"], us_sources["tencent"])}
    if cn_sources["eastmoney"] is not None:
        variants["alt_eastmoney_cn_sina_us"] = (cn_sources["eastmoney"], us_sources["sina"])

    def build_holdout(cnx, usx):
        hc = cnx[(cnx.date >= HOLD_START) & (cnx.date <= HOLD_END)].reset_index(drop=True)
        dates = cnx[cnx.date <= HOLD_END].date.reset_index(drop=True)
        rr = []
        for d in hc.date:
            i = int(dates[dates == d].index[0])
            rr.append(dict(cn_date=d, prev_cn_date=dates.iloc[i - 1]))
        HH = pd.DataFrame(rr)
        HH["open"] = HH.cn_date.map(hc.set_index("date").open)
        HH["prev_close"] = HH.prev_cn_date.map(cnx.set_index("date").close)
        HH["log_on"] = np.log(HH.open / HH.prev_close)
        return pd.concat([HH, us_shocks(usx, HH)], axis=1)

    built = {v: build_holdout(*s) for v, s in variants.items()}
    # cross-source differences in holdout target and shock
    base = built["primary_sina_cn_sina_us"]
    for v, HH in built.items():
        j = base.merge(HH, on="cn_date", suffixes=("_p", "_v"))
        summary["holdout_source_diffs"].append(dict(pair=key, variant=v, n=int(len(j)),
                                                    max_abs_log_on_diff=float((j.log_on_p - j.log_on_v).abs().max()),
                                                    max_abs_us_log_diff=float((j.us_log_p - j.us_log_v).abs().max())))

    # ---------- frozen-spec expanding OOS through holdout ----------
    results_by_variant = {}
    for v, HH in built.items():
        full = pd.concat([panel[["cn_date", "us_log", "log_on"]], HH[["cn_date", "us_log", "log_on"]]], ignore_index=True)
        y = full.log_on.to_numpy(float); x = full.us_log.to_numpy(float)
        ym, yl, b0, b1, nt = expanding_oos(y, x)
        F = full.assign(ym=ym, yl=yl, b0=b0, b1=b1, n_train=nt)
        F = F[np.isfinite(F.ym)].reset_index(drop=True)
        hold = F[(F.cn_date >= HOLD_START) & (F.cn_date <= HOLD_END)]
        y26 = F[(F.cn_date >= "2026-01-01") & (F.cn_date <= CUTOFF)]
        pre = F[F.cn_date <= CUTOFF]
        row = dict(pair=key, variant=v)
        for lab, D in [("holdout", hold), ("y2026_precutoff", y26), ("full_precutoff_oos", pre)]:
            r = cw_test(D.log_on, D.ym, D.yl)
            for kk, vv in r.items():
                row[f"{lab}_{kk}"] = vv
        if v.startswith("primary"):
            row["holdout_boot95_oos_r2"] = boot_r2(hold.log_on.to_numpy(), hold.ym.to_numpy(), hold.yl.to_numpy())
            g = (hold.log_on - hold.ym) ** 2 - (hold.log_on - hold.yl) ** 2
            k = int(np.argmin(g.to_numpy()))
            keep = np.ones(len(hold), bool); keep[k] = False
            row["holdout_worst_day"] = str(hold.cn_date.iloc[k].date())
            row["holdout_oos_r2_drop_worst_day"] = float(cw_test(hold.log_on[keep], hold.ym[keep], hold.yl[keep])["oos_r2"])
            # in-holdout slope
            X = np.column_stack([np.ones(len(hold)), hold.us_log])
            bb = np.linalg.lstsq(X, hold.log_on, rcond=None)[0]
            res = hold.log_on - X @ bb
            se = math.sqrt(np.sum(res ** 2) / (len(hold) - 2) / np.sum((hold.us_log - hold.us_log.mean()) ** 2))
            row["holdout_in_sample_slope"] = float(bb[1]); row["holdout_in_sample_slope_t"] = float(bb[1] / se)
            # 2024 comparison slope as recorded in 12-09 not recomputed here
            F.assign(segment=np.where(F.cn_date >= HOLD_START, "holdout", "precutoff")).to_csv(
                out / f"oos_predictions_{key}.csv", index=False)
            hold_out = hold.merge(HH[["cn_date", "new_info", "n_us", "first_us_date", "last_us_date", "last_us_close_ts_sh",
                                      "cn_open_ts_sh", "last_close_before_open"]], on="cn_date")
            hold_out.to_csv(out / f"holdout_predictions_{key}.csv", index=False)
            summary["timing_check"].append(dict(pair=key, all_last_us_close_before_cn_open=bool(hold_out.last_close_before_open.all()),
                                                n_zero_info_days=int((~hold_out.new_info.astype(bool)).sum()),
                                                days_multi_us=[str(d.date()) for d in hold_out.cn_date[hold_out.n_us > 1]],
                                                days_zero_us=[str(d.date()) for d in hold_out.cn_date[hold_out.n_us == 0]]))
        results_by_variant[v] = row
        summary["holdout_results"].append(row)
    return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="results")
    a = ap.parse_args()
    out = HERE / a.output
    out.mkdir(parents=True, exist_ok=True)
    summary = {k: [] for k in ["replication", "source_overlap_precutoff", "splice", "holdout_source_diffs",
                               "timing_check", "holdout_results"]}
    for key in PAIRS:
        run_pair(key, out, summary)
    for k, v in summary.items():
        pd.DataFrame(v).to_csv(out / f"{k}.csv", index=False)
    with open(out / "summary.json", "w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1, default=str)
    print(pd.DataFrame(summary["replication"]).to_string())
    cols = ["pair", "variant", "holdout_n", "holdout_oos_r2", "holdout_cw_t", "holdout_cw_p_one_sided",
            "y2026_precutoff_n", "y2026_precutoff_oos_r2", "full_precutoff_oos_oos_r2"]
    print(pd.DataFrame(summary["holdout_results"])[cols].to_string())


if __name__ == "__main__":
    main()
