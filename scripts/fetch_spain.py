#!/usr/bin/env python3
"""
Fetch Spain new-registration data from DGT monthly matriculaciones microdata
and upsert data/Spain*.csv (Whole + variants).

Source
------
DGT (Dirección General de Tráfico) publishes one fixed-width record per
registered vehicle, monthly, free, no login:

    https://www.dgt.es/microdatos/salida/{Y}/{M}/vehiculos/matriculaciones/
        export_mensual_mat_{YYYYMM}.zip

The month directory is NOT zero-padded ("2026/4/", the padded variant 404s).
The monthly file is published on the 15th of the following month.
Records are 714 chars over 69 fields per the MATRICULACIONES_MATRABA.pdf
record design; the layout below was transcribed and verified against real
records by a temporary probe workflow (runs #1–#7, 2026-07-08; since
removed — see docs/architecture/28-source-spain.md). The
first line of the file is an informational banner, not data.

Variants — one download, one pass, every CSV
--------------------------------------------
All variants are attribute filters over the same microdata records. The
user-facing definitions (what's in, what's not — pickups, trucks, tractors,
motorhomes, …) live in docs/architecture/28-source-spain.md §5b; keep the
two in sync. In code terms:

  Whole       data/Spain.csv             COD_TIPO ∈ {40 turismo, 25 todo
                                         terreno}, IND_NUEVO_USADO = N.
                                         The registry-side "turismos y
                                         todoterrenos"; M1 people movers
                                         (ID.Buzz, Multivan, …) deliberately
                                         included — see the ACEA note below.
  Rental      data/Spain_Rental.csv      Whole ∧ (SERVICIO = A01 alquiler
                                         sin conductor ∨ RENTING = S).
                                         Rent-a-car + renting/leasing, i.e.
                                         the closest analogue of Italy's
                                         noleggio (short + long term).
  NonRental   data/Spain_NonRental.csv   Whole ∧ NOT Rental. Exact
                                         complement; Rental+NonRental=Whole.
  Used        data/Spain_Used.csv        COD_TIPO ∈ {40,25},
                                         IND_NUEVO_USADO = U,
                                         CLAVE_TRAMITE = 1: used cars at
                                         their FIRST Spanish registration —
                                         overwhelmingly used imports.
                                         Re-registrations (clave 9, mostly
                                         historic plates) excluded; domestic
                                         ownership transfers are a different
                                         DGT dataset (transferencias) and
                                         are NOT in the matriculaciones
                                         files at all.
  Vans        data/Spain_Vans.csv        EU homologation N1* (incl. N1G),
                                         new. Vans, car-derived vans and
                                         pickups ≤3.5 t.
  HDV         data/Spain_HDV.csv         EU homologation N2*/N3*, new.
                                         Trucks >3.5 t incl. road-tractor
                                         units. Agricultural tractors are
                                         EU category T and NOT included.
  Buses       data/Spain_Buses.csv       EU homologation M2*/M3*, new.
                                         Low volume (~400–600/month).
  2-Wheelers  data/Spain_2-Wheelers.csv  COD_TIPO ∈ {50 motocicleta,
                                         90 ciclomotor}, new. Motorcycles +
                                         mopeds; trikes/quads have their own
                                         tipos and are excluded. Tipo-based
                                         because the EU L-homologation field
                                         is sparsely populated for two-
                                         wheelers (national *0x codes).

Not covered by any variant (by design): motorhomes/autocaravanas, quads &
trikes, ambulances/hearses, trailers (O), agricultural & construction
machinery, and anything with a non-ordinary matrícula that fails the
filters above.

ACEA consistency note (Whole)
-----------------------------
Whole is deliberately NOT identical to ANFAC/ACEA's turismo market: ANFAC
segments M1 people movers into light commercials on a per-model basis,
which cannot be replicated from DGT attributes. Measured steady-state
deltas vs ACEA (2026-01/02/03/05): TOTAL ≈ +2 %, DIESEL ≈ +30 %, BEV/PHEV
≈ +3 %, HEV/PETROL ≈ identical. Documented in footnotes.csv and
docs/architecture/28-source-spain.md §4.

Fuel mapping (gallery schema with EREV column, China-style)
-----------------------------------------------------------
    CATEGORIA_VEHICULO_ELECTRICO:  BEV → BEV     PHEV → PHEV
                                   REEV → EREV   (renderer folds EREV into
                                   PHEV for the 3-curve plot and shows it as
                                   its own TTM band — same as China)
                                   HEV → HEV     FCEV/HICEV → OTHERS
    else COD_PROPULSION_ITV:       0 → PETROL    1 → DIESEL
                                   2 → BEV (electric propulsion without a
                                       category label; rare)
                                   anything else (GLP/GNC/GNL/H2/…) → OTHERS

Daily files (provisional month)
-------------------------------
Before the monthly file is out, DGT has one zip per registration day in the
same folder, same record layout:

    .../{Y}/{M}/vehiculos/matriculaciones/export_mat_{YYYYMMDD}.zip

Day D appears on D+1 (06:30 UTC; Friday's on Saturday afternoon), and the
whole month's dailies are deleted once its monthly file is published. When
the target month's monthly file 404s, the month is summed from its dailies —
but only once every Monday–Friday file is there (national holidays excepted;
a missing weekday means "not yet"). The rows get source "DGT (daily)" and a
"provisional: …" note; the monthly file replaces them, a daily sum never
replaces a "DGT" row. --no-daily disables the fallback. Probe record and
September 2026 cross-check: docs/architecture/28-source-spain.md §3b.

Top brands / models (market/spain_top.json, market/spain_used_top.json)
-----------------------------------------------------------------------
The records carry MARCA_ITV / MODELO_ITV, so every run also keeps the
trailing-twelve-month top brands and models per electrified class current —
Whole in spain_top.json, Used in spain_used_top.json, from the same
downloads — in the country-neutral schema of scripts/market_top.py; the
source page renders both. They are rebuilt whenever one is missing, its as_of is
behind the newest DGT month in data/Spain.csv, or its source differs from
that row's ("DGT (daily)" → "DGT") — i.e. provisionally and then finally once
per new month, and automatically on the first run — which costs twelve
downloads. --no-top skips it.

Components sum to TOTAL exactly (single-pass count over the same records);
the sanity check is therefore an exact assertion, not a tolerance.

Modes
-----
* Monthly (default): fetch the previous calendar month, upsert one row per
  variant; fall back to the daily files while the monthly one 404s.
  Self-throttles via the latest "DGT" (monthly-file) row in every CSV.
* Bootstrap/backfill (--backfill, or automatically when any selected CSV
  does not exist): walk months DESCENDING from the previous month down to
  --backfill-from (default 2015-01). Stops at the first month whose
  download 404s or whose record length ≠ 714 (older MATRABA layout era).
  Afterwards Whole gets any still-missing period spliced from
  data/Spain_legacy.csv (the pre-DGT curated series), keeping its original
  source string; variants have no pre-DGT history to splice.

Overwrite rule (mirrors the fetch_acea.py courtesy rule): a row is
overwritten only if it doesn't exist or its source is exactly "DGT",
"DGT (daily)" or "ACEA". Blend/legacy rows are never touched without --force.

Usage
-----
    python scripts/fetch_spain.py                       # monthly, all variants
    python scripts/fetch_spain.py --variant Whole       # single variant
    python scripts/fetch_spain.py --backfill            # explicit bootstrap
    python scripts/fetch_spain.py --period 2026-05      # one specific month
    [--backfill-from 2018-01] [--force]

See docs/architecture/28-source-spain.md for the full investigation record.
"""
import argparse
import calendar
import csv
import io
import json
import os
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import requests
import http_retry  # shared retry/backoff, scripts/http_retry.py

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_top  # noqa: E402

