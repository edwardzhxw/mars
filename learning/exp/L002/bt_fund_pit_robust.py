# E002 事后稳健性 R1/R2（见 PREREG.md）。复用 bt_fund_pit 的口径。
import json,statistics as st,math
exec(open('L002/bt_fund_pit.py').read().split("res=[]; lagcheck=[]")[0])
out=[]
R1=[];R2a=[];R2b=[]
for t in range(60,len(dates)-H-1,H):
    d0,d1,dH=dates[t],dates[t+1],dates[t+H]
    rows=[]
    for s,m in ser.items():
        if d0 not in m or d1 not in m or dH not in m: continue
        hist=[m[dates[j]] for j in range(t-60,t+1) if dates[j] in m]
        if len(hist)<55: continue
        c=[h[2] for h in hist]
        r20=c[-1]/c[-21]-1; r5=c[-1]/c[-6]-1; r10=c[-1]/c[-11]-1
        b=lambda n: ix[d0][2]/ix[dates[t-n]][2]-1
        ma=lambda n: sum(c[-n:])/n
        P=(r5-b(5)>0 and r10-b(10)>0 and r20-b(20)>0 and ma(5)>ma(10)>ma(20)>ma(60))
        o=m[d1][1]
        if o>=m[d0][2]*(1+lim(s)-0.002): continue
        ret=m[dH][2]/o-1-COST
        cap_t=U[s]['f20']*m[d0][2]/last[s]
        F=False; fi=ttm_np(s[2:],d0)
        if fi and fi[1] is not None:
            pe=cap_t/fi[0] if fi[0]>0 else -1; F=(0<pe<40) and fi[1]>10
        rows.append(dict(ret=ret,F=F,P=P,cap=cap_t,ind=U[s]['f100']))
    if len(rows)<200: continue
    big=sorted(rows,key=lambda x:-x['cap'])[:400]
    fb=[x['ret'] for x in big if x['F']]; R1.append(st.mean(fb)-st.mean(x['ret'] for x in big))
    from collections import defaultdict
    g=defaultdict(list)
    for x in rows: g[x['ind']].append(x['ret'])
    for x in rows: x['adj']=x['ret']-st.mean(g[x['ind']])
    fa=[x['adj'] for x in rows if x['F']]; fpa=[x['adj'] for x in rows if x['F'] and x['P']]
    R2a.append(st.mean(fa)-st.mean(x['adj'] for x in rows))
    if fpa: R2b.append(st.mean(fpa)-st.mean(fa))
def T(v): m=st.mean(v); return f"{m*100:+.2f}%/期 t={m/st.stdev(v)*math.sqrt(len(v)):.2f} 正占比{sum(x>0 for x in v)/len(v):.0%} n={len(v)}"
out=["R1 大市值前400内 F−A: "+T(R1),"R2 行业中性 F−A: "+T(R2a),"R2 行业中性 FP−F: "+T(R2b)]
print("\n".join(out)); open('L002/bt_fund_pit_robust.txt','w').write("\n".join(out))
