# L002 审计 L001：①幸存者偏差量化（今日市值前800等权 vs 官方中证800等权000842，同口径 t收→t+H收）②重叠/t统计复核
import json,statistics as st,math
K=json.load(open('k640.json')); idx=K.pop('sh000300')
dates=[r[0] for r in idx]
E={x['tradeDate'][:4]+'-'+x['tradeDate'][4:6]+'-'+x['tradeDate'][6:]:x['close'] for x in json.load(open('L002/csi000842.json'))['data'] if x['close']}
ser={s:{r[0]:r for r in k if r[5]>0} for s,k in K.items()}
H=10; gaps=[]
for t in range(60,len(dates)-H-1,H):
    d0,dH=dates[t],dates[t+H]
    if d0 not in E or dH not in E: continue
    v=[m[dH][2]/m[d0][2]-1 for m in ser.values() if d0 in m and dH in m]
    pool=sum(v)/len(v); ew=E[dH]/E[d0]-1; hs=[r for r in idx if r[0]==dH][0][2]/[r for r in idx if r[0]==d0][0][2]-1
    gaps.append((d0,pool,ew,hs))
g=[p-e for _,p,e,_ in gaps]; h=[e-s for _,_,e,s in gaps]
tt=lambda v: st.mean(v)/st.stdev(v)*math.sqrt(len(v))
print(f"期数{len(g)}  今日前800等权-官方800等权 均值{st.mean(g)*100:.2f}%/期 t={tt(g):.2f} 为正占比{sum(x>0 for x in g)/len(g):.0%}")
print(f"官方800等权-沪深300 均值{st.mean(h)*100:.2f}%/期 t={tt(h):.2f}")
half=len(g)//2; print('前半偏差',round(st.mean(g[:half])*100,2),'后半偏差',round(st.mean(g[half:])*100,2))
# 累计
import functools
cp=functools.reduce(lambda a,x:a*(1+x[1]),gaps,1); ce=functools.reduce(lambda a,x:a*(1+x[2]),gaps,1); ch=functools.reduce(lambda a,x:a*(1+x[3]),gaps,1)
print(f"累计 池等权{cp-1:.1%} 官方800等权{ce-1:.1%} 沪深300{ch-1:.1%}  区间{gaps[0][0]}~")
# L001结果：一阶自相关（非重叠期之间残余相关）
R=json.load(open('bt_reversal_result.json'))
for k in ['all','hi','mine','lo']:
    v=[r[k]-r['bench'] for r in R if r[k] is not None]
    m=st.mean(v); ac=sum((v[i]-m)*(v[i-1]-m) for i in range(1,len(v)))/sum((x-m)**2 for x in v)
    # 扣除幸存者偏差后的超额（逐期减去 pool-ew 差，近似；口径不同：L001是t+1开盘起）
    print(k,'超额',round(m*100,2),'t',round(tt(v),2),'lag1自相关',round(ac,2))
json.dump(gaps,open('L002/survivorship_gap.json','w'))
