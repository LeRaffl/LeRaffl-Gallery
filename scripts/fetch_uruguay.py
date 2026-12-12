#!/usr/bin/env python3
"""
Fetch Uruguay vehicle registration data from ACAU and update per-variant CSVs.

Usage
-----
    python scripts/fetch_uruguay.py [--year YEAR] [--url URL_OR_PATH] \
        [--variant {whole,vans,hdv,buses,all}] [--force]

* --year     Year to fetch (default: current calendar year).
* --url      Direct Compilado xlsx URL or local file path; if omitted, the
             ACAU homepage is scraped for the year's Compilado link.
* --variant  Which variant(s) to fetch (default: all).
* --force    Re-process months even if already present in the CSV.

Output files
------------
    data/Uruguay.csv        <- Whole  AUTOS + SUV  (passenger cars, M1)
    data/Uruguay_Vans.csv   <- Vans   UTILITARIO   (light commercial / pickups, N1)
    data/Uruguay_HDV.csv    <- HDV    CAMIONES      (medium/heavy trucks, N2/N3)
    data/Uruguay_Buses.csv  <- Buses  OMNIBUS       (buses, M2/M3)

Invoked by .github/workflows/fetch-uruguay.yml on a daily cron from the 1st
of each month onward, plus manual workflow_dispatch. When any CSV changes,
the workflow commits the updated files and triggers render-country.yml for
each changed variant.

Data source
-----------
ACAU (Asociación del Comercio Automotor del Uruguay) publishes two xlsx
workbooks per year on https://www.acau.com.uy/ :

  1. "Compilado YYYY"  — per-model rows, one sheet per vehicle category
     (AUTOS, SUV, MINIBUSES, UTILITARIO, CAMIONES, OMNIBUS), monthly volumes
     plus a year-to-date total column. **We parse this one** — specifically
     the AUTOS and SUV sheets, summed together.
  2. "Mercado YYYY"    — per-manufacturer monthly totals. Not currently
     ingested; useful as a maintainer-side cross-check only.

The download filenames look like ``15_18_25ar1.xlsx`` (HH_MM_SS of the local
Uruguay upload time + "ar1.xlsx") — i.e. unpredictable, so we have to scrape
the homepage to discover the current year's link rather than hard-coding it.

Vehicle scope
-------------
The Compilado workbook has six sheets: AUTOS, SUV, MINIBUSES, UTILITARIO,
CAMIONES, OMNIBUS. We ingest four of them:

  Whole  = AUTOS + SUV (passenger cars, M1) — summed into one series
  Vans   = UTILITARIO (light commercial / pickups, N1)
  HDV    = CAMIONES (medium/heavy trucks, N2/N3)
  Buses  = OMNIBUS (buses, M2/M3)

MINIBUSES is excluded — its EU class (M1/M2 border) is ambiguous and volumes
are negligible. See docs/architecture/09-glossary.md § Vehicle scope per source.

Fuel mapping (ACAU code → CSV column)
-------------------------------------
    E    (Eléctrico)        → BEV
    PHEV (Plug-in híbrido)  → PHEV
    H    (Híbrido)          → HEV   (full / regular hybrids)
    N    (Nafta)            → PETROL
    D    (Diesel)           → DIESEL
    MHEV (Mild hybrid)      → OTHERS

MHEV → OTHERS: per maintainer call, mild hybrids are bucketed into OTHERS
rather than mixed into HEV (which would inflate full-hybrid counts) or
PETROL/DIESEL (where they technically belong, but losing the distinction
makes the EV-share series jittery whenever a manufacturer relabels a model).
Same convention isn't used for Chile because Chile's CSV has no OTHERS
column the way other sources do — there MHEV falls into ICE via subtraction.

Pre-2026 files (e.g. 2025) have a different sheet/column layout (sheet
"MINI" instead of "MINIBUSES", per-brand subtotal rows, abbreviated month
headers "Ene"/"Feb"/…) and didn't break out PHEV at all — the maintainer
had to google models to classify them. This parser targets the 2026+ layout
only; back-filling pre-2026 years would require a separate parser.

ACAU revised the workbook twice more in 2026: the July revision retitled it
"Reporte Mensual Ventas Unificada YYYY" (instead of "COMPILADO YYYY") with
sheet "UTIL" instead of "UTILITARIO", and a later revision dropped the
"Unificada" ("Reporte Mensual Ventas YYYY") and re-cased the sheet names to
title case ("Autos", "SUV", "Minibus", …). The December 2026 file is titled
"PLANILLA COMPILADO YYYY" on the AUTOS sheet only; the other sheets start
with the column header row, so the title is looked up workbook-wide. Columns, month names and fuel codes
are unchanged throughout. Sheet names are matched case-insensitively (see
_resolve_sheet) and all three title markers are accepted, so every 2026
revision is handled.

CSV layout (all variants share the same column set)
----------------------------------------------------
    period,time_interval,variant,source,BEV,PHEV,HEV,PETROL,DIESEL,OTHERS,TOTAL,notes

Months without published data
-----------------------------
ACAU pre-fills the entire calendar year with zeros and overwrites
month-by-month as data becomes available. We skip any month where ALL fuel
values across AUTOS + SUV are zero — this lets the script run mid-year
without producing fake "all-zero" rows for future months.

Upsert + sanity check
---------------------
Each parsed month writes a CSV row keyed by ``period`` (YYYY-MM). New
periods are appended; already-present periods are skipped unless --force.
The bottom "TOTAL" row of each sheet is read and cross-checked against
our per-fuel sum — if they don't match for a published month, the parser
fails loudly (likely indicates a layout change we haven't handled).

Top brands / models (market/uruguay_top.json)
---------------------------------------------
The Compilado is per-model already: every AUTOS / SUV row names brand, model
and Combustible. parse_models() tallies (month, class, brand, model) with the
same fuel codes as the CSV (MHEV is ranked as its own class; in the CSV it
sits in OTHERS) and checks each month against the Whole TOTAL. The brand /
model columns are found by header name (MODEL_HEADERS); if they are missing
the refresh stops with the header row in the log instead of guessing.
Months go into the month store market/uruguay_months.json (a workbook only
ever holds one calendar year) and market/uruguay_top.json is rebuilt from it
via scripts/market_top.py. Runs behind market_top.guarded, so it never blocks
the data.

HTTP details
------------
ACAU runs LiteSpeed and didn't reject python-requests with a default UA in
testing, but we send a desktop-Chrome UA + Spanish Accept-Language anyway
for consistency with the other fetchers and to be a polite robot.
"""
import argparse
import csv
import io
import re
import sys
from datetime import date
from pathlib import Path

