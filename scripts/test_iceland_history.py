#!/usr/bin/env python3
"""Pin Iceland's 2018 history: the fuel split is ACEA's quarter, never 0.

Run:  python scripts/test_iceland_history.py

data/Iceland.csv 2018-01..2018-12 came from the bulk import with TOTAL in the
hundreds or low thousands but only BEV and PHEV filled; the combustion split
columns were stored as 0.0. A 0 claims "zero petrol cars" and, inside the
strict TTM window, drags the early 2019 shares (Other read 75 % in 2019-01).
They were emptied first (AGENTS.md invariant 4) and filled in December 2026 from
ACEA's quarterly fuel tables (docs/architecture/67-data-corrections.md).
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLIT = ("HEV", "PETROL", "DIESEL", "OTHERS")


def _whole():
    with (ROOT / "data" / "Iceland.csv").open(newline="", encoding="utf-8") as f:
        return {r["period"]: r for r in csv.DictReader(f) if r["variant"] == "Whole"}


def test_2018_split_is_filled_and_flagged():
    rows = _whole()
    months = [f"2018-{m:02d}" for m in range(1, 13)]
    for p in months:
        assert p in rows, f"{p} missing"
        r = rows[p]
        for c in SPLIT:
            assert float(r[c]) > 0, f"{p} {c} = {r[c]!r}, a 0 or an empty cell is back"
        gap = sum(float(r[c]) for c in ("BEV", "PHEV", *SPLIT)) - float(r["TOTAL"])
        assert abs(gap) <= 2, f"{p}: the fuels miss TOTAL by {gap}"
        assert r["time_interval"] == "monthly_est" and "2018-Q" in r["notes"], f"{p}: not flagged"
    q1 = {c: sum(float(rows[p][c]) for p in months[:3]) for c in ("BEV", "HEV", "PETROL")}
    assert q1 == {"BEV": 101, "HEV": 235, "PETROL": 1732}, f"ACEA's first quarter: {q1}"


def test_2019_onward_keeps_its_split():
    rows = _whole()
    assert float(rows["2019-01"]["PETROL"]) > 100
    assert float(rows["2019-12"]["PETROL"]) > 0


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"ok   {name}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {name}: {e}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
