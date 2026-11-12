# E002：生产基本面门槛的点时(PIT)近似检验。按 L002/PREREG.md 执行，不做参数搜索。
import json,statistics as st,math
K=json.load(open('k640.json')); idx=K.pop('sh000300')
FIN=json.load(open('L002/fin_pit.json'))
U={('sh' if x['f13']==1 else 'sz')+x['f12']:x for x in json.load(open('/workspace/cand/universe.json'))}
dates=[r[0] for r in idx]; ix={r[0]:r for r in idx}
H=10; COST=0.0035
ser={s:{r[0]:r for r in k if r[5]>0} for s,k in K.items()}
last={s:k[-1][2] for s,k in K.items()}
def lim(s): return 0.20 if s[2:5] in('300','301','688') else 0.10
def ttm_np(code,d0):
    """返回 (TTM归母净利, 最新累计同比SJLTZ, 所用报告期) ，只用 NOTICE_DATE<=d0 的报告。"""
    reps=FIN.get(code,{})
    avail={rd:r for rd,r in reps.items() if r.get('NOTICE_DATE') and r['NOTICE_DATE'][:10]<=d0 and r.get('PARENT_NETPROFIT') is not None}
    if not avail: return None
    rd=max(avail); r=avail[rd]; y,md=rd[:4],rd[5:]
    if md=='12-31': ttm=r['PARENT_NETPROFIT']
    else:
        fy=avail.get(f"{int(y)-1}-12-31"); py=avail.get(f"{int(y)-1}-{md}")
        if not fy or not py: return None
        ttm=r['PARENT_NETPROFIT']+fy['PARENT_NETPROFIT']-py['PARENT_NETPROFIT']
    return ttm,r.get('SJLTZ'),rd
res=[]; lagcheck=[]
for t in range(60,len(dates)-H-1,H):
    d0,d1,dH=dates[t],dates[t+1],dates[t+H]
    bench=ix[dH][2]/ix[d1][1]-1
    c300=[ix[dates[j]][2] for j in range(t-59,t+1)]; below=ix[d0][2]<sum(c300)/60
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
        F=False; fi=ttm_np(s[2:],d0)
        if fi and fi[1] is not None:
            cap_t=U[s]['f20']*m[d0][2]/last[s]
            pe=cap_t/fi[0] if fi[0]>0 else -1
            F=(0<pe<40) and fi[1]>10
            lagcheck.append(fi[2])
        rows.append((ret,F,P))
    if len(rows)<200: continue
    g=lambda L:(sum(x[0] for x in L)/len(L)) if L else None
    w=lambda L:(sum(x[0]>0 for x in L)/len(L)) if L else None
    A=rows; Fl=[x for x in rows if x[1]]; Pl=[x for x in rows if x[2]]; FP=[x for x in rows if x[1] and x[2]]
    res.append(dict(d=d0,below=below,bench=bench,A=g(A),F=g(Fl),P=g(Pl),FP=g(FP),nF=len(Fl),nP=len(Pl),nFP=len(FP),
        wA=w(A),wF=w(Fl),wFP=w(FP),bA=sum(x[0]>bench for x in A)/len(A),bF=(sum(x[0]>bench for x in Fl)/len(Fl)) if Fl else None,
        bFP=(sum(x[0]>bench for x in FP)/len(FP)) if FP else None))
def T(v): m=st.mean(v); return m, m/st.stdev(v)*math.sqrt(len(v)) if len(v)>2 else float('nan')
def rep(L,tag):
    o=[f"== {tag} 期数{len(L)}"]
    for a,b in [('F','A'),('FP','F'),('P','A'),('FP','A')]:
        v=[r[a]-r[b] for r in L if r[a] is not None and r[b] is not None]
        if len(v)>2: m,t=T(v); o.append(f"{a}-{b}: {m*100:+.2f}%/期 t={t:.2f} 正占比{sum(x>0 for x in v)/len(v):.0%} n={len(v)}")
    for k in ['A','F','FP']:
        v=[r[k]-r['bench'] for r in L if r[k] is not None]; m,t=T(v); o.append(f"{k}-沪深300(含池偏差): {m*100:+.2f}% t={t:.2f}")
    for k in ['wA','wF','wFP','bA','bF','bFP']:
        v=[r[k] for r in L if r[k] is not None]; o.append(f"{k} {st.mean(v):.1%}")
    o.append(f"平均入选数 F {st.mean(r['nF'] for r in L):.0f} P {st.mean(r['nP'] for r in L):.0f} FP {st.mean(r['nFP'] for r in L):.1f}")
    return o
out=rep(res,'全样本')+rep(res[:len(res)//2],'前半')+rep(res[len(res)//2:],'后半')+rep([r for r in res if r['below']],'沪深300<MA60')+rep([r for r in res if not r['below']],'沪深300>=MA60')
from collections import Counter; out.append('所用报告期分布: '+str(sorted(Counter(lagcheck).items())))
print("\n".join(out)); json.dump(res,open('L002/bt_fund_pit_result.json','w'),ensure_ascii=False,indent=0)
open('L002/bt_fund_pit_result.txt','w').write("\n".join(out))
