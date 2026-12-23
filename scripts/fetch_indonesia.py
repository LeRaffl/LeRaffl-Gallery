#!/usr/bin/env python3
"""
Fetch Indonesia vehicle wholesales data from GAIKINDO and update
data/Indonesia.csv (+ Pickups / HDV / Buses variant CSVs).

Usage
-----
    python scripts/fetch_indonesia.py [--pdf-path PATH] [--download-url URL] \
        [--csv-dir DIR] [--force]

* --pdf-path      Parse a local PDF instead of logging in (offline testing).
* --download-url  Direct portal download URL (skips file discovery, not login).
* --csv-dir       Directory holding the Indonesia*.csv files (default: data).
* --force         Re-process even if the newest period already exists.

Invoked by .github/workflows/fetch-indonesia.yml on a daily cron from the
10th of each month onward, plus manual workflow_dispatch. When a CSV changes,
the workflow commits it and triggers render-country.yml for Indonesia.

Data source
-----------
GAIKINDO (Gabungan Industri Kendaraan Bermotor Indonesia) publishes monthly
cumulative wholesales PDFs ("Wholesales Jan-Jun 2026") on its ProjectSend
portal https://files.gaikindo.or.id/ . The public file list
(list-files.php) carries titles only; downloading needs a client login:
username in INDONESIA_GAIKINDO_USER (default "LeRaffl"), password in
INDONESIA_GAIKINDO_PW (GitHub Actions secret). Login is a plain POST of
{csrf_token, do=login, username, password} to index.php — no captcha.

Each cumulative file restates all year-to-date months (revisions included),
so every run rewrites all covered months of the current year.

PDF layout
----------
The PDF is an Excel paste-up: A3 pages (~1.56 pt font, seven per-model
sheets). Early 2026 editions were three pages; from Jan-Okt 2026 the same
sheets are packed onto two pages and some columns shift right. Structure is
validated against the printed section-total rows, so any format drift fails
loudly:

    1. SEDAN TYPE SALES               → Whole (passenger cars)
    2. 4X2 TYPE SALES                 → Whole
    3. 4X4 TYPE SALES                 → Whole
    4. BUS SALES                      → Buses
    5. PICK UP/TRUCK SALES            → Pickups (GVW < 5 t) / HDV (≥ 5 t)
    6. DOUBLE CABIN SALES             → Pickups
    7. AFFORDABLE ENERGY SAVING CARS  → Whole (LCGC)

From the Jan-Nov 2026 edition the seven sheets are gone: the file is one
continuous list titled "Wholesales 2026", with 19 numbered blocks ("4 4X2 TYPE
CC <= 1.500 (G/D)" ... "19 AFFORDABLE ENERGY SAVING CARS 4X2") that run across
page breaks. parse_flat() reads that layout and maps the blocks onto the same
seven sections; everything after it is shared. The covered months are no longer
printed, so they are read from the DOMESTIC SALES TOTAL row and checked against
the portal title.

"Whole" = GAIKINDO's own PASSENGER CAR definition (sedan, 4x2, 4x4, KBM
Hemat Energi & Terjangkau) — the same scope robbieandrew.github.io used for
the pre-2026 rows in data/Indonesia.csv, so the series is continuous.
See docs/architecture/09-glossary.md § Vehicle scope per source.

Parsing strategy
----------------
pdfplumber word extraction with tight tolerances (default tolerances merge
whole rows at this font size). Per sheet: month columns come from the
JAN..DEC header row, the fuel column from the FUEL header. Values are
right-aligned and sometimes split into several tokens ("3 00" = 300), so
tokens are concatenated per column band. Rows wrap vertically (long tyre
texts); value fragments without a fuel cell are re-attached to the nearest
fuel row. FUEL is one of G/D/BEV/HEV/PHEV (EV is treated as BEV — some
rows, e.g. the Mazda 6e, print EV in the fuel column); "-" and rarities
(e.g. CNG tractor heads) go to OTHERS. Tokens with letters that overflow
from the ORIGIN cell into a month band ("South Korea") are ignored, and
parenthetical figures ('( 1)' / '(1)') are GAIKINDO's negatives (returns
or adjustments).

Validation (hard failure on any mismatch):
  * per section × month: sum of model rows == printed "<SECTION> SALES TOTAL"
  * PASSENGER CAR / COMMERCIAL VEHICLE / DOMESTIC summary rows == aggregates
  * Pickups + HDV == PICK UP/TRUCK section total
  * single-list layout only: every numbered block == its own TOTAL row

CSV layout
----------
period,time_interval,variant,source,BEV,PHEV,HEV,PETROL,DIESEL,OTHERS,TOTAL,notes
  G → PETROL, D → DIESEL, BEV/EV/HEV/PHEV → same-named columns,
  everything else → OTHERS. TOTAL = sum of the six fuel columns.
  source = "GAIKINDO", notes = portal file title.
"""
import argparse
import csv
import io
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import pdfplumber
import requests
import http_retry  # shared retry/backoff, scripts/http_retry.py
from bs4 import BeautifulSoup

PORTAL = "https://files.gaikindo.or.id/"
FILE_LIST = "my_files/index.php"      # client file list (portal root redirects here)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS", "TOTAL", "notes",
]

