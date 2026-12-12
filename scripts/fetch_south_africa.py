#!/usr/bin/env python3
"""
Fetch South Africa's quarterly new-vehicle drivetrain split from naamsa and
update data/South Africa.csv.

Usage
-----
    python scripts/fetch_south_africa.py [--backfill] [--force] [--dry-run]
                                         [--from-dir DIR] [--dump-dir DIR]
                                         [--allow-unparsed]
                                         [--github-output PATH] [--summary PATH]

* (default)    Read the newest naamsa "Quarterly Review of Business Conditions"
               PDFs (the newest REPORTS_PER_RUN) and upsert their quarters.
* --backfill   Read every review the naamsa media library lists, oldest
               first, and also write the BOOTSTRAP_ROWS (yearly 2021/2022,
               see below).
* --force      Overwrite rows with a foreign `source` and skip the
               completeness guard.
* --dry-run    Fetch, validate and print; write nothing.
* --from-dir   Read PDFs from DIR instead of the network (offline rebuild).
* --dump-dir   Save every PDF the run downloads (for --from-dir).
* --allow-unparsed
               Do not fail when a review of a quarter that is not in the CSV
               yet cannot be parsed (default: exit 1, so the run turns red).

Invoked by .github/workflows/fetch-south-africa.yml. Full method, governance
and a debugging runbook: docs/architecture/60-source-south-africa.md.

Data source and scope (read this before using the numbers)
----------------------------------------------------------
naamsa (the Automotive Business Council) publishes every quarter a
"Quarterly Review of Business Conditions" PDF. Section "New energy vehicle
[NEV] sales" carries a table

    Traditional hybrid / Plug-in hybrid / Electric / Total NEVs
    by year (2019/2020 .. last year) and for the quarter + the same quarter
    a year earlier,

and section 7 states the quarter's aggregate new passenger car sales and
aggregate commercial vehicle sales (and the year-ago figures).

The NEV table is **all new vehicles**, not passenger cars: naamsa relates it
to "total new vehicle sales" (Q2-2026 review p.6: "NEV sales comprised 5,6%
of total new vehicle sales"), and the September 2026 media release says
electrification "is also beginning to extend beyond the passenger vehicle
market, with emerging adoption across the light and medium commercial vehicle
segments". naamsa's aggregate market = Passenger cars + Light commercial
vehicles < 3,501 kg (bakkies and minibuses) + Medium CV 3,501-8,500 kg +
Heavy CV 8,501-16,500 kg + Extra-heavy CV > 16,500 kg + Buses > 8,500 kg.
Motorcycles are not part of naamsa's statistics. No passenger-only (M1) or
per-model drivetrain split is published, so the series is the **total new
vehicle market**, not EU M1, and nothing is reclassified by us.

Mapping: Electric -> BEV, Plug-in hybrid -> PHEV, Traditional hybrid -> HEV,
TOTAL = passenger + commercial aggregate sales of the quarter,
ICE = TOTAL - BEV - PHEV - HEV (one bucket: naamsa gives no petrol/diesel
split; the USA convention). Rows sit on the quarter's middle month with
time_interval = quarterly (Canada/Georgia convention).

Restatements: every review repeats the year-ago quarter, often revised. The
newest review wins; a revised row from this same source is overwritten (and
listed in the step summary).

Known source defect: the Q4-2025 review prints the Plug-in and Traditional
hybrid values of its two *quarter* columns in each other's rows (annual
columns are right). A quarter column is therefore reconciled against
"annual minus the other three quarters" when those are known; a PHEV/HEV swap
that reconciles exactly is undone (and reported), anything else aborts.

Known source defect 2: the Q3-2026 review (uploaded 2026-11-12, written by
macOS Quartz PDFContext) ships wrong /ToUnicode maps for its Identity-H
(CID) fonts, so pdftotext reads every digit and most words as other letters
("126,363" -> "vwmfbmb"). The embedded TrueType subsets still carry correct
cmap tables, so a review that does not parse is re-read once with its
ToUnicode maps rebuilt from those cmaps (repair_tounicode(); no OCR, no
guessing — a wrong glyph map cannot pass the NEV column-sum check).

A review of a quarter that is not in the CSV yet and still cannot be parsed
fails the run (exit 1) after the summary is written, so a new layout turns
the workflow red instead of leaving the quarter missing until the next
review. --allow-unparsed downgrades that to a note.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CSV_PATH = REPO / "data" / "South Africa.csv"
VARIANT = "Whole"
SOURCE = "naamsa.net"
FUELS = ["BEV", "PHEV", "HEV", "ICE"]
CSV_COLUMNS = ["period", "time_interval", "variant", "source", *FUELS, "TOTAL", "notes"]
MEDIA_API = "https://naamsa.net/wp-json/wp/v2/media"
# A normal run reads the newest four *successfully parsed* reviews of distinct
# quarters: their current and year-ago columns always hold all four quarters
# of the last full year, and from its Q1 review on also that year's annual
# column — so reconcile() checks the year on every run, and a review that
# repeats the Q4-2025 PHEV/HEV misprint cannot overwrite an already repaired
# row. An unreadable newest review (2026-11-12: the Q3-2026 PDF's text layer
# has no parseable section-7 sentence) is skipped and the window walks on to
# older reviews; it must not shrink the window to three and let the typo
# through. A quarter whose PHEV or HEV exceeds the annual column is also
# swapped back even when the year is still incomplete.
REPORTS_PER_RUN = 4
# naamsa restates individual quarters by a few units; a year "adds up" when
# every fuel is within max(5 units, 0.5 % of the annual value).
TOLERANCE_UNITS = 5
TOLERANCE_SHARE = 0.005
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
NOTE_Q = "naamsa total new-vehicle market (cars+LCV+MCV+HCV+XHCV+buses), not M1"

# Rows no machine-readable review carries, written by --backfill only.
# Every number is quoted from a naamsa publication (see the source doc §4):
#  * NEV years 2021/2022: NEV table of every review since Q1-2025
#    (2021: PHEV 51 / HEV 627 / BEV 218; 2022: 122 / 4,070 / 502).
#  * TOTAL 2022 = 529,556: Flash Report Summary December 2023, "Dec 2022 YTD".
#  * TOTAL 2021 = 464,322: sum of the four segment histories in the Flash
#    Report Standard December 2025 (304,338 + 133,078 + 7,520 + 19,386).
BOOTSTRAP_ROWS = {
    "2021-06": ("yearly", {"BEV": 218, "PHEV": 51, "HEV": 627, "TOTAL": 464322},
                "annual figure at mid-year; " + NOTE_Q),
    "2022-06": ("yearly", {"BEV": 502, "PHEV": 122, "HEV": 4070, "TOTAL": 529556},
                "annual figure at mid-year; " + NOTE_Q),
}

QWORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
ROW_LABELS = {"Plug-in hybrid": "PHEV", "Traditional hybrid": "HEV",
              "Electric": "BEV", "Total NEVs": "NEV"}


def num(s: str) -> int:
    return int(s.replace(",", "").replace(" ", ""))


def period_of(year: int, q: int) -> str:
    return f"{year}-{3 * q - 1:02d}"


# --------------------------------------------------------------------------
# Parsing one review (text from `pdftotext -layout`)
# --------------------------------------------------------------------------

SALES_RE = re.compile(
    r"(\d{4})\s+(First|Second|Third|Fourth)[\s-]+quarter\s+aggregate\s+industry\s+new\s+"
    r"passenger\s+car\s+sales\s+at\s+([\d,]+)\s+units.*?compared\s+to\s+the\s+([\d,]+)\s+new\s+"
    r"passenger\s+cars.*?Aggregate\s+industry\s+commercial\s+vehicle\s+sales\s+during\s+the\s+"
    r"\S+\s+quarter\s+of\s+\d{4},\s+at\s+([\d,]+)\s+units.*?compared\s+to\s+the\s+([\d,]+)\s+units",
    re.S | re.I)
YEARS_RE = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")


def parse_review(text: str) -> dict:
    """-> {"quarter": (y, q), "totals": {(y,q): int}, "nev": {(y,q): {...}},
           "annual": {year: {...}}}. Raises ValueError on a layout it does not know."""
    m = SALES_RE.search(text)
    if not m:
        raise ValueError("section-7 sales sentence not found")
    year, q = int(m.group(1)), QWORDS[m.group(2).lower()]
    cur, prev = (year, q), (year - 1, q)
    totals = {cur: num(m.group(3)) + num(m.group(5)),
              prev: num(m.group(4)) + num(m.group(6))}

    lines = text.splitlines()
    rows: dict[str, list[int]] = {}
    first_idx = None
    for i, line in enumerate(lines):
        s = line.strip()
        for lab, key in ROW_LABELS.items():
            if s.startswith(lab) and key not in rows:
                vals = re.findall(r"\d[\d,]*", s[len(lab):])
                if len(vals) >= 4:
                    rows[key] = [num(v) for v in vals]
                    if first_idx is None:
                        first_idx = i
    if set(rows) != set(ROW_LABELS.values()):
        raise ValueError(f"NEV table incomplete: {sorted(rows)}")
    n = {len(v) for v in rows.values()}
    if len(n) != 1:
        raise ValueError(f"NEV rows have different lengths: {n}")
    ncols = n.pop()
    # The year header: the nearest line above the table with >= 4 years.
    years: list[int] = []
    for j in range(first_idx - 1, max(first_idx - 12, -1), -1):
        ys = [int(y) for y in YEARS_RE.findall(lines[j])]
        head = ys[:ncols - 2]
        if len(head) == ncols - 2 and all(b == a + 1 for a, b in zip(head, head[1:])):
            years = head
            break
    n_annual = ncols - 2
    if len(years) < n_annual:
        raise ValueError(f"NEV year header not found ({years}, {ncols} columns)")
    years = years[:n_annual]
    for k in range(ncols):
        col = {f: rows[f][k] for f in ("BEV", "PHEV", "HEV")}
        if sum(col.values()) != rows["NEV"][k]:
            raise ValueError(f"NEV column {k}: {col} does not sum to {rows['NEV'][k]}")
    def col(k):  # noqa: E306
        return {f: rows[f][k] for f in ("BEV", "PHEV", "HEV")}
    annual = {y: col(k) for k, y in enumerate(years)}
    nev = {prev: col(ncols - 2), cur: col(ncols - 1)}
    return {"quarter": cur, "totals": totals, "nev": nev, "annual": annual}


# --------------------------------------------------------------------------
# Combining reviews
# --------------------------------------------------------------------------

def reconcile(quarters: dict, annual: dict, log: list[str]) -> None:
    """For every year with all four quarters and an annual column: if the
    quarters do not add up, try undoing a PHEV/HEV row swap in one quarter;
    a swap that makes the year add up (within the restatement tolerance) is applied (and logged). A
    remaining gap is only logged — naamsa restates annual figures by a few
    units. Mutates `quarters`."""
    F = ("BEV", "PHEV", "HEV")

    def ok(y):
        return all(abs(d) <= max(TOLERANCE_UNITS, TOLERANCE_SHARE * annual[y][f])
                   for f, d in gap(y).items())

    def gap(y):
        return {f: annual[y][f] - sum(quarters[(y, k)][f] for k in (1, 2, 3, 4)) for f in F}

    def exceeds(qval, aval):
        return qval > aval + max(TOLERANCE_UNITS, TOLERANCE_SHARE * aval)

    for y in sorted(annual):
        if not all((y, k) in quarters for k in (1, 2, 3, 4)):
            continue
        g = gap(y)
        if ok(y):
            continue
        fixed = False
        for k in (1, 2, 3, 4):
            v = quarters[(y, k)]
            swapped = {"BEV": v["BEV"], "PHEV": v["HEV"], "HEV": v["PHEV"]}
            quarters[(y, k)] = swapped
            if ok(y):
                log.append(f"{y}-Q{k}: PHEV/HEV printed in each other's rows "
                           f"({v['PHEV']}/{v['HEV']}) — swapped back, {y} now adds up "
                           f"to the annual column (residual {gap(y)})")
                fixed = True
                break
            quarters[(y, k)] = v
        if not fixed:
            log.append(f"{y}: quarters differ from the annual column by {g} — kept as published")

    # Safety net when the year is incomplete (a review in the window failed
    # to parse): a printed quarterly PHEV or HEV that exceeds its annual
    # column cannot be right. The Q4-2025 typo is exactly that (2024-Q4
    # PHEV 4,156 > annual 738; 2025-Q4 PHEV 3,452 > annual 2,810).
    for y in sorted(annual):
        for k in (1, 2, 3, 4):
            key = (y, k)
            if key not in quarters:
                continue
            v = quarters[key]
            if not any(exceeds(v[f], annual[y][f]) for f in ("PHEV", "HEV")):
                continue
            swapped = {"BEV": v["BEV"], "PHEV": v["HEV"], "HEV": v["PHEV"]}
            if any(exceeds(swapped[f], annual[y][f]) for f in ("PHEV", "HEV")):
                continue
            quarters[key] = swapped
            log.append(f"{y}-Q{k}: PHEV/HEV printed in each other's rows "
                       f"({v['PHEV']}/{v['HEV']}) — swapped back, "
                       f"quarter no longer exceeds the {y} annual column")


def build_rows(reviews: list[dict], log: list[str]) -> dict[str, dict]:
    """reviews oldest -> newest; newest value of a quarter wins."""
    nev: dict = {}
    totals: dict = {}
    annual: dict = {}
    for r in reviews:
        nev.update(r["nev"])
        totals.update(r["totals"])
        annual.update(r["annual"])
    reconcile(nev, annual, log)
    out = {}
    for key in sorted(nev):
        if key not in totals:
            log.append(f"{key[0]}-Q{key[1]}: no total market figure — skipped")
            continue
        v = dict(nev[key])
        v["TOTAL"] = totals[key]
        out[period_of(*key)] = ("quarterly", v, NOTE_Q)
    return out


def counts_of(v: dict) -> dict[str, int]:
    c = {f: v[f] for f in ("BEV", "PHEV", "HEV")}
    c["TOTAL"] = v["TOTAL"]
    c["ICE"] = v["TOTAL"] - c["BEV"] - c["PHEV"] - c["HEV"]
    if c["ICE"] < 0:
        raise ValueError(f"negative ICE: {v}")
    return c


def render_line(period: str, interval: str, v: dict, notes: str) -> str:
    c = counts_of(v)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow(
        [period, interval, VARIANT, SOURCE] + [str(c[f]) for f in FUELS + ["TOTAL"]] + [notes])
    return buf.getvalue()


# --------------------------------------------------------------------------
# CSV (line-level upserts, invariant 2)
# --------------------------------------------------------------------------

def line_key(line: str) -> tuple[str, str]:
    row = next(csv.reader([line]))
    return row[0], row[2]


def upsert_lines(path: Path, updates: dict[str, str], force: bool) -> dict[str, list[str]]:
    header = ",".join(CSV_COLUMNS)
    lines: list[str] = []
    if path.exists():
        text = path.read_text(encoding="utf-8").split("\n")
        if text[0] != header:
            raise SystemExit(f"{path}: unexpected header {text[0]!r}")
        lines = [l for l in text[1:] if l.strip()]
    stats = {"added": [], "updated": [], "unchanged": [], "skipped": []}
    index = {line_key(l): i for i, l in enumerate(lines)}
    for period, new in sorted(updates.items()):
        key = (period, VARIANT)
        if key not in index:
            lines.append(new)
            stats["added"].append(period)
            continue
        old = lines[index[key]]
        if old == new:
            stats["unchanged"].append(period)
        elif next(csv.reader([old]))[3] != SOURCE and not force:
            stats["skipped"].append(period)
        else:
            lines[index[key]] = new
            stats["updated"].append(period)
    if stats["added"] or stats["updated"]:
        lines.sort(key=line_key)
        path.write_text("\n".join([header] + lines) + "\n", encoding="utf-8")
    return stats


def completeness(rows: dict, newest: str, log: list[str], force: bool) -> None:
    """The newest quarter's total must be within 25 % of the year-ago one."""
    y, m = int(newest[:4]), newest[5:]
    prev = f"{y - 1}-{m}"
    if prev not in rows or force:
        return
    a, b = rows[newest][1]["TOTAL"], rows[prev][1]["TOTAL"]
    ratio = a / b
    if ratio < 0.75:
        raise SystemExit(f"completeness guard: {newest} total {a} is {ratio:.0%} of {prev} ({b})")
    if ratio < 0.9:
        log.append(f"warning: {newest} total is {ratio:.0%} of the year-ago quarter")


