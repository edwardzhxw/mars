#!/usr/bin/env python3
"""2026-12-02 IDR interval-score decomposition on frozen 2026-11-24 OOS predictions.

Evaluation only. Protocol was frozen before this script was first executed.
Does not change official methodology or predictions, and does not retune sigma-mix.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/workspace/ashare-forecast/research-progress")
HERE = ROOT / "2026-12-02-interval-score-idr"
PRED = ROOT / "2026-11-24-interval-round1/results/oos_predictions.csv.gz"
EXPECTED_SHA256 = "5b8de1862df24d4400ad58aec6e49b9a09d50b928272be38f5b0183f0b2ed6eb"
PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
RESULTS = HERE / "results"

PRIMARY_ASSET = "sh_index_daily_em"
ROBUST_ASSETS = ["hs300_daily_em", "csi500", "cyb"]
ALL_ASSETS = [PRIMARY_ASSET] + ROBUST_ASSETS
ASSET_NAMES = {
    "sh_index_daily_em": "上证综指",
    "hs300_daily_em": "沪深300",
    "csi500": "中证500",
    "cyb": "创业板",
}
ALPHA = 0.2
QS_LEVEL = 1.0 - ALPHA  # 0.8, for |ret| matching an 80% central interval under symmetry
EPS = 1e-12


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def interval_score(width: np.ndarray, abs_ret: np.ndarray, alpha: float = ALPHA) -> np.ndarray:
    w = np.asarray(width, dtype=float)
    a = np.asarray(abs_ret, dtype=float)
    return 2.0 * w + (2.0 / alpha) * np.maximum(a - w, 0.0)


def pinball(pred: np.ndarray, y: np.ndarray, level: float) -> np.ndarray:
    pred = np.asarray(pred, dtype=float)
    y = np.asarray(y, dtype=float)
    return (np.less_equal(y, pred).astype(float) - level) * (pred - y)


def lower_empirical_quantile(values: np.ndarray, q: float) -> float:
    v = np.sort(np.asarray(values, dtype=float))
    n = len(v)
    if n == 0:
        raise ValueError("empty sample")
    k = int(math.ceil(n * q))
    k = min(max(k, 1), n)
    return float(v[k - 1])


def average_ranks(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    ranks = np.empty(len(x), dtype=float)
    i = 0
    while i < len(x):
        j = i + 1
        while j < len(x) and x[order[j]] == x[order[i]]:
            j += 1
        # 1-based average rank
        avg = 0.5 * (i + 1 + j)
        ranks[order[i:j]] = avg
        i = j
    return ranks


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra = average_ranks(a)
    rb = average_ranks(b)
    ra -= ra.mean()
    rb -= rb.mean()
    den = math.sqrt(float(ra @ ra) * float(rb @ rb))
    if den == 0.0:
        return float("nan")
    return float((ra @ rb) / den)


def pava_weighted(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Increasing weighted PAVA. values and weights are already in covariate order."""
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    n = len(v)
    if n == 0:
        return v
    sums = []
    wts = []
    left = []
    right = []
    for i in range(n):
        sums.append(v[i] * w[i])
        wts.append(w[i])
        left.append(i)
        right.append(i)
        while len(sums) >= 2 and sums[-2] / wts[-2] > sums[-1] / wts[-1] + 1e-15:
            s = sums.pop()
            wt = wts.pop()
            left.pop()
            r = right.pop()
            sums[-1] += s
            wts[-1] += wt
            right[-1] = r
    out = np.empty(n, dtype=float)
    for s, wt, a, b in zip(sums, wts, left, right):
        out[a : b + 1] = s / wt
    return out


