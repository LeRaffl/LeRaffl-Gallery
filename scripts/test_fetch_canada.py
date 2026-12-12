#!/usr/bin/env python3
"""Offline tests for the note handling in scripts/fetch_canada.py (no network).

Run:  python scripts/test_fetch_canada.py

Pins: a newly fetched Whole quarter gets the StatCan source note instead of an
empty string, a note already in the CSV (legacy text, hand-written) is kept,
and Pickups/Vans (which never carried notes) stay empty.
"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_canada as fc  # noqa: E402

FAILS = []


def check(label, got, want):
    if got != want:
        FAILS.append(f"{label}: got {got!r}, want {want!r}")


class FakeSession:
    """Stands in for requests.Session; get_data is patched below."""


def fake_row(period, variant, note="", bev=1.0):
    return {
        "period": period, "time_interval": "quarterly", "variant": variant,
        "source": fc.SOURCE, "BEV": bev, "PHEV": 0.0, "HEV": 0.0, "PETROL": 9.0,
        "DIESEL": 0.0, "OTHERS": 0.0, "TOTAL": bev + 9.0, "notes": note,
    }


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["period"]: r for r in csv.DictReader(f)}


def test_collect_rows_default_note():
    results = [{
        "status": "SUCCESS",
        "object": {"coordinate": "1.2.3.4.5.6.7.8.9.10",
                   "vectorDataPoint": [{"refPer": "2026-04-01", "value": "100"}]},
    }]
    saved = fc.get_data
    fc.get_data = lambda session, payload: results
    try:
        coords = [("1.2.3.4.5.6.7.8.9.10", "BEV")]
        whole = fc.collect_rows(FakeSession(), fc.PRODUCT_ID, coords, 1, "Whole")
        vans = fc.collect_rows(FakeSession(), fc.PRODUCT_ID, coords, 1, "Vans")
    finally:
        fc.get_data = saved
    check("whole period key", list(whole), ["2026-05"])
    check("whole default note", whole["2026-05"]["notes"], fc.DEFAULT_NOTES["Whole"])
    check("vans stays empty", vans["2026-05"]["notes"], "")
    check("default note text", fc.DEFAULT_NOTES["Whole"],
          "Passenger cars + Multi-purpose vehicles (SUVs/crossovers) = EU M1 "
          "(StatCan cube 20-10-0025)")


def test_upsert_notes():
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d) / "Canada.csv")
        # Existing file: one legacy note, one custom note, one empty note.
        fc_rows = {
            "2025-11": fake_row("2025-11", "Whole", "legacy text"),
            "2026-02": fake_row("2026-02", "Whole", "hand-written"),
            "2026-05": fake_row("2026-05", "Whole", ""),
        }
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fc.CSV_COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in fc_rows.values():
                w.writerow(r)
        default = fc.DEFAULT_NOTES["Whole"]
        incoming = {
            "2025-11": fake_row("2025-11", "Whole", default, bev=2.0),   # revised
            "2026-02": fake_row("2026-02", "Whole", default),
            "2026-05": fake_row("2026-05", "Whole", default),
            "2026-08": fake_row("2026-08", "Whole", default),            # new quarter
        }
        added, updated = fc.upsert_csv(path, incoming)
        out = read(path)
    check("added/updated", (added, updated), (1, 3))
    check("new quarter gets note", out["2026-08"]["notes"], default)
    check("legacy note kept", out["2025-11"]["notes"], "legacy text")
    check("legacy row numbers still update", out["2025-11"]["BEV"], "2.0")
    check("custom note kept", out["2026-02"]["notes"], "hand-written")
    check("empty note filled", out["2026-05"]["notes"], default)


def test_upsert_other_variant_stays_empty():
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d) / "Canada_Vans.csv")
        added, _ = fc.upsert_csv(path, {"2026-08": fake_row("2026-08", "Vans", "")})
        out = read(path)
    check("vans new row empty note", (added, out["2026-08"]["notes"]), (1, ""))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAILS:
        print("FAILED:\n  " + "\n  ".join(FAILS))
        sys.exit(1)
    print("test_fetch_canada: all tests passed")