FUEL_COLUMN = {
    "G": "PETROL", "D": "DIESEL",
    "BEV": "BEV", "EV": "BEV",   # some model rows print EV instead of BEV
    "HEV": "HEV", "PHEV": "PHEV",
}
# Fallback right edge of the PU/TRUCK category column when the sheet
# header has no BRAND word. Wide enough for the Jan-Okt 2026 labels
# (they start around x=197) and still used only as a fallback — the
# live cutoff is pu_label_x_max(), which reads the BRAND header.
PU_LABEL_X_MAX = 240
# Tokens that make up a GVW subsection label ("PICK UP GVW < 5 Ton").
# Brand names are excluded even if they sit slightly left of the BRAND
# header (e.g. "MERCEDES" at x=245.6 vs BRAND at 250.6).
PU_LABEL_TOKEN_RE = re.compile(
    r"^(PICK|UP|UP/TRUCK|TRUCK|GVW|TON|[<>\-]|[0-9]+(?:\.[0-9]+)?)(?:\.)?$",
    re.I,
)
FUEL_KEYS = ["BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS"]

MONTH_NAMES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
               "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

# portal titles use English or Indonesian month abbreviations
TITLE_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Mei": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Agu": 8, "Sep": 9, "Oct": 10, "Okt": 10,
    "Nov": 11, "Dec": 12, "Des": 12,
}

# sheet title (text before the `JAN-XXX YYYY marker) → canonical section key.
# Order matters: the LCGC title contains "4X2", so test it first.
SECTION_PATTERNS = [
    (re.compile(r"AFFORDABLE\s*ENERGY"), "LCGC"),
    (re.compile(r"PICK\s*UP\s*/?\s*TRUCK"), "PU_TRUCK"),
    (re.compile(r"DOUBLE\s*CABIN"), "DOUBLE_CABIN"),
    (re.compile(r"SEDAN"), "SEDAN"),
    (re.compile(r"4\s*X\s*4"), "4X4"),
    (re.compile(r"4\s*X\s*2"), "4X2"),
    (re.compile(r"^BUS\b"), "BUS"),
]
ALL_SECTIONS = {"SEDAN", "4X2", "4X4", "BUS", "PU_TRUCK", "DOUBLE_CABIN", "LCGC"}

# sheet titles end with a back-ticked date marker pasted from Excel: `JAN-JUN 2026
TITLE_RE = re.compile(
    r"^(?:\d\s*\.\s*)?([A-Z0-9 /X&,()]+?)\s+`\s*JAN\s*-\s*([A-Z]{3})\s+(\d{4})\s*$"
)
SUMMARY_RE = re.compile(
    r"^(PASSENGER CAR|COMMERCIAL VEHICLE|DOMESTIC)\s+(?:VEHICLE\s+)?SALES\s+TOTAL\b"
)

# Single-list layout (from the Jan-Nov 2026 edition): one document title and
# numbered blocks instead of titled sheets.
FLAT_TITLE_RE = re.compile(r"^Wholesales\s+(\d{4})$", re.I)
FLAT_BLOCK_RE = re.compile(r"^(\d{1,2})\s+(.+)$")
FLAT_SECTIONS = [
    (re.compile(r"^AFFORDABLE\s+ENERGY"), "LCGC"),
    (re.compile(r"^(PICK\s*UP|TRUCK)\s+GVW"), "PU_TRUCK"),
    (re.compile(r"^DOUBLE\s+CABIN"), "DOUBLE_CABIN"),
    (re.compile(r"^SEDAN\s+TYPE"), "SEDAN"),
    (re.compile(r"^4\s*X\s*4\s+TYPE"), "4X4"),
    (re.compile(r"^4\s*X\s*2\s+TYPE"), "4X2"),
    (re.compile(r"^BUS\s+GVW"), "BUS"),
]

# ---------------------------------------------------------------- PDF parsing


def cluster_rows(words, tol=0.8):
    """Group words into visual rows by their top coordinate."""
    rows = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if rows and abs(w["top"] - rows[-1]["top"]) < tol:
            rows[-1]["words"].append(w)
        else:
            rows.append({"top": w["top"], "words": [w]})
    for r in rows:
        r["words"].sort(key=lambda w: w["x0"])
        r["text"] = " ".join(w["text"] for w in r["words"])
    return rows


def canon_section(title_body):
    t = title_body.upper()
    for pat, key in SECTION_PATTERNS:
        if pat.search(t):
            return key
    return None


def parse_cell(tokens):
    """Concatenate the tokens of one column band into an int; '-'/empty = 0.

    Alphabetic tokens are dropped first: on the tighter Jan-Okt 2026 layout
    the ORIGIN value (e.g. "South Korea") can overflow into the January
    band and would otherwise make a valid number unparseable. Parenthetical
    figures are GAIKINDO's notation for negatives — '( 1)' or '(1)' is -1; the
    single-list layout prints them as '-1' in one token instead.
    Split numbers ('3 00' = 300) are still reassembled after the filter.
    """
    kept = [t for t in tokens if not re.search(r"[A-Za-z]", t)]
    joined = "".join(kept).replace(".", "").replace(",", "").strip()
    if joined in ("", "-"):
        return 0
    m = re.fullmatch(r"\(\s*(\d+)\s*\)", joined)
    if m:
        return -int(m.group(1))
    if "-" not in kept and re.fullmatch(r"-\d+", joined):
        return int(joined)
    if not re.fullmatch(r"\d+", joined):
        return None
    return int(joined)


def cell_or_zero(v):
    """None (unparseable) becomes 0; a real 0 or a negative stays as-is.

    `v or 0` would also turn -1 into 0, which drops GAIKINDO's parenthetical
    adjustments and silently breaks the September checksums.
    """
    return 0 if v is None else v


def find_month_bands(rows):
    """Locate the JAN..DEC header row; return 12 (lo, hi) x-bands + header y."""
    for r in rows:
        centers = {}
        for w in r["words"]:
            if w["text"] in MONTH_NAMES and w["text"] not in centers:
                centers[w["text"]] = (w["x0"] + w["x1"]) / 2
        if len(centers) == 12:
            cx = [centers[m] for m in MONTH_NAMES]
            bands = []
            for i in range(12):
                lo = (cx[i - 1] + cx[i]) / 2 if i > 0 else cx[0] - 10
                hi = (cx[i] + cx[i + 1]) / 2 if i < 11 else cx[11] + 7
                bands.append((lo, hi))
            return bands, r["top"]
    return None, None


