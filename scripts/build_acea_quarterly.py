#!/usr/bin/env python3
"""ACEA's quarterly fuel-type release, per country, as one long table.

reference/acea_country_quarterly.csv — country, quarter (YYYY-Qn), BEV,
PHEV, HEV, PETROL, DIESEL, release, column. ACEA published the country
split by fuel only quarterly until 2022 (monthly per-country tables start
with the 2024-11 release); these XLSX files, one per quarter, are what the
HEV back-estimates for countries whose own source has no hybrid split are
built from (Czechia 2018-2021; a cross-check for the Netherlands and
Finland — docs 10, 12, 51).

ACEA's HEV includes full and mild hybrids; PETROL and DIESEL exclude them.
Each release carries its quarter and the same quarter a year earlier; the
release's own quarter is used, the prior-year column only where no release
of that quarter exists (2014, and 2018 Q1 from the 2019 Q1 file). The
2015-2017 alternative-fuel releases have HEV but no petrol/diesel split, and
merge BEV and PHEV for some countries, so only their HEV is kept.

reference/acea_quarterly_columns.csv — the same files, unmerged: one row per
(country, quarter, column, release), with both columns of every release, the
other alternative fuels (OTHERS = "AFV other than electric", from 2021 NGV +
"LPG + Other") and the 2015 releases' combined plug-ins (EV). A cell ACEA
prints as "-" or "N/A" is empty here, a printed 0 stays 0. The first quarters
of 2018 and 2017 come from the Q2 2018 release (half year minus Q2). The prior-year
columns are ACEA's revised figures; scripts/backfill_fuel_corrections.py
names the column it takes for each country.

    python scripts/build_acea_quarterly.py [--cache DIR] [--out PATH] [--columns-out PATH]
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reference" / "acea_country_quarterly.csv"
COLUMNS_OUT = ROOT / "reference" / "acea_quarterly_columns.csv"
BASE = "https://www.acea.auto/files/"
# One release per quarter (found through the site's media library; the
# 2018-2019 posts themselves only embed charts).
RELEASES = [
    # Alternative-fuel releases: HEV per country, no petrol/diesel split.
    "AFV_registrations_Q1_2015_FINAL.xlsx",
    "AFV_registrations_Q2_2015_FINAL_v2.xlsx",
    "AFV_registrations_Q3_2015_FINAL.xlsx",
    "AFV_registrations_Q4_2015_FINAL.xlsx",
    "20160513_AFV_Q1_2016_FINAL.xlsx",
    "20160907_AFV_Q2_2016_FINAL.xlsx",
    "20161028_AFV_Q3_2016_FINAL.xlsx",
    "20170201_AFV_Q4_2016_FINAL.xlsx",
    "20170504_AFV_Q1_2017_FINAL.xlsx",
    "20170907_AFV_Q2_2017_FINAL.xlsx",
    "20180130_AFV_Q3_2017_FINAL.xlsx",
    "20180201_AFV_Q4_2017_FINAL.xlsx",
    # Fuel-type releases: BEV, PHEV, HEV, petrol, diesel per country.
    "20180905_Fuel_types_Q2_2018_FINAL.xlsx",
    "20181108_PRPC_fuel_Q3_2018_FINAL.xlsx",
    "20190207_PRPC_fuel_Q4_2018_FINAL.xlsx",
    "20190508_PRPC_fuel_Q1_2019_FINAL.xlsx",
    "20190904_PRPC_fuel_Q2_2019_FINAL.xlsx",
    "20191107_PRPC_fuel_Q3_2019_FINAL.xlsx",
    "20200206_PRPC_fuel_Q4_2019_FINAL.xlsx",
    "20200512_PRPC_fuel_Q1_2020_FINAL.xlsx",
    "20200903_PRPC_fuel_Q2_2020-FINAL.xlsx",
    "20201105_PRPC_fuel_Q3_2020_FINAL.xlsx",
    "20210204_PRPC_fuel_Q4_2020_FINAL.xlsx",
    "20210423_PRPC_fuel_Q1_2021_FINAL.xlsx",
    "20210723_PRPC-fuel_Q2-2021_FINAL.xlsx",
    "20211022_PRPC-fuel_Q3-2021_FINAL.xlsx",
    "20220202_PRPC-fuel_Q4-2021_FINAL.xlsx",
    "20220505_PRPC-fuel_Q1-2022_FINAL.xlsx",
    "20220720_PRPC-fuel_Q2-2022_FINAL.xlsx",
    "20221103_PRPC-fuel_Q3-2022_FINAL.xlsx",
    "20230201_PRPC-fuel_Q4-2022_FINAL.xlsx",
]
SHEETS = {"BEV": "BEV", "PHEV": "PHEV", "HEV": "HEV", "HEVs": "HEV",
          "Petrol": "PETROL", "Diesel": "DIESEL"}
FIELDS = ["country", "quarter", "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "release", "column"]
# The unmerged table: sheet name (stripped) -> column; two sheets may add up
# to one column (NGV and "LPG + Other" in 2021-2022).
WIDE_SHEETS = {**SHEETS, "EV": "EV", "EVs": "EV",
               "Other AFV": "OTHERS", "Other AFVs": "OTHERS", "AFV other than electric": "OTHERS",
               "APV other than electric": "OTHERS", "NGV": "OTHERS", "Other": "OTHERS",
               "LPG + Other": "OTHERS"}
WIDE_FUELS = ["BEV", "PHEV", "EV", "HEV", "OTHERS", "PETROL", "DIESEL"]
WIDE_FIELDS = ["country", "quarter", "column", "release_quarter", *WIDE_FUELS]
ALIASES = {"CZECH REPUBLIC": "Czechia", "CZECHIA": "Czechia"}
NOT_COUNTRIES = ("EUROPEAN UNION", "EU", "EFTA", "EU + EFTA", "EU + EFTA + UK", "CHANGE", "UNITS",
                 "TOTAL", "EU14", "EU13", "EU12", "EU11", "EU28", "EU27")


def release_quarter(name: str) -> tuple[int, int]:
    m = re.search(r"Q([1-4])[_-]?(\d{4})", name)
    if not m:
        raise ValueError(f"no quarter in {name}")
    return int(m.group(2)), int(m.group(1))


def country_name(cell: str) -> str | None:
    t = " ".join(str(cell).split()).rstrip("0123456789*").strip()
    up = t.upper()
    if not t or up in NOT_COUNTRIES or up.startswith(("EU", "EFTA", "TOTAL", "SOURCE", "1", "2")):
        return None
    if not re.fullmatch(r"[A-Za-z .'-]+", t):
        return None
    return ALIASES.get(up, t.title())


def parse_sheet(rows) -> dict[str, tuple[float, float]]:
    """{country: (this quarter, same quarter a year earlier)}: the first two
    numbers to the right of a country name."""
    out = {}
    for row in rows:
        for i, cell in enumerate(row):
            if not isinstance(cell, str):
                continue
            name = country_name(cell)
            if not name:
                continue
            nums = [c for c in row[i + 1:] if isinstance(c, (int, float))]
            if len(nums) >= 2:
                out.setdefault(name, (float(nums[0]), float(nums[1])))
            break
    return out


def parse_release(data: bytes, name: str) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    y, q = release_quarter(name)
    sheets = {}
    for sheet, col in SHEETS.items():
        if sheet in wb.sheetnames and col not in sheets:
            sheets[col] = parse_sheet(wb[sheet].iter_rows(values_only=True))
    rows = []
    countries = set().union(*sheets.values()) if sheets else set()
    for which, (yy, label) in enumerate(((y, "quarter"), (y - 1, "prior-year"))):
        for c in sorted(countries):
            rec = {"country": c, "quarter": f"{yy}-Q{q}", "release": BASE + name, "column": label}
            for col, table in sheets.items():
                v = table.get(c)
                rec[col] = "" if v is None else int(v[which])
            if "AFV" in name:       # BEV/PHEV merged for some countries there
                for col in ("BEV", "PHEV", "PETROL", "DIESEL"):
                    rec[col] = ""
            rows.append(rec)
    return rows


def parse_wide_sheet(rows, at: tuple[int, ...] = (1, 2)) -> dict[str, tuple[str, ...]]:
    """{country: (this quarter, same quarter a year earlier)}, read by
    position: the cells `at` that many places right of the country name.
    Unlike parse_sheet, a "-" or "N/A" in one of them does not shift the
    other."""
    out = {}
    for row in rows:
        for i, cell in enumerate(row):
            name = country_name(cell) if isinstance(cell, str) else None
            if not name:
                continue
            cells = [row[i + k] if i + k < len(row) else None for k in at]
            out.setdefault(name, tuple(str(int(c)) if isinstance(c, (int, float)) else ""
                                       for c in cells))
            break
    return out


def parse_wide(data: bytes, name: str) -> list[dict]:
    """Every fuel sheet of one release, both columns, nothing merged away."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    y, q = release_quarter(name)
    # Columns 4 and 5 are the year to date, this year and the year before.
    cells: dict[tuple[str, int], dict[str, str]] = {}
    for sheet in wb.sheetnames:
        col = WIDE_SHEETS.get(sheet.strip())
        if col is None:
            continue
        for c, four in parse_wide_sheet(wb[sheet].iter_rows(values_only=True),
                                        at=(1, 2, 4, 5)).items():
            for which, v in enumerate(four):
                rec = cells.setdefault((c, which), {})
                if v != "" and rec.get(col, "") != "":      # NGV + LPG/other
                    v = str(int(rec[col]) + int(v))
                rec[col] = v if v != "" else rec.get(col, "")
    out = [{"country": c, "quarter": f"{y - which}-Q{q}",
            "column": ("quarter", "prior-year")[which], "release_quarter": f"{y}-Q{q}",
            **{f: rec.get(f, "") for f in WIDE_FUELS}}
           for (c, which), rec in cells.items() if which < 2 and any(rec.values())]
    if (y, q) == (2018, 2):
        # The first fuel-type release: no Q1 file exists, so the first quarter
        # of 2018 and of 2017 is the half year minus the second quarter.
        for c in {c for c, _ in cells}:
            for which in (0, 1):
                half, quarter = cells.get((c, which + 2), {}), cells.get((c, which), {})
                rec = {f: str(int(half[f]) - int(quarter[f]))
                       if half.get(f) and quarter.get(f) else "" for f in WIDE_FUELS}
                if any(rec.values()):
                    out.append({"country": c, "quarter": f"{y - which}-Q1",
                                "column": ("quarter", "prior-year")[which],
                                "release_quarter": f"{y}-Q{q}", **rec})
    return out


