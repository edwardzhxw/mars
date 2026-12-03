# -*- coding: utf-8 -*-
"""Compare official shift(1) regimes with release-calendar point-in-time labels."""
from __future__ import annotations

import json
import re
from datetime import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RESULTS = HERE / "results"
CUTOFF = pd.Timestamp("2026-11-10")
CLOSE = time(15, 0)
CLOCK_MAP = {"增长↑通胀↓": "复苏", "增长↑通胀↑": "过热", "增长↓通胀↑": "滞胀", "增长↓通胀↓": "衰退"}
PRIMARY_START = pd.Timestamp("2013-01-04")


def load_nbs():
    df = pd.read_csv(RESULTS / "nbs_planned_release_calendar.csv")
    if "parse_error" in df.columns:
        df = df[df["parse_error"].isna()].copy()
    df["reference_month"] = pd.PeriodIndex(df["reference_month"], freq="M")
    df["release_ts"] = pd.to_datetime(df["release_date"] + " " + df["release_time"])
    return df


def load_pboc():
    raw = pd.read_csv(RESULTS / "pboc_list_releases.csv")
    rows = []
    for r in raw.itertuples(index=False):
        ref = None
        rule = None
        title = str(r.title)
        if getattr(r, "kind", None) == "monthly_financial_statistics" and pd.notna(r.reference_month):
            ref = pd.Period(r.reference_month, "M")
            rule = "title_YYYY年M月"
        else:
            m = re.fullmatch(r"(\d{4})年一季度金融统计数据报告", title)
            if m:
                ref = pd.Period("%s-03" % m.group(1), "M"); rule = "title_Q1_as_March"
            m = re.fullmatch(r"(\d{4})年上半年金融统计数据报告", title)
            if m:
                ref = pd.Period("%s-06" % m.group(1), "M"); rule = "title_H1_as_June"
            m = re.fullmatch(r"(\d{4})年前三季度金融统计数据报告", title)
            if m:
                ref = pd.Period("%s-09" % m.group(1), "M"); rule = "title_Q3_as_September"
            m = re.fullmatch(r"(\d{4})年金融统计数据报告", title)
            if m:
                ref = pd.Period("%s-12" % m.group(1), "M"); rule = "title_annual_as_December"
        if ref is None:
            continue
        rows.append({
            "series": "loans_m2",
            "title": title,
            "reference_month": ref,
            "release_date": r.release_date,
            "release_time": r.release_time,
            "release_ts": pd.Timestamp("%s %s" % (r.release_date, r.release_time)),
            "mapping_rule": rule,
            "time_assumption": getattr(r, "time_assumption", ""),
        })
    df = pd.DataFrame(rows)
    # if both monthly and quarterly titles exist for same month, keep earlier release
    df = df.sort_values(["reference_month", "release_ts"]).drop_duplicates("reference_month", keep="first")
    return df


def available_from_close(release_ts, trading_days):
    """First trading-day close at which a release is usable.

    Pre-registered: if official time is before 15:00, usable at that day's close
    when the date is a session; otherwise the next session close.
    If official time is 15:00 or later, usable only at the next session close.
    """
    d = pd.Timestamp(release_ts.date())
    tm = release_ts.time()
    idx = trading_days
    if tm < CLOSE:
        # same day if trading day, else next
        pos = idx.searchsorted(d, side="left")
        if pos < len(idx) and idx[pos] == d:
            return d
        if pos < len(idx):
            return idx[pos]
        return pd.NaT
    else:
        pos = idx.searchsorted(d, side="right")
        if pos < len(idx):
            return idx[pos]
        return pd.NaT


def build_availability(cal, trading_days):
    """reference_month -> first usable trading close."""
    out = {}
    for r in cal.itertuples(index=False):
        av = available_from_close(r.release_ts, trading_days)
        out[r.reference_month] = av
    return out


def last_available(avail, t):
    last = None
    for m in sorted(avail):
        av = avail[m]
        if pd.isna(av):
            continue
        if av <= t:
            last = m
        else:
            break
    return last


