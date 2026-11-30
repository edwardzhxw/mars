#!/usr/bin/env python3
"""C-2026-11-14-a lower-tail / early-path diagnostic on frozen first-round OOS.

Reads only the 2026-11-24 frozen predictions. Writes only under this directory's
results/. Does not modify the first-round folder or formal methodology.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "protocol.json").read_text())
ROUND1 = HERE.parent / "2026-11-24-interval-round1" / "results"
SRC = ROUND1 / "oos_predictions.csv.gz"
PAIR = ROUND1 / "paired_summary.csv"
SUMM = ROUND1 / "summary.csv"
OUT = HERE / "results"

PRIMARY = CFG["primary_asset"]
ROBUST = CFG["robustness_assets"]
INDEX_ASSETS = [PRIMARY, *ROBUST]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def period(date: str) -> str:
    return "2013-2019" if date < "2020-01-01" else "2020-2026"


def attach_flags(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["period"] = d["date"].map(period)
    d["end_lo_base"] = d["ret"] < -d["w_end_base"]
    d["end_hi_base"] = d["ret"] > d["w_end_base"]
    d["end_lo_mix"] = d["ret"] < -d["w_end_mix"]
    d["end_hi_mix"] = d["ret"] > d["w_end_mix"]
    d["path_lo_base"] = d["dn"] > d["w_path_base"]
    d["path_hi_base"] = d["up"] > d["w_path_base"]
    d["path_lo_mix"] = d["dn"] > d["w_path_mix"]
    d["path_hi_mix"] = d["up"] > d["w_path_mix"]
    d["end_short_lo_base"] = np.maximum(-d["ret"] - d["w_end_base"], 0.0)
    d["end_short_lo_mix"] = np.maximum(-d["ret"] - d["w_end_mix"], 0.0)
    d["end_short_hi_base"] = np.maximum(d["ret"] - d["w_end_base"], 0.0)
    d["end_short_hi_mix"] = np.maximum(d["ret"] - d["w_end_mix"], 0.0)
    d["path_pen_base"] = np.maximum(d["path"] - d["w_path_base"], 0.0)
    d["path_pen_mix"] = np.maximum(d["path"] - d["w_path_mix"], 0.0)
    d["width_ratio_end"] = d["w_end_mix"] / d["w_end_base"]
    d["width_ratio_path"] = d["w_path_mix"] / d["w_path_base"]
    return d


def trans_label(base_miss: np.ndarray, mix_miss: np.ndarray) -> np.ndarray:
    out = np.empty(len(base_miss), dtype=object)
    out[(~base_miss) & (~mix_miss)] = "neither"
    out[base_miss & mix_miss] = "both"
    out[base_miss & (~mix_miss)] = "only_base"
    out[(~base_miss) & mix_miss] = "only_mix"
    return out


def score_parts(g: pd.DataFrame, typ: str) -> pd.DataFrame:
    alpha = 0.2 if typ == "end" else 0.1
    if typ == "end":
        w_b, w_m = g["w_end_base"].to_numpy(), g["w_end_mix"].to_numpy()
        mag = np.abs(g["ret"].to_numpy())
        lo_b, lo_m = g["end_lo_base"].to_numpy(), g["end_lo_mix"].to_numpy()
        hi_b, hi_m = g["end_hi_base"].to_numpy(), g["end_hi_mix"].to_numpy()
    else:
        w_b, w_m = g["w_path_base"].to_numpy(), g["w_path_mix"].to_numpy()
        mag = g["path"].to_numpy()
        lo_b, lo_m = g["path_lo_base"].to_numpy(), g["path_lo_mix"].to_numpy()
        hi_b, hi_m = g["path_hi_base"].to_numpy(), g["path_hi_mix"].to_numpy()
    pen_b = np.maximum(mag - w_b, 0.0)
    pen_m = np.maximum(mag - w_m, 0.0)
    width_term = 2.0 * (w_m - w_b)
    pen_term = (2.0 / alpha) * (pen_m - pen_b)
    # Winkler-like total (matches first-round score)
    score_b = 2.0 * w_b + (2.0 / alpha) * pen_b
    score_m = 2.0 * w_m + (2.0 / alpha) * pen_m
    cov_b = ~(lo_b | hi_b)
    cov_m = ~(lo_m | hi_m)
    # penalty-change buckets for Q4
    new_miss = cov_b & (~cov_m)
    fixed = (~cov_b) & cov_m
    still_miss = (~cov_b) & (~cov_m)
    still_cov = cov_b & cov_m
    bucket = np.empty(len(g), dtype=object)
    bucket[new_miss] = "new_miss"
    bucket[fixed] = "fixed_miss"
    bucket[still_miss] = "old_miss_still"
    bucket[still_cov] = "still_covered"
    out = g[["asset", "h", "date", "period", "bin"]].copy()
    out["type"] = typ
    out["alpha"] = alpha
    out["w_base"] = w_b
    out["w_mix"] = w_m
    out["width_term"] = width_term
    out["pen_term"] = pen_term
    out["score_base"] = score_b
    out["score_mix"] = score_m
    out["score_delta"] = score_m - score_b  # positive = mix worse
    out["bucket"] = bucket
    out["lo_base"] = lo_b
    out["lo_mix"] = lo_m
    out["hi_base"] = hi_b
    out["hi_mix"] = hi_m
    out["narrower"] = w_m < w_b - 1e-15
    return out


def count_transition(g: pd.DataFrame, typ: str, side: str, group: str) -> dict:
    if typ == "end":
        b = g[f"end_{'lo' if side=='lower' else 'hi'}_base"].to_numpy()
        m = g[f"end_{'lo' if side=='lower' else 'hi'}_mix"].to_numpy()
        w_b, w_m = g["w_end_base"].to_numpy(), g["w_end_mix"].to_numpy()
        if side == "lower":
            y = -g["ret"].to_numpy()  # positive when down
        else:
            y = g["ret"].to_numpy()
    else:
        b = g[f"path_{'lo' if side=='lower' else 'hi'}_base"].to_numpy()
        m = g[f"path_{'lo' if side=='lower' else 'hi'}_mix"].to_numpy()
        w_b, w_m = g["w_path_base"].to_numpy(), g["w_path_mix"].to_numpy()
        y = (g["dn"] if side == "lower" else g["up"]).to_numpy()
    lab = trans_label(b, m)
    n = len(g)
    only_mix = lab == "only_mix"
    only_base = lab == "only_base"
    both = lab == "both"
    row = {
        "asset": g["asset"].iloc[0],
        "h": int(g["h"].iloc[0]),
        "type": typ,
        "side": side,
        "group": group,
        "n": n,
        "miss_base": int(b.sum()),
        "miss_mix": int(m.sum()),
        "rate_base": float(b.mean()),
        "rate_mix": float(m.mean()),
        "neither": int((lab == "neither").sum()),
        "both": int(both.sum()),
        "only_base": int(only_base.sum()),
        "only_mix": int(only_mix.sum()),
        "net_mix_minus_base": int(m.sum() - b.sum()),
        "only_mix_narrower": int((only_mix & (w_m < w_b - 1e-15)).sum()) if only_mix.any() else 0,
        "only_mix_wider_or_eq": int((only_mix & (w_m >= w_b - 1e-15)).sum()) if only_mix.any() else 0,
    }
    # Q2: among only-mix misses, shortfall past mix bound and past base bound
    if only_mix.any():
        short_mix = y[only_mix] - w_m[only_mix]
        short_vs_base = y[only_mix] - w_b[only_mix]  # negative means base would have covered
        row.update({
            "only_mix_mean_shortfall_vs_mix": float(short_mix.mean()),
            "only_mix_median_shortfall_vs_mix": float(np.median(short_mix)),
            "only_mix_mean_y_minus_base_w": float(short_vs_base.mean()),
            "only_mix_covered_by_base_bound": int((y[only_mix] <= w_b[only_mix]).sum()),
        })
    else:
        row.update({
            "only_mix_mean_shortfall_vs_mix": math.nan,
            "only_mix_median_shortfall_vs_mix": math.nan,
            "only_mix_mean_y_minus_base_w": math.nan,
            "only_mix_covered_by_base_bound": 0,
        })
    if only_base.any():
        short_base = y[only_base] - w_b[only_base]
        row["only_base_mean_shortfall_vs_base"] = float(short_base.mean())
        row["only_base_median_shortfall_vs_base"] = float(np.median(short_base))
    else:
        row["only_base_mean_shortfall_vs_base"] = math.nan
        row["only_base_median_shortfall_vs_base"] = math.nan
    return row


def bin_period_rates(g: pd.DataFrame, typ: str, group: str) -> list[dict]:
    rows = []
    bins = ["low", "mid", "high"]
    for bname, sub in [("all", g), *[(b, g[g["bin"] == b]) for b in bins]]:
        if sub.empty:
            continue
        n = len(sub)
        if typ == "end":
            lo_b, lo_m = sub["end_lo_base"], sub["end_lo_mix"]
            hi_b, hi_m = sub["end_hi_base"], sub["end_hi_mix"]
            wr = sub["width_ratio_end"]
            w_b, w_m = sub["w_end_base"], sub["w_end_mix"]
        else:
            lo_b, lo_m = sub["path_lo_base"], sub["path_lo_mix"]
            hi_b, hi_m = sub["path_hi_base"], sub["path_hi_mix"]
            wr = sub["width_ratio_path"]
            w_b, w_m = sub["w_path_base"], sub["w_path_mix"]
        cov_b = ~(lo_b | hi_b)
        cov_m = ~(lo_m | hi_m)
        rows.append({
            "asset": g["asset"].iloc[0],
            "h": int(g["h"].iloc[0]),
            "type": typ,
            "group": group,
            "bin": bname,
            "n": n,
            "coverage_base": float(cov_b.mean()),
            "coverage_mix": float(cov_m.mean()),
            "lower_miss_base": float(lo_b.mean()),
            "lower_miss_mix": float(lo_m.mean()),
            "upper_miss_base": float(hi_b.mean()),
            "upper_miss_mix": float(hi_m.mean()),
            "mean_width_ratio": float(wr.mean()),
            "median_width_ratio": float(wr.median()),
            "mean_halfwidth_base": float((2 * w_b).mean()),
            "mean_halfwidth_mix": float((2 * w_m).mean()),
            "share_mix_narrower": float((wr < 1 - 1e-15).mean()),
        })
    return rows


def score_decomp(parts: pd.DataFrame, group: str) -> dict:
    n = len(parts)
    row = {
        "asset": parts["asset"].iloc[0],
        "h": int(parts["h"].iloc[0]),
        "type": parts["type"].iloc[0],
        "group": group,
        "n": n,
        "mean_score_base": float(parts["score_base"].mean()),
        "mean_score_mix": float(parts["score_mix"].mean()),
        "mean_score_delta": float(parts["score_delta"].mean()),
        "mean_width_term": float(parts["width_term"].mean()),
        "mean_pen_term": float(parts["pen_term"].mean()),
        "skill_vs_base": 1.0 - float(parts["score_mix"].mean() / parts["score_base"].mean()),
    }
    for b in ["new_miss", "fixed_miss", "old_miss_still", "still_covered"]:
        sub = parts[parts["bucket"] == b]
        row[f"n_{b}"] = int(len(sub))
        row[f"share_{b}"] = float(len(sub) / n) if n else math.nan
        row[f"contrib_width_{b}"] = float(sub["width_term"].sum() / n) if n else math.nan
        row[f"contrib_pen_{b}"] = float(sub["pen_term"].sum() / n) if n else math.nan
        row[f"contrib_score_{b}"] = float(sub["score_delta"].sum() / n) if n else math.nan
        if len(sub):
            row[f"mean_width_term_{b}"] = float(sub["width_term"].mean())
            row[f"mean_pen_term_{b}"] = float(sub["pen_term"].mean())
        else:
            row[f"mean_width_term_{b}"] = math.nan
            row[f"mean_pen_term_{b}"] = math.nan
    return row


def shortfall_summary(g: pd.DataFrame, typ: str, group: str) -> dict:
    if typ == "end":
        lo_b, lo_m = g["end_lo_base"], g["end_lo_mix"]
        hi_b, hi_m = g["end_hi_base"], g["end_hi_mix"]
        slo_b, slo_m = g["end_short_lo_base"], g["end_short_lo_mix"]
        shi_b, shi_m = g["end_short_hi_base"], g["end_short_hi_mix"]
    else:
        lo_b, lo_m = g["path_lo_base"], g["path_lo_mix"]
        hi_b, hi_m = g["path_hi_base"], g["path_hi_mix"]
        # path shortfall on the breached side
        slo_b = np.maximum(g["dn"] - g["w_path_base"], 0.0)
        slo_m = np.maximum(g["dn"] - g["w_path_mix"], 0.0)
        shi_b = np.maximum(g["up"] - g["w_path_base"], 0.0)
        shi_m = np.maximum(g["up"] - g["w_path_mix"], 0.0)
    def cond_mean(x, m):
        return float(x[m].mean()) if m.any() else math.nan
    def cond_med(x, m):
        return float(x[m].median()) if m.any() else math.nan
    return {
        "asset": g["asset"].iloc[0],
        "h": int(g["h"].iloc[0]),
        "type": typ,
        "group": group,
        "n": len(g),
        "mean_lower_shortfall_base_on_miss": cond_mean(slo_b, lo_b),
        "mean_lower_shortfall_mix_on_miss": cond_mean(slo_m, lo_m),
        "median_lower_shortfall_base_on_miss": cond_med(slo_b, lo_b),
        "median_lower_shortfall_mix_on_miss": cond_med(slo_m, lo_m),
        "mean_upper_shortfall_base_on_miss": cond_mean(shi_b, hi_b),
        "mean_upper_shortfall_mix_on_miss": cond_mean(shi_m, hi_m),
        "median_upper_shortfall_base_on_miss": cond_med(shi_b, hi_b),
        "median_upper_shortfall_mix_on_miss": cond_med(shi_m, hi_m),
        "mean_lower_shortfall_all_base": float(slo_b.mean()),
        "mean_lower_shortfall_all_mix": float(slo_m.mean()),
        "mean_upper_shortfall_all_base": float(shi_b.mean()),
        "mean_upper_shortfall_all_mix": float(shi_m.mean()),
    }


def industry_median_lower(o: pd.DataFrame) -> list[dict]:
    rows = []
    ind = o[o["sector"]].copy()
    if ind.empty:
        return rows
    for h, g0 in ind.groupby("h", sort=True):
        for typ in ["end", "path"]:
            recs = []
            for asset, g in g0.groupby("asset"):
                if typ == "end":
                    lb, lm = g["end_lo_base"].mean(), g["end_lo_mix"].mean()
                    ub, um = g["end_hi_base"].mean(), g["end_hi_mix"].mean()
                else:
                    lb, lm = g["path_lo_base"].mean(), g["path_lo_mix"].mean()
                    ub, um = g["path_hi_base"].mean(), g["path_hi_mix"].mean()
                recs.append((lb, lm, ub, um, lm - lb))
            arr = np.array(recs)
            rows.append({
                "scope": "16_industry_median",
                "h": int(h),
                "type": typ,
                "n_assets": len(recs),
                "median_lower_miss_base": float(np.median(arr[:, 0])),
                "median_lower_miss_mix": float(np.median(arr[:, 1])),
                "median_upper_miss_base": float(np.median(arr[:, 2])),
                "median_upper_miss_mix": float(np.median(arr[:, 3])),
                "median_lower_miss_change": float(np.median(arr[:, 4])),
                "n_assets_lower_worse": int((arr[:, 4] > 0).sum()),
                "n_assets_lower_better": int((arr[:, 4] < 0).sum()),
                "n_assets_lower_same": int((arr[:, 4] == 0).sum()),
            })
    return rows


def verify_against_first_round(o: pd.DataFrame, pair: pd.DataFrame, summ: pd.DataFrame) -> dict:
    checks = []
    for asset in INDEX_ASSETS:
        for h in [5, 20]:
            g = o[(o.asset == asset) & (o.h == h)]
            if g.empty:
                continue
            for typ in ["end", "path"]:
                if typ == "end":
                    lo_b, lo_m = g["end_lo_base"], g["end_lo_mix"]
                    hi_b, hi_m = g["end_hi_base"], g["end_hi_mix"]
                else:
                    lo_b, lo_m = g["path_lo_base"], g["path_lo_mix"]
                    hi_b, hi_m = g["path_hi_base"], g["path_hi_mix"]
                cov_b = float((~(lo_b | hi_b)).mean())
                cov_m = float((~(lo_m | hi_m)).mean())
                pr = pair[(pair.asset == asset) & (pair.h == h) & (pair.type == typ)].iloc[0]
                ok = (
                    abs(cov_b - pr.coverage_base) < 1e-12
                    and abs(cov_m - pr.coverage_mix) < 1e-12
                    and abs(float(lo_b.mean()) - pr.lower_miss_base) < 1e-12
                    and abs(float(lo_m.mean()) - pr.lower_miss_mix) < 1e-12
                )
                checks.append({
                    "asset": asset, "h": int(h), "type": typ,
                    "ok": bool(ok),
                    "cov_base_recomputed": cov_b,
                    "cov_base_stored": float(pr.coverage_base),
                })
    # period rates vs summary.csv
    period_ok = 0
    period_n = 0
    for asset in [PRIMARY]:
        for h in [5, 20]:
            g = o[(o.asset == asset) & (o.h == h)]
            for typ in ["end", "path"]:
                for grp, sub in [("all", g), ("2013-2019", g[g.period == "2013-2019"]), ("2020-2026", g[g.period == "2020-2026"])]:
                    if typ == "end":
                        lo_m = float(sub["end_lo_mix"].mean())
                    else:
                        lo_m = float(sub["path_lo_mix"].mean())
                    sr = summ[(summ.asset == asset) & (summ.h == h) & (summ.type == typ) & (summ.group == grp) & (summ.method == "mix")]
                    if sr.empty:
                        continue
                    period_n += 1
                    if abs(lo_m - float(sr.lower_miss.iloc[0])) < 1e-12:
                        period_ok += 1
    return {
        "n_index_coverage_checks": len(checks),
        "n_index_coverage_ok": int(sum(c["ok"] for c in checks)),
        "period_mix_lower_checks": period_n,
        "period_mix_lower_ok": period_ok,
        "details": checks,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(SRC)
    assert raw["resolve_date"].max() <= CFG["cutoff"]
    o = attach_flags(raw)
    pair = pd.read_csv(PAIR)
    summ = pd.read_csv(SUMM)
    verify = verify_against_first_round(o, pair, summ)
    assert verify["n_index_coverage_ok"] == verify["n_index_coverage_checks"]
    assert verify["period_mix_lower_ok"] == verify["period_mix_lower_checks"]

    trans_rows, bin_rows, decomp_rows, short_rows = [], [], [], []
    assets = list(dict.fromkeys([*INDEX_ASSETS, *sorted(o.loc[o.sector, "asset"].unique())]))
    score_parts_all = []
    only_mix_cases = []

    for asset in assets:
        for h in [5, 20]:
            g0 = o[(o.asset == asset) & (o.h == h)].copy()
            if g0.empty:
                continue
            for typ in ["end", "path"]:
                parts = score_parts(g0, typ)
                score_parts_all.append(parts)
                for grp, sub, psub in [
                    ("all", g0, parts),
                    ("2013-2019", g0[g0.period == "2013-2019"], parts[parts.period == "2013-2019"]),
                    ("2020-2026", g0[g0.period == "2020-2026"], parts[parts.period == "2020-2026"]),
                ]:
                    if sub.empty:
                        continue
                    for side in ["lower", "upper"]:
                        trans_rows.append(count_transition(sub, typ, side, grp))
                    bin_rows.extend(bin_period_rates(sub, typ, grp))
                    decomp_rows.append(score_decomp(psub, grp))
                    short_rows.append(shortfall_summary(sub, typ, grp))
                # store only-mix lower cases for primary+robustness
                if asset in INDEX_ASSETS:
                    if typ == "end":
                        mask = (~g0["end_lo_base"]) & g0["end_lo_mix"]
                        cases = g0.loc[mask, ["asset", "h", "date", "resolve_date", "period", "bin", "ret", "vol20",
                                              "w_end_base", "w_end_mix"]].copy()
                        cases["type"] = typ
                        cases["y"] = -cases["ret"]
                        cases["w_base"] = cases["w_end_base"]
                        cases["w_mix"] = cases["w_end_mix"]
                    else:
                        mask = (~g0["path_lo_base"]) & g0["path_lo_mix"]
                        cases = g0.loc[mask, ["asset", "h", "date", "resolve_date", "period", "bin", "dn", "vol20",
                                              "w_path_base", "w_path_mix"]].copy()
                        cases["type"] = typ
                        cases["y"] = cases["dn"]
                        cases["w_base"] = cases["w_path_base"]
                        cases["w_mix"] = cases["w_path_mix"]
                    if len(cases):
                        cases["shortfall_vs_mix"] = cases["y"] - cases["w_mix"]
                        cases["y_minus_base_w"] = cases["y"] - cases["w_base"]
                        cases["narrower"] = cases["w_mix"] < cases["w_base"]
                        only_mix_cases.append(cases[[
                            "asset", "h", "type", "date", "resolve_date", "period", "bin", "vol20",
                            "y", "w_base", "w_mix", "shortfall_vs_mix", "y_minus_base_w", "narrower"
                        ]])

    trans = pd.DataFrame(trans_rows)
    bins = pd.DataFrame(bin_rows)
    decomp = pd.DataFrame(decomp_rows)
    shorts = pd.DataFrame(short_rows)
    ind_med = pd.DataFrame(industry_median_lower(o))
    cases = pd.concat(only_mix_cases, ignore_index=True) if only_mix_cases else pd.DataFrame()

    trans.to_csv(OUT / "transitions.csv", index=False)
    bins.to_csv(OUT / "bin_period_rates.csv", index=False)
    decomp.to_csv(OUT / "score_decomposition.csv", index=False)
    shorts.to_csv(OUT / "shortfall_summary.csv", index=False)
    ind_med.to_csv(OUT / "industry_median_lower.csv", index=False)
    if len(cases):
        cases.to_csv(OUT / "only_mix_lower_misses_indices.csv", index=False)

    # compact primary highlights for the report
    def pick(df, **kw):
        q = df
        for k, v in kw.items():
            q = q[q[k] == v]
        return q

    highlights = {
        "source_predictions_sha256": sha256_file(SRC),
        "n_rows_loaded": int(len(o)),
        "date_min": str(o.date.min()),
        "date_max": str(o.date.max()),
        "resolve_max": str(o.resolve_date.max()),
        "verify": {k: verify[k] for k in verify if k != "details"},
        "sh_end5_lower_all": pick(trans, asset=PRIMARY, h=5, type="end", side="lower", group="all").to_dict("records"),
        "sh_end20_lower_all": pick(trans, asset=PRIMARY, h=20, type="end", side="lower", group="all").to_dict("records"),
        "sh_end20_upper_all": pick(trans, asset=PRIMARY, h=20, type="end", side="upper", group="all").to_dict("records"),
        "sh_path5_score_2013": pick(decomp, asset=PRIMARY, h=5, type="path", group="2013-2019").to_dict("records"),
        "sh_path20_score_2013": pick(decomp, asset=PRIMARY, h=20, type="path", group="2013-2019").to_dict("records"),
        "sh_path5_lower_2013": pick(trans, asset=PRIMARY, h=5, type="path", side="lower", group="2013-2019").to_dict("records"),
        "industry_medians": ind_med.to_dict("records"),
    }
    (OUT / "highlights.json").write_text(json.dumps(highlights, ensure_ascii=False, indent=2) + "\n")

    meta = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "protocol_sha256": hashlib.sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
        "source_predictions": str(SRC),
        "source_predictions_sha256": sha256_file(SRC),
        "cutoff": CFG["cutoff"],
        "n_rows": int(len(o)),
        "first_oos": str(o.date.min()),
        "last_origin": str(o.date.max()),
        "last_resolve": str(o.resolve_date.max()),
        "verify_coverage_checks": verify["n_index_coverage_ok"],
        "verify_period_checks": verify["period_mix_lower_ok"],
        "n_only_mix_lower_index_rows": int(len(cases)),
    }
    (OUT / "run-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print("\n=== SH end h=5 lower transitions ===")
    print(pick(trans, asset=PRIMARY, h=5, type="end", side="lower").to_string(index=False))
    print("\n=== SH end h=20 lower/upper all ===")
    print(pick(trans, asset=PRIMARY, h=20, type="end", group="all").to_string(index=False))
    print("\n=== SH path score decomp 2013-2019 ===")
    cols = ["h","type","n","mean_score_base","mean_score_mix","mean_score_delta","mean_width_term","mean_pen_term",
            "n_new_miss","contrib_score_new_miss","n_old_miss_still","contrib_score_old_miss_still",
            "n_fixed_miss","contrib_score_fixed_miss","n_still_covered","contrib_score_still_covered"]
    print(pick(decomp, asset=PRIMARY, group="2013-2019")[cols].to_string(index=False))
    print("\n=== SH bin width ratios end h=5 all ===")
    print(pick(bins, asset=PRIMARY, h=5, type="end", group="all")[
        ["bin","n","coverage_base","coverage_mix","lower_miss_base","lower_miss_mix","mean_width_ratio"]
    ].to_string(index=False))


if __name__ == "__main__":
    main()
