#!/usr/bin/env python3
"""
Build India's passenger-car stock for the Fleet tab and upsert it into
``fleet/fleet_initial.csv`` (country=India, variant=Whole, year = 31 December).

India publishes no yearly stock by fuel. Three sources that do exist are put
together, and every row says in its ``notes`` that it is estimated:

* **Total.** The road ministry (MoRTH) counts registered "cars, jeeps and taxis"
  as on 31 March, last for 2022 (``OFFICIAL``, Annual Report 2024-25,
  Appendix 11). That count is moved to each 31 December with the registrations
  in ``data/India.csv``: later years add them, earlier years take them off.
  This works because the Indian register hardly ever takes a car off: counting
  back from March 2022 with nothing but new registrations lands within 0.1 % of
  the official count of March 2017. It also means the figure is cars
  *registered*; the number still on the road is lower and not published.
* **BEV and PHEV.** Registrations in ``data/India.csv`` summed since 2017, the
  first year of that series, plus the ``BEV_BEFORE_2017`` electric cars the IEA
  counts at the end of 2016. Every run compares the sum with the IEA's own
  stock series and writes nothing when the two drift apart.
* **Everything else** goes to ``OTHERS`` in one figure, as for China. No source
  splits the stock by fuel, so PETROL, DIESEL and HEV stay empty (empty means
  "not broken out", never zero).

A new year appears by itself once ``data/India.csv`` holds its twelve months,
and a revised month is picked up on the next run. When MoRTH publishes a newer
count, add it to ``OFFICIAL``; the newest one is used.

Usage
-----
    python scripts/build_fleet_india.py              # upsert, cross-check with the IEA
    python scripts/build_fleet_india.py --dry-run    # print, write nothing
    python scripts/build_fleet_india.py --iea FILE   # cross-check against a saved CSV
    python scripts/build_fleet_india.py --no-iea     # no network at all

docs/architecture/37-fleet-data-harmonization.md §4e. Standard library only,
apart from ``requests`` for the cross-check.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fleet_calibration as cal  # noqa: E402

FLEET_CSV = cal.FLEET_CSV
COUNTRY, VARIANT = "India", "Whole"

# Registered "Cars, Jeeps and Taxis" as on 31 March, in cars. MoRTH Annual
# Report 2024-25, Appendix 11, p. 133 (published in thousands; 2021 and 2022
# provisional).
# https://morth.gov.in/backend/documents/uploaded/1755600919_Annual-Report-English-with-Cover.pdf
OFFICIAL = {
    2017: 33_688_000, 2018: 36_453_000, 2019: 38_433_000,
    2020: 43_650_000, 2021: 46_228_000, 2022: 49_051_000,
}

# Electric cars (BEV + PHEV) in use at the end of 2016, before data/India.csv
# starts: IEA, Global EV Outlook 2026, via Our World in Data.
BEV_BEFORE_2017 = 4_800
FIRST_YEAR = 2017

IEA_URL = ("https://ourworldindata.org/grapher/electric-car-stocks.csv"
           "?csvType=full&useColumnShortNames=true")
# Largest accepted gap to the IEA's electric-car stock in its latest year. The
# two were 10 % (2024) and 12 % (2025) apart when this was written.
IEA_TOLERANCE = 0.30

SOURCE = ("MoRTH Annual Report 2024-25 App. 11 (cars / jeeps / taxis registered 31 Mar {anchor}) "
          "+ registrations from data/India.csv (VAHAN); BEV before 2017: IEA GEVO 2026")
NOTES = ("estimated: official count of 31 Mar {anchor} moved to 31 Dec {year} with VAHAN registrations. "
         "Registered cars: the register hardly removes any so fewer are on the road. "
         "No stock by fuel is published: petrol / diesel / gas / HEV together in OTHERS")


def registrations(data_dir: Path = cal.DATA_DIR) -> tuple[dict[int, dict], dict[str, float]]:
    """(complete years -> sums, "YYYY-MM" -> TOTAL of the monthly rows)."""
    years, rows = cal.read_registrations(COUNTRY, data_dir)
    months = {r["period"][:7]: cal.num(r.get("TOTAL")) for r in rows
              if (r.get("time_interval") or "monthly").strip().lower() == "monthly"}
    return years, months


def build_rows(years: dict[int, dict], months: dict[str, float],
               official: dict[int, int] = OFFICIAL) -> list[dict]:
    """One stock row per 31 December from FIRST_YEAR to the last complete year."""
    if FIRST_YEAR not in years:
        raise SystemExit(f"data/{COUNTRY}.csv has no complete year {FIRST_YEAR}: nothing written")
    last = FIRST_YEAR
    while last + 1 in years:
        last += 1
    late = [y for y in years if y > last]
    if late:
        raise SystemExit(f"data/{COUNTRY}.csv: {last + 1} is incomplete but {late} are not: nothing written")
    for y in range(FIRST_YEAR, last + 1):
        for k in ("TOTAL", "BEV", "PHEV"):
            if years[y].get(k) is None:
                raise SystemExit(f"data/{COUNTRY}.csv: {k} is blank somewhere in {y}: nothing written")

    anchor = max(official)
    first_quarter = [months.get(f"{anchor}-{m:02d}") for m in (1, 2, 3)]
    if any(v is None for v in first_quarter) or anchor not in years:
        raise SystemExit(f"data/{COUNTRY}.csv lacks monthly totals around 31 March {anchor}: nothing written")

    # Stock on 31 December of the year before the official count, then forward
    # and backward with whole years.
    total = {anchor - 1: official[anchor] - sum(first_quarter)}
    for y in range(anchor, last + 1):
        total[y] = total[y - 1] + years[y]["TOTAL"]
    for y in range(anchor - 2, FIRST_YEAR - 1, -1):
        total[y] = total[y + 1] - years[y + 1]["TOTAL"]

    rows, bev, phev = [], BEV_BEFORE_2017, 0
    for y in range(FIRST_YEAR, last + 1):
        bev += round(years[y]["BEV"])
        phev += round(years[y]["PHEV"])
        t = round(total[y])
        row = {c: "" for c in FLEET_COLUMNS}
        row.update(country=COUNTRY, variant=VARIANT, year=y,
                   source=SOURCE.format(anchor=anchor), BEV=bev, PHEV=phev,
                   OTHERS=t - bev - phev, TOTAL=t,
                   notes=NOTES.format(anchor=anchor, year=y))
        rows.append(row)
    return rows


FLEET_COLUMNS = ["country", "variant", "year", "source", "BEV", "PHEV", "EREV", "HEV",
                 "MHEV", "PETROL", "DIESEL", "GAS", "CNG", "LPG", "FLEXFUEL", "ETHANOL",
                 "OTHERS", "TOTAL", "notes"]


def line(row: dict) -> str:
    cells = [str(row[c]) for c in FLEET_COLUMNS]
    # The file is written unquoted; a comma would shift every later column.
    if any("," in c or "\n" in c for c in cells):
        raise ValueError(f"unquotable value in fleet row: {cells}")
    return ",".join(cells)


def upsert(rows: list[dict], path: Path = FLEET_CSV) -> bool:
    """Replace India's passenger-car rows where they stand; every other line is
    kept byte for byte. Refuses to drop a year the file already has."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[0].split(",") != FLEET_COLUMNS:
        raise SystemExit("fleet CSV header does not match docs/architecture/37 §2.1: nothing written")
    own = [i for i, ln in enumerate(lines) if ln.split(",")[:2] == [COUNTRY, VARIANT]]
    lost = sorted({int(lines[i].split(",")[2]) for i in own} - {r["year"] for r in rows})
    if lost:
        raise SystemExit(f"the file has {COUNTRY} rows for {lost} that can no longer be built: nothing written")
    kept = [ln for i, ln in enumerate(lines) if i not in set(own)]
    while kept and kept[-1] == "":
        kept.pop()
    at = own[0] if own else len(kept)
    result = "\n".join(kept[:at] + [line(r) for r in rows] + kept[at:]) + "\n"
    if result == text:
        return False
    path.write_text(result, encoding="utf-8")
    return True