def clock_from_parts(growth_month, infl_month, panel):
    if growth_month is None or infl_month is None:
        return None, None, None
    if growth_month not in panel.index or infl_month not in panel.index:
        return None, None, None
    g = panel.at[growth_month, "growth"]
    inf = panel.at[infl_month, "infl"]
    if pd.isna(g) or pd.isna(inf):
        return None, None, None
    label = CLOCK_MAP.get("%s%s" % (g, inf))
    return label, g, inf


def mc_from_parts(money_month, credit_month, panel):
    if money_month is None or credit_month is None:
        return None, None, None
    if money_month not in panel.index or credit_month not in panel.index:
        return None, None, None
    money = panel.at[money_month, "money"]
    credit = panel.at[credit_month, "credit"]
    if pd.isna(money) or pd.isna(credit):
        return None, None, None
    return "%s%s" % (money, credit), money, credit


def summarize(mask, col_a, col_b, prefix):
    sub_a = col_a[mask]
    sub_b = col_b[mask]
    both = sub_a.notna() & sub_b.notna()
    n = int(both.sum())
    disagree = int((both & (sub_a != sub_b)).sum())
    return {
        "%s_n" % prefix: n,
        "%s_disagree" % prefix: disagree,
        "%s_disagree_rate" % prefix: (disagree / n) if n else None,
    }