def find_fuel_x(rows):
    for r in rows:
        for w in r["words"]:
            if w["text"] == "FUEL":
                return (w["x0"] + w["x1"]) / 2
    return None


def month_values(row_words, bands):
    """Return 12 ints (None where a band's tokens are not numeric)."""
    per_band = [[] for _ in bands]
    for w in row_words:
        cx = (w["x0"] + w["x1"]) / 2
        for i, (lo, hi) in enumerate(bands):
            if lo <= cx < hi:
                per_band[i].append(w["text"])
                break
    return [parse_cell(toks) for toks in per_band]


class ParsedPdf:
    def __init__(self):
        # sections[key][month 1-12][fuel column] = units
        self.sections = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
        self.printed = {}        # section key -> printed monthly totals
        self.summary = {}        # PASSENGER CAR / COMMERCIAL VEHICLE / DOMESTIC
        self.pu_segments = []    # (label_text, {month: {fuel: units}}, {fuel seen}) for PU_TRUCK
        # sections[key] -> set of FUEL_KEYS that had an actual model row with that
        # classification somewhere in the section, independent of the row's value.
        # A key missing here means the PDF's fuel table never listed that category
        # for this section (as opposed to listing it with 0 units) — see upsert_csv.
        self.fuel_categories = defaultdict(set)
        self.coverage = None     # (last covered month, year)
        self.unknown_fuels = defaultdict(int)
        self.warnings = []
        self.sections_without_fuel_column = 0
        # rows that carry month data but were neither a fuel row nor a
        # re-attachable orphan — printed when their section fails validation
        self.skipped = defaultdict(list)
        self.untitled = []       # numeric rows on a page above its first sheet title
        self.layout_errors = []  # single-list layout: block-level failures for validate()


def process_region(rows, key, parsed):
    """One pasted sheet (or its continuation on the next page)."""
    bands, hdr_top = find_month_bands(rows)
    fuel_cx = find_fuel_x(rows)
    if bands is None or fuel_cx is None:
        # Say which of the two is missing, and — for the month header — which
        # month tokens the sheet actually prints. find_month_bands insists on
        # all 12; a sheet trimmed to the covered months would fail here with no
        # way to tell that apart from a wholesale layout change.
        if fuel_cx is None:
            parsed.sections_without_fuel_column += 1
        detail = []
        if bands is None:
            detail.append("month header not found")
            for r in rows:
                found = [w["text"] for w in r["words"] if w["text"] in MONTH_NAMES]
                if len(found) >= 2:
                    detail.append(f"candidate header row {r['text'][:90]!r} "
                                  f"-> {len(found)} month tokens {found}")
        if fuel_cx is None:
            detail.append("FUEL column not found")
            # find_fuel_x wants a word whose text is exactly "FUEL". Show the
            # header band's actual tokens so a renamed column is readable from
            # the log instead of guessed at.
            if hdr_top is not None:
                # Just the header block: the rows immediately above the month
                # row plus the unit line under it. A wider window drags in
                # model rows and buries the answer.
                band = [r for r in rows if hdr_top - 8 <= r["top"] <= hdr_top + 4]
                for r in band[:5]:
                    detail.append(f"header-band row {r['text'][:120]!r}")
        parsed.warnings.append(f"{key}: " + "; ".join(detail))
        return

    fuel_rows, orphans, cumulative_tops = [], [], []
    for r in rows:
        vals = month_values(r["words"], bands)
        # title + 3-line column header block. The first model row can sit
        # inside that band (GAIKINDO's Jan-Sep 2026 DOUBLE CABIN sheet: the
        # Ranger DC Wildtrak 2.0L row, 1-6 units/month, was silently dropped),
        # so a row there still counts when it carries a real fuel token and
        # month data — header lines never do.
        if r["top"] <= hdr_top:
            continue
        if r["top"] <= hdr_top + 3.5:
            has_fuel = any(abs((w["x0"] + w["x1"]) / 2 - fuel_cx) < 4
                           and w["text"] in FUEL_COLUMN for w in r["words"])
            if not (has_fuel and any(vals)):
                if any(vals):
                    parsed.skipped[key].append(
                        f"{r['text'][:110]!r} | in header block | months: {vals}")
                continue

        m = SUMMARY_RE.match(r["text"])
        if m:
            if any(vals):
                parsed.summary[m.group(1)] = [cell_or_zero(v) for v in vals]
            continue

        # tokens left of the month columns decide the row type; TOTAL rows
        # must be classified before fuel detection because the "TOTAL" label
        # of some sheets ends exactly inside the fuel column band
        left_text = " ".join(w["text"] for w in r["words"] if w["x1"] < bands[0][0])
        if re.search(r"\bCUMULATIVE\b", left_text):
            cumulative_tops.append(r["top"])
            continue
        if re.search(r"\bTOTAL\b", left_text):
            if "SALES" in left_text:
                parsed.printed[key] = [cell_or_zero(v) for v in vals]
            elif any(vals):
                parsed.skipped[key].append(f"{r['text'][:110]!r} | read as subtotal | months: {vals}")
            continue                     # subsection totals: no data, no orphan

        fuel = None
        for w in r["words"]:
            cx = (w["x0"] + w["x1"]) / 2
            if abs(cx - fuel_cx) < 4 and re.fullmatch(r"[A-Z]{1,5}", w["text"]):
                fuel = FUEL_COLUMN.get(w["text"])
                if fuel is None:
                    parsed.unknown_fuels[w["text"]] += 1
                    fuel = "OTHERS"
                break
            if abs(cx - fuel_cx) < 2.5 and w["text"] == "-":
                fuel = "OTHERS"
                break

        if fuel:
            if any(v is None for v in vals):
                parsed.warnings.append(f"{key}: unparseable cell in {r['text'][:70]!r}")
            fuel_rows.append({"top": r["top"], "fuel": fuel,
                              "vals": [cell_or_zero(v) for v in vals]})
        elif any(vals) and not any(v is None for v in vals):
            orphans.append({"top": r["top"], "vals": vals, "text": r["text"]})
        elif any(vals):
            near = [w["text"] for w in r["words"] if abs((w["x0"] + w["x1"]) / 2 - fuel_cx) < 8]
            parsed.skipped[key].append(
                f"{r['text'][:110]!r} | tokens near FUEL column: {near} | months: {vals}")

    # wrapped rows: value fragments sit on their own visual row slightly
    # above/below the fuel cell — re-attach to the nearest fuel row
    for o in orphans:
        best = min(fuel_rows, key=lambda fr: abs(fr["top"] - o["top"]), default=None)
        if best is not None and abs(best["top"] - o["top"]) <= 1.8:
            best["vals"] = [a + b for a, b in zip(best["vals"], o["vals"])]
        else:
            parsed.warnings.append(f"{key}: dropped orphan row {o['text'][:70]!r}")

    for fr in fuel_rows:
        for mi, v in enumerate(fr["vals"], 1):
            if v:
                parsed.sections[key][mi][fr["fuel"]] += v
        # Record the category as "in this table" even when every month's
        # value for this row is 0 — a model row that exists with 0 units is
        # a reported zero, not a missing column.
        parsed.fuel_categories[key].add(fr["fuel"])

    if key == "PU_TRUCK":
        segment_pu_truck(rows, fuel_rows, cumulative_tops, parsed)