LEGACY_PATH = "data/Spain_legacy.csv"
SOURCE = "DGT"
# Provisional rows summed from the daily files before the monthly file is out
# (see "Daily files" in the module docstring). Distinct from SOURCE so the
# monthly self-throttle keeps polling and the monthly file replaces them.
SOURCE_DAILY = "DGT (daily)"
BACKFILL_FROM_DEFAULT = "2015-01"

VARIANT_CONFIG: dict[str, str] = {  # variant name → CSV path
    "Whole":      "data/Spain.csv",
    "Rental":     "data/Spain_Rental.csv",
    "NonRental":  "data/Spain_NonRental.csv",
    "Used":       "data/Spain_Used.csv",
    "Vans":       "data/Spain_Vans.csv",
    "HDV":        "data/Spain_HDV.csv",
    "Buses":      "data/Spain_Buses.csv",
    "2-Wheelers": "data/Spain_2-Wheelers.csv",
}

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "EREV", "HEV", "PETROL", "DIESEL", "OTHERS",
    "TOTAL", "notes",
]
FUEL_COLUMNS = ["BEV", "PHEV", "EREV", "HEV", "PETROL", "DIESEL", "OTHERS"]

ZIP_URL_CANDIDATES = [
    # Verified: month directory not zero-padded; keep the padded variant as
    # a fallback in case DGT ever normalises it.
    "https://www.dgt.es/microdatos/salida/{y}/{m_nopad}/vehiculos/matriculaciones/export_mensual_mat_{ym}.zip",
    "https://www.dgt.es/microdatos/salida/{y}/{m}/vehiculos/matriculaciones/export_mensual_mat_{ym}.zip",
]
# One file per registration day, same directory and record layout. DGT
# deletes a month's daily files once its monthly file is published.
DAILY_URL_TPL = ("https://www.dgt.es/microdatos/salida/{y}/{m_nopad}/vehiculos/"
                 "matriculaciones/export_mat_{ymd}.zip")