def release_bytes(name: str, cache: Path | None) -> bytes:
    path = cache / name if cache else None
    if path and path.exists():
        return path.read_bytes()
    import requests
    r = requests.get(BASE + name, timeout=120)
    r.raise_for_status()
    if path:
        path.write_bytes(r.content)
    return r.content


def build_wide(releases: dict[str, bytes]) -> list[dict]:
    rows = [r for name, data in releases.items() for r in parse_wide(data, name)]
    return sorted(rows, key=lambda r: (r["country"], r["quarter"], r["release_quarter"]))


def build(releases: dict[str, bytes]) -> list[dict]:
    by_key: dict[tuple[str, str], dict] = {}
    for name, data in releases.items():
        for rec in parse_release(data, name):
            key = (rec["country"], rec["quarter"])
            # A quarter's own release wins over a later prior-year column.
            if key not in by_key or (by_key[key]["column"] == "prior-year"
                                     and rec["column"] == "quarter"):
                by_key[key] = rec
    return [by_key[k] for k in sorted(by_key)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, help="directory with the XLSX files (downloaded if missing)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--columns-out", type=Path, default=COLUMNS_OUT)
    args = ap.parse_args()
    releases = {name: release_bytes(name, args.cache) for name in RELEASES}
    for path, fields, rows in ((args.out, FIELDS, build(releases)),
                               (args.columns_out, WIDE_FIELDS, build_wide(releases))):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"{path}: {len(rows)} country-quarters", file=sys.stderr)


if __name__ == "__main__":
    main()