def is_pu_label_token(text):
    return bool(PU_LABEL_TOKEN_RE.fullmatch(text.strip()))


def pu_label_x_max(rows, default=PU_LABEL_X_MAX):
    """Right edge of the category column, from the sheet's BRAND header.

    Layout-adaptive: the older 3-page editions put labels at x0 < 190,
    the two-page Jan-Okt 2026 edition further right (~197–229). In both
    cases the BRAND header marks the start of the brand column, so words
    with x0 < that edge belong to the category label. Falls back to
    PU_LABEL_X_MAX when the header is missing.
    """
    for r in rows:
        for w in r["words"]:
            if w["text"].upper() == "BRAND":
                return w["x0"]
    return default


def pu_segment_label(rows, lo, hi, xmax):
    """Join GVW-band tokens in (lo, hi] left of xmax, ignoring brand names."""
    words = [
        w["text"]
        for r in rows if lo < r["top"] <= hi
        for w in r["words"]
        if w["x0"] < xmax and is_pu_label_token(w["text"])
    ]
    return " ".join(words)


def segment_pu_truck(rows, fuel_rows, cumulative_tops, parsed):
    """Split the PICK UP/TRUCK sheet into GVW subsections.

    Subsections end with a CUMULATIVE row; the label ("PICK UP GVW < 5 Ton",
    "TRUCK GVW 5 - 10 Ton", ...) sits in the leftmost category column.
    The right edge of that column is read from the BRAND header so a
    return to the older 3-page layout (labels at x0 < 190) keeps working.
    """
    xmax = pu_label_x_max(rows)
    boundaries = sorted(cumulative_tops)
    for i, hi in enumerate(boundaries):
        lo = boundaries[i - 1] if i else 0
        seg_fuel = [fr for fr in fuel_rows if lo < fr["top"] <= hi]
        if not seg_fuel:
            continue
        label = pu_segment_label(rows, lo, hi, xmax)
        # If the header-derived cutoff missed the label (layout we have
        # not seen), retry with the wide fallback before giving up.
        if not re.search(r"PICK\s*UP|TRUCK|GVW", label, re.I) and xmax != PU_LABEL_X_MAX:
            label = pu_segment_label(rows, lo, hi, PU_LABEL_X_MAX)
        months = defaultdict(lambda: defaultdict(int))
        categories = set()
        for fr in seg_fuel:
            for mi, v in enumerate(fr["vals"], 1):
                if v:
                    months[mi][fr["fuel"]] += v
            categories.add(fr["fuel"])
        parsed.pu_segments.append((label, months, categories))


def flat_section(label):
    """Section key for a numbered block label of the single-list layout."""
    for pat, key in FLAT_SECTIONS:
        if pat.search(label.upper()):
            return key
    return None


def header_x(rows, hdr_top, text):
    """Left edge of a word in the column header block, or None."""
    for r in rows:
        if abs(r["top"] - hdr_top) <= 4:
            for w in r["words"]:
                if w["text"] == text:
                    return w["x0"]
    return None


def fuel_token(row_words, fuel_cx, parsed):
    """CSV fuel column for a model row, or None when the cell is empty."""
    for w in row_words:
        if abs((w["x0"] + w["x1"]) / 2 - fuel_cx) >= 4:
            continue
        if re.fullmatch(r"[A-Z]{1,5}", w["text"]):
            if w["text"] not in FUEL_COLUMN:
                parsed.unknown_fuels[w["text"]] += 1
            return FUEL_COLUMN.get(w["text"], "OTHERS")
        if w["text"] in ("-", "0"):      # spec cell left blank by GAIKINDO
            parsed.unknown_fuels[w["text"]] += 1
            return "OTHERS"
    return None


