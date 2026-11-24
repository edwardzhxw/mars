#!/usr/bin/env python3
# L010: 隔夜费半/纳指跌超3%且低开30分钟未收复，作为入场组合硬否决。
# 预先登记见同目录 PREREG.md（须先于本脚本写出）。
import json, math, statistics as st
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path("/workspace/ashare-sim/learning/exp/L010")
L008 = Path("/workspace/ashare-sim/learning/exp/L008")
L004 = Path("/workspace/ashare-sim/learning/exp/L004")
ET = ZoneInfo("America/New_York")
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


def load_yahoo(path):
    d = json.loads(Path(path).read_text())
    res = d["chart"]["result"][0]
    ts = res["timestamp"]
    q = res["indicators"]["quote"][0]
    by = {}
    for i, t in enumerate(ts):
        c = q["close"][i]
        if c is None:
            continue
        dt = datetime.fromtimestamp(t, tz=timezone.utc).astimezone(ET)
        by[dt.date().isoformat()] = {
            "date": dt.date().isoformat(),
            "open": q["open"][i],
            "high": q["high"][i],
            "low": q["low"][i],
            "close": c,
        }
    rows = [by[k] for k in sorted(by)]
    for i, r in enumerate(rows):
        if i == 0:
            r["ret"] = None
        else:
            prev = rows[i - 1]["close"]
            r["ret"] = r["close"] / prev - 1 if prev else None
            r["prev_date"] = rows[i - 1]["date"]
            r["prev_close"] = prev
    return rows


def us_lookup(rows):
    """Map China date t -> most recent US session with US date < t."""
    dates = [r["date"] for r in rows]
    by = {r["date"]: r for r in rows}
    def ref(china_date):
        # last US date strictly before china_date
        lo, hi = 0, len(dates)
        while lo < hi:
            mid = (lo + hi) // 2
            if dates[mid] < china_date:
                lo = mid + 1
            else:
                hi = mid
        # dates[lo] is first >= china_date; want lo-1
        j = lo - 1
        if j < 0:
            return None
        r = by[dates[j]]
        if r.get("ret") is None:
            return None
        return r
    return ref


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


def load_m30_rows(path, sox_ref, ixic_ref, ndx_ref):
    rows = json.loads(Path(path).read_text())
    days = bars_by_day(rows)
    order = sorted(days)
    complete = []
    for d in order:
        bars = days[d]
        if any(k not in bars for k in NEED_BARS):
            continue
        complete.append(d)

    out = []
    missing_us = 0
    for i, d in enumerate(complete):
        if i == 0:
            continue
        prev = complete[i - 1]
        bars = days[d]
        b0 = bars["10:00"]
        sox = sox_ref(d)
        ixic = ixic_ref(d)
        ndx = ndx_ref(d)
        if sox is None or ixic is None:
            missing_us += 1
            continue
        rec = {
            "date": d,
            "prev_close": days[prev]["15:00"]["close"],
            "p_open": b0["open"],
            "p_1000": b0["close"],
            "p_low30": b0["low"],
            "p_high30": b0["high"],
            "p_close": bars["15:00"]["close"],
            "us_ref": sox["date"],
            "sox_ret": sox["ret"],
            "ixic_ret": ixic["ret"],
            "ndx_ret": ndx["ret"] if ndx else None,
            "sox_close": sox["close"],
            "ixic_close": ixic["close"],
        }
        rec["r_rest"] = rec["p_close"] / rec["p_1000"] - 1
        rec["r_first"] = rec["p_1000"] / rec["prev_close"] - 1
        rec["GAP"] = rec["p_open"] < rec["prev_close"]
        rec["NOREC"] = rec["p_high30"] < rec["prev_close"]
        rec["NOREC_close"] = rec["p_1000"] < rec["prev_close"]
        rec["US_SOX3"] = rec["sox_ret"] < -0.03
        rec["US_IXIC3"] = rec["ixic_ret"] < -0.03
        rec["US_NDX3"] = (rec["ndx_ret"] < -0.03) if rec["ndx_ret"] is not None else False
        rec["US_DROP3"] = rec["US_SOX3"] or rec["US_IXIC3"]
        rec["US_DROP5"] = rec["sox_ret"] < -0.05 or rec["ixic_ret"] < -0.05
        rec["COMBO"] = rec["US_DROP3"] and rec["GAP"] and rec["NOREC"]
        rec["SAFE"] = not rec["COMBO"]
        rec["COMBO_close"] = rec["US_DROP3"] and rec["GAP"] and rec["NOREC_close"]
        rec["SAFE_close"] = not rec["COMBO_close"]
        rec["COMBO_sox"] = rec["US_SOX3"] and rec["GAP"] and rec["NOREC"]
        rec["SAFE_sox"] = not rec["COMBO_sox"]
        rec["COMBO_ixic"] = rec["US_IXIC3"] and rec["GAP"] and rec["NOREC"]
        rec["SAFE_ixic"] = not rec["COMBO_ixic"]
        rec["COMBO5"] = rec["US_DROP5"] and rec["GAP"] and rec["NOREC"]
        rec["SAFE5pct"] = not rec["COMBO5"]
        rec["SAFE_US"] = not rec["US_DROP3"]
        rec["DROP1"] = rec["p_1000"] < rec["prev_close"] * 0.99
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
    return out, missing_us, complete


