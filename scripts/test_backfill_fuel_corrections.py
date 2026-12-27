#!/usr/bin/env python3
"""Tests for the corrections of past rows (scripts/backfill_fuel_corrections.py),
the two ACEA table builders and the corrected CSVs themselves. No network.

Run:  python scripts/test_backfill_fuel_corrections.py
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backfill_fuel_corrections as b  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def eq(got, want, msg):
    check(got == want, f"{msg}: got {got!r}, want {want!r}")


T = b.Tables()


def rows(name):
    variant = name.split("_")[1] if "_" in name else "Whole"
    return {r["period"]: r for r in b._rows(ROOT / "data" / f"{name}.csv") if r["variant"] == variant}


def year(name, y, col):
    return sum(b.num(r[col]) or 0 for p, r in rows(name).items() if p.startswith(y))


def test_spread_closes_on_months_and_quarter():
    counts = {"BEV": 10, "PHEV": 7, "HEV": 101, "PETROL": 333, "DIESEL": 222, "OTHERS": 5}
    weights = [200, 278, 200]
    recs = b.spread(counts, weights)
    eq([sum(r.values()) for r in recs], weights, "every month adds up to its registrations")
    eq({k: sum(r[k] for r in recs) for k in counts}, counts, "every fuel adds up to the quarter")
    check(all(v >= 0 for r in recs for v in r.values()), "nothing negative")
    eq(sum(b.apportion(92, [3, 1, 0, 7])), 92, "apportion keeps the sum")
    eq(b.apportion(92, [3, 1, 0, 7])[2], 0, "nothing where the weight is 0")


def test_merge_touches_only_what_changes():
    rec = {"BEV": "3.583333333", "HEV": "0.0", "TOTAL": "10.0", "time_interval": "monthly", "notes": "old"}
    check(not b.merge(rec, {"BEV": 3.583333333, "keep": True, "note": "old"}), "same value: untouched")
    eq(rec["BEV"], "3.583333333", "the cell keeps its text")
    check(b.merge(rec, {"HEV": None}), "zero to unknown is a change")
    eq(rec["HEV"], "", "unknown is empty, not 0.0")
    check(b.merge(rec, {"note": "new", "keep": True}), "note added")
    eq(rec["notes"], "new; old", "the old note stays behind the new one")
    check(not b.merge(rec, {"note": "new", "keep": True}), "and is not added twice")


def test_write_is_line_level():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "X.csv"
        p.write_bytes(b"period,time_interval,variant,BEV,TOTAL,notes\r\n"
                      b"2020-01,monthly,Whole,1.50,1e3,\r\n2020-02,monthly,Whole,2.0,20.0,\r\n")
        n = b.write(p, "Whole", {"2020-02": {"BEV": 3, "note": "a, b"}})
        eq(n, 1, "one row changed")
        lines = p.read_bytes().split(b"\r\n")
        eq(lines[1], b"2020-01,monthly,Whole,1.50,1e3,", "an untouched row keeps its bytes")
        eq(lines[2], b'2020-02,monthly,Whole,3.0,20.0,"a, b"', "the changed row")
        try:
            b.write(p, "Whole", {"2021-01": {"BEV": 3}})
            check(False, "a correction for a row that does not exist must stop")
        except SystemExit:
            pass


def test_running_again_changes_nothing():
    for name in b.RULES:
        eq(b.run(name, T, dry_run=True), 0, f"{name}: already corrected")


def test_corrected_rows_add_up():
    """Every corrected row with a petrol/diesel split closes to TOTAL, and no
    cell is negative. Türkiye 2020-08 (272 short) is older than this audit."""
    for name in b.RULES:
        path = ROOT / "data" / f"{name}.csv"
        fuels = [c for c in b._rows(path)[0] if c in (*b.FUELS, "ICE", "FLEXFUEL")]
        variant = name.split("_")[1] if "_" in name else "Whole"
        own = {r["period"]: r for r in b._rows(path) if r["variant"] == variant}
        for p, upd in b.RULES[name](T, own).items():
            vals = [b.num(own[p].get(k)) for k in fuels]
            check(all(v is None or v >= 0 for v in vals), f"{name} {p}: negative")
            split = b.num(own[p].get("PETROL")) is not None or b.num(own[p].get("ICE"))
            if split:
                gap = sum(v or 0 for v in vals) - b.num(own[p]["TOTAL"])
                check(abs(gap) <= 2, f"{name} {p}: off by {gap}")
            check(upd.get("note") is None or own[p]["notes"], f"{name} {p}: no note")


def test_published_figures():
    """Sums that a source prints."""
    for name, y, col, want in (
            ("Singapore", "2021", "BEV", 1739),        # LTA: 339 + 1,400
            ("Türkiye", "2021", "BEV", 3575), ("Türkiye", "2021", "HEV", 53208),
            ("Türkiye", "2022", "BEV", 8312),          # TÜİK, Eurostat
            ("Germany", "2013", "PHEV", 1385), ("Germany", "2014", "PHEV", 4527),  # KBA
            ("Slovenia", "2016", "TOTAL", 64899),      # Eurostat
            ("Romania", "2024", "PHEV", 6801),         # Eurostat
            ("Austria", "2016", "DIESEL", 188823)):    # ACEA, four quarters
        eq(round(year(name, y, col)), want, f"{name} {y} {col}")
    eq(sum(b.num(rows("Singapore")[f"2022-{m:02d}"]["BEV"]) for m in range(1, 7)), 1488,
       "Singapore, first half of 2022: 1,118 + 370")
    check(year("Netherlands", "2014", "PHEV") < 13000, "Netherlands 2014: registrations, not the stock of 36,936")
    italy = rows("Italy")
    check(all(b.num(italy[p]["HEV"]) > b.num(italy[p]["PHEV"]) for p in b.months("2015-01", "2017-01")),
          "Italy 2015-2016: more hybrids than plug-ins")
    for p in b.months("2015-01", "2017-01"):
        for k in ("BEV", "PHEV", "HEV", "TOTAL"):
            parts = sum(b.num(rows(f"Italy_{v}")[p][k]) for v in ("Rental", "NonRental"))
            check(abs(parts - b.num(italy[p][k])) < 1.01, f"Italy {p} {k}: rental + non-rental")


def test_unknown_is_empty():
    for name, p, col in (("Poland", "2012-05", "HEV"), ("Portugal", "2011-05", "HEV"),
                         ("Austria", "2012-05", "HEV"), ("Germany", "2012-05", "PHEV"),
                         ("Lithuania", "2019-05", "PHEV"), ("Slovakia", "2018-05", "PHEV"),
                         ("Brazil", "2019-05", "PHEV"), ("Romania", "2012-06", "BEV")):
        eq(rows(name)[p][col], "", f"{name} {p} {col}")


def test_romania_keeps_aceas_hybrids():
    r = rows("Romania")
    for p, both in (("2025-12", None), ("2026-10", 6635), ("2026-11", 8448)):
        if both:
            eq(b.num(r[p]["PHEV"]) + b.num(r[p]["HEV"]), both, f"{p}: PHEV + HEV = ACEA's hybrids")
        check("PHEV estimated: " in r[p]["notes"], f"{p}: flagged")


def test_reference_tables():
    wide = b._rows(ROOT / "reference" / "acea_quarterly_columns.csv")
    check(len(wide) > 1500 and {r["column"] for r in wide} == {"quarter", "prior-year"}, "both prints of a quarter")
    keys = [(r["country"], r["quarter"], r["column"]) for r in wide]
    eq(len(keys), len(set(keys)), "one row per country, quarter and print")
    for r in wide:
        check(all((b.num(r[k]) or 0) >= 0 for k in ("BEV", "PHEV", "EV", "HEV", "PETROL", "DIESEL")),
              f"{r['country']} {r['quarter']}: negative")
    months = b._rows(ROOT / "reference" / "acea_monthly_totals.csv")
    keys = [(r["country"], r["period"]) for r in months]
    eq(len(keys), len(set(keys)), "one row per country and month")
    # The two ACEA tables agree: a quarter by fuel is the three months' cars.
    q = T.fuels("Poland", "2019-Q2")
    eq(abs(sum(q.values()) - sum(T.month["Poland", p] for p in b.months("2019-04", "2019-06"))) < 200, True,
       "Poland 2019-Q2: fuels = months")


def main():
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} groups, {len(FAILS)} failures")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
