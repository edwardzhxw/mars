#!/usr/bin/env python3
"""L006: does production-style RS stability (n±1 sign flip) improve 10d net returns
within the F ∧ trend ∧ three-period two-point RS>0 candidate set?

PREREG written 2026-11-17 18:27 Asia/Shanghai, before this script was run.
"""
import json, statistics as st, math, time
from pathlib import Path
EXP = Path("/workspace/ashare-sim/learning/exp")
src = (EXP / "L003/bt_exits.py").read_text()
head = src.split("rows_by_period = []")[0]
exec(compile(head, "L003_head", "exec"))  # data loading + exit_A/exit_B1/ttm_np/tstat, unchanged

def rs_pair(c, t, n):
    """Two-point RS vs CSI300, same construction as production / L005."""
    if n <= 0 or len(c) <= n:
        return None
    if dates[t - n] not in ix:
        return None
    return (c[-1] / c[-1 - n] - 1) - (ix[dates[t]][2] / ix[dates[t - n]][2] - 1)

def sign_flip(core, v):
    if core is None or v is None:
        return False
    return (core > 0 and v <= 0) or (core < 0 and v >= 0) or (core == 0 and v != 0)

def unstable_periods(c, t):
    """Production rs_unstable_periods: n in {5,10,20} whose n±1 RS flips sign."""
    bad = []
    for n in (5, 10, 20):
        core = rs_pair(c, t, n)
        if core is None:
            bad.append(n)
            continue
        for nn in (n - 1, n + 1):
            if sign_flip(core, rs_pair(c, t, nn)):
                bad.append(n)
                break
    return bad

def start_ret20(c):
    """Stock daily return on the RS20 start day (t-20), close[t-20]/close[t-21]-1."""
    if len(c) < 22 or not c[-21] or not c[-22]:
        return None
    return c[-21] / c[-22] - 1

def rs20_multi(c, t):
    """Pre-registered alternative: mean of two-point RS at n=18..22."""
    vs = [rs_pair(c, t, n) for n in (18, 19, 20, 21, 22)]
    vs = [v for v in vs if v is not None]
    return st.mean(vs) if len(vs) >= 3 else None

def idx_A(t):
    """CSI300 same-horizon net return: t+1 open -> t+10 close, cost 0.35%."""
    d1, dH = dates[t + 1], dates[min(t + H, len(dates) - 1)]
    if d1 not in ix or dH not in ix:
        return None
    o = ix[d1][1]
    cl = ix[dH][2]
    if not o:
        return None
    return cl / o - 1 - COST

def run(offset):
    out = []
    for t in range(60 + offset, len(dates) - H - 1, H):
        d0, d1 = dates[t], dates[t + 1]
        below = ix[d0][2] < st.mean(ix[dates[j]][2] for j in range(t - 59, t + 1))
        cand = []
        for s, m in ser.items():
            if d0 not in m:
                continue
            hist = [m[dates[j]] for j in range(max(0, t - 200), t + 1) if dates[j] in m]
            if len(hist) < 55:
                continue
            cand.append((CAP[s] * 1e8 * m[d0][2] / last[s], s, hist))
        cand.sort(reverse=True)
        recs = []
        for cap_t, s, hist in cand[:800]:
            m = ser[s]
            if d1 not in m:
                continue
            c = [h[2] for h in hist]
            if len(c) < 61:
                continue
            ma = lambda n: sum(c[-n:]) / n
            r5, r10, r20 = rs_pair(c, t, 5), rs_pair(c, t, 10), rs_pair(c, t, 20)
            trend = c[-1] > ma(20) and ma(5) > ma(10) > ma(20)
            rs_all = r5 is not None and r10 is not None and r20 is not None and r5 > 0 and r10 > 0 and r20 > 0
            o = m[d1][1]
            if o >= m[d0][2] * (1 + lim(s) - 0.002):
                continue
            if dates[min(t + 2, len(dates) - 1)] not in m:
                continue
            Fn = Fo = False
            fi = ttm_np(s[2:], d0)
            if fi and cap_t > 0 and fi[1] is not None:
                ep = fi[0] / cap_t
                Fn = ep > 0 and fi[1] > 10
                Fo = Fn and 1 / ep < 40
            a = exit_A(m, dates, t, o, s)[0]
            b1 = exit_B1(m, dates, t, o, s)[0]
            if a is None:
                continue
            ups = unstable_periods(c, t)
            sr20 = start_ret20(c)
            contam_alt = (sr20 is not None and abs(sr20) >= 0.09) or (20 in ups)
            recs.append(dict(
                s=s, Fn=Fn, Fo=Fo, trend=trend, P=bool(trend and rs_all),
                unstable=bool(ups), ups=ups, contam_alt=contam_alt,
                rs5=r5, rs10=r10, rs20=r20, rs20m=rs20_multi(c, t),
                sr20=sr20, A=a, B1=b1,
            ))
        out.append(dict(d=d0, below=below, idxA=idx_A(t), recs=recs))
    return out

