import json,statistics as st,math
K=json.load(open('k640.json')); idx=K.pop('sh000300')
from collections import defaultdict
on=defaultdict(list); intra=defaultdict(list)
for s,k in K.items():
    for a,b in zip(k,k[1:]):
        if a[2]>0 and b[1]>0 and b[5]>0: on[b[0]].append(b[1]/a[2]-1); intra[b[0]].append(b[2]/b[1]-1)
def T(v): m=st.mean(v); return m*1e4, m/st.stdev(v)*math.sqrt(len(v))
o=[st.mean(v) for d,v in sorted(on.items()) if len(v)>300]; i=[st.mean(intra[d]) for d,v in sorted(on.items()) if len(v)>300]
print(f"池等权 日数{len(o)} 隔夜 {T(o)[0]:.1f}bp t={T(o)[1]:.2f} | 日内 {T(i)[0]:.1f}bp t={T(i)[1]:.2f}  隔夜<0天数占比 {sum(x<0 for x in o)/len(o):.0%}")
io=[b[1]/a[2]-1 for a,b in zip(idx,idx[1:])]; ii=[b[2]/b[1]-1 for b in idx[1:]]
print(f"沪深300 隔夜 {T(io)[0]:.1f}bp t={T(io)[1]:.2f} | 日内 {T(ii)[0]:.1f}bp t={T(ii)[1]:.2f}")
h=len(o)//2; print('前半 隔夜',round(T(o[:h])[0],1),'日内',round(T(i[:h])[0],1),' 后半 隔夜',round(T(o[h:])[0],1),'日内',round(T(i[h:])[0],1))