# dgt.es 403s bare clients; browser headers + homepage warmup (same class of
# WAF handling as fetch_acea.py).
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Referer": "https://www.dgt.es/",
    "Upgrade-Insecure-Requests": "1",
}

# MATRABA record layout: (field name, CHAR length), positions cumulative.
# Transcribed from MATRICULACIONES_MATRABA.pdf Tabla 1 and verified against
# real records (probe run #3). Lengths sum to 714 == observed record length.
MATRABA_LAYOUT: list[tuple[str, int]] = [
    ("FEC_MATRICULA", 8), ("COD_CLASE_MAT", 1), ("FEC_TRAMITACION", 8),
    ("MARCA_ITV", 30), ("MODELO_ITV", 22), ("COD_PROCEDENCIA_ITV", 1),
    ("BASTIDOR_ITV", 21), ("COD_TIPO", 2), ("COD_PROPULSION_ITV", 1),
    ("CILINDRADA_ITV", 5), ("POTENCIA_ITV", 6), ("TARA", 6),
    ("PESO_MAX", 6), ("NUM_PLAZAS", 3), ("IND_PRECINTO", 2),
    ("IND_EMBARGO", 2), ("NUM_TRANSMISIONES", 2), ("NUM_TITULARES", 2),
    ("LOCALIDAD_VEHICULO", 24), ("COD_PROVINCIA_VEH", 2),
    ("COD_PROVINCIA_MAT", 2), ("CLAVE_TRAMITE", 1), ("FEC_TRAMITE", 8),
    ("CODIGO_POSTAL", 5), ("FEC_PRIM_MATRICULACION", 8),
    ("IND_NUEVO_USADO", 1), ("PERSONA_FISICA_JURIDICA", 1),
    ("CODIGO_ITV", 9), ("SERVICIO", 3), ("COD_MUNICIPIO_INE_VEH", 5),
    ("MUNICIPIO", 30), ("KW_ITV", 7), ("NUM_PLAZAS_MAX", 3),
    ("CO2_ITV", 5), ("RENTING", 1), ("COD_TUTELA", 1), ("COD_POSESION", 1),
    ("IND_BAJA_DEF", 1), ("IND_BAJA_TEMP", 1), ("IND_SUSTRACCION", 1),
    ("BAJA_TELEMATICA", 11), ("TIPO_ITV", 25), ("VARIANTE_ITV", 25),
    ("VERSION_ITV", 35), ("FABRICANTE_ITV", 70),
    ("MASA_ORDEN_MARCHA_ITV", 6), ("MASA_MAXIMA_TECNICA_ADMISIBLE_ITV", 6),
    ("CATEGORIA_HOMOLOGACION_EUROPEA_ITV", 4), ("CARROCERIA", 4),
    ("PLAZAS_PIE", 3), ("NIVEL_EMISIONES_EURO_ITV", 8),
    ("CONSUMO_WH_KM_ITV", 4), ("CLASIFICACION_REGLAMENTO_VEHICULOS_ITV", 4),
    ("CATEGORIA_VEHICULO_ELECTRICO", 4), ("AUTONOMIA_VEHICULO_ELECTRICO", 6),
    ("MARCA_VEHICULO_BASE", 30), ("FABRICANTE_VEHICULO_BASE", 50),
    ("TIPO_VEHICULO_BASE", 35), ("VARIANTE_VEHICULO_BASE", 25),
    ("VERSION_VEHICULO_BASE", 35), ("DISTANCIA_EJES_12_ITV", 4),
    ("VIA_ANTERIOR_ITV", 4), ("VIA_POSTERIOR_ITV", 4),
    ("TIPO_ALIMENTACION_ITV", 1), ("CONTRASENA_HOMOLOGACION_ITV", 25),
    ("ECO_INNOVACION_ITV", 1), ("REDUCCION_ECO_ITV", 4),
    ("CODIGO_ECO_ITV", 25), ("FEC_PROCESO", 8),
]
RECORD_LEN = sum(l for _, l in MATRABA_LAYOUT)  # 714


