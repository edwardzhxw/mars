#!/usr/bin/env python3
# L008: 破近5日低点、以及10:00跌超1%，作为入场硬否决。预先登记见 PREREG.md。
import json, math, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path("/workspace/ashare-sim/learning/exp/L008")
L007 = Path("/workspace/ashare-sim/learning/exp/L007")
L004 = Path("/workspace/ashare-sim/learning/exp/L004")

NEED_BARS = ["10:00", "10:30", "11:00", "11:30", "13:30", "14:00", "14:30", "15:00"]


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def welch_t(a, b):
    if len(a) < 3 or len(b) < 3:
        return float("nan")
    va, vb = st.variance(a), st.variance(b)
    den = math.sqrt(va / len(a) + vb / len(b))
    if den == 0:
        return float("nan")
    return (mean(a) - mean(b)) / den


def winrate(xs):
    return sum(x > 0 for x in xs) / len(xs) if xs else float("nan")


def sd(xs):
    return st.pstdev(xs) if len(xs) > 1 else float("nan")


def _solve_2x2(A, v):
    det = A[0][0] * A[1][1] - A[0][1] * A[1][0]
    if det == 0:
        return float("nan"), float("nan")
    inv = [[A[1][1] / det, -A[0][1] / det], [-A[1][0] / det, A[0][0] / det]]
    return inv[0][0] * v[0] + inv[0][1] * v[1], inv[1][0] * v[0] + inv[1][1] * v[1]


def hac_diff(y, d, lags=10):
    """y = a + b*d + e, Newey-West t on b. d is 0/1 dummy (SAFE=1)."""
    n = len(y)
    if n < lags + 5:
        return {"n": n, "b": float("nan"), "t": float("nan"), "a": float("nan")}
    XTX = [[0.0, 0.0], [0.0, 0.0]]
    XTy = [0.0, 0.0]
    X = []
    for yi, di in zip(y, d):
        xi = [1.0, 1.0 if di else 0.0]
        X.append(xi)
        for i in range(2):
            XTy[i] += xi[i] * yi
            for j in range(2):
                XTX[i][j] += xi[i] * xi[j]
    a, b = _solve_2x2(XTX, XTy)
    e = [yi - (a + b * xi[1]) for yi, xi in zip(y, X)]

    def gamma(l):
        G = [[0.0, 0.0], [0.0, 0.0]]
        for t in range(l, n):
            ut = [e[t] * X[t][0], e[t] * X[t][1]]
            us = [e[t - l] * X[t - l][0], e[t - l] * X[t - l][1]]
            for i in range(2):
                for j in range(2):
                    G[i][j] += ut[i] * us[j]
        for i in range(2):
            for j in range(2):
                G[i][j] /= n
        return G

    S = gamma(0)
    for l in range(1, lags + 1):
        w = 1 - l / (lags + 1)
        G = gamma(l)
        for i in range(2):
            for j in range(2):
                S[i][j] += w * (G[i][j] + G[j][i])
    nS = [[n * S[0][0], n * S[0][1]], [n * S[1][0], n * S[1][1]]]
    det = XTX[0][0] * XTX[1][1] - XTX[0][1] * XTX[1][0]
    if det == 0:
        return {"n": n, "a": a, "b": b, "t": float("nan")}
    inv = [[XTX[1][1] / det, -XTX[0][1] / det], [-XTX[1][0] / det, XTX[0][0] / det]]
    mid = [
        [inv[0][0] * nS[0][0] + inv[0][1] * nS[1][0], inv[0][0] * nS[0][1] + inv[0][1] * nS[1][1]],
        [inv[1][0] * nS[0][0] + inv[1][1] * nS[1][0], inv[1][0] * nS[0][1] + inv[1][1] * nS[1][1]],
    ]
    V = [
        [mid[0][0] * inv[0][0] + mid[0][1] * inv[1][0], mid[0][0] * inv[0][1] + mid[0][1] * inv[1][1]],
        [mid[1][0] * inv[0][0] + mid[1][1] * inv[1][0], mid[1][0] * inv[0][1] + mid[1][1] * inv[1][1]],
    ]
    se_b = math.sqrt(V[1][1]) if V[1][1] > 0 else float("nan")
    t = b / se_b if se_b and se_b == se_b else float("nan")
    return {"n": n, "a": a, "b": b, "se": se_b, "t": t, "lags": lags}


