#!/usr/bin/env python3
"""Windows, empty cells, and the Shares JSON contract."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_shares
import model_card as mc


def _row(period, bev, phev, total, interval="monthly"):
    rec = {
        "period": period, "variant": "Whole", "time_interval": interval,
        "BEV": bev, "PHEV": phev, "TOTAL": total,
    }
    return rec


class WindowTests(unittest.TestCase):
    def test_full_monthly_window(self):
        rows = [_row(f"2025-{m:02d}", 10, 2, 100) for m in range(1, 13)]
        got = build_shares.window_at(rows, rows[-1])
        self.assertIsNotNone(got)
        bev, phev = got
        self.assertAlmostEqual(bev, 0.10)
        self.assertAlmostEqual(phev, 0.02)

    def test_empty_bev_is_unknown_not_zero(self):
        rows = [_row(f"2025-{m:02d}", 10 if m != 6 else "", 0, 100)
                for m in range(1, 13)]
        self.assertIsNone(build_shares.window_at(rows, rows[-1]))

    def test_empty_total_drops_the_window(self):
        rows = [_row(f"2025-{m:02d}", 10, 0, 100 if m != 3 else "")
                for m in range(1, 13)]
        self.assertIsNone(build_shares.window_at(rows, rows[-1]))

    def test_gap_in_the_calendar_drops_the_window(self):
        # Twelve months ending June 2026, then a July gap, then Aug–Oct.
        rows = []
        for y, m in [(2025, m) for m in range(7, 13)] + [(2026, m) for m in range(1, 11) if m != 7]:
            rows.append(_row(f"{y}-{m:02d}", 10, 0, 100))
        oct_row = next(r for r in rows if r["period"] == "2026-10")
        self.assertIsNone(build_shares.window_at(rows, oct_row))
        june = next(r for r in rows if r["period"] == "2026-06")
        got = build_shares.window_at(rows, june)
        self.assertIsNotNone(got)

    def test_unreported_phev_column_is_zero(self):
        rows = []
        for m in range(1, 13):
            rec = _row(f"2025-{m:02d}", 10, "", 100)
            rec["PHEV"] = ""
            rows.append(rec)
        got = build_shares.window_at(rows, rows[-1])
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got[0], 0.10)
        self.assertEqual(got[1], 0.0)

    def test_partial_phev_column_stays_unknown(self):
        rows = [_row(f"2025-{m:02d}", 10, 2 if m >= 8 else "", 100)
                for m in range(1, 13)]
        got = build_shares.window_at(rows, rows[-1])
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got[0], 0.10)
        self.assertIsNone(got[1])

    def test_quarterly_window(self):
        rows = [_row(f"2025-{m:02d}", 30, 6, 300, "quarterly")
                for m in (3, 6, 9, 12)]
        got = build_shares.window_at(rows, rows[-1])
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got[0], 0.10)
        self.assertAlmostEqual(got[1], 0.02)

    def test_erev_adds_to_phev_when_filled(self):
        rows = []
        for m in range(1, 13):
            rec = _row(f"2025-{m:02d}", 10, 2, 100)
            rec["EREV"] = 3
            rows.append(rec)
        got = build_shares.window_at(rows, rows[-1])
        self.assertAlmostEqual(got[1], 0.05)


class ModeLatestTests(unittest.TestCase):
    def test_majority_wins_over_a_lone_ahead_month(self):
        ends = ["2026-10"] * 50 + ["2026-11"]
        self.assertEqual(build_shares._mode_latest(ends), "2026-10")

    def test_tie_goes_to_the_later_month(self):
        self.assertEqual(build_shares._mode_latest(["2026-09", "2026-10"]),
                         "2026-10")


class JsonContractTests(unittest.TestCase):
    def test_build_writes_new_cars_with_a_latest_month(self):
        data = build_shares.payload()
        self.assertRegex(data["latest"], r"^\d{4}-\d{2}$")
        self.assertGreaterEqual(len(data["countries"]), 50)
        names = [c["country"] for c in data["countries"]]
        self.assertEqual(names, sorted(names))
        austria = next(c for c in data["countries"] if c["country"] == "Austria")
        self.assertTrue(austria["obs"])
        last = austria["obs"][-1]
        self.assertEqual(last[0], austria["data_per"] or last[0])
        self.assertGreater(last[1], 0.2)
        self.assertLess(last[1], 0.4)
        # Empty-as-unknown: a window never stores a made-up BEV of 0 when the
        # series has real totals — Norway must be near 1, not 0.
        norway = next(c for c in data["countries"] if c["country"] == "Norway")
        self.assertGreater(norway["obs"][-1][1], 0.9)

    def test_dumps_is_stable(self):
        text = build_shares.build()
        self.assertEqual(text, build_shares.dumps(json.loads(text)))
        self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