def _slice(name: str) -> tuple[int, int]:
    pos = 0
    for n, length in MATRABA_LAYOUT:
        if n == name:
            return pos, pos + length
        pos += length
    raise KeyError(name)


SL_TIPO = _slice("COD_TIPO")
SL_PROPULSION = _slice("COD_PROPULSION_ITV")
SL_NUEVO_USADO = _slice("IND_NUEVO_USADO")
SL_CAT_ELECTRICO = _slice("CATEGORIA_VEHICULO_ELECTRICO")
SL_CLAVE = _slice("CLAVE_TRAMITE")
SL_SERVICIO = _slice("SERVICIO")
SL_RENTING = _slice("RENTING")
SL_HOMOLOGACION = _slice("CATEGORIA_HOMOLOGACION_EUROPEA_ITV")
SL_MARCA = _slice("MARCA_ITV")
SL_MODELO = _slice("MODELO_ITV")

TOP_PATHS = {"Whole": market_top.MARKET_DIR / "spain_top.json",
             "Used": market_top.MARKET_DIR / "spain_used_top.json"}
TOP_UNIT = "registrations (model = DGT MODELO_ITV string, brand = MARCA_ITV)"

TURISMO_TIPOS = {"40", "25"}
TWO_WHEELER_TIPOS = {"50", "90"}


class LayoutMismatch(RuntimeError):
    """Record length ≠ 714 — an older MATRABA layout era."""


class NotPublished(RuntimeError):
    """All URL candidates 404ed — month not (or no longer) available."""


class NotAZip(NotPublished):
    """HTTP 200, but a web page instead of the zip: DGT's site is down for
    maintenance and says so with a 200 for every URL (2027-01-01). Says
    nothing about whether the file exists."""


# ── download & parse ───────────────────────────────────────────────────────

def is_zip(r: requests.Response) -> bool:
    return r.status_code == 200 and r.content[:2] == b"PK"


def describe(r: requests.Response) -> str:
    """One log line on an unexpected answer, so the run log shows the cause."""
    return (f"HTTP {r.status_code}, {r.headers.get('Content-Type', '?')}, "
            f"{len(r.content):,} bytes, starts {r.content[:80]!r}")


def make_session() -> requests.Session:
    s = http_retry.mount(requests.Session())
    s.headers.update(HTTP_HEADERS)
    try:
        s.get("https://www.dgt.es/", timeout=30)
    except requests.RequestException as e:
        print(f"  warmup GET failed (non-fatal): {e}")
    return s


def download_month(session: requests.Session, period: str) -> tuple[bytes, str]:
    """Return (txt_bytes, zip_url) for YYYY-MM, or raise NotPublished
    (NotAZip if a URL answered 200 with something other than a zip)."""
    y, m = period.split("-")
    last_status = "?"
    not_a_zip = None
    for tpl in ZIP_URL_CANDIDATES:
        url = tpl.format(y=y, m=m, m_nopad=str(int(m)), ym=y + m)
        r = session.get(url, timeout=180)
        last_status = str(r.status_code)
        if is_zip(r):
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                txt_names = [n for n in z.namelist()
                             if n.lower().endswith(".txt")]
                if not txt_names:
                    raise RuntimeError(f"{period}: no .txt inside {url}")
                return z.read(txt_names[0]), url
        if r.status_code == 200:
            not_a_zip = f"{period}: {url} is not a zip ({describe(r)})"
    if not_a_zip:
        raise NotAZip(not_a_zip)
    raise NotPublished(f"{period}: no candidate URL worked "
                       f"(last HTTP {last_status})")


def easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def national_holidays(year: int) -> set[date]:
    """Spain-wide public holidays — weekdays DGT may publish no file for.
    Regional holidays are not listed: the registry is national, so those
    days still get a file."""
    fixed = [(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6),
             (12, 8), (12, 25)]
    return ({date(year, m, d) for m, d in fixed}
            | {easter(year) - timedelta(days=2)})        # Viernes Santo


