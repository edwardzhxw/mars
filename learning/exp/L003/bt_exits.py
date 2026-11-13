#!/usr/bin/env python3
"""L003: compare time exit vs -5%/+6% stop-target on the E005 PIT sample."""
import json, statistics as st, math, time
from pathlib import Path

EXP = Path("/workspace/ashare-sim/learning/exp")
D = json.load(open(EXP / "L002/kall.json"))
CAP, K = D["cap"], D["k"]
FIN = json.load(open(EXP / "L002/fin_pit_all.json"))
idx = json.load(open(EXP / "k640.json"))["sh000300"]
dates = [r[0] for r in idx]
ix = {r[0]: r for r in idx}
H = 10
COST = 0.0035
STOP, TGT = 0.95, 1.06
MAX_DELAY = 3

t0w = time.time()
ser = {s: {r[0]: r for r in k if r[5] > 0} for s, k in K.items() if s in CAP}
last = {s: K[s][-1][2] for s in ser}
# bar: [date, open, close, high, low, vol]

def lim(s):
    return 0.20 if s[2:5] in ("300", "301", "688") else 0.10

def ttm_np(code, d0):
    reps = FIN.get(code, {})
    avail = {rd: r for rd, r in reps.items()
             if r.get("NOTICE_DATE") and r["NOTICE_DATE"][:10] <= d0 and r.get("PARENT_NETPROFIT") is not None}
    if not avail:
        return None
    rd = max(avail)
    r = avail[rd]
    y, md = rd[:4], rd[5:]
    if md == "12-31":
        ttm = r["PARENT_NETPROFIT"]
    else:
        fy = avail.get(f"{int(y)-1}-12-31")
        py = avail.get(f"{int(y)-1}-{md}")
        if not fy or not py:
            return None
        ttm = r["PARENT_NETPROFIT"] + fy["PARENT_NETPROFIT"] - py["PARENT_NETPROFIT"]
    return ttm, r.get("SJLTZ"), rd

def net_ret(exit_px, entry):
    return exit_px / entry - 1 - COST

def is_limit_down(close_px, prev_close, s):
    if not close_px or not prev_close:
        return False
    return close_px / prev_close - 1 <= (-lim(s) + 0.002)

def path_stats(m, dates, t, entry, last_i):
    """MFE/MAE from buy day t+1 through last_i inclusive, using daily high/low."""
    mfe, mae = 0.0, 0.0
    for j in range(t + 1, last_i + 1):
        d = dates[j]
        if d not in m:
            continue
        h, l = m[d][3], m[d][4]
        mfe = max(mfe, h / entry - 1)
        mae = min(mae, l / entry - 1)
    return mfe, mae

def exit_A(m, dates, t, entry, s):
    """Hold to t+H close, delay up to 3 days on limit-down."""
    end = min(t + H + MAX_DELAY, len(dates) - 1)
    for j in range(t + H, end + 1):
        d = dates[j]
        if d not in m:
            continue
        prev_d = dates[j - 1]
        prev = m[prev_d][2] if prev_d in m else None
        cl = m[d][2]
        if j > t + H and d not in m:
            continue
        if is_limit_down(cl, prev, s) and j < end:
            continue
        if is_limit_down(cl, prev, s) and j == end:
            return None, "limit_down_unfilled", None, None
        mfe, mae = path_stats(m, dates, t, entry, j)
        return net_ret(cl, entry), "time", mfe, mae
    return None, "missing", None, None

def scan_day(o, h, l, entry, rule):
    """Return (exit_px, reason) or None if no trigger. Same-day conflict -> stop."""
    stop = entry * STOP
    tgt = entry * TGT
    # gap through
    if o <= stop:
        return o, "stop_gap"
    if rule in ("B1", "B2") and o >= tgt:
        return o, "target_gap"
    hit_stop = l <= stop
    hit_tgt = h >= tgt
    if hit_stop and hit_tgt:
        return stop, "stop_conflict"
    if hit_stop:
        return stop, "stop"
    if hit_tgt:
        return tgt, "target"
    return None

