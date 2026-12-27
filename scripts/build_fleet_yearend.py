#!/usr/bin/env python3
"""
Take the year-end passenger-car stock of Denmark and Austria over from
``fleet/fleet_stock_periodic.csv`` into ``fleet/fleet_initial.csv``.

Both offices publish the stock every month, and ``fetch-fleet-periodic.yml``
already keeps it. The stock at the end of December is the annual figure the
Fleet tab needs, so no second source has to be fetched:

    Denmark   Danmarks Statistik BIL52, December    2016-2025: at most 100 cars
              off the curated rows (BIL710, 1 January) in any fuel
    Austria   Statistik Austria, 31 December,       2024-2025: at most 11 cars
              provisional                           off the curated rows

What is written
---------------
* A year the annual file does not have yet, from the first one after its newest
  row. Rows from the final annual tables are never replaced, and older gaps are
  not filled.
* A row this script wrote before, when the office revised the month.

A year that jumps by more than MAX_JUMP against the one before is not written
and fails the run. From April on, a missing last December is a warning.

Run monthly by ``refresh-fleet-data.yml``; no network.

Usage
-----
    python scripts/build_fleet_yearend.py [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLEET_CSV = ROOT / "fleet" / "fleet_initial.csv"
PERIODIC_CSV = ROOT / "fleet" / "fleet_stock_periodic.csv"
COUNTRIES = ("Denmark", "Austria")
VARIANT = "Whole"
MARK = "31 Dec from fleet_stock_periodic.csv"
MAX_JUMP = 0.05

FLEET_COLUMNS = ["country", "variant", "year", "source", "BEV", "PHEV", "EREV", "HEV", "MHEV",
                 "PETROL", "DIESEL", "GAS", "CNG", "LPG", "FLEXFUEL", "ETHANOL", "OTHERS", "TOTAL", "notes"]
FUELS = FLEET_COLUMNS[4:17]


def fuel_sum(row: dict) -> float:
    return sum(float(row[c]) for c in FUELS if row.get(c) not in ("", None))


def year_end(row: dict) -> dict:
    """A December row of the periodic file -> an annual row. The Fleet tab and
    the upserts split lines on commas, so the texts must not hold one."""
    text = lambda s: s.replace(",", ";").strip()  # noqa: E731
    source = text(row["source"])
    return {**{c: row.get(c, "") for c in FLEET_COLUMNS}, "year": row["period"][:4],
            "source": f"{source} ({MARK})", "notes": text(row["notes"])}


def rows_to_write(annual: list[dict], periodic: list[dict]) -> list[dict]:
    out = []
    for country in COUNTRIES:
        have = {int(r["year"]): r for r in annual if (r["country"], r["variant"]) == (country, VARIANT)}
        newest = max(have)
        previous = have[newest]
        for p in sorted((r for r in periodic if (r["country"], r["variant"]) == (country, VARIANT)
                         and r["period"].endswith("-12")), key=lambda r: r["period"]):
            year = int(p["period"][:4])
            own = year in have and MARK in have[year]["source"]
            if not own and year <= newest:
                continue
            row = year_end(p)
            before = have.get(year - 1) or previous
            jump = fuel_sum(row) / fuel_sum(before) - 1
            if int(before["year"]) != year - 1 or abs(jump) > MAX_JUMP:
                raise SystemExit(f"{country} {year}: {fuel_sum(row):,.0f} cars, {jump:+.1%} against "
                                 f"{before['year']}. Nothing written, check the source.")
            have[year] = previous = row
            out.append(row)
    return out


def missing(annual: list[dict], rows: list[dict], today: date) -> list[str]:
    """Countries whose last year-end is overdue (both offices need a few weeks)."""
    due = today.year - 1 if today.month >= 4 else today.year - 2
    newest = {c: max(int(r["year"]) for r in annual + rows
                     if (r["country"], r["variant"]) == (c, VARIANT)) for c in COUNTRIES}
    return [f"{c} ends in {y}, expected {due}" for c, y in newest.items() if y < due]


def line(row: dict) -> str:
    return ",".join(str(row[c]) for c in FLEET_COLUMNS)


def upsert(rows: list[dict], path: Path = FLEET_CSV) -> bool:
    """Replace own rows in place, put a new year behind the country's last one;
    every other line is kept byte for byte."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[0].split(",") != FLEET_COLUMNS:
        raise SystemExit("fleet CSV header does not match docs/architecture/37 §2.1: nothing written")
    for row in rows:
        key = [row["country"], row["variant"]]
        own = [i for i, ln in enumerate(lines) if ln.split(",")[:2] == key]
        same = [i for i in own if lines[i].split(",")[2] == str(row["year"])]
        if same:
            lines[same[0]] = line(row)
        else:
            lines.insert(own[-1] + 1, line(row))
    result = "\n".join(lines)
    if result == text:
        return False
    path.write_text(result, encoding="utf-8")
    return True


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    annual, periodic = read(FLEET_CSV), read(PERIODIC_CSV)
    rows = rows_to_write(annual, periodic)
    for r in rows:
        print(f"{r['country']} {r['year']}: total {fuel_sum(r):,.0f}  BEV {float(r['BEV']):,.0f}")
    for m in missing(annual, rows, date.today()):
        print(f"::warning::year-end stock overdue: {m}")
    if args.dry_run:
        return 0
    print("[write] fleet/fleet_initial.csv: " + ("updated" if upsert(rows) else "no change"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