def expected_daily_files(period: str) -> list[date]:
    """Days of `period` that must have a daily file for the month to count
    as complete: every Monday–Friday that is not a national holiday.
    Weekend and holiday files are summed when present, never required."""
    y, m = map(int, period.split("-"))
    hol = national_holidays(y)
    return [date(y, m, d) for d in range(1, calendar.monthrange(y, m)[1] + 1)
            if date(y, m, d).weekday() < 5 and date(y, m, d) not in hol]


def strip_banner(txt: bytes) -> bytes:
    """Drop the informational first line (if any) and end on a newline, so
    daily files can be concatenated into one monthly-shaped text."""
    if txt[:1] and not txt[:1].isdigit():
        nl = txt.find(b"\n")
        txt = b"" if nl < 0 else txt[nl + 1:]
    if txt and not txt.endswith(b"\n"):
        txt += b"\n"
    return txt


def download_daily_month(session: requests.Session,
                         period: str) -> tuple[bytes, str]:
    """Sum of a month's daily files as one monthly-shaped text, plus the
    note for the provisional row. Raises NotPublished unless every expected
    weekday file is there (a missing one means "not yet", not "no
    registrations"), so a half-published month is never written."""
    y, m = map(int, period.split("-"))
    required = set(expected_daily_files(period))
    parts: list[bytes] = []
    have: list[date] = []
    missing: list[date] = []
    for d in range(1, calendar.monthrange(y, m)[1] + 1):
        day = date(y, m, d)
        url = DAILY_URL_TPL.format(y=y, m_nopad=m, ymd=day.strftime("%Y%m%d"))
        r = session.get(url, timeout=180)
        if is_zip(r):
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                names = [n for n in z.namelist() if n.lower().endswith(".txt")]
                if not names:
                    raise RuntimeError(f"{period}: no .txt inside {url}")
                parts.append(strip_banner(z.read(names[0])))
            have.append(day)
        elif r.status_code == 200:
            raise NotAZip(f"{period}: {url} is not a zip ({describe(r)})")
        elif r.status_code == 404:
            if day in required:
                missing.append(day)
        else:
            raise RuntimeError(f"{period}: daily file {url} -> HTTP "
                               f"{r.status_code}")
    if missing:
        raise NotPublished(
            f"{period}: daily files incomplete — {len(missing)} weekday(s) "
            f"missing: {', '.join(d.isoformat() for d in missing[:5])}"
            + (" …" if len(missing) > 5 else ""))
    note = (f"provisional: sum of {len(have)} DGT daily files "
            f"export_mat_{have[0]:%Y%m%d}..{have[-1]:%Y%m%d}; replaced by "
            f"the monthly file (published around the 15th)")
    return b"".join(parts), note


def classify_fuel(line: str) -> str:
    cat = line[SL_CAT_ELECTRICO[0]:SL_CAT_ELECTRICO[1]].strip().upper()
    if cat == "BEV":
        return "BEV"
    if cat == "REEV":
        return "EREV"
    if cat == "PHEV":
        return "PHEV"
    if cat == "HEV":
        return "HEV"
    if cat in ("FCEV", "HICEV"):
        return "OTHERS"
    prop = line[SL_PROPULSION[0]:SL_PROPULSION[1]]
    if prop == "0":
        return "PETROL"
    if prop == "1":
        return "DIESEL"
    if prop == "2":
        return "BEV"  # electric propulsion without a category label
    return "OTHERS"


def record_variants(line: str) -> list[str]:
    """Variant memberships of one record — keep in sync with the module
    docstring and 28-source-spain.md §5b."""
    tipo = line[SL_TIPO[0]:SL_TIPO[1]].strip()
    nu = line[SL_NUEVO_USADO[0]:SL_NUEVO_USADO[1]]
    out: list[str] = []
    if tipo in TURISMO_TIPOS:
        if nu == "N":
            out.append("Whole")
            rental = (line[SL_SERVICIO[0]:SL_SERVICIO[1]].strip() == "A01"
                      or line[SL_RENTING[0]:SL_RENTING[1]] == "S")
            out.append("Rental" if rental else "NonRental")
        elif nu == "U" and line[SL_CLAVE[0]:SL_CLAVE[1]] == "1":
            out.append("Used")
        return out
    if nu != "N":
        return out
    if tipo in TWO_WHEELER_TIPOS:
        out.append("2-Wheelers")
        return out
    hom = line[SL_HOMOLOGACION[0]:SL_HOMOLOGACION[1]].strip().upper()
    if hom.startswith("N1"):
        out.append("Vans")
    elif hom.startswith(("N2", "N3")):
        out.append("HDV")
    elif hom.startswith(("M2", "M3")):
        out.append("Buses")
    return out


