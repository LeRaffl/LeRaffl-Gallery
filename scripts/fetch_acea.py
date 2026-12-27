#!/usr/bin/env python3
"""
Fetch ACEA monthly car-registrations PDF and upsert per-country rows into
the data/<Country>.csv files we maintain.

Usage
-----
    python scripts/fetch_acea.py [--year YEAR] [--month MONTH] \
        [--pdf-url URL_OR_PATH] [--data-dir data] [--force] \
        [--github-output PATH]

* --year / --month   Target month (default: previous calendar month).
* --pdf-url          Direct URL/path to a Press_release_car_registrations PDF.
                     If omitted, the canonical ACEA URL for the target month is
                     constructed and tried.
* --data-dir         Folder containing data/<Country>.csv (default: ./data).
* --force            Skip the "already up-to-date" short-circuit; the per-row
                     write rules still apply.
* --github-output    Optional path; when set, the list of countries whose CSV
                     was actually modified is written there as
                     `changed_countries=<json-array>` (used by fetch-acea.yml).

Invoked by .github/workflows/fetch-acea.yml on a daily cron from the 16th of
each month onward (ACEA typically publishes the previous month's PDF around
the 22nd–25th). The script self-throttles by reading the latest period from
every always-list CSV; the cheapest path is "all CSVs already at target, no
HTTP". When something changes, the workflow commits the modified CSVs in one
commit and then a sequential matrix job renders each affected country.

What a download can return
--------------------------
acea.auto has no single answer for "this release isn't out yet". From a
GitHub runner the same unpublished URL came back, on different days, as:
  * HTTP 404;
  * HTTP 403 with no x-deny-reason (2026-09-16..19 and 09-21, for the
    August release; there was no change on our side before it downloaded
    fine on 09-23);
  * HTTP 200 with an HTML page instead of the PDF (2026-08-23..25, 08-29,
    09-20, 09-22, 10-16..18). Before the %PDF- check in load_pdf_bytes,
    pdfplumber failed on that page with "No /Root object! - Is this really
    a PDF?". That was issue #244: never a broken release. The August 2026
    PDF parses cleanly and matches the CSVs to the unit.
    fetch_acea_cv.py ran into the same page and checks for it the same way.
Every one of those 14 failed runs asked for a release that wasn't there
yet (or, for July 2026, at all). The August release downloaded on the
first run after it came out. So:
* the PDF → parse and write.
* any "not there" answer (404, 403, a 200 that isn't a PDF, another HTTP
  error, a timeout) → clean no-op while the release is not overdue, i.e.
  before day RELEASE_OVERDUE_DAY of the following month (ACEA publishes
  about the 20th–25th). From that day on, the same answer fails the run and
  shows what ACEA returned: by then a 403 or an HTML page is more likely a
  block than a late release.
* 403 with x-deny-reason=host_not_allowed → hard fail at once (an IP
  allowlist block, which never means "not published").
* a %PDF- file pdfplumber can't open → hard fail (a really broken release).
While it waits for the target, a scheduled run also checks the month before
it, because the cron stops at month end (from the 16th to publication
there are always such days). If no always-list CSV has an ACEA row for it, that
release never landed (it came out after the window closed, it was never
readable, or ACEA published none). The run then fails and names the month,
so it gets dispatched by hand. ACEA published no July 2026 release (it went
straight to Jan–Aug), but UNRAE, its Italian member, has the July tables in
a joint July/August PDF: dispatch year=2026 month=7 with that PDF as
pdf_url. The parser picks the July pages and reads the Italian number
format (_target_first, _english_numbers). Before that file was found, the
July rows were derived from year-to-date differences (#249); ACEA revises
earlier months, so six of them were off.

Data source
-----------
ACEA (European Automobile Manufacturers' Association) publishes monthly press
releases at https://www.acea.auto/files/Press_release_car_registrations_<Month>_<Year>.pdf
(e.g. Press_release_car_registrations_March_2026.pdf). The link is stable;
only Month and Year change.

The PDF has 6 pages. Page 3 carries the MONTHLY by-market-and-power-source
table; page 4 the YEAR-TO-DATE table. We always parse the MONTHLY table
because:
  * the monthly table includes one columns block for the target month (e.g.
    March 2026) **and** one for the prior-year same month (March 2025), giving
    us the prior-year correction the maintainer wants — no YTD parsing needed.
  * YTD totals are derived; the source month-by-month columns are authoritative.

Column order in the monthly table — stable across releases:
    BATTERY ELECTRIC | PLUG-IN HYBRID | HYBRID ELECTRIC¹ | OTHERS² | PETROL | DIESEL | TOTAL
Note this differs from our CSV order (BEV, PHEV, HEV, PETROL, DIESEL, OTHERS,
TOTAL — OTHERS sits between DIESEL and TOTAL). The parser reads pairs in the
PDF order and writes by fuel name, so CSV column order is independent.

Parsing approach
----------------
Through March 2026, ACEA's PDF generator emitted explicit table cell rules
and pdfplumber.extract_tables() returned a clean country-by-fuel grid. From
April 2026 ACEA switched to Microsoft Word's PDF export, which lays the
same data down without those cell rules — extract_tables() returns nothing
on the country pages. extract_text() however still yields one tidy line
per country, so we parse that text directly: split on whitespace, drop
percentage tokens (anything with a ".") and stand-alone signs, then read
off 14 integers as 7 (current_year, prior_year) pairs.

Cell formatting quirks
----------------------
* Both year columns of a fuel section can read "0 0" with the YoY % omitted
  (Bulgaria OTHERS, Estonia OTHERS, Cyprus OTHERS, …). The 14-int contract
  still holds — the next fuel's values just follow without an intervening %.
* Some countries report a dash glyph (U+A7F7 "ꟷ", or a regular em/en-dash)
  instead of "0" — Latvia HEV, Romania PHEV historically. Treated as 0 by
  the parser, per the maintainer's instruction. Romania's plug-ins are not
  zero but counted among the hybrids: split_plugins() takes them out with
  APIA's count (scripts/fetch_romania.py).
* pdfplumber's text extraction can occasionally split a count across
  whitespace (e.g. "184" → "18 4"). That would land 15 integers on the line
  instead of 14; the parser returns None for that country and main() logs
  it as a missing country so the maintainer notices.

Per-country write rules
-----------------------
The maintainer enumerated two lists:

* "Always" list — always overwrite the current-month row, source := "ACEA":
    Bulgaria, Croatia, Cyprus, Czechia,
    Hungary, Iceland, Malta, Romania, Slovakia, Slovenia
  (Romania: "ACEA / APIA" with APIA's plug-in count; its provisional APIA row,
  written two weeks earlier, is replaced. docs/architecture/68-source-romania.md)

* "Conditional" list — only touch a row if the existing source is exactly
  "ACEA" (case-insensitive, after stripping whitespace), or no row exists:
    Luxembourg, Norway, Poland, Lithuania, Latvia, Belgium, Greece, Estonia. A row a national fetcher marks as
    provisional (PROVISIONAL_NATIONAL_SOURCES — Lithuania's
    "Regitra (provisional)") counts as replaceable too.
  (Norway is OFV-primary since 2026-10 — scripts/fetch_norway.py; ACEA only
  fills a month OFV's fetcher has not written. Estonia is Transpordiamet-
  primary since 2026-10 — scripts/fetch_estonia.py, the register's own
  monthly workbook from 2021-01; ACEA only fills a month that workbook has
  not delivered yet, and is replaced by it on the next run.)

Denmark, Finland, France, Netherlands, Spain, Sweden and Switzerland appear
on ACEA's PDF but are intentionally out of scope here — the maintainer pulls those
from national databases/registries that also carry variants ACEA doesn't expose
(Private / Industry / Used / HDV / Vans / Buses).
Finland is parsed all the same (HEV_MERGE_COUNTRIES): StatFin has no
full-hybrid code, so ACEA's HEV share of HEV + petrol splits the StatFin
row's petrol for a month the Traficom register snapshot does not cover yet
(scripts/fetch_finland_register.py, apply_acea; an estimate, flagged in
notes). Never over register counts; the row stays StatFin's otherwise.
Denmark likewise (HEV_MERGE_COUNTRIES): Statbank BIL53 has no code for
non-plug-in hybrids, so ACEA's HEV:petrol:diesel shares split the Statbank
row's petrol + diesel (scripts/denmark_hev.py, apply_acea), only for months
from denmark_hev.HEV_FILL_FROM and only once the 2014-2017 rows carry a
petrol/diesel split (denmark_hev.ready). TOTAL/BEV/PHEV/OTHERS stay Statbank's.

Poland is a special case: it is PZPM-primary (scripts/fetch_poland.py, the
CEP-based upstream behind ACEA's Poland numbers, additionally carrying
Vans/HDV/Buses), but PZPM curates its section by hand and sometimes ships a
month only as a PDF (no .xlsx table). So Poland is on the CONDITIONAL list here
as a *fallback*: ACEA fills a Poland month only when the row is missing or
already ACEA-sourced, and never overwrites a PZPM row (ACEA Poland == PZPM
OSOBOWE, verified to the unit, so the Whole series stays comparable).
Spain comes from DGT matriculaciones microdata (scripts/fetch_spain.py),
which is registry-direct, publishes weeks before ACEA, and carries
Rental/NonRental/Used/Vans/HDV/Buses/2-Wheelers; ACEA must not write Spain
at all so the two definitions never mix in one series (see
docs/architecture/28-source-spain.md §4). France comes from the SDES
motorisations série (scripts/fetch_france.py) — the registry-statistics branch
of the same SIV behind the ACEA/PFA number — carrying the full énergie split
incl. a real HEV column back to 2011, and (later) the VP/VUL/PL/TCP variants;
ACEA must not write France so the ACEA and SDES definitions never mix (see
docs/architecture/36-source-france.md). Switzerland comes from ASTRA's IVZ
register extracts (scripts/fetch_switzerland.py), calibrated to reproduce
ACEA's Swiss figure and out about three weeks earlier; ACEA is its cross-check
(fetch_switzerland.py --acea-check), not a writer (see
docs/architecture/46-source-switzerland.md). Greece comes from SEAA, the
importers' association whose register-based statistics ACEA itself relays
(scripts/fetch_greece.py, exact BEV/PHEV/TOTAL, same numbers as ACEA in
almost every month and corrects ACEA's 2022-12 and 2023-07 rows); Greece is
on the CONDITIONAL list so ACEA fills a whole month only until SEAA has
published it. On a SEAA row ACEA replaces only the derived HEV/PETROL/DIESEL
with its counts (SEAA publishes them as shares only) — scripts/acea_split.py,
source becomes "SEAA / ACEA" (see docs/architecture/53-source-greece.md §3).
Sweden additionally has a
non-standard CSV schema (FLEXFUEL column).

For the prior-year correction (e.g. the March 2025 column of a March 2026
file) the rule from the maintainer is identical to the conditional rule
**for both lists**: overwrite only if the existing row's source is exactly
"ACEA"; if the source field is empty (some old rows have no source) or
non-ACEA, leave the row alone — the maintainer wants those flagged for
manual data-quality review rather than blindly overwritten.

Other countries on the PDF (Austria, Germany, Ireland, Italy, Portugal,
United Kingdom, EU/EFTA aggregates) are also intentionally skipped — those
are handled by separate per-country workflows that aren't built yet.

EU-level figures (reference/acea_eu_shares.csv, reference/acea_eu_monthly.csv)
------------------------------------------------------------------------------
One exception to "no aggregates": the EUROPEAN UNION row of the
YEAR-TO-DATE table is written to reference/acea_eu_shares.csv (units of
every powertrain, shares, period Jan–<target month>, source URL, embargo
and retrieval date, PDF sha256, parser used). From those rows the EU month
is derived into reference/acea_eu_monthly.csv: January = YTD(January),
month m = YTD(m) − YTD(m−1), so a revision ACEA makes to earlier months
lands in month m. With no year-to-date row for m−1 (summer break), m is
its MONTHLY table and m−1 = YTD(m) − YTD(m−2) − m. The EU brief's HEV row
in "Who gained, who lost" sums 24 of those months; nothing in data/ is
derived from them and no country CSV is touched. Same units = byte-for-byte
no-op. `--eu-only` writes just these files (the backfill from the public
releases, see reference/SOURCES.md). The latest-period short-circuit does
not skip a run while acea_eu_shares.csv lags the target month.
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import pdfplumber
import requests
from pdfplumber.utils.exceptions import PdfminerException

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acea_split  # noqa: E402
import fetch_romania  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
EU_REFERENCE = REPO_ROOT / "reference" / "acea_eu_shares.csv"
EU_REFERENCE_FIELDS = [
    "period_from", "period_to", "scope", "BEV_share", "PHEV_share", "HEV_share",
    "BEV_units", "PHEV_units", "HEV_units", "TOTAL_units", "hev_definition",
    "release", "published", "source_url", "retrieved", "pdf_sha256",
    "OTHERS_units", "PETROL_units", "DIESEL_units", "parsed_with",
]
# One row per calendar month, derived from the year-to-date rows above:
# month m = YTD(m) − YTD(m−1), January = YTD(January). See reference/SOURCES.md.
EU_MONTHLY = REPO_ROOT / "reference" / "acea_eu_monthly.csv"
EU_FUELS = ("BEV", "PHEV", "HEV", "OTHERS", "PETROL", "DIESEL", "TOTAL")
EU_MONTHLY_FIELDS = (["period", "scope"] + [f"{f}_units" for f in EU_FUELS]
                     + ["method", "source_url", "minus_source_url",
                        "table_HEV_units", "table_TOTAL_units"])

# --- Constants ------------------------------------------------------------

ALWAYS_COUNTRIES = [
    "Bulgaria", "Croatia", "Cyprus", "Czechia",
    "Hungary", "Iceland",
    "Malta", "Romania", "Slovakia", "Slovenia",
]
CONDITIONAL_COUNTRIES = [
    "Luxembourg", "Norway",  # Norway: OFV-primary (fetch_norway.py), ACEA = fallback
    # Lithuania is Regitra-primary (scripts/fetch_lithuania.py: the register's
    # own monthly fuel table, plus Used). Regitra's table has one hybrid
    # number, so ACEA's counted PHEV/HEV split is what fetch_lithuania.py
    # splits it with: ACEA may fill a missing month and replace a
    # "Regitra (provisional)" row (see PROVISIONAL_NATIONAL_SOURCES), and the
    # next Regitra run takes the split from that row. It never overwrites a
    # final Regitra row. See docs/architecture/55-source-lithuania.md.
    "Lithuania",
    # Latvia is CSDD-primary (scripts/fetch_latvia.py: the register's own
    # first-registration records, about ten days before ACEA, plus Private /
    # Industry / Used and monthly Vans/HDV/Buses). CSDD is the source of
    # ACEA's Latvian figure — the two agree to the car — so ACEA only fills a
    # month CSDD has not published yet; the next CSDD run replaces that row.
    # See docs/architecture/58-source-latvia.md.
    "Latvia",
    # Belgium is DIV-primary (scripts/fetch_belgium.py: the FPS Mobility's
    # monthly registration CSVs, on the 2nd of the next month — about three
    # weeks before ACEA — plus Private / Industry and monthly Vans/HDV/Buses).
    # DIV is the source of ACEA's Belgian figure (DIV runs ~0.4 % above it), so
    # ACEA only fills a month DIV has not published yet; the next DIV run
    # replaces that row. See docs/architecture/59-source-belgium.md.
    "Belgium",
    # Poland is PZPM-primary (scripts/fetch_poland.py, CEP-based, carries the
    # BEV/PHEV/HEV/Petrol/Diesel split and the Vans/HDV/Buses variants). But PZPM
    # curates its eRegistrations section by hand and sometimes publishes a month
    # only as a PDF infographic (no machine-readable .xlsx table). ACEA is the
    # fallback for exactly those gaps: the conditional rule means ACEA fills a
    # Poland month only if the row is missing or already ACEA-sourced, and NEVER
    # overwrites a PZPM row. ACEA Poland == PZPM OSOBOWE (verified to the unit),
    # so the two sources share one comparable Whole series.
    "Poland",
    # Greece is SEAA-primary (scripts/fetch_greece.py): SEAA publishes the
    # month around mid-month, usually before ACEA. ACEA fills a Greece month
    # only while no SEAA row exists; on a SEAA row it replaces only the
    # derived HEV/PETROL/DIESEL with its counts (update_country → merge_split,
    # docs/architecture/53-source-greece.md §3).
    "Greece",
    # Estonia is Transpordiamet-primary (scripts/fetch_estonia.py): the traffic
    # register's monthly "Infoleht" workbook, counted BEV/PHEV/HEV split from
    # the EU hybrid type, posted in the first days of the next month — about
    # three weeks before ACEA. ACEA fills an Estonia month only while no
    # Transpordiamet row exists (a late workbook); fetch_estonia.py replaces
    # that row and keeps ACEA's figure in its notes as the cross-check. See
    # docs/architecture/57-source-estonia.md.
    "Estonia",
]
# Intentionally NOT in scope: Denmark, Finland, France, Netherlands,
# Spain, Sweden, Switzerland. The maintainer pulls those from national databases/registries
# that also carry variants ACEA doesn't expose (Private / Industry / Used / HDV /
# Vans / Buses), so the national pipeline is the preferred source and ACEA
# would only muddy the water.
# Poland: PZPM-primary (scripts/fetch_poland.py) but on the CONDITIONAL list
# above as a fallback for PDF-only months — ACEA never overwrites a PZPM row.
# France: SDES motorisations série (scripts/fetch_france.py) — the registry-
# statistics branch of the same SIV behind ACEA/PFA; full énergie split incl. a
# real HEV column back to 2011 (see docs/architecture/36-source-france.md).
# Spain: DGT matriculaciones microdata (scripts/fetch_spain.py) — registry-
# direct, canonical, published weeks before ACEA. Removed from ACEA entirely
# so an ACEA-sourced (ANFAC-defined) row can never land in the DGT series;
# see docs/architecture/28-source-spain.md §4.
# Switzerland: ASTRA IVZ register extracts (scripts/fetch_switzerland.py) —
# reproduces ACEA's Swiss figure ~3 weeks earlier, with Vans/HDV/Buses/Used/
# 2-Wheelers; ACEA is only its cross-check (--acea-check). See
# docs/architecture/46-source-switzerland.md.
# Sweden additionally has a non-standard schema (FLEXFUEL column) that ACEA
# can't fill. Each is handled by its own workflow.
ALL_COUNTRIES = ALWAYS_COUNTRIES + CONDITIONAL_COUNTRIES
# Countries whose rows ACEA never writes but whose national row lacks a
# full-hybrid split: ACEA's HEV share is applied by the country's own
# module. Finland: StatFin keeps TOTAL/BEV/PHEV/diesel/others;
# scripts/fetch_finland_register.py (acea_merge) decides, and never
# overwrites Traficom-register counts (docs/architecture/12-source-finland.md).
# Denmark: Statbank keeps TOTAL/BEV/PHEV/others; scripts/denmark_hev.py
# (acea_merge) splits petrol + diesel by ACEA's shares, forward-only
# (docs/architecture/11-source-denmark.md).
HEV_MERGE_COUNTRIES = ["Finland", "Denmark"]

ENGLISH_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

ACEA_URL_TEMPLATE = (
    "https://www.acea.auto/files/"
    "Press_release_car_registrations_{month_name}_{year}.pdf"
)

ACEA_HOMEPAGE = "https://www.acea.auto/"

# From this day of the month after the target, a release that still can't
# be read fails the run instead of waiting (see "What a download can return"
# in the module docstring). ACEA publishes around the 20th–25th.
RELEASE_OVERDUE_DAY = 28

# ACEA's edge (Cloudflare-style WAF) 403s requests that don't look like a
# real browser. A bare UA/Accept/Referer set used to work but stopped working
# from GitHub Actions runners — they now need the modern Chrome client-hints
# and Sec-Fetch-* headers, plus a session that carries cookies set by a prior
# GET to the homepage. Without the warmup, the PDF request 403s with no
# x-deny-reason header (vs. host_not_allowed for an IP allowlist hit).
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "application/pdf;q=0.95,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Encoding": "gzip, deflate, br",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": ACEA_HOMEPAGE,
    "Sec-Ch-Ua": (
        '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"'
    ),
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"macOS"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

# Standard CSV column order (matches the existing Belgium/France/… files).
STANDARD_CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS",
    "TOTAL", "notes",
]

# Source string for rows we write/overwrite.
ACEA_SOURCE = "ACEA"

# Dash glyphs the PDF uses in place of "0".
DASH_GLYPHS = ("ꟷ", "–", "—", "−")

# Column order in the MONTHLY country-by-fuel grid (PDF layout, left to
# right). We read 7 (current-year, prior-year) integer pairs per data line
# in this order — the keys here are our internal CSV column names.
PDF_FUEL_ORDER = ("BEV", "PHEV", "HEV", "OTHERS", "PETROL", "DIESEL", "TOTAL")

# Header tokens (normalised — whitespace stripped, footnotes "1"/"2" trimmed,
# upper-cased) and the CSV fuel key they correspond to. Only used by the
# legacy extract_tables() fallback parser.
HEADER_TO_FUEL = {
    "BATTERYELECTRIC": "BEV",
    "PLUG-INHYBRID": "PHEV",
    "HYBRIDELECTRIC": "HEV",
    "OTHERS": "OTHERS",
    "PETROL": "PETROL",
    "DIESEL": "DIESEL",
    "TOTAL": "TOTAL",
}

# --- Date helpers ---------------------------------------------------------

def previous_month(today: date) -> tuple[int, int]:
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


def prev_year_period(period: str) -> str:
    y, m = period.split("-")
    return f"{int(y) - 1}-{m}"


def prev_month_period(period: str) -> str:
    y, m = previous_month(date(int(period[:4]), int(period[5:7]), 1))
    return f"{y}-{m:02d}"


# --- CSV helpers ---------------------------------------------------------

def detect_line_ending(path: Path) -> str:
    """Returns '\\r\\n' if the file is CRLF (matches Belgium et al.), else '\\n'."""
    if not path.exists():
        return "\r\n"  # match the convention used by the existing ACEA CSVs
    with open(path, "rb") as f:
        head = f.read(4096)
    return "\r\n" if b"\r\n" in head else "\n"


def load_csv(path: Path) -> tuple[list[str], list[dict]]:
    """Returns (fieldnames, rows). New file → default schema + empty rows."""
    if not path.exists():
        return list(STANDARD_CSV_COLUMNS), []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = list(reader.fieldnames or STANDARD_CSV_COLUMNS)
    return fields, rows


def write_csv(path: Path, fields: list[str], rows: list[dict],
              original_order: list[str] | None = None) -> None:
    """Write `rows` keyed by `period`. If `original_order` is given (list of
    periods from the file as it was on disk), rows are emitted in that order
    and any *new* periods are sorted and appended at the end. This keeps the
    diff minimal when the historical file isn't strictly period-sorted — the
    Belgium/France/… files have a few prior-year correction rows inserted
    out of order, and we don't want to noisily resort them on every run.
    """
    line_ending = detect_line_ending(path)
    by_period = {r["period"]: r for r in rows}
    if original_order:
        ordered: list[dict] = []
        seen: set[str] = set()
        for p in original_order:
            if p in by_period and p not in seen:
                ordered.append(by_period[p])
                seen.add(p)
        # New periods: append in sorted order at the end.
        new_periods = sorted(set(by_period.keys()) - seen)
        for p in new_periods:
            ordered.append(by_period[p])
    else:
        ordered = [by_period[p] for p in sorted(by_period.keys())]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator=line_ending)
        writer.writeheader()
        for r in ordered:
            writer.writerow({k: r.get(k, "") for k in fields})


# Source strings a national fetcher writes for a month it could only partly
# measure and wants ACEA to fill in: fetch_acea treats such a row like an
# ACEA row (replaceable), and the national fetcher upgrades it afterwards.
PROVISIONAL_NATIONAL_SOURCES = {"Regitra (provisional)", fetch_romania.SOURCE, fetch_romania.MERGED}


def is_acea_source(src: str | None) -> bool:
    """True iff the existing row's source column is exactly "ACEA" (case-insensitive)."""
    return (src or "").strip().upper() == "ACEA"


