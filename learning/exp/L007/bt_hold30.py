#!/usr/bin/env python3
# L007: 开盘30分钟站稳昨收作为入场闸门。预先登记见 PREREG.md。
import json, math, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path("/workspace/ashare-sim/learning/exp/L007")

def load_m30(path):
    rows = json.loads(Path(path).read_text())
    days = defaultdict(dict)
    for r in rows:
        t = r["day"]
        day, _, clock = t.partition(" ")
        clock = clock[:5]  # HH:MM
        days[day][clock] = {
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        }
    order = sorted(days)
    out = []
    for i, d in enumerate(order):
        bars = days[d]
        need = ["10:00", "14:30", "15:00"]
        if any(k not in bars for k in need):
            continue
        if i == 0:
            continue
        prev = days[order[i - 1]]
        if "15:00" not in prev:
            continue
        b0 = bars["10:00"]
        rec = {
            "date": d,
            "prev_close": prev["15:00"]["close"],
            "p_open": b0["open"],
            "p_1000": b0["close"],
            "p_low30": b0["low"],
            "p_1430": bars["14:30"]["close"],
            "p_close": bars["15:00"]["close"],
        }
        rec["r_rest"] = rec["p_close"] / rec["p_1000"] - 1
        rec["r_last"] = rec["p_close"] / rec["p_1430"] - 1
        rec["r_first"] = rec["p_1000"] / rec["prev_close"] - 1
        rec["HOLD"] = rec["p_1000"] >= rec["prev_close"]
        rec["HOLD_STRICT"] = rec["p_low30"] >= rec["prev_close"]
        rec["GAP_UP"] = rec["p_open"] >= rec["prev_close"]
        rec["CONT_UP"] = rec["p_1000"] >= rec["p_open"]
        out.append(rec)
    # attach r_10d
    by = {r["date"]: r for r in out}
    dates = [r["date"] for r in out]
    for i, r in enumerate(out):
        j = i + 10
        if j < len(dates):
            # t+10 may be 10 trading days later in the complete-day list.
            # Use calendar of complete days; also verify the raw session exists.
            r["r_10d"] = by[dates[j]]["p_close"] / r["p_1000"] - 1
            r["exit_10d"] = dates[j]
        else:
            r["r_10d"] = None
            r["exit_10d"] = None
    return out

def load_daily_ma60(path):
    rows = json.loads(Path(path).read_text())
    rows = sorted(rows, key=lambda x: x["day"][:10])
    closes = []
    out = {}
    for r in rows:
        d = r["day"][:10]
        c = float(r["close"])
        closes.append(c)
        if len(closes) >= 60:
            out[d] = c < sum(closes[-60:]) / 60
        else:
            out[d] = None
    return out

def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")

def welch_t(a, b):
    if len(a) < 3 or len(b) < 3:
        return float("nan")
    va = st.variance(a)
    vb = st.variance(b)
    den = math.sqrt(va / len(a) + vb / len(b))
    if den == 0:
        return float("nan")
    return (mean(a) - mean(b)) / den

def winrate(xs):
    return sum(x > 0 for x in xs) / len(xs) if xs else float("nan")

def sd(xs):
    return st.pstdev(xs) if len(xs) > 1 else float("nan")

def ols_slope_t(y, x):
    n = len(y)
    if n < 5:
        return {"n": n, "b": float("nan"), "t": float("nan"), "r2": float("nan")}
    mx, my = mean(x), mean(y)
    sxx = sum((xi - mx) ** 2 for xi in x)
    if sxx == 0:
        return {"n": n, "b": float("nan"), "t": float("nan"), "r2": float("nan")}
    b = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sxx
    a = my - b * mx
    resid = [yi - (a + b * xi) for xi, yi in zip(x, y)]
    ssr = sum(e * e for e in resid)
    sst = sum((yi - my) ** 2 for yi in y)
    r2 = 1 - ssr / sst if sst else float("nan")
    sigma2 = ssr / (n - 2)
    se = math.sqrt(sigma2 / sxx)
    t = b / se if se else float("nan")
    return {"n": n, "a": a, "b": b, "t": t, "r2": r2}

def _solve_2x2(A, v):
    # A is [[a,b],[c,d]], return inv(A)*v
    det = A[0][0] * A[1][1] - A[0][1] * A[1][0]
    if det == 0:
        return float("nan"), float("nan")
    inv = [[A[1][1] / det, -A[0][1] / det], [-A[1][0] / det, A[0][0] / det]]
    return inv[0][0] * v[0] + inv[0][1] * v[1], inv[1][0] * v[0] + inv[1][1] * v[1]

