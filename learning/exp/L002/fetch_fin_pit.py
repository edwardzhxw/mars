# 抓东财业绩报表历史各期（含首次公告日 NOTICE_DATE），用于点时(PIT)近似检验。只读公开接口。
import json,subprocess,time,urllib.parse
U=json.load(open('/workspace/cand/universe.json')); codes={x['f12'] for x in U}
RD=['2023-03-31','2023-06-30','2023-09-30','2023-12-31','2024-03-31','2024-06-30','2024-09-30','2024-12-31',
    '2025-03-31','2025-06-30','2025-09-30','2025-12-31','2026-03-31','2026-06-30','2026-09-30']
cols='SECURITY_CODE,REPORTDATE,BASIC_EPS,SJLTZ,PARENT_NETPROFIT,WEIGHTAVG_ROE,NOTICE_DATE,UPDATE_DATE'
out={}
for rd in RD:
    p=1
    while True:
        f=urllib.parse.quote(f"(REPORTDATE='{rd}')")
        url=f"https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_LICO_FN_CPD&columns={cols}&filter={f}&pageNumber={p}&pageSize=500&sortColumns=SECURITY_CODE&sortTypes=1"
        for _ in range(3):
            try:
                d=json.loads(subprocess.run(['curl','-s','-m','25','-A','Mozilla/5.0',url],capture_output=True).stdout); break
            except Exception: time.sleep(2); d=None
        if not d or not d.get('result'): break
        for r in d['result']['data']:
            if r['SECURITY_CODE'] in codes: out.setdefault(r['SECURITY_CODE'],{})[rd]=r
        if p>=d['result']['pages']: break
        p+=1; time.sleep(0.3)
    print(rd,sum(rd in v for v in out.values()),flush=True)
json.dump(out,open('fin_pit.json','w'),ensure_ascii=False)