def latest_period_across(data_dir: Path, countries: list[str]) -> str | None:
    """Returns the maximum period of an ACEA-sourced row in any of the given
    country CSVs. Rows from another source don't count: Czechia's register
    fetcher (scripts/fetch_czechia.py) writes a month weeks before ACEA
    publishes it, and that row must not make this run believe ACEA's release
    was already processed (it would skip every always-list country)."""
    best: str | None = None
    for name in countries:
        path = data_dir / f"{name}.csv"
        _, rows = load_csv(path)
        for r in rows:
            p = r.get("period") or ""
            if not is_acea_source(r.get("source")):
                continue
            if p and (best is None or p > best):
                best = p
    return best


def has_acea_month(data_dir: Path, countries: list[str], period: str) -> bool:
    """True if any of the given country CSVs has an ACEA-sourced row for
    `period`, i.e. that month's release was processed."""
    for name in countries:
        _, rows = load_csv(data_dir / f"{name}.csv")
        if any(r.get("period") == period and is_acea_source(r.get("source"))
               for r in rows):
            return True
    return False


# --- PDF download ---------------------------------------------------------

class PDFAccessDenied(RuntimeError):
    """403 from ACEA. With x-deny-reason=host_not_allowed (`allowlist`) it
    is an IP allowlist block. Without it, it is either the WAF or ACEA's
    answer for a release that isn't out yet; main() can't tell those apart
    and waits until the release is overdue."""

    def __init__(self, message: str, allowlist: bool = False):
        super().__init__(message)
        self.allowlist = allowlist


