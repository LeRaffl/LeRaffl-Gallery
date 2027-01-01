#!/usr/bin/env python3
"""Offline tests for scripts/fetch_portugal.py: which year a motordata answer
belongs to. The endpoint names none and serves the old year into January.

    python scripts/test_fetch_portugal.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_portugal as fp  # noqa: E402


def test_series_year():
    full = [float(i) for i in range(1, 13)]
    assert fp.series_year(full, date(2027, 1, 1)) == (2026, 12)       # the 2027-01-01 case
    assert fp.series_year(full, date(2027, 2, 1)) == (2026, 12)       # rolls over late
    assert fp.series_year(full[:11], date(2027, 1, 1)) == (2026, 11)  # December not out yet
    assert fp.series_year(full[:11], date(2026, 12, 1)) == (2026, 11)
    assert fp.series_year(full[:1], date(2027, 2, 1)) == (2027, 1)
    assert fp.series_year([], date(2027, 1, 5)) == (2027, 0)
    assert fp.series_year([5.0] + [0.0] * 11, date(2027, 2, 1)) == (2027, 1)   # zero-padded


def test_running_month_is_not_counted():
    assert fp.series_year([7.0], date(2027, 1, 20)) == (2027, 0)
    assert fp.series_year([float(i) for i in range(1, 13)], date(2026, 12, 15)) == (2026, 11)


def test_more_than_a_year_is_refused():
    try:
        fp.series_year([1.0] * 13, date(2027, 1, 1))
    except RuntimeError:
        return
    raise AssertionError("13 months must raise")


def test_fetch_on_new_years_day_writes_last_year():
    real = fp.fetch_fuel_series
    fp.fetch_fuel_series = lambda s, cat, code: [100.0 if code == "" else 10.0] * 12
    try:
        rows = fp.to_rows(fp.fetch_motordata("0", date(2027, 1, 1)), "Whole")
    finally:
        fp.fetch_fuel_series = real
    assert sorted(p for p, _ in rows) == [f"2026-{m:02d}" for m in range(1, 13)]
    dec = rows[("2026-12", "Whole")]
    assert dec["TOTAL"] == 100.0 and dec["OTHERS"] == 30.0


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} tests passed")