# --------------------------------------------------------------------------
# Network / files
# --------------------------------------------------------------------------

def list_reviews() -> list[str]:
    import requests
    import http_retry
    http = http_retry.mount(requests.Session())
    urls: set[str] = set()
    for term in ("Review of Business Conditions", "Quarterly Review"):
        for page in range(1, 4):
            r = http.get(MEDIA_API, params={"search": term, "per_page": 100, "page": page},
                             headers=UA, timeout=60)
            if r.status_code != 200:
                break
            items = r.json()
            for it in items:
                u = it.get("source_url", "")
                if u.lower().endswith(".pdf") and "review" in u.lower():
                    urls.add(u)
            if len(items) < 100:
                break
    # One file per upload date (naamsa re-uploads signed/_E/-1 copies).
    by_date: dict[str, str] = {}
    for u in sorted(urls):
        name = u.rsplit("/", 1)[-1]
        d = name[:8]
        if not d.isdigit():
            continue
        if d not in by_date or len(name) < len(by_date[d].rsplit("/", 1)[-1]):
            by_date[d] = u
    return [by_date[d] for d in sorted(by_date)]


NAME_Q_RE = re.compile(r"(?:Q|Quarter-)([1-4])|([1-4])(?:st|nd|rd|th)-Quarter", re.I)