def aggregate(txt_bytes: bytes, period: str,
              variants: list[str]) -> dict[str, dict[str, int]]:
    """One pass over all records: per-variant gallery fuel splits."""
    counts = {v: {k: 0 for k in FUEL_COLUMNS} for v in variants}
    n_records = 0
    bad_len = 0
    stream = io.TextIOWrapper(io.BytesIO(txt_bytes), encoding="latin-1")
    for i, line in enumerate(stream):
        if i == 0 and not line[:1].isdigit():
            continue  # informational banner
        line = line.rstrip("\r\n")
        if not line.strip():
            continue
        n_records += 1
        if len(line) != RECORD_LEN:
            bad_len += 1
            continue
        membership = record_variants(line)
        if not membership:
            continue
        fuel = classify_fuel(line)
        for v in membership:
            if v in counts:
                counts[v][fuel] += 1

    if n_records == 0:
        raise RuntimeError(f"{period}: file contained no data records.")
    if bad_len > n_records * 0.01:
        raise LayoutMismatch(
            f"{period}: {bad_len}/{n_records} records deviate from length "
            f"{RECORD_LEN} — older MATRABA layout era; refusing to aggregate "
            f"with these offsets. Extend MATRABA_LAYOUT for that era first."
        )
    for v in variants:
        counts[v]["TOTAL"] = sum(counts[v][k] for k in FUEL_COLUMNS)
    # Corruption guard on the headline market only — must stay below genuine
    # collapses: April 2020 (full COVID lockdown) is a real 4,586.
    if "Whole" in counts and counts["Whole"]["TOTAL"] < 2_000:
        raise RuntimeError(f"{period}: implausibly small market "
                           f"({counts['Whole']['TOTAL']}); refusing to write.")
    return counts


def aggregate_models(txt_bytes: bytes) -> dict[str, tuple[dict, int]]:
    """Whole and Used records of one month -> {variant: ({(class, brand,
    model): units}, total)}. Same scope and fuel logic as aggregate(), so
    each total equals that variant's CSV TOTAL."""
    units: dict = {v: {} for v in TOP_PATHS}
    totals = dict.fromkeys(TOP_PATHS, 0)
    stream = io.TextIOWrapper(io.BytesIO(txt_bytes), encoding="latin-1")
    for i, line in enumerate(stream):
        if i == 0 and not line[:1].isdigit():
            continue
        line = line.rstrip("\r\n")
        if len(line) != RECORD_LEN:
            continue
        variants = [v for v in record_variants(line) if v in units]
        if not variants:
            continue
        brand = market_top.clean(line[SL_MARCA[0]:SL_MARCA[1]])
        model = market_top.strip_brand(
            brand, market_top.clean(line[SL_MODELO[0]:SL_MODELO[1]]))
        key = (classify_fuel(line), brand, model)
        for v in variants:
            totals[v] += 1
            units[v][key] = units[v].get(key, 0) + 1
    return {v: (units[v], totals[v]) for v in TOP_PATHS}


def latest_dgt_period(rows: list[dict]) -> str | None:
    """Newest Whole month from DGT — monthly file or provisional daily sum."""
    latest = latest_dgt_row(rows)
    return latest["period"] if latest else None


def latest_dgt_row(rows: list[dict]) -> dict | None:
    dgt = [r for r in rows
           if (r.get("source") or "") in (SOURCE, SOURCE_DAILY)
           and (r.get("variant") or "Whole") == "Whole"]
    return max(dgt, key=lambda r: r["period"]) if dgt else None


def top_source_of(path: Path) -> str | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("source")
    except (OSError, ValueError):
        return None