class NotAPDF(FileNotFoundError):
    """HTTP 200, but the body is not a PDF: what acea.auto serves on some
    days for a release that isn't published yet. A FileNotFoundError, so a
    caller that only handles "not there" treats it that way; callers that
    want to tell the two apart (fetch_switzerland.py --acea-check) can."""


def load_pdf_bytes(url_or_path: str) -> bytes:
    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        print(f"Downloading: {url_or_path}")
        session = requests.Session()
        session.headers.update(HTTP_HEADERS)
        # Warm up the session: a GET to the homepage lets ACEA's edge set the
        # session cookies its WAF expects on subsequent /files/*.pdf requests.
        # Failures here are non-fatal — surface only the PDF response status.
        try:
            session.get(ACEA_HOMEPAGE, timeout=30)
        except requests.RequestException as e:
            print(f"  homepage warmup request failed: {e}")
        resp = session.get(url_or_path, timeout=60)
        if resp.status_code == 404:
            # Truly not yet published. ACEA usually publishes the previous
            # month's PDF between the 22nd and 25th of the following month,
            # so 404s during the early cron days are expected.
            print("  HTTP 404 — PDF not published yet.")
            raise FileNotFoundError(url_or_path)
        if resp.status_code == 403:
            # Two known variants from ACEA's edge:
            #   * `x-deny-reason: host_not_allowed` — IP allowlist hit.
            #   * no x-deny-reason header — a Cloudflare-style WAF/bot block,
            #     or (seen 2026-09-16..21) just a release that isn't out yet.
            # main() fails at once on the first and waits on the second
            # until the release is overdue.
            deny = resp.headers.get("x-deny-reason", "n/a")
            raise PDFAccessDenied(
                f"HTTP 403 from {url_or_path} (x-deny-reason={deny}). If "
                f"ACEA is blocking this runner, download the PDF from a "
                f"browser and re-run with --pdf-url path/to/file.pdf.",
                allowlist=(deny == "host_not_allowed"),
            )
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF-"):
            # See "What a download can return" in the module docstring: an
            # unpublished release sometimes comes back as an HTML page with
            # HTTP 200 instead of a 404. The content-type and snippet are
            # logged so a new kind of page can be recognised.
            snippet = resp.content[:200].decode("utf-8", errors="replace")
            raise NotAPDF(
                f"{url_or_path} returned HTTP 200 but no PDF "
                f"(content-type={resp.headers.get('content-type', 'n/a')!r}, "
                f"{len(resp.content)} bytes, body-snippet={snippet!r})"
            )
        return resp.content
    path = url_or_path.replace("file://", "")
    with open(path, "rb") as f:
        return f.read()