def exit_B1(m, dates, t, entry, s):
    end = min(t + H + MAX_DELAY, len(dates) - 1)
    for j in range(t + 2, end + 1):  # T+1: first sell day is t+2
        d = dates[j]
        if d not in m:
            continue
        o, cl, h, l = m[d][1], m[d][2], m[d][3], m[d][4]
        prev_d = dates[j - 1]
        prev = m[prev_d][2] if prev_d in m else None
        hit = scan_day(o, h, l, entry, "B1")
        if hit:
            # if we intended to sell but open is limit down and we wanted stop below open...
            # gap case already uses open. If limit-down and stop was in range but cannot sell?
            # Conservative: if limit-down and the fill would be at stop/target below a locked limit-down close, delay.
            px, why = hit
            if is_limit_down(cl, prev, s) and why.startswith("stop") and px < cl - 1e-9 and j < t + H + MAX_DELAY:
                continue
            mfe, mae = path_stats(m, dates, t, entry, j)
            return net_ret(px, entry), why, mfe, mae
        if j >= t + H:
            if is_limit_down(cl, prev, s) and j < end:
                continue
            if is_limit_down(cl, prev, s):
                return None, "limit_down_unfilled", None, None
            mfe, mae = path_stats(m, dates, t, entry, j)
            return net_ret(cl, entry), "time", mfe, mae
    return None, "missing", None, None

def exit_B2(m, dates, t, entry, s):
    """Half at +6%, remainder stop at cost, else t+H. Conflict -> full stop."""
    end = min(t + H + MAX_DELAY, len(dates) - 1)
    half_done = False
    half_ret = 0.0
    trail_stop = entry * STOP  # before half, 5% stop; after half, cost
    for j in range(t + 2, end + 1):
        d = dates[j]
        if d not in m:
            continue
        o, cl, h, l = m[d][1], m[d][2], m[d][3], m[d][4]
        prev_d = dates[j - 1]
        prev = m[prev_d][2] if prev_d in m else None
        stop = trail_stop
        tgt = entry * TGT
        # remaining (or full) position
        if o <= stop:
            px, why = o, ("stop_gap_rest" if half_done else "stop_gap")
            if is_limit_down(cl, prev, s) and px < cl - 1e-9 and j < end:
                continue
            mfe, mae = path_stats(m, dates, t, entry, j)
            rest = net_ret(px, entry)
            total = (half_ret + rest) / 2 if half_done else rest
            return total, why, mfe, mae
        if not half_done and o >= tgt:
            if not is_limit_down(cl, prev, s):
                half_ret = net_ret(o, entry)
                half_done = True
                trail_stop = entry  # move stop to cost
                # remainder can still be managed today: if low <= cost after gap-up target, conflict on rest?
                # simplify: after gap target at open, remainder uses rest of day vs cost stop
                if l <= trail_stop:
                    mfe, mae = path_stats(m, dates, t, entry, j)
                    rest = net_ret(trail_stop, entry)
                    return (half_ret + rest) / 2, "target_gap_then_cost_stop", mfe, mae
            # if limit-down after gap up, odd; just continue
        elif not half_done:
            hit_stop = l <= stop
            hit_tgt = h >= tgt
            if hit_stop and hit_tgt:
                mfe, mae = path_stats(m, dates, t, entry, j)
                return net_ret(stop, entry), "stop_conflict", mfe, mae
            if hit_stop:
                mfe, mae = path_stats(m, dates, t, entry, j)
                return net_ret(stop, entry), "stop", mfe, mae
            if hit_tgt:
                half_ret = net_ret(tgt, entry)
                half_done = True
                trail_stop = entry
                # same-day after target: if low also <= cost (almost always if path went +6% then back?) 
                # only if low <= entry after assuming target was first — we cannot know. Do not also stop remainder same day.
        else:
            # remainder, stop at cost
            if l <= trail_stop:
                px = min(o, trail_stop) if o <= trail_stop else trail_stop
                if is_limit_down(cl, prev, s) and px < cl - 1e-9 and j < end:
                    continue
                mfe, mae = path_stats(m, dates, t, entry, j)
                rest = net_ret(px, entry)
                return (half_ret + rest) / 2, "rest_cost_stop", mfe, mae
        if j >= t + H:
            if is_limit_down(cl, prev, s) and j < end:
                continue
            if is_limit_down(cl, prev, s):
                return None, "limit_down_unfilled", None, None
            mfe, mae = path_stats(m, dates, t, entry, j)
            rest = net_ret(cl, entry)
            total = (half_ret + rest) / 2 if half_done else rest
            return total, ("time_after_half" if half_done else "time"), mfe, mae
    return None, "missing", None, None

