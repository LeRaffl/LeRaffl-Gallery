#!/usr/bin/env python3
"""Offline tests for scripts/fetch_south_africa.py (no network).

    python scripts/test_fetch_south_africa.py

Covers: both NEV-table header layouts naamsa has used ("2020 2021 …",
"FY2020 …", "Year 2020 …" with the quarter labels on the same line), the
section-7 sales sentence, the column-sum check, the PHEV/HEV row-swap repair
(the Q4-2025 review's defect) and its tolerance, the annual-exceedance
safety net when the year is incomplete, skipping an unreadable review
without shrinking the window, the middle-month periods,
ICE = TOTAL − NEV, the line-level upsert (foreign rows kept, restatements of
our own rows applied), the self-throttle's file-name parser and the
completeness guard, the Q3-2026 review whose CID fonts ship wrong
ToUnicode maps (real pages 6-7 of the PDF, images stripped, in
scripts/fixtures/south_africa/; parsed only after rebuilding the maps from
the embedded fonts, needs poppler + pypdf + fontTools) and the loud failure
when a review of a quarter missing from the CSV cannot be parsed.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_south_africa as f  # noqa: E402

SALES = """
   2026 Second quarter aggregate industry new passenger car sales at 109,236 units recorded an
   increase of 14,913 units, or a gain of 15,8% compared to the 94,323 new passenger cars sold during
   the corresponding quarter of 2025. Aggregate industry commercial vehicle sales during the second
   quarter of 2026, at 43,883 units, recorded an increase of 3,185 units, or a gain of 7,8% compared to
   the 40,698 units sold during the second quarter of 2026.
"""
TABLE_A = """
                              Year     Year     Year     Year     Year     Year
                                                                                    Q2:2025    Q2:2026
                              2020     2021     2022     2023     2024     2025

     Traditional hybrid        155      627     4,070    6,485   13,616    12,818    2,834      3,912
     Plug-in hybrid            77       51       122     368       738     2,810      547       3,346
     Electric                  92       218      502     929      1,257    1,088      294       1,353
     Total NEVs                324      896     4,694   7,782    15,611   16,716     3,675      8,611
"""
TABLE_FY = """
                                  FY2020           FY2021        FY2022         FY2023          FY2024          Q1:2024      Q1:2025

    Plug-in hybrid                           77           51            122           368              738            141        241
    Traditional hybrid                     155          627          4,070          6,485            13,616          2,587      2,970
    Electric                                 92         218             502           929             1,257           330        276
    Total NEVs                             324          896          4,694         7,782             15,611          3,058      3,487
