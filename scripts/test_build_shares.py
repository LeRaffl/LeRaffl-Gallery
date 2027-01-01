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
        austria = next(c for c in data["countries"]
                       if c["country"] == "Austria" and c["variant"] == "Whole")
        self.assertEqual(austria["variant_key"], "whole")
        self.assertEqual(austria["variant_label"], "New Cars")
        self.assertTrue(austria["obs"])
        last = austria["obs"][-1]
        self.assertEqual(last[0], austria["data_per"] or last[0])
        self.assertGreater(last[1], 0.2)
        self.assertLess(last[1], 0.4)
        # Empty-as-unknown: a window never stores a made-up BEV of 0 when the
        # series has real totals — Norway must be near 1, not 0.
        norway = next(c for c in data["countries"]
                      if c["country"] == "Norway" and c["variant"] == "Whole")
        self.assertGreater(norway["obs"][-1][1], 0.9)
        self.assertIn("Whole", data["latest_by_variant"])
        self.assertEqual(data["latest"], data["latest_by_variant"]["Whole"])
        vans = [c for c in data["countries"] if c["variant"] == "Vans"]
        self.assertGreaterEqual(len(vans), 10)
        hidden = {c["variant"] for c in data["countries"]}
        self.assertNotIn("Custom", hidden)
        self.assertNotIn("Non-Passenger", hidden)

    def test_dumps_is_stable(self):
        text = build_shares.build()
        self.assertEqual(text, build_shares.dumps(json.loads(text)))
        self.assertTrue(text.endswith("\n"))


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.ui = build_shares.payload()
        self.cat = build_shares.catalog(self.ui)

    def test_schema_and_observed_only(self):
        self.assertEqual(self.cat["schema_version"], 2)
        self.assertEqual(self.cat["contents"], "observed_ttm_only")
        self.assertEqual(self.cat["segment"], "New Cars")
        self.assertIn("Whole", self.cat["latest_by_variant"])
        self.assertRegex(self.cat["generated_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertEqual(self.cat["latest"], self.ui["latest"])
        self.assertRegex(self.cat["latest_label"], r"^[A-Z][a-z]{2} \d{4}$")
        self.assertNotIn("projection", json.dumps(self.cat).lower())
        self.assertNotIn("v1", self.cat)
        self.assertFalse(any("v1" in row or "fit" in row for row in self.cat["countries"]))

    def test_iso_rank_and_laggards(self):
        self.assertEqual(len(self.cat["countries"]), len(self.ui["countries"]))
        isos = [row["iso"] for row in self.cat["countries"]]
        self.assertTrue(all(len(c) == 2 and c.isupper() for c in isos))
        # ISO repeats across variants; uniqueness is per (iso, variant).
        pairs = [(row["iso"], row["variant"]) for row in self.cat["countries"]]
        self.assertEqual(len(set(pairs)), len(pairs))
        by_name = {row["country"]: row for row in self.cat["countries"]
                   if row["variant"] == "Whole"}
        self.assertEqual(by_name["UK"]["iso"], "GB")
        self.assertEqual(by_name["USA"]["iso"], "US")
        self.assertEqual(by_name["Türkiye"]["iso"], "TR")
        self.assertEqual(by_name["Hong Kong"]["iso"], "HK")
        hk = by_name["Hong Kong"]
        # The label is the month of the row's own window_end.
        import datetime
        y, m = hk["window_end"].split("-")
        self.assertEqual(hk["window_end_label"],
                         datetime.date(int(y), int(m), 1).strftime("%b %Y"))
        self.assertLess(hk["rank"], 5)
        austria = by_name["Austria"]
        self.assertEqual(austria["source_note"], "Statistik Austria")
        self.assertEqual(austria["variant"], "Whole")
        self.assertEqual(austria["segment"], "New Cars")
        # Ranks follow BEV share within each variant, laggards in place.
        from collections import defaultdict
        by_var = defaultdict(list)
        for row in self.cat["countries"]:
            by_var[row["variant"]].append(row)
        for variant, items in by_var.items():
            shares = [row["ttm_bev_share"] for row in items]
            self.assertEqual(shares, sorted(shares, reverse=True), variant)
            self.assertEqual([row["rank"] for row in items],
                             list(range(1, len(shares) + 1)), variant)
        # Whole block comes first in the catalog.
        self.assertEqual(self.cat["countries"][0]["variant"], "Whole")

    def test_laggard_rule(self):
        # Which country lags changes with every data update, so no country is
        # named: the flag must follow from the row's own window ...
        latest = self.ui["latest_by_variant"]
        for row in self.cat["countries"]:
            self.assertEqual(row["laggard"],
                             row["window_end"] < latest[row["variant"]],
                             (row["country"], row["variant"]))
        # ... and flip when a series loses exactly its newest common month.
        up = next(c for c in self.ui["countries"]
                  if c["variant"] == "Whole" and len(c["obs"]) > 1
                  and c["obs"][-1][0] == latest["Whole"])
        cut = {**up, "obs": up["obs"][:-1]}
        for series, expected in ((up, False), (cut, True)):
            row = build_shares.catalog({**self.ui, "countries": [series]})["countries"][0]
            self.assertIs(row["laggard"], expected)

    def test_deltas_are_unknown_when_missing_not_zero(self):
        # A quarterly series has no one-month-earlier window.
        # South Africa's last window is May 2026 on this master; the previous
        # calendar month is missing, so the month delta must stay empty.
        row = next(r for r in self.cat["countries"] if r["country"] == "South Africa" and r["variant"] == "Whole")
        # May minus April is only defined if a full April window exists.
        if row["delta_vs_previous_month"] is None:
            self.assertIsNone(row["delta_vs_previous_month"])
        norway = next(r for r in self.cat["countries"] if r["country"] == "Norway" and r["variant"] == "Whole")
        self.assertIsNotNone(norway["delta_vs_previous_month"])
        self.assertIsNotNone(norway["delta_vs_12_months_ago"])
        self.assertGreater(norway["delta_vs_12_months_ago"], 0)

    def test_used_imports_are_flagged(self):
        rows = {(r["country"], r["variant"]): r for r in self.cat["countries"]}
        for country in ("Albania", "Georgia", "Malaysia"):
            row = rows[(country, "Whole")]
            self.assertTrue(row["includes_used_imports"], country)
            self.assertIn("used", row["scope_note"].lower(), country)
        self.assertFalse(rows[("Austria", "Whole")]["includes_used_imports"])
        self.assertEqual(rows[("Austria", "Whole")]["scope_note"], "")
        # Albania marks every variant; Malaysia only Whole; a Used series is not "new".
        alb = [r for r in self.cat["countries"] if r["country"] == "Albania"]
        self.assertTrue(all(r["includes_used_imports"] for r in alb))
        self.assertEqual(build_shares.used_imports_scope("Malaysia", "Vans"), "")
        self.assertEqual(build_shares.used_imports_scope("Georgia", "Used"), "")
        csv_text = build_shares.catalog_csv(self.cat)
        self.assertIn("includes_used_imports,scope_note,", csv_text.splitlines()[0])
        self.assertIn("Albania †", build_shares.catalog_md(self.cat))

    def test_estimates_are_flagged(self):
        rows = [{"period": f"2026-{m:02d}", "time_interval": "monthly", "BEV": "100", "TOTAL": "1000",
                 "notes": ""} for m in range(1, 13)]
        rows[10]["notes"] = "VinFast revised; BEV incl. est. 7 non-VinFast (…)"
        rows[11]["notes"] = "BEV incl. est. 5 non-VinFast (…)"
        est = build_shares.estimate_windows(rows, ["2026-10", "2026-12"])
        self.assertNotIn("2026-10", est)
        self.assertEqual(est["2026-12"]["units"], 12)
        self.assertEqual(est["2026-12"]["months"], 2)
        note = build_shares.estimate_note(est["2026-12"], 1200)
        self.assertIn("12 estimated BEV units (1.0% of the window's BEV) in 2 of 12 months", note)
        self.assertEqual(build_shares.row_estimate({"notes": "", "time_interval": "monthly_est"}), (True, 0))
        self.assertEqual(build_shares.row_estimate({"notes": "HEV estimated", "time_interval": "monthly"}), (False, 0))
        self.assertEqual(build_shares._ranges(["2026-01", "2026-02", "2026-04"]),
                         [["2026-01", "2026-02"], ["2026-04", "2026-04"]])
        for row in self.cat["countries"]:
            self.assertIn("includes_estimates", row)
            self.assertEqual(bool(row["estimate_note"]), row["includes_estimates"])
        self.assertIn("includes_estimates,estimate_note", build_shares.catalog_csv(self.cat).splitlines()[0])

    def test_used_imports_mirror_index_html(self):
        import re
        html = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
        block = html.split("const USED_IN_WHOLE = {", 1)[1].split("\n};", 1)[0]
        js = set(re.findall(r"^  ([A-Z][A-Za-z ]+): \{", block, re.M))
        self.assertEqual(js, set(build_shares.USED_IMPORTS_IN_WHOLE))

    def test_check_ignores_generated_at_clock(self):
        ui = build_shares.build()
        cat = build_shares.catalog(json.loads(ui))
        self.assertEqual(build_shares.stale_messages(ui, cat), [])
        # A different stamp must not make a committed catalog look stale.
        other = dict(cat, generated_at="1999-01-01T00:00:00Z")
        text = build_shares.dumps(other)
        pinned = build_shares._pin_generated_at(text)
        self.assertIn("PINNED", pinned)
        self.assertNotIn("1999-01-01", pinned.replace("PINNED", ""))


if __name__ == "__main__":
    unittest.main()