import openpyxl
import requests
import http_retry  # shared retry/backoff, scripts/http_retry.py
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_top  # noqa: E402

# One retrying session for every GET this fetcher makes (scripts/http_retry.py).
HTTP = http_retry.mount(requests.Session())

ACAU_HOME = "https://www.acau.com.uy/"
ACAU_HOST = "https://www.acau.com.uy"

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-UY,es;q=0.9,en;q=0.8",
}

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS",
    "TOTAL", "notes",
]

# Variant → (source sheets in the Compilado workbook, output CSV path).
VARIANT_CONFIG = {
    "Whole": {"sheets": ("AUTOS", "SUV"),  "csv": "data/Uruguay.csv"},
    "Vans":  {"sheets": ("UTILITARIO",),   "csv": "data/Uruguay_Vans.csv"},
    "HDV":   {"sheets": ("CAMIONES",),     "csv": "data/Uruguay_HDV.csv"},
    "Buses": {"sheets": ("OMNIBUS",),      "csv": "data/Uruguay_Buses.csv"},
}

# Combustible code → CSV column. Lookup is case-insensitive (the source
# mixes upper and lower case: 'N'/'n', 'D'/'d', etc.).
FUEL_MAP = {
    "E":    "BEV",
    "PHEV": "PHEV",
    "H":    "HEV",
    "N":    "PETROL",
    "D":    "DIESEL",
    "MHEV": "OTHERS",
}

SPANISH_MONTHS = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]

# Abbreviated month headers used in pre-2026 Compilado files (2024, probably 2025).
# "Set" = Septiembre; note there is no "Sep" variant in ACAU files observed so far.
_MONTH_ABBREVS = [
    "Ene", "Feb", "Mar", "Abr", "May", "Jun",
    "Jul", "Ago", "Set", "Oct", "Nov", "Dic",
]

# Map any recognised month token (full or abbreviated, case-insensitive) → 0-based index.
_MONTH_INDEX: dict[str, int] = {
    **{m.lower(): i for i, m in enumerate(SPANISH_MONTHS)},
    **{m.lower(): i for i, m in enumerate(_MONTH_ABBREVS)},
}