def refresh_top(session: requests.Session | None) -> None:
    """Rebuild market/spain_top.json and spain_used_top.json if one is
    missing, behind the newest DGT month in data/Spain.csv, or built from
    that month's daily files while the CSV row now comes from the monthly
    file (twelve downloads for both; see module docstring)."""
    latest = latest_dgt_row(load_rows(Path(VARIANT_CONFIG["Whole"])))
    if latest is None:
        return
    target, source = latest["period"], latest["source"]
    if all(market_top.top_is_current(p, target) and top_source_of(p) == source
           for p in TOP_PATHS.values()):
        print(f"market/spain_top.json, spain_used_top.json: current "
              f"({target}, {source}).")
        return
    have = {v: market_top.top_as_of(p) or "none" for v, p in TOP_PATHS.items()}
    print(f"Top brands/models: {have} -> {target} ({source}), "
          "reading the trailing twelve months …")
    session = session or make_session()
    monthly: dict = {v: {} for v in TOP_PATHS}
    for period in market_top.month_window(target):
        try:
            if period == target and source == SOURCE_DAILY:
                txt, _ = download_daily_month(session, period)
            else:
                txt, _ = download_month(session, period)
        except NotPublished as e:
            print(f"  {e} — top list not rebuilt this run.")
            return
        for v, ut in aggregate_models(txt).items():
            monthly[v][period] = ut
        del txt
        print(f"  {period}: {monthly['Whole'][period][1]:,} Whole, "
              f"{monthly['Used'][period][1]:,} Used records")
    for v, path in TOP_PATHS.items():
        top = market_top.build_top_monthly("Spain", source, target, monthly[v],
                                           TOP_UNIT, v)
        market_top.report(top, path, market_top.write_top(top, path))


# ── CSV handling ───────────────────────────────────────────────────────────