"""
SALES_Q1_25 = SALES.replace("2026 Second", "2025 First").replace("109,236", "101,776") \
    .replace("94,323", "84,775").replace("43,883", "42,256").replace("40,698", "45,960")

fails = 0


def check(cond, msg):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", msg)


def test_parse_layout_a():
    r = f.parse_review(SALES + TABLE_A)
    check(r["quarter"] == (2026, 2), r["quarter"])
    check(r["totals"][(2026, 2)] == 109236 + 43883, r["totals"])
    check(r["totals"][(2025, 2)] == 94323 + 40698, r["totals"])
    check(r["nev"][(2026, 2)] == {"BEV": 1353, "PHEV": 3346, "HEV": 3912}, r["nev"])
    check(r["nev"][(2025, 2)] == {"BEV": 294, "PHEV": 547, "HEV": 2834}, r["nev"])
    check(sorted(r["annual"]) == [2020, 2021, 2022, 2023, 2024, 2025], r["annual"])
    check(r["annual"][2025]["PHEV"] == 2810, r["annual"])


def test_parse_layout_fy():
    r = f.parse_review(SALES_Q1_25 + TABLE_FY)
    check(r["quarter"] == (2025, 1), r["quarter"])
    check(sorted(r["annual"]) == [2020, 2021, 2022, 2023, 2024], r["annual"])
    check(r["nev"][(2024, 1)] == {"BEV": 330, "PHEV": 141, "HEV": 2587}, r["nev"])


def test_column_sum_guard():
    bad = TABLE_A.replace("3,675      8,611", "3,675      8,612")
    try:
        f.parse_review(SALES + bad)
        check(False, "column-sum mismatch not caught")
    except ValueError:
        pass


def test_missing_sales_sentence():
    try:
        f.parse_review(TABLE_A)
        check(False, "missing sales sentence not caught")
    except ValueError:
        pass


def test_swap_repair():
    q = {(2025, 1): {"BEV": 276, "PHEV": 241, "HEV": 2970},
         (2025, 2): {"BEV": 294, "PHEV": 547, "HEV": 2834},
         (2025, 3): {"BEV": 232, "PHEV": 996, "HEV": 3559},
         (2025, 4): {"BEV": 286, "PHEV": 3452, "HEV": 1026}}   # as printed in Q4-2025
    log = []
    f.reconcile(q, {2025: {"BEV": 1088, "PHEV": 2810, "HEV": 12818}}, log)
    check(q[(2025, 4)] == {"BEV": 286, "PHEV": 1026, "HEV": 3452}, q[(2025, 4)])
    check(any("swapped back" in l for l in log), log)


def test_no_swap_when_consistent():
    q = {(2024, k): {"BEV": 1, "PHEV": 2, "HEV": 3} for k in (1, 2, 3, 4)}
    log = []
    f.reconcile(q, {2024: {"BEV": 4, "PHEV": 8, "HEV": 12}}, log)
    check(q[(2024, 4)] == {"BEV": 1, "PHEV": 2, "HEV": 3} and not log, (q, log))


def test_unfixable_gap_is_logged_not_changed():
    q = {(2024, k): {"BEV": 100, "PHEV": 200, "HEV": 300} for k in (1, 2, 3, 4)}
    log = []
    f.reconcile(q, {2024: {"BEV": 400, "PHEV": 900, "HEV": 1200}}, log)
    check(q[(2024, 1)]["PHEV"] == 200 and any("kept as published" in l for l in log), log)


def test_build_rows_newest_wins_and_period():
    old = f.parse_review(SALES_Q1_25 + TABLE_FY)
    old["nev"][(2025, 2)] = {"BEV": 1, "PHEV": 1, "HEV": 1}   # an older, superseded value
    old["totals"][(2025, 2)] = 1
    new = f.parse_review(SALES + TABLE_A)
    rows = f.build_rows([old, new], [])
    check(set(rows) >= {"2024-02", "2025-02", "2025-05", "2026-05"}, sorted(rows))
    check(rows["2025-05"][1]["BEV"] == 294, rows["2025-05"])
    c = f.counts_of(rows["2026-05"][1])
    check(c["ICE"] == 153119 - 1353 - 3346 - 3912 and c["TOTAL"] == 153119, c)


def test_period_of():
    check([f.period_of(2026, q) for q in (1, 2, 3, 4)] ==
          ["2026-02", "2026-05", "2026-08", "2026-11"], "middle months")


def test_quarter_from_name():
    cases = {
        "https://x/20260820-naamsa-2nd-Quarter-2026-Review-of-Business-Conditions.pdf": (2026, 2),
        "https://x/20260217-naamsa-4th-Quarter-2025-Review-of-Business-Conditions.pdf": (2025, 4),
        "https://x/20251119-naamsa-Quarter-3-2025-Review-of-Business-Conditions.pdf": (2025, 3),
        "https://x/20250220-naamsa-Q4-Review-of-Business-Conditions-2024.pdf": (2024, 4),
        "https://x/20240521-naamsa-Q1-2024-Review-of-Business-Conditions-2024.pdf": (2024, 1),
        "https://x/20260527-SIGNED-naamsa-1st-Quarter-2026-Review-of-Business-Conditions.pdf": (2026, 1),
        "https://x/20261112-Q3-2026-naamsa-Quarterly-Review-of-Business-Conditions.pdf": (2026, 3),
    }
    for name, want in cases.items():
        check(f.quarter_from_name(name) == want, (name, f.quarter_from_name(name)))


def test_upsert():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.csv"
        hdr = ",".join(f.CSV_COLUMNS)
        foreign = "2025-02,quarterly,Whole,hand,1,1,1,1,4,"
        own = "2025-05,quarterly,Whole,naamsa.net,1,1,1,1,4,"
        p.write_text(f"{hdr}\n{foreign}\n{own}\n", encoding="utf-8")
        v = {"BEV": 2, "PHEV": 2, "HEV": 2, "TOTAL": 10}
        upd = {per: f.render_line(per, "quarterly", v, "") for per in ("2025-02", "2025-05", "2025-08")}
        st = f.upsert_lines(p, upd, force=False)
        check(st["skipped"] == ["2025-02"] and st["updated"] == ["2025-05"]
              and st["added"] == ["2025-08"], st)
        text = p.read_text(encoding="utf-8")
        check(foreign in text, "foreign row must stay byte-identical")
        check("2025-05,quarterly,Whole,naamsa.net,2,2,2,4,10," in text, text)
        st = f.upsert_lines(p, upd, force=True)
        check(st["updated"] == ["2025-02"], st)


def test_completeness_guard():
    rows = {"2025-05": ("quarterly", {"TOTAL": 100000}, ""),
            "2026-05": ("quarterly", {"TOTAL": 50000}, "")}
    try:
        f.completeness(rows, "2026-05", [], force=False)
        check(False, "completeness guard did not fire")
    except SystemExit:
        pass
    f.completeness(rows, "2026-05", [], force=True)


def test_newest_distinct():
    urls = ["https://x/20251119-naamsa-Quarter-3-2025-Review-of-Business-Conditions.pdf",
            "https://x/20260217-naamsa-4th-Quarter-2025-Review-of-Business-Conditions.pdf",
            "https://x/20260527-naamsa-1st-Quarter-2026-Review-of-Business-Conditions.pdf",
            "https://x/20260820-naamsa-2nd-Quarter-2026-Review-of-Business-Conditions.pdf",
            "https://x/20260902-SIGNED-naamsa-2nd-Quarter-2026-Review-of-Business-Conditions.pdf"]
    got = f.newest_distinct(urls, 4)
    check([f.quarter_from_name(u) for u in got] == [(2025, 3), (2025, 4), (2026, 1), (2026, 2)],
          got)
    check(got[-1] == urls[-1], "the newest upload of a quarter is the one kept")


def _review(q, cur, prev, annual, total=100000):
    y, k = q
    return {"quarter": q, "nev": {(y, k): cur, (y - 1, k): prev},
            "totals": {(y, k): total, (y - 1, k): total}, "annual": annual}


def test_normal_window_repairs_a_repeated_misprint():
    """The Q4-2026 review prints its year-ago column (2025-Q4) with PHEV and
    HEV swapped, as the Q4-2025 review did. The four newest reviews hold all
    of 2025 and its annual column, so the misprint is undone; with the old
    two-review window it would have overwritten the repaired 2025-Q4 row."""
    y25 = {1: {"BEV": 276, "PHEV": 241, "HEV": 2970}, 2: {"BEV": 294, "PHEV": 547, "HEV": 2834},
           3: {"BEV": 232, "PHEV": 996, "HEV": 3559}, 4: {"BEV": 286, "PHEV": 1026, "HEV": 3452}}
    annual = {2025: {"BEV": 1088, "PHEV": 2810, "HEV": 12818}}
    cur = {"BEV": 500, "PHEV": 1500, "HEV": 3000}
    swapped = {"BEV": 286, "PHEV": 3452, "HEV": 1026}
    reviews = [_review((2026, k), cur, y25[k] if k < 4 else swapped, annual) for k in (1, 2, 3, 4)]
    log = []
    rows = f.build_rows([dict(r, nev=dict(r["nev"])) for r in reviews], log)
    check(rows["2025-11"][1]["PHEV"] == 1026 and rows["2025-11"][1]["HEV"] == 3452,
          rows["2025-11"])
    check(any("2025-Q4" in l and "swapped back" in l for l in log), log)
    log = []
    rows = f.build_rows([dict(r, nev=dict(r["nev"])) for r in reviews[-2:]], log)
    check(rows["2025-11"][1]["PHEV"] == 1026 and rows["2025-11"][1]["HEV"] == 3452,
          rows["2025-11"])
    check(any("no longer exceeds the 2025 annual column" in l for l in log), log)
    check(f.REPORTS_PER_RUN >= 4, f.REPORTS_PER_RUN)


def test_bootstrap_rows_sum():
    for p, (iv, v, note) in f.BOOTSTRAP_ROWS.items():
        c = f.counts_of(v)
        check(c["ICE"] > 0 and iv == "yearly" and p.endswith("-06"), (p, c))
        check("not M1" in note, note)



def test_incomplete_year_swaps_when_quarter_exceeds_annual():
    """The 12.11.2026 run parsed only Q1+Q2 2026 and the typo-bearing Q4-2025
    review (Q3-2026 was unreadable), so 2025-Q3 was missing and the
    four-quarter year check did not run. The annual-exceedance path must
    still undo the typo."""
    annual = {2025: {"BEV": 1088, "PHEV": 2810, "HEV": 12818},
              2024: {"BEV": 1257, "PHEV": 738, "HEV": 13616}}
    reviews = [
        _review((2025, 4), {"BEV": 286, "PHEV": 3452, "HEV": 1026},
                {"BEV": 184, "PHEV": 4156, "HEV": 261}, annual),
        _review((2026, 1), {"BEV": 544, "PHEV": 1277, "HEV": 2764},
                {"BEV": 276, "PHEV": 241, "HEV": 2970}, annual),
        _review((2026, 2), {"BEV": 1353, "PHEV": 3346, "HEV": 3912},
                {"BEV": 294, "PHEV": 547, "HEV": 2834}, annual),
    ]
    log = []
    rows = f.build_rows([dict(r, nev=dict(r["nev"])) for r in reviews], log)
    check(rows["2025-11"][1]["PHEV"] == 1026 and rows["2025-11"][1]["HEV"] == 3452,
          rows["2025-11"])
    check(rows["2024-11"][1]["PHEV"] == 261 and rows["2024-11"][1]["HEV"] == 4156,
          rows["2024-11"])
    check(any("2025-Q4" in l and "no longer exceeds" in l for l in log), log)
    check(any("2024-Q4" in l and "no longer exceeds" in l for l in log), log)


def test_collect_parsed_skips_unreadable_and_keeps_going():
    log = []
    def try_parse(name):
        if "garbled" in name:
            log.append(f"{name}: not parsed (section-7 sales sentence not found)")
            return None
        return {"file": name}
    got = f.collect_parsed(
        ["Q3-2026-garbled.pdf", "Q2-2026.pdf", "Q1-2026.pdf",
         "Q4-2025.pdf", "Q3-2025.pdf", "Q2-2025.pdf"],
        try_parse, n=4)
    check([r["file"] for r in got] ==
          ["Q2-2026.pdf", "Q1-2026.pdf", "Q4-2025.pdf", "Q3-2025.pdf"], got)
    check(any("Q3-2026-garbled" in l for l in log), log)
    check(len(got) == f.REPORTS_PER_RUN, len(got))


FIXTURE_Q3_26 = (Path(__file__).resolve().parent / "fixtures" / "south_africa"
                 / "20261112-Q3-2026-naamsa-review-pages-6-7.pdf")


def test_sales_sentence_hyphenated_quarter():
    # Q3-2026 wording: "2026 third-quarter aggregate industry ..."
    text = SALES.replace("2026 Second quarter", "2026 third-quarter") + TABLE_A
    rv = f.parse_review(text)
    check(rv["quarter"] == (2026, 3), rv["quarter"])
    check(rv["totals"][(2026, 3)] == 109236 + 43883, rv["totals"])


def test_q3_2026_garbled_text_layer_is_repaired():
    import importlib.util
    import shutil
    missing = [m for m, ok in (("pdftotext", shutil.which("pdftotext")),
                               ("pypdf", importlib.util.find_spec("pypdf")),
                               ("fontTools", importlib.util.find_spec("fontTools"))) if not ok]
    if missing:  # fetch-south-africa.yml installs all three and always runs this
        print("SKIP test_q3_2026_garbled_text_layer_is_repaired: missing", ", ".join(missing))
        return
    data = FIXTURE_Q3_26.read_bytes()
    try:
        f.parse_review(f.pdf_text(data))
        check(False, "raw text layer unexpectedly parsed: the fixture no longer shows the defect")
    except ValueError as e:
        check("section-7" in str(e), e)
    log, unparsed = [], []
    rv = f.parse_pdf_blob(FIXTURE_Q3_26.name, data, log, unparsed)
    check(rv is not None and not unparsed, (log, unparsed))
    if rv is None:
        return
    # Every number checked against the rendered PDF (p.6 section 7, p.7 NEV table).
    check(rv["quarter"] == (2026, 3), rv["quarter"])
    check(rv["totals"] == {(2026, 3): 126363 + 50766, (2025, 3): 111916 + 46308}, rv["totals"])
    check(rv["nev"][(2026, 3)] == {"BEV": 1314, "PHEV": 3459, "HEV": 4423}, rv["nev"])
    check(rv["nev"][(2025, 3)] == {"BEV": 232, "PHEV": 996, "HEV": 3555}, rv["nev"])
    check(rv["annual"][2025] == {"BEV": 1088, "PHEV": 2810, "HEV": 12818}, rv["annual"])
    check(sorted(rv["annual"]) == list(range(2020, 2026)), sorted(rv["annual"]))
    check(any("rebuilding" in l for l in log), log)


def test_unparsable_review_is_recorded():
    import shutil
    if not shutil.which("pdftotext"):  # tests.yml and fetch-south-africa.yml install it
        print("SKIP test_unparsable_review_is_recorded: missing pdftotext")
        return
    log, unparsed = [], []
    rv = f.parse_pdf_blob("20270218-naamsa-4th-Quarter-2026-Review.pdf", b"%PDF-1.4 broken",
                          log, unparsed)
    check(rv is None, rv)
    check(unparsed == ["20270218-naamsa-4th-Quarter-2026-Review.pdf"], unparsed)


def test_lost_quarters_only_flags_quarters_missing_from_csv():
    with tempfile.TemporaryDirectory() as d:
        old = f.CSV_PATH
        f.CSV_PATH = Path(d) / "South Africa.csv"
        try:
            f.CSV_PATH.write_text(",".join(f.CSV_COLUMNS) + "\n"
                                  + "2026-05,quarterly,Whole,naamsa.net,1,1,1,1,4,x\n")
            names = ["20260820-naamsa-2nd-Quarter-2026-Review.pdf",     # in the CSV
                     "20261112-Q3-2026-naamsa-Quarterly-Review.pdf",    # new: lost
                     "20260217-naamsa-4th-Quarter-2025-Review.pdf",     # delivered by another review
                     "20261201-naamsa-Review-signed.pdf"]               # quarter unknown
            lost = f.lost_quarters(names, {"2025-11": None})
        finally:
            f.CSV_PATH = old
    check(len(lost) == 2, lost)
    check(any("2026-Q3" in l for l in lost), lost)
    check(any("quarter unknown" in l for l in lost), lost)


def test_main_fails_loudly_on_an_unparsed_new_quarter():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "pdfs"
        src.mkdir()
        (src / "20261112-Q3-2026-naamsa-Quarterly-Review.pdf").write_bytes(b"%PDF-1.4 broken")
        (src / "20260820-naamsa-2nd-Quarter-2026-Review.pdf").write_bytes(b"x")
        old_csv, old_blob = f.CSV_PATH, f.parse_pdf_blob
        f.CSV_PATH = Path(d) / "South Africa.csv"
        good = f.parse_review(SALES + TABLE_A)

        def fake(name, data, log, unparsed=None):
            if "Q3-2026" in name:
                unparsed.append(name)
                return None
            return dict(good, file=name)
        f.parse_pdf_blob = fake
        try:
            rc = f.main(["--from-dir", str(src), "--dry-run"])
            rc_allowed = f.main(["--from-dir", str(src), "--dry-run", "--allow-unparsed"])
        finally:
            f.CSV_PATH, f.parse_pdf_blob = old_csv, old_blob
    check(rc == 1, rc)
    check(rc_allowed == 0, rc_allowed)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if fails:
        print(f"{fails} failure(s)")
        sys.exit(1)
    print("all South Africa fetcher tests passed")