def hac_diff(y, d, lags=10):
    """y = a + b*d + e, Newey-West t on b. d is 0/1 dummy."""
    n = len(y)
    if n < lags + 5:
        return {"n": n, "b": float("nan"), "t": float("nan"), "a": float("nan")}
    # OLS
    sx = [1.0, 0.0, 0.0, 0.0]  # xx00, xx01, xx10, xx11 packed as 2x2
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
    # S = Gamma0 + sum_l w_l (Gamma_l + Gamma_l')
    def gamma(l):
        G = [[0.0, 0.0], [0.0, 0.0]]
        for t in range(l, n):
            # u_t = e_t * x_t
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
        # G + G'
        for i in range(2):
            for j in range(2):
                S[i][j] += w * (G[i][j] + G[j][i])
    # var(beta) = (X'X)^{-1} (n S) (X'X)^{-1}
    # first compute nS, then sandwich
    nS = [[n * S[0][0], n * S[0][1]], [n * S[1][0], n * S[1][1]]]
    # inv(XTX)
    det = XTX[0][0] * XTX[1][1] - XTX[0][1] * XTX[1][0]
    if det == 0:
        return {"n": n, "a": a, "b": b, "t": float("nan")}
    inv = [[XTX[1][1] / det, -XTX[0][1] / det], [-XTX[1][0] / det, XTX[0][0] / det]]
    # mid = inv * nS
    mid = [
        [inv[0][0] * nS[0][0] + inv[0][1] * nS[1][0], inv[0][0] * nS[0][1] + inv[0][1] * nS[1][1]],
        [inv[1][0] * nS[0][0] + inv[1][1] * nS[1][0], inv[1][0] * nS[0][1] + inv[1][1] * nS[1][1]],
    ]
    # V = mid * inv
    V = [
        [mid[0][0] * inv[0][0] + mid[0][1] * inv[1][0], mid[0][0] * inv[0][1] + mid[0][1] * inv[1][1]],
        [mid[1][0] * inv[0][0] + mid[1][1] * inv[1][0], mid[1][0] * inv[0][1] + mid[1][1] * inv[1][1]],
    ]
    se_b = math.sqrt(V[1][1]) if V[1][1] > 0 else float("nan")
    t = b / se_b if se_b and se_b == se_b else float("nan")
    return {"n": n, "a": a, "b": b, "se": se_b, "t": t, "lags": lags}

def group_stats(rows, flag, ret_key):
    a = [r[ret_key] for r in rows if r[flag] and r[ret_key] is not None]
    b = [r[ret_key] for r in rows if (not r[flag]) and r[ret_key] is not None]
    return {
        "flag": flag,
        "ret": ret_key,
        "n_hold": len(a),
        "n_off": len(b),
        "mean_hold": mean(a),
        "mean_off": mean(b),
        "diff": mean(a) - mean(b) if a and b else float("nan"),
        "sd_hold": sd(a),
        "sd_off": sd(b),
        "win_hold": winrate(a),
        "win_off": winrate(b),
        "welch_t": welch_t(a, b),
    }

def nonoverlap(rows, flag, ret_key, step=10):
    # only rows with ret available, take every step starting at 0
    usable = [r for r in rows if r[ret_key] is not None]
    picked = usable[::step]
    return group_stats(picked, flag, ret_key)

def equity_curve(rows, ret_key, gated, cost_rt=0.0):
    """Daily decision: if gated, only HOLD days enter at 10:00 and earn ret_key minus cost.
    For r_rest, this is same-day 10:00-to-close, non-overlapping.
    For r_10d, overlapping 10-day holds would double-count capital; only use r_rest here,
    or a non-overlapping 10-day path (see equity_10d_nonoverlap).
    """
    eq = 1.0
    peak = 1.0
    mdd = 0.0
    n_in = 0
    for r in rows:
        if r[ret_key] is None:
            continue
        if (not gated) or r["HOLD"]:
            eq *= 1 + r[ret_key] - cost_rt
            n_in += 1
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    return {"cum": eq - 1, "mdd": mdd, "n_in": n_in}

def equity_10d_nonoverlap(rows, cost_rt=0.0, gated=False):
    usable = [r for r in rows if r["r_10d"] is not None]
    picked = usable[::10]
    eq = 1.0
    peak = 1.0
    mdd = 0.0
    n_in = 0
    for r in picked:
        if (not gated) or r["HOLD"]:
            eq *= 1 + r["r_10d"] - cost_rt
            n_in += 1
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    return {"cum": eq - 1, "mdd": mdd, "n_in": n_in, "n_periods": len(picked)}

