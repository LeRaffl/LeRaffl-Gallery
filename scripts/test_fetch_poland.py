#!/usr/bin/env python3
"""Tests for scripts/fetch_poland.py: upsert keeps the first of a duplicate key."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_poland as fp  # noqa: E402


HEADER = ",".join(fp.CSV_COLUMNS)
JUNE_OK = "2026-06,monthly,Vans,PZPM,232.0,,,266.0,6854.0,111.0,7463.0,"
JUNE_DUP = "2026-06,monthly,Vans,PZPM,228.0,,,161.0,5700.0,151.0,6240.0,"
MAY = "2026-05,monthly,Vans,PZPM,237.0,,,309.0,5491.0,158.0,6195.0,"


def _write(path: Path, *rows: str) -> None:
    path.write_bytes(("\r\n".join((HEADER,) + rows) + "\r\n").encode())


def _rows(path: Path) -> list[dict]:
    import csv
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class UpsertDuplicateTest(unittest.TestCase):
    def test_upsert_keeps_first_of_two_june_rows(self):
        # Same situation as 2026-09-09: a later manual duplicate of June sat
        # under the correct June row. The next upsert must not keep the last.
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Poland_Vans.csv"
            _write(path, MAY, JUNE_OK, JUNE_DUP)
            added, updated = fp.upsert_csv(str(path), {})
            self.assertEqual((added, updated), (0, 0))
            rows = _rows(path)
            june = [r for r in rows if r["period"] == "2026-06"]
            self.assertEqual(len(june), 1)
            self.assertEqual(june[0]["BEV"], "232.0")
            self.assertEqual(june[0]["TOTAL"], "7463.0")
            self.assertEqual(june[0]["PETROL"], "266.0")

    def test_upsert_does_not_clobber_existing_june_when_adding_july(self):
        july = {
            ("2026-07", "Vans"): {
                "period": "2026-07", "time_interval": "monthly",
                "variant": "Vans", "source": "PZPM",
                "BEV": 228.0, "PHEV": "", "HEV": "",
                "PETROL": 161.0, "DIESEL": 5700.0, "OTHERS": 151.0,
                "TOTAL": 6240.0, "notes": "",
            }
        }
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Poland_Vans.csv"
            _write(path, MAY, JUNE_OK, JUNE_DUP)
            added, updated = fp.upsert_csv(str(path), july)
            self.assertEqual((added, updated), (1, 0))
            rows = {r["period"]: r for r in _rows(path) if r["variant"] == "Vans"}
            self.assertEqual(rows["2026-06"]["TOTAL"], "7463.0")
            self.assertEqual(rows["2026-07"]["TOTAL"], "6240.0")
            self.assertEqual(rows["2026-07"]["BEV"], "228.0")


if __name__ == "__main__":
    unittest.main()