def idr_cdfs(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Univariate IDR CDFs.

    Returns (unique_x, unique_y_sorted, cdf) with cdf shape (n_unique_x, n_unique_y),
    where cdf[i, j] = F(unique_y[j] | unique_x[i]).
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ux, inv, counts = np.unique(x, return_inverse=True, return_counts=True)
    uy = np.unique(y)
    n_x = len(ux)
    n_y = len(uy)
    # For each unique x, empirical mass at each unique y
    mass = np.zeros((n_x, n_y), dtype=float)
    y_index = {val: j for j, val in enumerate(uy)}
    for xi, yi in zip(inv, y):
        mass[xi, y_index[yi]] += 1.0
    # empirical CDF at each unique x before pooling
    raw_cdf = np.cumsum(mass, axis=1) / counts[:, None]
    # Stochastic order: larger x => larger Y => F(y|x) is decreasing in x.
    # Increasing PAVA on the reversed unique-x sequence yields an antitonic CDF.
    cdf = np.empty_like(raw_cdf)
    wts = counts.astype(float)
    for j in range(n_y):
        cdf[:, j] = pava_weighted(raw_cdf[::-1, j], wts[::-1])[::-1]
    # numerical guard: CDF must be nondecreasing in y
    cdf = np.maximum.accumulate(cdf, axis=1)
    cdf[:, -1] = 1.0
    return ux, uy, np.clip(cdf, 0.0, 1.0)


def idr_lower_quantiles(x: np.ndarray, y: np.ndarray, q: float) -> np.ndarray:
    ux, uy, cdf = idr_cdfs(x, y)
    # first index where cdf >= q, along y
    ge = cdf >= q - 1e-15
    # if a row is all False (should not happen), fall back to last
    idx = np.where(ge.any(axis=1), ge.argmax(axis=1), len(uy) - 1)
    q_at_unique = uy[idx]
    # map back
    loc = np.searchsorted(ux, x)
    # searchsorted is correct because every x is in ux
    return q_at_unique[loc]


def coverage_closed_open(width: np.ndarray, abs_ret: np.ndarray) -> tuple[float, float]:
    w = np.asarray(width, dtype=float)
    a = np.asarray(abs_ret, dtype=float)
    closed = float(np.mean(a <= w + 1e-15))
    open_ = float(np.mean(a < w - 1e-15))
    return closed, open_


def comparable_product_order(widths: np.ndarray) -> dict:
    """Product order on [-w, w]: distinct widths are nested, hence incomparable.

    Ties (equal widths) are comparable. Returns pair counts and the theoretical
    implication without fitting a degenerate poset IDR.
    """
    w = np.asarray(widths, dtype=float)
    n = len(w)
    if n < 2:
        return {
            "n": n,
            "n_unique_widths": int(len(np.unique(w))),
            "n_pairs": 0,
            "n_comparable_pairs": 0,
            "comparable_pair_rate": float("nan"),
            "degenerate": True,
        }
    # comparable iff w_i == w_j, because L=-w, U=w.
    # Count ties via unique values.
    _, counts = np.unique(w, return_counts=True)
    # number of unordered pairs with equal width
    n_comp = int(np.sum(counts * (counts - 1) // 2))
    n_pairs = n * (n - 1) // 2
    n_unique = int(len(counts))
    return {
        "n": n,
        "n_unique_widths": n_unique,
        "n_pairs": n_pairs,
        "n_comparable_pairs": n_comp,
        "comparable_pair_rate": n_comp / n_pairs,
        "degenerate": n_unique >= n - 1 or (n_comp / n_pairs) < 0.01,
    }


def period_mask(dates: pd.Series, label: str) -> np.ndarray:
    d = pd.to_datetime(dates)
    if label == "full":
        return np.ones(len(d), dtype=bool)
    if label == "2013-2019":
        return (d >= "2013-01-01") & (d <= "2019-12-31")
    if label == "2020-2026":
        return (d >= "2020-01-01") & (d <= "2026-12-31")
    raise ValueError(label)


def scale_decomposition(w: np.ndarray, ret: np.ndarray) -> dict:
    abs_ret = np.abs(ret)
    n = len(ret)
    orig_is = interval_score(w, abs_ret)
    orig_qs = pinball(w, abs_ret, QS_LEVEL)
    w_hat = idr_lower_quantiles(w, abs_ret, QS_LEVEL)
    rec_is = interval_score(w_hat, abs_ret)
    rec_qs = pinball(w_hat, abs_ret, QS_LEVEL)
    w_clim = lower_empirical_quantile(abs_ret, QS_LEVEL)
    clim_is = interval_score(np.full(n, w_clim), abs_ret)
    clim_qs = pinball(np.full(n, w_clim), abs_ret, QS_LEVEL)
    mean_is = float(orig_is.mean())
    unc = float(clim_is.mean())
    is_rec = float(rec_is.mean())
    dsc = unc - is_rec
    mcb = mean_is - is_rec
    identity_err = abs((unc - dsc + mcb) - mean_is)
    q10 = lower_empirical_quantile(ret, 0.10)
    q90 = lower_empirical_quantile(ret, 0.90)
    orig_closed, orig_open = coverage_closed_open(w, abs_ret)
    rec_closed, rec_open = coverage_closed_open(w_hat, abs_ret)
    clim_closed, clim_open = coverage_closed_open(np.full(n, w_clim), abs_ret)
    return {
        "n": n,
        "below_n500_guideline": bool(n < 500),
        "mean_is": mean_is,
        "unc": unc,
        "dsc": dsc,
        "mcb": mcb,
        "identity_error": identity_err,
        "mean_is_recalibrated": is_rec,
        "mean_width": float(np.mean(w)),
        "mean_width_recalibrated": float(np.mean(w_hat)),
        "climatology_width": w_clim,
        "mean_qs80": float(orig_qs.mean()),
        "mean_qs80_recalibrated": float(rec_qs.mean()),
        "mean_qs80_climatology": float(clim_qs.mean()),
        "qs80_dsc": float(clim_qs.mean() - rec_qs.mean()),
        "qs80_mcb": float(orig_qs.mean() - rec_qs.mean()),
        "coverage_closed": orig_closed,
        "coverage_open": orig_open,
        "recal_coverage_closed": rec_closed,
        "recal_coverage_open": rec_open,
        "clim_coverage_closed": clim_closed,
        "clim_coverage_open": clim_open,
        "spearman_w_absret": spearman(w, abs_ret),
        "q10_signed": q10,
        "q90_signed": q90,
        "symmetry_gap": (-q10) - q90,
        "mcb_negative": bool(mcb < -1e-12),
        "qs80_mcb_negative": bool((orig_qs.mean() - rec_qs.mean()) < -1e-12),
    }


def location_decomposition(w: np.ndarray, ret: np.ndarray) -> dict:
    """IDR of signed ret on w; recalibrated interval is [q0.1, q0.9] of that law."""
    n = len(ret)
    q_low = idr_lower_quantiles(w, ret, 0.10)
    q_high = idr_lower_quantiles(w, ret, 0.90)
    # If the FOSD constraint flattens the fit, quantiles collapse to constants.
    clim_lo = lower_empirical_quantile(ret, 0.10)
    clim_hi = lower_empirical_quantile(ret, 0.90)
    def winkler(lo, hi, y):
        lo = np.asarray(lo, dtype=float)
        hi = np.asarray(hi, dtype=float)
        y = np.asarray(y, dtype=float)
        length = np.abs(hi - lo)
        pen = np.zeros(n, dtype=float)
        below = y < lo
        above = y > hi
        pen[below] = (2.0 / ALPHA) * (lo[below] - y[below])
        pen[above] = (2.0 / ALPHA) * (y[above] - hi[above])
        return length + pen

    orig_lo = -w
    orig_hi = w
    mean_is = float(np.mean(winkler(orig_lo, orig_hi, ret)))
    unc = float(np.mean(winkler(np.full(n, clim_lo), np.full(n, clim_hi), ret)))
    rec = float(np.mean(winkler(q_low, q_high, ret)))
    dsc = unc - rec
    mcb = mean_is - rec
    return {
        "n": n,
        "mean_is": mean_is,
        "unc": unc,
        "dsc": dsc,
        "mcb": mcb,
        "identity_error": abs((unc - dsc + mcb) - mean_is),
        "mean_recal_lower": float(np.mean(q_low)),
        "mean_recal_upper": float(np.mean(q_high)),
        "sd_recal_lower": float(np.std(q_low, ddof=0)),
        "sd_recal_upper": float(np.std(q_high, ddof=0)),
        "clim_lower": clim_lo,
        "clim_upper": clim_hi,
        "unique_recal_lowers": int(len(np.unique(np.round(q_low, 12)))),
        "unique_recal_uppers": int(len(np.unique(np.round(q_high, 12)))),
    }


def self_checks() -> list[str]:
    """Abort the run if the implementation fails elementary identities."""
    failures = []
    rng = np.random.default_rng(20261202)
    y = rng.normal(0.0, 1.0, size=800)
    # 1) climatology: constant width equal to empirical 0.8-quantile of |Y|
    w_clim = lower_empirical_quantile(np.abs(y), 0.8)
    d = scale_decomposition(np.full(len(y), w_clim), y)
    if abs(d["dsc"]) > 1e-12:
        failures.append(f"climatology DSC should be 0, got {d['dsc']}")
    if abs(d["mcb"]) > 1e-12:
        failures.append(f"climatology MCB should be 0, got {d['mcb']}")
    if d["identity_error"] > 1e-12:
        failures.append(f"climatology identity error {d['identity_error']}")
    # 2) monotone scale: larger w should not produce negative QS MCB vs a constant
    # after IDR (QS optimality). Construct w ranked with |y| plus noise.
    absy = np.abs(y)
    w = 0.5 * absy + 0.2 + rng.random(len(y)) * 0.05
    d2 = scale_decomposition(w, y)
    if d2["identity_error"] > 1e-12:
        failures.append(f"noisy-scale identity error {d2['identity_error']}")
    if d2["qs80_mcb"] < -1e-10:
        failures.append(f"QS MCB should be >=0 under width order, got {d2['qs80_mcb']}")
    if d2["dsc"] < -1e-10:
        failures.append(f"scale DSC should be >=0, got {d2['dsc']}")
    # 3) product-order: symmetric unique widths are an antichain
    w_u = np.linspace(0.01, 0.2, 50)
    info = comparable_product_order(w_u)
    if info["n_comparable_pairs"] != 0 or not info["degenerate"]:
        failures.append(f"unique symmetric widths should be incomparable, got {info}")
    # ties only
    w_t = np.array([0.1, 0.1, 0.2, 0.2, 0.2])
    info_t = comparable_product_order(w_t)
    if info_t["n_comparable_pairs"] != (1 + 3):  # C(2,2)=1 wait C(2,2)=1? C(2,2)=1 is wrong; C(2,2)=1 no C(n,2)=n(n-1)/2, C(2,2)=1? C(2,2)=1 is combinations with n=2,k=2 = 1. Yes 1 + 3 = 4
        failures.append(f"tie pairs expected 4, got {info_t}")
    # 4) PAVA sanity: decreasing input becomes constant
    fit = pava_weighted(np.array([3.0, 2.0, 1.0]), np.ones(3))
    if np.max(np.abs(fit - 2.0)) > 1e-12:
        failures.append(f"PAVA failed on decreasing input: {fit}")
    # 5) IDR two-group stochastic order
    x = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 1.0])
    yy = np.array([1.0, 2.0, 3.0, 2.0, 3.0, 4.0])
    q_med = idr_lower_quantiles(x, yy, 0.5)
    if q_med[0] > q_med[-1] + 1e-15:
        failures.append(f"IDR median should be nondecreasing, got {q_med}")
    return failures


def attach_meta(row: dict, asset: str, h: int, scale: str, sample: str, kind: str) -> dict:
    out = {
        "asset": asset,
        "name": ASSET_NAMES[asset],
        "h": h,
        "scale": scale,
        "sample": sample,
        "kind": kind,
        "primary": bool(asset == PRIMARY_ASSET and h == 5 and sample == "full" and kind in {"product_order", "scale_idr"}),
    }
    out.update(row)
    return out


def main() -> None:
    failures = self_checks()
    if failures:
        raise SystemExit("self-checks failed:\n- " + "\n- ".join(failures))

    digest = sha256_file(PRED)
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"frozen predictions sha256 mismatch: {digest}")

    df = pd.read_csv(PRED, compression="gzip")
    if len(df) != 15737:
        raise SystemExit(f"unexpected row count {len(df)}")

    product_rows = []
    scale_rows = []
    location_rows = []

    samples = ["full", "2013-2019", "2020-2026", "bin:low", "bin:mid", "bin:high"]
    for asset in ALL_ASSETS:
        for h in (5, 20):
            for scale, wcol in (("base", "w_end_base"), ("mix", "w_end_mix")):
                sub = df[(df["asset"] == asset) & (df["h"] == h)].copy()
                sub = sub.sort_values(["date", "origin_pos"]).reset_index(drop=True)
                if sub.empty:
                    continue
                for sample in samples:
                    if sample.startswith("bin:"):
                        lab = sample.split(":", 1)[1]
                        mask = (sub["bin"] == lab).to_numpy()
                    else:
                        mask = period_mask(sub["date"], sample)
                    part = sub.loc[mask]
                    if len(part) < 20:
                        continue
                    w = part[wcol].to_numpy(dtype=float)
                    ret = part["ret"].to_numpy(dtype=float)
                    # product-order diagnostic: only full / primary-style cuts, but cheap so all cuts
                    po = comparable_product_order(w)
                    product_rows.append(attach_meta(po, asset, h, scale, sample, "product_order"))
                    sc = scale_decomposition(w, ret)
                    if sc["identity_error"] > 1e-10:
                        raise SystemExit(f"identity failed {asset} h={h} {scale} {sample}: {sc['identity_error']}")
                    scale_rows.append(attach_meta(sc, asset, h, scale, sample, "scale_idr"))
                    # location check: full sample and subperiods only (not bins)
                    if not sample.startswith("bin:"):
                        loc = location_decomposition(w, ret)
                        if loc["identity_error"] > 1e-10:
                            raise SystemExit(f"location identity failed {asset} h={h} {scale} {sample}")
                        location_rows.append(attach_meta(loc, asset, h, scale, sample, "location_idr"))

    RESULTS.mkdir(parents=True, exist_ok=True)
    prod_df = pd.DataFrame(product_rows)
    scale_df = pd.DataFrame(scale_rows)
    loc_df = pd.DataFrame(location_rows)
    prod_df.to_csv(RESULTS / "product_order_comparability.csv", index=False)
    scale_df.to_csv(RESULTS / "scale_idr_decomposition.csv", index=False)
    loc_df.to_csv(RESULTS / "location_idr_decomposition.csv", index=False)

    def pick(asset, h, scale, sample):
        m = (
            (scale_df["asset"] == asset)
            & (scale_df["h"] == h)
            & (scale_df["scale"] == scale)
            & (scale_df["sample"] == sample)
        )
        rows = scale_df.loc[m]
        if len(rows) != 1:
            raise SystemExit(f"expected one scale row for {asset,h,scale,sample}, got {len(rows)}")
        return rows.iloc[0].to_dict()

    def pick_po(asset, h, scale, sample):
        m = (
            (prod_df["asset"] == asset)
            & (prod_df["h"] == h)
            & (prod_df["scale"] == scale)
            & (prod_df["sample"] == sample)
        )
        return prod_df.loc[m].iloc[0].to_dict()

    def pick_loc(asset, h, scale, sample):
        m = (
            (loc_df["asset"] == asset)
            & (loc_df["h"] == h)
            & (loc_df["scale"] == scale)
            & (loc_df["sample"] == sample)
        )
        return loc_df.loc[m].iloc[0].to_dict()

    primary = {
        "base": pick(PRIMARY_ASSET, 5, "base", "full"),
        "mix": pick(PRIMARY_ASSET, 5, "mix", "full"),
        "product_order_base": pick_po(PRIMARY_ASSET, 5, "base", "full"),
        "product_order_mix": pick_po(PRIMARY_ASSET, 5, "mix", "full"),
        "location_base": pick_loc(PRIMARY_ASSET, 5, "base", "full"),
        "location_mix": pick_loc(PRIMARY_ASSET, 5, "mix", "full"),
    }

    highlights = {
        "cutoff": "2026-11-09",
        "source_predictions_sha256": digest,
        "self_checks": "passed",
        "primary_asset": PRIMARY_ASSET,
        "primary_h": 5,
        "primary": primary,
        "note": "See protocol.json for decision rule. Product-order degeneracy is an applicability result. Scale IDR is a pre-registered diagnostic and cannot pass C-2026-11-14-a.",
    }
    (RESULTS / "highlights.json").write_text(
        json.dumps(highlights, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )

    meta = {
        "created_at_shanghai": PROTOCOL["created_at_shanghai"],
        "cutoff": "2026-11-09",
        "n_prediction_rows": int(len(df)),
        "source_predictions": str(PRED),
        "source_predictions_sha256": digest,
        "protocol_sha256": sha256_file(HERE / "protocol.json"),
        "self_checks": "passed",
        "python": "3",
        "packages": {"numpy": np.__version__, "pandas": pd.__version__},
        "n_scale_rows": int(len(scale_df)),
        "n_product_rows": int(len(prod_df)),
        "n_location_rows": int(len(loc_df)),
    }
    (RESULTS / "run-metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # brief stdout for the operator
    pb = primary["base"]
    pm = primary["mix"]
    po = primary["product_order_base"]
    print("SELF-CHECKS PASSED")
    print(
        f"product-order SH h=5 base: n={po['n']} unique_w={po['n_unique_widths']} "
        f"comparable={po['n_comparable_pairs']}/{po['n_pairs']} rate={po['comparable_pair_rate']:.6g} degenerate={po['degenerate']}"
    )
    for lab, row in ("sigma20", pb), ("sigmamix", pm):
        print(
            f"scale-IDR SH h=5 {lab}: n={row['n']} IS={row['mean_is']:.6g} UNC={row['unc']:.6g} "
            f"DSC={row['dsc']:.6g} MCB={row['mcb']:.6g} QS_MCB={row['qs80_mcb']:.6g} "
            f"spearman={row['spearman_w_absret']:.4f} cov={row['coverage_closed']:.4f} "
            f"symgap={row['symmetry_gap']:.6g}"
        )


if __name__ == "__main__":
    main()
