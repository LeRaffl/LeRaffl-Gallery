#!/usr/bin/env python3
"""Regression tests for scripts/fetch_china.py (no network).

Run:  python scripts/test_fetch_china.py

CPCA does not report a separate Other count; ICE is the combustion residual.
#429: OTHERS must be empty, never 0 / 0.0 / the typo .0, and build_rows
must not write a zero that later upserts would paint back in.
"""
from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_china as fc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
fails: list[str] = []


def check(name: str, cond: bool) -> None:
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


PARSED = {
    "retail": {"TOTAL": 100.0, "NEV": 40.0, "ICE": 60.0},
    "wholesale": {
        "TOTAL": 120.0, "NEV": 50.0, "ICE": 70.0,
        "BEV": 30.0, "PHEV": 15.0, "EREV": 5.0,
    },
}
OCR = {"BEV": 22.0, "PHEV": 12.0, "EREV": 6.0}


def test_build_rows_leaves_others_empty() -> None:
    retail, wholesale = fc.build_rows("2026-09", PARSED, OCR)
    check("retail row is built", retail is not None)
    check("wholesale row is built", wholesale is not None)
    check("retail OTHERS is empty, not 0", retail["OTHERS"] == "")
    check("wholesale OTHERS is empty, not 0", wholesale["OTHERS"] == "")
    # without OCR the ws-proportional path must also leave OTHERS empty
    retail2, _ = fc.build_rows("2026-09", PARSED, None)
    check("ws-proportional retail OTHERS is empty", retail2 is not None and retail2["OTHERS"] == "")


def test_committed_csvs_have_empty_others() -> None:
    typo = []
    nonempty = []
    for rel, variant in (("data/China.csv", "Whole"), ("data/China_Wholesale.csv", "Wholesale")):
        path = ROOT / rel
        text = path.read_bytes()
        check(f"{rel} keeps CRLF", b"\r\n" in text)
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        check(f"{rel} has rows", len(rows) > 0)
        for r in rows:
            val = r.get("OTHERS", "")
            if val == ".0":
                typo.append((rel, r["period"]))
            if val not in ("",):
                nonempty.append((rel, r["period"], val))
        check(f"{rel} variant is {variant}", all(r["variant"] == variant for r in rows))
    check("no .0 typo remains in OTHERS", typo == [])
    check("every OTHERS cell is empty", nonempty == [])


def test_upsert_writes_empty_others() -> None:
    retail, wholesale = fc.build_rows("2026-09", PARSED, OCR)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "China.csv"
        # seed a prior month that already used the old 0.0 default
        path.write_text(
            "period,time_interval,variant,source,BEV,PHEV,EREV,OTHERS,ICE,TOTAL,notes\r\n"
            "2026-08,monthly,Whole,CPCA,1,1,1,0.0,1,4,\r\n",
            encoding="utf-8",
        )
        fc.upsert_csv(str(path), [retail], "Whole")
        with path.open(newline="", encoding="utf-8") as fh:
            by = {r["period"]: r for r in csv.DictReader(fh)}
        check("upsert writes empty OTHERS for a new month", by["2026-09"]["OTHERS"] == "")
        check("upsert does not rewrite an untouched month", by["2026-08"]["OTHERS"] == "0.0")


if __name__ == "__main__":
    test_build_rows_leaves_others_empty()
    test_committed_csvs_have_empty_others()
    test_upsert_writes_empty_others()
    print(f"{'FAILED' if fails else 'passed'}: {len(fails)} failure(s)")
    sys.exit(1 if fails else 0)