def group_compare(rows, safe_flag, ret_key):
    usable = [r for r in rows if r.get(safe_flag) is not None and r.get(ret_key) is not None]
    a = [r[ret_key] for r in usable if r[safe_flag]]
    b = [r[ret_key] for r in usable if not r[safe_flag]]
    d = [1 if r[safe_flag] else 0 for r in usable]
    y = [r[ret_key] for r in usable]
    hac = hac_diff(y, d, lags=10) if ret_key == "r_10d" else None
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


def run_one(name, rows, flag="SAFE", costs=(0.0,)):
    lines = [f"## {name}"]
    if not rows:
        lines.append("无数据")
        return lines, {}
    lines.append(f"可用日（有昨收且有外盘）{len(rows)}，区间 {rows[0]['date']} 至 {rows[-1]['date']}")
    n_combo = sum(1 for r in rows if not r[flag])
    n_us = sum(1 for r in rows if r.get("US_DROP3"))
    n_gap_norec = sum(1 for r in rows if r.get("GAP") and r.get("NOREC"))
    lines.append(
        f"- 信号计数：SAFE {sum(1 for r in rows if r[flag])} 日，否决 {n_combo} 日（占比 {n_combo/len(rows):.1%}）；"
        f"其中 US_DROP3 {n_us} 日，GAP∧NOREC（不论外盘）{n_gap_norec} 日"
    )
    payload = {"n": len(rows), "n_veto": n_combo, "tests": {}}
    for ret, title in (("r_rest", "M1 10:00→收盘"), ("r_10d", "M2 10:00→t+10 收盘")):
        s = group_compare(rows, flag, ret)
        payload["tests"][ret] = s
        lines.append(f"#### {title}")
        lines.extend(fmt_cmp(title.split()[0], s))
    lines.append("#### 经济意义（描述，非门槛）")
    for cost in costs:
        p1 = path_stats(rows, flag, "r_rest", cost=cost, step=1)
        p2 = path_stats(rows, flag, "r_10d", cost=cost, step=10)
        lines.extend(fmt_path(p1, f"同日剩余 路径 cost={cost}"))
        lines.extend(fmt_path(p2, f"10日 路径 cost={cost}"))
        payload.setdefault("paths", []).append({"rest": p1, "d10": p2, "cost": cost})
    return lines, payload


def incremental(rows):
    lines = ["## 增量比较（预先登记 I1 / I2，不作单独采纳依据）"]
    payload = {}
    # I1: SAFE_US = not US_DROP3
    lines.append("### I1 只看 US_DROP3（忽略第二腿）")
    p = {}
    for ret, title in (("r_rest", "M1"), ("r_10d", "M2")):
        s = group_compare(rows, "SAFE_US", ret)
        p[ret] = s
        lines.extend(fmt_cmp(title, s))
    payload["I1"] = p

    # I2: among US_DROP3, compare GAP∧NOREC vs not
    sub = []
    for r in rows:
        if not r["US_DROP3"]:
            continue
        q = dict(r)
        q["SAFE_LEG2"] = not (r["GAP"] and r["NOREC"])
        sub.append(q)
    lines.append(f"### I2 仅在 US_DROP3 日里比较第二腿（n={len(sub)}）")
    p2 = {}
    if sub:
        for ret, title in (("r_rest", "M1"), ("r_10d", "M2")):
            s = group_compare(sub, "SAFE_LEG2", ret)
            p2[ret] = s
            lines.extend(fmt_cmp(title, s))
    else:
        lines.append("无 US_DROP3 日")
    payload["I2"] = p2
    return lines, payload