def quarter_from_name(name: str) -> tuple[int, int] | None:
    """'20260820-naamsa-2nd-Quarter-2026-Review...' -> (2026, 2). The year is
    the last 4-digit year in the name after the upload date (Q4 reviews are
    uploaded in the next year)."""
    stem = name.rsplit("/", 1)[-1][9:]
    m = NAME_Q_RE.search(stem)
    years = re.findall(r"(?<!\d)(20[12]\d)(?!\d)", stem)
    if not m or not years:
        return None
    return int(years[-1]), int(m.group(1) or m.group(2))


def distinct_newest_first(urls: list[str]) -> list[str]:
    """Every distinct-quarter review, newest first. A re-upload on another
    date does not shrink the window: the newest upload of that quarter is
    the one kept. A name whose quarter cannot be read counts as its own
    quarter."""
    seen, out = set(), []
    for u in reversed(urls):
        q = quarter_from_name(u) or u
        if q in seen:
            continue
        seen.add(q)
        out.append(u)
    return out


def newest_distinct(urls: list[str], n: int) -> list[str]:
    """The newest `n` reviews of distinct quarters, oldest first."""
    return distinct_newest_first(urls)[:n][::-1]


def collect_parsed(candidates_newest_first, try_parse, n: int) -> list[dict]:
    """Walk newest-first, keep successfully parsed reviews until `n`.
    Unreadable files are skipped (try_parse returns None) so they cannot
    shrink the reconciliation window."""
    out: list[dict] = []
    for item in candidates_newest_first:
        rv = try_parse(item)
        if rv is None:
            continue
        out.append(rv)
        if len(out) == n:
            break
    return out


