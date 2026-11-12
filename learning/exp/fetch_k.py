import json,subprocess,sys,concurrent.futures as cf,os
H=["-A","Mozilla/5.0 (X11; Linux x86_64) Chrome/124","-H","Referer: https://gu.qq.com/"]
u=json.load(open('/workspace/cand/universe.json'))
syms=[('sh' if x['f13']==1 else 'sz')+x['f12'] for x in u if x['f13'] in (0,1)]+['sh000300']
out={}
def get(sym):
    url=f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={sym},day,,,640,qfq"
    for _ in range(3):
        try:
            r=subprocess.run(["curl","-s","-m","25",*H,url],capture_output=True).stdout
            d=json.loads(r)["data"][sym]; k=d.get("qfqday") or d.get("day")
            if k: return sym,[[x[0],float(x[1]),float(x[2]),float(x[3]),float(x[4]),float(x[5])] for x in k]
        except Exception as e: pass
    return sym,None
with cf.ThreadPoolExecutor(8) as ex:
    for s,k in ex.map(get,syms):
        if k: out[s]=k
json.dump(out,open('k640.json','w'))
print(len(syms),len(out))