def fmt_pct(x, digits=3):
    if x is None or x != x:
        return "NA"
    return f"{x * 100:.{digits}f}%"


def fmt_t(x):
    if x is None or x != x:
        return "NA"
    return f"{x:.2f}"


def bars_by_day(rows):
    days = defaultdict(dict)
    for r in rows:
        t = r["day"]
        day, _, clock = t.partition(" ")
        clock = clock[:5]
        days[day][clock] = {
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        }
    return days


def merge_m30(old_path, new_path, out_path):
    old = json.loads(Path(old_path).read_text())
    new = json.loads(Path(new_path).read_text())
    by = {r["day"]: r for r in old}
    added = 0
    for r in new:
        if r["day"] not in by:
            by[r["day"]] = r
            added += 1
    merged = [by[k] for k in sorted(by)]
    Path(out_path).write_text(json.dumps(merged, ensure_ascii=False))
    return merged, added


def load_m30_rows(path, n_lookback=10):
    rows = json.loads(Path(path).read_text())
    days = bars_by_day(rows)
    order = sorted(days)
    # daily low from all 8 bars
    day_low = {}
    day_close = {}
    complete = []
    for d in order:
        bars = days[d]
        if any(k not in bars for k in NEED_BARS):
            continue
        day_low[d] = min(bars[k]["low"] for k in NEED_BARS)
        day_close[d] = bars["15:00"]["close"]
        complete.append(d)

    out = []
    for i, d in enumerate(complete):
        if i == 0:
            continue
        prev = complete[i - 1]
        bars = days[d]
        b0 = bars["10:00"]
        rec = {
            "date": d,
            "prev_close": days[prev]["15:00"]["close"],
            "p_open": b0["open"],
            "p_1000": b0["close"],
            "p_low30": b0["low"],
            "p_close": bars["15:00"]["close"],
            "day_low": day_low[d],
        }
        rec["r_rest"] = rec["p_close"] / rec["p_1000"] - 1
        rec["r_first"] = rec["p_1000"] / rec["prev_close"] - 1
        # prev N lows need i>=N
        for n in (1, 5, 10):
            if i >= n:
                rec[f"prev_{n}_low"] = min(day_low[complete[i - k]] for k in range(1, n + 1))
                rec[f"BREAK{n}"] = rec["p_low30"] < rec[f"prev_{n}_low"]
            else:
                rec[f"prev_{n}_low"] = None
                rec[f"BREAK{n}"] = None
        rec["DROP1"] = rec["p_1000"] < rec["prev_close"] * 0.99
        rec["SAFE5"] = (not rec["BREAK5"]) if rec["BREAK5"] is not None else None
        rec["SAFE1"] = not rec["DROP1"]
        rec["SAFE10"] = (not rec["BREAK10"]) if rec["BREAK10"] is not None else None
        rec["SAFE_B1"] = (not rec["BREAK1"]) if rec["BREAK1"] is not None else None
        out.append(rec)

    dates = [r["date"] for r in out]
    by = {r["date"]: r for r in out}
    for i, r in enumerate(out):
        j = i + 10
        if j < len(dates):
            r["r_10d"] = by[dates[j]]["p_close"] / r["p_1000"] - 1
            r["exit_10d"] = dates[j]
        else:
            r["r_10d"] = None
            r["exit_10d"] = None
    return out


def load_daily_ma60_from_daily(daily_rows):
    closes = []
    out = {}
    for r in daily_rows:
        d, o, h, l, c = r
        closes.append(c)
        if len(closes) >= 60:
            out[d] = c < sum(closes[-60:]) / 60
        else:
            out[d] = None
    return out