def already_have(period: str) -> bool:
    if not CSV_PATH.exists():
        return False
    with CSV_PATH.open(encoding="utf-8", newline="") as fh:
        return any(r["period"] == period and r["source"] == SOURCE for r in csv.DictReader(fh))


def pdf_text(data: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], check=True,
                              capture_output=True).stdout.decode("utf-8", "replace")


def _tounicode_cmap(gid_to_uni: dict[int, int]) -> bytes:
    lines = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
             "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
             "/CMapName /Repaired-UCS def", "/CMapType 2 def",
             "1 begincodespacerange", "<0000> <FFFF>", "endcodespacerange"]
    items = sorted(gid_to_uni.items())
    for i in range(0, len(items), 100):  # a bfchar block holds at most 100 entries
        chunk = items[i:i + 100]
        lines.append(f"{len(chunk)} beginbfchar")
        lines += [f"<{g:04X}> <{u:04X}>" for g, u in chunk]
        lines.append("endbfchar")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return "\n".join(lines).encode("ascii")


def repair_tounicode(data: bytes) -> tuple[bytes, int]:
    """Rebuild the /ToUnicode map of every embedded Identity-H TrueType font
    from the font's own cmap table (glyph id -> Unicode), ignoring the map the
    PDF ships. -> (repaired PDF bytes, number of fonts repaired). Fonts without
    a usable cmap are left alone. Needs pypdf + fontTools (lazy import: the
    normal path only needs poppler)."""
    from fontTools import agl
    from fontTools.ttLib import TTFont
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # naamsa xref noise

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    seen: set[int] = set()
    repaired = 0
    for page in writer.pages:
        fonts = page.get("/Resources", {}).get("/Font", {})
        for ref in fonts.values():
            font = ref.get_object()
            if id(font) in seen:
                continue
            seen.add(id(font))
            if font.get("/Subtype") != "/Type0" or font.get("/Encoding") != "/Identity-H":
                continue
            desc = font["/DescendantFonts"][0].get_object()
            if desc.get("/CIDToGIDMap", "/Identity") != "/Identity":
                continue
            ff = desc["/FontDescriptor"].get_object().get("/FontFile2")
            if ff is None:
                continue
            tt = TTFont(io.BytesIO(ff.get_object().get_data()))
            order = {g: i for i, g in enumerate(tt.getGlyphOrder())}
            gid_to_uni: dict[int, int] = {}
            if "cmap" in tt:
                for sub in tt["cmap"].tables:
                    if sub.platformID == 0 or (sub.platformID == 3 and sub.platEncID in (1, 10)):
                        for u, g in sorted(sub.cmap.items()):
                            if u >= 32 and g in order:
                                gid_to_uni.setdefault(order[g], u)
            for g, gid in order.items():  # named glyphs the cmap does not list
                if gid not in gid_to_uni and not g.startswith(("glyph", ".notdef")):
                    u = agl.toUnicode(g)
                    if len(u) == 1:
                        gid_to_uni[gid] = ord(u)
            if not gid_to_uni:
                continue
            stream = DecodedStreamObject()
            stream.set_data(_tounicode_cmap(gid_to_uni))
            font[NameObject("/ToUnicode")] = writer._add_object(stream)
            repaired += 1
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), repaired


