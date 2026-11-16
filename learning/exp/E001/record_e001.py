#!/usr/bin/env python3
"""E001 影子组合：按收盘编成、事后回填 t+1 开 / t+5·t+10 收，含费比较。

用法：
  python record_e001.py snapshot --date 2026-11-12 \\
      --metrics /workspace/ashare-sim/_screen_20261112/metrics.json \\
      --universe /workspace/ashare-sim/_screen_20261112/universe_top800.json \\
      --quotes /workspace/ashare-sim/_screen_20261112/tencent_quotes.json
  python record_e001.py update --asof 2026-11-13
  python record_e001.py status
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path("/workspace/ashare-sim/learning/exp/E001")
FORM_DIR = ROOT / "formations"
PRICE_DIR = ROOT / "prices"
LEDGER = ROOT / "ledger.json"
STATUS = ROOT / "status.md"
TZ = timezone(timedelta(hours=8))
RT_COST = 0.0035  # 股票组往返 0.35%；指数基准为 0
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

PRIMARY = ["G1", "G2", "G3", "G4", "G5"]
ALL_GROUPS = PRIMARY + ["G2x"]


def today_cn() -> date:
    return datetime.now(TZ).date()


def iso(d: date) -> str:
    return d.isoformat()


def parse_d(s: str) -> date:
    return date.fromisoformat(s[:10])


def load_json(path: Path):
    return json.loads(path.read_text())


def dump_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def is_st(name: str) -> bool:
    n = name or ""
    return "ST" in n or "st" in n


def limit_pct(code: str, name: str) -> float:
    if is_st(name):
        return 0.05
    if code.startswith(("30", "68")):
        return 0.20
    return 0.10


def mkt(code: str) -> str:
    if code == "000300":  # 2026-11-13 修复：沪深300 指数在上交所，原先误拼成 sz000300 导致指数行情缺失
        return "sh"
    return "sh" if code[0] in "569" else "sz"


def compact(r: dict, extra: list[str] | None = None) -> dict:
    keys = ["code", "name", "sym", "px", "pe_ttm", "ret20", "rs5", "rs10", "rs20",
            "ma60", "above_ma60", "rs_unstable", "cap_yi"]
    if extra:
        keys.extend(extra)
    out = {}
    for k in keys:
        if k in r and r[k] is not None:
            out[k] = r[k]
    if "sym" not in out and r.get("code"):
        out["sym"] = r.get("sym") or (mkt(r["code"]) + r["code"])
    return out


def enrich(r: dict) -> dict:
    x = dict(r)
    x["above_ma60"] = bool(r.get("px") is not None and r.get("ma60") is not None and r["px"] > r["ma60"])
    x["sym"] = r.get("sym") or (mkt(r["code"]) + r["code"])
    return x


def percentile(vals: list[float], p: float) -> float:
    xs = sorted(vals)
    if not xs:
        raise ValueError("empty percentile")
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * p / 100.0
    i = int(math.floor(k))
    j = min(i + 1, len(xs) - 1)
    w = k - i
    return xs[i] * (1 - w) + xs[j] * w


def build_groups(metrics: dict, universe: dict, quotes: dict) -> dict:
    rows = [enrich(r) for r in metrics["rows"]]
    idx = metrics.get("idx") or {}
    f_codes = {r["code"] for r in rows}

    def take(xs, n=10):
        return [compact(x) for x in xs[:n]]

    g1_pool = [
        r for r in rows
        if r.get("rs_all_pos") and r.get("bull_loose")
        and not r.get("high_ext") and not r.get("chase") and not r.get("limit_up")
        and not is_st(r.get("name") or "")
    ]
    g1_pool.sort(key=lambda r: (-(r.get("rs20") or -1e9), r["code"]))
    g1 = take(g1_pool, 10)

    rets = [r["ret20"] for r in rows if r.get("ret20") is not None]
    thr = percentile(rets, 20) if rets else None
    g2_pool = [
        r for r in rows
        if r.get("ret20") is not None and thr is not None
        and r["ret20"] <= thr and r["above_ma60"]
        and not is_st(r.get("name") or "")
    ]
    g2_pool.sort(key=lambda r: (r["ret20"], r["code"]))
    g2 = take(g2_pool, 10)

    g2x_pool = [
        r for r in rows
        if r.get("ret20") is not None and r["above_ma60"]
        and not is_st(r.get("name") or "")
    ]
    g2x_pool.sort(key=lambda r: (r["ret20"], r["code"]))
    g2x = take(g2x_pool, 10)

    g5_pool = [
        r for r in rows
        if not (r.get("rs_all_pos") and r.get("bull_loose"))
        and not is_st(r.get("name") or "")
    ]
    g5 = [compact(r) for r in g5_pool]

    qmap = quotes
    # quotes may be {code: obj} or wrapped
    if "quotes" in qmap and isinstance(qmap["quotes"], dict):
        qmap = qmap["quotes"]
    urows = universe["rows"] if isinstance(universe, dict) and "rows" in universe else universe
    g3 = []
    missing_quote = []
    for u in urows:
        code = u["code"]
        qq = qmap.get(code) or qmap.get(mkt(code) + code) or {}
        px = qq.get("px") or qq.get("price") or u.get("px")
        if px in (None, 0):
            missing_quote.append(code)
            continue
        g3.append({
            "code": code,
            "name": u.get("name") or qq.get("name"),
            "sym": u.get("symbol") or (mkt(code) + code),
            "px": px,
            "cap_yi": u.get("mktcap_yi") or qq.get("cap_yi"),
        })

    hs300_below_ma60 = bool(idx.get("below_ma60"))
    return {
        "index": {
            "code": "000300",
            "name": "沪深300",
            "close": idx.get("close"),
            "open": idx.get("open"),
            "high": idx.get("high"),
            "low": idx.get("low"),
            "prev": idx.get("prev"),
            "ma20": idx.get("ma20"),
            "ma60": idx.get("ma60"),
            "below_ma20": bool(idx.get("below_ma20")),
            "below_ma60": hs300_below_ma60,
            "ret5": idx.get("ret5"),
            "ret10": idx.get("ret10"),
            "ret20": idx.get("ret20"),
        },
        "thresholds": {
            "f_count": len(rows),
            "ret20_p20": None if thr is None else round(thr, 4),
            "f_above_ma60": sum(1 for r in rows if r["above_ma60"]),
        },
        "groups": {
            "G1": {"n": len(g1), "members": g1, "empty": len(g1) == 0,
                   "pool_size": len(g1_pool), "rank": "rs20_desc", "role": "primary"},
            "G2": {"n": len(g2), "members": g2, "empty": len(g2) == 0,
                   "pool_size": len(g2_pool), "rank": "ret20_asc_in_lowest_quintile_and_above_ma60",
                   "role": "primary",
                   "note": "空组不回补、不改用 G2x" if not g2 else ""},
            "G3": {"n": len(g3), "members": g3, "empty": len(g3) == 0,
                   "pool_size": len(urows), "rank": "equal_weight_all", "role": "primary",
                   "missing_quote": missing_quote},
            "G4": {"n": 1, "members": [{"code": "000300", "name": "沪深300", "px": idx.get("close")}],
                   "empty": idx.get("close") is None, "role": "benchmark"},
            "G5": {"n": len(g5), "members": g5, "empty": len(g5) == 0,
                   "pool_size": len(g5_pool), "rank": "equal_weight_all", "role": "primary"},
            "G2x": {"n": len(g2x), "members": g2x, "empty": len(g2x) == 0,
                    "pool_size": len(g2x_pool), "rank": "ret20_asc_among_F_above_ma60",
                    "role": "exploratory",
                    "note": "探索组，不参与 G2 否证"},
        },
    }


def load_ledger() -> dict:
    if LEDGER.exists():
        return load_json(LEDGER)
    return {
        "experiment": "E001",
        "created": datetime.now(TZ).isoformat(timespec="seconds"),
        "cost_rt": RT_COST,
        "cohorts": [],
        "updates": [],
    }


def write_status(ledger: dict):
    lines = [
        f"# E001 状态（更新于 {datetime.now(TZ).strftime('%Y-%m-%d %H:%M')} 北京时间）",
        "",
        f"编成数：{len(ledger.get('cohorts') or [])}。满 20 个交易日之前，不用这里的几天结果改交易规则。",
        "",
        "| 编成日 | 沪深300<MA60 | G1 | G2 | G3 | G5 | G2x | t+1开 | t+5 | t+10 |",
        "|---|---|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for c in ledger.get("cohorts") or []:
        g = c["groups"]
        def nn(k):
            return "空" if g[k].get("empty") else g[k]["n"]
        def mark(key):
            v = (c.get("results") or {}).get(key)
            if not v:
                return "待"
            if v.get("status") == "filled":
                xs = []
                for gk in PRIMARY:
                    rr = v.get("groups") or {}
                    if gk in rr and rr[gk].get("net") is not None:
                        xs.append(f"{gk}:{rr[gk]['net']*100:+.2f}%")
                return " ".join(xs) if xs else "已填"
            return v.get("status") or "待"
        lines.append(
            f"| {c['signal_date']} | {'是' if c['hs300_below_ma60'] else '否'} | "
            f"{nn('G1')} | {nn('G2')} | {nn('G3')} | {nn('G5')} | {nn('G2x')} | "
            f"{mark('t1_open')} | {mark('t5_close')} | {mark('t10_close')} |"
        )
    lines.append("")
    lines.append("主比较与否证见 PREREG.md。G2x 为探索组。")
    STATUS.write_text("\n".join(lines) + "\n")


def cmd_snapshot(args):
    d = args.date
    metrics = load_json(Path(args.metrics))
    universe = load_json(Path(args.universe))
    quotes = load_json(Path(args.quotes))
    built = build_groups(metrics, universe, quotes)
    rec = {
        "experiment": "E001",
        "signal_date": d,
        "as_of": datetime.now(TZ).isoformat(timespec="seconds"),
        "source": {
            "metrics": args.metrics,
            "universe": args.universe,
            "quotes": args.quotes,
            "metrics_as_of": metrics.get("as_of"),
            "universe_note": universe.get("note") if isinstance(universe, dict) else None,
        },
        "hs300_below_ma60": built["index"]["below_ma60"],
        "index": built["index"],
        "thresholds": built["thresholds"],
        "groups": built["groups"],
        "horizon": {
            "entry": "t+1 open",
            "exits": ["t+5 close", "t+10 close"],
            "cost_rt_stocks": RT_COST,
            "cost_index": 0.0,
            "dates": "以沪深300后续日K的交易日为准，形成时不预填",
        },
        "results": {},
    }
    path = FORM_DIR / f"{d}.json"
    if path.exists() and not args.force:
        print(f"formation {d} already exists, use --force to overwrite", file=sys.stderr)
        sys.exit(1)
    dump_json(path, rec)

    ledger = load_ledger()
    # store compact cohort (member codes only) in ledger
    compact_groups = {}
    for k, g in rec["groups"].items():
        compact_groups[k] = {
            "n": g["n"],
            "empty": g["empty"],
            "role": g.get("role"),
            "codes": [m["code"] for m in g.get("members") or []],
        }
    cohort = {
        "signal_date": d,
        "hs300_below_ma60": rec["hs300_below_ma60"],
        "index_close": rec["index"]["close"],
        "index_ma60": rec["index"]["ma60"],
        "groups": compact_groups,
        "formation_file": str(path),
        "results": {},
    }
    ledger["cohorts"] = [c for c in ledger.get("cohorts") or [] if c["signal_date"] != d]
    ledger["cohorts"].append(cohort)
    ledger["cohorts"].sort(key=lambda c: c["signal_date"])
    ledger["updated"] = datetime.now(TZ).isoformat(timespec="seconds")
    dump_json(LEDGER, ledger)
    write_status(ledger)

    print(f"snapshot {d} written: {path}")
    for k in ALL_GROUPS:
        g = rec["groups"][k]
        heads = ",".join(m["code"] for m in (g.get("members") or [])[:5])
        print(f"  {k}: n={g['n']} empty={g['empty']} {heads}")
    print(f"  HS300 below MA60: {rec['hs300_below_ma60']} close={rec['index']['close']} MA60={rec['index']['ma60']}")


def fetch_tencent(codes: list[str]) -> dict:
    """Batch quote fetch. codes are 6-digit, plus 000300."""
    out = {}
    headers = {"User-Agent": UA, "Referer": "https://qt.gtimg.cn/"}
    uniq = []
    seen = set()
    for c in codes:
        if c not in seen:
            uniq.append(c)
            seen.add(c)
    for i in range(0, len(uniq), 60):
        chunk = uniq[i:i + 60]
        q = ",".join(mkt(c) + c for c in chunk)
        url = "https://qt.gtimg.cn/q=" + q
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            txt = resp.read().decode("gbk", "ignore")
        for line in txt.split(";"):
            if '="' not in line:
                continue
            p = line.split('="', 1)[1].rstrip('"\n').split("~")
            if len(p) < 35:
                continue
            try:
                px = float(p[3]) if p[3] not in ("", "0") else None
            except ValueError:
                continue
            if not px:
                continue
            code = p[2]
            def fl(i, default=None):
                try:
                    return float(p[i])
                except Exception:
                    return default
            out[code] = {
                "code": code,
                "name": p[1],
                "px": px,
                "prev": fl(4),
                "open": fl(5),
                "high": fl(33),
                "low": fl(34),
                "chg_pct": fl(32),
                "time": p[30] if len(p) > 30 else None,
            }
    return out


def is_limit_up_open(open_px, prev, code, name) -> bool:
    if not open_px or not prev or prev <= 0:
        return False
    lim = limit_pct(code, name or "")
    return (open_px / prev - 1) >= (lim - 0.001)


def is_limit_down_close(close_px, prev, code, name) -> bool:
    if not close_px or not prev or prev <= 0:
        return False
    lim = limit_pct(code, name or "")
    return (close_px / prev - 1) <= (-lim + 0.001)


def cmd_update(args):
    asof = args.asof or iso(today_cn())
    ledger = load_ledger()
    if not ledger.get("cohorts"):
        print("no cohorts yet")
        return
    # collect codes
    codes = ["000300"]
    for c in ledger["cohorts"]:
        for g in c["groups"].values():
            codes.extend(g.get("codes") or [])
    print(f"fetching {len(set(codes))} symbols for {asof} ...")
    quotes = fetch_tencent(sorted(set(codes)))
    price_rec = {
        "date": asof,
        "as_of": datetime.now(TZ).isoformat(timespec="seconds"),
        "source": "tencent:qt.gtimg.cn",
        "n": len(quotes),
        "quotes": quotes,
    }
    dump_json(PRICE_DIR / f"{asof}.json", price_rec)
    print(f"saved prices {len(quotes)} -> {PRICE_DIR / asof}.json")

    # Build a date->prices map from all cached price files, plus formation closes
    panel = {}
    for p in sorted(PRICE_DIR.glob("*.json")):
        rec = load_json(p)
        panel[rec["date"]] = rec["quotes"]
    # formation closes as t-day close
    for c in ledger["cohorts"]:
        form = load_json(Path(c["formation_file"]))
        d0 = c["signal_date"]
        if d0 not in panel:
            panel[d0] = {}
        # index
        panel[d0]["000300"] = {
            "code": "000300",
            "name": "沪深300",
            "px": form["index"]["close"],
            "open": form["index"]["open"],
            "high": form["index"]["high"],
            "low": form["index"]["low"],
            "prev": form["index"]["prev"],
        }
        for g in form["groups"].values():
            for m in g.get("members") or []:
                panel[d0].setdefault(m["code"], {
                    "code": m["code"], "name": m.get("name"), "px": m.get("px")
                })

    trade_days = sorted(panel.keys())
    # We cannot infer future session days from price files alone before they exist.
    # For filling, we list days strictly after signal_date that we have prices for,
    # and also try to keep a calendar from 000300 presence.
    days_with_index = [d for d in trade_days if "000300" in panel[d] and panel[d]["000300"].get("px")]

    def horizon_date(sig: str, k: int):
        after = [d for d in days_with_index if d > sig]
        if len(after) >= k:
            return after[k - 1]
        return None

    def px_on(day, code, field="px"):
        q = (panel.get(day) or {}).get(code)
        if not q:
            return None
        return q.get(field)

    def fill_entry(cohort):
        t1 = horizon_date(cohort["signal_date"], 1)
        if not t1:
            return None
        t0 = cohort["signal_date"]
        groups = {}
        for gk, g in cohort["groups"].items():
            if g.get("empty"):
                groups[gk] = {"n_bought": 0, "net": None, "gross": None, "status": "empty"}
                continue
            if gk == "G4":
                o = px_on(t1, "000300", "open") or px_on(t1, "000300", "px")
                # For index, entry is t+1 open; this slot only stores the entry price.
                groups[gk] = {"n_bought": 1 if o else 0, "entry": o, "date": t1,
                              "status": "filled" if o else "missing"}
                continue
            bought = []
            skipped = []
            for code in g.get("codes") or []:
                q1 = (panel.get(t1) or {}).get(code) or {}
                q0 = (panel.get(t0) or {}).get(code) or {}
                o = q1.get("open") or q1.get("px")
                prev = q1.get("prev") or q0.get("px")
                name = q1.get("name") or q0.get("name") or ""
                if not o:
                    skipped.append({"code": code, "reason": "no_open"})
                    continue
                if is_limit_up_open(o, prev, code, name):
                    skipped.append({"code": code, "reason": "limit_up_open", "open": o, "prev": prev})
                    continue
                bought.append({"code": code, "entry": o, "name": name})
            groups[gk] = {
                "n_bought": len(bought),
                "n_skipped": len(skipped),
                "bought": bought,
                "skipped": skipped,
                "date": t1,
                "status": "filled" if bought else "unbuyable_or_missing",
            }
        return {"status": "filled", "date": t1, "groups": groups}

    def fill_exit(cohort, k, key):
        entry = (cohort.get("results") or {}).get("t1_open")
        if not entry or entry.get("status") != "filled":
            return None
        td = horizon_date(cohort["signal_date"], k)
        if not td:
            return None
        groups = {}
        for gk, g in cohort["groups"].items():
            eg = (entry.get("groups") or {}).get(gk) or {}
            if g.get("empty") or eg.get("status") == "empty":
                groups[gk] = {"net": None, "status": "empty"}
                continue
            cost = 0.0 if gk == "G4" else RT_COST
            if gk == "G4":
                ent = eg.get("entry")
                cl = px_on(td, "000300", "px")
                # If this close looks like a limit-down on the index, still use it (index always "trades").
                if not ent or not cl:
                    groups[gk] = {"net": None, "status": "missing"}
                    continue
                gross = cl / ent - 1
                net = gross  # no fee
                groups[gk] = {"entry": ent, "exit": cl, "date": td, "gross": round(gross, 6),
                              "net": round(net, 6), "n": 1, "status": "filled"}
                continue
            rets = []
            missing = []
            delayed = []
            members = eg.get("bought") or []
            for m in members:
                code, ent = m["code"], m["entry"]
                q = (panel.get(td) or {}).get(code) or {}
                cl = q.get("px")
                prev = q.get("prev")
                name = m.get("name") or q.get("name") or ""
                if not cl or not ent:
                    missing.append(code)
                    continue
                if is_limit_down_close(cl, prev, code, name):
                    delayed.append(code)
                    missing.append(code)
                    continue
                gross = cl / ent - 1
                # apply half cost on each side: buy 0.175%, sell 0.175% of 0.35% RT
                net = (cl * (1 - cost / 2)) / (ent * (1 + cost / 2)) - 1
                rets.append({"code": code, "entry": ent, "exit": cl, "gross": round(gross, 6),
                             "net": round(net, 6), "win": net > 0})
            if not rets:
                groups[gk] = {"net": None, "n": 0, "status": "missing", "missing": missing, "delayed_limit_down": delayed}
                continue
            nets = [x["net"] for x in rets]
            grosses = [x["gross"] for x in rets]
            groups[gk] = {
                "date": td,
                "n": len(rets),
                "n_missing": len(missing),
                "delayed_limit_down": delayed,
                "gross": round(sum(grosses) / len(grosses), 6),
                "net": round(sum(nets) / len(nets), 6),
                "win_rate": round(sum(1 for x in rets if x["win"]) / len(rets), 4),
                "members": rets,
                "status": "filled",
            }
        return {"status": "filled", "date": td, "groups": groups}

    for cohort in ledger["cohorts"]:
        cohort.setdefault("results", {})
        if "t1_open" not in cohort["results"]:
            filled = fill_entry(cohort)
            if filled:
                cohort["results"]["t1_open"] = filled
                print(f"  {cohort['signal_date']}: filled t+1 open on {filled['date']}")
        if "t5_close" not in cohort["results"]:
            filled = fill_exit(cohort, 5, "t5_close")
            if filled:
                cohort["results"]["t5_close"] = filled
                print(f"  {cohort['signal_date']}: filled t+5 close on {filled['date']}")
        if "t10_close" not in cohort["results"]:
            filled = fill_exit(cohort, 10, "t10_close")
            if filled:
                cohort["results"]["t10_close"] = filled
                print(f"  {cohort['signal_date']}: filled t+10 close on {filled['date']}")

    ledger["updates"].append({"asof": asof, "time": datetime.now(TZ).isoformat(timespec="seconds"),
                              "n_quotes": len(quotes)})
    ledger["updated"] = datetime.now(TZ).isoformat(timespec="seconds")
    dump_json(LEDGER, ledger)
    write_status(ledger)
    print(f"ledger updated -> {LEDGER}")


def cmd_status(_args):
    ledger = load_ledger()
    write_status(ledger)
    print(STATUS.read_text())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--date", required=True)
    s.add_argument("--metrics", required=True)
    s.add_argument("--universe", required=True)
    s.add_argument("--quotes", required=True)
    s.add_argument("--force", action="store_true")
    u = sub.add_parser("update")
    u.add_argument("--asof", default="")
    sub.add_parser("status")
    args = ap.parse_args()
    if args.cmd == "snapshot":
        cmd_snapshot(args)
    elif args.cmd == "update":
        cmd_update(args)
    else:
        cmd_status(args)


if __name__ == "__main__":
    main()