def parse_flat(pages, year, parsed):
    """Single-list layout: numbered blocks that run across page breaks.

    `pages` is one list of clustered rows per page. Fills the same fields as
    process_region(), so validate() and build_series() do not care which layout
    a file came in. Every row that carries month figures has to be a model row
    in a known block, a printed total or a cumulative row; anything else is an
    error, as is a block that misses its own TOTAL row.
    """
    err = parsed.layout_errors
    block = 0            # number of the current block
    key = label = None
    open_block = None    # (months {mi: {fuel: units}}, categories) until its TOTAL

    for page_no, rows in enumerate(pages, 1):
        bands, hdr_top = find_month_bands(rows)
        fuel_cx = find_fuel_x(rows)
        label_x = header_x(rows, hdr_top, "CATEGORY") if bands else None
        if bands is None or fuel_cx is None or label_x is None:
            err.append(f"page {page_no}: column header incomplete (months "
                       f"{bands is not None}, FUEL {fuel_cx is not None}, "
                       f"CATEGORY {label_x is not None})")
            continue
        for r in rows:
            if r["top"] <= hdr_top + 2.5:
                continue
            # the share columns right of DEC reach into its band
            words = [w for w in r["words"] if "%" not in w["text"]]
            vals = month_values(words, bands)
            left = " ".join(w["text"] for w in words if w["x1"] < bands[0][0])
            where = f"page {page_no}, y={r['top']:.0f}"

            m = SUMMARY_RE.match(left)
            if m:
                if any(vals):
                    parsed.summary[m.group(1)] = [cell_or_zero(v) for v in vals]
                continue
            if re.match(r"(CUMULATIVE|GRAND TOTAL)\b", left, re.I) \
                    or re.search(r"\bSALES\s+CUMULATIVE$", left):
                continue
            m = re.match(r"TOTAL\b\s*(.*)$", left)
            if m:
                printed = [cell_or_zero(v) for v in vals]
                if m.group(1):           # "TOTAL SEDAN TYPE": section total
                    name = m.group(1)
                    # "TOTAL PICK UP" and "TOTAL TRUCK" together are PU_TRUCK
                    sec = flat_section(name) or flat_section(f"{name} GVW")
                    if sec is None:
                        err.append(f"{where}: unknown section total {mask_figures(name)!r}")
                        continue
                    so_far = parsed.printed.get(sec, [0] * 12)
                    parsed.printed[sec] = [a + b for a, b in zip(so_far, printed)]
                elif open_block is None:
                    err.append(f"{where}: TOTAL row without an open block")
                else:
                    months, cats = open_block
                    for mi, want in enumerate(printed, 1):
                        got = sum(months[mi].values())
                        if got != want:
                            err.append(f"block {block} ({label}) {year}-{mi:02d}: "
                                       f"parsed {got} != printed {want}")
                    if key == "PU_TRUCK":
                        parsed.pu_segments.append((label, months, cats))
                    open_block = None
                continue

            m = FLAT_BLOCK_RE.match(left)
            if m and words[0]["x1"] < label_x:
                if open_block is not None:
                    err.append(f"block {block} ({label}): no TOTAL row")
                if int(m.group(1)) != block + 1:
                    err.append(f"{where}: block {m.group(1)} follows block {block}")
                block, key = int(m.group(1)), flat_section(m.group(2))
                # the label ends where its size class does; what follows on the
                # same line is the first model row
                size = re.match(r".*?\bTon\b", m.group(2))
                label = size.group(0) if size else (key or "?")
                if key is None:
                    err.append(f"{where}: unknown block {block} "
                               f"{mask_figures(m.group(2))[:60]!r}")
                open_block = (defaultdict(lambda: defaultdict(int)), set())

            if not any(vals) and not any(v is None for v in vals):
                # no units: still a listed category, unless it is no model row
                fuel = None
                if any(w["text"] in FUEL_COLUMN for w in words
                       if abs((w["x0"] + w["x1"]) / 2 - fuel_cx) < 4):
                    fuel = fuel_token(words, fuel_cx, parsed)
                if fuel is None:
                    continue
            else:
                fuel = fuel_token(words, fuel_cx, parsed)
            if open_block is None or key is None:
                err.append(f"{where}: figures outside a known block")
                continue
            if fuel is None:
                err.append(f"{where}: row with figures but no fuel, block {block} ({label})")
                continue
            if any(v is None for v in vals):
                err.append(f"{where}: unreadable month cell, block {block} ({label})")
            months, cats = open_block
            cats.add(fuel)
            parsed.fuel_categories[key].add(fuel)
            for mi, v in enumerate(vals, 1):
                if v:
                    months[mi][fuel] += v
                    parsed.sections[key][mi][fuel] += v

    if open_block is not None:
        err.append(f"block {block} ({label}): no TOTAL row")
    # The covered months are not printed. The total row ends with the last one.
    covered = [mi for mi, v in enumerate(parsed.summary.get("DOMESTIC", []), 1) if v]
    if not covered or covered != list(range(1, len(covered) + 1)):
        raise SystemExit("cannot tell the covered months: DOMESTIC SALES TOTAL has "
                         f"figures for months {covered}")
    parsed.coverage = (covered[-1], year)


def parse_pdf(pdf_bytes):
    parsed = ParsedPdf()
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        pages = [cluster_rows(page.extract_words(x_tolerance=0.7, y_tolerance=0.4))
                 for page in pdf.pages]
    return parse_pages(pages, parsed)


