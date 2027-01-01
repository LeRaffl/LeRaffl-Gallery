#!/usr/bin/env python3
"""
Fetch Austria first-registration data from Statistik Austria's .ods
publications and upsert per-variant CSVs under data/.

Usage
-----
    python scripts/fetch_austria.py [--variant {whole,hdv,vans,resale,all}]
                                    [--year YYYY] [--force]

Network / reaching the source
-----------------------------
Statistik Austria blocks datacenter/Azure IP ranges, so GitHub-hosted runners
cannot reach www.statistik.at directly (connections time out). Two ways to
route around it (see ``_configure_network``):

  * ``AUSTRIA_FETCH_RELAY`` — base URL of a fetch relay that prepends to the
    target, e.g. the project's Cloudflare Worker:
    ``https://<worker-host>/fetch?url=``. The runner then talks only to
    Cloudflare (a non-blocked IP), which fetches the .ods on its behalf and
    streams the raw bytes back. ``AUSTRIA_RELAY_TOKEN`` (if set) is sent as the
    ``X-Relay-Token`` header. Preferred — reuses existing infra, no extra cost.
  * ``AUSTRIA_PROXY`` — a real http(s):// or socks5:// proxy URL. Fallback for
    when the relay's egress IP is also blocked.

Locally, on an unblocked network, neither is needed.

Output files
------------
    data/Austria.csv          <- variant=Whole (Pkw Klasse M1, new registrations)
    data/Austria_HDV.csv      <- variant=HDV   (Lkw N2 + N3 + Sattelzugfahrzeuge)
    data/Austria_Vans.csv     <- variant=Vans  (Lkw N1, ≤ 3.5 t)
    data/Austria_Resale.csv   <- variant=Resale (Pkw Gebrauchtzulassungen: every
                                 registration of a used car - mostly changes of
                                 owner within Austria, plus used imports; the
                                 source has no split, so this is not the
                                 used-imports `Used` of other countries)

Sources
-------
Listing pages:
  https://www.statistik.at/statistiken/tourismus-und-verkehr/fahrzeuge/kfz-neuzulassungen
  https://www.statistik.at/statistiken/tourismus-und-verkehr/fahrzeuge/kfz-gebrauchtzulassungen

Two .ods file families are used (paths under /fileadmin/pages/77/):
  DE2 — "Fahrzeug-Neuzulassungen", one sheet per month. Used for Whole only.
        Tabelle 2 = "Pkw-Neuzulassungen nach Kraftstoffart" with explicit
        "darunter Plug-In" rows that let us split PHEV vs HEV.
        Filenames:  DE2_NeuzulassungenFahrzeugeJaennerBis<Month><YYYY>.ods
                    NeuzulassungenFahrzeugeJaennerBisDezember<YYYY>.ods
  DE3 — "Kfz-Neuzulassungen nach Bundesland und Kraftstoffart", vehicle class
        × fuel column matrix. Two layouts:
          DE3 monthly: per-month sheets (available 2025-01 onward).
                       Filenames: (DE3_)?NeuzulassungenKraftfahrzeugeBundesland
                                  KraftstoffartEnergiequelleJaennerBis<M><Y>.ods
          DE3 annual : single year sheet, used as fallback for years before
                       monthly cumulative files appeared (only 2024 currently).
                       Filename: NeuzulassungenKraftfahrzeugeBundeslandKraftstoff
                                 artEnergiequelle<YYYY>.ods
  GE2 — "Fahrzeug-Gebrauchtzulassungen" (used registrations), listed on the
        kfz-gebrauchtzulassungen page. Same shape as DE2: one sheet per month,
        Tabelle 2 = "Pkw-Gebrauchtzulassungen nach Kraftstoffart bzw.
        Energiequelle" with explicit "darunter Plug-In" rows (PHEV/HEV split).
        Row labels differ slightly from DE2 ("Benzin inkl. Flex-Fuel" instead
        of "Benzin", footnote markers on the Plug-In rows), so GE2 rows are
        matched on normalised labels rather than exact strings.
        Filenames vary by publication era (see FILE_RE_GE2):
                    kfz-gebrauchtzulassungen_jaenner_bis_<month>_<yyyy>.ods  (2019-21)
                    GebrauchtzulassungenFahrzeugeJaennerBis<Month><YYYY>.ods (2022-23)
                    KfzGebrauchtzulassungenJaennerBis<Month><YYYY>.ods       (2024-)

Canonical-column mapping
------------------------
Whole (DE2 Pkw Tabelle 2) / Resale (GE2 Pkw Tabelle 2, same math on
"Benzin inkl. Flex-Fuel" instead of "Benzin"):
    BEV     <- Elektro
    PHEV    <- "darunter Plug-In" (Benzin/Elektro) + (Diesel/Elektro)
    HEV     <- (Benzin/Elektro hybrid − Plug-In) + (Diesel/Elektro hybrid − Plug-In)
    PETROL  <- Benzin
    DIESEL  <- Diesel
    OTHERS  <- Pkw insgesamt − Σ above  (sweeps Erdgas / LPG / Wasserstoff)

HDV / Vans (DE3 vehicle-class rows):
    BEV     <- Elektro
    PHEV    <- ""  (DE3 has no Plug-In subsplit for Lkw rows)
    HEV     <- Benzin/Elektro (hybrid) + Diesel/Elektro (hybrid)
               (lumped: source publishes PHEV + HEV + MHEV together for Lkw;
                we put the lump under HEV, leave PHEV blank — same shape as
                Finland's HEV-blank convention, mirrored.)
    PETROL  <- Benzin
    DIESEL  <- Diesel
    OTHERS  <- Erdgas + Flüssiggas + bivalent + Wasserstoff
    TOTAL   <- sum of the canonical columns above

Backfill scope
--------------
Whole: existing data/Austria.csv (manually extracted 2012-01 onward) is
authoritative; this script just keeps it current.
HDV / Vans: no prior CSV. Statistik Austria's per-month Kraftstoff×Klasse
publication only exists from 2025-01 onward, so the backfill envelope is:
  2024            -> single annual row (time_interval=annual, period=2024)
  2025 / 2026 ... -> monthly rows
Pre-2024 monthly LKW × fuel is not published.
Resale: no prior CSV. On the first run every cumulative GE2 file found on the
kfz-gebrauchtzulassungen listing page is backfilled (monthly rows); thereafter
only the current year is refreshed, same as HDV/Vans.

Schedule
--------
.github/workflows/fetch-austria.yml runs daily on the 8th-22nd at 09:25 UTC.
Statistik Austria publishes the previous month's cumulative file around the
10th-14th of the month at 07-09 UTC; 09:25 UTC sits just after that window.
Per-variant early-exit makes runs no-ops once the previous month is in the CSV.
"""
import argparse
import csv
import io
import os
import sys
import re
import socket
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_top  # noqa: E402
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# GitHub Actions runners sometimes lack IPv6 routing even though the OS has
# AAAA records, causing immediate "Network is unreachable" (ENETUNREACH).
# Force IPv4 globally so urllib3 never attempts an IPv6 socket.
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_only(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)


