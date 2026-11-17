#!/usr/bin/env python3
"""L005: does distance above MA20 (dev20) within the production-like candidate set predict 10d net returns?"""
import json, statistics as st, math, time
from pathlib import Path
EXP = Path("/workspace/ashare-sim/learning/exp")
src = (EXP / "L003/bt_exits.py").read_text()
head = src.split("rows_by_period = []")[0]
exec(compile(head, "L003_head", "exec"))  # data loading + exit_A/exit_B1/ttm_np/tstat, unchanged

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
            b = lambda n: ix[d0][2] / ix[dates[t - n]][2] - 1
            ma = lambda n: sum(c[-n:]) / n
            r = lambda n: c[-1] / c[-1 - n] - 1
            P = (r(5) - b(5) > 0 and r(10) - b(10) > 0 and r(20) - b(20) > 0
                 and c[-1] > ma(20) and ma(5) > ma(10) > ma(20))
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
            mad = (sum(c[-21:]) / 21) / (sum(c[-200:]) / 200) if len(c) >= 200 else None
            recs.append(dict(s=s, Fn=Fn, Fo=Fo, P=P, dev=c[-1] / ma(20) - 1, mad=mad, A=a, B1=b1))
        out.append(dict(d=d0, below=below, recs=recs))
    return out

def terc(xs, key="dev"):
    xs = sorted(xs, key=lambda r: r[key])
    k = len(xs) // 3
    return xs[:k], xs[-k:]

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
    return f"  {label}: 不足 n={n}" if m is None else f"  {label}: {m*100:+.3f}%/期 t={t:.2f} n={n} 正占比{sum(x>0 for x in v if x is not None)/n:.0%}"

def analyze(periods, grp, tag):
    L = []
    for p in periods:
        xs = [r for r in p["recs"] if r[grp] and r["P"]]
        if len(xs) < 9:
            continue
        lo, hi = terc(xs)
        L.append(dict(below=p["below"], nA=mean([r["A"] for r in lo]), eA=mean([r["A"] for r in hi]),
                      nB=mean([r["B1"] for r in lo]), eB=mean([r["B1"] for r in hi]),
                      nW=mean([r["A"] > 0 for r in lo]), eW=mean([r["A"] > 0 for r in hi]),
                      ndev=mean([r["dev"] for r in lo]), edev=mean([r["dev"] for r in hi]), n=len(xs)))
    lines = [f"== {tag} / {grp}∧P  有效期数={len(L)}  每期均n={mean([x['n'] for x in L]) or 0:.1f}  NEAR均dev={(mean([x['ndev'] for x in L]) or 0)*100:.1f}%  EXT均dev={(mean([x['edev'] for x in L]) or 0)*100:.1f}%"]
    lines.append(fmt("NEAR A", [x["nA"] for x in L]))
    lines.append(fmt("EXT  A", [x["eA"] for x in L]))
    lines.append(fmt("NEAR−EXT A（主）", [x["nA"] - x["eA"] for x in L]))
    lines.append(fmt("NEAR−EXT B1", [x["nB"] - x["eB"] for x in L if x["nB"] is not None and x["eB"] is not None]))
    lines.append(f"  含费胜率 NEAR {(mean([x['nW'] for x in L]) or 0)*100:.1f}%  EXT {(mean([x['eW'] for x in L]) or 0)*100:.1f}%")
    for b, nm in [(True, "沪深300<MA60"), (False, "沪深300≥MA60")]:
        lines.append(fmt(f"NEAR−EXT A [{nm}]", [x["nA"] - x["eA"] for x in L if x["below"] == b]))
    return lines, L

t0 = time.time()
P0 = run(0)
out = [f"L005 用时 {time.time()-t0:.0f}s 期数={len(P0)} 区间 {P0[0]['d']}~{P0[-1]['d']}"]
l, L = analyze(P0, "Fn", "主·起点0"); out += l
l, _ = analyze(P0[:len(P0)//2], "Fn", "前半"); out += l
l, _ = analyze(P0[len(P0)//2:], "Fn", "后半"); out += l
l, _ = analyze(P0, "Fo", "稳健·旧F"); out += l
# fixed threshold descriptive
fx = []
for p in P0:
    xs = [r for r in p["recs"] if r["Fn"] and r["P"]]
    a = [r["A"] for r in xs if r["dev"] <= 0.04]; e = [r["A"] for r in xs if r["dev"] > 0.08]
    if len(a) >= 3 and len(e) >= 3:
        fx.append(st.mean(a) - st.mean(e))
out.append("== 描述·固定阈值 dev≤4% 减 dev>8%（FPn）"); out.append(fmt("差", fx))
# full pool quintiles dev20 and MAD
for key, tag in [("dev", "全池 dev20"), ("mad", "全池 MAD(MA21/MA200)")]:
    q1, q5 = [], []
    for p in P0:
        xs = sorted([r for r in p["recs"] if r[key] is not None], key=lambda r: r[key])
        if len(xs) < 100:
            continue
        k = len(xs) // 5
        q1.append(st.mean(r["A"] for r in xs[:k])); q5.append(st.mean(r["A"] for r in xs[-k:]))
    out.append(f"== 描述·{tag} 五分位"); out.append(fmt("Q1(低)", q1)); out.append(fmt("Q5(高)", q5)); out.append(fmt("Q5−Q1", [b - a for a, b in zip(q1, q5)]))
# start-offset robustness for main
ts = []
for off in range(1, 10):
    _, Lo = analyze(run(off), "Fn", f"off{off}")
    m, t, n = tst([x["nA"] - x["eA"] for x in Lo])
    ts.append((off, m, t, n))
out.append("== 稳健·起点偏移 1–9（主统计量 NEAR−EXT A）")
for off, m, t, n in ts:
    out.append(f"  off{off}: {m*100:+.3f}% t={t:.2f} n={n}" if m is not None else f"  off{off}: 不足")
txt = "\n".join(out)
print(txt)
(EXP / "L005/bt_dev20.txt").write_text(txt + "\n")