def parse_pages(pages, parsed):
    """Pick the layout: titled sheets (to Jan-Oct 2026) or the single list."""
    titled = any(TITLE_RE.match(r["text"]) for rows in pages for r in rows)
    flat = next((m for r in (pages[0] if pages else [])
                 if (m := FLAT_TITLE_RE.match(r["text"]))), None)
    if flat and not titled:
        parse_flat(pages, int(flat.group(1)), parsed)
        return parsed
    for page_no, rows in enumerate(pages, 1):
        regions = []
        for i, r in enumerate(rows):
            m = TITLE_RE.match(r["text"])
            if not m:
                continue
            key = canon_section(m.group(1))
            if key is None:
                parsed.warnings.append(f"unmatched sheet title: {r['text']!r}")
                continue
            cov = (MONTH_NAMES.index(m.group(2)) + 1, int(m.group(3)))
            if parsed.coverage is None:
                parsed.coverage = cov
            elif parsed.coverage != cov:
                raise SystemExit(f"inconsistent sheet coverage: {cov} vs {parsed.coverage}")
            regions.append((i, key))
        first = regions[0][0] if regions else len(rows)
        numeric = [r["text"][:90] for r in rows[:first]
                   if sum(bool(re.fullmatch(r"[\d.,]+", w["text"])) for w in r["words"]) >= 3]
        if numeric:
            parsed.untitled.append((page_no, len(numeric), numeric[:3]))
        for ri, (start, key) in enumerate(regions):
            end = regions[ri + 1][0] if ri + 1 < len(regions) else len(rows)
            process_region(rows[start:end], key, parsed)
    return parsed


TITLE_HINT_RE = re.compile(r"JAN|SEDAN|4\s*X\s*[24]|BUS|PICK|CABIN|AFFORDABLE|SALES", re.I)


def looks_like_title(text):
    """Keyword hit and at most 12 digits: a title or header, not a data row."""
    return bool(TITLE_HINT_RE.search(text)) and sum(ch.isdigit() for ch in text) <= 12


def mask_figures(text):
    """Every digit run becomes "#": the public run log may show the shape of
    a row ("Wholesales ####", "#X# TYPE SALES"), never a figure from the
    login-protected PDF, not even from a row with few digits."""
    return re.sub(r"\d+", "#", text)


def title_candidates(pdf_bytes, limit=25):
    """Row texts that look like sheet titles (no numbers-only rows), for the
    "no sheet titles found" error: shows what the title line looks like now
    without putting any of the PDF's figures into the log (digits masked)."""
    out = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=0.7, y_tolerance=0.4)
            for r in cluster_rows(words):
                text = r["text"]
                if looks_like_title(text):
                    out.append(f"p{page.page_number}: {mask_figures(text)[:140]}")
                    if len(out) >= limit:
                        return out
    return out


# ---------------------------------------------------------------- validation


def month_total(fuels):
    return sum(fuels.values())


def validate(parsed):
    """Cross-check every layer against the printed totals; exit on mismatch."""
    last_month, year = parsed.coverage
    errors = []

    # Every sheet title matched but not one carried a FUEL column: that is the
    # source dropping the fuel dimension, not the parser losing its place.
    # Verified against GAIKINDO's Jan-Jul 2026 edition — its sheets run
    # CATEGORY | BRAND | TYPE/MODEL | CC | TRANS | CO2 | ... | ORIGIN COUNTRY |
    # JAN..DEC, with no FUEL column and no BEV/PHEV/HEV token anywhere in the
    # document; the only fuel marker left is the [G/D] / [G] / [D] label on the
    # category block, which describes a whole block rather than a row. The
    # Jan-Jun edition still had the column. Nothing to parse, so say that
    # plainly instead of emitting a wall of downstream validation noise.
    if parsed.sections_without_fuel_column and not parsed.sections:
        for w in parsed.warnings:
            print(f"warning: {w}")
        raise SystemExit(
            f"GAIKINDO's Jan-{MONTH_NAMES[last_month - 1].title()} {year} wholesales sheets "
            f"have no FUEL column ({parsed.sections_without_fuel_column} section(s) affected), "
            f"so this edition carries no BEV/PHEV/HEV/petrol/diesel split and there is "
            f"nothing to parse. Most likely a bad edition rather than a format change: the "
            f"production, export and import files published alongside it still carry the "
            f"column, and GAIKINDO does re-publish revisions. Wait for a corrected wholesales "
            f"file, or re-run with --download-url pointing at one."
        )

    errors.extend(parsed.layout_errors)
    missing = ALL_SECTIONS - set(parsed.sections)
    if missing:
        errors.append(f"sections missing from PDF: {sorted(missing)}")
    for key in sorted(ALL_SECTIONS & set(parsed.sections)):
        printed = parsed.printed.get(key)
        if printed is None:
            errors.append(f"{key}: printed section-total row not found")
            continue
        for mi in range(1, last_month + 1):
            got = month_total(parsed.sections[key][mi])
            if got != printed[mi - 1]:
                errors.append(f"{key} {year}-{mi:02d}: parsed {got} != printed {printed[mi - 1]}")

    aggregates = {
        "PASSENGER CAR": ("SEDAN", "4X2", "4X4", "LCGC"),
        "COMMERCIAL VEHICLE": ("BUS", "PU_TRUCK", "DOUBLE_CABIN"),
    }
    for name, keys in aggregates.items():
        printed = parsed.summary.get(name)
        if printed is None:
            errors.append(f"summary row {name!r} not found")
            continue
        for mi in range(1, last_month + 1):
            got = sum(month_total(parsed.sections[k][mi]) for k in keys)
            if got != printed[mi - 1]:
                errors.append(f"{name} {year}-{mi:02d}: parsed {got} != printed {printed[mi - 1]}")

    if "DOMESTIC" in parsed.summary:
        for mi in range(1, last_month + 1):
            pc = parsed.summary.get("PASSENGER CAR", [0] * 12)[mi - 1]
            cv = parsed.summary.get("COMMERCIAL VEHICLE", [0] * 12)[mi - 1]
            dom = parsed.summary["DOMESTIC"][mi - 1]
            if pc + cv != dom:
                errors.append(f"DOMESTIC {year}-{mi:02d}: PC {pc} + CV {cv} != {dom}")
    else:
        errors.append("summary row 'DOMESTIC' not found")

    # Pickups/HDV segments must add up to the whole PU_TRUCK section
    pu = [seg for seg in parsed.pu_segments if re.search(r"PICK\s*UP", seg[0])]
    if not pu:
        errors.append("no PICK UP subsection found in PU_TRUCK sheet")
    for mi in range(1, last_month + 1):
        seg_sum = sum(month_total(m[mi]) for _, m, _ in parsed.pu_segments)
        sec = month_total(parsed.sections["PU_TRUCK"][mi])
        if seg_sum != sec:
            errors.append(f"PU_TRUCK segments {year}-{mi:02d}: {seg_sum} != section {sec}")

    # Print the parser's own warnings *before* the validation verdict. They used
    # to come after, so a failing run swallowed them — and they are exactly what
    # explains the failure: "unmatched sheet title" names the heading GAIKINDO
    # actually printed when a section goes missing.
    for w in parsed.warnings:
        print(f"warning: {w}")
    for tok, n in parsed.unknown_fuels.items():
        print(f"warning: unknown fuel type {tok!r} in {n} row(s) -> OTHERS")
    # A section that misses its printed total by a few units has lost a row
    # somewhere the warnings above don't reach. Name the candidates.
    failed = {e.split()[0] for e in errors}
    for key in sorted(failed & set(parsed.skipped)):
        for row in parsed.skipped[key]:
            print(f"warning: {key}: skipped row with month data {row}")
    if errors:
        for page_no, n, sample in parsed.untitled:
            print(f"warning: page {page_no}: {n} numeric row(s) above the first sheet "
                  f"title, assigned to no section, e.g. {sample}")

    if errors:
        for e in errors:
            print(f"VALIDATION: {e}", file=sys.stderr)
        raise SystemExit(f"PDF validation failed with {len(errors)} error(s)")