socket.getaddrinfo = _ipv4_only

LISTING_URL = (
    "https://www.statistik.at/statistiken/tourismus-und-verkehr/"
    "fahrzeuge/kfz-neuzulassungen"
)
LISTING_URL_USED = (
    "https://www.statistik.at/statistiken/tourismus-und-verkehr/"
    "fahrzeuge/kfz-gebrauchtzulassungen"
)
FILE_BASE = "https://www.statistik.at"
SOURCE = "Statistik Austria"

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS", "TOTAL", "notes",
]

# Sheet name (proper German) -> month number. Cumulative-month sheets
# (e.g. "Jänner-April") and aggregate sheets do not match and are skipped.
MONTH_NAMES = {
    "Jänner": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6,
    "Juli": 7, "August": 8, "September": 9, "Oktober": 10, "November": 11, "Dezember": 12,
}

# URL month-name (ASCII) -> month number. Used to rank cumulative files when
# multiple coexist for a year (we always pick the file covering the most months).
URL_MONTH_NAMES = {
    "Jaenner": 1, "Februar": 2, "Maerz": 3, "April": 4, "Mai": 5, "Juni": 6,
    "Juli": 7, "August": 8, "September": 9, "Oktober": 10, "November": 11, "Dezember": 12,
}

# GE2 (used registrations) Tabelle-2 rows are matched on *normalised* labels:
# whitespace stripped, dashes unified, trailing footnote markers removed,
# lowercased. The source varies "Benzin" vs "Benzin inkl. Flex-Fuel" and tacks
# footnote digits onto the Plug-In rows, so exact matching would be brittle.
def _norm_label(s: str) -> str:
    s = str(s).replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", "", s).lower()
    return re.sub(r"[0-9¹²³⁰-⁹]+$", "", s)


# Canonical key -> accepted normalised GE2 row labels (first match wins).
GE2_LABELS = {
    "PETROL": ("benzininkl.flex-fuel", "benzin"),
    "DIESEL": ("diesel",),
    "BEV":    ("elektro",),
    "HYB_B":  ("benzin/elektro(hybrid)",),
    "PLG_B":  ("darunterbenzin/elektro(hybrid)-plug-in",),
    "HYB_D":  ("diesel/elektro(hybrid)",),
    "PLG_D":  ("darunterdiesel/elektro(hybrid)-plug-in",),
    "TOTAL":  ("pkwinsgesamt",),
}

# DE2 Tabelle-2 row labels (exact, including en-dash U+2013 in "Plug-In" rows).
L_BENZIN = "Benzin"
L_DIESEL = "Diesel"
L_ELEKTRO = "Elektro"
L_HYB_B  = "Benzin/Elektro (hybrid)"
L_PLG_B  = "darunter Benzin/Elektro (hybrid) – Plug-In"
L_HYB_D  = "Diesel/Elektro (hybrid)"
L_PLG_D  = "darunter Diesel/Elektro (hybrid) – Plug-In"
L_TOTAL  = "Pkw insgesamt"

