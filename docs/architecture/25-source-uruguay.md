---
country: Uruguay
slug: uruguay
method: file
summary: New-vehicle sales for Uruguay from ACAU's yearly Compilado workbook.
source_name: ACAU — Compilado XLSX
source_url: https://www.acau.com.uy/
underlying: ACAU — Asociación del Comercio Automotor del Uruguay
auth: none
cadence: daily on the 1st–15th, 08:10 UTC, self-throttling per variant
variants:
- Whole
- Vans
- HDV
- Buses
variant_notes:
  Whole: AUTOS + SUV worksheets combined.
  Vans: UTILITARIO worksheet.
  HDV: CAMIONES worksheet.
  Buses: OMNIBUS worksheet.
hev_split: true
hev_full: true
backfill: pre-2026 Whole retained; commercial variants start 2026-01
scope_note: Whole = AUTOS + SUV; Vans (UTILITARIO), HDV (CAMIONES) and Buses (OMNIBUS) are separate variants.
caveats:
- HEV and PHEV are reported natively from the 2026 layout. For 2025 the split comes from an earlier version of ACAU's file; for 2024 ACAU gives no plug-in figure, so that column is empty.
- Mild hybrids (MHEV) are placed in OTHERS by maintainer convention. ACAU lists them from 2026 only, so OTHERS is empty before.
- Pre-2026 history used a different worksheet layout and isn't in the commercial-variant CSVs.
fetcher: scripts/fetch_uruguay.py
workflow: .github/workflows/fetch-uruguay.yml
fragility_doc: docs/architecture/25-source-uruguay.md
data_file: data/Uruguay.csv
market_breakdown: market/uruguay_top.json
market_unit: sales
market_class_labels: {MHEV: "Mild hybrid (OTHERS in the data file; counted as ICE in the curves)"}
---

# 25 · Source: Uruguay (ACAU Compilado xlsx)

ACAU (*Asociación del Comercio Automotor del Uruguay*, the Uruguayan automotive
trade association, i.e. the dealers) publishes monthly new-vehicle sales in a yearly Excel
workbook ("Compilado YYYY") on `www.acau.com.uy`. Four variants are extracted
from one shared workbook per year, so a single download serves all CSV updates.

## TL;DR

```
Source:    ACAU "Compilado YYYY" .xlsx from https://www.acau.com.uy/
Auth:      None
API:       None. Scrape the ACAU homepage for the year's Compilado link
           (filenames are timestamp-based and unpredictable), download xlsx.
Variants:  Whole (AUTOS + SUV), Vans (UTILITARIO), HDV (CAMIONES), Buses (OMNIBUS)
Coverage:  AUTOS+SUV from first data (pre-2026 Whole rows already in CSV);
           Vans/HDV/Buses from 2026-01 onward (new with this pipeline)
HEV:       Reported natively as "H" (Híbrido); split available for all variants
PHEV:      Reported as "PHEV" for all variants (2026+ layout)
OTHERS:    MHEV (mild hybrid) by maintainer convention — see note below
Backfill:  Pre-2026 history uses a different worksheet layout and wasn't
           bulk-imported; those rows are absent from the commercial CSVs
Schedule:  Daily from the 1st of each month, 08:10 UTC; self-throttle per variant
Scripts:   scripts/fetch_uruguay.py
Workflow:  .github/workflows/fetch-uruguay.yml
```

## 1. The workbook

ACAU publishes two Excel files per year:

| File | Content | Used? |
|---|---|---|
| `Compilado YYYY` | Per-model rows, one sheet per vehicle category, monthly + YTD totals | ✅ |
| `Mercado YYYY` | Per-manufacturer monthly totals | ❌ (useful for cross-checking only) |

The download filename is unpredictable — something like `15_18_25ar1.xlsx`
(HH\_MM\_SS of the local Uruguay upload time + `ar1.xlsx`). A new file is
uploaded for the same year as each month is published, replacing the previous
one. We scrape the homepage for the current year's Compilado link by matching
the link text `"Compilado YYYY"` rather than the URL.

### Sheets

| Sheet | Variant | EU class | Notes |
|---|---|---|---|
| `AUTOS` + `SUV` | `Whole` | M1 | Summed together |
| `UTILITARIO` / `UTIL` | `Vans` | N1 | Light commercial, includes pickups |
| `CAMIONES` | `HDV` | N2/N3 | Medium+heavy trucks |
| `OMNIBUS` | `Buses` | M2/M3 | Coaches and city buses |
| `MINIBUSES` | — | M1/M2 border | **Excluded** — ambiguous class, negligible volume |