def mean(v):
    v = [x for x in v if x is not None]
    return st.mean(v) if v else None

def tst(v):
    v = [x for x in v if x is not None]
    if len(v) < 3 or st.stdev(v) == 0:
        return None, None, len(v)
    return st.mean(v), st.mean(v) / st.stdev(v) * math.sqrt(len(v)), len(v)

def fmt(label, v):
    m, t, n = tst(v)
    if m is None:
        return f"  {label}: 不足 n={n}"
    pos = sum(x > 0 for x in v if x is not None) / n
    return f"  {label}: {m*100:+.3f}%/期 t={t:.2f} n={n} 正占比{pos:.0%}"

def wr_pl(rounds):
    """Pooled complete-round win rate, payoff ratio, mean net, vs none."""
    xs = [x for x in rounds if x is not None]
    if not xs:
        return "无回合"
    wins = [x for x in xs if x > 0]
    losses = [x for x in xs if x <= 0]
    wr = len(wins) / len(xs)
    aw = st.mean(wins) if wins else 0.0
    al = abs(st.mean(losses)) if losses else float("nan")
    pl = (aw / al) if losses and al > 0 else float("inf")
    return (f"回合{len(xs)} 含费胜率{wr*100:.1f}% 均值{st.mean(xs)*100:+.3f}% "
            f"盈亏比{pl:.2f}（赢均{aw*100:+.2f}% / 亏均{-al*100:.2f}%）")

def analyze(periods, grp, tag, flag="unstable"):
    L = []
    all_s, all_c = [], []
    skipped = 0
    nS_all, nC_all = [], []
    for p in periods:
        xs = [r for r in p["recs"] if r[grp] and r["P"]]
        stb = [r for r in xs if not r[flag]]
        ctm = [r for r in xs if r[flag]]
        nS_all.append(len(stb)); nC_all.append(len(ctm))
        if len(stb) < 3 or len(ctm) < 3:
            skipped += 1
            continue
        L.append(dict(
            below=p["below"], idxA=p["idxA"], n=len(xs),
            nS=len(stb), nC=len(ctm),
            sA=mean([r["A"] for r in stb]), cA=mean([r["A"] for r in ctm]),
            sB=mean([r["B1"] for r in stb]), cB=mean([r["B1"] for r in ctm]),
            sW=mean([r["A"] > 0 for r in stb]), cW=mean([r["A"] > 0 for r in ctm]),
            sR20=mean([r["rs20"] for r in stb]), cR20=mean([r["rs20"] for r in ctm]),
            sR10=mean([r["rs10"] for r in stb]), cR10=mean([r["rs10"] for r in ctm]),
            sR5=mean([r["rs5"] for r in stb]), cR5=mean([r["rs5"] for r in ctm]),
            cSpike=mean([r["sr20"] is not None and abs(r["sr20"]) >= 0.09 for r in ctm]),
        ))
        all_s.extend(r["A"] for r in stb)
        all_c.extend(r["A"] for r in ctm)
    lines = [
        f"== {tag} / {grp}∧P  flag={flag}  有效期数={len(L)}（跳过不足3只的期 {skipped}）"
        f"  每期均候选={mean([x['n'] for x in L]) or 0:.1f}"
        f"  均STABLE只数={mean([x['nS'] for x in L]) or 0:.1f}"
        f"  均CONTAM只数={mean([x['nC'] for x in L]) or 0:.1f}"
        f"  全期（含不足）STABLE均只={mean(nS_all) or 0:.1f} CONTAM均只={mean(nC_all) or 0:.1f}"
    ]
    if L:
        lines.append(
            f"  有效期平均 RS5/10/20  STABLE "
            f"{(mean([x['sR5'] for x in L]) or 0)*100:.2f}/"
            f"{(mean([x['sR10'] for x in L]) or 0)*100:.2f}/"
            f"{(mean([x['sR20'] for x in L]) or 0)*100:.2f}pp  "
            f"CONTAM "
            f"{(mean([x['cR5'] for x in L]) or 0)*100:.2f}/"
            f"{(mean([x['cR10'] for x in L]) or 0)*100:.2f}/"
            f"{(mean([x['cR20'] for x in L]) or 0)*100:.2f}pp  "
            f"CONTAM起点|日收益|≥9%占比{(mean([x['cSpike'] for x in L]) or 0)*100:.1f}%"
        )
    lines.append(fmt("STABLE A", [x["sA"] for x in L]))
    lines.append(fmt("CONTAM A", [x["cA"] for x in L]))
    lines.append(fmt("STABLE−CONTAM A（主）", [x["sA"] - x["cA"] for x in L]))
    lines.append(fmt("STABLE−CONTAM B1", [
        x["sB"] - x["cB"] for x in L if x["sB"] is not None and x["cB"] is not None
    ]))
    lines.append(
        f"  期均含费胜率 STABLE {(mean([x['sW'] for x in L]) or 0)*100:.1f}%  "
        f"CONTAM {(mean([x['cW'] for x in L]) or 0)*100:.1f}%"
    )
    lines.append(f"  合并回合 STABLE {wr_pl(all_s)}")
    lines.append(f"  合并回合 CONTAM {wr_pl(all_c)}")
    idx_vs = [x["idxA"] for x in L if x["idxA"] is not None]
    if idx_vs:
        lines.append(fmt("同期沪深300 A（t+1开→t+10收, 含费0.35%）", idx_vs))
        lines.append(fmt("STABLE A − 沪深300 A", [x["sA"] - x["idxA"] for x in L if x["idxA"] is not None]))
        lines.append(fmt("CONTAM A − 沪深300 A", [x["cA"] - x["idxA"] for x in L if x["idxA"] is not None]))
    for b, nm in [(True, "沪深300<MA60"), (False, "沪深300≥MA60")]:
        lines.append(fmt(
            f"STABLE−CONTAM A [{nm}]",
            [x["sA"] - x["cA"] for x in L if x["below"] == b],
        ))
    return lines, L