# --- PDF parsing ---------------------------------------------------------

_INT_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})*$")


# "+43,8" / "-1.000,0" against ACEA's own "+43.8" / "-1,000.0". The percentage
# columns tell the two formats apart on every page: a share always has exactly
# one decimal, a thousands group always three digits.
_PCT_COMMA_RE = re.compile(r"[+-]\d[\d.]*,\d(?!\d)")
_PCT_POINT_RE = re.compile(r"[+-]\d[\d,]*\.\d(?!\d)")
_NUMBER_RE = re.compile(r"(?<![\w.,])[+-]?\d[\d.,]*")


def _english_numbers(text: str) -> str:
    """Page text with ACEA's number format ("1,234" and "+5.6").

    UNRAE republishes ACEA's tables with Italian numbers ("1.234", "+5,6").
    That is the only place we know ACEA's July 2026 tables from, and the parsers
    below would drop every count of 1,000 or more as a percentage. A page is
    converted only when all its percentages use the comma; anything else is
    returned unchanged."""
    if not _PCT_COMMA_RE.search(text) or _PCT_POINT_RE.search(text):
        return text
    swap = str.maketrans(".,", ",.")
    return _NUMBER_RE.sub(lambda m: m.group(0).translate(swap), text)


def _page_month(text: str) -> str | None:
    """"July 2026" from a MONTHLY page's "July July % change" and
    "2026 2025 26/25" header lines."""
    mm = re.search(r"\b([A-Z][a-z]+)\s+[A-Z][a-z]+\s+% change\b", text)
    ym = re.search(r"\b(\d{4})\s+\d{4}\s+\d{2}/\d{2}\b", text)
    return f"{mm.group(1)} {ym.group(1)}" if mm and ym else None


def _page_ytd_label(text: str) -> str | None:
    """"Jan-Jul" from a YEAR TO DATE page's header."""
    m = re.search(r"\b(Jan(?:uary)?\s*-\s*[A-Z][a-z]+)\b", text)
    return re.sub(r"\s+", "", m.group(1)) if m else None


def _target_first(pages: list[str], month: str | None) -> list[str]:
    """`pages` with those of `month` ("July 2026") first. UNRAE's file holds
    two releases (August, then July), and the parsers take the first page
    that fits; an ACEA release has one month, so its order stays."""
    if not month:
        return pages
    name = month.split()[0]
    ytd = (f"Jan-{name[:3]}", f"January-{name}")
    return sorted(pages, key=lambda t: _page_month(t) != month
                  and _page_ytd_label(t) not in ytd)


def _parse_country_pairs(rest: str) -> list[tuple[int, int]] | None:
    """Read 7 (current_year, prior_year) integer pairs from one data line
    (everything after the country name).

    Each fuel section reads "<curr> <prev> <±pct>" left to right, except
    when both <curr> and <prev> are 0 — then the percentage token is
    omitted ("0 0" with the next fuel's value immediately following).
    We tokenise on whitespace, drop tokens containing "." (percentages),
    drop stand-alone +/- signs, and require exactly 14 integers.

    Dash glyphs ("ꟷ", "–", "—", "−") substitute for "0" in some country
    rows (Latvia HEV, Romania PHEV historically) and are treated as 0.
    """
    ints: list[int] = []
    for t in rest.split():
        if t in DASH_GLYPHS:
            ints.append(0)
            continue
        if "." in t or t in ("+", "-"):
            continue  # percentage value or stand-alone sign
        if _INT_RE.match(t):
            ints.append(int(t.replace(",", "")))
    if len(ints) != 14:
        return None
    return [(ints[i * 2], ints[i * 2 + 1]) for i in range(7)]


def _dump_pdf_diagnostics(pdf) -> None:
    """Print what pdfplumber sees for every page/table candidate. Called on
    parser failure so we can iterate on layout changes (e.g. April 2026
    switched from the old PDF generator to Microsoft Word, which renders
    table cell boundaries differently)."""
    print("DIAGNOSTIC: tables pdfplumber found")
    for pi, page in enumerate(pdf.pages):
        tables = page.extract_tables() or []
        print(f"  page {pi}: {len(tables)} table(s)")
        for ti, cand in enumerate(tables):
            rows = len(cand) if cand else 0
            cols = len(cand[0]) if cand and cand[0] else 0
            print(f"    table {ti}: rows={rows}, cols={cols}")
            for ri, row in enumerate(cand[:3] if cand else []):
                preview = " | ".join((c or "").replace("\n", "\\n")[:40] for c in row)
                print(f"      row[{ri}]: {preview}")

    # Word-generated PDFs frequently have data that extract_tables misses
    # because the cell boundaries aren't explicit rules. Dump per-page text
    # and try alternate extract_tables strategies so we can see country
    # names and pick the strategy that actually returns a country-by-fuel
    # grid.
    print("DIAGNOSTIC: per-page extract_text() (first 1500 chars)")
    for pi, page in enumerate(pdf.pages):
        text = (page.extract_text() or "")
        print(f"  --- page {pi}: {len(text)} chars ---")
        for line in text[:1500].split("\n"):
            print(f"    {line}")

    print("DIAGNOSTIC: alternate extract_tables strategies (table counts only)")
    strategies = {
        "text/text": {"vertical_strategy": "text", "horizontal_strategy": "text"},
        "text/lines": {"vertical_strategy": "text", "horizontal_strategy": "lines"},
        "lines/text": {"vertical_strategy": "lines", "horizontal_strategy": "text"},
    }
    for sname, settings in strategies.items():
        print(f"  -- strategy={sname}")
        for pi, page in enumerate(pdf.pages):
            try:
                tables = page.extract_tables(table_settings=settings) or []
            except Exception as e:
                print(f"    page {pi}: error: {e}")
                continue
            if not tables:
                continue
            for ti, cand in enumerate(tables):
                rows = len(cand) if cand else 0
                cols = len(cand[0]) if cand and cand[0] else 0
                header_preview = ""
                if cand and cand[0]:
                    header_preview = " | ".join(
                        (c or "").replace("\n", "\\n")[:25] for c in cand[0][:8]
                    )
                print(f"    page {pi} table {ti}: rows={rows}, cols={cols} | {header_preview}")


def _normalise_header(s: str | None) -> str:
    """Strip whitespace and trailing footnote digits; upper-case."""
    if not s:
        return ""
    return re.sub(r"\s+", "", s).rstrip("123").upper()


def _parse_cell(s: str) -> tuple[int, int] | None:
    """Parse a fuel-section cell into (current_year, prior_year) integers,
    or None if the cell doesn't yield at least two integers.

    Cell content forms observed in the legacy (pre-April 2026) PDF layout:
        '113 105 +7.6'   → (113, 105)        normal section
        '0 0'            → (0, 0)            both zero, YoY omitted
        'ꟷ ꟷ'           → (0, 0)            dash glyph means 0
        '5 0'            → (5, 0)            prior-year zero, YoY omitted
        '153 1 15,200.0' → (153, 1)          large YoY split across spaces

    Returning None (rather than raising) lets _parse_via_tables skip the
    country gracefully so the dispatcher can fall back to diagnostics
    instead of crashing on a single bad cell.
    """
    ints: list[int] = []
    for t in s.split():
        if t in DASH_GLYPHS:
            ints.append(0)
            continue
        if "." in t or t in ("+", "-"):
            continue
        if _INT_RE.match(t):
            ints.append(int(t.replace(",", "")))
    if len(ints) < 2:
        return None
    return ints[0], ints[1]