### Sheet layout (2026+ format)

```
row ~5: workbook title             ← year header (cross-checked by parser)
row ~6: column headers — includes "Combustible" and "Enero" … "Diciembre"
below:  data rows (one per model)
last:   "TOTAL" row with monthly totals (used as per-sheet sanity check)
```

**2026 revisions:** ACAU re-titled and re-cased the workbook twice during 2026,
each time leaving columns, month names, and fuel codes unchanged:

- **July 2026:** title `"Reporte Mensual Ventas Unificada YYYY"` (instead of
  `"COMPILADO YYYY"`), Vans sheet `UTIL` instead of `UTILITARIO`.
- **Aug 2026:** title dropped the "Unificada" → `"Reporte Mensual Ventas YYYY"`,
  and the sheet names moved to title case (`Autos`, `Suv`, `Minibus`, …).
- **Dec 2026:** title `"PLANILLA COMPILADO YYYY"`, and only on the AUTOS
  sheet; the other sheets start straight with the column header row. The
  title and year are therefore looked up on the variant's own sheet first,
  then on AUTOS, then on the workbook's first sheet (`_find_title_header`).

The parser accepts all three title markers (`COMPILADO`, `VENTAS UNIFICADA`,
`REPORTE MENSUAL VENTAS`) and resolves sheet names **case-insensitively**
(`_resolve_sheet`), falling through the alias list (`UTILITARIO` →
`UTILITARIOS` → `UTIL`). The July figures produced from the Aug-2026 workbook
reconcile exactly with those from the previous format, confirming the revision
is cosmetic only. The homepage link text is still `"Compilado 2026"`.

### Sheet layout differences — 2024 and 2025 format

| Aspect | 2026+ | 2024 and 2025 |
|---|---|---|
| Year header | `"COMPILADO YYYY"`, `"Reporte Mensual Ventas Unificada YYYY"`, or `"Reporte Mensual Ventas YYYY"` in one cell | `"Informe Compilado"` (row 4) + `" Año YYYY"` (row 5) — separate cells |
| Month names | Full: `Enero` … `Diciembre` | Abbreviated: `Ene` … `Dic` (`Set` = Sep) |
| Sheet case | `AUTOS`/`SUV`/… (early+July 2026) or `Autos`/`Suv`/… (since Aug 2026) — matched case-insensitively | `UTILITARIOS` (plural) |
| Vans sheet | `UTILITARIO` (early 2026) / `UTIL` (July 2026) / `UTILITARIO` (Aug 2026) | `UTILITARIOS` (plural) |
| Per-brand subtotals | Not present | Rows with `J:Total:` and empty Combustible — silently skipped |
| Grand total row | `A:TOTAL` | `J:Totales:` |
| PHEV and MHEV | Present | Absent (all fuel codes: E, H, N, D only) |

The parser handles both layouts automatically. Sheet names are matched case-insensitively (`Autos` == `AUTOS`) and, when the Vans sheet is missing under its 2026 name (`UTILITARIO`), fall back through `UTILITARIOS` / `UTIL`. Month names are matched case-insensitively from an index that includes both full and abbreviated forms.

The parser locates the header row dynamically by searching for the cell value
`"Combustible"`, so minor row-shifts survive. Month columns are matched against
the known Spanish month names (full or abbreviated) and fail loudly if any are missing.

> **2025** parses with the same code as 2024 (checked in December 2026 against `12_32_17ar1.xlsx`). ACAU has revised that file: it no longer has a `PHEV` code, and every month's `H` now equals the PHEV and HEV figures of the earlier version added together (2025-12: 99 + 632 = 731). `data/Uruguay.csv` keeps the earlier split, because it is the more detailed of two figures that agree; the rows say so in `notes`. **Do not run `--year 2025 --force`:** it would fold PHEV into HEV and count those cars as combustion.
>
> **Pre-2024 files** (2023 and earlier) may have yet another layout (sheet named `"MINI"` instead of `"MINIBUSES"` etc.) and have not been tested — they are out of scope.

## 2. Fuel mapping

| ACAU code | CSV column | Notes |
|---|---|---|
| `E` | `BEV` | Eléctrico (battery-electric) |
| `PHEV` | `PHEV` | Plug-in híbrido (2026+ layout) |
| `H` | `HEV` | Híbrido (full / regular hybrid) |
| `N` | `PETROL` | Nafta (gasoline) |
| `D` | `DIESEL` | Diesel |
| `MHEV` | `OTHERS` | Mild hybrid — see note below |

