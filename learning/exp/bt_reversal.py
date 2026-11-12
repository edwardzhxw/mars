# 前瞻无泄漏检验：信号用t日收盘及之前数据；t+1开盘买（涨停开盘不可买），t+H收盘卖；含费
import json,statistics as st,math
K=json.load(open('k640.json')); idx=K.pop('sh000300')
dates=[r[0] for r in idx]; di={d:i for i,d in enumerate(dates)}
H=10; COST=0.0035  # 佣金双边+印花税+滑点+小额最低5元近似
ser={}
for s,k in K.items():
    m={r[0]:r for r in k if r[5]>0}
    ser[s]=m
def lim(s): return 0.20 if s[2:5] in('300','301','688') else 0.10
ix={r[0]:r for r in idx}
res=[]  # per period
for t in range(60,len(dates)-H-1,H):
    d0,d1,dH=dates[t],dates[t+1],dates[t+H]
    bench=ix[dH][2]/ix[d1][1]-1
    rows=[]
    for s,m in ser.items():
        if d0 not in m or d1 not in m or dH not in m: continue
        hist=[m[dates[j]] for j in range(t-60,t+1) if dates[j] in m]
        if len(hist)<55: continue
        c=[h[2] for h in hist]
        r20=c[-1]/c[-21]-1; r5=c[-1]/c[-6]-1; r10=c[-1]/c[-11]-1
        b=lambda n: ix[d0][2]/ix[dates[t-n]][2]-1
        ma=lambda n: sum(c[-n:])/n
        mine=(r5-b(5)>0 and r10-b(10)>0 and r20-b(20)>0 and ma(5)>ma(10)>ma(20)>ma(60))
        o=m[d1][1]
        if o>=m[d0][2]*(1+lim(s)-0.002): continue  # 涨停开盘买不到
        ret=m[dH][2]/o-1-COST
        rows.append((r20,ret,mine))
    if len(rows)<200: continue
    rows.sort(key=lambda x:x[0]); n=len(rows); q=n//5
    g=lambda L: sum(x[1] for x in L)/len(L)
    lo,hi=rows[:q],rows[-q:]; mi=[x for x in rows if x[2]]; al=rows
    res.append(dict(d=d0,n=n,bench=bench-0.0,all=g(al),lo=g(lo),hi=g(hi),mine=g(mi) if mi else None,nm=len(mi),
        lo_win=sum(x[1]>0 for x in lo)/len(lo),hi_win=sum(x[1]>0 for x in hi)/len(hi),mine_win=(sum(x[1]>0 for x in mi)/len(mi)) if mi else None,all_win=sum(x[1]>0 for x in al)/n))
def summ(key,L):
    v=[r[key]-r['bench'] for r in L if r[key] is not None]
    m=st.mean(v); sd=st.stdev(v); return f"{key}: 期数{len(v)} 平均超额{m*100:.2f}% t={m/sd*math.sqrt(len(v)):.2f} 超额>0期占比{sum(x>0 for x in v)/len(v):.0%}"
out=[]
for name,L in [('全样本',res),('前半',res[:len(res)//2]),('后半',res[len(res)//2:])]:
    out.append(f"== {name} {L[0]['d']}~{L[-1]['d']}")
    for k in ['all','lo','hi','mine']: out.append(summ(k,L))
    for k in ['all_win','lo_win','hi_win','mine_win']:
        v=[r[k] for r in L if r[k] is not None]; out.append(f"{k} 平均个股绝对胜率(含费) {st.mean(v):.1%}")
out.append("lo-hi 价差: "+summ('lo',[dict(r,bench=r['hi']) for r in res]))
out.append(f"mine 平均每期入选数 {st.mean([r['nm'] for r in res]):.1f}")
print("\n".join(out)); json.dump(res,open('bt_reversal_result.json','w'),ensure_ascii=False,indent=0)