def tstat(vs):
    v = [x for x in vs if x is not None]
    if len(v) < 3 or st.stdev(v) == 0:
        return None, None, len(v)
    m = st.mean(v)
    t = m / st.stdev(v) * math.sqrt(len(v))
    return m, t, len(v)

rows_by_period = []
# Precompute date index
dpos = {d: i for i, d in enumerate(dates)}

for t in range(60, len(dates) - H - 1, H):
    d0, d1 = dates[t], dates[t + 1]
    dH = dates[t + H]
    bench = ix[dH][2] / ix[d1][1] - 1
    below = ix[d0][2] < st.mean(ix[dates[j]][2] for j in range(t - 59, t + 1))
    cand = []
    for s, m in ser.items():
        if d0 not in m:
            continue
        hist = [m[dates[j]] for j in range(t - 60, t + 1) if dates[j] in m]
        if len(hist) < 55:
            continue
        cand.append((CAP[s] * 1e8 * m[d0][2] / last[s], s, hist))
    cand.sort(reverse=True)
    pool = cand[:800]
    recs = []
    for cap_t, s, hist in pool:
        m = ser[s]
        if d1 not in m:
            continue
        c = [h[2] for h in hist]
        if len(c) < 21:
            continue
        r20 = c[-1] / c[-21] - 1
        r5 = c[-1] / c[-6] - 1
        r10 = c[-1] / c[-11] - 1
        b = lambda n: ix[d0][2] / ix[dates[t - n]][2] - 1
        ma = lambda n: sum(c[-n:]) / n
        close = c[-1]
        P_loose = (r5 - b(5) > 0 and r10 - b(10) > 0 and r20 - b(20) > 0
                   and close > ma(20) and ma(5) > ma(10) > ma(20))
        P_strict = P_loose and ma(20) > ma(60)
        o = m[d1][1]
        if o >= m[d0][2] * (1 + lim(s) - 0.002):
            continue
        # need enough forward bars to even try
        if dates[min(t + 2, len(dates) - 1)] not in m:
            continue
        F = False
        fi = ttm_np(s[2:], d0)
        if fi and cap_t > 0:
            ep = fi[0] / cap_t
            if fi[1] is not None:
                F = (0 < 1 / ep < 40 if ep > 0 else False) and fi[1] > 10
        a = exit_A(m, dates, t, o, s)
        b1 = exit_B1(m, dates, t, o, s)
        b2 = exit_B2(m, dates, t, o, s)
        recs.append(dict(s=s, F=F, P_loose=P_loose, P_strict=P_strict,
                         A=a[0], A_why=a[1], A_mfe=a[2], A_mae=a[3],
                         B1=b1[0], B1_why=b1[1], B1_mfe=b1[2], B1_mae=b1[3],
                         B2=b2[0], B2_why=b2[1], B2_mfe=b2[2], B2_mae=b2[3]))
    def grp(name, pred):
        xs = [r for r in recs if pred(r) and r["A"] is not None and r["B1"] is not None]
        if not xs:
            return dict(n=0)
        def sm(key):
            vs = [r[key] for r in xs if r[key] is not None]
            return st.mean(vs) if vs else None
        def wr(key):
            vs = [r[key] for r in xs if r[key] is not None]
            return sum(x > 0 for x in vs) / len(vs) if vs else None
        def why(key):
            from collections import Counter
            return dict(Counter(r[key] for r in xs))
        wins = [r["B1"] for r in xs if r["B1"] is not None and r["B1"] > 0]
        losses = [r["B1"] for r in xs if r["B1"] is not None and r["B1"] <= 0]
        mae_hit = sum(1 for r in xs if r["A_mae"] is not None and r["A_mae"] <= -0.05) / len(xs)
        mfe_hit = sum(1 for r in xs if r["A_mfe"] is not None and r["A_mfe"] >= 0.06) / len(xs)
        return dict(
            n=len(xs),
            A=sm("A"), B1=sm("B1"), B2=sm("B2"),
            A_wr=wr("A"), B1_wr=wr("B1"), B2_wr=wr("B2"),
            B1_minus_A=sm("B1") - sm("A") if sm("B1") is not None and sm("A") is not None else None,
            B2_minus_A=sm("B2") - sm("A") if sm("B2") is not None and sm("A") is not None else None,
            B1_why=why("B1_why"), B2_why=why("B2_why"),
            mae5=mae_hit, mfe6=mfe_hit,
            B1_avg_win=st.mean(wins) if wins else None,
            B1_avg_loss=st.mean(losses) if losses else None,
        )
    period = dict(
        d=d0, bench=bench, below=below, n_pool=len(recs),
        A=grp("A", lambda r: True),
        F=grp("F", lambda r: r["F"]),
        FP_loose=grp("FP_loose", lambda r: r["F"] and r["P_loose"]),
        FP_strict=grp("FP_strict", lambda r: r["F"] and r["P_strict"]),
    )
    rows_by_period.append(period)
    print(f"{d0} pool={len(recs)} FPn={period['FP_loose']['n']} "
          f"A={period['FP_loose'].get('A')} B1={period['FP_loose'].get('B1')} below={below}", flush=True)