def _parse_via_text(pdf, wanted: set[str], month: str | None = None) -> tuple[dict[str, dict[str, tuple[int, int]]], str | None]:
    """Text-layer parser for April 2026+ Word-generated PDFs.

    extract_tables() returns nothing on these files because the cell
    boundaries aren't explicit rules. Instead each country renders as a
    single line carrying 14 integers (7 fuel sections × {current, prior});
    we tokenise via extract_text() and read off pairs in PDF column order.
    """
    texts = [_english_numbers(p.extract_text() or "") for p in pdf.pages]
    for text in _target_first(texts, month):
        if "BY MARKET AND POWER SOURCE" not in text:
            continue
        if "YEAR TO DATE" in text or "MONTHLY" not in text:
            continue  # YTD page — same country list but cumulative

        period_label = _page_month(text)

        countries: dict[str, dict[str, tuple[int, int]]] = {}
        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            for country in wanted:
                # `country + " "` so "Slovenia 100…" doesn't match
                # "Slovakia " (or vice versa).
                if not line.startswith(country + " "):
                    continue
                pairs = _parse_country_pairs(line[len(country):])
                if pairs is not None:
                    countries[country] = dict(zip(PDF_FUEL_ORDER, pairs))
                break

        if countries:
            return countries, period_label

    return {}, None


def _parse_via_tables(pdf, wanted: set[str]) -> tuple[dict[str, dict[str, tuple[int, int]]], str | None]:
    """Legacy parser: read the country grid via extract_tables().

    Kept as a fallback for the pre-April-2026 PDF generator that emitted
    explicit table cell rules. On those files extract_tables() returns a
    country-by-fuel grid with country names newline-joined in column 0 and
    fuel values newline-joined in each fuel column.
    """
    for page in pdf.pages:
        for cand in (page.extract_tables() or []):
            if not cand or len(cand) < 3:
                continue
            header_norm = [_normalise_header(c) for c in cand[0]]
            if "BATTERYELECTRIC" not in header_norm or "TOTAL" not in header_norm:
                continue
            # MONTHLY vs YTD lives in the sub-header row.
            sub = " ".join((cand[1][i] or "") for i in range(len(cand[1])))
            sub_compact = re.sub(r"\s+", " ", sub)
            if "Jan-" in sub_compact or "Jan -" in sub_compact:
                continue  # YTD
            m = re.search(r"([A-Z][a-z]+)\D+(\d{4})", sub_compact)
            period_label = f"{m.group(1)} {m.group(2)}" if m else None

            fuel_col: dict[str, int] = {}
            for ci, cell in enumerate(cand[0]):
                key = HEADER_TO_FUEL.get(_normalise_header(cell))
                if key and key not in fuel_col:
                    fuel_col[key] = ci
            if set(HEADER_TO_FUEL.values()) - set(fuel_col.keys()):
                continue  # header malformed, try next candidate

            countries: dict[str, dict[str, tuple[int, int]]] = {}
            for row in cand[1:]:
                names = [n.strip() for n in (row[0] or "").split("\n") if n.strip()]
                if not names or all(
                    n.upper() in {"EUROPEAN UNION", "EFTA", "EU + EFTA + UK"}
                    for n in names
                ):
                    continue
                fuel_lines = {
                    fuel: (row[ci] or "").split("\n")
                    for fuel, ci in fuel_col.items()
                }
                for i, country in enumerate(names):
                    if country not in wanted:
                        continue
                    parsed: dict[str, tuple[int, int]] = {}
                    incomplete = False
                    for fuel in HEADER_TO_FUEL.values():
                        lines = fuel_lines[fuel]
                        cell = _parse_cell(lines[i]) if i < len(lines) else None
                        if cell is None:
                            incomplete = True
                            break
                        parsed[fuel] = cell
                    if not incomplete:
                        countries[country] = parsed

            if countries:
                return countries, period_label

    return {}, None


def parse_monthly_table(pdf_path: str, countries: list[str] | None = None,
                        month: str | None = None,
                        ) -> tuple[dict[str, dict[str, tuple[int, int]]], str | None]:
    """Returns ({country: {fuel: (curr, prev)}}, period_label).

    Tries the text-layer parser first (works on April 2026+ Word PDFs and
    is generator-agnostic). If that yields no countries — most likely
    because pdfplumber's extract_text() laid the page out unexpectedly —
    falls back to the legacy extract_tables() parser (works on pre-April
    PDFs with explicit cell rules). Only when both paths come up empty
    do we dump diagnostics and raise.

    `countries` defaults to the countries this fetcher writes; a caller that
    only reads the release (fetch_switzerland.py --acea-check) names its own.
    `month` ("July 2026") picks the page in a file that holds several releases;
    the caller still checks the returned label.
    """
    wanted = set(countries or ALL_COUNTRIES)
    with pdfplumber.open(pdf_path) as pdf:
        countries, period_label = _parse_via_text(pdf, wanted, month)
        if countries:
            return countries, period_label

        print("text-layer parser found no countries; falling back to "
              "extract_tables()")
        countries, period_label = _parse_via_tables(pdf, wanted)
        if countries:
            return countries, period_label

        _dump_pdf_diagnostics(pdf)
        raise RuntimeError("Could not locate the MONTHLY country grid in the PDF")


# --- EU year-to-date row (reference/acea_eu_shares.csv) --------------------

def _eu_units(line: str) -> dict[str, int] | None:
    """Current-year units from one "EUROPEAN UNION …" table line."""
    line = line.strip()
    if not line.startswith("EUROPEAN UNION "):
        return None
    pairs = _parse_country_pairs(line[len("EUROPEAN UNION"):])
    if pairs is None:
        return None
    return {f: cur for f, (cur, _prev) in zip(PDF_FUEL_ORDER, pairs)}


def _eu_from_pages(pages: list[str], out: dict, method: str,
                   month: str | None = None) -> None:
    for text in _target_first(pages, month):
        if "BY MARKET AND POWER SOURCE" not in text:
            continue
        text = _english_numbers(text)
        kind = ("ytd" if re.search(r"YEAR[- ]TO[- ]DATE", text)
                else "month" if "MONTHLY" in text else None)
        if kind is None or out.get(kind):
            continue
        # The monthly row is only a cross-check: another month's is no use.
        # A year-to-date row keeps its label, which update_eu_files() checks.
        if kind == "month" and month and _page_month(text) not in (None, month):
            continue
        label = _page_ytd_label(text) if kind == "ytd" else None
        for line in text.split("\n"):
            units = _eu_units(line)
            if units is not None:
                out[kind] = units
                out[f"{kind}_label"] = label
                out[f"{kind}_method"] = method
                break


def parse_eu_rows(pdf_path: str, month: str | None = None) -> dict:
    """The EUROPEAN UNION rows of a release: {"ytd": {fuel: units}, "month":
    {fuel: units}, "ytd_label": "Jan-Sep", "<kind>_method": how it was read}.
    A kind that could not be read is missing, never guessed. `month` as in
    parse_monthly_table().

    pdfplumber's text layer first. Some releases (March 2026) draw the
    year-to-date table as rotated glyphs that pdfplumber reads one character
    per line; poppler's `pdftotext -layout`, when installed, reads those."""
    out: dict = {}
    with pdfplumber.open(pdf_path) as pdf:
        _eu_from_pages([p.extract_text() or "" for p in pdf.pages], out, "pdfplumber text",
                       month)
    if not (out.get("ytd") and out.get("month")):
        import shutil
        import subprocess
        if shutil.which("pdftotext"):
            res = subprocess.run(["pdftotext", "-layout", pdf_path, "-"],
                                 capture_output=True, text=True, check=False)
            if res.returncode == 0:
                _eu_from_pages(res.stdout.split("\f"), out, "pdftotext -layout", month)
    return out


def parse_eu_ytd(pdf_path: str) -> tuple[dict[str, int], str | None] | None:
    """(EU year-to-date units, "Jan-Sep") or None."""
    eu = parse_eu_rows(pdf_path)
    return (eu["ytd"], eu.get("ytd_label")) if eu.get("ytd") else None


def release_date(pdf_path: str) -> str:
    """The embargo date on page 1 ("6.00 CEST (4.00 GMT), 22 October 2026")
    as YYYY-MM-DD, or "" when it is not there."""
    with pdfplumber.open(pdf_path) as pdf:
        text = (pdf.pages[0].extract_text() or "") if pdf.pages else ""
    m = re.search(r"GMT\),?\s+(\d{1,2})\s+([A-Z][a-z]+)\s+(\d{4})", text)
    if not m or m.group(2) not in ENGLISH_MONTHS:
        return ""
    return f"{m.group(3)}-{ENGLISH_MONTHS.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"


