#!/usr/bin/env python3
"""C-2026-11-14-a macro-stage second round (2026-12-08).

Slice the frozen 2026-11-24 first-round interval OOS predictions by the
2026-12-03 point-in-time growth-inflation clock (complete_clock).
No re-estimation, no new market data, cutoff 2026-11-09.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RP = HERE.parent
SRC = RP / "2026-11-24-interval-round1" / "results" / "oos_predictions.csv.gz"
PAIR = RP / "2026-11-24-interval-round1" / "results" / "paired_summary.csv"
TRANS = RP / "2026-11-30-interval-lower-tail" / "results" / "transitions.csv"
PIT = HERE / "inputs" / "daily_point_in_time_regimes.csv"

CUTOFF = "2026-11-09"
START = "2013-01-11"
QUADRANTS = ["衰退", "滞胀", "过热", "复苏"]
MC_VALUES = ["宽货币紧信用", "宽货币宽信用", "紧货币紧信用", "紧货币宽信用"]
PRIMARY = "sh_index_daily_em"
ROBUST = ["hs300_daily_em", "csi500", "cyb"]
ALPHA = {"end": 0.2, "path": 0.1}
TARGET = {"end": 0.80, "path": 0.90}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def normal_two_sided_p(z: float) -> float:
    if not math.isfinite(z):
        return math.nan
    return math.erfc(abs(z) / math.sqrt(2.0))


def nw_mean_test(d: np.ndarray, lag: int) -> tuple[float, float, float]:
    """Mean of d, Newey-West Bartlett HAC standard error, two-sided normal p."""
    d = np.asarray(d, dtype=float)
    n = len(d)
    if n < 3:
        return (float(d.mean()) if n else math.nan, math.nan, math.nan)
    e = d - d.mean()
    g0 = float(e @ e) / n
    lrv = g0
    for k in range(1, min(lag, n - 1) + 1):
        gk = float(e[k:] @ e[:-k]) / n
        lrv += 2.0 * (1.0 - k / (lag + 1.0)) * gk
    if lrv <= 0:
        return float(d.mean()), math.nan, math.nan
    se = math.sqrt(lrv / n)
    z = d.mean() / se
    return float(d.mean()), float(se), normal_two_sided_p(z)


def bh_qvalues(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: (math.inf if not math.isfinite(pvals[i]) else pvals[i], i))
    q = [math.nan] * m
    prev = 1.0
    for rank, i in list(enumerate(order, start=1))[::-1]:
        p = pvals[i]
        if not math.isfinite(p):
            continue
        val = min(prev, p * m / rank)
        q[i] = val
        prev = val
    return q


def hac_lag(n: int, h: int) -> int:
    base = int(math.floor(n ** (1.0 / 3.0)))
    return max(3, base) if h == 20 else max(1, base)


def attach_flags(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["end_lo_base"] = d["ret"] < -d["w_end_base"]
    d["end_hi_base"] = d["ret"] > d["w_end_base"]
    d["end_lo_mix"] = d["ret"] < -d["w_end_mix"]
    d["end_hi_mix"] = d["ret"] > d["w_end_mix"]
    d["path_lo_base"] = d["dn"] > d["w_path_base"]
    d["path_hi_base"] = d["up"] > d["w_path_base"]
    d["path_lo_mix"] = d["dn"] > d["w_path_mix"]
    d["path_hi_mix"] = d["up"] > d["w_path_mix"]
    return d


def cols(typ: str):
    if typ == "end":
        return "w_end_base", "w_end_mix", "end_lo", "end_hi", None
    return "w_path_base", "w_path_mix", "path_lo", "path_hi", "path"


def metrics(g: pd.DataFrame, typ: str, h: int) -> dict:
    wb, wm, lo, hi, mag = cols(typ)
    a = ALPHA[typ]
    n = len(g)
    out = {"n": int(n)}
    if n == 0:
        return out
    lob, lom = g[f"{lo}_base"].to_numpy(bool), g[f"{lo}_mix"].to_numpy(bool)
    hib, him = g[f"{hi}_base"].to_numpy(bool), g[f"{hi}_mix"].to_numpy(bool)
    w_b, w_m = g[wb].to_numpy(float), g[wm].to_numpy(float)
    m = np.abs(g["ret"].to_numpy(float)) if mag is None else g[mag].to_numpy(float)
    s_b = 2 * w_b + (2 / a) * np.maximum(m - w_b, 0)
    s_m = 2 * w_m + (2 / a) * np.maximum(m - w_m, 0)
    out.update({
        "coverage_base": float((~(lob | hib)).mean()),
        "coverage_mix": float((~(lom | him)).mean()),
        "lower_miss_base": float(lob.mean()),
        "lower_miss_mix": float(lom.mean()),
        "upper_miss_base": float(hib.mean()),
        "upper_miss_mix": float(him.mean()),
        "lower_only_mix_new": int((lom & ~lob).sum()),
        "lower_only_base_fixed": int((lob & ~lom).sum()),
        "width_change": float(w_m.mean() / w_b.mean() - 1),
        "narrower_share": float((w_m < w_b - 1e-15).mean()),
        "score_base": float(s_b.mean()),
        "score_mix": float(s_m.mean()),
        "score_skill": float(1 - s_m.mean() / s_b.mean()),
    })
    lag = hac_lag(n, h)
    out["hac_lag"] = lag
    dl = lom.astype(float) - lob.astype(float)
    md, se, p = nw_mean_test(dl, lag)
    out.update({"lower_diff_mix_minus_base": md, "lower_diff_se": se, "lower_diff_p": p})
    ds = s_m - s_b
    md, se, p = nw_mean_test(ds, lag)
    out.update({"score_diff_mix_minus_base": md, "score_diff_se": se, "score_diff_p": p})
    # vol-bin coverage gap (frozen sigma20 tercile bins)
    gaps = {}
    for sc, lob_, hib_ in [("base", lob, hib), ("mix", lom, him)]:
        covs = []
        for b in ["low", "mid", "high"]:
            mb = (g["bin"] == b).to_numpy()
            if mb.sum() >= 10:
                covs.append(float((~(lob_[mb] | hib_[mb])).mean()))
        gaps[sc] = (max(covs) - min(covs)) if len(covs) >= 2 else math.nan
        out[f"n_bins_{sc}"] = len(covs)
    out["bin_gap_base"] = gaps["base"]
    out["bin_gap_mix"] = gaps["mix"]
    tgt = TARGET[typ]
    cond = {
        "A_lower_tail": out["lower_miss_mix"] <= out["lower_miss_base"],
        "B_score": out["score_mix"] <= out["score_base"],
        "C_coverage": abs(out["coverage_mix"] - tgt) <= 0.03,
        "D_bin_gap": (gaps["mix"] <= gaps["base"]) if math.isfinite(gaps["mix"]) and math.isfinite(gaps["base"]) else False,
    }
    out.update(cond)
    out["quadrant_pass"] = all(cond.values())
    return out


def slice_rows(g: pd.DataFrame, clock_col: str) -> list[tuple[str, pd.DataFrame]]:
    rows = [("complete_window", g)]
    for q in QUADRANTS:
        rows.append((q, g[g[clock_col] == q]))
    rows.append(("非衰退", g[g[clock_col].isin([x for x in QUADRANTS if x != "衰退"])]))
    rows.append(("2013-01-11_to_2019-12-31", g[g["date"] <= "2019-12-31"]))
    rows.append(("2020-01-01_to_2026-11-09", g[g["date"] >= "2020-01-01"]))
    return rows


def replication(o_all: pd.DataFrame) -> dict:
    checks = []
    pair = pd.read_csv(PAIR)
    for asset in [PRIMARY, *ROBUST]:
        for h in [5, 20]:
            g = o_all[(o_all.asset == asset) & (o_all.h == h)]
            for typ in ["end", "path"]:
                pr = pair[(pair.asset == asset) & (pair.h == h) & (pair.type == typ)]
                if g.empty or pr.empty:
                    continue
                mm = metrics(g, typ, h)
                ok = (
                    abs(mm["coverage_base"] - float(pr.coverage_base.iloc[0])) < 1e-12
                    and abs(mm["coverage_mix"] - float(pr.coverage_mix.iloc[0])) < 1e-12
                    and abs(mm["lower_miss_base"] - float(pr.lower_miss_base.iloc[0])) < 1e-12
                    and abs(mm["lower_miss_mix"] - float(pr.lower_miss_mix.iloc[0])) < 1e-12
                )
                checks.append({"check": "paired_summary", "asset": asset, "h": h, "type": typ, "ok": bool(ok)})
    tr = pd.read_csv(TRANS)
    for h, typ, side, rb, rm in [
        (5, "end", "lower", 0.09538002980625931, 0.10134128166915052),
        (20, "end", "upper", 0.100299, 0.079341),
    ]:
        row = tr[(tr.asset == PRIMARY) & (tr.h == h) & (tr.type == typ) & (tr.side == side) & (tr.group == "all")].iloc[0]
        checks.append({
            "check": "11-30_transitions", "asset": PRIMARY, "h": h, "type": typ, "side": side,
            "rate_base": float(row.rate_base), "rate_mix": float(row.rate_mix),
            "ok": bool(abs(float(row.rate_base) - rb) < 1e-6 and abs(float(row.rate_mix) - rm) < 1e-6),
        })
    return {"n_checks": len(checks), "n_ok": int(sum(c["ok"] for c in checks)), "details": checks}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="results")
    args = ap.parse_args()
    out = HERE / args.output
    out.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(SRC)
    assert raw["resolve_date"].max() <= CUTOFF, raw["resolve_date"].max()
    o_all = attach_flags(raw)
    rep = replication(o_all)
    if rep["n_ok"] != rep["n_checks"]:
        (out / "replication.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2))
        raise SystemExit("REPLICATION FAILED")

    pit = pd.read_csv(PIT)
    pit = pit[pit["date"] <= CUTOFF]
    keep = ["date", "complete_clock", "shift1_clock", "complete_mc", "clock_lookahead"]
    m = o_all.merge(pit[keep], on="date", how="left", validate="many_to_one")
    assert m["complete_clock"].notna().sum() + m["complete_clock"].isna().sum() == len(m)
    for c in ["complete_clock", "shift1_clock", "complete_mc"]:
        m[c] = m[c].fillna("")
    main_mask = (m["date"] >= START) & (m["date"] <= CUTOFF) & (m["complete_clock"] != "")
    dropped = m[(m["date"] < START)][["asset", "h", "date"]].drop_duplicates()

    rows = []
    assets = [PRIMARY, *ROBUST]
    industries = sorted(a for a in m.asset.unique() if a not in assets)
    for asset in assets + industries:
        for h in [5, 20]:
            g_all = m[(m.asset == asset) & (m.h == h) & main_mask]
            if g_all.empty:
                continue
            for typ in ["end", "path"]:
                for clock_col, clock_name in [("complete_clock", "complete_clock"), ("shift1_clock", "shift1_clock")]:
                    for sl, sub in slice_rows(g_all, clock_col):
                        if clock_name == "shift1_clock" and sl not in QUADRANTS:
                            continue
                        r = {"asset": asset, "h": h, "type": typ, "clock": clock_name, "slice": sl}
                        r.update(metrics(sub, typ, h))
                        rows.append(r)
                # money-credit secondary
                for q in MC_VALUES:
                    sub = g_all[g_all["complete_mc"] == q]
                    r = {"asset": asset, "h": h, "type": typ, "clock": "complete_mc", "slice": q}
                    r.update(metrics(sub, typ, h))
                    rows.append(r)
                # lookahead diagnostic
                for lab, val in [("lookahead_true", True), ("lookahead_false", False)]:
                    sub = g_all[g_all["clock_lookahead"].astype(str) == str(val)]
                    r = {"asset": asset, "h": h, "type": typ, "clock": "clock_lookahead", "slice": lab}
                    r.update(metrics(sub, typ, h))
                    rows.append(r)
    res = pd.DataFrame(rows)

    # primary BH family: Shanghai h=5 end complete_clock 4 quadrants x {lower, score}
    fam_mask = (
        (res.asset == PRIMARY) & (res.h == 5) & (res.type == "end")
        & (res.clock == "complete_clock") & (res.slice.isin(QUADRANTS))
    )
    fam = res[fam_mask]
    fam_rows = []
    for _, r in fam.iterrows():
        fam_rows.append({"slice": r["slice"], "test": "lower_miss_diff", "diff": r["lower_diff_mix_minus_base"], "p": r["lower_diff_p"]})
        fam_rows.append({"slice": r["slice"], "test": "score_diff", "diff": r["score_diff_mix_minus_base"], "p": r["score_diff_p"]})
    qs = bh_qvalues([x["p"] for x in fam_rows])
    for x, q in zip(fam_rows, qs):
        x["bh_q"] = q
    fam_df = pd.DataFrame(fam_rows)

    res.to_csv(out / "by_regime.csv", index=False)
    fam_df.to_csv(out / "primary_bh_family.csv", index=False)
    (out / "replication.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2))

    # vol-bin composition by quadrant (Shanghai h=5) descriptive
    g = m[(m.asset == PRIMARY) & (m.h == 5) & main_mask]
    comp = pd.crosstab(g["complete_clock"], g["bin"], normalize="index")
    comp["n"] = g.groupby("complete_clock").size()
    comp.to_csv(out / "volbin_composition_sh_h5.csv")

    manifest = {
        "frozen_predictions": str(SRC.relative_to(RP.parent)),
        "frozen_predictions_sha256": sha256_file(SRC),
        "pit_clock": str(PIT.relative_to(RP.parent)),
        "pit_clock_sha256": sha256_file(PIT),
        "cutoff": CUTOFF,
        "main_start": START,
        "dropped_before_start_rows": int((m["date"] < START).sum()),
        "dropped_before_start_dates": sorted(dropped["date"].unique().tolist()),
    }
    (out / "input-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))

    # highlights
    def pick(asset, h, typ, clock, sl):
        r = res[(res.asset == asset) & (res.h == h) & (res.type == typ) & (res.clock == clock) & (res.slice == sl)]
        return r.iloc[0].to_dict() if len(r) else {}

    hl = {"replication": {"n_checks": rep["n_checks"], "n_ok": rep["n_ok"]}}
    for h in [5, 20]:
        for typ in ["end", "path"]:
            hl[f"sh_h{h}_{typ}"] = [pick(PRIMARY, h, typ, "complete_clock", s) for s in ["complete_window", *QUADRANTS, "非衰退", "2013-01-11_to_2019-12-31", "2020-01-01_to_2026-11-09"]]
            hl[f"sh_h{h}_{typ}_shift1"] = [pick(PRIMARY, h, typ, "shift1_clock", s) for s in QUADRANTS]
    hl["primary_bh_family"] = fam_rows
    (out / "highlights.json").write_text(json.dumps(hl, ensure_ascii=False, indent=2, default=str))

    lines = [f"REPLICATION {rep['n_ok']}/{rep['n_checks']}"]
    for h in [5, 20]:
        for typ in ["end", "path"]:
            lines.append(f"\n== Shanghai h={h} {typ} (complete_clock) ==")
            lines.append("slice | n | cov_base cov_mix | low_base low_mix | up_base up_mix | width_chg | score_skill | bin_gap_b bin_gap_m | A B C D | p_low p_score")
            for s in ["complete_window", *QUADRANTS, "非衰退", "2013-01-11_to_2019-12-31", "2020-01-01_to_2026-11-09"]:
                r = pick(PRIMARY, h, typ, "complete_clock", s)
                if not r:
                    continue
                lines.append(
                    f"{s} | {r['n']} | {r['coverage_base']:.4f} {r['coverage_mix']:.4f} | {r['lower_miss_base']:.4f} {r['lower_miss_mix']:.4f} | "
                    f"{r['upper_miss_base']:.4f} {r['upper_miss_mix']:.4f} | {r['width_change']:+.4f} | {r['score_skill']:+.4f} | "
                    f"{r['bin_gap_base']:.4f} {r['bin_gap_mix']:.4f} | {int(r['A_lower_tail'])} {int(r['B_score'])} {int(r['C_coverage'])} {int(r['D_bin_gap'])} | "
                    f"{r['lower_diff_p']:.4f} {r['score_diff_p']:.4f}"
                )
    lines.append("\nprimary BH family:")
    for x in fam_rows:
        lines.append(f"{x['slice']} {x['test']} diff={x['diff']:+.5f} p={x['p']:.4f} q={x['bh_q']:.4f}")
    (out / "highlights.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