**MHEV → OTHERS** is a maintainer convention: mild hybrids are bucketed into
`OTHERS` rather than mixed into `HEV` (which would inflate full-hybrid counts)
or absorbed into `PETROL`/`DIESEL` (where they technically belong but losing
the distinction makes the EV-share series jittery when manufacturers relabel
models). Unknown fuel codes encountered in future workbook revisions are also
folded into `OTHERS` with a `WARNING` printed to the action log.

## 3. Parsing logic

`parse_sheet(ws)` is stateless and generic: it works for all six sheets
because they share the identical 2026+ column layout. It returns
`({csv_col: [12 monthly floats]}, total_per_month_or_None)`.

`parse_workbook(wb_bytes, year, variant)` looks up the target sheet names from
`VARIANT_CONFIG[variant]["sheets"]`, calls `parse_sheet` for each, and sums the
per-fuel monthly arrays (only Whole has two sheets; others have one). It
cross-checks each sheet's per-fuel sum against the sheet's own `TOTAL` row and
raises loudly on any mismatch — if the cross-check fails, the parser almost
certainly missed rows due to a layout change.

**Empty vs. zero.** A fuel column is left empty only when its code has no
row on *any* sheet of the workbook (2024/2025 have no `MHEV`, so `OTHERS` is
empty for those years). A code that appears anywhere in the workbook is part
of that year's breakdown, so a sheet without a row of it reports a real `0.0`:
the OMNIBUS sheet having no PHEV row means no PHEV bus was sold
(`_workbook_fuel_presence`).

Future months in the workbook are pre-filled with zeros. Any month where **all**
fuel values across the variant's combined sheets are zero is skipped — this
means the script can run mid-year without writing fake all-zero rows.

### 3.1 Top brands / models (`market/uruguay_top.json`)

