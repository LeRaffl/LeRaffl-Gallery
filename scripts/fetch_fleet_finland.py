#!/usr/bin/env python3
"""
Fetch Finland's stock of passenger cars by fuel from Statistics Finland and
upsert it into ``fleet/fleet_initial.csv`` (variant ``Whole``).

Source
------
StatFin 11ie "Cars by driving power" (open PxWeb API, no key), 31 December,
1990 onwards: https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/mkan/11ie.px

The table counts the cars twice, and the two are far apart::

    USE = "2"  every registered car, also those taken off the road   3,792,918 (2025)
    USE = "0"  cars in traffic                                       2,696,432 (2025)

This script writes the registered cars, the definition the rows had before it
existed. Until 2007 both counts are the same.

Mapping (StatFin driving power -> column)::

    04 Electricity                              BEV
    39, 44 Petrol / Diesel + electricity        PHEV
    01 Petrol                                   PETROL   (full hybrids inside,
    02 Diesel                                   DIESEL    not reported separately)
    everything else (E85, gas, wood, other)     OTHERS
    00 Total                                    TOTAL    (must equal the sum)

Checked 2026-12-25: all 36 years equal the rows that were typed in by hand.

Annual, idempotent, no render: run by ``refresh-fleet-data.yml``.

Usage
-----
    python scripts/fetch_fleet_finland.py [--file PATH] [--dry-run]
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_fleet_yearend import FLEET_COLUMNS, upsert  # noqa: E402

COUNTRY = "Finland"
URL = "https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/mkan/11ie.px"
USE = "2"
SOURCE = "StatFin 11ie (31 Dec)"
NOTES = "registered cars incl. those off the road; HEV folded into PETROL/DIESEL (not reported separately)"
DIM_USE, DIM_CLASS = "ajot_36_20180207", "ajoneuvolaji_2_20190101"
DIM_YEAR, DIM_FUEL = "timeperiod_y", "kayttovoimat_3_20180403"
FUELS = {"04": "BEV", "39": "PHEV", "44": "PHEV", "01": "PETROL", "02": "DIESEL"}
COLUMNS = ["BEV", "PHEV", "PETROL", "DIESEL", "OTHERS"]
QUERY = {"query": [
    {"code": DIM_USE, "selection": {"filter": "item", "values": [USE]}},
    {"code": DIM_CLASS, "selection": {"filter": "item", "values": ["01"]}},
    {"code": DIM_YEAR, "selection": {"filter": "all", "values": ["*"]}},
    {"code": DIM_FUEL, "selection": {"filter": "all", "values": ["*"]}},
], "response": {"format": "json-stat2"}}


def parse(doc: dict) -> list[dict]:
    """JSON-stat2 -> one row per year; a year whose fuels miss the total fails."""
    ids = doc["id"]
    cats = [sorted(doc["dimension"][k]["category"]["index"],
                   key=doc["dimension"][k]["category"]["index"].get) for k in ids]
    years: dict[int, dict] = {}
    for key, value in zip(itertools.product(*cats), doc["value"]):
        k = dict(zip(ids, key))
        if k[DIM_USE] != USE or k[DIM_CLASS] != "01" or value is None:
            continue
        cell = years.setdefault(int(k[DIM_YEAR]), {"TOTAL": 0, **{c: 0 for c in COLUMNS}})
        cell["TOTAL" if k[DIM_FUEL] == "00" else FUELS.get(k[DIM_FUEL], "OTHERS")] += int(value)
    rows = []
    for year, cell in sorted(years.items()):
        if cell["TOTAL"] <= 0 or sum(cell[c] for c in COLUMNS) != cell["TOTAL"]:
            raise SystemExit(f"Finland {year}: fuels do not add up to the total: {cell}. Nothing written.")
        rows.append({**{c: "" for c in FLEET_COLUMNS}, "country": COUNTRY, "variant": "Whole",
                     "year": year, "source": SOURCE, "notes": NOTES, **cell})
    return rows


def fetch() -> dict:
    import http_retry
    resp = http_retry.session().post(URL, json=QUERY, timeout=120)
    resp.raise_for_status()
    return resp.json()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", help="parse a saved StatFin 11ie JSON-stat2 response")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    rows = parse(json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file else fetch())
    if not rows:
        raise SystemExit("StatFin returned no usable rows: refusing to touch the file")
    last = rows[-1]
    print(f"Finland {rows[0]['year']}-{last['year']}: total {last['TOTAL']:,}  BEV {last['BEV']:,}")
    if not args.dry_run:
        print("[write] fleet/fleet_initial.csv: " + ("updated" if upsert(rows) else "no change"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