# ---------------------------------------------------------------- aggregation


def build_series(parsed):
    """Map sections to the four output series; returns
    {csv_suffix: (variant, {month: {fuel: units}}, {fuel categories present})}."""
    last_month, _ = parsed.coverage

    def merge(sources):
        out = defaultdict(lambda: defaultdict(int))
        for months in sources:
            for mi, fuels in months.items():
                if mi > last_month:
                    continue
                for f, v in fuels.items():
                    out[mi][f] += v
        return out

    pickups = [(m, cats) for label, m, cats in parsed.pu_segments
               if re.search(r"PICK\s*UP", label)]
    trucks = [(m, cats) for label, m, cats in parsed.pu_segments
              if not re.search(r"PICK\s*UP", label)]

    def cats_union(*sets):
        out = set()
        for s in sets:
            out |= s
        return out

    whole_cats = cats_union(*(parsed.fuel_categories[k]
                              for k in ("SEDAN", "4X2", "4X4", "LCGC")))
    pickup_cats = cats_union(parsed.fuel_categories["DOUBLE_CABIN"],
                              *(cats for _, cats in pickups))
    hdv_cats = cats_union(*(cats for _, cats in trucks))
    bus_cats = set(parsed.fuel_categories["BUS"])

    return {
        "": ("Whole", merge([parsed.sections[k] for k in ("SEDAN", "4X2", "4X4", "LCGC")]),
             whole_cats),
        "_Pickups": ("Pickups",
                     merge([m for m, _ in pickups] + [parsed.sections["DOUBLE_CABIN"]]),
                     pickup_cats),
        "_HDV": ("HDV", merge([m for m, _ in trucks]), hdv_cats),
        "_Buses": ("Buses", merge([parsed.sections["BUS"]]), bus_cats),
    }


# ---------------------------------------------------------------- CSV upsert


