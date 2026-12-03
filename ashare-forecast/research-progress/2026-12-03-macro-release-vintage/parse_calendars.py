# -*- coding: utf-8 -*-
"""Parse official NBS planned calendars and PBOC list dates."""
from __future__ import annotations

import re
from datetime import date, time
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
SCRATCH = HERE / "scratch"

DATE_TOKEN = re.compile(
    r"(?P<day>\d{1,2})\s*/\s*(?P<wd>一|二|三|四|五|六|日|Mon|Tue|Wed|Thu|Fri|Sat|Sun)",
    re.I,
)
TIME_TOKEN = re.compile(r"(?P<h>\d{1,2}):(?P<m>\d{2})")
NOTE_TOKEN = re.compile(r"注\s*(?P<n>\d)|Note\s*(?P<n2>\d)", re.I)
EMPTY_TOKEN = re.compile(r"^[…\.\s]+$")

ROW_RULES = [
    ("采购经理", "pmi"),
    ("PMI", "pmi"),
    ("Purchasing Managers", "pmi"),
    ("居民消费价格", "cpi"),
    ("Consumer Price Index", "cpi"),
    ("消费价格月度", "cpi"),
    ("工业生产者价格", "ppi"),
    ("Producer Price Index", "ppi"),
    ("工业品价格月度", "ppi"),
    ("规模以上工业生产", "ip"),
    ("Industrial Production", "ip"),
    ("工业生产月度报告", "ip"),
]


def visible_name(text):
    return re.sub(r"\s+", "", text or "")


def classify_row(name):
    n = visible_name(name)
    if any(x in n for x in ("消费品市场", "零售", "农产品", "房屋", "住宅销售", "固定资产投资价格")):
        return None
    if "Retail" in name:
        return None
    for key, series in ROW_RULES:
        if key.replace(" ", "") in n or key.lower() in name.lower():
            return series
    return None


def parse_cell_dates(cell, default_time):
    raw = re.sub(r"\s+", "", cell or "")
    if not raw or EMPTY_TOKEN.match(raw) or raw in {"——", "—", "-"}:
        return []
    notes = [m.group("n") or m.group("n2") for m in NOTE_TOKEN.finditer(raw)]
    times = [time(int(m.group("h")), int(m.group("m"))) for m in TIME_TOKEN.finditer(raw)]
    days = list(DATE_TOKEN.finditer(raw))
    out = []
    for i, m in enumerate(days):
        tm = times[i] if i < len(times) else (times[-1] if times else default_time)
        out.append({"day": int(m.group("day")), "weekday": m.group("wd"), "time": tm, "notes": notes, "raw": raw})
    return out


def _norm(s):
    return re.sub(r"[\s　]+", "", s or "")

def _row_cells(row):
    return [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]

def _is_header_row(cells):
    headj = _norm("".join(cells))
    has_content = ("内容" in headj) or ("Content" in headj)
    has_month = ("1月" in headj) or ("Jan" in headj) or headj.startswith("序号1月") or ("序号" in headj and "12月" in headj)
    return has_content and ("1" in headj)

def pick_calendar_table(soup):
    best, best_n = None, -1
    for t in soup.find_all("table"):
        rows = t.find_all("tr")
        if not rows:
            continue
        if any(_is_header_row(_row_cells(r)) for r in rows[:6]):
            if len(rows) > best_n:
                best, best_n = t, len(rows)
    return best


def extract_named_rows(table):
    rows = table.find_all("tr")
    parsed = []
    for row in rows:
        cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
        if not cells:
            continue
        joined = "".join(cells)
        if cells[0] in {"序号", "No.", "No", "内容"} or (cells and "Content" == cells[0]):
            continue
        if _is_header_row(cells):
            continue
        if cells[0].startswith("注") or cells[0].startswith("Notes") or "初步计划" in joined or "preliminary" in joined.lower():
            continue
        if all(TIME_TOKEN.search(c or "") or not (c or "").strip() for c in cells) and any(TIME_TOKEN.search(c or "") for c in cells):
            if parsed:
                parsed[-1] = (parsed[-1][0], parsed[-1][1], cells)
            continue
        if len(cells) >= 13 and re.match(r"^\d+$", cells[0].strip()):
            parsed.append((cells[1], cells[2:14], None))
        elif len(cells) >= 13:
            parsed.append((cells[1], cells[2:14], None))
        elif len(cells) >= 12 and classify_row(cells[0]):
            parsed.append((cells[0], cells[1:13], None))
    return parsed