# DE3 fuel-column header -> canonical column. Statistik Austria varies
# whitespace and small wording across files ("Benzin" vs "Benzin inkl.Flex-Fuel",
# "Wasserstoff (Brennstoffzelle)" with or without the space). We normalise by
# stripping all whitespace and lowercasing before lookup, so the keys here are
# the normalised forms.
def _norm_fuel(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()

_DE3_FUEL_RAW = {
    "Benzin":                          "PETROL",
    "Benzin inkl.Flex-Fuel":           "PETROL",
    "Benzin inkl. Flex-Fuel":          "PETROL",
    "Diesel":                          "DIESEL",
    "Elektro":                         "BEV",
    "Benzin/Elektro (hybrid)":         "HEV",
    "Diesel/Elektro (hybrid)":         "HEV",
    "Erdgas":                          "OTHERS",
    "Flüssiggas":                      "OTHERS",
    "Benzin/Erdgas (bivalent)":        "OTHERS",
    "Benzin/Flüssiggas (bivalent)":    "OTHERS",
    "Wasserstoff (Brennstoffzelle)":   "OTHERS",
}
DE3_FUEL_TO_COL = {_norm_fuel(k): v for k, v in _DE3_FUEL_RAW.items()}

# Variant configuration. file_kinds lists the source families to fetch,
# in order of preference for any given year. classes is the set of DE3
# vehicle-class row labels to sum (None for Whole, which uses DE2 Pkw rows).
VARIANT_CONFIG = {
    "Whole": {
        "csv": "data/Austria.csv",
        "file_kinds": ["de2"],
        "classes": None,
    },
    "HDV": {
        "csv": "data/Austria_HDV.csv",
        "file_kinds": ["de3_monthly", "de3_annual"],
        "classes": frozenset({
            "Lastkraftwagen Klasse N2",
            "Lastkraftwagen Klasse N3",
            "Sattelzugfahrzeuge",
        }),
    },
    "Vans": {
        "csv": "data/Austria_Vans.csv",
        "file_kinds": ["de3_monthly", "de3_annual"],
        "classes": frozenset({"Lastkraftwagen Klasse N1"}),
    },
    # Pkw-Gebrauchtzulassungen. Until 2026-10 this was the "Used" variant; it is
    # `Resale` (owner changes + imports, no split published), see 09-glossary.
    "Resale": {
        "csv": "data/Austria_Resale.csv",
        "file_kinds": ["ge2"],
        "classes": None,
    },
}

# Filename regexes (all anchored under /fileadmin/pages/77/).
#
# The table-number prefix is optional and its separator is `_+`, not `_`:
# the July 2026 DE2 upload is spelled "DE2__Neuzulassungen…" with a double
# underscore. Pinning a single one silently dropped the whole 2026 DE2 family
# (the listing only carries the newest cumulative file per year), so the Whole
# variant reported "no source files available for year 2026".
FILE_RE_DE2 = re.compile(
    r"/fileadmin/pages/77/(?:DE\d+_+)?"
    r"NeuzulassungenFahrzeugeJaennerBis([A-Za-z]+)(\d{4})\.ods"
)
FILE_RE_DE3_MONTHLY = re.compile(
    r"/fileadmin/pages/77/(?:DE\d+_+)?"
    r"NeuzulassungenKraftfahrzeugeBundeslandKraftstoffartEnergiequelle"
    r"JaennerBis([A-Za-z]+)(\d{4})\.ods"
)
FILE_RE_DE3_ANNUAL = re.compile(
    r"/fileadmin/pages/77/(?:DE\d+_+)?"
    r"NeuzulassungenKraftfahrzeugeBundeslandKraftstoffartEnergiequelle(\d{4})\.ods"
)
# GE2 used-registration cumulative files live on the kfz-gebrauchtzulassungen
# page (a different /fileadmin/pages/<id>/ than 77, so the page id is not
# pinned). Three spellings observed across publication eras:
#   2019-2021: kfz-gebrauchtzulassungen_jaenner_bis_dezember_<yyyy>.ods (legacy)
#   2022-2023: GebrauchtzulassungenFahrzeugeJaennerBis<Month><YYYY>.ods
#   2024-    : KfzGebrauchtzulassungenJaennerBis<Month><YYYY>.ods
#              (2025 even spells it "Jaennerbis" — lowercase b)
# The page also lists a Bundesland × Kraftstoff matrix family
# (Kfz-Gebrauchtzulassungen...Bundesland...Energiequelle...), which has a
# different layout — the lookahead excludes it.
FILE_RE_GE2 = re.compile(
    r"/fileadmin/pages/\d+/(?:GE\d+_+)?"
    r"(?:Kfz-?)?Gebrauchtzulassungen(?![^/]*Bundesland)[A-Za-z]*"
    r"Jaenner[Bb]is([A-Za-z]+)(\d{4})\.ods"
)
FILE_RE_GE2_LEGACY = re.compile(
    r"/fileadmin/pages/\d+/"
    r"kfz-gebrauchtzulassungen_jaenner_bis_([a-z]+)_(\d{4})\.ods"
)

TNS = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
ONS = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
PNS = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


# ---------------------------------------------------------------------------
# URL discovery
# ---------------------------------------------------------------------------

def discover_file_urls(session: requests.Session) -> dict[tuple[str, int], str]:
    """Return {(kind, year): absolute_url}.

    kind ∈ {"de2", "de3_monthly", "de3_annual"}. For DE2 and DE3-monthly we
    keep, per year, the file covering the most months (highest URL month);
    DE3-annual yields one entry per year.
    """
    r = _get(session, LISTING_URL, timeout=(20, 60))
    r.raise_for_status()
    text = r.text

    best: dict[tuple[str, int], tuple[int, str]] = {}

    def consider(kind: str, year: int, month_idx: int, path: str) -> None:
        key = (kind, year)
        prev = best.get(key)
        if prev is None or month_idx > prev[0]:
            best[key] = (month_idx, FILE_BASE + path)

    for m in FILE_RE_DE2.finditer(text):
        idx = URL_MONTH_NAMES.get(m.group(1))
        if idx is None:
            print(f"[discover] WARNING: unknown DE2 URL month {m.group(1)!r}")
            continue
        consider("de2", int(m.group(2)), idx, m.group(0))

    for m in FILE_RE_DE3_MONTHLY.finditer(text):
        idx = URL_MONTH_NAMES.get(m.group(1))
        if idx is None:
            print(f"[discover] WARNING: unknown DE3 URL month {m.group(1)!r}")
            continue
        consider("de3_monthly", int(m.group(2)), idx, m.group(0))

    for m in FILE_RE_DE3_ANNUAL.finditer(text):
        # Skip if this URL also matched the DE3-monthly pattern (it ends with
        # ...JaennerBis<Month><Year>.ods); the annual regex is the loose superset.
        if FILE_RE_DE3_MONTHLY.fullmatch(m.group(0)):
            continue
        consider("de3_annual", int(m.group(1)), 0, m.group(0))

    # Diagnostic (mirrors discover_used_file_urls): surface every .ods link on
    # the page that none of the three regexes claimed, so a renamed file family
    # shows up in the logs instead of silently degrading to "no source files
    # available for year <Y>".
    matched_paths = {url[len(FILE_BASE):] for _, url in best.values()}
    all_ods = set(re.findall(r"/fileadmin/pages/\d+/[^\"'\s]+\.ods", text))
    unmatched = sorted(p for p in all_ods if p not in matched_paths)
    print(f"[discover] matched: {sorted(best)}")
    if unmatched:
        print(f"[discover] NOTE: unmatched .ods links on {LISTING_URL}: {unmatched}")

    return {k: url for k, (_, url) in best.items()}


def discover_used_file_urls(session: requests.Session) -> dict[tuple[str, int], str]:
    """Return {("ge2", year): absolute_url} from the used-registrations page.

    Like DE2, GE2 files are cumulative ("Jänner bis <Month>"), so per year we
    keep the file covering the most months. CamelCase and legacy snake_case
    filenames are both considered.
    """
    r = _get(session, LISTING_URL_USED, timeout=(20, 60))
    r.raise_for_status()
    text = r.text

    best: dict[int, tuple[int, str]] = {}
    lower_months = {k.lower(): v for k, v in URL_MONTH_NAMES.items()}

    for regex, months in ((FILE_RE_GE2, URL_MONTH_NAMES),
                          (FILE_RE_GE2_LEGACY, lower_months)):
        for m in regex.finditer(text):
            idx = months.get(m.group(1))
            if idx is None:
                print(f"[discover] WARNING: unknown GE2 URL month {m.group(1)!r}")
                continue
            year = int(m.group(2))
            prev = best.get(year)
            if prev is None or idx > prev[0]:
                best[year] = (idx, FILE_BASE + m.group(0))

    # Diagnostic: surface any Gebraucht-looking .ods links the regexes did NOT
    # match, so a renamed file family shows up in the logs instead of silently
    # limiting the year coverage.
    matched_paths = {url[len(FILE_BASE):] for _, url in best.values()}
    all_ods = set(re.findall(r"/fileadmin/pages/\d+/[^\"'\s]+\.ods", text))
    unmatched = sorted(
        p for p in all_ods
        if "ebraucht" in p.lower()
        and p not in matched_paths
        and not (FILE_RE_GE2.fullmatch(p) or FILE_RE_GE2_LEGACY.fullmatch(p))
    )
    if unmatched:
        print(f"[discover] NOTE: unmatched Gebraucht .ods links: {unmatched}")
    if not best:
        print("[discover] WARNING: no GE2 files matched on the used-registrations "
              f"page; .ods links present: {sorted(all_ods)[:20]}")

    return {("ge2", y): url for y, (_, url) in best.items()}


def fetch_ods(url: str, session: requests.Session, cache: dict) -> bytes:
    if url in cache:
        return cache[url]
    print(f"[fetch] {url}")
    r = _get(session, url, timeout=(20, 120))
    r.raise_for_status()
    cache[url] = r.content
    return r.content


# ---------------------------------------------------------------------------
# ODS / XML helpers
# ---------------------------------------------------------------------------

def _row_cells(row: ET.Element) -> list[str]:
    """Return raw cell values for a row, expanding number-columns-repeated up to 3."""
    out: list[str] = []
    for c in row.findall(f"{TNS}table-cell"):
        rep = int(c.get(f"{TNS}number-columns-repeated", "1") or "1")
        v = c.get(f"{ONS}value")
        if v is None:
            v = "".join(t.text or "" for t in c.iter(f"{PNS}p"))
        for _ in range(min(rep, 3)):
            out.append(v)
    return out


def _to_float(v: str) -> float:
    """Convert cell text to float; '' / '-' / non-numeric → 0.0."""
    if v is None:
        return 0.0
    s = str(v).strip()
    if not s or s == "-":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _open_xml(content: bytes) -> ET.Element:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        return ET.fromstring(z.read("content.xml"))


# ---------------------------------------------------------------------------
# DE2 parser (Whole)
# ---------------------------------------------------------------------------

def _parse_de2_sheet_tab2(sheet: ET.Element) -> dict[str, float]:
    """Read DE2 Pkw 'Tabelle 2: ... nach Kraftstoffart' rows.

    Returns {row_label: column-B value} for rows between the Tabelle-2 header
    and the source-footnote (`Q:`) / next-table marker.
    """
    found: dict[str, float] = {}
    in_tab2 = False
    for r in sheet.findall(f"{TNS}table-row"):
        cells = _row_cells(r)
        if not cells:
            continue
        label = str(cells[0]).strip()
        if not in_tab2:
            if label.startswith("Tabelle 2") and "Kraftstoffart" in label:
                in_tab2 = True
            continue
        if label.startswith("Q:") or label.startswith("Tabelle 3"):
            break
        if len(cells) < 2:
            continue
        try:
            found[label] = float(cells[1])
        except (ValueError, TypeError):
            continue
    return found


def probe_de2_tables(sheet: ET.Element, name: str) -> None:
    """Log-only probe for a future top-brands table (docs 03 §3.16): list every
    "Tabelle N: …" title of one month sheet and, for any table about makes
    (Marke/Marken), its first rows — so the next change can be written against
    the real layout instead of a guess. Never raises, never writes."""
    try:
        titles, marke_rows, in_marke = [], [], False
        for r in sheet.findall(f"{TNS}table-row"):
            cells = _row_cells(r)
            if not cells:
                continue
            label = str(cells[0]).strip()
            if label.startswith("Tabelle"):
                titles.append(label[:110])
                in_marke = bool(re.match(r"Tabelle (7|14|15)\b", label))
                count = 0
                if in_marke:
                    marke_rows.append(["--", label[:80]])
                continue
            if in_marke and count < 30:
                marke_rows.append([str(c)[:28] for c in cells[:12]])
                count += 1
        print(f"[probe] DE2 {name!r} tables: {titles}")
        for row in marke_rows:
            print(f"[probe]   {row}")
    except Exception as e:  # noqa: BLE001 — a probe must never break the fetch
        print(f"[probe] DE2 table listing failed: {type(e).__name__}: {e}")


def parse_de2(content: bytes, year: int) -> dict[str, dict[str, float]]:
    """Parse a DE2 cumulative-month .ods. Returns {period: canonical-cols}."""
    root = _open_xml(content)
    out: dict[str, dict[str, float]] = {}
    month_sheets = [sh for sh in root.iter(f"{TNS}table")
                    if MONTH_NAMES.get(sh.get(f"{TNS}name", "")) is not None]
    if month_sheets:
        probe_de2_tables(month_sheets[-1], month_sheets[-1].get(f"{TNS}name", ""))
    for sheet in root.iter(f"{TNS}table"):
        sheet_name = sheet.get(f"{TNS}name", "")
        month = MONTH_NAMES.get(sheet_name)
        if month is None:
            continue  # cumulative / helper sheet
        rows = _parse_de2_sheet_tab2(sheet)
        if not rows:
            print(f"[Whole {year}-{month:02d}] WARNING: Tabelle 2 not found in {sheet_name!r}")
            continue
        required = [L_BENZIN, L_DIESEL, L_ELEKTRO, L_HYB_B, L_PLG_B, L_HYB_D, L_PLG_D, L_TOTAL]
        missing = [k for k in required if k not in rows]
        if missing:
            print(f"[Whole {year}-{month:02d}] WARNING: missing {missing} — skipping")
            continue

        petrol = rows[L_BENZIN]
        diesel = rows[L_DIESEL]
        bev    = rows[L_ELEKTRO]
        hyb_b, plg_b = rows[L_HYB_B], rows[L_PLG_B]
        hyb_d, plg_d = rows[L_HYB_D], rows[L_PLG_D]
        total  = rows[L_TOTAL]

        phev = plg_b + plg_d
        hev  = (hyb_b - plg_b) + (hyb_d - plg_d)
        others = total - bev - phev - hev - petrol - diesel
        if -0.5 < others < 0:
            others = 0.0
        if others < 0:
            print(f"[Whole {year}-{month:02d}] WARNING: OTHERS={others:.1f} < 0")

        out[f"{year}-{month:02d}"] = {
            "BEV": bev, "PHEV": phev, "HEV": hev,
            "PETROL": petrol, "DIESEL": diesel,
            "OTHERS": max(0.0, others), "TOTAL": total,
        }
    return out


# ---------------------------------------------------------------------------
# Top BEV brands / types (market/austria_top.json)
# ---------------------------------------------------------------------------
#
# Every DE2 month sheet carries "Tabelle 7: Pkw-Neuzulassungen nach TOP 10
# Marken und Typen mit Elektroantrieb" (the month) and "Tabelle 14: …,
# kumuliert" (January to that month). Each is two blocks — "Marke" (10 rows)
# and "Marke/Type" (10 rows) — each closed by "Sonstige Pkw mit Elektroantrieb"
# (the rest), the second by "Pkw mit Elektroantrieb insgesamt", which equals
# Tabelle 2's Elektro row, i.e. the CSV's BEV. Only BEV is published this way.

TOP_SLUG = "austria"
TOP_UNIT = ("registrations (Statistik Austria top-10 BEV makes and types; "
            "the rest is counted, not ranked)")


def parse_ev_table(sheet: ET.Element, number: int) -> dict | None:
    """Tabelle `number` (7 or 14) of one DE2 month sheet →
    {"brands": {brand: n}, "types": {label: n}, "rest_brands", "rest_types",
     "total"}; None if the sheet has no such table. Raises when a block does
    not add up to the printed total."""
    out = None
    block = None
    for r in sheet.findall(f"{TNS}table-row"):
        cells = _row_cells(r)
        if not cells:
            continue
        label = " ".join(str(cells[0]).split())
        if out is None:
            if re.match(rf"Tabelle {number}:", label) and "Elektroantrieb" in label:
                out = {"brands": {}, "types": {}, "rest_brands": 0, "rest_types": 0,
                       "total": None}
            continue
        if label.startswith("Tabelle ") or label.startswith("Q:"):
            break
        if label == "Marke":
            block = "brands"
            continue
        if label.startswith("Marke/Type"):
            block = "types"
            continue
        if block is None or len(cells) < 2:
            continue
        n = int(_to_float(cells[1]))
        low = label.lower()
        if low.startswith("sonstige"):
            out["rest_" + block] = n
        elif low.startswith("pkw mit elektroantrieb insge"):
            out["total"] = n
        elif label:
            out[block][label] = n
    if out is None:
        return None
    if out["total"] is None:
        raise RuntimeError(f"Tabelle {number}: no 'insgesamt' row")
    for b in ("brands", "types"):
        got = sum(out[b].values()) + out["rest_" + b]
        if got != out["total"]:
            raise RuntimeError(f"Tabelle {number} {b}: {got} != insgesamt {out['total']}")
    return out


def _split_type(label: str, brands: list[str]) -> tuple[str, str]:
    """'BMW X1' -> ('BMW', 'X1') against the table's own make names."""
    s = market_top.clean(label)
    for b in sorted(brands, key=len, reverse=True):
        if s.startswith(b + " "):
            return b, s[len(b) + 1:]
    head, _, rest = s.partition(" ")
    return head, rest or s


def _ev_units(t: dict) -> tuple[dict, dict]:
    """(brand units, type units) in market_top's shape, rest as REST."""
    brands = {("BEV", market_top.clean(b), ""): n for b, n in t["brands"].items()}
    brands[("BEV", market_top.REST, "")] = t["rest_brands"]
    names = [b for (_, b, _) in brands]
    types = {}
    for label, n in t["types"].items():
        b, m = _split_type(label, names)
        types[("BEV", b, m)] = types.get(("BEV", b, m), 0) + n
    types[("BEV", market_top.REST, "")] = t["rest_types"]
    return brands, types


def build_austria_top(content: bytes, year: int) -> dict:
    """Headline = January to the newest month (Tabelle 14 of the newest sheet,
    Statistik Austria's own year-to-date top 10); single months = Tabelle 7 of
    every month sheet of the file. Totals from Tabelle 2."""
    root = _open_xml(content)
    fuels = parse_de2(content, year)
    months_b, months_t, ytd, last = {}, {}, None, None
    for sheet in root.iter(f"{TNS}table"):
        month = MONTH_NAMES.get(sheet.get(f"{TNS}name", ""))
        if month is None:
            continue
        period = f"{year}-{month:02d}"
        t7 = parse_ev_table(sheet, 7)
        if t7 is None or period not in fuels:
            continue
        if t7["total"] != int(fuels[period]["BEV"]):
            raise RuntimeError(f"{period}: Tabelle 7 total {t7['total']} != "
                               f"Tabelle 2 Elektro {fuels[period]['BEV']:.0f}")
        b, t = _ev_units(t7)
        total = int(fuels[period]["TOTAL"])
        months_b[period], months_t[period] = (b, total), (t, total)
        if last is None or period > last:
            last, ytd = period, parse_ev_table(sheet, 14)
    if not months_b or ytd is None:
        raise RuntimeError("no Tabelle 7 / 14 found in the DE2 file")
    top = market_top.build_top_monthly("Austria", SOURCE, last, months_b, TOP_UNIT)
    market_top.splice_models(top, market_top.build_top_monthly(
        "Austria", SOURCE, last, months_t, TOP_UNIT))
    # Headline: the source's exact year-to-date ranking instead of a sum of
    # monthly top-10 lists (a make outside one month's top 10 would be lost).
    yb, yt = _ev_units(ytd)
    ytd_total = sum(months_b[p][1] for p in months_b)
    head = market_top.build_top("Austria", SOURCE, last, yb, ytd_total, TOP_UNIT)
    market_top.splice_models(head, market_top.build_top("Austria", SOURCE, last, yt,
                                                        ytd_total, TOP_UNIT))
    if head["classes"]["BEV"]["units"] != ytd["total"]:
        raise RuntimeError("Tabelle 14 does not add up")
    top["classes"], top["total_registrations"] = head["classes"], ytd_total
    top["window"] = {"from": f"{year}-01", "to": last, "months": len(months_b)}
    return top


def refresh_top(content: bytes, year: int) -> None:
    top = build_austria_top(content, year)
    path = market_top.MARKET_DIR / f"{TOP_SLUG}_top.json"
    market_top.report(top, path, market_top.write_top(top, path))


# ---------------------------------------------------------------------------
# GE2 parser (Resale)
# ---------------------------------------------------------------------------

def parse_ge2(content: bytes, year: int) -> dict[str, dict[str, float]]:
    """Parse a GE2 used-registrations cumulative-month .ods.

    Same sheet layout as DE2 (one sheet per month, Tabelle 2 = Pkw by fuel,
    column B = the month's count), but rows are matched on normalised labels
    because the source writes "Benzin inkl. Flex-Fuel" and puts footnote
    markers on the Plug-In rows. Returns {period: canonical-cols}.
    """
    root = _open_xml(content)
    out: dict[str, dict[str, float]] = {}
    seen_sheets: list[str] = []
    for sheet in root.iter(f"{TNS}table"):
        sheet_name = sheet.get(f"{TNS}name", "")
        seen_sheets.append(sheet_name)
        month = MONTH_NAMES.get(sheet_name)
        if month is None:
            continue  # cumulative / helper sheet
        raw = _parse_de2_sheet_tab2(sheet)
        if not raw:
            print(f"[Resale {year}-{month:02d}] WARNING: Tabelle 2 not found in {sheet_name!r}")
            continue
        norm = {_norm_label(k): v for k, v in raw.items()}

        vals: dict[str, float] = {}
        missing: list[str] = []
        for key, candidates in GE2_LABELS.items():
            for cand in candidates:
                if cand in norm:
                    vals[key] = norm[cand]
                    break
            else:
                missing.append(key)
        if missing:
            print(f"[Resale {year}-{month:02d}] WARNING: missing {missing} "
                  f"(labels seen: {sorted(norm)}) — skipping")
            continue

        phev = vals["PLG_B"] + vals["PLG_D"]
        hev = (vals["HYB_B"] - vals["PLG_B"]) + (vals["HYB_D"] - vals["PLG_D"])
        others = (vals["TOTAL"] - vals["BEV"] - phev - hev
                  - vals["PETROL"] - vals["DIESEL"])
        if -0.5 < others < 0:
            others = 0.0
        if others < 0:
            print(f"[Resale {year}-{month:02d}] WARNING: OTHERS={others:.1f} < 0")

        out[f"{year}-{month:02d}"] = {
            "BEV": vals["BEV"], "PHEV": phev, "HEV": hev,
            "PETROL": vals["PETROL"], "DIESEL": vals["DIESEL"],
            "OTHERS": max(0.0, others), "TOTAL": vals["TOTAL"],
        }
    if not out:
        print(f"[Resale {year}] WARNING: no month sheets parsed; "
              f"sheets in file: {seen_sheets}")
    return out


# ---------------------------------------------------------------------------
# DE3 parser (HDV / Vans)
# ---------------------------------------------------------------------------

def _de3_header_map(rows: list[ET.Element]) -> dict[int, str] | None:
    """Locate the header row and return {col_idx: canonical}."""
    for r in rows:
        cells = _row_cells(r)
        if not cells:
            continue
        labels = [str(c).strip() for c in cells]
        norms = [_norm_fuel(lbl) for lbl in labels]
        # Header is the row containing both "Diesel" and a Benzin-family cell.
        if "diesel" in norms and any(n.startswith("benzin") for n in norms):
            mapping: dict[int, str] = {}
            for i, (lbl, n) in enumerate(zip(labels, norms)):
                if i == 0 or not lbl:
                    continue
                canon = DE3_FUEL_TO_COL.get(n)
                if canon is None:
                    print(f"[discover] WARNING: unknown DE3 fuel column {lbl!r} "
                          f"— bucketing into OTHERS")
                    canon = "OTHERS"
                mapping[i] = canon
            return mapping
    return None


def _sum_de3_classes(
    sheet: ET.Element,
    classes: frozenset[str],
    period_label: str,
) -> dict[str, float] | None:
    rows = sheet.findall(f"{TNS}table-row")
    header = _de3_header_map(rows)
    if header is None:
        return None

    # DE3 sheets list each vehicle class once for the Österreich aggregate, then
    # again per Bundesland (9 federal states). We want only the Österreich-level
    # numbers, so we sum the *first* occurrence of each target class label.
    sums = {"BEV": 0.0, "HEV": 0.0, "PETROL": 0.0, "DIESEL": 0.0, "OTHERS": 0.0}
    matched: set[str] = set()
    for r in rows:
        cells = _row_cells(r)
        if not cells:
            continue
        label = str(cells[0]).strip()
        if label not in classes or label in matched:
            continue
        matched.add(label)
        for col_idx, canon in header.items():
            if col_idx >= len(cells):
                continue
            sums[canon] += _to_float(cells[col_idx])

    missing = classes - matched
    if missing:
        print(f"[{period_label}] WARNING: vehicle classes not found: {sorted(missing)}")
        if not matched:
            return None

    sums["TOTAL"] = sum(sums.values())
    return sums


def parse_de3_monthly(content: bytes, year: int, variant: str,
                      classes: frozenset[str]) -> dict[str, dict[str, float]]:
    """Parse a DE3 cumulative-month .ods. Returns {period: cols}."""
    root = _open_xml(content)
    out: dict[str, dict[str, float]] = {}
    for sheet in root.iter(f"{TNS}table"):
        sheet_name = sheet.get(f"{TNS}name", "")
        month = MONTH_NAMES.get(sheet_name)
        if month is None:
            continue
        period = f"{year}-{month:02d}"
        cols = _sum_de3_classes(sheet, classes, f"{variant} {period}")
        if cols is not None:
            out[period] = cols
    return out


def parse_de3_annual(content: bytes, year: int, variant: str,
                     classes: frozenset[str]) -> dict[str, dict[str, float]]:
    """Parse a DE3 single-sheet annual .ods. Returns {period: cols} (one entry)."""
    root = _open_xml(content)
    # Annual files have a single data sheet whose name is the year (e.g. "2024").
    sheets = list(root.iter(f"{TNS}table"))
    if not sheets:
        return {}
    cols = _sum_de3_classes(sheets[0], classes, f"{variant} {year}")
    if cols is None:
        return {}
    return {str(year): cols}


# ---------------------------------------------------------------------------
# Row assembly & upsert
# ---------------------------------------------------------------------------

def to_csv_rows(parsed: dict[str, dict[str, float]], variant: str,
                time_interval: str) -> dict:
    rows: dict = {}
    for period, cols in parsed.items():
        if cols.get("TOTAL", 0.0) == 0.0:
            continue
        rows[period] = {
            "period": period,
            "time_interval": time_interval,
            "variant": variant,
            "source": SOURCE,
            "BEV":    cols.get("BEV", 0.0),
            "PHEV":   cols.get("PHEV", ""),
            "HEV":    cols.get("HEV", ""),
            "PETROL": cols.get("PETROL", 0.0),
            "DIESEL": cols.get("DIESEL", 0.0),
            "OTHERS": cols.get("OTHERS", 0.0),
            "TOTAL":  cols["TOTAL"],
            "notes":  "",
        }
    return rows


def upsert_csv(csv_path: str, new_rows: dict) -> tuple[int, int]:
    """Upsert by (period, variant). Returns (added, updated). Warns on >50% delta."""
    existing: dict = {}
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing[(row["period"], row["variant"])] = row

    added = updated = 0
    for period, new_row in sorted(new_rows.items()):
        key = (period, new_row["variant"])
        if key not in existing:
            existing[key] = new_row
            added += 1
            print(f"  + {new_row['variant']} {period}")
        else:
            old = existing[key]
            for col in ["BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS", "TOTAL"]:
                try:
                    old_val = float(old.get(col) or 0)
                    new_val = float(new_row.get(col) or 0)
                except (TypeError, ValueError):
                    continue
                if old_val > 100 and abs(new_val - old_val) / old_val > 0.5:
                    print(
                        f"  WARNING {new_row['variant']} {period} {col}: "
                        f"existing={old_val:.0f}, new={new_val:.0f} — diff >50%"
                    )
            if not new_row.get("notes"):
                new_row["notes"] = old.get("notes", "")
            existing[key] = {**old, **new_row}
            updated += 1

    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for key in sorted(existing.keys(), key=lambda k: (k[1], k[0])):
            writer.writerow(existing[key])

    return added, updated


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def previous_month_period() -> str:
    today = date.today()
    if today.month == 1:
        return f"{today.year - 1}-12"
    return f"{today.year}-{today.month - 1:02d}"


def csv_has_period_for_variant(csv_path: str, period: str, variant: str) -> bool:
    if not os.path.exists(csv_path):
        return False
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["period"] == period and row["variant"] == variant:
                return True
    return False


def run_variant(variant: str, urls: dict, session: requests.Session,
                cache: dict, year_filter: int | None) -> tuple[int, int]:
    cfg = VARIANT_CONFIG[variant]
    classes = cfg["classes"]
    csv_path = cfg["csv"]
    total_added = total_updated = 0

    # Collect (kind, year, url) the variant cares about, deduping by year so
    # that — when both DE3 monthly and annual exist for the same year — the
    # monthly file wins (it's listed first in file_kinds).
    by_year: dict[int, tuple[str, str]] = {}
    for kind in cfg["file_kinds"]:
        for (k, y), url in urls.items():
            if k != kind:
                continue
            if year_filter is not None and y != year_filter:
                continue
            by_year.setdefault(y, (kind, url))

    if not by_year:
        print(f"[{variant}] no source files available "
              f"{'for year ' + str(year_filter) if year_filter else ''}")
        return (0, 0)

    for year in sorted(by_year):
        kind, url = by_year[year]
        content = fetch_ods(url, session, cache)
        if kind == "de2":
            parsed = parse_de2(content, year)
            interval = "monthly"
            if year == max(y for (k, y) in urls if k == "de2"):
                market_top.guarded(refresh_top, content, year)
        elif kind == "ge2":
            parsed = parse_ge2(content, year)
            interval = "monthly"
        elif kind == "de3_monthly":
            parsed = parse_de3_monthly(content, year, variant, classes)
            interval = "monthly"
        elif kind == "de3_annual":
            parsed = parse_de3_annual(content, year, variant, classes)
            interval = "annual"
        else:
            raise RuntimeError(f"unknown file kind {kind!r}")

        rows = to_csv_rows(parsed, variant, interval)
        if not rows:
            print(f"[{variant} {year}] no rows from {url}")
            continue
        print(f"[{variant} {year}] parsed {len(rows)} row(s) "
              f"({min(rows)} .. {max(rows)}) from {kind}")
        added, updated = upsert_csv(csv_path, rows)
        total_added += added
        total_updated += updated

    print(f"[{variant}] {total_added} added, {total_updated} updated -> {csv_path}")
    return total_added, total_updated


def _configure_network(session: requests.Session) -> None:
    """Configure how the session reaches Statistik Austria.

    Statistik Austria silently drops connections from datacenter/Azure IP
    ranges, so GitHub-hosted runners can't reach www.statistik.at directly.
    Precedence:

    1. ``AUSTRIA_FETCH_RELAY`` — a fetch-relay base URL that the target gets
       appended to (url-encoded), e.g. the project's Cloudflare Worker
       ``https://<worker-host>/fetch?url=``. Requests then go to Cloudflare
       (a non-blocked IP), which fetches the .ods and streams raw bytes back.
       ``AUSTRIA_RELAY_TOKEN`` (optional) is sent as the ``X-Relay-Token``
       header so the relay isn't an open proxy. ``relay_base`` is stashed on
       the session and applied by ``_get``.
    2. ``AUSTRIA_PROXY`` — a real ``http(s)://`` / ``socks5://`` proxy URL
       (credentials allowed as ``scheme://user:pass@host:port``). Used when a
       relay's egress IP is also blocked.
    3. Neither set → direct connection (works only on unblocked networks).
    """
    session.relay_base = None  # type: ignore[attr-defined]

    relay = os.environ.get("AUSTRIA_FETCH_RELAY", "").strip()
    if relay:
        session.relay_base = relay  # type: ignore[attr-defined]
        token = os.environ.get("AUSTRIA_RELAY_TOKEN", "").strip()
        if token:
            session.headers["X-Relay-Token"] = token
        masked = re.sub(r"//[^/]+", "//<host>", relay, count=1)
        print(f"[net] routing via AUSTRIA_FETCH_RELAY = {masked}"
              f" (token {'set' if token else 'not set'})")
        return

    proxy = os.environ.get("AUSTRIA_PROXY", "").strip()
    if proxy:
        session.proxies.update({"http": proxy, "https": proxy})
        masked = re.sub(r"//[^@/]+@", "//***@", proxy)
        print(f"[net] routing via AUSTRIA_PROXY = {masked}")
    elif os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        print("[net] using HTTPS_PROXY from environment")
    else:
        print("[net] WARNING: no relay/proxy set; connecting directly. This "
              "will fail on networks blocked by Statistik Austria (e.g. GitHub-"
              "hosted runners). Set AUSTRIA_FETCH_RELAY or AUSTRIA_PROXY.")


def _get(session: requests.Session, url: str, **kwargs):
    """session.get that routes through the relay base when one is configured."""
    base = getattr(session, "relay_base", None)
    if base:
        url = base + quote(url, safe="")
    return session.get(url, **kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--variant", choices=["whole", "hdv", "vans", "resale", "all"], default="all",
        help="Variant to fetch (default: all).",
    )
    parser.add_argument(
        "--year", type=int, default=None,
        help="Refetch only this year (default: current year + any historic "
             "files the variant needs that aren't already in its CSV).",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Skip the 'already current' early-exit check.",
    )
    parser.add_argument(
        "--probe", action="store_true",
        help="Download the newest DE2 file, log its table titles "
             "(probe_de2_tables) and exit — never writes.",
    )
    args = parser.parse_args()

    aliases = {"whole": "Whole", "hdv": "HDV", "vans": "Vans", "resale": "Resale"}
    targets = list(aliases.values()) if args.variant == "all" else [aliases[args.variant]]

    if not args.force and args.year is None and not args.probe:
        prev = previous_month_period()
        skip = [v for v in targets
                if csv_has_period_for_variant(VARIANT_CONFIG[v]["csv"], prev, v)]
        for v in skip:
            print(f"[{v}] CSV already has {prev}; skipping (use --force to re-fetch).")
        targets = [v for v in targets if v not in skip]
        top_stale = ("Whole" in skip and not market_top.top_is_current(
            market_top.MARKET_DIR / f"{TOP_SLUG}_top.json", prev))
        if not targets and not top_stale:
            print("All requested variants are current; nothing to do.")
            return
        if not targets:
            print("Data is current; refreshing the top BEV makes/types only.")
            args.probe_top_only = True

    session = requests.Session()
    session.headers.update({"User-Agent": "LeRaffl-Gallery/austria-fetch"})
    _configure_network(session)
    _retry = Retry(
        total=5,
        connect=5,
        read=3,
        backoff_factor=3,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    _adapter = HTTPAdapter(max_retries=_retry)
    session.mount("https://", _adapter)
    session.mount("http://", _adapter)
    # The new-registrations listing feeds Whole/HDV/Vans; the used-registrations
    # listing feeds Resale. Only fetch the pages the requested variants need.
    if getattr(args, "probe_top_only", False):
        de2 = sorted((y, u) for (k, y), u in discover_file_urls(session).items() if k == "de2")
        if de2:
            market_top.guarded(refresh_top, fetch_ods(de2[-1][1], session, {}), de2[-1][0])
        return
    if args.probe:
        de2 = sorted((y, u) for (k, y), u in discover_file_urls(session).items() if k == "de2")
        if not de2:
            raise RuntimeError("probe: no DE2 file on the listing page")
        year, url = de2[-1]
        print(f"[probe] DE2 {year}: {url}")
        parse_de2(fetch_ods(url, session, {}), year)
        return
    urls: dict[tuple[str, int], str] = {}
    if any(v != "Resale" for v in targets):
        urls.update(discover_file_urls(session))
    if "Resale" in targets:
        urls.update(discover_used_file_urls(session))
    if not urls:
        raise RuntimeError("No source files found on listing page(s).")

    # year_filter behaviour:
    #   --year given        -> only that year, for every variant
    #   default (no --year) -> year of the previous month for Whole (already-backfilled CSV);
    #                          all available years for HDV/Vans/Resale the first
    #                          time (subsequent runs early-exit). After first
    #                          backfill, year_filter=current keeps reruns fast.
    cache: dict = {}
    # The year of the month we wait for: in January that is December's year.
    current_year = int(previous_month_period()[:4])
    for variant in targets:
        if args.year is not None:
            yf = args.year
        elif variant == "Whole":
            yf = current_year
        else:
            # HDV/Vans/Resale: backfill all years on first run, current year thereafter.
            csv_path = VARIANT_CONFIG[variant]["csv"]
            yf = None if not os.path.exists(csv_path) else current_year
        run_variant(variant, urls, session, cache, yf)


if __name__ == "__main__":
    main()