def parse_pdf_blob(name: str, data: bytes, log: list[str],
                   unparsed: list[str] | None = None) -> dict | None:
    """Parse one review PDF. When the text layer does not parse, retry once
    with the ToUnicode maps rebuilt from the embedded fonts (the Q3-2026
    defect). On an unknown layout, log a note, append the file name to
    the unparsed list and return None."""
    def parse(blob: bytes) -> dict:
        try:
            text = pdf_text(blob)
        except subprocess.CalledProcessError as e:
            raise ValueError(f"pdftotext failed ({e.returncode})") from e
        return parse_review(text)

    try:
        rv = parse(data)
    except ValueError as first:
        rv = None
        try:
            fixed, n = repair_tounicode(data)
        except ImportError as e:
            log.append(f"{name}: not parsed ({first}); ToUnicode repair unavailable ({e})")
        except Exception as e:  # noqa: BLE001 - a broken PDF must not crash the run
            log.append(f"{name}: not parsed ({first}); ToUnicode repair failed ({e})")
        else:
            if n == 0:
                log.append(f"{name}: not parsed ({first}) — scanned or new layout")
            else:
                try:
                    rv = parse(fixed)
                except ValueError as second:
                    log.append(f"{name}: not parsed ({first}; after rebuilding {n} font "
                               f"ToUnicode map(s): {second}) — scanned or new layout")
                else:
                    log.append(f"{name}: text layer unreadable ({first}) — parsed after "
                               f"rebuilding {n} font ToUnicode map(s) from the embedded fonts")
        if rv is None:
            if unparsed is not None:
                unparsed.append(name)
            return None
    rv["file"] = name
    return rv


