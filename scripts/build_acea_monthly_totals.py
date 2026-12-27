#!/usr/bin/env python3
"""ACEA's monthly new-car registrations per country, 2009-2022, as one table.

reference/acea_monthly_totals.csv — country, period (YYYY-MM), first,
revised. ACEA has published the number of new passenger cars per country
every month since long before it published a monthly fuel split (that starts
with the 2024-11 release). Each monthly XLSX carries its month and the same
month a year earlier:

  first     the month's own release
  revised   the prior-year column of the release twelve months later,
            i.e. ACEA's corrected figure for the same month

A cell is empty where no XLSX of that release exists. A month that then has
neither figure (August 2010 and 2011) is taken from the year-to-date columns
of its neighbours: Jan-Sep minus Jan-Jul minus September. The table is what
scripts/backfill_fuel_corrections.py takes a month's TOTAL from for countries
whose rows only held a quarter or a year figure spread evenly.

    python scripts/build_acea_monthly_totals.py [--cache DIR] [--out PATH]

The file names are found through ACEA's public media library; --cache keeps
the downloads (and is used first).
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_acea_quarterly import ROOT, country_name, parse_wide_sheet  # noqa: E402

OUT = ROOT / "reference" / "acea_monthly_totals.csv"
MEDIA = "https://www.acea.auto/wp-json/wp/v2/media"
FIELDS = ["country", "period", "first", "revised"]
FIRST_YEAR, LAST_YEAR = 2010, 2022
NAME_RE = re.compile(r"PRPC[-_](?:FINAL2?[-_])?(\d{2})(\d{2})(?!\d)")


def release_month(name: str) -> str | None:
    """'20190215_PRPC_1901_FINAL.xlsx' -> '2019-01'; None for the fuel files,
    other years and the library's test uploads."""
    if not name.endswith(".xlsx") or "fuel" in name or name.startswith(("TEST", "DEMO")):
        return None
    if re.match(r"PRPC-\d{4}-", name):      # 2006-2007 uploads: MMYY, not YYMM
        return None
    m = NAME_RE.search(name)
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    y = 2000 + int(m.group(1))
    return f"{y}-{m.group(2)}" if FIRST_YEAR <= y <= LAST_YEAR else None


def parse_release(data: bytes) -> dict[str, tuple[str, ...]]:
    """{country: (the month, the same month a year earlier, year to date)}
    from the "By Market" sheet (named "Market" from 2021)."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheet = next(s for s in wb.sheetnames if s.strip().lower() in ("by market", "market"))
    return parse_wide_sheet(wb[sheet].iter_rows(values_only=True), at=(1, 2, 4))


def merge(releases: dict[str, dict[str, tuple[str, ...]]]) -> list[dict]:
    cells: dict[tuple[str, str], dict] = {}
    ytd: dict[tuple[str, str], int] = {}
    for period, table in releases.items():
        prior = f"{int(period[:4]) - 1}{period[4:]}"
        for name, pair in table.items():
            country = {"Luxemburg": "Luxembourg"}.get(name, name)
            for p, col, v in ((period, "first", pair[0]), (prior, "revised", pair[1])):
                if v and int(v) > 0:
                    cells.setdefault((country, p), {"first": "", "revised": ""})[col] = v
            if len(pair) > 2 and pair[2]:
                ytd[(country, period)] = int(pair[2])
    for (country, after), total in ytd.items():
        y, m = int(after[:4]), int(after[5:])
        gap, before = f"{y}-{m - 1:02d}", f"{y}-{m - 2:02d}"
        if (country, gap) in cells or (country, before) not in ytd or not cells.get((country, after)):
            continue
        v = total - ytd[(country, before)] - int(cells[(country, after)]["first"] or 0)
        if v > 0:
            cells[(country, gap)] = {"first": str(v), "revised": ""}
    return [{"country": c, "period": p, **v} for (c, p), v in sorted(cells.items())]


def find_releases() -> dict[str, str]:
    import requests
    urls: set[str] = set()
    for page in range(1, 20):
        r = requests.get(MEDIA, params={"search": "PRPC", "per_page": 100, "page": page,
                                        "_fields": "source_url"}, timeout=60)
        if r.status_code == 400:        # past the last page
            break
        r.raise_for_status()
        urls |= {x["source_url"] for x in r.json()}
    out: dict[str, str] = {}
    for u in sorted(urls):              # a later upload of the same month wins
        if (p := release_month(u.rsplit("/", 1)[-1])):
            out[p] = u
    return out


def load(cache: Path | None) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for f in sorted(cache.glob("*.xlsx")) if cache else []:
        if (p := release_month(f.name)):
            out[p] = f.read_bytes()
    if out:
        return out
    import requests
    for p, u in find_releases().items():
        r = requests.get(u, timeout=120)
        r.raise_for_status()
        out[p] = r.content
        if cache:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / u.rsplit("/", 1)[-1]).write_bytes(r.content)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, help="directory with the XLSX files (used first)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = merge({p: parse_release(d) for p, d in load(args.cache).items()})
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{args.out}: {len(rows)} country-months", file=sys.stderr)


if __name__ == "__main__":
    main()
