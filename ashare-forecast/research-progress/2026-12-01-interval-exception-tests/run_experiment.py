#!/usr/bin/env python3
"""C-2026-11-17-a Kupiec/Christoffersen tests on frozen first-round OOS.

Reads only the 2026-11-24 frozen predictions. Writes only under this directory.
Does not modify the first-round folder, formal methodology, or sigma-mix weights.
Protocol was frozen before this script was executed.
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
OUT = HERE / "results"
PRIMARY = CFG["primary_asset"]
ROBUST = CFG["robustness_assets"]
INDEX_ASSETS = [PRIMARY, *ROBUST]
P_LOWER = 0.10
P_TWOSIDED = 0.20
ALPHA_L = 0.10
ALPHA_U = 0.10
CRIT_CHI2_1_05 = 3.841458820694124  # exact enough; tests use p-values


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def period(date: str) -> str:
    return "2013-2019" if date < "2020-01-01" else "2020-2026"


def chi2_sf(x: float, df: int) -> float:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return math.nan
    if x <= 0:
        return 1.0
    if df == 1:
        return math.erfc(math.sqrt(x / 2.0))
    if df % 2 != 0:
        raise ValueError(f"chi2_sf only implemented for df=1 and even df, got {df}")
    # df=2k: survival is Poisson(k-1; lambda=x/2) cdf
    k = df // 2
    lam = x / 2.0
    term = math.exp(-lam)
    s = term
    for i in range(1, k):
        term *= lam / i
        s += term
    return float(min(1.0, max(0.0, s)))


def _log_pow(p: float, n: int) -> float:
    if n == 0:
        return 0.0
    if p <= 0.0:
        return 0.0 if n == 0 else (-math.inf if n > 0 else 0.0)
    if p >= 1.0:
        return 0.0 if n == 0 else (-math.inf if n > 0 else 0.0)
    return n * math.log(p)


def lr_uc_exceptions(hits: np.ndarray, p: float) -> dict:
    """Kupiec POF / Christoffersen UC on exception indicators, exception prob p."""
    n = int(len(hits))
    n1 = int(np.sum(hits))
    n0 = n - n1
    if n == 0:
        return {"n": 0, "n_exc": 0, "rate": math.nan, "lr_uc": math.nan, "p_uc": math.nan}
    pi = n1 / n
    # L0 = (1-p)^n0 * p^n1 ; L1 = (1-pi)^n0 * pi^n1  with 0**0 = 1
    ll0 = _log_pow(1.0 - p, n0) + _log_pow(p, n1)
    ll1 = _log_pow(1.0 - pi, n0) + _log_pow(pi, n1)
    if not math.isfinite(ll0) or not math.isfinite(ll1):
        lr = math.nan
    else:
        lr = max(0.0, -2.0 * (ll0 - ll1))
    return {
        "n": n,
        "n_exc": n1,
        "rate": float(pi),
        "lr_uc": lr,
        "p_uc": chi2_sf(lr, 1) if math.isfinite(lr) else math.nan,
    }


def transition_counts_binary(hits: np.ndarray) -> dict:
    if len(hits) < 2:
        return {"n00": 0, "n01": 0, "n10": 0, "n11": 0, "n_trans": 0}
    a = hits[:-1].astype(int)
    b = hits[1:].astype(int)
    n00 = int(np.sum((a == 0) & (b == 0)))
    n01 = int(np.sum((a == 0) & (b == 1)))
    n10 = int(np.sum((a == 1) & (b == 0)))
    n11 = int(np.sum((a == 1) & (b == 1)))
    return {"n00": n00, "n01": n01, "n10": n10, "n11": n11, "n_trans": n00 + n01 + n10 + n11}


def lr_ind_cc_binary(hits: np.ndarray, p: float) -> dict:
    """Christoffersen independence and CC, conditioning on first observation.

    hits are exception indicators (1=exception). Null exception prob is p.
    Equivalent to Christoffersen inside-indicator 1-hits with coverage 1-p.
    Identity LR_cc = LR_uc(t=2..T) + LR_ind holds when all are defined.
    """
    tr = transition_counts_binary(hits)
    n00, n01, n10, n11 = tr["n00"], tr["n01"], tr["n10"], tr["n11"]
    n_row0 = n00 + n01
    n_row1 = n10 + n11
    n_trans = tr["n_trans"]
    out = {**tr, "lr_ind": math.nan, "p_ind": math.nan, "lr_cc": math.nan, "p_cc": math.nan,
           "lr_uc_trans": math.nan, "p_uc_trans": math.nan, "identity_ok": False,
           "pi01": math.nan, "pi11": math.nan, "pi": math.nan, "unidentified": False}
    if n_trans == 0:
        return out
    # UC on the t=2..T outcomes (the 'to' observations)
    to = hits[1:].astype(int)
    uc_t = lr_uc_exceptions(to, p)
    out["lr_uc_trans"] = uc_t["lr_uc"]
    out["p_uc_trans"] = uc_t["p_uc"]
    out["n_exc_trans"] = uc_t["n_exc"]
    out["rate_trans"] = uc_t["rate"]
    if n_row0 == 0 or n_row1 == 0:
        out["unidentified"] = True
        return out
    pi01 = n01 / n_row0
    pi11 = n11 / n_row1
    pi = (n01 + n11) / n_trans
    out["pi01"] = float(pi01)
    out["pi11"] = float(pi11)
    out["pi"] = float(pi)
    # L_iid = (1-pi)^{n00+n10} pi^{n01+n11}
    # L_markov = (1-pi01)^{n00} pi01^{n01} (1-pi11)^{n10} pi11^{n11}
    ll_iid = _log_pow(1.0 - pi, n00 + n10) + _log_pow(pi, n01 + n11)
    ll_mk = (_log_pow(1.0 - pi01, n00) + _log_pow(pi01, n01)
             + _log_pow(1.0 - pi11, n10) + _log_pow(pi11, n11))
    lr_ind = max(0.0, -2.0 * (ll_iid - ll_mk)) if math.isfinite(ll_iid) and math.isfinite(ll_mk) else math.nan
    # CC: L0 uses exception prob p, independent: (1-p)^{n00+n10} p^{n01+n11}
    ll0 = _log_pow(1.0 - p, n00 + n10) + _log_pow(p, n01 + n11)
    lr_cc = max(0.0, -2.0 * (ll0 - ll_mk)) if math.isfinite(ll0) and math.isfinite(ll_mk) else math.nan
    out["lr_ind"] = lr_ind
    out["p_ind"] = chi2_sf(lr_ind, 1) if math.isfinite(lr_ind) else math.nan
    out["lr_cc"] = lr_cc
    out["p_cc"] = chi2_sf(lr_cc, 2) if math.isfinite(lr_cc) else math.nan
    if math.isfinite(lr_ind) and math.isfinite(lr_cc) and math.isfinite(uc_t["lr_uc"]):
        out["identity_ok"] = abs(lr_cc - (uc_t["lr_uc"] + lr_ind)) < 1e-8
        out["identity_gap"] = float(lr_cc - (uc_t["lr_uc"] + lr_ind))
    return out


def lr_three_state(states: np.ndarray) -> dict:
    """Christoffersen 1998 §4.2 three-state test, alpha_L=alpha_U=0.10.

    states in {0=L, 1=I, 2=U}. Condition on first observation.
    """
    p = np.array([ALPHA_L, 1.0 - ALPHA_L - ALPHA_U, ALPHA_U], dtype=float)
    labels = ["L", "I", "U"]
    out = {"n": int(len(states)), "n_trans": 0, "unidentified": False,
           "lr_uc": math.nan, "p_uc": math.nan, "df_uc": 2,
           "lr_ind": math.nan, "p_ind": math.nan, "df_ind": 4,
           "lr_cc": math.nan, "p_cc": math.nan, "df_cc": 6,
           "identity_ok": False}
    counts = [(states == i).sum() for i in range(3)]
    for i, lab in enumerate(labels):
        out[f"n_{lab}"] = int(counts[i])
        out[f"rate_{lab}"] = float(counts[i] / len(states)) if len(states) else math.nan
    if len(states) < 2:
        return out
    a = states[:-1].astype(int)
    b = states[1:].astype(int)
    N = np.zeros((3, 3), dtype=int)
    for i in range(3):
        for j in range(3):
            N[i, j] = int(np.sum((a == i) & (b == j)))
            out[f"n_{labels[i]}{labels[j]}"] = int(N[i, j])
    out["n_trans"] = int(N.sum())
    row = N.sum(axis=1)
    # Independence alternative: common row = empirical frequencies of 'to' states
    col = N.sum(axis=0)
    n_trans = int(N.sum())
    if n_trans == 0 or np.any(row == 0):
        out["unidentified"] = bool(np.any(row == 0))
        return out
    pi1 = col / n_trans  # independence, incorrect coverage
    Pi = np.zeros((3, 3), dtype=float)
    for i in range(3):
        Pi[i, :] = N[i, :] / row[i]
    def ll_mat(P):
        s = 0.0
        for i in range(3):
            for j in range(3):
                s += _log_pow(float(P[i, j]), int(N[i, j]))
        return s
    P0 = np.vstack([p, p, p])
    P1 = np.vstack([pi1, pi1, pi1])
    ll0 = ll_mat(P0)
    ll1 = ll_mat(P1)
    llf = ll_mat(Pi)
    lr_uc = max(0.0, -2.0 * (ll0 - ll1)) if math.isfinite(ll0) and math.isfinite(ll1) else math.nan
    lr_ind = max(0.0, -2.0 * (ll1 - llf)) if math.isfinite(ll1) and math.isfinite(llf) else math.nan
    lr_cc = max(0.0, -2.0 * (ll0 - llf)) if math.isfinite(ll0) and math.isfinite(llf) else math.nan
    out["lr_uc"] = lr_uc
    out["p_uc"] = chi2_sf(lr_uc, 2) if math.isfinite(lr_uc) else math.nan
    out["lr_ind"] = lr_ind
    out["p_ind"] = chi2_sf(lr_ind, 4) if math.isfinite(lr_ind) else math.nan
    out["lr_cc"] = lr_cc
    out["p_cc"] = chi2_sf(lr_cc, 6) if math.isfinite(lr_cc) else math.nan
    if math.isfinite(lr_uc) and math.isfinite(lr_ind) and math.isfinite(lr_cc):
        out["identity_ok"] = abs(lr_cc - (lr_uc + lr_ind)) < 1e-8
        out["identity_gap"] = float(lr_cc - (lr_uc + lr_ind))
    for j, lab in enumerate(labels):
        out[f"pi_{lab}"] = float(pi1[j])
    return out


def bh_qvalues(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: (math.inf if not math.isfinite(pvals[i]) else pvals[i], i))
    q = [math.nan] * m
    prev = 1.0
    # step-up, from largest p
    for rank, i in list(enumerate(order, start=1))[::-1]:
        p = pvals[i]
        if not math.isfinite(p):
            q[i] = math.nan
            continue
        val = min(prev, p * m / rank)
        q[i] = val
        prev = val
    return q


def attach_flags(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["period"] = d["date"].map(period)
    d["end_lo_base"] = (d["ret"] < -d["w_end_base"]).astype(int)
    d["end_hi_base"] = (d["ret"] > d["w_end_base"]).astype(int)
    d["end_lo_mix"] = (d["ret"] < -d["w_end_mix"]).astype(int)
    d["end_hi_mix"] = (d["ret"] > d["w_end_mix"]).astype(int)
    d["end_out_base"] = ((d["end_lo_base"] == 1) | (d["end_hi_base"] == 1)).astype(int)
    d["end_out_mix"] = ((d["end_lo_mix"] == 1) | (d["end_hi_mix"] == 1)).astype(int)
    # three-state: 0=L, 1=I, 2=U; if both (shouldn't happen with strict inequalities) prefer L
    for sc in ("base", "mix"):
        s = np.ones(len(d), dtype=int)
        s[d[f"end_hi_{sc}"] == 1] = 2
        s[d[f"end_lo_{sc}"] == 1] = 0
        d[f"end_state_{sc}"] = s
    d["path_lo_base"] = (d["dn"] > d["w_path_base"]).astype(int)
    d["path_lo_mix"] = (d["dn"] > d["w_path_mix"]).astype(int)
    d["path_hi_base"] = (d["up"] > d["w_path_base"]).astype(int)
    d["path_hi_mix"] = (d["up"] > d["w_path_mix"]).astype(int)
    return d


def power_uc(n: int, p0: float, palts: list[float], n_draw: int, seed: int, alpha: float = 0.05) -> list[dict]:
    rng = np.random.default_rng(seed)
    rows = []
    # size
    hits0 = rng.binomial(1, p0, size=(n_draw, n))
    rej0 = 0
    for i in range(n_draw):
        r = lr_uc_exceptions(hits0[i], p0)
        if math.isfinite(r["p_uc"]) and r["p_uc"] <= alpha:
            rej0 += 1
    rows.append({"n": n, "p0": p0, "p_alt": p0, "kind": "size", "n_draw": n_draw, "reject_rate": rej0 / n_draw, "seed": seed})
    for pa in palts:
        hits = rng.binomial(1, pa, size=(n_draw, n))
        rej = 0
        for i in range(n_draw):
            r = lr_uc_exceptions(hits[i], p0)
            if math.isfinite(r["p_uc"]) and r["p_uc"] <= alpha:
                rej += 1
        rows.append({"n": n, "p0": p0, "p_alt": pa, "kind": "power", "n_draw": n_draw, "reject_rate": rej / n_draw, "seed": seed})
    return rows


def pack_binary(asset, h, scale, typ, group, phase, hits, p) -> dict:
    uc_all = lr_uc_exceptions(hits, p)
    ic = lr_ind_cc_binary(hits, p)
    row = {
        "asset": asset, "h": int(h), "scale": scale, "type": typ, "group": group,
        "phase": phase, "p_star": p,
        **{f"uc_{k}": uc_all[k] for k in ("n", "n_exc", "rate", "lr_uc", "p_uc")},
        **{f"ind_{k}": ic[k] for k in (
            "n00", "n01", "n10", "n11", "n_trans", "pi01", "pi11", "pi",
            "lr_ind", "p_ind", "lr_cc", "p_cc", "lr_uc_trans", "p_uc_trans",
            "unidentified", "identity_ok"
        )},
    }
    if "identity_gap" in ic:
        row["ind_identity_gap"] = ic["identity_gap"]
    if "n_exc_trans" in ic:
        row["ind_n_exc_trans"] = ic["n_exc_trans"]
        row["ind_rate_trans"] = ic["rate_trans"]
    return row


def main() -> None:
    OUT.mkdir(exist_ok=True)
    src_hash = sha256_file(SRC)
    if src_hash != CFG["source_predictions_sha256"]:
        raise SystemExit(f"frozen predictions hash mismatch: {src_hash}")
    raw = pd.read_csv(SRC)
    o = attach_flags(raw)
    # verify 11-30 SH h=5 lower counts
    sh5 = o[(o.asset == PRIMARY) & (o.h == 5)]
    n_lo_b = int(sh5["end_lo_base"].sum())
    n_lo_m = int(sh5["end_lo_mix"].sum())
    if len(sh5) != 671 or n_lo_b != 64 or n_lo_m != 68:
        raise SystemExit(f"recount mismatch SH h=5: n={len(sh5)} lo_base={n_lo_b} lo_mix={n_lo_m}")

    binary_rows = []
    three_rows = []
    path_rows = []

    def add_binary_block(g, asset, h, group, phase):
        for scale, lo, outc, state in [
            ("base", g["end_lo_base"].to_numpy(), g["end_out_base"].to_numpy(), g["end_state_base"].to_numpy()),
            ("mix", g["end_lo_mix"].to_numpy(), g["end_out_mix"].to_numpy(), g["end_state_mix"].to_numpy()),
        ]:
            binary_rows.append(pack_binary(asset, h, scale, "end80_lower_binary", group, phase, lo, P_LOWER))
            binary_rows.append(pack_binary(asset, h, scale, "end80_twosided_binary", group, phase, outc, P_TWOSIDED))
            ts = lr_three_state(state)
            three_rows.append({"asset": asset, "h": int(h), "scale": scale, "group": group, "phase": phase, **ts})

    for asset in INDEX_ASSETS:
        for h in (5, 20):
            g0 = o[(o.asset == asset) & (o.h == h)].sort_values(["origin_pos", "date"]).reset_index(drop=True)
            if g0.empty:
                continue
            # path descriptive rates only
            for scale in ("base", "mix"):
                path_rows.append({
                    "asset": asset, "h": int(h), "scale": scale, "group": "all",
                    "n": int(len(g0)),
                    "path_lo_rate": float(g0[f"path_lo_{scale}"].mean()),
                    "path_hi_rate": float(g0[f"path_hi_{scale}"].mean()),
                    "path_lo_n": int(g0[f"path_lo_{scale}"].sum()),
                    "path_hi_n": int(g0[f"path_hi_{scale}"].sum()),
                })
            if h == 5:
                add_binary_block(g0, asset, h, "all", "full")
                for grp, sub in [
                    ("2013-2019", g0[g0.period == "2013-2019"]),
                    ("2020-2026", g0[g0.period == "2020-2026"]),
                ]:
                    if sub.empty:
                        continue
                    add_binary_block(sub.reset_index(drop=True), asset, h, grp, "full")
                for bname in ("low", "mid", "high"):
                    sub = g0[g0["bin"] == bname]
                    if sub.empty:
                        continue
                    add_binary_block(sub.reset_index(drop=True), asset, h, f"bin_{bname}", "full")
            else:
                # overlapping series: UC descriptive only, still compute but flag
                add_binary_block(g0, asset, h, "all_overlapping", "overlap")
                for grp, sub in [
                    ("2013-2019_overlapping", g0[g0.period == "2013-2019"]),
                    ("2020-2026_overlapping", g0[g0.period == "2020-2026"]),
                ]:
                    if not sub.empty:
                        add_binary_block(sub.reset_index(drop=True), asset, h, grp, "overlap")
                # four thinned non-overlapping phases
                pos = g0["origin_pos"].to_numpy()
                base_pos = int(pos[0])
                for phase in range(4):
                    mask = ((pos - base_pos) // 5) % 4 == phase
                    sub = g0.loc[mask].reset_index(drop=True)
                    # confirm origin spacing 20
                    if len(sub) >= 2:
                        gaps = np.diff(sub["origin_pos"].to_numpy())
                        if not np.all(gaps == 20):
                            raise SystemExit(f"thin phase gap fail {asset} h=20 phase={phase} unique={np.unique(gaps)}")
                    add_binary_block(sub, asset, h, "all_thinned", f"phase{phase}")

    bin_df = pd.DataFrame(binary_rows)
    three_df = pd.DataFrame(three_rows)
    path_df = pd.DataFrame(path_rows)

    # BH on primary family: SH h=5 all, lower binary, both scales, 3 tests
    prim = bin_df[(bin_df.asset == PRIMARY) & (bin_df.h == 5) & (bin_df.type == "end80_lower_binary")
                  & (bin_df.group == "all") & (bin_df.phase == "full")]
    pcols = [("uc", "uc_p_uc"), ("ind", "ind_p_ind"), ("cc", "ind_p_cc")]
    family = []
    pvals = []
    for _, r in prim.iterrows():
        for name, col in pcols:
            family.append({"scale": r["scale"], "test": name, "p": r[col]})
            pvals.append(r[col])
    qvals = bh_qvalues(pvals)
    for rec, q in zip(family, qvals):
        rec["q_bh"] = q
        rec["reject_raw_5pct"] = bool(math.isfinite(rec["p"]) and rec["p"] <= 0.05)
        rec["reject_bh_q10"] = bool(math.isfinite(q) and q <= 0.10)
    fam_df = pd.DataFrame(family)

    power_rows = []
    power_rows.extend(power_uc(671, 0.10, [0.07, 0.13, 0.15], 10000, 20261201))
    power_rows.extend(power_uc(228, 0.10, [0.07, 0.13, 0.15], 10000, 20261201))
    pow_df = pd.DataFrame(power_rows)

    bin_df.to_csv(OUT / "binary_lr_tests.csv", index=False)
    three_df.to_csv(OUT / "three_state_lr_tests.csv", index=False)
    path_df.to_csv(OUT / "path_descriptive_rates.csv", index=False)
    fam_df.to_csv(OUT / "primary_family_bh.csv", index=False)
    pow_df.to_csv(OUT / "uc_power_iid_bernoulli.csv", index=False)

    def pick(df, **kw):
        q = df
        for k, v in kw.items():
            q = q[q[k] == v]
        return q

    highlights = {
        "source_predictions_sha256": src_hash,
        "n_rows_loaded": int(len(o)),
        "date_min": str(o.date.min()),
        "date_max": str(o.date.max()),
        "resolve_max": str(o.resolve_date.max()),
        "verify_sh5_lower": {"n": 671, "lo_base": 64, "lo_mix": 68},
        "primary_family": fam_df.to_dict("records"),
        "primary_rows": pick(bin_df, asset=PRIMARY, h=5, type="end80_lower_binary", group="all", phase="full").to_dict("records"),
        "sh5_twosided_all": pick(bin_df, asset=PRIMARY, h=5, type="end80_twosided_binary", group="all", phase="full").to_dict("records"),
        "sh5_three_all": pick(three_df, asset=PRIMARY, h=5, group="all", phase="full").to_dict("records"),
        "sh5_subperiods_lower": pick(bin_df, asset=PRIMARY, h=5, type="end80_lower_binary", phase="full").to_dict("records"),
        "robust_h5_lower_all": pick(bin_df, h=5, type="end80_lower_binary", group="all", phase="full").to_dict("records"),
        "sh20_thinned_lower": pick(bin_df, asset=PRIMARY, h=20, type="end80_lower_binary", group="all_thinned").to_dict("records"),
        "sh20_overlap_lower": pick(bin_df, asset=PRIMARY, h=20, type="end80_lower_binary", group="all_overlapping").to_dict("records"),
        "power": pow_df.to_dict("records"),
        "path_sh": pick(path_df, asset=PRIMARY).to_dict("records"),
    }
    (OUT / "highlights.json").write_text(json.dumps(highlights, ensure_ascii=False, indent=2) + "\n")

    meta = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "protocol_sha256": hashlib.sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
        "source_predictions": str(SRC),
        "source_predictions_sha256": src_hash,
        "cutoff": CFG["cutoff"],
        "n_rows": int(len(o)),
        "first_oos": str(o.date.min()),
        "last_origin": str(o.date.max()),
        "last_resolve": str(o.resolve_date.max()),
        "verify_sh5_lower_ok": True,
        "n_binary_rows": int(len(bin_df)),
        "n_three_state_rows": int(len(three_df)),
        "primary_identity_ok": bool(all(pick(bin_df, asset=PRIMARY, h=5, type="end80_lower_binary", group="all", phase="full")["ind_identity_ok"])),
    }
    (OUT / "run-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print("\n=== PRIMARY family (SH h=5 lower binary, full) ===")
    print(fam_df.to_string(index=False))
    print("\n=== PRIMARY rows ===")
    cols = ["scale", "uc_n", "uc_n_exc", "uc_rate", "uc_lr_uc", "uc_p_uc",
            "ind_n00", "ind_n01", "ind_n10", "ind_n11", "ind_pi01", "ind_pi11",
            "ind_lr_ind", "ind_p_ind", "ind_lr_cc", "ind_p_cc", "ind_identity_ok"]
    print(pick(bin_df, asset=PRIMARY, h=5, type="end80_lower_binary", group="all", phase="full")[cols].to_string(index=False))
    print("\n=== SH h=5 two-sided and three-state ===")
    print(pick(bin_df, asset=PRIMARY, h=5, type="end80_twosided_binary", group="all", phase="full")[
        ["scale", "uc_n", "uc_n_exc", "uc_rate", "uc_p_uc", "ind_p_ind", "ind_p_cc"]
    ].to_string(index=False))
    print(pick(three_df, asset=PRIMARY, h=5, group="all", phase="full")[
        ["scale", "n", "n_L", "n_I", "n_U", "rate_L", "rate_U", "p_uc", "p_ind", "p_cc", "identity_ok"]
    ].to_string(index=False))
    print("\n=== Robust h=5 lower all ===")
    print(pick(bin_df, h=5, type="end80_lower_binary", group="all", phase="full")[
        ["asset", "scale", "uc_n", "uc_n_exc", "uc_rate", "uc_p_uc", "ind_p_ind", "ind_p_cc", "ind_unidentified"]
    ].to_string(index=False))
    print("\n=== SH h=5 subperiod/bin lower ===")
    print(pick(bin_df, asset=PRIMARY, h=5, type="end80_lower_binary", phase="full")[
        ["group", "scale", "uc_n", "uc_n_exc", "uc_rate", "uc_p_uc", "ind_p_ind", "ind_p_cc"]
    ].to_string(index=False))
    print("\n=== SH h=20 thinned lower ===")
    print(pick(bin_df, asset=PRIMARY, h=20, type="end80_lower_binary", group="all_thinned")[
        ["phase", "scale", "uc_n", "uc_n_exc", "uc_rate", "uc_p_uc", "ind_p_ind", "ind_p_cc"]
    ].to_string(index=False))
    print("\n=== POWER ===")
    print(pow_df.to_string(index=False))


if __name__ == "__main__":
    main()

