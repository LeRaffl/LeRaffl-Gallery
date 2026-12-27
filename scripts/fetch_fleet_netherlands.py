#!/usr/bin/env python3
"""
Fetch the Dutch stock of passenger cars by fuel from Statistics Netherlands
(CBS) and upsert it into ``fleet/fleet_initial.csv`` (variant ``Whole``).

Source
------
CBS StatLine 86402NED "Personenauto's actief; type eigenaar, brandstof,
leeftijd, 1 januari" (open OData API, no key), built from the RDW register,
1 January 2019 onwards: https://opendata.cbs.nl/ODataApi/odata/86402NED

"Actief" are cars allowed on the road: suspended cars, dealer stock and cars
not insured in the whole year before are left out. The 1 January figure of year
Y is the stock at the end of Y - 1 and is written as year Y - 1.

The rows typed in by hand before had no source, counted about 2.5 % more cars
and kept full hybrids in petrol; CBS lists them separately.

Mapping (title of the characteristic -> column)::

    volledig elektrisch (FEV)     BEV
    PHEV-<fuel>                   PHEV
    HEV-<fuel>                    HEV
    benzine / diesel              PETROL / DIESEL
    LPG / CNG                     LPG / CNG
    LNG, ethanol, waterstof, onbekend   OTHERS
    Totaal                        TOTAL

CBS withholds very small groups (shown as "."). What the published fuels lack to
the total goes to OTHERS; more than MAX_WITHHELD cars fail the run. A fuel title the script does not know fails it too. New figures come at the end of the first
quarter and are provisional.

Annual, idempotent, no render: run by ``refresh-fleet-data.yml``.

Usage
-----
    python scripts/fetch_fleet_netherlands.py [--file PATH] [--dry-run]

``--file`` is a JSON object with the two CBS responses:
``{"KenmerkenPersonenauto": {...}, "TypedDataSet": {...}}``.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_fleet_yearend import FLEET_COLUMNS, upsert  # noqa: E402

COUNTRY = "Netherlands"
TABLE = "86402NED"
API = f"https://opendata.cbs.nl/ODataApi/odata/{TABLE}"
SOURCE = f"CBS {TABLE} (1 Jan {{next}})"
NOTES = "cars allowed on the road (CBS actief)"
PREFIX = "Brandstof: "
MAX_WITHHELD = 200
COLUMNS = ["BEV", "PHEV", "HEV", "PETROL", "DIESEL", "CNG", "LPG", "OTHERS"]
FUELS = {"benzine": "PETROL", "diesel": "DIESEL", "volledig elektrisch (FEV)": "BEV",
         "Liquefied Petroleum Gas (LPG)": "LPG", "Compressed Natural Gas (CNG)": "CNG",
         "Liquefied Natural Gas (LNG)": "OTHERS", "ethanol": "OTHERS", "waterstof": "OTHERS",
         "onbekend": "OTHERS"}


def column(title: str) -> str | None:
    """CBS characteristic -> column; None for age bands."""
    title = title.strip()
    if title == "Totaal":
        return "TOTAL"
    if not title.startswith(PREFIX):
        return None
    fuel = title[len(PREFIX):]
    m = re.match(r"(PHEV|HEV)-", fuel)
    if m:
        return m.group(1)
    if fuel not in FUELS:
        raise SystemExit(f"CBS {TABLE}: unknown fuel {fuel!r}. Nothing written.")
    return FUELS[fuel]


def parse(doc: dict) -> list[dict]:
    columns = {k["Key"].strip(): column(k["Title"]) for k in doc["KenmerkenPersonenauto"]["value"]}
    years: dict[int, dict] = {}
    for r in doc["TypedDataSet"]["value"]:
        col, m = columns[r["KenmerkenPersonenauto"].strip()], re.fullmatch(r"(\d{4})JJ00", r["Perioden"])
        if not col or not m:
            continue
        cell = years.setdefault(int(m.group(1)) - 1, {"TOTAL": 0, **{c: 0 for c in COLUMNS}})
        cell[col] += int(r["TotaalPersonenautoS_1"] or 0)      # null = withheld
    rows = []
    for year, cell in sorted(years.items()):
        withheld = cell["TOTAL"] - sum(cell[c] for c in COLUMNS)
        if cell["TOTAL"] <= 0 or not 0 <= withheld <= MAX_WITHHELD:
            raise SystemExit(f"Netherlands {year}: fuels do not add up to the total: {cell}. Nothing written.")
        cell["OTHERS"] += withheld
        rows.append({**{c: "" for c in FLEET_COLUMNS}, "country": COUNTRY, "variant": "Whole", "year": year,
                     "source": SOURCE.format(next=year + 1), "notes": NOTES, **cell})
    return rows


def fetch() -> dict:
    import http_retry
    s, out = http_retry.session(), {}
    for part in ("KenmerkenPersonenauto", "TypedDataSet"):
        resp = s.get(f"{API}/{part}?$format=json", timeout=120)
        resp.raise_for_status()
        out[part] = resp.json()
        if out[part].get("odata.nextLink"):
            raise SystemExit(f"CBS {TABLE}: {part} came in pages, which this script does not read. Nothing written.")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", help="parse saved CBS responses (see above)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    rows = parse(json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file else fetch())
    if not rows:
        raise SystemExit("CBS returned no usable rows: refusing to touch the file")
    last = rows[-1]
    print(f"Netherlands {rows[0]['year']}-{last['year']}: total {last['TOTAL']:,}  BEV {last['BEV']:,}  HEV {last['HEV']:,}")
    if not args.dry_run:
        print("[write] fleet/fleet_initial.csv: " + ("updated" if upsert(rows) else "no change"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