def eu_reference_row(units: dict[str, int], period: str, source_url: str,
                     pdf_sha256: str, today: date, published: str = "",
                     parsed_with: str = "") -> dict | None:
    """A reference row for the year to `period` (YYYY-MM), or None when the
    parts do not add up to ACEA's TOTAL (more than 0.5 % apart)."""
    total = units.get("TOTAL") or 0
    parts = sum(units.get(k, 0) for k in ("BEV", "PHEV", "HEV", "OTHERS", "PETROL", "DIESEL"))
    if total <= 0 or abs(parts - total) > 0.005 * total:
        return None
    year, month = period.split("-")
    return {
        "period_from": f"{year}-01", "period_to": period, "scope": "EU",
        "BEV_share": f"{100 * units['BEV'] / total:.1f}",
        "PHEV_share": f"{100 * units['PHEV'] / total:.1f}",
        "HEV_share": f"{100 * units['HEV'] / total:.1f}",
        "BEV_units": str(units["BEV"]), "PHEV_units": str(units["PHEV"]),
        "HEV_units": str(units["HEV"]), "TOTAL_units": str(total),
        "hev_definition": "full and mild hybrids",
        "release": (f"ACEA press release: New car registrations, "
                    f"{ENGLISH_MONTHS[int(month) - 1]} {year} (year-to-date table)"),
        "published": published,
        "source_url": source_url, "retrieved": today.isoformat(), "pdf_sha256": pdf_sha256,
        "OTHERS_units": str(units["OTHERS"]), "PETROL_units": str(units["PETROL"]),
        "DIESEL_units": str(units["DIESEL"]), "parsed_with": parsed_with,
    }


def update_eu_reference(path: Path, row: dict) -> bool:
    """Add or replace the row for (scope, period_to). Returns True when the
    file changed. Same units → no write, so the retrieval date of the first
    read stays and a re-run leaves the bytes alone."""
    rows: list[dict] = []
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    key = (row["scope"], row["period_to"])
    unit_cols = ("BEV_units", "PHEV_units", "HEV_units", "TOTAL_units")
    for i, r in enumerate(rows):
        if (r.get("scope"), r.get("period_to")) == key:
            if all(r.get(c) == row[c] for c in unit_cols):
                return False
            # ACEA revised the year-to-date figure: keep what we know of the
            # release, take the new numbers.
            row = {**row, "published": r.get("published") or row["published"]}
            rows[i] = row
            break
    else:
        rows.append(row)
    rows.sort(key=lambda r: (r.get("scope") or "", r.get("period_to") or ""))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=EU_REFERENCE_FIELDS, lineterminator="\n",
                           extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in EU_REFERENCE_FIELDS})
    return True


def _read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _ytd_units(rows: list[dict], period: str) -> tuple[dict[str, int], str] | None:
    for r in rows:
        if r.get("scope") == "EU" and r.get("period_to") == period:
            try:
                return {f: int(r[f"{f}_units"]) for f in EU_FUELS}, r.get("source_url") or ""
            except (KeyError, TypeError, ValueError):
                return None
    return None


def _prev_period(period: str, k: int = 1) -> str:
    y, m = map(int, period.split("-"))
    idx = y * 12 + (m - 1) - k
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def eu_month_rows(ytd_rows: list[dict], period: str,
                  table: dict[str, int] | None = None) -> list[dict]:
    """Monthly EU rows that the year-to-date row for `period` completes.

    January: its own year-to-date. Other months: YTD(m) − YTD(m−1), so a
    revision ACEA makes to earlier months of the year lands in month m.
    When there is no YTD(m−1) row (ACEA's summer break: July 2026, until
    UNRAE's copy was read), month m is its own monthly table and m−1 is
    YTD(m) − YTD(m−2) − month m. Nothing else is filled: no row rather
    than a guess. `table` (the release's MONTHLY row) is kept beside the
    derived figure as a cross-check."""
    cur = _ytd_units(ytd_rows, period)
    if cur is None:
        return []
    units, url = cur
    y, m = map(int, period.split("-"))
    rows: list[dict] = []

    def row(p, vals, method, src, minus=""):
        if any(v < 0 for v in vals.values()):
            raise ValueError(f"negative EU month {p}: {vals}")
        r = {"period": p, "scope": "EU", "method": method, "source_url": src,
             "minus_source_url": minus, "table_HEV_units": "", "table_TOTAL_units": ""}
        r.update({f"{f}_units": str(vals[f]) for f in EU_FUELS})
        return r

    def with_table(r):
        if table:
            r["table_HEV_units"] = str(table["HEV"])
            r["table_TOTAL_units"] = str(table["TOTAL"])
        return r

    if m == 1:
        return [with_table(row(period, units, "ytd_january", url))]
    prev = _ytd_units(ytd_rows, _prev_period(period))
    if prev is not None:
        diff = {f: units[f] - prev[0][f] for f in EU_FUELS}
        return [with_table(row(period, diff, "ytd_diff", url, prev[1]))]
    prev2 = _ytd_units(ytd_rows, _prev_period(period, 2)) if m >= 3 else None
    if prev2 is not None and table:
        gap = {f: units[f] - prev2[0][f] - table[f] for f in EU_FUELS}
        rows.append(row(_prev_period(period), gap, "ytd_diff_less_next_month", url, prev2[1]))
        rows.append(with_table(row(period, dict(table), "monthly_table", url)))
    return rows


def update_eu_monthly(path: Path, new_rows: list[dict]) -> bool:
    """Upsert monthly rows by period; unchanged units leave the bytes alone."""
    rows = _read_rows(path)
    by = {(r.get("scope"), r.get("period")): i for i, r in enumerate(rows)}
    changed = False
    for nr in new_rows:
        k = (nr["scope"], nr["period"])
        if k in by:
            old = rows[by[k]]
            if all(old.get(c) == nr[c] for c in EU_MONTHLY_FIELDS):
                continue
            rows[by[k]] = nr
        else:
            rows.append(nr)
            by[k] = len(rows) - 1
        changed = True
    if not changed:
        return False
    rows.sort(key=lambda r: (r.get("scope") or "", r.get("period") or ""))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=EU_MONTHLY_FIELDS, lineterminator="\n",
                           extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in EU_MONTHLY_FIELDS})
    return True


def update_eu_files(pdf_path: str, pdf_bytes: bytes, period: str, source_url: str,
                    shares_path: Path, monthly_path: Path | None,
                    today: date | None = None) -> bool:
    """Read the EU rows of one release and write both reference files.
    Returns True when either file changed. Prints a warning and writes
    nothing for a part it cannot read."""
    import hashlib
    today = today or date.today()
    y, m = map(int, period.split("-"))
    month_name = ENGLISH_MONTHS[m - 1]
    eu = parse_eu_rows(pdf_path, f"{month_name} {y}")
    print(f"EU rows {period}: year-to-date via {eu.get('ytd_method') or 'NOT FOUND'}, "
          f"monthly via {eu.get('month_method') or 'NOT FOUND'}")
    if not eu.get("ytd"):
        print("WARNING: no EUROPEAN UNION year-to-date row; reference files left as they are.")
        return False
    label = eu.get("ytd_label")
    expected = f"Jan-{month_name[:3]}"
    if label and label not in (expected, f"January-{month_name}"):
        print(f"WARNING: year-to-date label {label!r} is not {expected!r}; "
              "reference files left as they are.")
        return False
    row = eu_reference_row(eu["ytd"], period, source_url,
                           hashlib.sha256(pdf_bytes).hexdigest(), today,
                           release_date(pdf_path), eu.get("ytd_method") or "")
    if row is None:
        print("WARNING: EU year-to-date parts do not add up to TOTAL; "
              "reference files left as they are.")
        return False
    changed = update_eu_reference(shares_path, row)
    print(f"EU year-to-date {row['period_from']}..{row['period_to']}: "
          f"BEV {row['BEV_share']}%, PHEV {row['PHEV_share']}%, HEV {row['HEV_share']}% — "
          f"{'written' if changed else 'unchanged'}")
    if monthly_path is not None:
        table = eu.get("month")
        if table:
            parts = sum(table[f] for f in EU_FUELS[:-1])
            if abs(parts - table["TOTAL"]) > 0.005 * table["TOTAL"]:
                print(f"  monthly EU row: parts {parts} vs TOTAL {table['TOTAL']}; not used")
                table = None
            elif parts != table["TOTAL"]:
                print(f"  monthly EU row: parts {parts} vs TOTAL {table['TOTAL']} "
                      "(ACEA's own rounding; kept as a cross-check)")
        new = eu_month_rows(_read_rows(shares_path), period, table)
        if not new:
            print(f"  no monthly EU row for {period}: the previous year-to-date "
                  "row is missing")
        m_changed = update_eu_monthly(monthly_path, new) if new else False
        for r in new:
            print(f"  month {r['period']} ({r['method']}): HEV {r['HEV_units']} of "
                  f"{r['TOTAL_units']}")
        changed = changed or m_changed
    return changed


def eu_reference_has(path: Path, period: str) -> bool:
    if not path.is_file():
        return False
    with path.open(encoding="utf-8", newline="") as fh:
        return any(r.get("scope") == "EU" and r.get("period_to") == period
                   for r in csv.DictReader(fh))


# --- Row construction & decision logic ------------------------------------

