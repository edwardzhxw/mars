#!/usr/bin/env python3
# L009：在已满足个股 P 的前提下，检验行业 RS5/10/20 全正的增量（见 PREREG.md）。
# 预先登记写于计算分组收益之前。不搜索窗口或行业定义。
import json, statistics as st, math, time
from collections import defaultdict
from pathlib import Path

ROOT = Path("/workspace/ashare-sim/learning/exp")
OUT = ROOT / "L009"
t0 = time.time()

D = json.loads((ROOT / "L002" / "kall.json").read_text())
CAP, K = D["cap"], D["k"]
FIN = json.loads((ROOT / "L002" / "fin_pit_all.json").read_text())
idx = json.loads((ROOT / "k640.json").read_text())["sh000300"]
U = json.loads(Path("/workspace/cand/universe.json").read_text())

IND = {}
for x in U:
    code = x.get("f12")
    name = x.get("f100")
    if not code or not name:
        continue
    pref = "sh" if x.get("f13") == 1 else "sz"
    IND[pref + str(code)] = name

dates = [r[0] for r in idx]
ix = {r[0]: r for r in idx}
H = 10
COST = 0.0035
ser = {s: {r[0]: r for r in k if r[5] > 0} for s, k in K.items() if s in CAP}
last = {s: K[s][-1][2] for s in ser}
# close lookup
cls = {s: {d: rec[2] for d, rec in m.items()} for s, m in ser.items()}

def lim(s):
    return 0.20 if s[2:5] in ("300", "301", "688") else 0.10

def ttm_np(code, d0):
    reps = FIN.get(code, {})
    avail = {rd: r for rd, r in reps.items()
             if r.get("NOTICE_DATE") and r["NOTICE_DATE"][:10] <= d0
             and r.get("PARENT_NETPROFIT") is not None}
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

# members by industry (current snapshot)
by_ind = defaultdict(list)
for s, ind in IND.items():
    if s in ser:
        by_ind[ind].append(s)

def T(v):
    v = [x for x in v if x is not None]
    if len(v) < 3:
        return f"n={len(v)} 不足"
    m = st.mean(v)
    t = m / st.stdev(v) * math.sqrt(len(v))
    return f"{m*100:+.3f}%/期 t={t:.2f} 正占比{sum(x>0 for x in v)/len(v):.0%} n={len(v)}"

def tstat(v):
    v = [x for x in v if x is not None]
    if len(v) < 3:
        return None, None, len(v)
    m = st.mean(v)
    t = m / st.stdev(v) * math.sqrt(len(v))
    return m, t, len(v)

def industry_rs(s, d0, t, min_peers, include_self):
    """Return (ok, not_ok, unk, detail) for one stock. ok/not/unk mutually exclusive."""
    ind = IND.get(s)
    if not ind:
        return "unk", None
    peers = [p for p in by_ind[ind] if include_self or p != s]
    # n-day returns for n=5,10,20
    rsn = []
    for n in (5, 10, 20):
        d_prev = dates[t - n]
        rets = []
        for p in peers:
            cp = cls[p]
            if d0 in cp and d_prev in cp and cp[d_prev] > 0:
                rets.append(cp[d0] / cp[d_prev] - 1)
        if len(rets) < min_peers:
            return "unk", {"ind": ind, "n": n, "n_peers": len(rets)}
        ind_r = st.mean(rets)
        bench = ix[d0][2] / ix[d_prev][2] - 1
        rsn.append(ind_r - bench)
    flag = "ok" if all(x > 0 for x in rsn) else "not"
    return flag, {"ind": ind, "rs5": rsn[0], "rs10": rsn[1], "rs20": rsn[2]}