def fmt_pct(x, digits=3):
    if x is None or x != x:
        return "NA"
    return f"{x*100:.{digits}f}%"

def fmt_t(x):
    if x is None or x != x:
        return "NA"
    return f"{x:.2f}"

def line_group(s, title):
    return (
        f"{title}: n_HOLD={s['n_hold']} mean={fmt_pct(s['mean_hold'])} sd={fmt_pct(s['sd_hold'])} win={fmt_pct(s['win_hold'],1)} | "
        f"n_OFF={s['n_off']} mean={fmt_pct(s['mean_off'])} sd={fmt_pct(s['sd_off'])} win={fmt_pct(s['win_off'],1)} | "
        f"HOLD−OFF={fmt_pct(s['diff'],3)} Welch t={fmt_t(s['welch_t'])}"
    )

def run_one(name, rows, ma60=None, etf_costs=None):
    lines = []
    payload = {"name": name, "n_days": len(rows),
               "start": rows[0]["date"] if rows else None,
               "end": rows[-1]["date"] if rows else None}
    n_hold = sum(1 for r in rows if r["HOLD"])
    n_strict = sum(1 for r in rows if r["HOLD_STRICT"])
    n_gap = sum(1 for r in rows if r["GAP_UP"])
    n_cont = sum(1 for r in rows if r["CONT_UP"])
    lines.append(f"## {name}")
    lines.append(f"样本 {rows[0]['date']} 至 {rows[-1]['date']}，可用日 {len(rows)}（已去掉无昨收的首日）。"
                 f"HOLD {n_hold} 日（{n_hold/len(rows)*100:.1f}%），"
                 f"HOLD_STRICT {n_strict}，GAP_UP {n_gap}，CONT_UP {n_cont}。")
    payload["counts"] = {"HOLD": n_hold, "HOLD_STRICT": n_strict, "GAP_UP": n_gap, "CONT_UP": n_cont}

    # M1 / M2 for each flag
    flags = ["HOLD", "HOLD_STRICT", "GAP_UP", "CONT_UP"]
    payload["tests"] = {}
    for flag in flags:
        m1 = group_stats(rows, flag, "r_rest")
        m2_all = group_stats(rows, flag, "r_10d")
        y = [r["r_10d"] for r in rows if r["r_10d"] is not None]
        d = [r[flag] for r in rows if r["r_10d"] is not None]
        hac = hac_diff(y, d, lags=10)
        m2_no = nonoverlap(rows, flag, "r_10d", 10)
        payload["tests"][flag] = {"M1": m1, "M2_overlap": m2_all, "M2_HAC": hac, "M2_nonoverlap": m2_no}
        tag = "【主定义】" if flag == "HOLD" else "【次级分解】"
        lines.append(line_group(m1, f"{tag}{flag} M1 r_rest（10:00→收盘）"))
        if flag == "HOLD":
            lines.append(f"    M2 r_10d 重叠: {line_group(m2_all, '').strip()} | HAC b={fmt_pct(hac['b'])} t={fmt_t(hac['t'])} (n={hac['n']}, lags=10)")
            lines.append(f"    M2 r_10d 不重叠每10日: {line_group(m2_no, '').strip()}")
        else:
            lines.append(f"    M2 重叠 HOLD−OFF={fmt_pct(m2_all['diff'])} Welch t={fmt_t(m2_all['welch_t'])} | HAC t={fmt_t(hac['t'])} b={fmt_pct(hac['b'])} | 不重叠 t={fmt_t(m2_no['welch_t'])} diff={fmt_pct(m2_no['diff'])}")

    # literature descriptive
    x = [r["r_first"] for r in rows]
    y = [r["r_last"] for r in rows]
    lit = ols_slope_t(y, x)
    payload["lit_r_last_on_r_first"] = lit
    lines.append(
        f"描述（不改规则）r_last ~ r_first: n={lit['n']} 斜率={lit['b']:.3f} t={fmt_t(lit['t'])} R²={lit['r2']*100:.2f}%"
        if lit["r2"] == lit["r2"] else
        f"描述 r_last ~ r_first: 不足"
    )

    # equity
    costs = etf_costs if etf_costs is not None else [0.0]
    payload["equity"] = {}
    for cost in costs:
        e_alw_rest = equity_curve(rows, "r_rest", gated=False, cost_rt=cost)
        e_gate_rest = equity_curve(rows, "r_rest", gated=True, cost_rt=cost)
        e_alw_10 = equity_10d_nonoverlap(rows, cost_rt=cost, gated=False)
        e_gate_10 = equity_10d_nonoverlap(rows, cost_rt=cost, gated=True)
        payload["equity"][str(cost)] = {
            "rest_always": e_alw_rest, "rest_gate": e_gate_rest,
            "d10_always": e_alw_10, "d10_gate": e_gate_10,
        }
        ctag = "不含费" if cost == 0 else f"往返成本 {cost*100:.2f}%"
        lines.append(
            f"经济意义（{ctag}）同日剩余: 每天买 累计={fmt_pct(e_alw_rest['cum'],2)} MDD={fmt_pct(e_alw_rest['mdd'],2)}；"
            f"仅HOLD买 累计={fmt_pct(e_gate_rest['cum'],2)} MDD={fmt_pct(e_gate_rest['mdd'],2)} 入场日={e_gate_rest['n_in']}/{e_alw_rest['n_in']}"
        )
        lines.append(
            f"经济意义（{ctag}）10日不重叠: 每期都买 累计={fmt_pct(e_alw_10['cum'],2)} MDD={fmt_pct(e_alw_10['mdd'],2)} 期={e_alw_10['n_periods']}；"
            f"仅HOLD买 累计={fmt_pct(e_gate_10['cum'],2)} MDD={fmt_pct(e_gate_10['mdd'],2)} 入场期={e_gate_10['n_in']}"
        )

    # exploratory MA60 split on HOLD / r_rest and r_10d
    if ma60 is not None:
        down = [r for r in rows if ma60.get(r["date"]) is True]
        up = [r for r in rows if ma60.get(r["date"]) is False]
        payload["explore_ma60"] = {}
        for label, subset in (("DOWN(收盘<MA60)", down), ("UP(收盘>=MA60)", up)):
            if len(subset) < 10:
                lines.append(f"探索 {label}: 日数不足 n={len(subset)}")
                continue
            m1 = group_stats(subset, "HOLD", "r_rest")
            m2 = group_stats(subset, "HOLD", "r_10d")
            y = [r["r_10d"] for r in subset if r["r_10d"] is not None]
            d = [r["HOLD"] for r in subset if r["r_10d"] is not None]
            hac = hac_diff(y, d, lags=10)
            payload["explore_ma60"][label] = {"n": len(subset), "M1": m1, "M2": m2, "HAC": hac}
            lines.append(
                f"探索 {label} n={len(subset)} | M1 {line_group(m1, '').strip()} | "
                f"M2 HAC t={fmt_t(hac['t'])} b={fmt_pct(hac['b'])} Welch t={fmt_t(m2['welch_t'])}"
            )

    # sanity: 2026-11-18 if present
    hit = next((r for r in rows if r["date"] == "2026-11-18"), None)
    if hit:
        lines.append(
            f"核对 2026-11-18: 昨收={hit['prev_close']:.3f} 开={hit['p_open']:.3f} "
            f"10:00={hit['p_1000']:.3f} 低30={hit['p_low30']:.3f} 收={hit['p_close']:.3f} "
            f"HOLD={hit['HOLD']} STRICT={hit['HOLD_STRICT']} GAP_UP={hit['GAP_UP']} CONT_UP={hit['CONT_UP']} "
            f"r_rest={fmt_pct(hit['r_rest'])}"
        )
    return lines, payload