def nbs_source_for_year(year):
    cn = SCRATCH / "calendars" / ("nbs_cn_%d.html" % year)
    en = SCRATCH / "calendars" / ("nbs_en_%d.html" % year)
    if cn.exists():
        return cn, "nbs_cn_official_planned"
    if en.exists():
        return en, "nbs_en_official_planned"
    raise FileNotFoundError(year)


def parse_nbs_year(year):
    path, provenance = nbs_source_for_year(year)
    soup = BeautifulSoup(path.read_text(errors="replace"), "lxml")
    table = pick_calendar_table(soup)
    if table is None:
        return []
    records = []
    for name, months, time_row in extract_named_rows(table):
        series = classify_row(name)
        if not series:
            continue
        months = (list(months) + [""] * 12)[:12]
        times = [None] * 12
        if time_row:
            tr = list(time_row)
            if len(tr) >= 12:
                for j in range(12):
                    mt = TIME_TOKEN.search(tr[j] or "")
                    if mt:
                        times[j] = time(int(mt.group("h")), int(mt.group("m")))
            else:
                nonempty = [j for j, c in enumerate(months) if parse_cell_dates(c, None)]
                for j, cell in zip(nonempty, tr):
                    mt = TIME_TOKEN.search(cell or "")
                    if mt:
                        times[j] = time(int(mt.group("h")), int(mt.group("m")))
        default_t = time(9, 30) if series in {"cpi", "ppi", "pmi"} else time(10, 0)
        for m_idx, cell in enumerate(months):
            rel_month = pd.Period("%d-%02d" % (year, m_idx + 1), "M")
            parsed = parse_cell_dates(cell, times[m_idx] or default_t)
            for item in parsed:
                tm = item["time"] or times[m_idx] or default_t
                try:
                    rel_day = date(year, m_idx + 1, item["day"])
                except ValueError:
                    records.append({
                        "series": series,
                        "indicator_row": visible_name(name),
                        "calendar_year": year,
                        "parse_error": "invalid date %d-%d-%d" % (year, m_idx + 1, item["day"]),
                        "raw_cell": item["raw"],
                        "source_file": str(path.relative_to(HERE)),
                        "source_url_kind": provenance,
                    })
                    continue
                if series == "pmi":
                    ref = rel_month - 1 if item["day"] <= 7 else rel_month
                    ref_rule = "pmi_day<=7_prev_month_else_same_month"
                else:
                    ref = rel_month - 1
                    ref_rule = "release_month_minus_one"
                records.append({
                    "series": series,
                    "indicator_row": visible_name(name),
                    "reference_month": str(ref),
                    "release_date": rel_day.isoformat(),
                    "release_time": tm.strftime("%H:%M"),
                    "release_weekday_token": item["weekday"],
                    "calendar_year": year,
                    "calendar_column_month": m_idx + 1,
                    "notes": ",".join(item["notes"]) if item["notes"] else "",
                    "source_file": str(path.relative_to(HERE)),
                    "source_url_kind": provenance,
                    "reference_rule": ref_rule,
                    "raw_cell": item["raw"],
                })
    return records


def parse_all_nbs():
    recs = []
    for year in range(2008, 2027):
        cn = SCRATCH / "calendars" / ("nbs_cn_%d.html" % year)
        en = SCRATCH / "calendars" / ("nbs_en_%d.html" % year)
        if cn.exists() or en.exists():
            recs.extend(parse_nbs_year(year))
    return pd.DataFrame(recs)