def iea_stock(text: str) -> dict[int, float]:
    """year -> India's electric cars from Our World in Data's IEA table."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.lower(): v for k, v in r.items()}
        if r.get("code") == "IND" and cal.num(r.get("ev_stock")):
            out[int(r["year"])] = cal.num(r["ev_stock"])
    return out


def compare(rows: list[dict], iea: dict[int, float]) -> list[tuple[int, int, float, float]]:
    """(year, ours, IEA, relative gap) for every year both have."""
    return [(r["year"], r["BEV"] + r["PHEV"], iea[r["year"]],
             (r["BEV"] + r["PHEV"]) / iea[r["year"]] - 1)
            for r in rows if r["year"] in iea]


def fetch_iea() -> str:
    import requests
    import http_retry
    resp = http_retry.mount(requests.Session()).get(IEA_URL, timeout=60)
    resp.raise_for_status()
    return resp.text


def cross_check(rows: list[dict], file: str | None) -> None:
    """Stop when the electric cars drift away from the IEA's count. An
    unreachable server only warns: the rows do not depend on it."""
    try:
        text = Path(file).read_text(encoding="utf-8") if file else fetch_iea()
        gaps = compare(rows, iea_stock(text))
    except Exception as e:  # noqa: BLE001 - network or format, reported below
        print(f"::warning::India fleet: no cross-check with the IEA ({type(e).__name__}: {e})")
        return
    if not gaps:
        print("::warning::India fleet: the IEA table holds no year in common, no cross-check")
        return
    for y, ours, iea, gap in gaps:
        print(f"[iea] {y}: ours {ours:>9,}  IEA {iea:>9,.0f}  {gap:+.0%}")
    year, ours, iea, gap = gaps[-1]
    if abs(gap) > IEA_TOLERANCE:
        raise SystemExit(f"::error::India fleet {year}: {ours:,} electric cars against {iea:,.0f} at the IEA "
                         f"({gap:+.0%}, limit {IEA_TOLERANCE:.0%}): nothing written")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="print the rows, write nothing")
    ap.add_argument("--iea", metavar="FILE", help="cross-check against a saved copy of the IEA table")
    ap.add_argument("--no-iea", action="store_true", help="skip the cross-check")
    args = ap.parse_args()

    rows = build_rows(*registrations())
    for r in rows:
        print(f"{r['year']}: TOTAL {r['TOTAL']:>11,}  BEV {r['BEV']:>8,}  PHEV {r['PHEV']:>4,}  "
              f"BEV share {r['BEV'] / r['TOTAL']:.2%}")
    if not args.no_iea:
        cross_check(rows, args.iea)
    if args.dry_run:
        return 0
    print(f"[write] {FLEET_CSV.name}: " + ("India updated" if upsert(rows) else "unchanged"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