def describe_days(rows, dates):
    by = {r["date"]: r for r in rows}
    lines = ["## 指定交易日机械定义核对（描述，不外推）"]
    for d in dates:
        r = by.get(d)
        if not r:
            lines.append(f"- {d}：主样本中无此日")
            continue
        lines.append(
            f"- {d}：昨收 {r['prev_close']:.3f}，开 {r['p_open']:.3f}，10:00 高 {r['p_high30']:.3f}、收 {r['p_1000']:.3f}，"
            f"收盘 {r['p_close']:.3f}；US_ref {r['us_ref']} SOX {r['sox_ret']*100:.2f}% IXIC {r['ixic_ret']*100:.2f}%"
            + (f" NDX {r['ndx_ret']*100:.2f}%" if r['ndx_ret'] is not None else "")
            + f"；US_DROP3={r['US_DROP3']} GAP={r['GAP']} NOREC={r['NOREC']} NOREC_close={r['NOREC_close']} "
            f"COMBO={r['COMBO']} DROP1={r['DROP1']} r_rest={r['r_rest']*100:.3f}%"
            + (f" r_10d={r['r_10d']*100:.3f}%" if r['r_10d'] is not None else " r_10d=NA（样本末不足10日）")
        )
    return lines


def load_daily_map(path):
    raw = json.loads(Path(path).read_text())
    out = {}
    for r in raw:
        d = r["day"][:10]
        out[d] = {
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        }
    return out


def overlap_quality(a, b, label):
    keys = ("open", "high", "low", "close")
    common = sorted(set(a) & set(b))
    bad = []
    maxrel = 0.0
    for d in common:
        for k in keys:
            if a[d][k] == 0:
                continue
            rel = abs(a[d][k] - b[d][k]) / abs(a[d][k])
            if rel > maxrel:
                maxrel = rel
            if rel > 0.0005:
                bad.append((d, k, a[d][k], b[d][k], rel))
    return {
        "label": label,
        "overlap_n": len(common),
        "overlap_from": common[0] if common else None,
        "overlap_to": common[-1] if common else None,
        "max_rel_err": maxrel,
        "n_bad_gt_5bp": len(bad),
        "bad_head": bad[:8],
    }


def splice_daily(sina_map, l008_map, l004_rows):
    """Prefer current sina; prefix with L008 then L004 if overlap quality ok."""
    meta = {"steps": []}
    # sina vs L008
    q1 = overlap_quality(sina_map, l008_map, "sina_new vs L008_sina")
    meta["steps"].append(q1)
    use_l008_prefix = q1["n_bad_gt_5bp"] == 0
    merged = dict(sina_map)
    if use_l008_prefix:
        sina_start = min(sina_map)
        n_add = 0
        for d, x in l008_map.items():
            if d < sina_start and d not in merged:
                merged[d] = x
                n_add += 1
        meta["l008_prefix_added"] = n_add
    else:
        meta["l008_prefix_added"] = 0
        meta["l008_prefix_skipped"] = "overlap rel err > 0.05%"

    # L004 format [date, [open, close, high, low]]
    l004_map = {}
    for row in l004_rows:
        d, oc = row[0], row[1]
        l004_map[d] = {"open": float(oc[0]), "close": float(oc[1]), "high": float(oc[2]), "low": float(oc[3])}
    q2 = overlap_quality(merged, l004_map, "merged vs L004")
    meta["steps"].append(q2)
    use_l004 = q2["n_bad_gt_5bp"] == 0
    if use_l004:
        start = min(merged)
        n_add = 0
        for d, x in l004_map.items():
            if d < start and d not in merged:
                merged[d] = x
                n_add += 1
        meta["l004_prefix_added"] = n_add
    else:
        meta["l004_prefix_added"] = 0
        meta["l004_prefix_skipped"] = "overlap rel err > 0.05%"

    dates = sorted(merged)
    rows = [(d, merged[d]["open"], merged[d]["high"], merged[d]["low"], merged[d]["close"]) for d in dates]
    meta["first"] = dates[0]
    meta["last"] = dates[-1]
    meta["n_total"] = len(rows)
    return rows, meta