def splice_daily():
    """L004 [date,[open,close,high,low]] + sina daily. Report overlap quality."""
    l004 = json.loads((L004 / "hs300_daily.json").read_text())
    sina = json.loads((ROOT / "sina_d_sh000300.json").read_text())
    lmap = {}
    for row in l004:
        d, oc = row[0], row[1]
        lmap[d] = {"open": float(oc[0]), "close": float(oc[1]), "high": float(oc[2]), "low": float(oc[3])}
    smap = {}
    for r in sina:
        d = r["day"][:10]
        smap[d] = {
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        }
    overlap = sorted(set(lmap) & set(smap))
    bad = []
    maxrel = 0.0
    for d in overlap:
        a, b = lmap[d], smap[d]
        for k in ("open", "close", "high", "low"):
            if a[k] == 0:
                continue
            rel = abs(a[k] - b[k]) / abs(a[k])
            if rel > maxrel:
                maxrel = rel
            if rel > 0.0005:
                bad.append((d, k, a[k], b[k], rel))
    # splice: L004 only before sina start, then sina
    sina_start = min(smap)
    dates = sorted(set(d for d in lmap if d < sina_start) | set(smap))
    rows = []
    source = {}
    for d in dates:
        if d < sina_start:
            x = lmap[d]
            source[d] = "L004"
        else:
            x = smap[d]
            source[d] = "sina"
        rows.append((d, x["open"], x["high"], x["low"], x["close"]))
    meta = {
        "overlap_n": len(overlap),
        "overlap_from": overlap[0] if overlap else None,
        "overlap_to": overlap[-1] if overlap else None,
        "max_rel_err": maxrel,
        "n_bad_gt_5bp": len(bad),
        "sina_start": sina_start,
        "n_l004_prefix": sum(1 for d in dates if source[d] == "L004"),
        "n_total": len(rows),
        "first": rows[0][0],
        "last": rows[-1][0],
    }
    return rows, meta


def attach_ma60(m30_rows, daily_rows):
    ma = load_daily_ma60_from_daily(daily_rows)
    for r in m30_rows:
        r["DOWN"] = ma.get(r["date"])
    return ma


def group_compare(rows, safe_flag, ret_key):
    # safe_flag True = SAFE group
    usable = [r for r in rows if r.get(safe_flag) is not None and r.get(ret_key) is not None]
    a = [r[ret_key] for r in usable if r[safe_flag]]
    b = [r[ret_key] for r in usable if not r[safe_flag]]
    d = [1 if r[safe_flag] else 0 for r in usable]
    y = [r[ret_key] for r in usable]
    hac = hac_diff(y, d, lags=10) if ret_key == "r_10d" else None
    # non-overlapping 10-day periods from first usable
    # use original date order of usable
    non_a, non_b = [], []
    i = 0
    while i < len(usable):
        r = usable[i]
        if r[safe_flag]:
            non_a.append(r[ret_key])
        else:
            non_b.append(r[ret_key])
        i += 10
    out = {
        "flag": safe_flag,
        "ret": ret_key,
        "n_safe": len(a),
        "n_veto": len(b),
        "mean_safe": mean(a),
        "mean_veto": mean(b),
        "diff": (mean(a) - mean(b)) if a and b else float("nan"),
        "sd_safe": sd(a),
        "sd_veto": sd(b),
        "win_safe": winrate(a),
        "win_veto": winrate(b),
        "welch_t": welch_t(a, b),
        "low_power": (len(b) < 20) or (len(a) < 20),
        "n_non_safe": len(non_a),
        "n_non_veto": len(non_b),
        "mean_non_safe": mean(non_a),
        "mean_non_veto": mean(non_b),
        "diff_non": (mean(non_a) - mean(non_b)) if non_a and non_b else float("nan"),
        "welch_t_non": welch_t(non_a, non_b),
        "low_power_non": (len(non_b) < 8) or (len(non_a) < 8),
    }
    if hac is not None:
        out["hac_b"] = hac["b"]
        out["hac_t"] = hac["t"]
        out["hac_n"] = hac["n"]
    return out


def path_stats(rows, safe_flag, ret_key, cost=0.0, step=1):
    """Only trade on SAFE days; vs always trade. cost is round-trip subtracted when a trade occurs.
    For overlapping 10-day returns, pass step=10 so the path is non-overlapping (same as L007)."""
    usable = [r for r in rows if r.get(safe_flag) is not None and r.get(ret_key) is not None]
    if step > 1:
        usable = usable[::step]
    if not usable:
        return {}

    def cum_dd(rets):
        eq, peak, maxdd = 1.0, 1.0, 0.0
        for x in rets:
            eq *= 1 + x
            if eq > peak:
                peak = eq
            dd = eq / peak - 1
            if dd < maxdd:
                maxdd = dd
        return eq - 1, maxdd, len(rets)

    always = [r[ret_key] - cost for r in usable]
    gated = [(r[ret_key] - cost) if r[safe_flag] else 0.0 for r in usable]
    a_c, a_dd, n = cum_dd(always)
    g_c, g_dd, _ = cum_dd(gated)
    n_traded = sum(1 for r in usable if r[safe_flag])
    return {
        "n_periods": n,
        "n_traded": n_traded,
        "always_cum": a_c,
        "always_maxdd": a_dd,
        "gated_cum": g_c,
        "gated_maxdd": g_dd,
        "cost": cost,
        "ret": ret_key,
        "flag": safe_flag,
    }