class SelfThrottle(Exception):
    pass


def load_reviews(args, log: list[str], unparsed: list[str]) -> list[dict]:
    if args.from_dir:
        files = sorted(Path(args.from_dir).glob("*.pdf"))
        blobs = [(p.name, p.read_bytes()) for p in files]
    else:
        import requests
        import http_retry
        http = http_retry.mount(requests.Session())
        urls = list_reviews()
        if not urls:
            raise SystemExit("naamsa media library lists no quarterly review — layout change?")
        def fetch_blob(u: str) -> tuple[str, bytes]:
            r = http.get(u, headers=UA, timeout=120)
            r.raise_for_status()
            name, data = u.rsplit("/", 1)[-1], r.content
            if args.dump_dir:
                Path(args.dump_dir).mkdir(parents=True, exist_ok=True)
                (Path(args.dump_dir) / name).write_bytes(data)
            return name, data

        if not args.backfill:
            candidates = distinct_newest_first(urls)
            newest = candidates[0]
            q = quarter_from_name(newest)
            if q and already_have(period_of(*q)) and not args.force:
                print(f"self-throttle: newest review ({newest.rsplit('/', 1)[-1]}) is "
                      f"{q[0]}-Q{q[1]}, already in the CSV — nothing to do")
                raise SelfThrottle()
            def try_parse(u: str):
                return parse_pdf_blob(*fetch_blob(u), log, unparsed)
            reviews = collect_parsed(candidates, try_parse, REPORTS_PER_RUN)
        else:
            reviews = []
            for u in urls:
                rv = parse_pdf_blob(*fetch_blob(u), log, unparsed)
                if rv is not None:
                    reviews.append(rv)
        if not reviews:
            raise SystemExit("no review could be parsed")
        return sorted(reviews, key=lambda r: r["quarter"])

    reviews = []
    for name, data in sorted(blobs):
        rv = parse_pdf_blob(name, data, log, unparsed)
        if rv is not None:
            reviews.append(rv)
    if not reviews:
        raise SystemExit("no review could be parsed")
    return sorted(reviews, key=lambda r: r["quarter"])