def build_row(period: str, parsed: dict[str, tuple[int, int]], use_prev: bool,
              fields: list[str], source_url: str) -> dict:
    """Build a CSV row dict for `period` from a parsed-country fuel map.

    `use_prev=False` writes the (current-year) value, `True` the prior-year one.
    Schema is inferred from `fields` so non-standard columns (Sweden FLEXFUEL)
    are preserved as 0.0.
    """
    idx = 1 if use_prev else 0
    val = {fuel: float(vals[idx]) for fuel, vals in parsed.items()}
    row: dict[str, str | float] = {f: "" for f in fields}
    row["period"] = period
    row["time_interval"] = "monthly"
    row["variant"] = "Whole"
    row["source"] = ACEA_SOURCE
    row["notes"] = source_url
    for fuel in ("BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS", "TOTAL"):
        if fuel in fields:
            # A fuel parsed_country_table() actually reports is always in
            # `val`; `parsed` only omits one when the whole country row was
            # dropped (parse_monthly_table() marks it `incomplete` and never
            # hands it to build_row — see _parse_via_text / the legacy
            # extract_tables() fallback). So this branch should be
            # unreachable today, but if a future PDF layout ever yields a
            # partial country row, leave the missing category empty rather
            # than writing a fabricated 0.0 — a 0 claims "ACEA reported zero
            # fuel-cell cars this month", an empty cell says "not known",
            # and those are not the same fact. (See issue #435 / the mixed
            # 0/empty OTHERS cells inherited from the pre-fetcher 2017-2018
            # bulk import, which this guards the live writer against
            # repeating.)
            row[fuel] = val[fuel] if fuel in val else ""
    # Any extra columns (e.g. FLEXFUEL for Sweden) default to 0.0 — ACEA
    # doesn't break those out. The standard fuel columns are excluded here:
    # they were already set above, deliberately as "" when unreported, and
    # must not be coerced back to 0.0 by this generic fallback.
    standard_fuels = ("BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS", "TOTAL")
    for f in fields:
        if f not in row or row[f] == "":
            if f in ("period", "time_interval", "variant", "source", "notes"):
                continue
            if f in standard_fuels:
                continue
            row[f] = 0.0
    return row


# ACEA prints a dash for these countries' plug-in hybrids and counts them among
# the hybrids (Romania: APIA's plug-in, full and mild hybrids add up to ACEA's
# hybrids to within a few cars). The CSV splits them, see
# docs/architecture/68-source-romania.md.
PLUGINS_IN_HEV = ("Romania",)
PLUGIN_SHARE_MONTHS = 3