def fmt_cmp(title, s):
    lines = [f"### {title}"]
    lines.append(
        f"- 重叠：SAFE n={s['n_safe']} 均值 {fmt_pct(s['mean_safe'])} 胜率 {fmt_pct(s['win_safe'], 1)} sd {fmt_pct(s['sd_safe'])}；"
        f"否决 n={s['n_veto']} 均值 {fmt_pct(s['mean_veto'])} 胜率 {fmt_pct(s['win_veto'], 1)} sd {fmt_pct(s['sd_veto'])}；"
        f"差 {fmt_pct(s['diff'])}，Welch t={fmt_t(s['welch_t'])}"
        + (f"，HAC t={fmt_t(s.get('hac_t'))}（b={fmt_pct(s.get('hac_b'))}，n={s.get('hac_n')}）" if "hac_t" in s else "")
        + ("；【低功效：否决或SAFE组 n<20】" if s["low_power"] else "")
    )
    lines.append(
        f"- 不重叠10日：SAFE {s['n_non_safe']} 期均值 {fmt_pct(s['mean_non_safe'])}；"
        f"否决 {s['n_non_veto']} 期均值 {fmt_pct(s['mean_non_veto'])}；"
        f"差 {fmt_pct(s['diff_non'])}，Welch t={fmt_t(s['welch_t_non'])}"
        + ("；【低功效：任一组期数<8】" if s["low_power_non"] else "")
    )
    return lines


def fmt_path(p, label):
    if not p:
        return [f"- {label}：无"]
    return [
        f"- {label}：共 {p['n_periods']} 期、闸门入场 {p['n_traded']} 期；"
        f"每天都买累计 {fmt_pct(p['always_cum'])}、最大回撤 {fmt_pct(p['always_maxdd'])}；"
        f"仅SAFE买累计 {fmt_pct(p['gated_cum'])}、最大回撤 {fmt_pct(p['gated_maxdd'])}"
        + (f"（已扣往返 {p['cost']*100:.2f}%）" if p["cost"] else "（指数不含费）")
    ]