def main():
    ma60 = load_daily_ma60(ROOT / "sina_d_sh000300.json")
    series = [
        ("沪深300 sh000300（主检验）", ROOT / "sina_m30_sh000300.json", ma60, [0.0]),
        ("中证500 sh000905（稳健性）", ROOT / "sina_m30_sh000905.json", None, [0.0]),
        ("沪深300ETF 510300（稳健性，含费）", ROOT / "sina_m30_sh510300.json", None, [0.001, 0.0035]),
    ]
    all_lines = ["# L007 检验结果（2026-11-18 18:29 之后运行；登记见 PREREG.md）", ""]
    all_payload = {}
    for name, path, ma, costs in series:
        rows = load_m30(path)
        lines, payload = run_one(name, rows, ma60=ma, etf_costs=costs)
        all_lines.extend(lines)
        all_lines.append("")
        all_payload[name] = payload
    text = "\n".join(all_lines) + "\n"
    (ROOT / "bt_hold30.txt").write_text(text)
    # compact json: convert to plain floats
    def clean(o):
        if isinstance(o, float):
            return None if o != o else o
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        return o
    (ROOT / "bt_hold30.json").write_text(json.dumps(clean(all_payload), ensure_ascii=False, indent=2))
    print(text)

if __name__ == "__main__":
    main()