def main():
    RESULTS.mkdir(exist_ok=True)
    nbs = load_nbs()
    pboc = load_pboc()
    pboc.to_csv(RESULTS / "pboc_mapped_loans_m2_releases.csv", index=False)

    panel = pd.read_csv(ROOT / "backtest/results/monthly_panel.csv")
    panel["p"] = pd.PeriodIndex(panel["p"], freq="M")
    panel = panel.set_index("p").sort_index()

    daily = pd.read_csv(ROOT / "backtest/results/daily_panel.csv", parse_dates=["date"])
    daily = daily[daily["date"] <= CUTOFF].copy()
    trading_days = pd.DatetimeIndex(daily["date"].sort_values().unique())

    pmi_cal = nbs[nbs.series == "pmi"].copy()
    ppi_cal = nbs[nbs.series == "ppi"].copy()
    cpi_cal = nbs[nbs.series == "cpi"].copy()
    ip_cal = nbs[nbs.series == "ip"].copy()

    pmi_av = build_availability(pmi_cal, trading_days)
    ppi_av = build_availability(ppi_cal, trading_days)
    cpi_av = build_availability(cpi_cal, trading_days)
    ip_av = build_availability(ip_cal, trading_days)
    loans_av = build_availability(pboc, trading_days)

    # coverage gaps
    pmi_months = set(pmi_cal.reference_month)
    ppi_months = set(ppi_cal.reference_month)
    loan_months = set(pboc.reference_month)

    rows = []
    for t in trading_days:
        if t < PRIMARY_START:
            # still compute from 2011 if wanted; primary filter later
            pass
        T = t.to_period("M")
        Tm1 = T - 1
        shift_clock = panel.at[Tm1, "clock"] if Tm1 in panel.index else None
        shift_mc = panel.at[Tm1, "mc_regime"] if Tm1 in panel.index else None

        last_pmi = last_available(pmi_av, t)
        last_ppi = last_available(ppi_av, t)
        last_cpi = last_available(cpi_av, t)
        last_ip = last_available(ip_av, t)
        last_loans = last_available(loans_av, t)

        pmi_Tm1_ready = (Tm1 in pmi_av) and pd.notna(pmi_av.get(Tm1)) and pmi_av[Tm1] <= t
        ppi_Tm1_ready = (Tm1 in ppi_av) and pd.notna(ppi_av.get(Tm1)) and ppi_av[Tm1] <= t
        loans_Tm1_ready = (Tm1 in loans_av) and pd.notna(loans_av.get(Tm1)) and loans_av[Tm1] <= t
        # money of T-1 is known from last session of T-1
        last_sess_Tm1 = trading_days[trading_days.to_period("M") == Tm1]
        money_Tm1_ready = (len(last_sess_Tm1) > 0) and (t >= last_sess_Tm1[-1])

        clock_ready = bool(pmi_Tm1_ready and ppi_Tm1_ready)
        mc_ready = bool(money_Tm1_ready and loans_Tm1_ready)

        mixed_clock, mixed_g, mixed_i = clock_from_parts(last_pmi, last_ppi, panel)
        # complete-label: latest month with both legs available
        complete_m = None
        for m in sorted(set(pmi_av) & set(ppi_av), reverse=True):
            if m in pmi_av and m in ppi_av and pd.notna(pmi_av[m]) and pd.notna(ppi_av[m]) and pmi_av[m] <= t and ppi_av[m] <= t:
                complete_m = m
                break
        complete_clock, _, _ = clock_from_parts(complete_m, complete_m, panel)

        mixed_mc, _, _ = mc_from_parts(Tm1 if money_Tm1_ready else (T - 2), last_loans, panel)
        complete_credit_m = last_loans  # credit availability binds
        complete_mc, _, _ = mc_from_parts(
            complete_credit_m if (complete_credit_m is not None and money_Tm1_ready) else complete_credit_m,
            complete_credit_m,
            panel,
        )

        # unlagged PMI at month-end origins
        last_sess_T = trading_days[trading_days.to_period("M") == T]
        is_month_end = len(last_sess_T) > 0 and t == last_sess_T[-1]
        pmi_T_ready = (T in pmi_av) and pd.notna(pmi_av.get(T)) and pmi_av[T] <= t

        rows.append({
            "date": t.date().isoformat(),
            "month": str(T),
            "is_friday": bool(t.weekday() == 4),
            "is_month_end": bool(is_month_end),
            "dom": int(t.day),
            "week_of_month": int((t.day - 1) // 7 + 1),
            "shift1_clock": shift_clock,
            "shift1_mc": shift_mc,
            "last_pmi": str(last_pmi) if last_pmi is not None else "",
            "last_ppi": str(last_ppi) if last_ppi is not None else "",
            "last_loans": str(last_loans) if last_loans is not None else "",
            "mixed_clock": mixed_clock,
            "complete_clock": complete_clock,
            "complete_clock_month": str(complete_m) if complete_m is not None else "",
            "mixed_mc": mixed_mc,
            "complete_mc": complete_mc,
            "clock_Tm1_ready": clock_ready,
            "mc_Tm1_ready": mc_ready,
            "pmi_Tm1_ready": bool(pmi_Tm1_ready),
            "ppi_Tm1_ready": bool(ppi_Tm1_ready),
            "loans_Tm1_ready": bool(loans_Tm1_ready),
            "pmi_Tm1_in_calendar": bool(Tm1 in pmi_months),
            "ppi_Tm1_in_calendar": bool(Tm1 in ppi_months),
            "loans_Tm1_in_calendar": bool(Tm1 in loan_months),
            "pmi_T_ready_at_month_end": (bool(pmi_T_ready) if is_month_end else None),
            "clock_lookahead": bool((shift_clock is not None) and (not clock_ready) and (Tm1 in pmi_months) and (Tm1 in ppi_months)),
            "mc_lookahead": bool((shift_mc is not None) and (not mc_ready) and (Tm1 in loan_months)),
            "recession_shift1": bool(shift_clock == "衰退"),
            "recession_early_fire": bool(shift_clock == "衰退" and (Tm1 in pmi_months) and (Tm1 in ppi_months) and (not clock_ready)),
        })

    out = pd.DataFrame(rows)
    out["date"] = pd.to_datetime(out["date"])
    out.to_csv(RESULTS / "daily_point_in_time_regimes.csv", index=False)

    # Primary clock sample: 2013-01-04 to cutoff, T-1 PMI and PPI both on official calendar
    prim = out[(out.date >= PRIMARY_START) & (out.date <= CUTOFF) & out.pmi_Tm1_in_calendar & out.ppi_Tm1_in_calendar].copy()
    friday = prim[prim.is_friday]
    early = prim[prim.dom <= 10]
    late = prim[prim.dom >= 16]
    w1 = prim[prim.week_of_month == 1]
    month_end = out[(out.date >= PRIMARY_START) & (out.date <= CUTOFF) & out.is_month_end]

    def pack(name, df):
        n = len(df)
        la = int(df.clock_lookahead.sum())
        disc_m = int((df.shift1_clock.notna() & df.mixed_clock.notna() & (df.shift1_clock != df.mixed_clock)).sum())
        disc_c = int((df.shift1_clock.notna() & df.complete_clock.notna() & (df.shift1_clock != df.complete_clock)).sum())
        rec_early = int(df.recession_early_fire.sum())
        rec_n = int(df.recession_shift1.sum())
        # among lookahead days, how often labels already differ
        la_df = df[df.clock_lookahead]
        la_disc = int((la_df.shift1_clock.notna() & la_df.mixed_clock.notna() & (la_df.shift1_clock != la_df.mixed_clock)).sum()) if len(la_df) else 0
        return {
            "sample": name,
            "n": n,
            "clock_lookahead_n": la,
            "clock_lookahead_rate": la / n if n else None,
            "mixed_disagree_n": disc_m,
            "mixed_disagree_rate": disc_m / n if n else None,
            "complete_disagree_n": disc_c,
            "complete_disagree_rate": disc_c / n if n else None,
            "lookahead_mixed_disagree_n": la_disc,
            "lookahead_mixed_disagree_rate": la_disc / la if la else None,
            "recession_shift1_n": rec_n,
            "recession_early_fire_n": rec_early,
            "recession_early_fire_rate_among_recession": rec_early / rec_n if rec_n else None,
        }

    clock_summary = pd.DataFrame([
        pack("primary_all_sessions", prim),
        pack("primary_Fridays", friday),
        pack("primary_day_1_to_10", early),
        pack("primary_day_16_plus", late),
        pack("primary_week1", w1),
        pack("2013-2019", prim[prim.date < "2020-01-01"]),
        pack("2020-2026", prim[prim.date >= "2020-01-01"]),
    ])
    clock_summary.to_csv(RESULTS / "clock_shift1_vs_ptv_summary.csv", index=False)

    # MC sample: T-1 loans mapped
    mcp = out[(out.date >= PRIMARY_START) & (out.date <= CUTOFF) & out.loans_Tm1_in_calendar].copy()

    def pack_mc(name, df):
        n = len(df)
        la = int(df.mc_lookahead.sum())
        disc = int((df.shift1_mc.notna() & df.mixed_mc.notna() & (df.shift1_mc != df.mixed_mc)).sum())
        return {
            "sample": name,
            "n": n,
            "mc_lookahead_n": la,
            "mc_lookahead_rate": la / n if n else None,
            "mixed_disagree_n": disc,
            "mixed_disagree_rate": disc / n if n else None,
        }

    mc_summary = pd.DataFrame([
        pack_mc("primary_all_sessions", mcp),
        pack_mc("primary_Fridays", mcp[mcp.is_friday]),
        pack_mc("primary_day_1_to_10", mcp[mcp.dom <= 10]),
        pack_mc("primary_day_16_plus", mcp[mcp.dom >= 16]),
        pack_mc("2013-2019", mcp[mcp.date < "2020-01-01"]),
        pack_mc("2020-2026", mcp[mcp.date >= "2020-01-01"]),
    ])
    mc_summary.to_csv(RESULTS / "mc_shift1_vs_ptv_summary.csv", index=False)

    # Month-end unlagged PMI look-ahead
    me = month_end[month_end.pmi_Tm1_in_calendar | True].copy()
    # need current month PMI in calendar
    me_ok = out[(out.date >= PRIMARY_START) & (out.date <= CUTOFF) & out.is_month_end].copy()
    # attach whether current month PMI is in calendar by last_pmi/month
    pmi_T_in = []
    for r in me_ok.itertuples(index=False):
        T = pd.Period(r.month, "M")
        pmi_T_in.append(T in pmi_months)
    me_ok = me_ok.copy()
    me_ok["pmi_T_in_calendar"] = pmi_T_in
    me_eval = me_ok[me_ok.pmi_T_in_calendar]
    n_me = len(me_eval)
    n_pmi_ready = int(me_eval.pmi_T_ready_at_month_end.fillna(False).sum())
    n_pmi_not = n_me - n_pmi_ready

    # lag tables
    def lag_table(cal, name):
        x = cal.copy()
        x["month_end"] = (pd.to_datetime(x.reference_month.astype(str)) + pd.offsets.MonthEnd(0))
        x["lag_days"] = (x.release_ts.dt.normalize() - x.month_end).dt.days
        # for PMI same-month release, lag_days is 0 or negative? month_end of reference month vs release
        # PMI released last day of same month: lag 0. Released 1st of next: lag 1.
        return {
            "series": name,
            "n": int(len(x)),
            "lag_min": int(x.lag_days.min()) if len(x) else None,
            "lag_p25": float(x.lag_days.quantile(0.25)) if len(x) else None,
            "lag_median": float(x.lag_days.median()) if len(x) else None,
            "lag_p75": float(x.lag_days.quantile(0.75)) if len(x) else None,
            "lag_max": int(x.lag_days.max()) if len(x) else None,
            "release_dom_median": float(x.release_ts.dt.day.median()) if len(x) else None,
        }

    lags = pd.DataFrame([
        lag_table(pmi_cal, "pmi"),
        lag_table(ppi_cal, "ppi"),
        lag_table(cpi_cal, "cpi"),
        lag_table(ip_cal, "ip"),
        lag_table(pboc, "loans_m2"),
    ])
    lags.to_csv(RESULTS / "release_lag_after_reference_month_end.csv", index=False)

    # PBOC gap check after mapping
    if len(pboc):
        allm = pd.period_range(pboc.reference_month.min(), pboc.reference_month.max(), freq="M")
        missing = [str(m) for m in allm if m not in set(pboc.reference_month)]
    else:
        missing = []

    # disagreement examples (lookahead days where mixed clock differs)
    ex = prim[prim.clock_lookahead & prim.shift1_clock.notna() & prim.mixed_clock.notna() & (prim.shift1_clock != prim.mixed_clock)]
    ex[["date","month","shift1_clock","mixed_clock","complete_clock","last_pmi","last_ppi","ppi_Tm1_ready","pmi_Tm1_ready"]].head(30).to_csv(
        RESULTS / "examples_clock_lookahead_disagreement.csv", index=False
    )

    highlights = {
        "cutoff": str(CUTOFF.date()),
        "timezone": "Asia/Shanghai",
        "primary_start": str(PRIMARY_START.date()),
        "nbs_calendar_rows": int(len(nbs)),
        "pmi_years": sorted({int(str(m)[:4]) for m in pmi_months}),
        "ppi_years_present": sorted({int(str(m)[:4]) for m in ppi_months}),
        "ppi_calendar_gap_years": [2010],
        "pboc_mapped_months": int(len(pboc)),
        "pboc_mapped_missing_months": missing,
        "clock_primary": pack("primary_all_sessions", prim),
        "clock_fridays": pack("primary_Fridays", friday),
        "clock_early_month": pack("primary_day_1_to_10", early),
        "clock_late_month": pack("primary_day_16_plus", late),
        "mc_primary": pack_mc("primary_all_sessions", mcp),
        "mc_early_month": pack_mc("primary_day_1_to_10", mcp[mcp.dom <= 10]),
        "month_end_unlagged_pmi": {
            "n_month_end_with_pmi_T_in_calendar": n_me,
            "pmi_T_ready_at_last_session_close": n_pmi_ready,
            "pmi_T_not_ready": n_pmi_not,
            "not_ready_rate": n_pmi_not / n_me if n_me else None,
            "note": "If official PMI is released on a weekend or after the last session close, monthly factor models that use unlagged month-T PMI at month-end close are looking ahead.",
        },
        "lags": lags.to_dict(orient="records"),
        "decision": "This round does not change v1.2 or official probabilities. It measures publication-lag look-ahead in shift(1), not value vintages.",
    }
    (RESULTS / "highlights.json").write_text(json.dumps(highlights, ensure_ascii=False, indent=2, default=str))
    print(json.dumps(highlights, ensure_ascii=False, indent=2, default=str))
    print("\nCLOCK SUMMARY")
    print(clock_summary.to_string(index=False))
    print("\nMC SUMMARY")
    print(mc_summary.to_string(index=False))
    print("\nLAGS")
    print(lags.to_string(index=False))
    print("PBOC missing after map", missing)
    print("month-end PMI not ready", n_pmi_not, "/", n_me)


if __name__ == "__main__":
    main()