The Compilado is per-model, so `parse_models()` tallies AUTOS + SUV rows by
`(month, class, brand, model)` — same Combustible codes as the CSV, except
that MHEV is ranked as its own class (it sits in OTHERS in the data file; the
page labels it so). The brand and model columns are located by header name
(`MODEL_HEADERS`: `Marca`, `Modelo` and close variants); if either is missing
the refresh stops and logs the header row, rather than guessing. Every month's
rows must add up to that month's Whole TOTAL. A workbook only ever holds one
calendar year, so months are kept in the month store
`market/uruguay_months.json` and the twelve-month view grows across the year
boundary ([03 §3.16](03-data-objects.md#316-top-brands--models-market)). The
refresh runs after the CSVs are written, behind `market_top.guarded`; it also
runs when the data is current but the top file is not (first run).

## 4. Variants, self-throttle, and publication gate

```
VARIANT_CONFIG = {
    "Whole": {"sheets": ("AUTOS", "SUV"),  "csv": "data/Uruguay.csv"},
    "Vans":  {"sheets": ("UTILITARIO",),   "csv": "data/Uruguay_Vans.csv"},
    "HDV":   {"sheets": ("CAMIONES",),     "csv": "data/Uruguay_HDV.csv"},
    "Buses": {"sheets": ("OMNIBUS",),      "csv": "data/Uruguay_Buses.csv"},
}
```

### target_period

Every run computes a **target period** — the month the script is trying to
fetch. It is always `"{year}-{prev_month:02d}"` where:

- `prev_month` = the previous calendar month (relative to today)
- `year` = the year being fetched: `--year` if given, otherwise the year
  of the previous calendar month

Examples (assuming today is 2026-06-10):

| Invocation | year | target_period |
|---|---|---|
| `(cron / no flags)` | 2026 | `2026-05` |
| `--year 2026` | 2026 | `2026-05` |
| `--year 2025` | 2025 | `2025-05` |

The target period is used for two things: the self-throttle check and the
publication gate check. It does **not** limit which months get written —
the script always upserts every non-zero month it finds in the workbook.

### Self-throttle

For each requested variant, the script reads the latest period already in
that variant's CSV. If `latest >= target_period`, the variant is skipped
and the workbook is not downloaded. Once all variants are current, the
run exits in under a second.

`--force` bypasses the self-throttle — every requested variant is
processed regardless of what's in the CSVs.

### Whole as publication gate

Before writing any commercial variant (Vans/HDV/Buses), the script parses
the Whole (AUTOS+SUV) result and checks that `target_period` is present
with non-zero values. ACAU pre-fills the entire calendar year with zeros
and overwrites month-by-month, so if Whole is still zero for the target
month, none of the commercial sheets will have data either. This avoids
writing empty rows for months not yet published.

`--force` also bypasses the gate — commercial variants are written even
if Whole is missing or zero for that month. Use with care.

## 5. Workflow

`.github/workflows/fetch-uruguay.yml` runs:

- **Daily on the 1st–15th** (`cron: '10 8 1-15 * *'`, 08:10 UTC,
  staggered from the 08:00 pile-up). Idempotent — the self-throttle makes all
  subsequent same-month runs a sub-second no-op once data is in the CSVs.
- Detects which of the four CSVs actually changed (pre-commit `git diff`)
  and dispatches `render-country.yml` only for those variants.

### CLI reference

```
python scripts/fetch_uruguay.py [--year YEAR] [--url URL_OR_PATH]
                                [--variant {whole,vans,hdv,buses,all}]
                                [--force]
```

| Flag | Default | Purpose |
|---|---|---|
| `--year` | year of previous calendar month | Which Compilado workbook to fetch / parse |
| `--url` | scraped from ACAU homepage | Direct xlsx URL or local file path (skips scrape) |
| `--variant` | `all` | Limit to one variant; `all` runs Whole + Vans + HDV + Buses |
| `--force` | off | Bypass self-throttle and publication gate; overwrite existing rows |

### Common operations

```sh
# Normal: fetch latest data for all variants (same as the cron job)
python scripts/fetch_uruguay.py

# Fetch only one variant
python scripts/fetch_uruguay.py --variant vans

# Backfill a year where the commercial CSVs don't have data yet
# (--force not needed — the self-throttle only skips if target_period
# is already in the CSV, and new variant CSVs start empty)
python scripts/fetch_uruguay.py --year 2026 --variant vans

# Re-parse periods that are already in the CSV (overwrite):
python scripts/fetch_uruguay.py --variant hdv --force

# Test against a local copy without hitting ACAU's server:
python scripts/fetch_uruguay.py --url /tmp/compilado_2026.xlsx --year 2026

# Force re-parse of a specific year + variant (overwrites existing rows):
python scripts/fetch_uruguay.py --year 2026 --variant whole --force
```

### Workflow dispatch inputs

The GitHub Actions workflow exposes the same flags as a `workflow_dispatch`
form with a `type: choice` dropdown for `variant` (options: `all`, `whole`,
`vans`, `hdv`, `buses`). Use the GitHub Actions UI or:

```sh
gh workflow run fetch-uruguay.yml \
  -f year=2026 -f variant=vans -f force=true
```

## 6. Gotchas

- **Timestamp-based filenames.** Never hard-code the Compilado URL — always
  scrape the homepage.

- **The 2024 and 2025 layouts are supported; pre-2024 is untested.**
  The parser automatically handles 2024's abbreviated month names (`Ene`/`Dic`),
  separate year-header rows, `UTILITARIOS` sheet name, and `J:Totales:` grand total.
  2025 shares it, but see the note on its PHEV split in § 1 before re-fetching it. Files from
  2023 and earlier have not been tested and may require a different approach.

- **`--year` sets `target_period` relative to the fetched year, not today.**
  `--year 2026` in December 2027 gives `target_period = "2026-11"`. The
  self-throttle then checks whether `"2026-11"` is in the CSV; the gate checks
  whether `"2026-11"` is in the 2026 workbook. All months through November 2026
  are upserted (not just November). Use `--force` if you also need to overwrite
  months that are already in the CSV.

- **`--force` bypasses both the self-throttle and the publication gate.**
  It will overwrite existing rows and write commercial data even if Whole is
  missing for that month. Only use it when you know the workbook has correct
  data and you deliberately want to overwrite what's on disk.

- **First run after merge creates new CSV files.**
  `data/Uruguay_Vans.csv`, `data/Uruguay_HDV.csv`, `data/Uruguay_Buses.csv`
  don't exist on `master` yet. The first cron run after merging this PR creates
  them. The workflow's `git add -N` step covers untracked new files so render
  dispatch fires correctly on first creation.

- **MINIBUSES excluded.** The `MINIBUSES` sheet exists but is not ingested.
  Its EU-class ambiguity (M1/M2 boundary) and negligible volume make it not
  worth the complexity of deciding where it belongs in cross-country comparisons.

- **CRLF line endings.** `data/Uruguay.csv` was originally created with CRLF.
  The upsert function detects the on-disk line-ending convention and preserves
  it, so the diff stays clean. New CSVs are written with LF.