def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_rows(path: Path, rows: list[dict]) -> None:
    rows.sort(key=lambda r: (r.get("variant") or "", r["period"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_COLUMNS})


def may_overwrite(existing: dict | None, force: bool) -> bool:
    if existing is None or force:
        return True
    src = (existing.get("source") or "").strip().upper()
    return src in (SOURCE.upper(), SOURCE_DAILY.upper(), "ACEA")


def upsert(rows: list[dict], period: str, variant: str,
           counts: dict[str, int], zip_url: str, force: bool,
           source: str = SOURCE) -> str:
    """Returns 'added' | 'updated' | 'unchanged' | 'skipped'. A provisional
    (SOURCE_DAILY) row never replaces a monthly-file (SOURCE) row."""
    existing = next((r for r in rows
                     if r["period"] == period
                     and (r.get("variant") or "Whole") == variant), None)
    if not may_overwrite(existing, force):
        return "skipped"
    if (source == SOURCE_DAILY and existing is not None
            and (existing.get("source") or "") == SOURCE):
        return "skipped"
    new_row = {
        "period": period, "time_interval": "monthly", "variant": variant,
        "source": source, "notes": zip_url,
        **{k: f"{counts[k]:.1f}" for k in FUEL_COLUMNS + ["TOTAL"]},
    }
    if existing is not None:
        same = all(float(existing.get(k) or 0) == counts[k]
                   for k in FUEL_COLUMNS + ["TOTAL"])
        if (same and (existing.get("source") or "") == source
                and (existing.get("notes") or "") == zip_url):
            return "unchanged"
        rows.remove(existing)
        rows.append(new_row)
        return "updated"
    rows.append(new_row)
    return "added"


def splice_legacy(rows: list[dict], legacy_path: Path) -> int:
    """Whole only: copy legacy rows for periods the DGT series doesn't cover
    (pre-layout era / gaps), preserving their original source string. EREV
    stays empty — the renderer treats absent EREV as zero, and the TTM
    partial-window guard keeps the EREV band flat until coverage starts."""
    if not legacy_path.exists():
        print(f"  legacy file {legacy_path} not found — no splice.")
        return 0
    have = {(r["period"], r.get("variant") or "Whole") for r in rows}
    n = 0
    for lr in load_rows(legacy_path):
        key = (lr["period"], lr.get("variant") or "Whole")
        if key in have:
            continue
        rows.append({k: lr.get(k, "") for k in CSV_COLUMNS})
        n += 1
    return n


# ── main ───────────────────────────────────────────────────────────────────

def previous_month(today: date) -> str:
    if today.month == 1:
        return f"{today.year - 1}-12"
    return f"{today.year}-{today.month - 1:02d}"


def month_range_desc(newest: str, oldest: str) -> list[str]:
    y, m = map(int, newest.split("-"))
    oy, om = map(int, oldest.split("-"))
    out = []
    while (y, m) >= (oy, om):
        out.append(f"{y}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", default="all",
                    help=f"all | {' | '.join(VARIANT_CONFIG)}  (default: all)")
    ap.add_argument("--period", default="",
                    help="Specific month YYYY-MM (default: previous month).")
    ap.add_argument("--backfill", action="store_true",
                    help="Walk months descending to --backfill-from. Implied "
                         "when any selected CSV does not exist (bootstrap).")
    ap.add_argument("--backfill-from", default=BACKFILL_FROM_DEFAULT)
    ap.add_argument("--force", action="store_true",
                    help="Overwrite rows regardless of their source string.")
    ap.add_argument("--no-top", action="store_true",
                    help="Skip the top brands/models refresh.")
    ap.add_argument("--no-daily", action="store_true",
                    help="Don't fall back to the daily files when the "
                         "monthly file is not out yet.")
    ap.add_argument("--github-output",
                    default=os.environ.get("GITHUB_OUTPUT"),
                    help="Write changed=… and changed_variants=… outputs.")
    args = ap.parse_args()

    variants = (list(VARIANT_CONFIG) if args.variant == "all"
                else [args.variant])
    for v in variants:
        if v not in VARIANT_CONFIG:
            sys.exit(f"Unknown variant {v!r}. Valid: "
                     f"{list(VARIANT_CONFIG)} plus 'all'.")

    rows_by_variant = {v: load_rows(Path(VARIANT_CONFIG[v])) for v in variants}
    missing = [v for v in variants if not Path(VARIANT_CONFIG[v]).exists()]
    backfill = args.backfill or bool(missing)
    if missing:
        print(f"CSV missing for {missing} — bootstrap backfill from "
              f"{args.backfill_from}.")

    newest = args.period or previous_month(date.today())
    periods = (month_range_desc(newest, args.backfill_from)
               if backfill else [newest])

    # Monthly self-throttle: skip HTTP entirely if every selected variant
    # already carries the target month from DGT.
    if not backfill and not args.force:
        if all(any(r["period"] == newest and (r.get("source") or "") == SOURCE
                   for r in rows_by_variant[v]) for v in variants):
            print(f"{newest} already fetched from DGT for {variants}; "
                  "nothing to do.")
            if not args.no_top:
                market_top.guarded(refresh_top, None)
            return emit(args, set())

    session = make_session()
    changed: set[str] = set()
    stopped_at: str | None = None

    for period in periods:
        source = SOURCE
        try:
            txt, url = download_month(session, period)
            counts = aggregate(txt, period, variants)
        except NotPublished as e:
            if backfill and period != newest:
                if isinstance(e, NotAZip):
                    raise       # an outage must not cut the history short
                print(f"  {e} — stopping the walk here.")
                stopped_at = period
                break
            if isinstance(e, NotAZip):
                print(f"::warning::DGT site unavailable, will retry on the "
                      f"next scheduled run — {e}")
                continue
            print(f"{e} — will retry on the next scheduled run.")
            if args.no_daily:
                continue
            try:
                txt, url = download_daily_month(session, period)
                counts = aggregate(txt, period, variants)
            except NotPublished as e2:
                if isinstance(e2, NotAZip):
                    print(f"::warning::DGT site unavailable — {e2}")
                print(f"{e2} — no provisional row this run.")
                continue
            except (RuntimeError, requests.RequestException,
                    zipfile.BadZipFile) as e2:
                # The fallback is an extra: never fail the run over it.
                print(f"::warning::Spain daily-file fallback failed for "
                      f"{period}: {e2}")
                continue
            source = SOURCE_DAILY
            print(f"{period}: provisional counts from the daily files ({url}).")
        except LayoutMismatch as e:
            print(f"  {e}")
            stopped_at = period
            break
        for v in variants:
            status = upsert(rows_by_variant[v], period, v, counts[v],
                            url, args.force, source)
            if status in ("added", "updated"):
                changed.add(v)
            if v == "Whole" or status != "unchanged":
                print(f"{period} {v}: {status}  "
                      + " ".join(f"{k}={counts[v][k]:,}"
                                 for k in FUEL_COLUMNS + ["TOTAL"]))

    if backfill and "Whole" in variants:
        n = splice_legacy(rows_by_variant["Whole"], Path(LEGACY_PATH))
        if n:
            changed.add("Whole")
        print(f"Legacy splice (Whole): {n} rows copied from {LEGACY_PATH}"
              + (f" (DGT walk stopped at {stopped_at})" if stopped_at else ""))

    for v in sorted(changed):
        write_rows(Path(VARIANT_CONFIG[v]), rows_by_variant[v])
        print(f"Wrote {VARIANT_CONFIG[v]} ({len(rows_by_variant[v])} rows).")
    if not changed:
        print("No changes.")
    if not args.no_top:
        market_top.guarded(refresh_top, session)
    return emit(args, changed)


def emit(args, changed: set[str]) -> int:
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")
            f.write(f"changed_variants={json.dumps(sorted(changed))}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
