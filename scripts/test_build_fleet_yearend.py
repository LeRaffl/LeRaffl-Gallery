#!/usr/bin/env python3
"""Regression tests for scripts/build_fleet_yearend.py (no network).

Run:  python scripts/test_build_fleet_yearend.py

Pins that only a new December is taken over, that rows from the final annual
tables are never replaced, that an implausible year is refused, and that the
December figures of the committed files still match the curated rows.
"""
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fleet_yearend as ye  # noqa: E402

checks = []


def check(ok, msg):
    checks.append((bool(ok), msg))


def annual(country, year, bev, petrol, source="", **kw):
    return {**{c: "" for c in ye.FLEET_COLUMNS}, "country": country, "variant": "Whole", "year": str(year),
            "source": source, "BEV": str(bev), "PETROL": str(petrol), **kw}


def month(country, period, bev, petrol, source="Office (provisional, 31.12.)"):
    r = annual(country, 0, bev, petrol, source, TOTAL=str(bev + petrol), notes="end of month, HEV folded")
    del r["year"]
    return {**r, "period": period, "time_interval": "monthly"}


def refused(*a):
    try:
        ye.rows_to_write(*a)
    except SystemExit:
        return True
    return False


base = [annual("Denmark", 2024, 100, 900), annual("Denmark", 2025, 150, 870),
        annual("Austria", 2024, 50, 1950), annual("Austria", 2025, 70, 1960)]
months = [month("Denmark", "2024-12", 101, 899), month("Denmark", "2025-12", 151, 869),
          month("Denmark", "2026-11", 195, 840), month("Austria", "2025-12", 71, 1959)]
check(ye.rows_to_write(base, months) == [], "curated years stay, a November is not a year-end")
new = months + [month("Denmark", "2026-12", 200, 835)]
rows = ye.rows_to_write(base, new)
check([(r["country"], r["year"], r["BEV"], r["TOTAL"]) for r in rows] == [("Denmark", "2026", "200", "1035")],
      f"a new December becomes the row of its year: {rows}")
check("," not in rows[0]["source"] + rows[0]["notes"] and ye.MARK in rows[0]["source"], "texts hold no comma and name their origin")
two = ye.rows_to_write(base, new + [month("Denmark", "2027-12", 260, 790)])
check([r["year"] for r in two] == ["2026", "2027"], "two missing years come in order")
check(refused(base, months + [month("Denmark", "2026-12", 200, 1100)]), "a jump of more than 5 % is refused")
check(refused(base, months + [month("Denmark", "2027-12", 200, 835)]), "a year with a hole before it is refused")

head = ",".join(ye.FLEET_COLUMNS)
path = Path(tempfile.mkdtemp()) / "fleet.csv"
other = "Sweden,Whole,2025,x,1,,,,,,2,,,,,,,3,"
path.write_text("\n".join([head] + [ye.line(r) for r in base[:2]] + [other] + [ye.line(r) for r in base[2:]] + [""]), encoding="utf-8")
before = path.read_text(encoding="utf-8").split("\n")
check(ye.upsert(rows, path), "the new row is written")
after = path.read_text(encoding="utf-8").split("\n")
check(after == before[:3] + [ye.line(rows[0])] + before[3:], "behind the country's last row, every other line byte for byte")
check(not ye.upsert(ye.rows_to_write(ye.read(path), new), path), "a second run changes nothing")
revised = months + [month("Denmark", "2026-12", 201, 834)]
check(ye.upsert(ye.rows_to_write(ye.read(path), revised), path) and "Denmark,Whole,2026" in path.read_text(encoding="utf-8")
      and path.read_text(encoding="utf-8").count("Denmark,Whole,2026") == 1, "a revised month replaces the row this script wrote")
check(ye.missing(base, [], date(2027, 3, 9)) == [], "in March the last year-end is not overdue")
check(ye.missing(base, rows, date(2027, 4, 9)) == ["Austria ends in 2025, expected 2026"], "from April on it is")

live, periodic = ye.read(ye.FLEET_CSV), ye.read(ye.PERIODIC_CSV)
have = {(r["country"], r["variant"], r["year"]): r for r in live}
for country in ye.COUNTRIES:
    pairs = [(p, have[(country, "Whole", p["period"][:4])]) for p in periodic
             if p["country"] == country and p["period"] >= "2020" and p["period"].endswith("-12")
             and (country, "Whole", p["period"][:4]) in have]
    off = max(abs(float(p[c] or 0) - float(a[c] or 0)) for p, a in pairs for c in ye.FUELS)
    check(pairs and off <= 100, f"committed: {country}'s December stock is the annual row, at most {off:.0f} cars off")
check(all('"' not in ln for ln in ye.FLEET_CSV.read_text(encoding="utf-8").split("\n")), "committed: the file stays unquoted")

bad = [msg for ok, msg in checks if not ok]
for msg in bad:
    print("FAIL:", msg)
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
sys.exit(1 if bad else 0)