def load_daily_rows_for_test(daily, sox_ref, ixic_ref):
    out = []
    for i in range(1, len(daily)):
        d, o, h, l, c = daily[i]
        prev = daily[i - 1]
        sox = sox_ref(d)
        ixic = ixic_ref(d)
        if sox is None or ixic is None:
            continue
        rec = {
            "date": d,
            "prev_close": prev[4],
            "p_open": o,
            "p_close": c,
            "us_ref": sox["date"],
            "sox_ret": sox["ret"],
            "ixic_ret": ixic["ret"],
        }
        rec["US_DROP3"] = rec["sox_ret"] < -0.03 or rec["ixic_ret"] < -0.03
        rec["GAP"] = rec["p_open"] < rec["prev_close"]
        rec["PROXY"] = rec["US_DROP3"] and rec["GAP"]
        rec["SAFE_PROXY"] = not rec["PROXY"]
        rec["SAFE_US"] = not rec["US_DROP3"]
        rec["r_day"] = rec["p_close"] / rec["p_open"] - 1
        out.append(rec)
    dates = [r["date"] for r in out]
    by = {r["date"]: r for r in out}
    for i, r in enumerate(out):
        j = i + 10
        if j < len(dates):
            r["r_10d"] = by[dates[j]]["p_close"] / r["p_open"] - 1
        else:
            r["r_10d"] = None
    # alias r_rest = r_day so group_compare can use r_rest for M1-like
    for r in out:
        r["r_rest"] = r["r_day"]
    return out


