#!/usr/bin/env python3
"""C-2026-11-21-a / C-2026-11-17-c macro-regime second round.

Research only. Uses frozen first-round OOS predictions and the 2026-12-03
point-in-time clocks. Does not write methodology, predictions, or official data/.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
R1_DIR = ROOT / "2026-11-24-us-spillover-oos"
R17_DIR = ROOT / "2026-11-27-us-composite-sox-17c"
PIT_SRC = ROOT / "2026-12-03-macro-release-vintage" / "results" / "daily_point_in_time_regimes.csv"
CUTOFF = pd.Timestamp("2026-11-09")
COMPLETE_START = pd.Timestamp("2013-01-11")
MIN_N = 30
MIN_ALARM_N = 10
CLOCK_VALUES = ["衰退", "滞胀", "过热", "复苏"]
MC_VALUES = ["宽货币紧信用", "紧货币紧信用", "紧货币宽信用", "宽货币宽信用"]
MAIN_SLICES = [
    "complete_window",
    "衰退",
    "滞胀",
    "过热",
    "复苏",
    "衰退_binary",
    "非衰退",
    "2013-01-11_to_2019-12-31",
    "2020-01-01_to_2026-11-09",
]
R1_PERIODS = [
    "full_oos",
    "2014-01-01_to_2019-12-31",
    "2020-01-01_to_2026-11-09",
    "common_ndx_oos_window",
]
PAIRS_21A = [
    ("sh", "spx", True),
    ("sh", "ndx", False),
    ("hs300", "spx", False),
]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot import {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


r21 = load_module("spillover_r1_20261124", R1_DIR / "run_experiment.py")
r17 = load_module("sox17c_r1_20261127", R17_DIR / "run_experiment.py")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def add_volmix_brier(pred: pd.DataFrame, mask: np.ndarray, out: dict, nw: int) -> dict:
    """Pre-registered 1-week metric: US-model Brier vs vol-mix, NW lags as in R1."""
    if out.get("too_small") or int(out.get("n", 0)) < MIN_N:
        return out
    d = pred.loc[mask].copy()
    if "y_class" not in d.columns or "p_vol_down" not in d.columns:
        return out
    cls = d["y_class"].to_numpy(dtype=float)
    b_vol = np.array(
        [
            r21.brier(np.array([r.p_vol_down, r.p_vol_flat, r.p_vol_up], dtype=float), int(c))
            if np.isfinite(c)
            else np.nan
            for r, c in zip(d.itertuples(index=False), cls)
        ]
    )
    out["brier_vol_check"] = float(np.nanmean(b_vol))
    for model in r21.MODELS:
        cols = [f"{model}_p_down", f"{model}_p_flat", f"{model}_p_up"]
        if any(c not in d.columns for c in cols):
            continue
        bs = np.array(
            [
                r21.brier(
                    np.array(
                        [getattr(r, f"{model}_p_down"), getattr(r, f"{model}_p_flat"), getattr(r, f"{model}_p_up")],
                        dtype=float,
                    ),
                    int(c),
                )
                if np.isfinite(c)
                else np.nan
                for r, c in zip(d.itertuples(index=False), cls)
            ]
        )
        brier_m = float(np.nanmean(bs))
        out[f"{model}_brier_vs_volmix"] = brier_m
        vol = out.get("brier_vol", out.get("brier_vol_check"))
        out[f"{model}_brier_skill_vs_volmix"] = (
            1.0 - brier_m / vol if vol and vol > 0 else float("nan")
        )
        mu, se = r21.newey_west_mean(b_vol - bs, nw)
        t = mu / se if se and se > 0 else float("nan")
        out[f"{model}_brier_dm_vs_volmix_t"] = t
        out[f"{model}_brier_dm_vs_volmix_p"] = r21.two_sided_p(t)
    return out


def load_pred_21(cn: str, us: str, target: str) -> pd.DataFrame:
    p = R1_DIR / "results" / f"pred_{cn}__{us}__main_{target}.csv.gz"
    df = pd.read_csv(p)
    df["cn_date"] = pd.to_datetime(df["cn_date"])
    df = df.loc[df["cn_date"] <= CUTOFF].copy()
    return df


def load_pred_17(cn: str, target: str) -> pd.DataFrame:
    p = R17_DIR / "results" / f"pred_{cn}__main_{target}.csv.gz"
    df = pd.read_csv(p)
    df["cn_date"] = pd.to_datetime(df["cn_date"])
    df = df.loc[df["cn_date"] <= CUTOFF].copy()
    return df


def load_pit(dest: Path) -> pd.DataFrame:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or sha256_file(dest) != sha256_file(PIT_SRC):
        shutil.copy2(PIT_SRC, dest)
    pit = pd.read_csv(dest, parse_dates=["date"])
    pit = pit.loc[pit["date"] <= CUTOFF].copy()
    pit = pit.rename(columns={"date": "cn_date"})
    keep = [
        "cn_date",
        "complete_clock",
        "shift1_clock",
        "complete_mc",
        "shift1_mc",
        "clock_lookahead",
        "mc_lookahead",
        "recession_shift1",
        "recession_early_fire",
        "clock_Tm1_ready",
        "dom",
    ]
    return pit[keep]


def attach_pit(pred: pd.DataFrame, pit: pd.DataFrame) -> pd.DataFrame:
    out = pred.merge(pit, on="cn_date", how="left", validate="many_to_one")
    return out


def main_sample_mask(df: pd.DataFrame) -> np.ndarray:
    d = pd.to_datetime(df["cn_date"])
    clock = df["complete_clock"]
    return (d >= COMPLETE_START) & (d <= CUTOFF) & clock.notna().to_numpy()


def slice_mask(df: pd.DataFrame, slice_name: str, clock_col: str, base: np.ndarray) -> np.ndarray:
    d = pd.to_datetime(df["cn_date"])
    clock = df[clock_col]
    m = base.copy()
    if slice_name == "complete_window":
        return m
    if slice_name in CLOCK_VALUES:
        return m & (clock == slice_name).to_numpy()
    if slice_name in MC_VALUES:
        return m & (df["complete_mc"] == slice_name).to_numpy()
    if slice_name == "衰退_binary":
        return m & (clock == "衰退").to_numpy()
    if slice_name == "非衰退":
        return m & clock.notna().to_numpy() & (clock != "衰退").to_numpy()
    if slice_name == "2013-01-11_to_2019-12-31":
        return m & (d >= COMPLETE_START) & (d <= "2019-12-31")
    if slice_name == "2020-01-01_to_2026-11-09":
        return m & (d >= "2020-01-01") & (d <= CUTOFF)
    if slice_name == "lookahead_true":
        return m & (df["clock_lookahead"] == True).to_numpy()  # noqa: E712
    if slice_name == "lookahead_false":
        return m & (df["clock_lookahead"] == False).to_numpy()  # noqa: E712
    raise ValueError(slice_name)


def summarize_21(pred: pd.DataFrame, target: str, period: str, mask: np.ndarray) -> dict:
    rec = r21.summarize_predictions(pred, target, period, mask)
    if target == "fwd5_incl":
        rec = add_volmix_brier(pred, mask, rec, nw=10)
    rec["too_small"] = bool(rec.get("too_small", False) or rec.get("n", 0) < MIN_N)
    return rec


def supported_overnight(rec: dict) -> str | None:
    if rec.get("too_small"):
        return "too_small"
    r2 = rec.get("linear_oos_r2")
    p = rec.get("linear_cw_vs_mean_p")
    if r2 is None or p is None or not np.isfinite(r2) or not np.isfinite(p):
        return "na"
    return "yes" if (r2 > 0 and p < 0.05) else "no"


def supported_week_21(rec: dict) -> str | None:
    if rec.get("too_small"):
        return "too_small"
    sk = rec.get("linear_brier_skill_vs_volmix")
    p = rec.get("linear_brier_dm_vs_volmix_p")
    if sk is None or p is None or not np.isfinite(sk) or not np.isfinite(p):
        return "na"
    return "yes" if (sk > 0 and p < 0.05) else "no"


def supported_week_17(rec: dict) -> str | None:
    if rec.get("too_small") or rec.get("n", 0) < MIN_N:
        return "too_small"
    sk = rec.get("or_event_plus_volmix_brier_skill_vs_volmix")
    p = rec.get("or_event_plus_volmix_brier_dm_vs_volmix_p")
    if sk is None or p is None or not np.isfinite(sk) or not np.isfinite(p):
        return "na"
    return "yes" if (sk > 0 and p < 0.05) else "no"


def ndx_first_oos(pred: pd.DataFrame) -> pd.Timestamp:
    return pd.to_datetime(pred["cn_date"]).min()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="results")
    args = parser.parse_args()
    outdir = HERE / args.output
    outdir.mkdir(parents=True, exist_ok=True)
    inputs = HERE / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)

    pit = load_pit(inputs / "daily_point_in_time_regimes.csv")
    manifest = {
        "pit_src": str(PIT_SRC),
        "pit_sha256": sha256_file(inputs / "daily_point_in_time_regimes.csv"),
        "r1_dir": str(R1_DIR),
        "r17_dir": str(R17_DIR),
        "cutoff": str(CUTOFF.date()),
        "input_files": {},
    }

    # ---- replication of first-round published numbers ----
    replication = []
    for cn, us, _primary in PAIRS_21A:
        for target in r21.TARGETS:
            pred = load_pred_21(cn, us, target)
            src = R1_DIR / "results" / f"pred_{cn}__{us}__main_{target}.csv.gz"
            manifest["input_files"][src.name] = sha256_file(src)
            first = ndx_first_oos(pred) if us == "ndx" else pd.Timestamp("2016-03-14")
            # For SPX/HS300, common_ndx window still starts 2016-03-14 as in R1.
            if us != "ndx":
                first = pd.Timestamp("2016-03-14")
            for period in R1_PERIODS:
                mask = r21.period_mask(pred["cn_date"], period, first)
                rec = summarize_21(pred, target, period, mask)
                rec.update({"cn_asset": cn, "us_asset": us, "alignment": "main", "kind": "replication_r1"})
                replication.append(rec)

    # 17c replication
    for cn in ("sh", "hs300"):
        pred = load_pred_17(cn, "fwd5_incl")
        src = R17_DIR / "results" / f"pred_{cn}__main_fwd5_incl.csv.gz"
        manifest["input_files"][src.name] = sha256_file(src)
        mask = np.ones(len(pred), dtype=bool)
        rec = r17.summarize_three_class(pred, "full_oos", mask, nw=10)
        rec.update({"cn_asset": cn, "alignment": "main", "target": "fwd5_incl", "kind": "replication_17c"})
        replication.append(rec)

    rep_df = pd.DataFrame(replication)
    rep_df.to_csv(outdir / "replication.csv", index=False)

    checks = []
    row = next(
        r
        for r in replication
        if r.get("cn_asset") == "sh"
        and r.get("us_asset") == "spx"
        and r.get("target") == "on"
        and r.get("period") == "full_oos"
    )
    r2 = float(row["linear_oos_r2"])
    n = int(row["n"])
    ok_r2 = abs(r2 - 0.250469) < 5e-7
    ok_n = n == 5042
    checks.append(
        {
            "check": "sh_spx_main_on_full_oos_linear_r2",
            "expected": 0.250469,
            "observed": r2,
            "n_expected": 5042,
            "n_observed": n,
            "ok": bool(ok_r2 and ok_n),
        }
    )
    row17 = next(
        r
        for r in replication
        if r.get("cn_asset") == "sh"
        and r.get("kind") == "replication_17c"
        and r.get("period") == "full_oos"
    )
    sk17 = float(row17.get("or_event_plus_volmix_brier_skill_vs_volmix"))
    checks.append(
        {
            "check": "sh_17c_fwd5_incl_full_oos_or_skill_vs_volmix_negative",
            "observed": sk17,
            "ok": bool(np.isfinite(sk17) and sk17 < 0),
        }
    )
    if not all(c["ok"] for c in checks):
        raise SystemExit(f"replication failed: {json.dumps(checks, ensure_ascii=False)}")

    # ---- regime slices ----
    rows_21 = []
    pred_cache: dict[tuple[str, str, str], pd.DataFrame] = {}
    for cn, us, primary in PAIRS_21A:
        for target in r21.TARGETS:
            pred0 = load_pred_21(cn, us, target)
            pred = attach_pit(pred0, pit)
            pred_cache[(cn, us, target)] = pred
            base = main_sample_mask(pred)
            # main clock slices
            for sl in MAIN_SLICES:
                mask = slice_mask(pred, sl, "complete_clock", base)
                rec = summarize_21(pred, target, sl, mask)
                rec.update(
                    {
                        "cn_asset": cn,
                        "us_asset": us,
                        "alignment": "main",
                        "clock": "complete_clock",
                        "slice": sl,
                        "primary": primary,
                        "kind": "main",
                        "n_base": int(base.sum()),
                    }
                )
                if target == "on":
                    rec["overnight_supported"] = supported_overnight(rec)
                if target == "fwd5_incl":
                    rec["week_translation_supported"] = supported_week_21(rec)
                if target == "fwd5_excl":
                    rec["placebo_linear_cw"] = supported_overnight(rec)
                rows_21.append(rec)
            # shift1 label contrast on the same dates
            for sl in MAIN_SLICES:
                mask = slice_mask(pred, sl, "shift1_clock", base)
                rec = summarize_21(pred, target, sl, mask)
                rec.update(
                    {
                        "cn_asset": cn,
                        "us_asset": us,
                        "alignment": "main",
                        "clock": "shift1_clock_same_sample",
                        "slice": sl,
                        "primary": primary,
                        "kind": "robustness_shift1",
                        "n_base": int(base.sum()),
                    }
                )
                rows_21.append(rec)
            # money-credit secondary
            if target in ("on", "fwd5_incl"):
                base_mc = base & pred["complete_mc"].notna().to_numpy()
                for sl in ["complete_window", *MC_VALUES]:
                    mask = slice_mask(pred, sl, "complete_clock", base_mc) if sl == "complete_window" else slice_mask(
                        pred, sl, "complete_clock", base_mc
                    )
                    rec = summarize_21(pred, target, sl, mask)
                    rec.update(
                        {
                            "cn_asset": cn,
                            "us_asset": us,
                            "alignment": "main",
                            "clock": "complete_mc",
                            "slice": sl,
                            "primary": primary,
                            "kind": "secondary_mc",
                            "n_base": int(base_mc.sum()),
                        }
                    )
                    rows_21.append(rec)
            # lookahead diagnostic, primary pair only
            if primary and target in ("on", "fwd5_incl", "fwd5_excl"):
                for sl in ("lookahead_true", "lookahead_false"):
                    mask = slice_mask(pred, sl, "complete_clock", base)
                    rec = summarize_21(pred, target, sl, mask)
                    rec.update(
                        {
                            "cn_asset": cn,
                            "us_asset": us,
                            "alignment": "main",
                            "clock": "complete_clock",
                            "slice": sl,
                            "primary": primary,
                            "kind": "diagnostic_lookahead",
                            "n_base": int(base.sum()),
                        }
                    )
                    rows_21.append(rec)

    df21 = pd.DataFrame(rows_21)
    df21.to_csv(outdir / "summary_21a_by_regime.csv", index=False)

    rows_17 = []
    for cn in ("sh", "hs300"):
        pred0 = load_pred_17(cn, "fwd5_incl")
        pred = attach_pit(pred0, pit)
        base = main_sample_mask(pred)
        for sl in MAIN_SLICES:
            mask = slice_mask(pred, sl, "complete_clock", base)
            rec = r17.summarize_three_class(pred, sl, mask, nw=10)
            rec.update(
                {
                    "cn_asset": cn,
                    "alignment": "main",
                    "target": "fwd5_incl",
                    "clock": "complete_clock",
                    "slice": sl,
                    "kind": "main",
                    "n_base": int(base.sum()),
                    "week_rule_supported": supported_week_17(rec),
                }
            )
            rows_17.append(rec)
        for sl in MAIN_SLICES:
            mask = slice_mask(pred, sl, "shift1_clock", base)
            rec = r17.summarize_three_class(pred, sl, mask, nw=10)
            rec.update(
                {
                    "cn_asset": cn,
                    "alignment": "main",
                    "target": "fwd5_incl",
                    "clock": "shift1_clock_same_sample",
                    "slice": sl,
                    "kind": "robustness_shift1",
                    "n_base": int(base.sum()),
                    "week_rule_supported": supported_week_17(rec),
                }
            )
            rows_17.append(rec)
        if cn == "sh":
            for sl in ("lookahead_true", "lookahead_false"):
                mask = slice_mask(pred, sl, "complete_clock", base)
                rec = r17.summarize_three_class(pred, sl, mask, nw=10)
                rec.update(
                    {
                        "cn_asset": cn,
                        "alignment": "main",
                        "target": "fwd5_incl",
                        "clock": "complete_clock",
                        "slice": sl,
                        "kind": "diagnostic_lookahead",
                        "n_base": int(base.sum()),
                        "week_rule_supported": supported_week_17(rec),
                    }
                )
                rows_17.append(rec)

    df17 = pd.DataFrame(rows_17)
    df17.to_csv(outdir / "summary_17c_by_regime.csv", index=False)

    # ---- BH family (pre-registered 36 tests) ----
    family = []

    def add_test(name, rec, p_key, stat_key=None):
        family.append(
            {
                "test": name,
                "slice": rec.get("slice") or rec.get("period"),
                "n": rec.get("n"),
                "too_small": rec.get("too_small", rec.get("n", 0) < MIN_N),
                "stat": rec.get(stat_key) if stat_key else None,
                "p": rec.get(p_key),
            }
        )

    for sl in MAIN_SLICES:
        rec_on = next(
            r
            for r in rows_21
            if r["cn_asset"] == "sh"
            and r["us_asset"] == "spx"
            and r["target"] == "on"
            and r["kind"] == "main"
            and r["slice"] == sl
        )
        add_test("21a_on_linear_cw_vs_mean", rec_on, "linear_cw_vs_mean_p", "linear_oos_r2")
        rec_w = next(
            r
            for r in rows_21
            if r["cn_asset"] == "sh"
            and r["us_asset"] == "spx"
            and r["target"] == "fwd5_incl"
            and r["kind"] == "main"
            and r["slice"] == sl
        )
        add_test(
            "21a_fwd5_incl_linear_brier_dm_vs_volmix",
            rec_w,
            "linear_brier_dm_vs_volmix_p",
            "linear_brier_skill_vs_volmix",
        )
        rec_x = next(
            r
            for r in rows_21
            if r["cn_asset"] == "sh"
            and r["us_asset"] == "spx"
            and r["target"] == "fwd5_excl"
            and r["kind"] == "main"
            and r["slice"] == sl
        )
        add_test("21a_fwd5_excl_linear_cw_vs_mean", rec_x, "linear_cw_vs_mean_p", "linear_oos_r2")
        rec17 = next(
            r
            for r in rows_17
            if r["cn_asset"] == "sh" and r["kind"] == "main" and r["slice"] == sl
        )
        add_test(
            "17c_fwd5_incl_or_brier_dm_vs_volmix",
            rec17,
            "or_event_plus_volmix_brier_dm_vs_volmix_p",
            "or_event_plus_volmix_brier_skill_vs_volmix",
        )

    pvals = [t["p"] if t["p"] is not None and not t["too_small"] else np.nan for t in family]
    qvals = r21.bh_qvalues(pvals)
    for t, q in zip(family, qvals):
        t["bh_q"] = None if not np.isfinite(q) else float(q)
    fam_df = pd.DataFrame(family)
    fam_df.to_csv(outdir / "bh_family.csv", index=False)

    # ---- highlights ----
    def pick(rows, **kw):
        hits = [r for r in rows if all(r.get(k) == v for k, v in kw.items())]
        return hits[0] if hits else {}

    def slim_21_on(r):
        return {
            "slice": r.get("slice"),
            "n": r.get("n"),
            "n_thresh": r.get("n_thresh"),
            "linear_oos_r2": r.get("linear_oos_r2"),
            "linear_cw_vs_mean_p": r.get("linear_cw_vs_mean_p"),
            "thresh_only_oos_r2": r.get("thresh_only_oos_r2"),
            "alarm_n": r.get("alarm_n"),
            "alarm_gap_down_share": r.get("alarm_gap_down_share"),
            "alarm_mean_simple": r.get("alarm_mean_simple"),
            "overnight_supported": r.get("overnight_supported"),
        }

    def slim_21_w(r):
        return {
            "slice": r.get("slice"),
            "n": r.get("n"),
            "linear_oos_r2": r.get("linear_oos_r2"),
            "linear_brier_skill_vs_hist": r.get("linear_brier_skill_vs_hist"),
            "linear_brier_dm_vs_hist_p": r.get("linear_brier_dm_vs_hist_p"),
            "vol_brier_skill_vs_hist": r.get("vol_brier_skill_vs_hist"),
            "linear_brier_skill_vs_volmix": r.get("linear_brier_skill_vs_volmix"),
            "linear_brier_dm_vs_volmix_p": r.get("linear_brier_dm_vs_volmix_p"),
            "week_translation_supported": r.get("week_translation_supported"),
        }

    def slim_17(r):
        return {
            "slice": r.get("slice"),
            "n": r.get("n"),
            "n_trigger_or": r.get("n_trigger_or"),
            "trigger_or_share_down": r.get("trigger_or_share_down"),
            "nontrigger_or_share_down": r.get("nontrigger_or_share_down"),
            "or_event_plus_volmix_brier_skill_vs_volmix": r.get(
                "or_event_plus_volmix_brier_skill_vs_volmix"
            ),
            "or_event_plus_volmix_brier_dm_vs_volmix_p": r.get(
                "or_event_plus_volmix_brier_dm_vs_volmix_p"
            ),
            "vol_brier_skill_vs_climate": r.get("vol_brier_skill_vs_climate"),
            "week_rule_supported": r.get("week_rule_supported"),
        }

    highlights = {
        "replication_checks": checks,
        "main_sample": {
            "clock": "complete_clock",
            "start": "2013-01-11",
            "end": "2026-11-09",
        },
        "sh_spx_on_complete_clock": [slim_21_on(pick(rows_21, cn_asset="sh", us_asset="spx", target="on", kind="main", slice=sl)) for sl in MAIN_SLICES],
        "sh_spx_fwd5_incl_complete_clock": [slim_21_w(pick(rows_21, cn_asset="sh", us_asset="spx", target="fwd5_incl", kind="main", slice=sl)) for sl in MAIN_SLICES],
        "sh_spx_fwd5_excl_complete_clock": [
            {
                "slice": sl,
                "n": pick(rows_21, cn_asset="sh", us_asset="spx", target="fwd5_excl", kind="main", slice=sl).get("n"),
                "linear_oos_r2": pick(rows_21, cn_asset="sh", us_asset="spx", target="fwd5_excl", kind="main", slice=sl).get("linear_oos_r2"),
                "linear_cw_vs_mean_p": pick(rows_21, cn_asset="sh", us_asset="spx", target="fwd5_excl", kind="main", slice=sl).get("linear_cw_vs_mean_p"),
                "placebo_linear_cw": pick(rows_21, cn_asset="sh", us_asset="spx", target="fwd5_excl", kind="main", slice=sl).get("placebo_linear_cw"),
            }
            for sl in MAIN_SLICES
        ],
        "sh_ndx_on_complete_clock": [slim_21_on(pick(rows_21, cn_asset="sh", us_asset="ndx", target="on", kind="main", slice=sl)) for sl in MAIN_SLICES],
        "hs300_spx_on_complete_clock": [slim_21_on(pick(rows_21, cn_asset="hs300", us_asset="spx", target="on", kind="main", slice=sl)) for sl in MAIN_SLICES],
        "sh_17c_fwd5_incl_complete_clock": [slim_17(pick(rows_17, cn_asset="sh", kind="main", slice=sl)) for sl in MAIN_SLICES],
        "bh_family_size": len(family),
        "bh_q_lt_010": [
            {k: t[k] for k in ("test", "slice", "n", "stat", "p", "bh_q")}
            for t in family
            if t.get("bh_q") is not None and t["bh_q"] < 0.10
        ],
    }
    (outdir / "highlights.json").write_text(json.dumps(highlights, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "artifact-sha256.json").write_text(
        json.dumps({"manifest": manifest, "replication_checks": checks}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (outdir / "input-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # human-readable headline
    def fmt_on(r):
        if not r or r.get("linear_oos_r2") is None:
            return f"{r.get('slice')}: n={r.get('n')} (too small or missing)"
        return (
            f"{r.get('slice')}: n={r.get('n')} R2={r.get('linear_oos_r2'):.4f} "
            f"CW_p={r.get('linear_cw_vs_mean_p'):.4g} alarm={r.get('alarm_n')} "
            f"gapdown={r.get('alarm_gap_down_share')} supported={r.get('overnight_supported')}"
        )

    def fmt_w(r):
        if not r or r.get("linear_brier_skill_vs_volmix") is None:
            return f"{r.get('slice')}: n={r.get('n')} (too small or missing)"
        return (
            f"{r.get('slice')}: n={r.get('n')} skill_vs_volmix={r.get('linear_brier_skill_vs_volmix'):.4%} "
            f"DM_p={r.get('linear_brier_dm_vs_volmix_p'):.4g} supported={r.get('week_translation_supported')}"
        )

    def fmt_17(r):
        if not r or r.get("or_event_plus_volmix_brier_skill_vs_volmix") is None:
            return f"{r.get('slice')}: n={r.get('n')} (too small or missing)"
        return (
            f"{r.get('slice')}: n={r.get('n')} trig={r.get('n_trigger_or')} "
            f"skill_vs_volmix={r.get('or_event_plus_volmix_brier_skill_vs_volmix'):.4%} "
            f"DM_p={r.get('or_event_plus_volmix_brier_dm_vs_volmix_p'):.4g} "
            f"supported={r.get('week_rule_supported')}"
        )

    lines = ["REPLICATION OK " + json.dumps(checks, ensure_ascii=False), "", "21a overnight sh-spx complete_clock:"]
    lines += [fmt_on(x) for x in highlights["sh_spx_on_complete_clock"]]
    lines += ["", "21a fwd5_incl vs vol-mix sh-spx complete_clock:"]
    lines += [fmt_w(x) for x in highlights["sh_spx_fwd5_incl_complete_clock"]]
    lines += ["", "17c or+volmix vs vol-mix sh complete_clock:"]
    lines += [fmt_17(x) for x in highlights["sh_17c_fwd5_incl_complete_clock"]]
    text = "\n".join(lines)
    (outdir / "highlights.txt").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