def summarize(tag, periods, gkey):
    L = [p for p in periods if (p[gkey] or {}).get("n", 0) > 0]
    def col(field):
        return [p[gkey][field] for p in L if p[gkey].get(field) is not None]
    lines = [f"== {tag} / {gkey}  期数={len(L)}  平均每期n={st.mean(p[gkey]['n'] for p in L):.1f}"]
    for field, label in [("A", "时间退出A"), ("B1", "整笔止损止盈B1"), ("B2", "卖一半B2"),
                         ("B1_minus_A", "B1−A"), ("B2_minus_A", "B2−A")]:
        m, t, n = tstat(col(field))
        if m is None:
            lines.append(f"  {label}: 不足")
        else:
            pos = sum(x > 0 for x in col(field)) / n
            lines.append(f"  {label}: {m*100:+.3f}%/期 t={t:.2f} 正占比{pos:.0%} n={n}")
    for field, label in [("A_wr", "A胜率"), ("B1_wr", "B1胜率"), ("B2_wr", "B2胜率"),
                         ("mae5", "到期前MAE≤-5%占比"), ("mfe6", "到期前MFE≥+6%占比")]:
        vs = col(field)
        if vs:
            lines.append(f"  {label}: 期平均 {st.mean(vs)*100:.1f}%")
    # stock-level descriptive: re-average of period avgs already above; also B1 win/loss
    aw = [p[gkey]["B1_avg_win"] for p in L if p[gkey].get("B1_avg_win") is not None]
    al = [p[gkey]["B1_avg_loss"] for p in L if p[gkey].get("B1_avg_loss") is not None]
    if aw:
        lines.append(f"  B1 期平均‘盈利回合均值’ {st.mean(aw)*100:+.2f}%  ‘亏损回合均值’ {st.mean(al)*100:+.2f}%" if al else "")
    return "\n".join(lines)

out = [f"L003 用时 {time.time()-t0w:.1f}s  期数={len(rows_by_period)}  最后指数日={dates[-1]}"]
for tag, L in [
    ("全样本", rows_by_period),
    ("前半", rows_by_period[: len(rows_by_period)//2]),
    ("后半", rows_by_period[len(rows_by_period)//2 :]),
    ("沪深300<MA60", [p for p in rows_by_period if p["below"]]),
    ("沪深300>=MA60", [p for p in rows_by_period if not p["below"]]),
]:
    for gkey in ("FP_loose", "FP_strict", "F", "A"):
        out.append(summarize(tag, L, gkey))

text = "\n".join(out)
print("\n" + text)
(EXP / "L003/bt_exits.txt").write_text(text + "\n")
# compact json: drop huge why dicts ok to keep
json.dump(rows_by_period, open(EXP / "L003/bt_exits_result.json", "w"), ensure_ascii=False, indent=0)
print("wrote L003 results")