# Sheet-name aliases for backward/forward-compat (resolved at parse time).
_SHEET_ALIASES: dict[str, list[str]] = {
    # 2024 used the plural form; the mid-2026 workbook revision ("Reporte
    # Mensual Ventas Unificada") abbreviates to "UTIL".
    "UTILITARIO": ["UTILITARIOS", "UTIL"],
}

# Title markers that identify a workbook as the per-model Compilado (as
# opposed to e.g. the per-manufacturer Mercado file). ACAU has re-titled the
# workbook twice in 2026: the July revision dropped "COMPILADO YYYY" for
# "Reporte Mensual Ventas Unificada YYYY", and a later revision dropped the
# "Unificada" too ("Reporte Mensual Ventas YYYY"). Matched case-insensitively.
_TITLE_MARKERS = ("COMPILADO", "VENTAS UNIFICADA", "REPORTE MENSUAL VENTAS")


def _resolve_sheet(wb, sheet_name: str) -> str:
    """Return the actual worksheet whose name matches `sheet_name` (or one of
    its aliases), comparing case-insensitively.

    ACAU is inconsistent about sheet naming across workbook revisions — the
    Whole sheet has appeared as both ``AUTOS`` and ``Autos``, and the Vans
    sheet as ``UTILITARIO`` / ``UTILITARIOS`` / ``UTIL`` — so we match on the
    upper-cased name and fall through the alias list. Raises a RuntimeError
    naming the sheets present (usually the sign of the per-manufacturer
    "Mercado" workbook, which has none of these) instead of an opaque
    openpyxl KeyError.
    """
    by_upper = {name.upper(): name for name in wb.sheetnames}
    for candidate in (sheet_name, *_SHEET_ALIASES.get(sheet_name, [])):
        actual = by_upper.get(candidate.upper())
        if actual is not None:
            return actual
    raise RuntimeError(
        f"Workbook is missing required sheet '{sheet_name}' "
        f"(aliases tried: {_SHEET_ALIASES.get(sheet_name, [])}). "
        f"Sheets present: {wb.sheetnames}. This may be the ACAU 'Mercado' "
        "(per-manufacturer) workbook rather than the 'Compilado' — pass the "
        "Compilado xlsx URL, or omit --url to auto-discover it."
    )


def _scan_title(ws) -> tuple[bool, int | None]:
    """Scan the first 10 rows of a sheet for a title marker and a 20xx year."""
    has_title = False
    year_cell = None
    for row in ws.iter_rows(values_only=True, max_row=10):
        for c in row:
            if not isinstance(c, str):
                continue
            if any(marker in c.upper() for marker in _TITLE_MARKERS):
                has_title = True
            if year_cell is None:
                m = re.search(r"\b(20\d{2})\b", c)
                if m:
                    year_cell = int(m.group(1))
    return has_title, year_cell


def _find_title_header(wb, first_sheet: str) -> tuple[bool, int | None]:
    """Return (has_title, year) from the workbook's title header.

    Tries the variant's own first sheet, then AUTOS, then the workbook's first
    worksheet, and uses the first one carrying a title marker (year taken
    from that same sheet). Older revisions repeated the title on every sheet;
    since December 2026 only AUTOS has it ("PLANILLA COMPILADO 2026").
    """
    candidates = [wb[_resolve_sheet(wb, first_sheet)]]
    by_upper = {name.upper(): name for name in wb.sheetnames}
    if "AUTOS" in by_upper:
        candidates.append(wb[by_upper["AUTOS"]])
    if wb.worksheets:
        candidates.append(wb.worksheets[0])
    for ws in candidates:
        has_title, year_cell = _scan_title(ws)
        if has_title:
            return True, year_cell
    return False, None


def _workbook_fuel_presence(wb) -> set[str]:
    """Fuel columns with at least one Combustible row on any known sheet.

    The Compilado codes every row with its fuel, so a code that appears
    anywhere in the workbook is part of that year's breakdown: a sheet with
    no row of that code (no PHEV bus sold, say) reports zero, not "unknown".
    Only a code missing from the whole workbook (2024/2025 have no "MHEV") is
    left empty. A sheet that cannot be read here is skipped; the variant
    that owns it fails loudly in parse_workbook.
    """
    import contextlib
    present: set[str] = set()
    for cfg in VARIANT_CONFIG.values():
        for name in cfg["sheets"]:
            try:
                # Quiet: the owning variant's own run prints these warnings.
                with contextlib.redirect_stdout(io.StringIO()):
                    present |= parse_sheet(wb[_resolve_sheet(wb, name)])[2]
            except (RuntimeError, KeyError, IndexError, TypeError, ValueError):
                continue
    return present


