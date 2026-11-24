#!/usr/bin/env python3
"""C-2026-11-21-a first-round expanding-window OOS.

Research only. Does not write methodology, predictions, or official data/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import gzip
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
SH = ZoneInfo("Asia/Shanghai")
CUTOFF = pd.Timestamp("2026-11-09")
MIN_TRAIN = 504
NW_LAGS_DAILY = 5
NW_LAGS_5D = 10
WEEKLY_BAND = 0.015
THRESH = -0.02  # simple return
ANN = 252.0
HORIZON_5 = 5
MODELS = ["hist_mean", "linear", "asymmetric", "linear_thresh", "thresh_only"]
TARGETS = ["on", "ctc", "fwd5_incl", "fwd5_excl"]
US_ASSETS = {
    "spx": {"identity": "S&P 500", "file": "spx.csv"},
    "ndx": {"identity": "NASDAQ-100", "file": "ndx.csv"},
}
CN_TARGETS = {
    "sh": {"identity": "SSE Composite", "file": "sh_index_daily_em.csv", "role": "primary"},
    "hs300": {"identity": "CSI 300", "file": "hs300_daily_em.csv", "role": "robustness"},
}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def load_ohlc(path: Path, cutoff: pd.Timestamp) -> pd.DataFrame:
    if path.suffix == ".gz" or str(path).endswith(".csv.gz"):
        with gzip.open(path, "rb") as f:
            raw = f.read()
        df = pd.read_csv(pd.io.common.BytesIO(raw))
    else:
        df = pd.read_csv(path)
    if "date" not in df.columns:
        raise SystemExit(f"missing date column in {path}")
    df["date"] = pd.to_datetime(df["date"])
    need = {"open", "high", "low", "close"}
    missing = need - set(df.columns)
    if missing:
        raise SystemExit(f"{path} missing {missing}")
    df = df.sort_values("date").drop_duplicates("date", keep="last")
    df = df.loc[df["date"] <= cutoff].copy()
    df = df.dropna(subset=["open", "close"])
    df = df[df["open"] > 0]
    df = df[df["close"] > 0]
    df = df.set_index("date")
    return df


def us_close_ts(d: date) -> datetime:
    return datetime.combine(d, time(16, 0), tzinfo=NY).astimezone(SH)


def cn_open_ts(d: date) -> datetime:
    return datetime.combine(d, time(9, 30), tzinfo=SH)


def cn_close_ts(d: date) -> datetime:
    return datetime.combine(d, time(15, 0), tzinfo=SH)


def as_date(ts) -> date:
    if isinstance(ts, datetime):
        return ts.date()
    if isinstance(ts, date) and not isinstance(ts, datetime):
        return ts
    return pd.Timestamp(ts).date()


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def two_sided_p(t: float) -> float:
    if not np.isfinite(t):
        return float("nan")
    return math.erfc(abs(t) / math.sqrt(2.0))


def one_sided_p_positive(t: float) -> float:
    """P(Z > t) under N(0,1); used for Clark-West (skill > 0)."""
    if not np.isfinite(t):
        return float("nan")
    return 1.0 - norm_cdf(t)


def newey_west_mean(x: np.ndarray, lags: int) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3:
        return float("nan"), float("nan")
    mu = float(x.mean())
    u = x - mu
    gamma0 = float(np.dot(u, u) / n)
    s = gamma0
    L = int(max(0, lags))
    for lag in range(1, L + 1):
        w = 1.0 - lag / (L + 1.0)
        g = float(np.dot(u[lag:], u[:-lag]) / n)
        s += 2.0 * w * g
    if s < 0:
        s = gamma0
    se = math.sqrt(s / n) if s > 0 else float("nan")
    return mu, se


def bh_qvalues(pvals: list[float] | np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    q = np.full(p.shape, np.nan, dtype=float)
    idx = np.where(np.isfinite(p))[0]
    m = len(idx)
    if m == 0:
        return q
    order = idx[np.argsort(p[idx], kind="mergesort")]
    prev = 1.0
    for i, j in enumerate(order[::-1]):
        rank = m - i
        val = min(prev, p[j] * m / rank)
        q[j] = min(1.0, val)
        prev = q[j]
    return q


def ols_fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def design(model: str, us_log: np.ndarray, us_simple: np.ndarray) -> np.ndarray:
    n = len(us_log)
    ones = np.ones(n)
    dummy = (us_simple <= THRESH).astype(float)
    down = np.where(us_simple < 0, us_log, 0.0)
    up = np.where(us_simple >= 0, us_log, 0.0)
    if model == "hist_mean":
        return ones.reshape(-1, 1)
    if model == "linear":
        return np.column_stack([ones, us_log])
    if model == "asymmetric":
        return np.column_stack([ones, down, up])
    if model == "linear_thresh":
        return np.column_stack([ones, us_log, dummy])
    if model == "thresh_only":
        return np.column_stack([ones, dummy])
    raise ValueError(model)


@dataclass
class AssetBars:
    name: str
    identity: str
    df: pd.DataFrame
    dates: list[date]


def prepare_us(df: pd.DataFrame, name: str, identity: str) -> tuple[AssetBars, pd.DataFrame]:
    d = df.copy()
    d["log_close"] = np.log(d["close"].astype(float))
    d["simple_ret"] = d["close"].astype(float) / d["close"].shift(1) - 1.0
    d["log_ret"] = d["log_close"] - d["log_close"].shift(1)
    records = []
    for ts, row in d.iterrows():
        dt = as_date(ts)
        records.append(
            {
                "us_date": ts,
                "us_date_d": dt,
                "close_ts_sh": us_close_ts(dt),
                "close": float(row["close"]),
                "simple_ret": float(row["simple_ret"]) if pd.notna(row["simple_ret"]) else np.nan,
                "log_ret": float(row["log_ret"]) if pd.notna(row["log_ret"]) else np.nan,
            }
        )
    u = pd.DataFrame.from_records(records)
    bars = AssetBars(name=name, identity=identity, df=d, dates=[as_date(x) for x in d.index])
    return bars, u


def prepare_cn(df: pd.DataFrame, name: str, identity: str) -> pd.DataFrame:
    d = df.copy()
    d["prev_close"] = d["close"].shift(1)
    d["prev_date"] = d.index.to_series().shift(1)
    d["log_on"] = np.log(d["open"] / d["prev_close"])
    d["simple_on"] = d["open"] / d["prev_close"] - 1.0
    d["log_ctc"] = np.log(d["close"] / d["prev_close"])
    d["simple_ctc"] = d["close"] / d["prev_close"] - 1.0
    # future closes on this calendar
    close = d["close"].astype(float)
    dates = d.index
    # trading-day shifts
    d["close_t4"] = close.shift(-4)
    d["close_t5"] = close.shift(-5)
    d["date_t4"] = dates.to_series().shift(-4).values
    d["date_t5"] = dates.to_series().shift(-5).values
    d["log_fwd5_incl"] = np.log(d["close_t4"] / d["prev_close"])
    d["simple_fwd5_incl"] = d["close_t4"] / d["prev_close"] - 1.0
    d["log_fwd5_excl"] = np.log(d["close_t5"] / d["close"])
    d["simple_fwd5_excl"] = d["close_t5"] / d["close"] - 1.0
    # realized vol from close-to-close log returns ending at t (known at t close)
    log_ctc = d["log_ctc"]
    d["sigma20_at_close"] = log_ctc.rolling(20, min_periods=20).std(ddof=1)
    d["sigma250_at_close"] = log_ctc.rolling(250, min_periods=250).std(ddof=1)
    # at 09:30 on day t, last known close is t-1
    d["sigma20"] = d["sigma20_at_close"].shift(1)
    d["sigma250"] = d["sigma250_at_close"].shift(1)
    d["sigma_mix"] = np.sqrt(0.5 * d["sigma20"] ** 2 + 0.5 * d["sigma250"] ** 2)
    d["cn_name"] = name
    d["cn_identity"] = identity
    return d


def align_panel(cn: pd.DataFrame, us: pd.DataFrame, alignment: str) -> pd.DataFrame:
    """Build one row per China session t with US shock under the chosen alignment."""
    us = us.dropna(subset=["log_ret", "simple_ret"]).sort_values("us_date").reset_index(drop=True)
    if us.empty:
        raise SystemExit("US series has no usable returns")
    us_dates = us["us_date_d"].tolist()
    us_close_ts_list = us["close_ts_sh"].tolist()
    us_log = us["log_ret"].to_numpy(dtype=float)
    us_simple = us["simple_ret"].to_numpy(dtype=float)
    # First time a US return is known in Shanghai. Days before this must be
    # excluded, not coded as zero shock; zero shock is only for later US holidays.
    first_us_known_ts = us_close_ts_list[0]

    rows = []
    used_us_for_lastday: set[date] = set()
    cn = cn.dropna(subset=["prev_close", "prev_date"]).copy()

    for ts, row in cn.iterrows():
        t_d = as_date(ts)
        prev_d = as_date(row["prev_date"])
        t_open = cn_open_ts(t_d)
        prev_close = cn_close_ts(prev_d)
        if t_open <= first_us_known_ts:
            continue

        if alignment == "main":
            mask = []
            for i, cts in enumerate(us_close_ts_list):
                if (cts > prev_close) and (cts < t_open):
                    mask.append(i)
            n_us = len(mask)
            if n_us == 0:
                log_shock = 0.0
                simple_shock = 0.0
                new_info = False
                last_us = pd.NaT
                last_ts = pd.NaT
                cal_lag = np.nan
                reused = False
                any_le_m2 = False
                n_le_m2 = 0
                first_us = pd.NaT
            else:
                logs = us_log[mask]
                log_shock = float(np.sum(logs))
                simple_shock = float(math.exp(log_shock) - 1.0)
                new_info = True
                last_us = us_dates[mask[-1]]
                first_us = us_dates[mask[0]]
                last_ts = us_close_ts_list[mask[-1]]
                cal_lag = (t_d - last_us).days
                reused = False
                simples = us_simple[mask]
                n_le_m2 = int(np.sum(simples <= THRESH))
                any_le_m2 = n_le_m2 > 0
            rows.append(
                {
                    "cn_date": ts,
                    "prev_cn_date": pd.Timestamp(prev_d),
                    "alignment": alignment,
                    "us_log": log_shock,
                    "us_simple": simple_shock,
                    "new_info": new_info,
                    "n_us": n_us,
                    "first_us_date": first_us,
                    "last_us_date": last_us,
                    "last_us_close_ts_sh": last_ts,
                    "calendar_lag_days": cal_lag,
                    "reused": reused,
                    "any_single_le_m2": any_le_m2,
                    "n_single_le_m2": n_le_m2,
                    "cn_open_ts_sh": t_open,
                    "prev_cn_close_ts_sh": prev_close,
                    **_cn_fields(row),
                }
            )
        elif alignment == "lastday":
            # most recent US session with calendar date strictly before China date t
            cand = [i for i, d in enumerate(us_dates) if d < t_d]
            if not cand:
                continue
            i = cand[-1]
            last_us = us_dates[i]
            log_shock = float(us_log[i])
            simple_shock = float(us_simple[i])
            reused = last_us in used_us_for_lastday
            used_us_for_lastday.add(last_us)
            rows.append(
                {
                    "cn_date": ts,
                    "prev_cn_date": pd.Timestamp(prev_d),
                    "alignment": alignment,
                    "us_log": log_shock,
                    "us_simple": simple_shock,
                    "new_info": not reused,
                    "n_us": 1,
                    "first_us_date": last_us,
                    "last_us_date": last_us,
                    "last_us_close_ts_sh": us_close_ts_list[i],
                    "calendar_lag_days": (t_d - last_us).days,
                    "reused": reused,
                    "any_single_le_m2": bool(simple_shock <= THRESH),
                    "n_single_le_m2": int(simple_shock <= THRESH),
                    "cn_open_ts_sh": t_open,
                    "prev_cn_close_ts_sh": prev_close,
                    **_cn_fields(row),
                }
            )
        else:
            raise ValueError(alignment)

    out = pd.DataFrame(rows)
    out = out.sort_values("cn_date").reset_index(drop=True)
    return out


def _cn_fields(row: pd.Series) -> dict:
    keys = [
        "open",
        "close",
        "high",
        "low",
        "prev_close",
        "log_on",
        "simple_on",
        "log_ctc",
        "simple_ctc",
        "log_fwd5_incl",
        "simple_fwd5_incl",
        "log_fwd5_excl",
        "simple_fwd5_excl",
        "close_t4",
        "close_t5",
        "date_t4",
        "date_t5",
        "sigma20",
        "sigma250",
        "sigma_mix",
    ]
    d = {}
    for k in keys:
        d[k] = row[k]
    return d


TARGET_META = {
    "on": {"y_log": "log_on", "y_simple": "simple_on", "settle": "same", "nw": NW_LAGS_DAILY, "h": 1},
    "ctc": {"y_log": "log_ctc", "y_simple": "simple_ctc", "settle": "same", "nw": NW_LAGS_DAILY, "h": 1},
    "fwd5_incl": {
        "y_log": "log_fwd5_incl",
        "y_simple": "simple_fwd5_incl",
        "settle": "t4",
        "nw": NW_LAGS_5D,
        "h": 5,
    },
    "fwd5_excl": {
        "y_log": "log_fwd5_excl",
        "y_simple": "simple_fwd5_excl",
        "settle": "t5_incl_today",
        "nw": NW_LAGS_5D,
        "h": 5,
    },
}


def settled_mask(panel: pd.DataFrame, target: str, origin_idx: int) -> np.ndarray:
    """Origins u that are settled given forecast-time information at origin_idx.

    For on/ctc and fwd5_incl, forecast time is 09:30 on day t, so the last known
    China close is the previous session (index origin_idx-1).
    For fwd5_excl, forecast time is 15:00 on day t, so today's close is known.
    """
    n = len(panel)
    dates = panel["cn_date"].to_numpy()
    idx = np.arange(n)
    if target in ("on", "ctc"):
        # u <= previous session
        return idx < origin_idx
    if target == "fwd5_incl":
        # u+4 <= previous session => u <= origin_idx - 5
        has = panel["date_t4"].notna().to_numpy()
        return has & (idx <= origin_idx - 5)
    if target == "fwd5_excl":
        # u+5 <= t => u <= origin_idx - 5, and y at u must exist
        has = panel["date_t5"].notna().to_numpy()
        return has & (idx <= origin_idx - 5)
    raise ValueError(target)


def three_class(simple: np.ndarray, band: float = WEEKLY_BAND) -> np.ndarray:
    """0=down, 1=flat, 2=up."""
    out = np.ones(len(simple), dtype=int)
    out[simple < -band] = 0
    out[simple > band] = 2
    return out


def residual_class_probs(yhat_simple: float, train_resid_simple: np.ndarray, band: float = WEEKLY_BAND) -> np.ndarray:
    pred = yhat_simple + train_resid_simple
    pred = pred[np.isfinite(pred)]
    if len(pred) == 0:
        return np.array([np.nan, np.nan, np.nan])
    p_down = float(np.mean(pred < -band))
    p_up = float(np.mean(pred > band))
    p_flat = 1.0 - p_down - p_up
    return np.array([p_down, p_flat, p_up], dtype=float)


def vol_class_probs(score_train: np.ndarray, scale: float, band_log_lo: float, band_log_hi: float) -> np.ndarray:
    """Predictive log-return = score_train * scale; convert via log thresholds."""
    s = score_train[np.isfinite(score_train)]
    if len(s) == 0 or not np.isfinite(scale) or scale <= 0:
        return np.array([np.nan, np.nan, np.nan])
    logs = s * scale
    p_down = float(np.mean(logs < band_log_lo))
    p_up = float(np.mean(logs > band_log_hi))
    p_flat = 1.0 - p_down - p_up
    return np.array([p_down, p_flat, p_up], dtype=float)


def brier(probs: np.ndarray, cls: int) -> float:
    o = np.zeros(3)
    if not np.isfinite(cls):
        return float("nan")
    o[int(cls)] = 1.0
    if not np.all(np.isfinite(probs)):
        return float("nan")
    return float(np.sum((probs - o) ** 2))


def expanding_oos(panel: pd.DataFrame, target: str) -> tuple[pd.DataFrame, dict]:
    meta = TARGET_META[target]
    y_log = panel[meta["y_log"]].to_numpy(dtype=float)
    y_simple = panel[meta["y_simple"]].to_numpy(dtype=float)
    us_log = panel["us_log"].to_numpy(dtype=float)
    us_simple = panel["us_simple"].to_numpy(dtype=float)
    sigma_mix = panel["sigma_mix"].to_numpy(dtype=float)
    n = len(panel)
    dates = panel["cn_date"]

    # origins where the target itself is observed (needed to score OOS)
    have_y = np.isfinite(y_log) & np.isfinite(y_simple)

    recs = []
    first_oos = None
    for t in range(n):
        if not have_y[t] and target in ("on", "ctc"):
            continue
        # For scoring we need y_t; skip if missing (end of sample for 5-day)
        # Still, we only emit a forecast row when y_t exists, because this is an
        # evaluation exercise, not a live forecast dump.
        if not have_y[t]:
            continue
        mask = settled_mask(panel, target, t)
        mask = mask & have_y
        n_train = int(mask.sum())
        if n_train < MIN_TRAIN:
            continue
        if first_oos is None:
            first_oos = t
        ytr_log = y_log[mask]
        ytr_simple = y_simple[mask]
        usl = us_log[mask]
        uss = us_simple[mask]
        smix_tr = sigma_mix[mask]

        # historical class frequencies (5-day only, but cheap for all)
        cls_tr = three_class(ytr_simple)
        hist_p = np.array(
            [float(np.mean(cls_tr == 0)), float(np.mean(cls_tr == 1)), float(np.mean(cls_tr == 2))]
        )

        # vol-mix baseline uses log scores on training, scaled by current sigma_mix
        scale_t = sigma_mix[t] * math.sqrt(HORIZON_5 / ANN) if target.startswith("fwd5") else np.nan
        if target.startswith("fwd5") and np.isfinite(smix_tr).sum() >= MIN_TRAIN:
            ok = np.isfinite(smix_tr) & (smix_tr > 0)
            scores = ytr_log[ok] / (smix_tr[ok] * math.sqrt(HORIZON_5 / ANN))
            band_lo = math.log(1.0 - WEEKLY_BAND)
            band_hi = math.log(1.0 + WEEKLY_BAND)
            vol_p = vol_class_probs(scores, scale_t, band_lo, band_hi)
        else:
            vol_p = np.array([np.nan, np.nan, np.nan])

        row = {
            "cn_date": dates.iloc[t],
            "target": target,
            "n_train": n_train,
            "y_log": y_log[t],
            "y_simple": y_simple[t],
            "us_log": us_log[t],
            "us_simple": us_simple[t],
            "new_info": bool(panel["new_info"].iloc[t]),
            "n_us": int(panel["n_us"].iloc[t]),
            "reused": bool(panel["reused"].iloc[t]),
            "calendar_lag_days": panel["calendar_lag_days"].iloc[t],
            "last_us_date": panel["last_us_date"].iloc[t],
            "sigma_mix": sigma_mix[t],
            "y_class": int(three_class(np.array([y_simple[t]]))[0]),
            "p_hist_down": hist_p[0],
            "p_hist_flat": hist_p[1],
            "p_hist_up": hist_p[2],
            "p_vol_down": vol_p[0],
            "p_vol_flat": vol_p[1],
            "p_vol_up": vol_p[2],
        }

        for model in MODELS:
            Xtr = design(model, usl, uss)
            beta = ols_fit(Xtr, ytr_log)
            Xte = design(model, np.array([us_log[t]]), np.array([us_simple[t]]))
            yhat_log = float((Xte @ beta)[0])
            yhat_simple = float(math.exp(yhat_log) - 1.0)
            resid_log = ytr_log - (Xtr @ beta)
            # residual in simple space around the point forecast:
            # use exp(yhat_log + resid_log) - 1 - yhat_simple, equivalent to
            # predictive simple = exp(yhat_log + resid_log) - 1
            pred_simple_dist = np.exp(yhat_log + resid_log) - 1.0
            # store residual relative to yhat_simple so residual_class_probs can add
            resid_simple = pred_simple_dist - yhat_simple
            probs = residual_class_probs(yhat_simple, resid_simple)
            err_log = y_log[t] - yhat_log
            row[f"{model}_yhat_log"] = yhat_log
            row[f"{model}_yhat_simple"] = yhat_simple
            row[f"{model}_err_log"] = err_log
            row[f"{model}_p_down"] = probs[0]
            row[f"{model}_p_flat"] = probs[1]
            row[f"{model}_p_up"] = probs[2]
            # betas (variable length)
            for k, b in enumerate(beta):
                row[f"{model}_b{k}"] = float(b)
        recs.append(row)

    pred = pd.DataFrame.from_records(recs)
    info = {"first_oos_idx": first_oos, "n_oos": len(pred)}
    return pred, info


def period_mask(dates: pd.Series, period: str, ndx_first_oos: pd.Timestamp | None) -> np.ndarray:
    d = pd.to_datetime(dates)
    if period == "full_oos":
        return np.ones(len(d), dtype=bool)
    if period == "2014-01-01_to_2019-12-31":
        return (d >= "2014-01-01") & (d <= "2019-12-31")
    if period == "2020-01-01_to_2026-11-09":
        return (d >= "2020-01-01") & (d <= "2026-11-09")
    if period == "common_ndx_oos_window":
        if ndx_first_oos is None:
            return np.zeros(len(d), dtype=bool)
        return d >= pd.Timestamp(ndx_first_oos)
    raise ValueError(period)


def summarize_predictions(
    pred: pd.DataFrame,
    target: str,
    period: str,
    mask: np.ndarray,
) -> dict:
    d = pred.loc[mask].copy()
    out = {
        "target": target,
        "period": period,
        "n": int(len(d)),
        "n_new_info": int(d["new_info"].sum()) if len(d) else 0,
        "n_thresh": int((d["us_simple"] <= THRESH).sum()) if len(d) else 0,
        "start": str(pd.to_datetime(d["cn_date"]).min().date()) if len(d) else None,
        "end": str(pd.to_datetime(d["cn_date"]).max().date()) if len(d) else None,
    }
    if len(d) < 30:
        out["too_small"] = True
        return out
    y = d["y_log"].to_numpy(dtype=float)
    yhat_mean = d["hist_mean_yhat_log"].to_numpy(dtype=float)
    e_mean = d["hist_mean_err_log"].to_numpy(dtype=float)
    sse_mean = float(np.sum(e_mean ** 2))
    nw = TARGET_META[target]["nw"]
    out["rmse_hist_mean"] = float(np.sqrt(np.mean(e_mean ** 2)))
    out["mae_hist_mean"] = float(np.mean(np.abs(e_mean)))

    for model in MODELS:
        yhat = d[f"{model}_yhat_log"].to_numpy(dtype=float)
        err = d[f"{model}_err_log"].to_numpy(dtype=float)
        sse = float(np.sum(err ** 2))
        r2 = 1.0 - sse / sse_mean if sse_mean > 0 else float("nan")
        out[f"{model}_oos_r2"] = r2
        out[f"{model}_rmse"] = float(np.sqrt(np.mean(err ** 2)))
        out[f"{model}_mae"] = float(np.mean(np.abs(err)))
        # correlation y vs yhat
        if np.std(yhat) > 0 and np.std(y) > 0:
            out[f"{model}_corr"] = float(np.corrcoef(y, yhat)[0, 1])
        else:
            out[f"{model}_corr"] = float("nan")

        # DM vs hist_mean (two-sided); not defined for hist_mean itself
        if model != "hist_mean":
            dm = e_mean ** 2 - err ** 2  # positive => model better
            mu, se = newey_west_mean(dm, nw)
            t = mu / se if se and se > 0 else float("nan")
            out[f"{model}_dm_vs_mean_stat"] = mu
            out[f"{model}_dm_vs_mean_t"] = t
            out[f"{model}_dm_vs_mean_p"] = two_sided_p(t)
            # Clark-West nested adjustment: add (yhat_model - yhat_mean)^2
            cw = dm + (yhat - yhat_mean) ** 2
            mu_c, se_c = newey_west_mean(cw, nw)
            t_c = mu_c / se_c if se_c and se_c > 0 else float("nan")
            out[f"{model}_cw_vs_mean_t"] = t_c
            out[f"{model}_cw_vs_mean_p"] = one_sided_p_positive(t_c)

        # DM vs linear (for non-linear models)
        if model not in ("hist_mean", "linear"):
            e_lin = d["linear_err_log"].to_numpy(dtype=float)
            dm2 = e_lin ** 2 - err ** 2
            mu2, se2 = newey_west_mean(dm2, nw)
            t2 = mu2 / se2 if se2 and se2 > 0 else float("nan")
            out[f"{model}_dm_vs_linear_t"] = t2
            out[f"{model}_dm_vs_linear_p"] = two_sided_p(t2)

    # three-class Brier only for fwd5_incl (pre-registered)
    if target == "fwd5_incl":
        cls = d["y_class"].to_numpy(dtype=int)
        b_hist = np.array([
            brier(np.array([r.p_hist_down, r.p_hist_flat, r.p_hist_up], dtype=float), int(c))
            for r, c in zip(d.itertuples(index=False), cls)
        ])
        b_vol = np.array([
            brier(np.array([r.p_vol_down, r.p_vol_flat, r.p_vol_up], dtype=float), int(c))
            for r, c in zip(d.itertuples(index=False), cls)
        ])
        out["brier_hist"] = float(np.nanmean(b_hist))
        out["brier_vol"] = float(np.nanmean(b_vol))
        out["vol_brier_skill_vs_hist"] = (
            1.0 - out["brier_vol"] / out["brier_hist"] if out["brier_hist"] > 0 else float("nan")
        )
        # realized class shares
        out["share_down"] = float(np.mean(cls == 0))
        out["share_flat"] = float(np.mean(cls == 1))
        out["share_up"] = float(np.mean(cls == 2))
        for model in MODELS:
            bs = np.array([
                brier(
                    np.array(
                        [getattr(r, f"{model}_p_down"), getattr(r, f"{model}_p_flat"), getattr(r, f"{model}_p_up")],
                        dtype=float,
                    ),
                    int(c),
                )
                for r, c in zip(d.itertuples(index=False), cls)
            ])
            out[f"{model}_brier"] = float(np.nanmean(bs))
            out[f"{model}_brier_skill_vs_hist"] = (
                1.0 - out[f"{model}_brier"] / out["brier_hist"] if out["brier_hist"] > 0 else float("nan")
            )
            # DM on Brier vs hist and vs linear (two-sided)
            dm_b = b_hist - bs
            mu, se = newey_west_mean(dm_b, nw)
            t = mu / se if se and se > 0 else float("nan")
            out[f"{model}_brier_dm_vs_hist_t"] = t
            out[f"{model}_brier_dm_vs_hist_p"] = two_sided_p(t)
            if model not in ("hist_mean", "linear"):
                b_lin = np.array([
                    brier(
                        np.array([r.linear_p_down, r.linear_p_flat, r.linear_p_up], dtype=float),
                        int(c),
                    )
                    for r, c in zip(d.itertuples(index=False), cls)
                ])
                mu2, se2 = newey_west_mean(b_lin - bs, nw)
                t2 = mu2 / se2 if se2 and se2 > 0 else float("nan")
                out[f"{model}_brier_dm_vs_linear_t"] = t2
                out[f"{model}_brier_dm_vs_linear_p"] = two_sided_p(t2)

    # descriptive alarm stats for overnight
    if target == "on":
        ev = d[d["us_simple"] <= THRESH]
        out["alarm_n"] = int(len(ev))
        if len(ev):
            out["alarm_gap_down_share"] = float((ev["y_simple"] < 0).mean())
            out["alarm_mean_simple"] = float(ev["y_simple"].mean())
        uncond = d
        out["uncond_gap_down_share"] = float((uncond["y_simple"] < 0).mean())
        out["uncond_mean_simple"] = float(uncond["y_simple"].mean())
    return out


def alignment_audit(panel: pd.DataFrame) -> dict:
    p = panel
    holiday_accum = p[(p["alignment"] == "main") & (p["n_us"] > 1)]
    zero_info = p[(p["alignment"] == "main") & (p["new_info"] == False)]  # noqa: E712
    return {
        "n_rows": int(len(p)),
        "n_new_info": int(p["new_info"].sum()) if "new_info" in p else 0,
        "n_zero_info_main": int(len(zero_info)) if "alignment" in p else None,
        "n_multi_us_main": int(len(holiday_accum)) if len(p) else 0,
        "max_n_us": int(p["n_us"].max()) if len(p) else 0,
        "n_reused_if_lastday": int(p["reused"].sum()) if "reused" in p else 0,
        "n_thresh_simple": int((p["us_simple"] <= THRESH).sum()) if len(p) else 0,
        "start": str(pd.to_datetime(p["cn_date"]).min().date()) if len(p) else None,
        "end": str(pd.to_datetime(p["cn_date"]).max().date()) if len(p) else None,
        "examples_multi_us": [
            {
                "cn_date": str(pd.Timestamp(r.cn_date).date()),
                "n_us": int(r.n_us),
                "first_us_date": str(r.first_us_date)[:10],
                "last_us_date": str(r.last_us_date)[:10],
                "us_simple": float(r.us_simple),
            }
            for r in holiday_accum.sort_values("n_us", ascending=False).head(8).itertuples()
        ]
        if len(holiday_accum)
        else [],
    }


def run_one(
    cn_name: str,
    cn_df: pd.DataFrame,
    us_name: str,
    us_panel: pd.DataFrame,
    alignment: str,
    out_dir: Path,
) -> dict:
    panel = align_panel(cn_df, us_panel, alignment)
    panel.insert(0, "cn_asset", cn_name)
    panel.insert(1, "us_asset", us_name)
    audit = alignment_audit(panel)
    pred_frames = {}
    infos = {}
    for target in TARGETS:
        pred, info = expanding_oos(panel, target)
        pred.insert(0, "cn_asset", cn_name)
        pred.insert(1, "us_asset", us_name)
        pred.insert(2, "alignment", alignment)
        pred_frames[target] = pred
        infos[target] = info
    return {"panel": panel, "preds": pred_frames, "infos": infos, "audit": audit}


def prefix_invariance(
    cn_df: pd.DataFrame,
    us_panel: pd.DataFrame,
    alignment: str,
    target: str,
    full_pred: pd.DataFrame,
    cut: str,
) -> dict:
    """Refit with a shorter cutoff and compare overlapping forecasts."""
    cut_ts = pd.Timestamp(cut)
    cn2 = cn_df[cn_df.index <= cut_ts].copy()
    us2 = us_panel[pd.to_datetime(us_panel["us_date"]) <= cut_ts].copy()
    panel = align_panel(cn2, us2, alignment)
    pred, _ = expanding_oos(panel, target)
    if pred.empty or full_pred.empty:
        return {"cut": cut, "target": target, "ok": False, "reason": "empty"}
    a = pred[["cn_date", "linear_yhat_log", "hist_mean_yhat_log", "asymmetric_yhat_log", "n_train"]].copy()
    b = full_pred[["cn_date", "linear_yhat_log", "hist_mean_yhat_log", "asymmetric_yhat_log", "n_train"]].copy()
    a["cn_date"] = pd.to_datetime(a["cn_date"])
    b["cn_date"] = pd.to_datetime(b["cn_date"])
    # only origins whose labels were also settled under the truncated sample
    m = a.merge(b, on="cn_date", suffixes=("_cut", "_full"))
    if m.empty:
        return {"cut": cut, "target": target, "ok": False, "reason": "no overlap", "n_overlap": 0}
    cols = ["linear_yhat_log", "hist_mean_yhat_log", "asymmetric_yhat_log", "n_train"]
    ok = True
    max_abs = {}
    for c in cols:
        diff = (m[f"{c}_cut"] - m[f"{c}_full"]).abs()
        max_abs[c] = float(diff.max())
        # n_train must match exactly; forecasts within tight tol
        if c == "n_train":
            if not np.allclose(m[f"{c}_cut"], m[f"{c}_full"], rtol=0, atol=0):
                ok = False
        else:
            if not np.allclose(m[f"{c}_cut"], m[f"{c}_full"], rtol=0, atol=1e-12):
                ok = False
    return {
        "cut": cut,
        "target": target,
        "ok": ok,
        "n_overlap": int(len(m)),
        "max_abs_diff": max_abs,
        "cut_end": str(pd.to_datetime(a["cn_date"]).max().date()),
    }


def load_inputs(inp: Path) -> dict:
    out = {}
    mapping = {
        "spx": inp / "spx.csv.gz",
        "ndx": inp / "ndx.csv.gz",
        "sh": inp / "sh_index_daily_em.csv.gz",
        "hs300": inp / "hs300_daily_em.csv.gz",
    }
    for k, p in mapping.items():
        if not p.exists():
            raise SystemExit(f"missing input snapshot {p}")
        out[k] = load_ohlc(p, CUTOFF)
        print(f"loaded {k}: {out[k].index.min().date()} -> {out[k].index.max().date()} n={len(out[k])}")
        if out[k].index.max() > CUTOFF:
            raise SystemExit(f"{k} exceeded cutoff")
        if out[k].index.max() != CUTOFF and k in ("spx", "ndx", "sh", "hs300"):
            # SH/HS300/SPX/NDX should all include 2026-11-09; warn if not
            print(f"NOTE {k} last date is {out[k].index.max().date()}, cutoff is {CUTOFF.date()}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="results")
    ap.add_argument("--skip-prefix", action="store_true")
    args = ap.parse_args()
    out_dir = HERE / args.output
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = HERE / "input-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # verify snapshots
    for item in manifest:
        gz = HERE / item["gz"]
        raw_sha = item["sha256_raw"]
        with gzip.open(gz, "rb") as f:
            raw = f.read()
        got = sha256_bytes(raw)
        if got != raw_sha:
            raise SystemExit(f"snapshot hash mismatch {item['file']}: {got} != {raw_sha}")

    data = load_inputs(HERE / "inputs")
    us = {}
    us_meta = {}
    for name, ident in (("spx", "S&P 500"), ("ndx", "NASDAQ-100")):
        bars, panel = prepare_us(data[name], name, ident)
        us[name] = panel
        us_meta[name] = {
            "identity": ident,
            "first": str(data[name].index.min().date()),
            "last": str(data[name].index.max().date()),
            "n": int(len(data[name])),
            "n_returns": int(panel["log_ret"].notna().sum()),
        }

    cn = {}
    for name, ident in (("sh", "SSE Composite"), ("hs300", "CSI 300")):
        cn[name] = prepare_cn(data[name], name, ident)

    all_panels = []
    all_preds = []
    audits = {}
    infos_all = {}
    first_oos_dates = {}  # (cn, us, alignment, target) -> first oos date

    for cn_name, cn_df in cn.items():
        for us_name, us_panel in us.items():
            for alignment in ("main", "lastday"):
                key = f"{cn_name}__{us_name}__{alignment}"
                print(f"running {key} ...", flush=True)
                pack = run_one(cn_name, cn_df, us_name, us_panel, alignment, out_dir)
                pack["panel"].to_csv(out_dir / f"panel_{key}.csv", index=False)
                all_panels.append(pack["panel"])
                audits[key] = pack["audit"]
                infos_all[key] = pack["infos"]
                for target, pred in pack["preds"].items():
                    pred.to_csv(out_dir / f"pred_{key}_{target}.csv", index=False)
                    all_preds.append(pred)
                    if len(pred):
                        first_oos_dates[(cn_name, us_name, alignment, target)] = pd.Timestamp(pred["cn_date"].iloc[0])
                    print(
                        f"  {target}: n_oos={len(pred)} first={pred['cn_date'].iloc[0] if len(pred) else None}"
                    )

    # NDX first OOS dates on main alignment, primary target SH, used for common window
    ndx_first = {}
    for target in TARGETS:
        k = ("sh", "ndx", "main", target)
        ndx_first[target] = first_oos_dates.get(k)

    # summaries
    periods = [
        "full_oos",
        "2014-01-01_to_2019-12-31",
        "2020-01-01_to_2026-11-09",
        "common_ndx_oos_window",
    ]
    summaries = []
    for pred in all_preds:
        if pred.empty:
            continue
        cn_name = pred["cn_asset"].iloc[0]
        us_name = pred["us_asset"].iloc[0]
        alignment = pred["alignment"].iloc[0]
        target = pred["target"].iloc[0]
        for period in periods:
            mask = period_mask(pred["cn_date"], period, ndx_first.get(target))
            s = summarize_predictions(pred, target, period, mask)
            s.update({"cn_asset": cn_name, "us_asset": us_name, "alignment": alignment, "us_identity": US_ASSETS[us_name]["identity"]})
            summaries.append(s)

    sum_df = pd.DataFrame(summaries)

    # BH-FDR on pre-registered family:
    # main alignment only; models except hist_mean; CW p vs mean for regression;
    # plus Brier DM vs hist for fwd5_incl; plus DM vs mean already covered by CW.
    # Keep family explicit and attach q-values back.
    family_rows = []
    for i, s in enumerate(summaries):
        if s.get("alignment") != "main":
            continue
        if s.get("too_small"):
            continue
        for model in MODELS:
            if model == "hist_mean":
                continue
            p_cw = s.get(f"{model}_cw_vs_mean_p")
            if p_cw is not None and np.isfinite(p_cw):
                family_rows.append(
                    {
                        "sum_idx": i,
                        "cn_asset": s["cn_asset"],
                        "us_asset": s["us_asset"],
                        "target": s["target"],
                        "period": s["period"],
                        "model": model,
                        "test": "cw_vs_mean",
                        "p": p_cw,
                    }
                )
            if s["target"] == "fwd5_incl":
                p_b = s.get(f"{model}_brier_dm_vs_hist_p")
                if p_b is not None and np.isfinite(p_b):
                    family_rows.append(
                        {
                            "sum_idx": i,
                            "cn_asset": s["cn_asset"],
                            "us_asset": s["us_asset"],
                            "target": s["target"],
                            "period": s["period"],
                            "model": model,
                            "test": "brier_dm_vs_hist",
                            "p": p_b,
                        }
                    )
    fam = pd.DataFrame(family_rows)
    if len(fam):
        fam["bh_q"] = bh_qvalues(fam["p"].to_numpy())
        fam["family_size"] = int(len(fam))
    else:
        fam["bh_q"] = []
        fam["family_size"] = 0

    # attach q to summary columns where applicable (full family includes all periods/targets)
    for _, r in fam.iterrows():
        col = f"{r['model']}_{r['test']}_bh_q"
        summaries[int(r["sum_idx"])][col] = float(r["bh_q"])
    sum_df = pd.DataFrame(summaries)

    sum_df.to_csv(out_dir / "summary.csv", index=False)
    fam.to_csv(out_dir / "bh_family.csv", index=False)

    # prefix invariance on primary stream only (SH, SPX, main) to keep runtime modest
    prefix_reports = []
    if not args.skip_prefix:
        primary_us = us["spx"]
        primary_cn = cn["sh"]
        cuts = ["2018-12-28", "2022-12-30"]
        for target in ("on", "fwd5_incl"):
            # find full pred
            full = None
            for pred in all_preds:
                if (
                    not pred.empty
                    and pred["cn_asset"].iloc[0] == "sh"
                    and pred["us_asset"].iloc[0] == "spx"
                    and pred["alignment"].iloc[0] == "main"
                    and pred["target"].iloc[0] == target
                ):
                    full = pred
                    break
            if full is None:
                continue
            for cut in cuts:
                print(f"prefix check {target} cut={cut} ...", flush=True)
                prefix_reports.append(prefix_invariance(primary_cn, primary_us, "main", target, full, cut))

    # two full-hash replay is done by a second invocation; here store hashes of key outputs
    artifact_hashes = {}
    for p in sorted(out_dir.glob("*.csv")):
        artifact_hashes[p.name] = sha256_file(p)

    meta = {
        "created_at": datetime.now(tz=SH).isoformat(timespec="seconds"),
        "cutoff": str(CUTOFF.date()),
        "min_train": MIN_TRAIN,
        "python": sys.version,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "us_meta": us_meta,
        "cn_meta": {
            name: {
                "first": str(data[name].index.min().date()),
                "last": str(data[name].index.max().date()),
                "n": int(len(data[name])),
            }
            for name in ("sh", "hs300")
        },
        "audits": {k: {kk: vv for kk, vv in aud.items() if kk != "examples_multi_us"} | {"n_examples_multi_us": len(aud.get("examples_multi_us", []))} for k, aud in audits.items()},
        "audit_examples": {k: aud.get("examples_multi_us", []) for k, aud in audits.items()},
        "first_oos": {
            f"{a}__{b}__{c}__{d}": str(pd.Timestamp(v).date()) for (a, b, c, d), v in first_oos_dates.items()
        },
        "ndx_first_oos_main_sh": {t: (str(ts.date()) if ts is not None else None) for t, ts in ndx_first.items()},
        "prefix_checks": prefix_reports,
        "prefix_all_ok": bool(prefix_reports) and all(r.get("ok") for r in prefix_reports),
        "bh_family_size": int(len(fam)),
        "artifact_sha256": artifact_hashes,
        "formal_model_unchanged": True,
        "note": "ndx.csv is NASDAQ-100, not Nasdaq Composite. C-2026-11-17-c is not tested.",
    }
    (out_dir / "run-metadata.json").write_text(json.dumps(meta, indent=2, default=str) + "\n", encoding="utf-8")
    (HERE / "alignment-audit.json").write_text(
        json.dumps({"audits": audits, "first_oos": meta["first_oos"]}, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    print("wrote", out_dir)
    print("prefix_all_ok", meta["prefix_all_ok"], "bh_family_size", meta["bh_family_size"])


if __name__ == "__main__":
    main()
