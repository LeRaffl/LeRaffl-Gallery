#!/usr/bin/env python3
"""The monthly note keeps marked sentences by section and a short data half. No network."""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_release_note as brn

checks = []


def check(name, ok):
    checks.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name)


check("uses the calendar month", brn.stand_month(__import__("datetime").date(2026, 11, 30)) == "2026-11")
check("explicit month wins", brn.stand_month(__import__("datetime").date(2026, 11, 15), "2026-09") == "2026-09")

bodies = ["Release: France Whole is now the registry series.\n\nAlso a delimiter fix.", "no marker here", "Release: "]
lines = brn.release_lines(bodies)
check("keeps a marked sentence", lines == ["France Whole is now the registry series."])

with tempfile.TemporaryDirectory() as tmp:
    data = pathlib.Path(tmp)
    (data / "Germany.csv").write_text("period,BEV\n2026-10,1\n2026-09,1\n", encoding="utf-8")
    (data / "Germany_Buses.csv").write_text("period,BEV\n2020-01,1\n", encoding="utf-8")
    (data / "Albania.csv").write_text("period,BEV\n2026-06,1\n", encoding="utf-8")
    latest = brn.latest_periods(data)
    check("variant file is not a series", set(latest) == {"Germany", "Albania"})
    check("latest period wins", latest["Germany"] == "2026-10")
    half = brn.data_half(latest)
    check("data half names the lead and the laggard", "1 series through 2026-10" in half and "Albania 2026-06" in half)

prs = [
    {"number": 10, "body": "x\n\nRelease: Added an A4 brief per country.\nRelease-section: added"},
    {"number": 9, "body": "Release: Ireland source can be read again.\nRelease-section: Data fetching"},
    {"number": 8, "body": "Release: Added an A4  brief per country.\nRelease-section: Added"},
    {"number": 7, "body": "Release: Fleet tab is now calibrated per country.\nRelease-section: Changed"},
    {"number": 6, "body": "Release: A line with no section.\nRelease-section: nonsense"},
    {"number": 5, "body": "Release-section: Added\nno Release line at all"},
    {"number": 4, "body": " Release: indented, ignored"},
]
items = brn.release_items(prs)
check("same sentence is listed once and cites both PRs",
      sum(i["text"].startswith("Added an A4") for i in items) == 1
      and [i for i in items if i["text"].startswith("Added an A4")][0]["prs"] == [8, 10])
check("section name is case-insensitive", items[0]["section"] == "Added")
check("unknown section falls back to none", [i for i in items if "no section" in i["text"]][0]["section"] == "")
check("a section line alone makes no item", len(items) == 4)

data = "1 series through 2026-10: Germany."
note = brn.render_note("2026-11", items, data, "https://example.test/prs")
check("note leads with the tag", note.startswith("## v2026-11"))
heads = [l for l in note.splitlines() if l.startswith("### ")]
check("sections come in the fixed order, unsectioned last",
      heads == ["### Added", "### Changed", "### Data", "### Other", "### Data status"])
check("bullets cite their PRs", "- Added an A4 brief per country. (#8, #10)" in note)
check("Data fetching is an alias of Data",
      [i for i in items if "Ireland" in i["text"]][0]["section"] == "Data")
check("data status and link close the note", data in note and "[All merged pull requests of the month](https://example.test/prs)" in note)
check("no collapsed title list any more", "<details>" not in note)
flat = brn.render_note("2026-11", brn.release_items([{"number": 1, "body": "Release: Plain old line."}]), data)
check("without any section the note stays one flat list", "###" in flat and flat.count("### ") == 1 and "- Plain old line. (#1)" in flat)
check("empty month says so", "No reading changes were marked" in brn.render_note("2026-11", [], "x."))
check("prs link covers the whole calendar month",
      brn.prs_link("o/r", "2026-02").endswith("merged%3A2026-02-01..2026-02-28"))
many = {f"S{i}": "2026-11" for i in range(10)}
check("data half names at most eight series", "and 2 more" in brn.data_half(many))
cff = brn.citation("v2026.11", "2026-12-01")
check("citation names the tag", "version: v2026.11" in cff and "not the moving branch" in cff)
check("citation keeps both licences", "  - MIT\n" in cff and "  - CC-BY-4.0\n" in cff)

bad = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
sys.exit(1 if bad else 0)