def find_compilado_url(year: int) -> str:
    """Scrape the ACAU homepage and return the Compilado xlsx URL for `year`.

    The page lists each year's Compilado/Mercado pair under
    ``div.item_estadistica`` blocks; the link text is e.g. "Compilado 2026".
    Filenames are unpredictable (timestamp-based), so we match on the text
    label rather than the URL.
    """
    print(f"Scanning {ACAU_HOME} for Compilado {year} …")
    resp = HTTP.get(ACAU_HOME, headers=HTTP_HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    label_re = re.compile(rf"\bCompilado\s+{year}\b", re.IGNORECASE)
    for a in soup.find_all("a", href=True):
        if not a["href"].lower().endswith(".xlsx"):
            continue
        if label_re.search(a.get_text(" ", strip=True)):
            href = a["href"]
            if href.startswith("http"):
                return href
            # Relative paths on this site look like "../panel/estadisticas/<f>.xlsx"
            # — resolve against the page root.
            return ACAU_HOST + "/" + href.lstrip("./")

    raise RuntimeError(
        f"Could not find a Compilado {year} link on {ACAU_HOME}. "
        "Pass --url to specify the xlsx directly."
    )


def load_bytes(url_or_path: str) -> bytes:
    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        print(f"Downloading: {url_or_path}")
        resp = HTTP.get(url_or_path, headers=HTTP_HEADERS, timeout=60)
        resp.raise_for_status()
        return resp.content
    path = url_or_path.replace("file://", "")
    with open(path, "rb") as f:
        return f.read()


def parse_sheet(ws) -> tuple[dict[str, list[float]], list[float] | None, set[str]]:
    """Walk one sheet (AUTOS or SUV) and return per-month fuel counts.

    Returns ``({csv_column: [12 monthly floats]}, total_per_month_or_None,
    present_cols)``, where ``total_per_month`` is the 12 values pulled from
    the sheet's bottom "TOTAL" row (in calendar-month order Enero..Diciembre)
    when one is present, used by the caller as a sanity check, and
    ``present_cols`` is the set of CSV fuel columns that had at least one
    Combustible-code row in this sheet (as opposed to being merely
    pre-initialised to 0.0 below) — some Compilado years simply don't break
    out a given code (e.g. 2024/2025 have no "MHEV" rows at all), and the
    caller needs to tell "reported as zero" apart from "not reported" to
    avoid writing a fake 0.

    Layout assumption (2026; exact row numbers vary between revisions —
    the July 2026 revision moved the title to row 4/5 and renamed it):
        row ~5: workbook title (checked by caller against _TITLE_MARKERS)
        row ~6: column headers — first cell is "Nombre_Socio", contains
                "Combustible" plus 12 month names "Enero" … "Diciembre"
        below:  data rows; one per model
        last:   "TOTAL" in column A with monthly totals (used as sanity check)

    The header row is located dynamically by looking for the cell value
    "Combustible" so the parser tolerates small column shuffles. Month
    columns are matched against ``SPANISH_MONTHS`` so any abbreviated /
    reordered variant fails loudly rather than silently shifting columns.
    """
    rows = list(ws.iter_rows(values_only=True))

    # Locate header row by finding the cell that says "Combustible".
    hdr_idx = None
    for i, row in enumerate(rows[:25]):
        if any(isinstance(c, str) and c.strip() == "Combustible" for c in row):
            hdr_idx = i
            break
    if hdr_idx is None:
        raise RuntimeError(f"Could not locate 'Combustible' header in sheet '{ws.title}'")

    header = rows[hdr_idx]
    try:
        fuel_col = next(i for i, c in enumerate(header)
                        if isinstance(c, str) and c.strip() == "Combustible")
    except StopIteration:
        raise RuntimeError(f"'Combustible' column not found in header of '{ws.title}'")

    # Month columns: build a 12-element list (index 0=Jan … 11=Dec) of spreadsheet
    # column indices. Accepts both full names (2026+) and abbreviated forms (pre-2026).
    month_cols: list[int | None] = [None] * 12
    for i, c in enumerate(header):
        if isinstance(c, str):
            idx = _MONTH_INDEX.get(c.strip().lower())
            if idx is not None:
                month_cols[idx] = i
    missing = [SPANISH_MONTHS[i] for i, col in enumerate(month_cols) if col is None]
    if missing:
        raise RuntimeError(
            f"Sheet '{ws.title}' header is missing month columns {missing}. "
            "Layout may have changed."
        )

    # Aggregate per-fuel monthly counts. Unknown fuel codes are surfaced as
    # warnings but their counts are still folded into OTHERS so the per-month
    # sanity check still balances against the file's own TOTAL row.
    fuel_totals: dict[str, list[float]] = {col: [0.0] * 12 for col in set(FUEL_MAP.values())}
    present_cols: set[str] = set()
    total_row = None
    unknown_codes: set[str] = set()

    for row in rows[hdr_idx + 1:]:
        first = row[0]
        # End-of-sheet grand total row — two layouts:
        #   2026: "TOTAL" in column A
        #   2024: "Totales:" somewhere in the row (column J / P.B.T position)
        # Per-brand subtotals in 2024 use "Total:" (no trailing S) and are skipped
        # below via the empty-Combustible guard — do NOT break on those.
        if isinstance(first, str) and first.strip().upper() == "TOTAL":
            total_row = row
            break
        if any(isinstance(c, str) and c.strip().lower() == "totales:"
               for c in row if c is not None):
            total_row = row
            break

        code_raw = row[fuel_col] if fuel_col < len(row) else None
        if code_raw is None or (isinstance(code_raw, str) and code_raw.strip() == ""):
            # Blank Combustible — separator / subtotal / blank row. Skip.
            continue

        code = str(code_raw).strip().upper()
        csv_col = FUEL_MAP.get(code)
        if csv_col is None:
            unknown_codes.add(code)
            csv_col = "OTHERS"
        present_cols.add(csv_col)

        for j in range(12):
            col = month_cols[j]
            v = row[col] if col < len(row) else None
            if isinstance(v, (int, float)):
                fuel_totals[csv_col][j] += float(v)

    if unknown_codes:
        print(f"  WARNING {ws.title}: unknown Combustible codes folded into OTHERS: "
              f"{sorted(unknown_codes)}")

    # Extract the 12 monthly totals from the TOTAL row (if found) in calendar order.
    total_per_month = None
    if total_row is not None:
        total_per_month = []
        for j in range(12):
            col = month_cols[j]
            v = total_row[col] if col < len(total_row) else None
            total_per_month.append(float(v) if isinstance(v, (int, float)) else 0.0)

    return fuel_totals, total_per_month, present_cols


def parse_workbook(wb_bytes: bytes, year: int, variant: str = "Whole") -> dict[str, dict]:
    """Parse the given variant's sheets into per-period CSV rows.

    Returns ``{period: row_dict}`` for every month that has at least one
    non-zero fuel value. The workbook's ``COMPILADO YYYY`` header is
    cross-checked against ``year`` — mismatch is a hard fail.
    """
    target_sheets = VARIANT_CONFIG[variant]["sheets"]
    wb = openpyxl.load_workbook(io.BytesIO(wb_bytes), data_only=True)

    # Validate the workbook year. Layouts seen so far: "COMPILADO YYYY" in one
    # cell (early 2026), "Informe Compilado" + " Año 2024" split across two rows
    # (2024), "Reporte Mensual Ventas Unificada YYYY" (since July 2026) and
    # "PLANILLA COMPILADO YYYY" (December 2026). We scan all cells in the
    # first 10 rows for (a) a cell containing any known title marker and
    # (b) a cell containing a 4-digit year, independently. The title is a
    # workbook-level header: since the December 2026 revision only the first
    # sheet (AUTOS) carries it and the other sheets start straight with the
    # column header row, so the variant's own sheet is checked first and the
    # workbook's title sheet is the fallback (see _find_title_header).
    has_title, year_cell = _find_title_header(wb, target_sheets[0])
    if not has_title:
        raise RuntimeError(
            f"Could not find any of {_TITLE_MARKERS} in the first 10 rows — "
            "file may not be a Compilado xlsx"
        )
    if year_cell is None:
        raise RuntimeError(
            "Could not find a year (20xx) in the workbook header — "
            "file may not be a Compilado xlsx"
        )
    if year_cell != year:
        raise RuntimeError(
            f"Workbook header says COMPILADO {year_cell} but --year is {year}. "
            "Refusing to write mismatched data."
        )

    # Sum all sheets for this variant (Whole sums AUTOS + SUV; others have one sheet each).
    combined: dict[str, list[float]] = {col: [0.0] * 12 for col in set(FUEL_MAP.values())}
    combined_present: set[str] = set()
    for sheet_name in target_sheets:
        resolved = _resolve_sheet(wb, sheet_name)
        if resolved != sheet_name:
            print(f"  NOTE: sheet '{sheet_name}' resolved to '{resolved}'")
        ws = wb[resolved]
        per_fuel, sheet_total, present_cols = parse_sheet(ws)
        combined_present |= present_cols

        # Cross-check this sheet's per-fuel sum against its own TOTAL row.
        if sheet_total is not None:
            computed = [sum(per_fuel[f][j] for f in per_fuel) for j in range(12)]
            if computed != sheet_total:
                diffs = [(SPANISH_MONTHS[j], computed[j], sheet_total[j])  # type: ignore[index]
                         for j in range(12) if computed[j] != sheet_total[j]]
                raise RuntimeError(
                    f"Sheet '{sheet_name}' fuel sum != TOTAL row for months {diffs}. "
                    "Parser likely missed rows."
                )
            print(f"  {sheet_name}: per-month totals OK ({sheet_total})")
        else:
            print(f"  NOTE {sheet_name}: no TOTAL row found, skipping per-sheet sanity check")

        for f, vals in per_fuel.items():
            for j in range(12):
                combined[f][j] += vals[j]

    # Fuel columns with zero Combustible rows across every sheet of this
    # workbook (e.g. 2024/2025 Compilados have no "MHEV" code at all) are
    # left out of the CSV row entirely (empty cell) rather than written as
    # 0.0 — "not reported this year" and "reported, value zero" are different
    # facts and the CSV must not conflate them. A column that has at least
    # one row anywhere in the workbook, on any sheet (even if that row's
    # value for a given month is 0), is a reported 0.0 for this variant too:
    # the OMNIBUS sheet having no PHEV row means no PHEV bus was sold.
    missing_cols = set(FUEL_MAP.values()) - (combined_present | _workbook_fuel_presence(wb))

    # Build per-month CSV rows; skip months where all fuel values are zero
    # (future months — ACAU pre-fills the year with zeros).
    rows: dict[str, dict] = {}
    for j in range(12):
        values = {f: combined[f][j] for f in combined}
        if all(v == 0.0 for v in values.values()):
            continue

        period = f"{year}-{j + 1:02d}"
        row = {
            "period": period,
            "time_interval": "monthly",
            "variant": variant,
            "source": "ACAU",
            "BEV":    "" if "BEV"    in missing_cols else values.get("BEV",    0.0),
            "PHEV":   "" if "PHEV"   in missing_cols else values.get("PHEV",   0.0),
            "HEV":    "" if "HEV"    in missing_cols else values.get("HEV",    0.0),
            "PETROL": "" if "PETROL" in missing_cols else values.get("PETROL", 0.0),
            "DIESEL": "" if "DIESEL" in missing_cols else values.get("DIESEL", 0.0),
            "OTHERS": "" if "OTHERS" in missing_cols else values.get("OTHERS", 0.0),
        }
        row["TOTAL"] = sum(v for c, v in row.items()
                            if c in ("BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS")
                            and v != "")
        rows[period] = row

    return rows


# Header names of the brand / model columns (compared lower-cased, accents and
# spaces folded) and the market class of each Combustible code.
MODEL_HEADERS = {
    "brand": ("marca", "marcas", "nombre_marca"),
    "model": ("modelo", "modelos", "nombre_modelo", "modelo_version"),
}
MARKET_CLASS = {"E": "BEV", "PHEV": "PHEV", "H": "HEV", "MHEV": "MHEV",
                "N": "PETROL", "D": "DIESEL"}
TOP_SLUG = "uruguay"
TOP_UNIT = "registrations (brand / model = ACAU Compilado row, AUTOS + SUV)"


def _fold(s) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return "_".join(t.lower().split())


def parse_models(wb_bytes: bytes, year: int) -> dict[str, tuple[dict, int]]:
    """AUTOS + SUV rows → {period: ({(class, brand, model): n}, Whole TOTAL)}
    for every published month. Raises when the brand/model columns cannot be
    found or a month's rows do not add up to the Whole TOTAL."""
    totals = {p: int(r["TOTAL"]) for p, r in parse_workbook(wb_bytes, year, "Whole").items()}
    wb = openpyxl.load_workbook(io.BytesIO(wb_bytes), data_only=True)
    units: dict = {}
    for sheet in VARIANT_CONFIG["Whole"]["sheets"]:
        rows = list(wb[_resolve_sheet(wb, sheet)].iter_rows(values_only=True))
        hdr_idx = next((i for i, row in enumerate(rows[:25])
                        if any(isinstance(c, str) and c.strip() == "Combustible" for c in row)),
                       None)
        if hdr_idx is None:
            raise RuntimeError(f"{sheet}: no 'Combustible' header")
        header = [_fold(c) for c in rows[hdr_idx]]
        cols = {}
        for key, names in MODEL_HEADERS.items():
            cols[key] = next((i for i, h in enumerate(header) if h in names), None)
        if None in cols.values():
            raise RuntimeError(f"{sheet}: brand/model column not found in header "
                               f"{[c for c in rows[hdr_idx] if c is not None]}")
        fuel_col = header.index("combustible")
        month_cols = {}
        for i, c in enumerate(rows[hdr_idx]):
            if isinstance(c, str) and c.strip().lower() in _MONTH_INDEX:
                month_cols[_MONTH_INDEX[c.strip().lower()]] = i
        for row in rows[hdr_idx + 1:]:
            first = row[0]
            if isinstance(first, str) and first.strip().upper() == "TOTAL":
                break
            code = row[fuel_col] if fuel_col < len(row) else None
            if code is None or str(code).strip() == "":
                continue
            cls = MARKET_CLASS.get(str(code).strip().upper(), "OTHERS")
            brand = market_top.clean(row[cols["brand"]])
            model = market_top.strip_brand(brand, market_top.clean(row[cols["model"]]))
            for j, ci in month_cols.items():
                v = row[ci] if ci < len(row) else None
                period = f"{year}-{j + 1:02d}"
                if isinstance(v, (int, float)) and v and period in totals:
                    key = (period, cls, brand, model)
                    units[key] = units.get(key, 0) + int(v)
    by_month = market_top.per_month(units)
    out = {}
    for p, t in totals.items():
        got = sum(by_month.get(p, {}).values())
        if got != t:
            raise RuntimeError(f"{p}: model rows sum to {got}, Whole TOTAL is {t}")
        out[p] = (by_month.get(p, {}), t)
    return out


def refresh_top(wb_bytes: bytes, year: int) -> None:
    months = parse_models(wb_bytes, year)
    print(f"Top brands/models: {len(months)} published months of {year}")
    market_top.refresh_from_store("Uruguay", "ACAU", TOP_UNIT, TOP_SLUG, months)


def upsert_csv(csv_path: str, new_rows: dict[str, dict], source_url: str,
               force: bool) -> tuple[int, int]:
    """Upsert new_rows by period. Returns (added, updated_with_force) counts.

    Without --force, periods already in the CSV are left alone (rule of
    thumb in this project: don't silently re-write historical rows). With
    --force, every period in new_rows is overwritten.

    The existing file's line-ending convention is detected and preserved
    (data/Uruguay.csv on disk is CRLF; rewriting it as LF on the first
    ingest would otherwise produce a noisy diff of every row — same
    gotcha as data/Japan.csv).
    """
    existing: dict[str, dict] = {}
    line_ending = "\n"
    if Path(csv_path).exists():
        with open(csv_path, "rb") as fb:
            head = fb.read(4096)
        if b"\r\n" in head:
            line_ending = "\r\n"
        with open(csv_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                existing[r["period"]] = r

    added = updated = 0
    for period, new_row in sorted(new_rows.items()):
        new_row["notes"] = source_url
        if period not in existing:
            existing[period] = new_row
            added += 1
            print(f"  + {period}")
        elif force:
            existing[period] = {**existing[period], **new_row}
            updated += 1
            print(f"  ~ {period} (--force)")
        else:
            print(f"  = {period} (already present, skipping)")

    if added == 0 and updated == 0:
        return 0, 0

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator=line_ending)
        writer.writeheader()
        for p in sorted(existing.keys()):
            writer.writerow(existing[p])
    return added, updated


def latest_period(csv_path: str) -> str | None:
    if not Path(csv_path).exists():
        return None
    with open(csv_path, newline="", encoding="utf-8") as f:
        periods = [row["period"] for row in csv.DictReader(f)]
    return max(periods) if periods else None


def previous_month(today: date) -> tuple[int, int]:
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int,
                        help="Compilado year to fetch (default: previous month's year)")
    parser.add_argument("--url", help="Direct Compilado xlsx URL or local path")
    parser.add_argument("--variant", choices=["whole", "vans", "hdv", "buses", "all"],
                        default="all", help="Which variant(s) to fetch (default: all).")
    parser.add_argument("--force", action="store_true",
                        help="Re-process periods that already exist in the CSV")
    args = parser.parse_args()

    aliases = {"whole": "Whole", "vans": "Vans", "hdv": "HDV", "buses": "Buses"}
    targets = list(VARIANT_CONFIG) if args.variant == "all" else [aliases[args.variant]]

    # target_period drives the self-throttle and the publication gate.
    # We derive the month from "previous calendar month" but use the *fetched
    # year* (args.year if given, otherwise today's previous-month year) so that
    # --year 2025 checks for "2025-05" rather than "2026-05" — without this,
    # --year for a past year would silently no-op because the self-throttle
    # would see a 2026 row already present, and the gate would fail to find a
    # 2026 period in a 2025 workbook.
    today = date.today()
    _default_year, target_month = previous_month(today)
    year = args.year or _default_year
    target_period = f"{year}-{target_month:02d}"
    print(f"Today: {today}. Target month: {target_period}. Fetching Compilado {year}.")

    if not args.force:
        pending = []
        for v in targets:
            latest = latest_period(VARIANT_CONFIG[v]["csv"])
            if latest and latest >= target_period:
                print(f"[{v}] Latest period in CSV is {latest} ≥ {target_period} — skipping.")
            else:
                pending.append(v)
        targets = pending
        whole_latest = latest_period(VARIANT_CONFIG["Whole"]["csv"])
        top_current = (whole_latest is None or market_top.top_is_current(
            market_top.MARKET_DIR / f"{TOP_SLUG}_top.json", whole_latest))
        if not targets and top_current:
            print("All requested variants are current; nothing to do.")
            return 0
        if not targets:
            print("Data is current; refreshing the top brands/models only.")

    url = args.url
    if not url:
        try:
            url = find_compilado_url(year)
            print(f"Found: {url}")
        except (requests.HTTPError, requests.ConnectionError) as e:
            print(f"Could not reach {ACAU_HOME}: {e}. "
                  "Pass --url manually or retry later.")
            return 0

    xlsx_bytes = load_bytes(url)

    # Use the Whole (AUTOS+SUV) series as the publication gate: ACAU pre-fills the
    # entire calendar year with zeros and overwrites month-by-month, so if the
    # canonical passenger-car data isn't published for target_period yet, the
    # commercial sheets won't be either.
    gate_rows: dict | None = None
    if not args.force:
        gate_rows = parse_workbook(xlsx_bytes, year, "Whole")
        if not gate_rows:
            print("No published months found in the workbook (all-zero). "
                  "Will retry on next scheduled run.")
            return 0
        if target_period not in gate_rows:
            print(f"Target month {target_period} not yet present in the file "
                  f"(latest published: {max(gate_rows.keys())}). Will retry tomorrow.")
            return 0

    for variant in targets:
        # Reuse the gate parse for Whole to avoid parsing AUTOS+SUV twice.
        new_rows = gate_rows if (variant == "Whole" and gate_rows is not None) \
            else parse_workbook(xlsx_bytes, year, variant)
        if not new_rows:
            print(f"[{variant}] No published months found; skipping.")
            continue
        cfg = VARIANT_CONFIG[variant]
        added, updated = upsert_csv(cfg["csv"], new_rows, url, args.force)
        print(f"[{variant}] {added} added, {updated} updated → {cfg['csv']}")

    market_top.guarded(refresh_top, xlsx_bytes, year)
    return 0


if __name__ == "__main__":
    sys.exit(main())