def run(min_peers=5, include_self=False):
    res = []
    for t in range(60, len(dates) - H - 1, H):
        d0, d1, dH = dates[t], dates[t + 1], dates[t + H]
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
        n_lab = sum(1 for _, s, _ in pool if s in IND)
        rows = []
        for cap_t, s, hist in pool:
            m = ser[s]
            if d1 not in m or dH not in m:
                continue
            c = [h[2] for h in hist]
            r20 = c[-1] / c[-21] - 1
            r5 = c[-1] / c[-6] - 1
            r10 = c[-1] / c[-11] - 1
            b = lambda n: ix[d0][2] / ix[dates[t - n]][2] - 1
            ma = lambda n: sum(c[-n:]) / n
            P = (r5 - b(5) > 0 and r10 - b(10) > 0 and r20 - b(20) > 0
                 and ma(5) > ma(10) > ma(20) > ma(60))
            o = m[d1][1]
            if o >= m[d0][2] * (1 + lim(s) - 0.002):
                continue
            ret = m[dH][2] / o - 1 - COST
            F = False
            fi = ttm_np(s[2:], d0)
            if fi and fi[1] is not None:
                ep = fi[0] / cap_t
                F = (0 < (1 / ep if ep else 0) < 40 if ep and ep > 0 else False) and fi[1] > 10
            flag, det = industry_rs(s, d0, t, min_peers, include_self)
            rows.append(dict(ret=ret, F=F, P=P, flag=flag, s=s))
        def g(L):
            return st.mean(x["ret"] for x in L) if L else None
        def wr(L):
            return sum(x["ret"] > 0 for x in L) / len(L) if L else None
        def br(L):
            return sum(x["ret"] > bench for x in L) / len(L) if L else None
        Prows = [x for x in rows if x["P"]]
        Pok = [x for x in Prows if x["flag"] == "ok"]
        Pnot = [x for x in Prows if x["flag"] == "not"]
        Punk = [x for x in Prows if x["flag"] == "unk"]
        FProws = [x for x in rows if x["P"] and x["F"]]
        FPok = [x for x in FProws if x["flag"] == "ok"]
        FPnot = [x for x in FProws if x["flag"] == "not"]
        FPunk = [x for x in FProws if x["flag"] == "unk"]
        res.append(dict(
            d=d0, below=below, bench=bench,
            n_pool=len(pool), n_lab=n_lab, cov=n_lab / len(pool) if pool else 0,
            nP=len(Prows), nPok=len(Pok), nPnot=len(Pnot), nPunk=len(Punk),
            nFP=len(FProws), nFPok=len(FPok), nFPnot=len(FPnot), nFPunk=len(FPunk),
            P=g(Prows), Pok=g(Pok), Pnot=g(Pnot),
            FP=g(FProws), FPok=g(FPok), FPnot=g(FPnot),
            wP=wr(Prows), wPok=wr(Pok), wPnot=wr(Pnot),
            wFP=wr(FProws), wFPok=wr(FPok), wFPnot=wr(FPnot),
            bPok=br(Pok), bPnot=br(Pnot),
            diffP=(g(Pok) - g(Pnot)) if Pok and Pnot else None,
            diffFP=(g(FPok) - g(FPnot)) if FPok and FPnot else None,
        ))
    return res

def report(res, title):
    lines = [f"== {title}  期数{len(res)}  区间 {res[0]['d']}~{res[-1]['d']}"]
    lines.append("主 P∧IND_OK − P∧IND_NOT: " + T([r["diffP"] for r in res]))
    dropped = sum(1 for r in res if r["diffP"] is None)
    lines.append(f"  因一组为空剔除的期数: {dropped}")
    lines.append("次 FP∧IND_OK − FP∧IND_NOT: " + T([r["diffFP"] for r in res]))
    lines.append(f"  平均覆盖 PIT800 有行业标签: {st.mean(r['cov'] for r in res):.1%}")
    lines.append(
        f"  平均人数 P {st.mean(r['nP'] for r in res):.1f}  "
        f"Pok {st.mean(r['nPok'] for r in res):.1f}  "
        f"Pnot {st.mean(r['nPnot'] for r in res):.1f}  "
        f"Punk {st.mean(r['nPunk'] for r in res):.1f}"
    )
    lines.append(
        f"  平均人数 FP {st.mean(r['nFP'] for r in res):.1f}  "
        f"FPok {st.mean(r['nFPok'] for r in res):.1f}  "
        f"FPnot {st.mean(r['nFPnot'] for r in res):.1f}  "
        f"FPunk {st.mean(r['nFPunk'] for r in res):.1f}"
    )
    lines.append("  P∧IND_OK 含费收益: " + T([r["Pok"] for r in res if r["Pok"] is not None]))
    lines.append("  P∧IND_NOT 含费收益: " + T([r["Pnot"] for r in res if r["Pnot"] is not None]))
    lines.append("  P 全组含费收益: " + T([r["P"] for r in res if r["P"] is not None]))
    lines.append("  含费胜率 P∧IND_OK: " + (f"{st.mean(r['wPok'] for r in res if r['wPok'] is not None):.1%}" if any(r['wPok'] is not None for r in res) else "NA"))
    lines.append("  含费胜率 P∧IND_NOT: " + (f"{st.mean(r['wPnot'] for r in res if r['wPnot'] is not None):.1%}" if any(r['wPnot'] is not None for r in res) else "NA"))
    return lines

# main
res = run(min_peers=5, include_self=False)
out = [f"L009 用时 {time.time()-t0:.1f}s  行业标签股票 {len(IND)}  其中有K线 {sum(1 for s in IND if s in ser)}  行业数 {len(by_ind)}"]
out += report(res, "主·leave-one-out 最少5同伴 / 全样本")
half = len(res) // 2
out += report(res[:half], "次·前半")
out += report(res[half:], "次·后半")
out += report([r for r in res if r["below"]], "次·沪深300<MA60")
out += report([r for r in res if not r["below"]], "次·沪深300>=MA60")

# robustness
res_self = run(min_peers=5, include_self=True)
out += report(res_self, "稳健·含自己等权 最少5同伴")
res3 = run(min_peers=3, include_self=False)
out += report(res3, "稳健·leave-one-out 最少3同伴")

text = "\n".join(out)
print(text)
(OUT / "bt_ind_rs.txt").write_text(text, encoding="utf-8")
# store period results of the main run only
slim = []
for r in res:
    slim.append({k: v for k, v in r.items()})
(OUT / "bt_ind_rs.json").write_text(json.dumps(slim, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", OUT / "bt_ind_rs.txt")