def run_m30(name, rows, costs=(0.0,)):
    lines = [f"## {name}", f"可用日（有昨收）{len(rows)}，区间 {rows[0]['date']} 至 {rows[-1]['date']}"]
    # need BREAK5 defined
    rows5 = [r for r in rows if r["BREAK5"] is not None]
    lines.append(f"可计算 BREAK5 的天数 {len(rows5)}（需满 5 个交易日回看）")
    payload = {"n": len(rows), "n5": len(rows5), "start": rows[0]["date"], "end": rows[-1]["date"]}

    tests = [
        ("BREAK5 / SAFE5（主检验一）", "SAFE5", rows5),
        ("DROP1 / SAFE1（主检验二）", "SAFE1", rows),
        ("BREAK1 / SAFE_B1（稳健性）", "SAFE_B1", [r for r in rows if r["BREAK1"] is not None]),
        ("BREAK10 / SAFE10（稳健性）", "SAFE10", [r for r in rows if r["BREAK10"] is not None]),
    ]
    payload["tests"] = {}
    for title, flag, subset in tests:
        lines.append(f"## {title}" if title.startswith("BREAK5") or title.startswith("DROP1") else f"## {title}")
        # count
        n_v = sum(1 for r in subset if r[flag] is False)
        n_s = sum(1 for r in subset if r[flag] is True)
        lines.append(f"- 信号计数：SAFE {n_s} 日，否决 {n_v} 日（占比 {fmt_pct(n_v / len(subset) if subset else float('nan'), 1)}）")
        m1 = group_compare(subset, flag, "r_rest")
        m2 = group_compare(subset, flag, "r_10d")
        lines.append("#### M1 10:00→收盘")
        lines.extend(fmt_cmp("M1", m1))
        lines.append("#### M2 10:00→t+10 收盘")
        lines.extend(fmt_cmp("M2", m2))
        payload["tests"][flag] = {"m1": m1, "m2": m2, "n_safe": n_s, "n_veto": n_v}
        for cost in costs:
            p1 = path_stats(subset, flag, "r_rest", cost=cost)
            p2 = path_stats([r for r in subset if r["r_10d"] is not None], flag, "r_10d", cost=cost, step=10)
            tag = f"路径 cost={cost}"
            lines.append("#### 经济意义（描述，非门槛）")
            lines.extend(fmt_path(p1, f"同日剩余 {tag}"))
            lines.extend(fmt_path(p2, f"10日 {tag}"))
            payload["tests"][flag].setdefault("paths", []).append({"cost": cost, "rest": p1, "d10": p2})

    # exploration: DOWN slice for main flags
    down = [r for r in rows5 if r.get("DOWN") is True]
    up = [r for r in rows5 if r.get("DOWN") is False]
    if not down and not up:
        lines.append("## 探索：MA60 上下切片（不作采纳依据）")
        lines.append("- 本系列未挂沪深300 MA60，不切片。")
        payload["explore_ma60"] = None
        return lines, payload
    lines.append("## 探索：MA60 上下切片（不作采纳依据）")
    lines.append(f"- DOWN 日 {len(down)}，UP 日 {len(up)}（MA60 用当日收盘，与 L004/L007 相同，不是 10:00 可知）")
    payload["explore_ma60"] = {}
    for lab, subset in (("DOWN", down), ("UP", up)):
        for flag in ("SAFE5", "SAFE1"):
            sub = [r for r in subset if r.get(flag) is not None]
            if flag == "SAFE1":
                # DOWN/UP slices were from rows5; for DROP1 use same day subset
                pass
            m1 = group_compare(sub, flag, "r_rest")
            m2 = group_compare(sub, flag, "r_10d")
            lines.append(f"- {lab} × {flag}：M1 差 {fmt_pct(m1['diff'])} Welch t={fmt_t(m1['welch_t'])}（否决 n={m1['n_veto']}）；"
                         f"M2 差 {fmt_pct(m2['diff'])} HAC t={fmt_t(m2.get('hac_t'))}（否决 n={m2['n_veto']}）"
                         + ("【低功效】" if m1["low_power"] or m2["low_power"] else ""))
            payload["explore_ma60"][f"{lab}_{flag}"] = {"m1": m1, "m2": m2}
    return lines, payload


def load_daily_rows_for_test(daily):
    """daily: list of (date, open, high, low, close)"""
    out = []
    for i, row in enumerate(daily):
        d, o, h, l, c = row
        rec = {"date": d, "open": o, "high": h, "low": l, "close": c}
        if i >= 5:
            rec["prev_5_low"] = min(daily[i - k][3] for k in range(1, 6))
            rec["OPEN_BREAK5"] = o < rec["prev_5_low"]
        else:
            rec["prev_5_low"] = None
            rec["OPEN_BREAK5"] = None
        if i >= 6:
            rec["yest_prev_5_low"] = min(daily[i - 1 - k][3] for k in range(1, 6))  # lows of t-6..t-2
            rec["YEST_BREAK5"] = daily[i - 1][3] < rec["yest_prev_5_low"]
        else:
            rec["yest_prev_5_low"] = None
            rec["YEST_BREAK5"] = None
        rec["SAFE_OPEN5"] = (not rec["OPEN_BREAK5"]) if rec["OPEN_BREAK5"] is not None else None
        rec["SAFE_YEST5"] = (not rec["YEST_BREAK5"]) if rec["YEST_BREAK5"] is not None else None
        rec["r_day"] = c / o - 1 if o else None
        out.append(rec)
    by = {r["date"]: r for r in out}
    dates = [r["date"] for r in out]
    for i, r in enumerate(out):
        j = i + 10
        if j < len(dates) and r["open"]:
            r["r_10d"] = by[dates[j]]["close"] / r["open"] - 1
        else:
            r["r_10d"] = None
    return out


