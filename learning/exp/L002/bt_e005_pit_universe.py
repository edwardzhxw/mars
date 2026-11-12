# E005：当期估算市值前800点时池，重跑 E002/E004 检验（见 PREREG.md）
import json,statistics as st,math
D=json.load(open('L002/kall.json')); CAP=D['cap']; K=D['k']
FIN=json.load(open('L002/fin_pit_all.json'))
idx=json.load(open('k640.json'))['sh000300']
E={x['tradeDate'][:4]+'-'+x['tradeDate'][4:6]+'-'+x['tradeDate'][6:]:x['close'] for x in json.load(open('L002/csi000842.json'))['data'] if x['close']}
dates=[r[0] for r in idx]; ix={r[0]:r for r in idx}
H=10; COST=0.0035
ser={s:{r[0]:r for r in k if r[5]>0} for s,k in K.items() if s in CAP}
last={s:K[s][-1][2] for s in ser}
def lim(s): return 0.20 if s[2:5] in('300','301','688') else 0.10
def ttm_np(code,d0):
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
res=[]
for t in range(60,len(dates)-H-1,H):
    d0,d1,dH=dates[t],dates[t+1],dates[t+H]
    bench=ix[dH][2]/ix[d1][1]-1
    cand=[]
    for s,m in ser.items():
        if d0 not in m: continue
        hist=[m[dates[j]] for j in range(t-60,t+1) if dates[j] in m]
        if len(hist)<55: continue
        cand.append((CAP[s]*1e8*m[d0][2]/last[s],s,hist))
    cand.sort(reverse=True); pool=cand[:800]
    cc=[m for _,s,_ in pool for m in [ser[s]] if dH in m]
    ew_cc=st.mean(m[dH][2]/m[d0][2]-1 for m in cc)   # 有效性检查：收→收（停牌至dH缺失的剔除）
    rows=[]
    for cap_t,s,hist in pool:
        m=ser[s]
        if d1 not in m or dH not in m: continue
        c=[h[2] for h in hist]
        r20=c[-1]/c[-21]-1; r5=c[-1]/c[-6]-1; r10=c[-1]/c[-11]-1
        b=lambda n: ix[d0][2]/ix[dates[t-n]][2]-1
        ma=lambda n: sum(c[-n:])/n
        P=(r5-b(5)>0 and r10-b(10)>0 and r20-b(20)>0 and ma(5)>ma(10)>ma(20)>ma(60))
        mx=max(c[i]/c[i-1]-1 for i in range(len(c)-20,len(c)))
        o=m[d1][1]
        if o>=m[d0][2]*(1+lim(s)-0.002): continue
        ret=m[dH][2]/o-1-COST
        F=False; ep=None; fi=ttm_np(s[2:],d0)
        if fi:
            ep=fi[0]/cap_t
            if fi[1] is not None: F=(0<1/ep<40 if ep>0 else False) and fi[1]>10
        rows.append(dict(ret=ret,F=F,P=P,ep=ep,mx=mx))
    A=st.mean(r['ret'] for r in rows)
    g=lambda L: st.mean(x['ret'] for x in L) if L else None
    Fl=[x for x in rows if x['F']]; Pl=[x for x in rows if x['P']]; FP=[x for x in rows if x['F'] and x['P']]
    pos=sorted([x for x in rows if x['ep'] and x['ep']>0],key=lambda x:-x['ep'])[:int(len(rows)*0.3)]
    bym=sorted(rows,key=lambda x:-x['mx'])[:len(rows)//10]
    res.append(dict(d=d0,bench=bench,gap=(ew_cc-(E[dH]/E[d0]-1)) if d0 in E and dH in E else None,
      A=A,F=g(Fl),P=g(Pl),FP=g(FP),V=g(pos),MX=g(bym),nF=len(Fl),nP=len(Pl),nFP=len(FP),
      wA=sum(x['ret']>bench for x in rows)/len(rows),wFP=(sum(x['ret']>bench for x in FP)/len(FP)) if FP else None,
      aA=sum(x['ret']>0 for x in rows)/len(rows),aFP=(sum(x['ret']>0 for x in FP)/len(FP)) if FP else None,
      below=ix[d0][2]<st.mean(ix[dates[j]][2] for j in range(t-59,t+1))))
def T(v):
    v=[x for x in v if x is not None]; m=st.mean(v); return f"{m*100:+.2f}%/期 t={m/st.stdev(v)*math.sqrt(len(v)):.2f} 正占比{sum(x>0 for x in v)/len(v):.0%} n={len(v)}"
o=["有效性 池等权−官方800等权(收→收): "+T([r['gap'] for r in res])]
for tag,L in [('全样本',res),('前半',res[:len(res)//2]),('后半',res[len(res)//2:]),('沪深300<MA60',[r for r in res if r['below']]),('沪深300>=MA60',[r for r in res if not r['below']])]:
    o.append(f"== {tag}")
    for a,b in [('F','A'),('FP','F'),('P','A'),('FP','A'),('V','A'),('MX','A')]:
        o.append(f"{a}−{b}: "+T([r[a]-r[b] for r in L if r[a] is not None and r[b] is not None]))
    o.append("A−沪深300(含费): "+T([r['A']-r['bench'] for r in L]))
    o.append(f"个股跑赢沪深300占比 全池{st.mean(r['wA'] for r in L):.1%} FP{st.mean(r['wFP'] for r in L if r['wFP'] is not None):.1%}；含费绝对胜率 全池{st.mean(r['aA'] for r in L):.1%} FP{st.mean(r['aFP'] for r in L if r['aFP'] is not None):.1%}；平均入选 F{st.mean(r['nF'] for r in L):.0f} P{st.mean(r['nP'] for r in L):.0f} FP{st.mean(r['nFP'] for r in L):.1f}")
print("\n".join(o)); open('L002/bt_e005.txt','w').write("\n".join(o)); json.dump(res,open('L002/bt_e005_result.json','w'),indent=0)