def upsert_csv(csv_path, variant, months, categories, year, source, note, force):
    """Rewrite the covered periods; returns list of (period, action) changes.

    `categories` is the set of FUEL_KEYS that this PDF's fuel table actually
    listed for this variant (OTHERS is always treated as present — it is our
    own catch-all bucket, not a GAIKINDO taxonomy entry the PDF can omit). A
    FUEL_KEY missing from `categories` means the PDF never carried that
    category for any model row, so a cell for it is written empty rather than
    0 — 0 would silently be indistinguishable from a genuine reported zero.
    """
    rows = []
    if csv_path.exists():
        with open(csv_path, newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != CSV_COLUMNS:
                raise SystemExit(f"{csv_path}: unexpected columns {reader.fieldnames}")
            rows = list(reader)

    present = categories | {"OTHERS"}
    existing = {r["period"]: r for r in rows}
    changes = []
    for mi in sorted(months):
        period = f"{year}-{mi:02d}"
        fuels = months[mi]
        new = {
            "period": period, "time_interval": "monthly", "variant": variant,
            "source": "GAIKINDO", "notes": note,
        }
        for f in FUEL_KEYS:
            new[f] = str(fuels.get(f, 0)) if f in present else ""
        new["TOTAL"] = str(sum(fuels.get(f, 0) for f in FUEL_KEYS))
        old = existing.get(period)
        if old is None:
            rows.append(new)
            changes.append((period, "added"))
        elif any(_num(old[f]) != _num(new[f]) for f in FUEL_KEYS + ["TOTAL"]) \
                or old["source"] != new["source"]:
            rows[rows.index(old)] = new
            changes.append((period, "updated"))
        elif force:
            rows[rows.index(old)] = new
            changes.append((period, "rewritten"))

    if changes:
        rows.sort(key=lambda r: r["period"])
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return changes


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------ portal access


def portal_login(sess):
    user = os.environ.get("INDONESIA_GAIKINDO_USER", "LeRaffl")
    pw = os.environ.get("INDONESIA_GAIKINDO_PW")
    if not pw:
        raise SystemExit("INDONESIA_GAIKINDO_PW is not set")
    r = sess.get(PORTAL, timeout=30)
    r.raise_for_status()
    m = re.search(r'name="csrf_token" value="([0-9a-f]+)"', r.text)
    if not m:
        raise SystemExit("login page: csrf_token not found (layout changed?)")
    r = sess.post(PORTAL + "index.php", timeout=30, data={
        "csrf_token": m.group(1), "do": "login",
        "username": user, "password": pw,
    })
    r.raise_for_status()
    check = sess.get(PORTAL, timeout=30)   # root redirects to my_files/ when authed
    if 'name="password"' in check.text and "csrf_token" in check.text:
        raise SystemExit("portal login failed (still seeing the login form)")
    print(f"logged in to {PORTAL} as {user}")


def title_coverage(text):
    """(year, last month, title) from a file-list row, or None.

    During the year the files are called "Wholesales Jan-Nov 2026"; the full
    year has been published as plain "Wholesales 2025" since 2019. Plain titles
    before 2026 are ignored: those years come from another source.
    """
    m = re.search(r"Wholesales\s+Jan\s*[-–]\s*([A-Za-z]{3})\s+(\d{4})", text)
    if m:
        month = TITLE_MONTHS.get(m.group(1))
        return (int(m.group(2)), month, f"Wholesales Jan-{m.group(1)} {m.group(2)}") \
            if month else None
    m = re.search(r"Wholesales\s+(\d{4})\b", text)
    if m and int(m.group(1)) >= 2026:
        return int(m.group(1)), 12, f"Wholesales {m.group(1)}"
    return None


def discover_wholesales(sess):
    """Find the newest wholesales file (see title_coverage); returns
    (title, url, year, month).

    The client list (my_files/index.php) is date-sorted newest-first and
    paginated; download links are process.php?do=download&id=N. Try the
    server-side search first, then walk the first plain pages.
    """
    candidates = []
    attempts = [{"search": "wholesales"}] + [{"page": p} for p in (1, 2, 3, 4, 5)]
    for params in attempts:
        r = sess.get(PORTAL + FILE_LIST, params=params, timeout=30)
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for tr in soup.find_all("tr"):
            found = title_coverage(tr.get_text(" ", strip=True))
            if not found:
                continue
            link = next((a["href"] for a in tr.find_all("a", href=True)
                         if "do=download" in a["href"]), None)
            if link:
                year, month, title = found
                url = requests.compat.urljoin(PORTAL, link)
                candidates.append(((year, month), title, url))
        if candidates:
            print(f"file list via {FILE_LIST} {params}: "
                  f"{len(candidates)} wholesales candidate(s)")
            break
    if not candidates:
        raise SystemExit(f"no 'Wholesales Jan-XXX YYYY' file found via {FILE_LIST} "
                         "(searched + first 5 pages)")
    candidates.sort()
    (year, month), title, url = candidates[-1]
    return title, url, year, month


def download_pdf(sess, url):
    r = sess.get(url, timeout=120)
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise SystemExit(f"download from {url} is not a PDF "
                         f"(content-type {r.headers.get('content-type')})")
    print(f"downloaded {len(r.content) / 1024:.0f} KB")
    return r.content


# ----------------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--pdf-path")
    ap.add_argument("--download-url")
    ap.add_argument("--csv-dir", default="data")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    csv_dir = Path(args.csv_dir)
    announced = None                      # (month, year) the portal title promises

    if args.pdf_path:
        pdf_bytes = Path(args.pdf_path).read_bytes()
    else:
        sess = http_retry.mount(requests.Session())
        sess.headers.update(HTTP_HEADERS)
        portal_login(sess)
        if args.download_url:
            url = args.download_url
        else:
            title, url, year, month = discover_wholesales(sess)
            print(f"newest portal file: {title}")
            latest = f"{year}-{month:02d}"
            announced = (month, year)
            indonesia = csv_dir / "Indonesia.csv"
            if not args.force and indonesia.exists():
                with open(indonesia, newline="") as f:
                    if any(r["period"] == latest and r["source"] == "GAIKINDO"
                           for r in csv.DictReader(f)):
                        print(f"{latest} already ingested; nothing to do")
                        return 0
        pdf_bytes = download_pdf(sess, url)

    parsed = parse_pdf(pdf_bytes)
    if parsed.coverage is None:
        for line in title_candidates(pdf_bytes):
            print(f"  title candidate: {line!r}")
        raise SystemExit("no sheet titles found in PDF (format changed?)")
    last_month, year = parsed.coverage
    print(f"parsed PDF: months 1..{last_month} of {year}")
    if announced and announced != parsed.coverage:
        raise SystemExit(f"portal title announces months 1..{announced[0]} of {announced[1]}, "
                         f"the PDF covers 1..{last_month} of {year}")
    validate(parsed)
    note = f"Wholesales Jan-{MONTH_NAMES[last_month - 1].title()} {year}"

    changed_any = False
    for suffix, (variant, months, categories) in build_series(parsed).items():
        path = csv_dir / f"Indonesia{suffix}.csv"
        changes = upsert_csv(path, variant, months, categories, year, "GAIKINDO", note,
                              args.force)
        if changes:
            changed_any = True
            summary = ", ".join(f"{p} {a}" for p, a in changes)
            print(f"{path}: {summary}")
        else:
            print(f"{path}: unchanged")
    if not changed_any:
        print("all CSVs already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
