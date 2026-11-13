#!/usr/bin/env python3
"""Fetch live A-share quotes. Primary: Tencent qt; fallbacks: Sina hq, East Money push2."""
import json, sys, urllib.request, datetime
ACCOUNT = "/workspace/ashare-sim/account.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
TZ = datetime.timezone(datetime.timedelta(hours=8))

def mkt(code):  # sh for 5/6/9 prefixes, else sz
    return "sh" if code[0] in "569" else ("bj" if code[0] in "48" else "sz")

def get(url, headers=None):
    h = {"User-Agent": UA}; h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=8) as r:
        return r.read()

def f(x):
    try: return float(x)
    except Exception: return None

def tencent(codes):
    txt = get("https://qt.gtimg.cn/q=" + ",".join(mkt(c)+c for c in codes)).decode("gbk", "ignore")
    out = {}
    for line in txt.split(";"):
        if '="' not in line: continue
        p = line.split('="', 1)[1].rstrip('"\n').split("~")
        if len(p) < 38 or not f(p[3]): continue
        out[p[2]] = dict(code=p[2], name=p[1], price=f(p[3]), prev_close=f(p[4]), chg_pct=f(p[32]),
                         high=f(p[33]), low=f(p[34]), volume=int(f(p[6]) or 0)*100, raw_time=p[30])
    return out

def sina(codes):
    txt = get("https://hq.sinajs.cn/list=" + ",".join(mkt(c)+c for c in codes),
              {"Referer": "https://finance.sina.com.cn"}).decode("gbk", "ignore")
    out = {}
    for line in txt.splitlines():
        if '="' not in line: continue
        code = line.split("=")[0][-6:]; p = line.split('="')[1].strip('";').split(",")
        if len(p) < 32 or not f(p[3]): continue
        prev = f(p[2]); price = f(p[3])
        out[code] = dict(code=code, name=p[0], price=price, prev_close=prev,
                         chg_pct=round((price/prev-1)*100, 2) if prev else None,
                         high=f(p[4]), low=f(p[5]), volume=int(f(p[8]) or 0), raw_time=f"{p[30]} {p[31]}")
    return out

def eastmoney(codes):
    secids = ",".join(("1." if mkt(c) == "sh" else "0.")+c for c in codes)
    d = json.loads(get("https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&fields=f2,f3,f5,f12,f14,f15,f16,f18,f124&secids="+secids))
    out = {}
    for it in ((d.get("data") or {}).get("diff") or []):
        if not isinstance(it.get("f2"), (int, float)): continue
        out[it["f12"]] = dict(code=it["f12"], name=it["f14"], price=it["f2"], prev_close=it.get("f18"),
                              chg_pct=it.get("f3"), high=it.get("f15"), low=it.get("f16"),
                              volume=(it.get("f5") or 0)*100,
                              raw_time=datetime.datetime.fromtimestamp(it.get("f124") or 0, TZ).isoformat())
    return out

SOURCES = [("tencent:qt.gtimg.cn", tencent), ("sina:hq.sinajs.cn", sina), ("eastmoney:push2", eastmoney)]

def fetch(codes):
    got, used, errors = {}, [], []
    for name, fn in SOURCES:
        need = [c for c in codes if c not in got]
        if not need: break
        try:
            r = fn(need)
            if r: used.append(name); got.update(r)
        except Exception as e:
            errors.append(f"{name}: {e}")
    res = {"as_of": datetime.datetime.now(TZ).isoformat(timespec="seconds"), "source": "+".join(used),
           "quotes": [got[c] for c in codes if c in got]}
    miss = [c for c in codes if c not in got]
    if miss: res["missing"] = miss
    if errors: res["errors"] = errors
    return res

def default_codes():
    return [p["code"] for p in json.load(open(ACCOUNT))["positions"]]

if __name__ == "__main__":
    codes = sys.argv[1:] or default_codes()
    r = fetch(codes)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    sys.exit(0 if r["quotes"] else 1)