def run_daily(daily_rows, meta):
    rows = load_daily_rows_for_test(daily_rows)
    lines = [
        "## 长样本日K稳健性（不是主检验）",
        f"- 拼接：{meta['first']} 至 {meta['last']}，共 {meta['n_total']} 日；"
        f"L004 前缀 {meta['n_l004_prefix']} 日（{meta['first']} 至新浪起始日前）；"
        f"新浪自 {meta['sina_start']}。重叠 {meta['overlap_n']} 日（{meta['overlap_from']}–{meta['overlap_to']}），"
        f"最大相对误差 {meta['max_rel_err']*100:.4f}% ，超过 0.05% 的字段 {meta['n_bad_gt_5bp']} 个。",
    ]
    payload = {"meta": meta, "tests": {}}
    if meta["n_bad_gt_5bp"] > 0:
        lines.append("- 重叠误差超过登记阈值，按预先登记不使用长样本。")
        return lines, payload

    periods = [
        ("全样本", None, None),
        ("2005–2015", "2005-01-01", "2015-12-31"),
        ("2016–2023", "2016-01-01", "2023-12-31"),
        ("2024 至样本末", "2024-01-01", "2099-12-31"),
    ]
    for flag, title in (("SAFE_OPEN5", "OPEN_BREAK5（开盘已低于近5日低点）"), ("SAFE_YEST5", "YEST_BREAK5（昨日已破当时近5日低点）")):
        lines.append(f"### {title}")
        payload["tests"][flag] = {}
        base = [r for r in rows if r[flag] is not None]
        for pname, a, b in periods:
            sub = [r for r in base if (a is None or a <= r["date"] <= b)]
            n_v = sum(1 for r in sub if r[flag] is False)
            n_s = sum(1 for r in sub if r[flag] is True)
            m_day = group_compare(sub, flag, "r_day")
            m2 = group_compare(sub, flag, "r_10d")
            lines.append(
                f"- {pname}：SAFE {n_s} / 否决 {n_v}（{fmt_pct(n_v / len(sub) if sub else float('nan'), 1)}）；"
                f"当日开→收 差 {fmt_pct(m_day['diff'])} Welch t={fmt_t(m_day['welch_t'])}；"
                f"10日 差 {fmt_pct(m2['diff'])} HAC t={fmt_t(m2.get('hac_t'))} Welch t={fmt_t(m2['welch_t'])}"
                f"（否决 n_10d={m2['n_veto']}）"
                + ("【低功效】" if m2["low_power"] else "")
            )
            p = path_stats([r for r in sub if r["r_10d"] is not None], flag, "r_10d", cost=0.0, step=10)
            lines.extend(fmt_path(p, f"{pname} 10日路径"))
            payload["tests"][flag][pname] = {"m_day": m_day, "m2": m2, "path": p, "n_safe": n_s, "n_veto": n_v}
    return lines, payload


def describe_1119(rows):
    hit = next((r for r in rows if r["date"] == "2026-11-19"), None)
    if not hit:
        return ["## 2026-11-19 描述：主样本中没有这一天"], None
    lines = [
        "## 2026-11-19 单日核对（描述，不外推）",
        f"- 昨收 {hit['prev_close']:.3f}，开 {hit['p_open']:.3f}，10:00 收 {hit['p_1000']:.3f}（相对昨收 {fmt_pct(hit['r_first'])}），"
        f"前30分钟最低 {hit['p_low30']:.3f}，全日最低 {hit['day_low']:.3f}，收盘 {hit['p_close']:.3f}，r_rest={fmt_pct(hit['r_rest'])}",
        f"- prev_5_low={hit['prev_5_low']:.3f}，BREAK5={hit['BREAK5']}；"
        f"prev_1_low={hit['prev_1_low']:.3f}，BREAK1={hit['BREAK1']}；"
        f"prev_10_low={hit.get('prev_10_low')}，BREAK10={hit['BREAK10']}；DROP1={hit['DROP1']}",
    ]
    return lines, hit


