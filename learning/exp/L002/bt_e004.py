import json,statistics as st,math
exec(open('L002/bt_fund_pit.py').read().split("res=[]; lagcheck=[]")[0])
V=[];X=[];XT=[];VW=[];AW=[]
for t in range(60,len(dates)-H-1,H):
    d0,d1,dH=dates[t],dates[t+1],dates[t+H]
    bench=ix[dH][2]/ix[d1][1]-1
    rows=[]
    for s,m in ser.items():
        if d0 not in m or d1 not in m or dH not in m: continue
        hist=[m[dates[j]] for j in range(t-60,t+1) if dates[j] in m]
        if len(hist)<55: continue
        c=[h[2] for h in hist]
        mx=max(c[i]/c[i-1]-1 for i in range(len(c)-20,len(c)))
        o=m[d1][1]
        if o>=m[d0][2]*(1+lim(s)-0.002): continue
        ret=m[dH][2]/o-1-COST
        fi=ttm_np(s[2:],d0); ep=None
        if fi: ep=fi[0]/(U[s]['f20']*m[d0][2]/last[s])
        rows.append((ret,ep,mx))
    if len(rows)<200: continue
    A=st.mean(r[0] for r in rows)
    pos=sorted([r for r in rows if r[1] is not None and r[1]>0],key=lambda r:-r[1]); v=pos[:int(len(rows)*0.3)]
    V.append(st.mean(r[0] for r in v)-A); VW.append(sum(r[0]>bench for r in v)/len(v)); AW.append(sum(r[0]>bench for r in rows)/len(rows))
    bym=sorted(rows,key=lambda r:-r[2]); k=len(rows)//10
    X.append(st.mean(r[0] for r in bym[k:])-A); XT.append(st.mean(r[0] for r in bym[:k])-A)
def T(v): m=st.mean(v); return f"{m*100:+.2f}%/期 t={m/st.stdev(v)*math.sqrt(len(v)):.2f} 正占比{sum(x>0 for x in v)/len(v):.0%}"
h=len(V)//2
out=["E004a EP前30%−全池: "+T(V)+f" | 前半 {T(V[:h])} | 后半 {T(V[h:])}",
     f"   EP前30% 跑赢沪深300个股占比 {st.mean(VW):.1%}，全池 {st.mean(AW):.1%}",
     "E004b 剔除MAX最高10%后−全池: "+T(X), "E004b MAX最高10%组−全池: "+T(XT)+f" | 前半 {T(XT[:h])} | 后半 {T(XT[h:])}"]
print("\n".join(out)); open('L002/bt_e004.txt','w').write("\n".join(out))