def terc_hl(xs, key):
    xs = [r for r in xs if r.get(key) is not None]
    xs = sorted(xs, key=lambda r: r[key])
    if len(xs) < 9:
        return None, None
    k = len(xs) // 3
    lo, hi = xs[:k], xs[-k:]
    return mean([r["A"] for r in lo]), mean([r["A"] for r in hi])

t0 = time.time()
P0 = run(0)
out = [
    f"L006 预先登记于 2026-11-17 18:27 北京时间，本结果在登记之后跑出。",
    f"L006 用时 {time.time()-t0:.0f}s 期数={len(P0)} 区间 {P0[0]['d']}~{P0[-1]['d']}",
]
l, L = analyze(P0, "Fn", "主·起点0"); out += l
l, _ = analyze(P0[:len(P0)//2], "Fn", "前半"); out += l
l, _ = analyze(P0[len(P0)//2:], "Fn", "后半"); out += l
l, _ = analyze(P0, "Fo", "稳健·旧F"); out += l
# descriptive alt contamination (start |ret|>=9% or RS20 n±1 flip)
l, _ = analyze(P0, "Fn", "描述·审查污染定义(起点|r|≥9%或RS20变号)", flag="contam_alt"); out += l

# alternative RS terciles within Fn ∧ trend (not requiring three RS>0)
def alt_lines(periods, key, tag):
    diffs, lo, hi, nP = [], [], [], []
    for p in periods:
        xs = [r for r in p["recs"] if r["Fn"] and r["trend"]]
        a, b = terc_hl(xs, key)
        if a is None or b is None:
            continue
        lo.append(a); hi.append(b); diffs.append(b - a); nP.append(len(xs))
    lines = [f"== 描述·替代RS {tag}  有效期数={len(diffs)}  每期均Fn∧趋势={mean(nP) or 0:.1f}"]
    lines.append(fmt("低三分位 A", lo))
    lines.append(fmt("高三分位 A", hi))
    lines.append(fmt("高−低 A", diffs))
    return lines

out += alt_lines(P0, "rs20", "两点 RS20 三分位（Fn∧趋势）")
out += alt_lines(P0, "rs20m", "多起点均值 RS20（n=18..22）三分位（Fn∧趋势）")

# start-offset robustness for main
ts = []
for off in range(1, 10):
    _, Lo = analyze(run(off), "Fn", f"off{off}")
    m, t, n = tst([x["sA"] - x["cA"] for x in Lo])
    ts.append((off, m, t, n, len(Lo)))
out.append("== 稳健·起点偏移 1–9（主统计量 STABLE−CONTAM A）")
for off, m, t, n, nL in ts:
    if m is None:
        out.append(f"  off{off}: 不足 n={n}")
    else:
        out.append(f"  off{off}: {m*100:+.3f}% t={t:.2f} n={n}")

txt = "\n".join(out)
print(txt)
(EXP / "L006/bt_rs_stable.txt").write_text(txt + "\n")
# compact json of main period diffs for audit, not required for adoption
main = {
    "prereg": "2026-11-17 18:27 Asia/Shanghai",
    "n_periods": len(P0),
    "range": [P0[0]["d"], P0[-1]["d"]],
    "main_period_diffs": [x["sA"] - x["cA"] for x in L],
    "main_nS": [x["nS"] for x in L],
    "main_nC": [x["nC"] for x in L],
}
(EXP / "L006/bt_rs_stable.json").write_text(json.dumps(main, ensure_ascii=False, indent=2) + "\n")
