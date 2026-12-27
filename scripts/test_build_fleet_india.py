#!/usr/bin/env python3
"""Regression tests for scripts/build_fleet_india.py (no network).

Run:  python scripts/test_build_fleet_india.py

Pins how the official count is moved to 31 December, the sums behind BEV and
PHEV, the refusals (gaps, blank cells, lost years, drift from the IEA), the
upsert that touches India's passenger-car rows only, and the committed rows.
"""
import contextlib
import csv
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fleet_india as bi  # noqa: E402

checks = []


def check(ok, msg):
    checks.append((bool(ok), msg))


def stops(fn, *args):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            fn(*args)
    except SystemExit as e:
        return str(e)
    return ""


# ---- moving the official count to 31 December ------------------------------
years = {2017: {"TOTAL": 100.0, "BEV": 1.0, "PHEV": 0.0}, 2018: {"TOTAL": 200.0, "BEV": 2.0, "PHEV": 0.0},
         2019: {"TOTAL": 300.0, "BEV": 3.0, "PHEV": 4.0}, 2020: {"TOTAL": 400.0, "BEV": 5.0, "PHEV": 6.0}}
months = {"2019-01": 10.0, "2019-02": 20.0, "2019-03": 30.0}
rows = bi.build_rows(years, months, {2018: 9000, 2019: 10000})
t = {r["year"]: r["TOTAL"] for r in rows}
check(t == {2017: 9740, 2018: 9940, 2019: 10240, 2020: 10640},
      f"newest count minus January-March gives the December before; whole years from there: {t}")
b = {r["year"]: (r["BEV"], r["PHEV"]) for r in rows}
base = bi.BEV_BEFORE_2017
check(b == {2017: (base + 1, 0), 2018: (base + 3, 0), 2019: (base + 6, 4), 2020: (base + 11, 10)},
      f"BEV starts from the IEA's figure and adds up, PHEV adds up: {b}")
check(all(r["BEV"] + r["PHEV"] + r["OTHERS"] == r["TOTAL"] for r in rows), "the columns add up to TOTAL")
check(all(r[c] == "" for r in rows for c in ("PETROL", "DIESEL", "HEV", "CNG", "LPG", "EREV", "MHEV")),
      "a fuel nobody publishes stays empty, never 0")
check(all(r["notes"].startswith("estimated:") and "2019" in r["notes"] and r["source"] for r in rows),
      "every row says it is estimated, from which count, and names its sources")

# ---- refusals ---------------------------------------------------------------
gap = {y: v for y, v in years.items() if y != 2018}
check("2018 is incomplete" in stops(bi.build_rows, gap, months, {2019: 10000}), "a hole in the registrations stops the run")
blank = years | {2018: {"TOTAL": 200.0, "BEV": None, "PHEV": 0.0}}
check("BEV is blank somewhere in 2018" in stops(bi.build_rows, blank, months, {2019: 10000}), "a blank cell is unknown, not zero")
check("31 March 2019" in stops(bi.build_rows, years, {"2019-01": 1.0}, {2019: 10000}), "the quarter before the count must be there")
check("no complete year" in stops(bi.build_rows, {}, {}, {2019: 1}), "no data, no rows")

# ---- cross-check with the IEA -----------------------------------------------
iea_csv = "entity,code,year,ev_stock\nIndia,IND,2019,{}\nIndia,IND,2020,{}\nWorld,OWID_WRL,2020,9\n"
tmp = Path(tempfile.mkdtemp())
mine = {r["year"]: r["BEV"] + r["PHEV"] for r in rows}


def verdict(a, z):
    (tmp / "iea.csv").write_text(iea_csv.format(a, z), encoding="utf-8")
    return stops(bi.cross_check, rows, str(tmp / "iea.csv"))


check(bi.iea_stock(iea_csv.format(7, 8)) == {2019: 7.0, 2020: 8.0}, "only India's rows are read")
check(verdict(1, mine[2020]) == "", "only the latest common year decides")
check("nothing written" in verdict(mine[2019], mine[2020] * 2), "half the IEA's figure stops the run")
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    bi.cross_check(rows, str(tmp / "missing.csv"))
check("::warning::" in buf.getvalue(), "an unreachable table only warns")

# ---- upsert -----------------------------------------------------------------
header = ",".join(bi.FLEET_COLUMNS)
d = tmp / "fleet.csv"
other = ["Austria,Whole,2025,,257717,,,440722,,2175898,2407428,,,,,,4336,,note", "India,HDV,2019,x,1,,,,,,,,,,,,,1,",
         "Georgia,Whole,2017,,852,,,23665,,499931,142292,,,,,,561383,,HYBRID = combined"]
d.write_text("\n".join([header, other[0], "India,Whole,2018,,2000,0,,0,,22000000,9000000,,,,,,0,,", other[1], other[2], ""]),
             encoding="utf-8")
check(bi.upsert(rows, d), "the first run writes")
after = d.read_text(encoding="utf-8").split("\n")
check(after == [header, other[0]] + [bi.line(r) for r in rows] + other[1:] + [""],
      "India's car rows stand where they stood; every other line is kept byte for byte")
check(not bi.upsert(rows, d), "a second run changes nothing")
check("can no longer be built" in stops(bi.upsert, rows[1:], d) and d.read_text(encoding="utf-8").split("\n") == after,
      "a year already in the file is never dropped")

# ---- the real data ----------------------------------------------------------
real = bi.build_rows(*bi.registrations())
y, _ = bi.registrations()
march17 = real[0]["TOTAL"] - 0.75 * y[2017]["TOTAL"]
check(abs(march17 / bi.OFFICIAL[2017] - 1) < 0.005,
      f"counting back from the newest count meets the official one of March 2017: {march17:,.0f} vs {bi.OFFICIAL[2017]:,}")
with bi.FLEET_CSV.open(newline="", encoding="utf-8") as fh:
    live = [r for r in csv.DictReader(fh) if r["country"] == "India" and r["variant"] == "Whole"]
check([int(r["year"]) for r in live] == list(range(2017, 2017 + len(live))) and len(live) >= 9, "committed: every year from 2017")
check(all(r["source"] and r["notes"].startswith("estimated:") for r in live), "committed: every row has a source and is flagged")
check(all(int(r["BEV"]) + int(r["PHEV"]) + int(r["OTHERS"]) == int(r["TOTAL"]) for r in live), "committed: the columns add up")

bad = [msg for ok, msg in checks if not ok]
for msg in bad:
    print("FAIL:", msg)
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
sys.exit(1 if bad else 0)