def parse_pboc_pages():
    recs = []
    for path in sorted((SCRATCH / "pboc").glob("page_*.html")):
        html = path.read_text(errors="replace")
        for m in re.finditer(
            r'title="([^"]+)"(?:(?!</a>).)*</a></font><span class="hui12">([0-9]{4}-[0-9]{2}-[0-9]{2})',
            html,
            re.S,
        ):
            recs.append({"title": m.group(1).strip(), "list_date": m.group(2), "source_file": path.name})
    df = pd.DataFrame(recs).drop_duplicates(subset=["title", "list_date"])
    monthly = re.compile(r"^(\d{4})年(\d{1,2})月金融统计数据报告$")
    rows = []
    for r in df.itertuples(index=False):
        m = monthly.match(r.title)
        kind = "other"
        ref = None
        series = kind
        if m:
            kind = "monthly_financial_statistics"
            series = "loans_m2"
            ref = "%04d-%02d" % (int(m.group(1)), int(m.group(2)))
        elif "社会融资" in r.title:
            kind = "afre"
            series = "afre"
        elif "金融统计数据报告" in r.title:
            kind = "financial_statistics_non_monthly"
            series = kind
        rows.append({
            "series": series,
            "title": r.title,
            "reference_month": ref,
            "release_date": r.list_date,
            "release_time": "16:00",
            "time_assumption": "unknown_official_clock; conservative 16:00 after close",
            "source_file": "scratch/pboc/%s" % r.source_file,
            "source_url_kind": "pbc_diaochatongjisi_list_date",
            "kind": kind,
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    RESULTS = HERE / "results"
    RESULTS.mkdir(exist_ok=True)
    nbs = parse_all_nbs()
    nbs.to_csv(RESULTS / "nbs_planned_release_calendar.csv", index=False)
    err = nbs[nbs.get("parse_error").notna()] if "parse_error" in nbs.columns else nbs.iloc[0:0]
    ok = nbs if "parse_error" not in nbs.columns else nbs[nbs["parse_error"].isna()]
    print("NBS rows", len(nbs), "ok", len(ok), "errors", len(err))
    print(ok.groupby(["series"]).size())
    print("years with pmi", sorted(ok.loc[ok.series=="pmi","calendar_year"].unique().tolist()) if len(ok) else [])
    print("years with ppi", sorted(ok.loc[ok.series=="ppi","calendar_year"].unique().tolist()) if len(ok) else [])
    print("duplicate ref+series", ok.duplicated(["series","reference_month"]).sum() if len(ok) else 0)
    if len(ok):
        dups = ok[ok.duplicated(["series","reference_month"], keep=False)].sort_values(["series","reference_month"])
        if len(dups):
            print("DUP SAMPLE")
            print(dups[["series","reference_month","release_date","release_time","raw_cell","source_file"]].head(30).to_string(index=False))
        print("PMI early-month (day<=7) count", ((ok.series=="pmi") & (pd.to_datetime(ok.release_date).dt.day<=7)).sum())
        print(ok[ok.series=="pmi"][["reference_month","release_date","release_time","raw_cell"]].head(8).to_string(index=False))
        print("...")
        print(ok[ok.series=="pmi"][["reference_month","release_date","release_time","raw_cell"]].tail(8).to_string(index=False))
    pboc = parse_pboc_pages()
    pboc.to_csv(RESULTS / "pboc_list_releases.csv", index=False)
    if pboc.empty or "kind" not in pboc.columns:
        print("PBOC parsed empty", pboc.shape, list(pboc.columns))
        raise SystemExit(2)
    mon = pboc[pboc.kind=="monthly_financial_statistics"].copy()
    print("PBOC all", len(pboc), "monthly", len(mon), "afre", (pboc.kind=="afre").sum())
    if len(mon):
        mon = mon.sort_values("release_date")
        print("monthly first", mon.iloc[0][["title","reference_month","release_date"]].to_dict())
        print("monthly last", mon.iloc[-1][["title","reference_month","release_date"]].to_dict())
        print("monthly year range", mon.reference_month.min(), mon.reference_month.max())