def split_plugins(new_row: dict, existing: dict | None, rows: list[dict]) -> dict:
    """Split a combined hybrid count into PHEV and HEV.

    PHEV is APIA's count (scripts/fetch_romania.py, usually read two weeks
    earlier). Only if there is none is the split an estimate: a row that
    already carries a split of the same total keeps it, note included. A
    revised total keeps that row's share. A new month takes the plug-in share
    of the last three months before it. Nothing happens once ACEA counts
    plug-ins itself.
    """
    def n(row, k):
        try:
            return float(row.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0

    total = n(new_row, "HEV")
    if n(new_row, "PHEV") > 0 or total <= 0:
        return new_row
    out = dict(new_row)
    counted = fetch_romania.plugins(new_row["period"])
    if counted and counted[0] < total:
        phev, how = counted
        return {**out, "source": fetch_romania.MERGED, "PHEV": float(phev), "HEV": total - phev,
                "notes": f"{fetch_romania.merge_note(total, how)}; {new_row['notes']}"}
    if existing and n(existing, "PHEV") > 0:
        both = n(existing, "PHEV") + n(existing, "HEV")
        if abs(both - total) <= 0.5:
            return {**out, "PHEV": n(existing, "PHEV"), "HEV": n(existing, "HEV"),
                    "notes": existing.get("notes") or out["notes"]}
        base, why = [existing], "the row's earlier plug-in share"
    else:
        base = sorted((r for r in rows if r["period"] < new_row["period"] and n(r, "PHEV") > 0),
                      key=lambda r: r["period"])[-PLUGIN_SHARE_MONTHS:]
        why = f"the plug-in share of {base[0]['period']} to {base[-1]['period']}" if base else ""
    if not base:
        return new_row
    phev = float(round(total * sum(n(r, "PHEV") for r in base)
                       / sum(n(r, "PHEV") + n(r, "HEV") for r in base)))
    return {**out, "PHEV": phev, "HEV": total - phev,
            "notes": f"PHEV estimated: ACEA's hybrids ({total:.0f}) split by {why}; {new_row['notes']}"}


def should_write(country: str, row_kind: str, existing_row: dict | None) -> bool:
    """Decision matrix per maintainer's instructions.

    row_kind:
      * 'current'       — the target period itself (e.g. 2026-03)
      * 'previous_year' — same month, prior year (e.g. 2025-03)
    """
    if row_kind == "current" and country in ALWAYS_COUNTRIES:
        return True  # always-list current month: unconditional overwrite
    # Every other case: write iff no row exists OR existing source == "ACEA"
    # (or a national fetcher's provisional row, see PROVISIONAL_NATIONAL_SOURCES).
    if existing_row is None:
        return True
    src = existing_row.get("source")
    return is_acea_source(src) or (src or "").strip() in PROVISIONAL_NATIONAL_SOURCES


def row_equals(existing: dict | None, new: dict, fields: list[str]) -> bool:
    """True if `existing` already carries the same payload as `new`.

    A row is considered equal when all numeric fuel columns and TOTAL match
    (compared as floats with a tiny tolerance), and source/time_interval/variant
    agree. `notes` is allowed to differ — the URL changes month to month.
    """
    if existing is None:
        return False
    if (existing.get("time_interval") or "") != new["time_interval"]:
        return False
    if (existing.get("variant") or "") != new["variant"]:
        return False
    if (existing.get("source") or "") != new["source"]:
        return False
    numeric_fields = [f for f in fields
                      if f not in ("period", "time_interval", "variant", "source", "notes")]
    for f in numeric_fields:
        try:
            a = float(existing.get(f) or 0.0)
            b = float(new.get(f) or 0.0)
        except (TypeError, ValueError):
            return False
        if abs(a - b) > 0.5:  # float ≈ integer-counts → 0.5 is safe slack
            return False
    return True


# --- Per-country update ---------------------------------------------------

def merge_split(country: str, period: str, kind: str, existing: dict,
                parsed: dict[str, tuple[int, int]], use_prev: bool,
                by_period: dict[str, dict]) -> bool:
    """Put ACEA's counted HEV/PETROL/DIESEL on a national row (scripts/acea_split.py).
    Returns True if the row changed."""
    idx = 1 if use_prev else 0
    acea = {fuel: float(vals[idx]) for fuel, vals in parsed.items()}
    merged = acea_split.merge(existing, acea)
    if merged is None:
        print(f"    {country} {period} ({kind}): {acea_split.why_not(existing, acea)}")
        return False
    vals, why = merged
    new = dict(existing)
    for k in ("HEV", "PETROL", "DIESEL", "OTHERS"):
        new[k] = vals[k]
    new["source"] = acea_split.MERGED_SOURCE[country]
    prov = (existing.get("notes") or "").startswith("provisional")
    nat = acea_split.NATIONAL_SOURCE[country] + (" press release" if prov else "")
    new["notes"] = ("provisional — " if prov else "") + acea_split.NOTE.format(nat=nat)
    if all(str(new[k]) == str(existing.get(k)) for k in new) or (
            (existing.get("source") or "").strip() == new["source"]
            and all(abs(float(existing.get(k) or 0) - float(new[k])) < 0.5
                    for k in ("HEV", "PETROL", "DIESEL", "OTHERS"))):
        return False
    by_period[period] = new
    print(f"    {country} {period} ({kind}): HEV/PETROL/DIESEL from ACEA on the "
          f"{existing.get('source')} row ({why})")
    return True


def update_country(data_dir: Path, country: str,
                   parsed: dict[str, tuple[int, int]],
                   target_period: str, source_url: str) -> bool:
    """Apply the write rules to one country. Returns True if the CSV changed."""
    path = data_dir / f"{country}.csv"
    fields, rows = load_csv(path)
    original_order = [r["period"] for r in rows]
    by_period = {r["period"]: r for r in rows}
    changed = False

    for kind, period, use_prev in (
        ("current", target_period, False),
        ("previous_year", prev_year_period(target_period), True),
    ):
        existing = by_period.get(period)
        national = acea_split.NATIONAL_SOURCE.get(country)
        if existing is not None and national and (existing.get("source") or "").strip() in (
                national, acea_split.MERGED_SOURCE[country]):
            # A national row with exact TOTAL/BEV/PHEV but a derived split
            # (Greece/SEAA): ACEA contributes only its counted HEV/PETROL/DIESEL.
            changed |= merge_split(country, period, kind, existing, parsed, use_prev,
                                   by_period)
            continue
        if not should_write(country, kind, existing):
            print(f"    {country} {period} ({kind}): skipped "
                  f"(existing source={existing.get('source')!r})")
            continue
        new_row = build_row(period, parsed, use_prev=use_prev,
                            fields=fields, source_url=source_url)
        if country in PLUGINS_IN_HEV:
            new_row = split_plugins(new_row, existing, list(by_period.values()))
        if row_equals(existing, new_row, fields):
            # No-op: already at the desired state.
            continue
        by_period[period] = new_row
        action = "added" if existing is None else "updated"
        print(f"    {country} {period} ({kind}): {action}")
        changed = True

    if changed:
        write_csv(path, fields, list(by_period.values()),
                  original_order=original_order)
    return changed


# --- Main ----------------------------------------------------------------

def release_unavailable(err: Exception, data_dir: Path, target_period: str,
                        scheduled: bool, today: date) -> int:
    """Decide what a download that found no PDF means; see "What a download
    can return" in the module docstring. Returns 0 (wait for the next run)
    or exits non-zero with the reason."""
    print(f"  {err}")
    if isinstance(err, PDFAccessDenied) and err.allowlist:
        sys.exit(str(err))
    y, m = int(target_period[:4]), int(target_period[5:7])
    overdue = date(y + (m == 12), m % 12 + 1, RELEASE_OVERDUE_DAY)
    if today >= overdue:
        sys.exit(f"ACEA's {target_period} release still can't be read on "
                 f"{today} (overdue since {overdue}): {err}")
    if scheduled:
        missed = prev_month_period(target_period)
        if not has_acea_month(data_dir, ALWAYS_COUNTRIES, missed):
            sys.exit(f"ACEA's {missed} release never landed: no always-list CSV "
                     f"has an ACEA row for {missed}. Dispatch fetch-acea.yml "
                     f"with year/month set to it. If ACEA published no release "
                     f"for that month (July 2026), look for UNRAE's copy of the "
                     f"table (unrae.it, a joint July/August PDF) and pass it as "
                     f"pdf_url.")
    print("PDF not available yet — will retry next scheduled run.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int)
    parser.add_argument("--month", type=int, choices=range(1, 13))
    parser.add_argument("--pdf-url", help="Direct URL/path to ACEA monthly PDF")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--force", action="store_true",
                        help="Skip the latest-period short-circuit")
    parser.add_argument("--force-render", action="store_true",
                        help="Recovery mode: skip fetch/parse entirely and "
                             "emit changed_countries=ALL_COUNTRIES for the "
                             "workflow's render matrix. Use after a "
                             "stale-checkout render run lost the renders "
                             "while the data commit succeeded.")
    parser.add_argument("--eu-reference", default=str(EU_REFERENCE),
                        help="ACEA's EU year-to-date shares file (reference/acea_eu_shares.csv); "
                             "'' to skip")
    parser.add_argument("--eu-monthly", default=str(EU_MONTHLY),
                        help="Monthly EU file derived from the year-to-date rows "
                             "(reference/acea_eu_monthly.csv); '' to skip")
    parser.add_argument("--eu-only", action="store_true",
                        help="Only the EU reference files: no country CSV is read or "
                             "written (backfill of reference/; see reference/SOURCES.md)")
    parser.add_argument("--source-url",
                        help="URL to record when --pdf-url is a local copy of that release")
    parser.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT"),
                        help="Write `changed_countries=<json>` here (workflow output)")
    args = parser.parse_args()

    # Recovery shortcut: skip everything, just emit the country list so the
    # render matrix fans out. No data writes, no PDF download. The render
    # workflow re-reads each CSV from the current branch tip.
    if args.force_render:
        print(f"--force-render: skipping fetch/parse, dispatching render "
              f"matrix for {len(ALL_COUNTRIES)} countries.")
        if args.github_output:
            with open(args.github_output, "a", encoding="utf-8") as f:
                f.write(f"changed_countries={json.dumps(list(ALL_COUNTRIES))}\n")
                f.write("any_changed=true\n")
        return 0

    # Target month
    if args.year and args.month:
        target_year, target_month = args.year, args.month
    elif args.year or args.month:
        sys.exit("--year and --month must be given together")
    else:
        target_year, target_month = previous_month(date.today())
    target_period = f"{target_year}-{target_month:02d}"
    month_name = ENGLISH_MONTHS[target_month - 1]
    print(f"Target period: {target_period} ({month_name} {target_year})")

    data_dir = Path(args.data_dir)

    # Self-throttle: if every always-list country already has the target period,
    # we don't need to hit ACEA at all. We compare against MAX so partial
    # back-fills (e.g. a country missing one historical month) don't block us.
    if not args.force and not args.eu_only:
        max_period = latest_period_across(data_dir, ALWAYS_COUNTRIES)
        ref_ok = (not args.eu_reference
                  or eu_reference_has(Path(args.eu_reference), target_period))
        if max_period and max_period >= target_period and ref_ok:
            print(f"All always-list CSVs already at {max_period} ≥ {target_period} — "
                  f"nothing to do.")
            return 0
        if max_period and max_period >= target_period:
            print(f"Country CSVs at {max_period}, but {args.eu_reference} has no EU row "
                  f"for {target_period}: fetching the release for it.")

    # PDF source
    pdf_url = args.pdf_url or ACEA_URL_TEMPLATE.format(
        month_name=month_name, year=target_year)
    try:
        pdf_bytes = load_pdf_bytes(pdf_url)
    except (FileNotFoundError, PDFAccessDenied, requests.RequestException) as e:
        if not pdf_url.startswith(("http://", "https://")):
            raise  # a local --pdf-url that isn't there is a typo, not ACEA
        return release_unavailable(e, data_dir, target_period,
                                   scheduled=not (args.year or args.pdf_url),
                                   today=date.today())

    # pdfplumber needs a file path or buffer
    tmp_pdf = Path("/tmp/_acea_latest.pdf")
    tmp_pdf.write_bytes(pdf_bytes)

    if args.eu_only:
        if not args.eu_reference:
            sys.exit("--eu-only needs --eu-reference")
        ref_changed = update_eu_files(
            str(tmp_pdf), pdf_bytes, target_period, args.source_url or pdf_url,
            Path(args.eu_reference),
            Path(args.eu_monthly) if args.eu_monthly else None)
        if args.github_output:
            with open(args.github_output, "a", encoding="utf-8") as f:
                f.write("changed_countries=[]\nany_changed=false\n")
                f.write(f"reference_changed={'true' if ref_changed else 'false'}\n")
        return 0

    try:
        parsed_all, period_label = parse_monthly_table(
            str(tmp_pdf), ALL_COUNTRIES + HEV_MERGE_COUNTRIES,
            f"{month_name} {target_year}")
    except PdfminerException as e:
        # For a download, load_pdf_bytes already checked the %PDF- header, so
        # this is a broken PDF, not a "not published yet" page.
        sys.exit(f"pdfplumber cannot open {pdf_url} ({e}). If it is a broken "
                 f"release, download it from a browser and re-run with --pdf-url.")
    if period_label:
        print(f"Parsed table for: {period_label}")
        # Verify the PDF's month matches what was requested. A mismatch
        # usually means --pdf-url was pointed at a different month's release.
        expected_label = f"{month_name} {target_year}"
        if period_label != expected_label:
            sys.exit(f"PDF reports {period_label!r} but target is "
                     f"{expected_label!r} — refusing to write mismatched data.")
    print(f"Countries parsed: {sorted(parsed_all.keys())}")

    missing = set(ALL_COUNTRIES) - set(parsed_all.keys())
    if missing:
        print(f"WARNING: countries missing from PDF: {sorted(missing)}")

    # Per-country sanity: component sum should match TOTAL. We warn but don't
    # fail — Malta has been observed off-by-1 in ACEA's source data.
    for country, fuels in parsed_all.items():
        for idx_name, idx in (("curr", 0), ("prev", 1)):
            s = sum(fuels[f][idx] for f in ("BEV", "PHEV", "HEV",
                                            "OTHERS", "PETROL", "DIESEL"))
            total = fuels["TOTAL"][idx]
            if s != total:
                print(f"  sanity {country} {idx_name}: components={s} TOTAL={total} "
                      f"(Δ={s - total})")

    changed: list[str] = []
    for country in ALL_COUNTRIES:
        if country not in parsed_all:
            continue
        if update_country(data_dir, country, parsed_all[country], target_period,
                          args.source_url or pdf_url):
            changed.append(country)

    if "Finland" in parsed_all:
        import fetch_finland_register
        acea_fi = {k: float(v[0]) for k, v in parsed_all["Finland"].items()}
        if fetch_finland_register.apply_acea(target_period, acea_fi,
                                             data_dir / "Finland.csv"):
            changed.append("Finland")

    if "Denmark" in parsed_all:
        import denmark_hev
        acea_dk = {k: float(v[0]) for k, v in parsed_all["Denmark"].items()}
        if denmark_hev.apply_acea(target_period, acea_dk, data_dir / "Denmark.csv"):
            changed.append("Denmark")

    print(f"\nCountries with CSV changes: {changed}")

    ref_changed = False
    if args.eu_reference:
        ref_changed = update_eu_files(
            str(tmp_pdf), pdf_bytes, target_period, args.source_url or pdf_url,
            Path(args.eu_reference),
            Path(args.eu_monthly) if args.eu_monthly else None)

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as f:
            f.write(f"changed_countries={json.dumps(changed)}\n")
            f.write(f"any_changed={'true' if changed else 'false'}\n")
            f.write(f"reference_changed={'true' if ref_changed else 'false'}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
