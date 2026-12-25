#!/usr/bin/env python3
"""Regression tests for scripts/fetch_fleet_finland.py and
scripts/fetch_fleet_netherlands.py (no network).

Run:  python scripts/test_fetch_fleet_finland_netherlands.py

Pins the decoding of StatFin 11ie and CBS 86402NED, the year convention of the
Dutch table, the refusals, and the committed rows.
"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fleet_yearend as ye  # noqa: E402
import fetch_fleet_finland as fi  # noqa: E402
import fetch_fleet_netherlands as nl  # noqa: E402

checks = []


def check(ok, msg):
    checks.append((bool(ok), msg))


def refused(fn, *a):
    try:
        fn(*a)
    except SystemExit:
        return True
    return False


# ---- Finland
def statfin(cells, years=("2024", "2025")):
    """JSON-stat2 like 11ie; cells[(use, class, year, fuel)] = value."""
    dims = {fi.DIM_USE: ["0", "2"], fi.DIM_CLASS: ["01", "02"], fi.DIM_YEAR: list(years),
            fi.DIM_FUEL: ["00", "01", "02", "04", "39", "44", "40", "Y"], "contentscode": ["mkan-lkm"]}
    ids = list(dims)
    values = [cells.get((u, c, y, f)) for u in dims[fi.DIM_USE] for c in dims[fi.DIM_CLASS]
              for y in dims[fi.DIM_YEAR] for f in dims[fi.DIM_FUEL]]
    return {"id": ids, "size": [len(dims[k]) for k in ids], "value": values,
            "dimension": {k: {"category": {"index": {v: i for i, v in enumerate(dims[k])}}} for k in ids}}


good = {("2", "01", "2025", f): v for f, v in
        {"00": 100, "01": 50, "02": 20, "04": 10, "39": 9, "44": 1, "40": 7, "Y": 3}.items()}
rows = fi.parse(statfin({**good, ("0", "01", "2025", "00"): 60, ("2", "02", "2025", "00"): 30}))
check(len(rows) == 1 and rows[0]["year"] == 2025, "only registered passenger cars, a year without figures is no row")
r = rows[0]
check((r["BEV"], r["PHEV"], r["PETROL"], r["DIESEL"], r["OTHERS"], r["TOTAL"]) == (10, 10, 50, 20, 10, 100),
      f"both plug-in codes in PHEV, E85 and the rest in OTHERS: {r}")
check(r["HEV"] == "" and r["GAS"] == "", "what the table does not report stays blank")
check(refused(fi.parse, statfin({**good, ("2", "01", "2025", "00"): 101})), "fuels that miss the total are refused")


# ---- Netherlands
def cbs(titles, cells):
    keys = {t: f"K{i:05d}" for i, t in enumerate(titles)}
    return {"KenmerkenPersonenauto": {"value": [{"Key": k, "Title": t} for t, k in keys.items()]},
            "TypedDataSet": {"value": [{"KenmerkenPersonenauto": keys[t] + "  ", "Perioden": p, "TotaalPersonenautoS_1": v}
                                       for (t, p), v in cells.items()]}}


T = ["Totaal", "Brandstof: benzine", "Brandstof: diesel", "Brandstof: volledig elektrisch (FEV)",
     "Brandstof: HEV-Benzine", "Brandstof: HEV-Diesel", "Brandstof: PHEV-Benzine",
     "Brandstof: Liquefied Petroleum Gas (LPG)", "Brandstof: Liquefied Natural Gas (LNG)", "Leeftijd: 0 jaar"]
V = dict(zip(T, [1000, 600, 100, 90, 80, 5, 70, 50, None, 77]))
rows = nl.parse(cbs(T, {(t, "2026JJ00"): v for t, v in V.items()}))
r = rows[0]
check(len(rows) == 1 and r["year"] == 2025 and "1 Jan 2026" in r["source"], "1 January 2026 is the stock at the end of 2025")
check((r["BEV"], r["PHEV"], r["HEV"], r["PETROL"], r["DIESEL"], r["LPG"]) == (90, 70, 85, 600, 100, 50),
      f"HEV and PHEV are told apart, HEV is not in petrol: {r}")
check(r["OTHERS"] == 5 and r["TOTAL"] == 1000, "a withheld group ends up in OTHERS, TOTAL is the published one")
check(refused(nl.parse, cbs(T, {(t, "2026JJ00"): v for t, v in {**V, "Totaal": 1300}.items()})), "a larger gap is refused")
check(refused(nl.parse, cbs(T, {(t, "2026JJ00"): v for t, v in {**V, "Totaal": 900}.items()})), "fuels above the total are refused")
check(refused(nl.parse, cbs(T + ["Brandstof: ammoniak"], {("Totaal", "2026JJ00"): 1})), "an unknown fuel is refused, not guessed")

# ---- both write through the shared upsert
path = Path(tempfile.mkdtemp()) / "fleet.csv"
old = ",".join(["Netherlands", "Whole", "2025"] + [""] * (len(ye.FLEET_COLUMNS) - 3))
other = ",".join(["Norway", "Whole", "2025"] + [""] * (len(ye.FLEET_COLUMNS) - 3))
path.write_text("\n".join([",".join(ye.FLEET_COLUMNS), old, other, ""]), encoding="utf-8")
check(ye.upsert(rows, path) and path.read_text(encoding="utf-8").split("\n")[1:] == [ye.line(r), other, ""],
      "the row is replaced in place, another country's row is untouched")
check(not ye.upsert(rows, path), "a second run changes nothing")

# ---- committed rows
with ye.FLEET_CSV.open(newline="", encoding="utf-8") as fh:
    live = [x for x in csv.DictReader(fh) if x["variant"] == "Whole"]
for country, first, source in (("Finland", 1990, "StatFin 11ie"), ("Netherlands", 2018, "CBS 86402NED")):
    own = sorted((x for x in live if x["country"] == country), key=lambda x: int(x["year"]))
    check(int(own[0]["year"]) == first and [int(x["year"]) for x in own] == list(range(first, first + len(own))),
          f"committed: {country} from {first} without a hole")
    check(all(source in x["source"] for x in own), f"committed: every {country} row names its table")
    check(all(ye.fuel_sum(x) == float(x["TOTAL"]) for x in own), f"committed: {country}'s fuels add up to TOTAL")
check(all("," not in x["notes"] + x["source"] for x in live), "committed: no comma inside a text")

bad = [msg for ok, msg in checks if not ok]
for msg in bad:
    print("FAIL:", msg)
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
sys.exit(1 if bad else 0)