def json_clean(o):
    if isinstance(o, float):
        return None if o != o else o
    if isinstance(o, dict):
        return {k: json_clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [json_clean(v) for v in o]
    return o


def main():
    sox_rows = load_yahoo(ROOT / "yahoo_SOX.json")
    ixic_rows = load_yahoo(ROOT / "yahoo_IXIC.json")
    ndx_rows = load_yahoo(ROOT / "yahoo_NDX.json")
    sox_ref = us_lookup(sox_rows)
    ixic_ref = us_lookup(ixic_rows)
    ndx_ref = us_lookup(ndx_rows)

    lines = ["# L010 检验结果", "计算时间：2026-11-23 北京时间；预先登记见 PREREG.md。", ""]
    payload = {"us": {}, "m30": {}, "daily": {}, "quality": {}}

    # quality: known prints
    sox_1120 = next(r for r in sox_rows if r["date"] == "2026-11-20")
    ixic_1120 = next(r for r in ixic_rows if r["date"] == "2026-11-20")
    payload["quality"]["yahoo_1120"] = {
        "sox": sox_1120["close"],
        "ixic": ixic_1120["close"],
        "sox_ret": sox_1120["ret"],
        "ixic_ret": ixic_1120["ret"],
    }

    m300, miss300, complete300 = load_m30_rows(ROOT / "sina_30_sh000300.json", sox_ref, ixic_ref, ndx_ref)
    m905, miss905, _ = load_m30_rows(ROOT / "sina_30_sh000905.json", sox_ref, ixic_ref, ndx_ref)
    m510, miss510, _ = load_m30_rows(ROOT / "sina_30_sh510300.json", sox_ref, ixic_ref, ndx_ref)
    payload["quality"]["missing_us"] = {"000300": miss300, "000905": miss905, "510300": miss510}

    # m30 vs daily close
    sina_d = load_daily_map(ROOT / "sina_240_sh000300.json")
    mismatch = 0
    for r in m300:
        if r["date"] in sina_d:
            dc = sina_d[r["date"]]["close"]
            if abs(dc - r["p_close"]) / dc > 0.0005:
                mismatch += 1
    payload["quality"]["m30_vs_daily_close_bad"] = mismatch

    lines.append("## 数据与质量")
    lines.append(
        f"- Yahoo SOX {sox_rows[0]['date']}–{sox_rows[-1]['date']} n={len(sox_rows)}；"
        f"IXIC {ixic_rows[0]['date']}–{ixic_rows[-1]['date']} n={len(ixic_rows)}；"
        f"NDX {ndx_rows[0]['date']}–{ndx_rows[-1]['date']} n={len(ndx_rows)}"
    )
    lines.append(
        f"- 2026-11-20 Yahoo：SOX {sox_1120['close']:.4f}（{sox_1120['ret']*100:.2f}%），"
        f"IXIC {ixic_1120['close']:.4f}（{ixic_1120['ret']*100:.2f}%）"
    )
    lines.append(
        f"- 沪深300 30分钟完整日 {len(complete300)}，接入外盘后可用 {len(m300)}，缺外盘 {miss300}；"
        f"30分钟收盘与日K收盘相对误差>0.05% 的日数 {mismatch}"
    )

    # Main
    L, P = run_one("沪深300 sh000300（主检验 COMBO）", m300, flag="SAFE", costs=(0.0,))
    lines.extend(L)
    payload["m30"]["000300_COMBO"] = P

    Li, Pi = incremental(m300)
    lines.extend(Li)
    payload["m30"]["000300_incremental"] = Pi

    # Robustness variants on 000300
    for title, flag in [
        ("稳健性：第二腿用 10:00 收盘未恢复（NOREC_close）", "SAFE_close"),
        ("稳健性：第一腿只用 SOX", "SAFE_sox"),
        ("稳健性：第一腿只用 IXIC", "SAFE_ixic"),
        ("敏感性：阈值 −5%（不替换主定义）", "SAFE5pct"),
    ]:
        L, P = run_one(title, m300, flag=flag, costs=(0.0,))
        lines.extend(L)
        payload["m30"][flag] = P

    L, P = run_one("中证500 sh000905（稳健性，同一 COMBO 定义）", m905, flag="SAFE", costs=(0.0,))
    lines.extend(L)
    payload["m30"]["000905_COMBO"] = P

    L, P = run_one("沪深300ETF sh510300（稳健性）", m510, flag="SAFE", costs=(0.0, 0.001, 0.0035))
    lines.extend(L)
    payload["m30"]["510300_COMBO"] = P

    lines.extend(describe_days(m300, ["2026-11-17", "2026-11-20", "2026-11-23"]))

    # Daily long sample
    l008_map = load_daily_map(L008 / "sina_d_sh000300.json")
    l004 = json.loads((L004 / "hs300_daily.json").read_text())
    daily_rows, dmeta = splice_daily(sina_d, l008_map, l004)
    payload["quality"]["daily_splice"] = dmeta
    lines.append("## 长样本日K拼接质量")
    for step in dmeta["steps"]:
        lines.append(
            f"- {step['label']}：重叠 {step['overlap_n']} 日 {step['overlap_from']}–{step['overlap_to']}，"
            f"最大相对误差 {step['max_rel_err']:.6%}，>0.05% 不符 {step['n_bad_gt_5bp']} 日"
        )
    lines.append(
        f"- 拼接后 {dmeta['first']} 至 {dmeta['last']} 共 {dmeta['n_total']} 日；"
        f"L008 前缀加入 {dmeta.get('l008_prefix_added')}，L004 前缀加入 {dmeta.get('l004_prefix_added')}"
        + (f"（跳过 L008：{dmeta['l008_prefix_skipped']}）" if dmeta.get("l008_prefix_skipped") else "")
        + (f"（跳过 L004：{dmeta['l004_prefix_skipped']}）" if dmeta.get("l004_prefix_skipped") else "")
    )

    dtest = load_daily_rows_for_test(daily_rows, sox_ref, ixic_ref)
    L, P = run_one("长样本日K代理：US_DROP3 ∧ 低开（入场=开盘，不是10:00）", dtest, flag="SAFE_PROXY", costs=(0.0,))
    lines.extend(L)
    payload["daily"]["PROXY"] = P
    L, P = run_one("长样本日K对照：仅 US_DROP3（不管是否低开）", dtest, flag="SAFE_US", costs=(0.0,))
    lines.extend(L)
    payload["daily"]["US_ONLY"] = P

    text = "\n".join(lines) + "\n"
    (ROOT / "bt_combo.txt").write_text(text, encoding="utf-8")
    (ROOT / "bt_combo.json").write_text(
        json.dumps(json_clean(payload), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(text)


if __name__ == "__main__":
    main()
