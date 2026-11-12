# 全A（沪深，不含北交所）当前总市值(腾讯qt字段45, 亿元) + 640日前复权K线，用于构造“当期市值前800”点时股票池
import json,subprocess,concurrent.futures as cf
H=["-A","Mozilla/5.0 (X11; Linux x86_64) Chrome/124","-H","Referer: https://gu.qq.com/"]
F=json.load(open('/workspace/cand/fin.json'))
codes=sorted(c for c in F if c[0] in '036')
syms=[('sh' if c[0]=='6' else 'sz')+c for c in codes]
cap={}
for i in range(0,len(syms),60):
    b=syms[i:i+60]
    r=subprocess.run(["curl","-s","-m","20",*H,"https://qt.gtimg.cn/q="+",".join(b)],capture_output=True).stdout.decode('gbk','ignore')
    for line in r.split(';'):
        if '~' not in line: continue
        f=line.split('~'); s=line.split('=')[0].strip().replace('v_','')
        try: cap[s]=float(f[45])
        except: pass
print('cap',len(cap),flush=True)
def get(sym):
    url=f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={sym},day,,,640,qfq"
    for _ in range(3):
        try:
            d=json.loads(subprocess.run(["curl","-s","-m","25",*H,url],capture_output=True).stdout)["data"][sym]
            k=d.get("qfqday") or d.get("day")
            if k: return sym,[[x[0],float(x[1]),float(x[2]),float(x[3]),float(x[4]),float(x[5])] for x in k]
        except Exception: pass
    return sym,None
out={}
with cf.ThreadPoolExecutor(10) as ex:
    for n,(s,k) in enumerate(ex.map(get,[s for s in syms if s in cap])):
        if k: out[s]=k
        if n%500==0: print(n,flush=True)
json.dump({'cap':cap,'k':out},open('kall.json','w'))
print('done',len(out),flush=True)