def main():
    # prepare data files in L008
    merges = {
        "sina_m30_sh000300.json": (L007 / "sina_m30_sh000300.json", Path("/tmp/l008_m30_000300.json")),
        "sina_m30_sh000905.json": (L007 / "sina_m30_sh000905.json", Path("/tmp/l008_m30_000905.json")),
        "sina_m30_sh510300.json": (L007 / "sina_m30_sh510300.json", Path("/tmp/l008_m30_510300.json")),
    }
    # daily: copy newly fetched sina daily (2006-04-24..2026-11-19)
    import shutil
    shutil.copy("/tmp/l008_d_000300.json", ROOT / "sina_d_sh000300.json")
    add_info = {}
    for name, (old, new) in merges.items():
        _, added = merge_m30(old, new, ROOT / name)
        add_info[name] = added

    daily, meta = splice_daily()
    (ROOT / "daily_splice_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    all_lines = [
        "# L008 检验结果（2026-11-19 18:22 预先登记之后运行；登记见 PREREG.md）",
        "",
        f"- 30分钟数据：在 L007 文件上合并新浪新取区间，000300 新增 {add_info['sina_m30_sh000300.json']} 根，"
        f"000905 新增 {add_info['sina_m30_sh000905.json']} 根，510300 新增 {add_info['sina_m30_sh510300.json']} 根。",
    ]
    all_payload = {"merge_added": add_info, "daily_meta": meta}

    # main 000300
    rows300 = load_m30_rows(ROOT / "sina_m30_sh000300.json")
    attach_ma60(rows300, daily)
    # data quality 11-19 vs tencent notes
    hit = next((r for r in rows300 if r["date"] == "2026-11-19"), None)
    if hit:
        ok = (
            abs(hit["p_open"] - 3972.43) < 0.02
            and abs(hit["p_1000"] - 3947.08) < 0.02
            and abs(hit["p_low30"] - 3941.87) < 0.02
            and abs(hit["p_close"] - 3984.84) < 0.02
            and abs(hit["day_low"] - 3937.75) < 0.02
        )
        all_lines.append(
            f"- 11-19 质量核对（腾讯复盘）：开 {hit['p_open']:.3f}、10:00收 {hit['p_1000']:.3f}、"
            f"30分钟低 {hit['p_low30']:.3f}、全日低 {hit['day_low']:.3f}、收 {hit['p_close']:.3f} → "
            + ("与 notes 一致，纳入主样本。" if ok else "与 notes 不一致，按登记主样本应止于 11-18。")
        )
        all_payload["q_1119"] = {
            "ok": ok,
            "p_open": hit["p_open"],
            "p_1000": hit["p_1000"],
            "p_low30": hit["p_low30"],
            "day_low": hit["day_low"],
            "p_close": hit["p_close"],
        }
        if not ok:
            rows300 = [r for r in rows300 if r["date"] <= "2026-11-18"]
    else:
        all_lines.append("- 未取到 11-19 的 30 分钟完整日，主样本止于既有最后一日。")

    all_lines.append("")
    lines, payload = run_m30("沪深300 sh000300（主检验）", rows300, costs=(0.0,))
    all_lines.extend(lines)
    d1119, hitrec = describe_1119(rows300)
    all_lines.append("")
    all_lines.extend(d1119)
    all_payload["csi300"] = payload
    all_payload["day_1119"] = hitrec

    rows905 = load_m30_rows(ROOT / "sina_m30_sh000905.json")
    lines, payload = run_m30("中证500 sh000905（稳健性）", rows905, costs=(0.0,))
    all_lines.append("")
    all_lines.extend(lines)
    all_payload["csi500"] = payload

    rows300etf = load_m30_rows(ROOT / "sina_m30_sh510300.json")
    lines, payload = run_m30("沪深300ETF 510300（稳健性，含费）", rows300etf, costs=(0.001, 0.0035))
    all_lines.append("")
    all_lines.extend(lines)
    all_payload["etf510300"] = payload

    lines, payload = run_daily(daily, meta)
    all_lines.append("")
    all_lines.extend(lines)
    all_payload["daily"] = payload

    def clean(o):
        if isinstance(o, float):
            return None if o != o else o
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        return o

    text = "\n".join(all_lines) + "\n"
    (ROOT / "bt_veto.txt").write_text(text)
    (ROOT / "bt_veto.json").write_text(json.dumps(clean(all_payload), ensure_ascii=False, indent=2))
    print(text)


if __name__ == "__main__":
    main()
