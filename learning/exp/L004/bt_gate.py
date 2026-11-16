import json,math,statistics as st
def run(name,lo,hi):
    k=json.load(open(f"{name}_daily.json"))
    d=[x[0] for x in k]; o=[x[1][0] for x in k]; c=[x[1][1] for x in k]
    rows=[]
    i=59
    while i+10<len(k):
        ma=sum(c[i-59:i+1])/60
        if lo<=d[i]<=hi and o[i+1]>0:
            rows.append((d[i],c[i]<ma,c[i+10]/o[i+1]-1))
        i+=10
    return rows
def summ(rows,label):
    up=[r for _,dn,r in rows if not dn]; dn=[r for _,dnf,r in rows if dnf]
    def s(x): return (len(x),st.mean(x)*100,st.pstdev(x)*100,sum(v>0 for v in x)/len(x)*100)
    su,sd=s(up),s(dn)
    t=(st.mean(up)-st.mean(dn))/math.sqrt(st.variance(up)/len(up)+st.variance(dn)/len(dn))
    # runs of DOWN
    runs=0;prev=False
    for _,f,_r in rows:
        if f and not prev: runs+=1
        prev=f
    def path(gated):
        eq=1;peak=1;mdd=0
        for _,f,r in rows:
            if not(gated and f): eq*=1+r
            peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
        return eq-1,mdd
    bh=path(False);g=path(True)
    out=(f"{label}: N={len(rows)} UP n={su[0]} mean={su[1]:.2f}% sd={su[2]:.2f}% win={su[3]:.1f}% | "
         f"DOWN n={sd[0]} mean={sd[1]:.2f}% sd={sd[2]:.2f}% win={sd[3]:.1f}% DOWN段数={runs} | UP−DOWN={su[1]-sd[1]:.2f}pp t={t:.2f} | "
         f"一直持有 累计={bh[0]*100:.1f}% MDD={bh[1]*100:.1f}% ; 闸门 累计={g[0]*100:.1f}% MDD={g[1]*100:.1f}%")
    print(out); return out
res=[]
for nm in ["hs300","csi500"]:
    res.append(summ(run(nm,"2005-07-01","2024-05-31"),f"{nm} 样本外2005-07~2024-05"))
    res.append(summ(run(nm,"2024-06-01","2026-11-13"),f"{nm} 2024-06~(与L002重叠,仅描述)"))
# 事后稳健(标注): 去掉2007与2015年
rows=[r for r in run("hs300","2005-07-01","2024-05-31") if not(r[0][:4] in("2007","2015"))]
res.append(summ(rows,"[事后] hs300 样本外去掉2007/2015"))
rows=[r for r in run("hs300","2016-01-01","2024-05-31")]
res.append(summ(rows,"[事后] hs300 2016-01~2024-05"))
open("bt_gate.txt","w").write("\n".join(res)+"\n")
