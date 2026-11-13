#!/usr/bin/env python3
"""One-shot monitor: live quotes -> mark-to-market + signals. Never trades."""
import json, os, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_quotes import fetch, TZ
BASE = "/workspace/ashare-sim"
DD, GAIN, DAY = -5.0, 8.0, 3.0

def main():
    acct = json.load(open(f"{BASE}/account.json"))
    wl_path = f"{BASE}/watchlist.json"
    wl = json.load(open(wl_path)).get("codes", []) if os.path.exists(wl_path) else []
    pos = acct["positions"]; codes = [p["code"] for p in pos]
    codes += [c for c in wl if c not in codes]
    q = fetch(codes); qm = {x["code"]: x for x in q["quotes"]}
    now = datetime.datetime.now(TZ)
    in_session = now.weekday() < 5 and (("09:30" <= now.strftime("%H:%M") <= "11:30") or ("13:00" <= now.strftime("%H:%M") <= "15:00"))
    reasons, rows, mv = [], [], 0.0
    for p in pos:
        x = qm.get(p["code"])
        if not x:
            reasons.append(f"{p['code']} 无行情，无法盯盘"); rows.append({"code": p["code"], "error": "no quote"}); continue
        val = x["price"]*p["shares"]; mv += val
        cost = p.get("cost_with_fees", p["avg_cost"]*p["shares"])
        pnl_pct = round((val/cost-1)*100, 2)
        sellable = now.date().isoformat() >= p.get("tradable_from", "")
        r = dict(code=p["code"], name=x["name"], shares=p["shares"], price=x["price"], chg_pct=x["chg_pct"],
                 high=x["high"], low=x["low"], market_value=round(val, 2), cost=cost,
                 pnl=round(val-cost, 2), pnl_pct=pnl_pct, sellable_today=sellable, raw_time=x["raw_time"], flags=[])
        if pnl_pct <= DD: r["flags"].append(f"较成本回撤{pnl_pct}%≥5%")
        if pnl_pct >= GAIN: r["flags"].append(f"较成本盈利{pnl_pct}%≥8%")
        if x["chg_pct"] is not None and abs(x["chg_pct"]) >= DAY: r["flags"].append(f"日内涨跌{x['chg_pct']}%≥3%")
        for fl in r["flags"]:
            reasons.append(f"{x['name']}({p['code']}) {fl}" + ("" if sellable else "（T+1今日不可卖）"))
        rows.append(r)
    watch = []
    for c in wl:
        x = qm.get(c)
        if x:
            watch.append(x)
            if x["chg_pct"] is not None and abs(x["chg_pct"]) >= DAY:
                reasons.append(f"自选 {x['name']}({c}) 日内涨跌{x['chg_pct']}%")
    cash = acct["cash"]; total = round(cash+mv, 2)
    init = acct["rules"]["initial_cash"]
    cash_note = f"可用现金{cash}元，约占{round(cash/total*100,1)}%；单笔最低佣金5元" if total else ""
    decision = {"actionable": bool(reasons), "reasons": reasons, "positions": rows, "cash": cash}
    snap = {"as_of": q["as_of"], "source": q["source"], "in_trading_session": in_session,
            "holdings_market_value": round(mv, 2), "total_assets": total,
            "pnl_vs_initial": round(total-init, 2), "pnl_pct_vs_initial": round((total/init-1)*100, 3),
            "cash_note": cash_note, "watchlist": watch, "missing": q.get("missing", []),
            "errors": q.get("errors", []), "decision": decision}
    json.dump(snap, open(f"{BASE}/last_monitor.json", "w"), ensure_ascii=False, indent=2)
    print(f"[{q['as_of']}] 来源 {q['source']} | {'交易时段' if in_session else '非交易时段(行情为最近成交/收盘)'}")
    for r in rows:
        if "error" in r: print(f"  {r['code']} 无行情"); continue
        print(f"  {r['name']} {r['price']} ({r['chg_pct']:+}%) 持仓盈亏 {r['pnl']:+} ({r['pnl_pct']:+}%) {'可卖' if r['sellable_today'] else 'T+1锁定'}")
    print(f"  总资产 {total}  现金 {cash}  较初始 {snap['pnl_vs_initial']:+} | {cash_note}")
    print(json.dumps(decision, ensure_ascii=False, indent=2))
    return 0 if q["quotes"] else 1

if __name__ == "__main__":
    sys.exit(main())