def lost_quarters(unparsed: list[str], rows: dict) -> list[str]:
    """Unparsed reviews whose quarter is neither in the CSV (from this source)
    nor delivered by another review of this run: data the run would silently
    lose. A file name without a readable quarter counts as lost."""
    lost = []
    for name in unparsed:
        q = quarter_from_name(name)
        if q is None:
            lost.append(f"{name} (quarter unknown)")
            continue
        p = period_of(*q)
        if p not in rows and not already_have(p):
            lost.append(f"{name} ({q[0]}-Q{q[1]} = {p})")
    return lost


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-dir")
    ap.add_argument("--dump-dir")
    ap.add_argument("--allow-unparsed", action="store_true")
    ap.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT"))
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    args = ap.parse_args(argv)

    log: list[str] = []
    unparsed: list[str] = []
    try:
        reviews = load_reviews(args, log, unparsed)
    except SelfThrottle:
        if args.github_output:
            with open(args.github_output, "a") as fh:
                fh.write("changed=false\nchanged_variants=[]\n")
        return 0
    rows = build_rows(reviews, log)
    lost = lost_quarters(unparsed, rows)
    for l in lost:
        log.append(f"new quarter not parsed: {l}"
                   + (" — ignored (--allow-unparsed)" if args.allow_unparsed else ""))
    newest = max(rows)
    completeness(rows, newest, log, args.force)
    if args.backfill:
        for p, r in BOOTSTRAP_ROWS.items():
            rows.setdefault(p, r)
    lines = {p: render_line(p, iv, v, nt) for p, (iv, v, nt) in rows.items()}

    table = ["| period | BEV | PHEV | HEV | ICE | TOTAL | BEV % |", "|---|---|---|---|---|---|---|"]
    for p in sorted(rows):
        c = counts_of(rows[p][1])
        table.append(f"| {p} | {c['BEV']} | {c['PHEV']} | {c['HEV']} | {c['ICE']} | {c['TOTAL']} "
                     f"| {100 * c['BEV'] / c['TOTAL']:.2f} |")
    print("\n".join(table))
    for l in log:
        print("NOTE:", l)

    stats = {"added": [], "updated": [], "unchanged": [], "skipped": []}
    if not args.dry_run:
        stats = upsert_lines(CSV_PATH, lines, args.force)
    print(json.dumps(stats))
    changed = bool(stats["added"] or stats["updated"])
    if args.github_output:
        with open(args.github_output, "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
            fh.write(f"changed_variants={json.dumps([VARIANT] if changed else [])}\n")
    if args.summary:
        with open(args.summary, "a") as fh:
            fh.write("## South Africa (naamsa quarterly review)\n\n")
            fh.write("Reviews read: " + ", ".join(r["file"] for r in reviews) + "\n\n")
            fh.write("\n".join(table) + "\n\n")
            for k, v in stats.items():
                if v:
                    fh.write(f"- **{k}**: {', '.join(v)}\n")
            for l in log:
                fh.write(f"- ⚠ {l}\n")
    if lost and not args.allow_unparsed:
        print("ERROR: a review of a quarter missing from the CSV could not be parsed: "
              + "; ".join(lost) + ". Fix the parser (runbook: docs/architecture/"
              "60-source-south-africa.md §6) or re-run with --allow-unparsed.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
