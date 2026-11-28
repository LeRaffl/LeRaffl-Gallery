---
country: Malaysia
slug: malaysia
method: file
summary: Passenger-car registrations for Malaysia from the national open-data portal (data.gov.my).
source_name: data.gov.my — cars open dataset (Parquet)
source_url: https://data.gov.my/data-catalogue/cars
underlying: data.gov.my (JPJ road-transport register)
auth: none
cadence: daily 07:00 UTC, 15th–31st of the month
variants:
- Whole
variant_notes:
  Whole: New passenger-car registrations, from 2018-01.
hev_split: false
hev_note: Combined hybrids are reported in the HEV column; the source has no PHEV, HEV, MHEV or EREV
  split, so PHEV stays empty.
backfill: none
scope_note: Passenger cars only; history from 2018-01.
caveats:
- Historical hybrids are a single combined bucket placed in the HEV column.
- The source has no plug-in hybrid value (checked 2024 to 2026-10), so PHEV stays empty (#451).
fetcher: scripts/fetch_malaysia.py
workflow: .github/workflows/fetch-malaysia.yml
fragility_doc: docs/architecture/23-source-malaysia.md
market_breakdown: market/malaysia_top.json
data_file: data/Malaysia.csv
---

# 23 · Source: Malaysia (data.gov.my parquet)

Malaysia's open government data portal publishes individual vehicle
registration events as annual **parquet files**, one file per calendar year,
with one row per registration. The gallery aggregates these to monthly
BEV / HEV / PETROL / DIESEL / OTHERS / TOTAL figures.

## TL;DR

```
Source:    data.gov.my — Malaysia Open Data Portal
           Catalogue: https://data.gov.my/data-catalogue/cars
Auth:      None — public download, no API key.
Format:    Parquet (pyarrow), one file per year.
           URL: https://storage.data.gov.my/transportation/cars_<YYYY>.parquet
Variants:  Whole only (all passenger cars).
HEV split: NONE. Source labels all hybrids as hybrid_petrol / hybrid_diesel
           (combined bucket; no PHEV/HEV/MHEV/EREV split in any year).
           → Türkiye/Georgia/Colombia convention: combined hybrids go in
           the HEV column, labelled "Hybrid" in the TTM split chart.
           PHEV is left empty. Counted within ICE in the BEV/ICE trajectory.
           Note: the fetcher maps plug_in_hybrid_petrol / plug_in_hybrid_diesel
           to PHEV in case JPJ ever adds them; no file carries them yet (#451).
History:   2018-01 onward (data.gov.my table start).
Schedule:  Daily 07:00 UTC, 15th–31st each month.
Scripts:   scripts/fetch_malaysia.py
Workflow:  .github/workflows/fetch-malaysia.yml
```

## 1. Source

[data.gov.my](https://data.gov.my) is Malaysia's official open data portal,
operated by the Department of Statistics Malaysia (DOSM). The `cars` catalogue
(<https://data.gov.my/data-catalogue/cars>) publishes one parquet file per
calendar year at a stable URL:

```
https://storage.data.gov.my/transportation/cars_{YYYY}.parquet
```

Each file has one row per individual vehicle registration event, with columns
including `date_reg` (registration date, `YYYY-MM-DD`), `fuel` (fuel type
string, lowercase), make, model, state, etc.

## 2. Fuel mapping

| Source `fuel` value | Gallery column | Notes |
|---|---|---|
| `electric` | `BEV` | |
| `plug_in_hybrid_petrol` | `PHEV` | Not in any file yet; mapped in case it appears (#451) |
| `plug_in_hybrid_diesel` | `PHEV` | Not in any file yet; mapped in case it appears (#451) |
| `hybrid_petrol` | `HEV` | Combined hybrid bucket — see §3 |
| `hybrid_diesel` | `HEV` | Combined hybrid bucket — see §3 |
| `petrol` | `PETROL` | |
| `diesel` | `DIESEL` | |
| `greendiesel` | `DIESEL` | Biodiesel blend, merged with diesel |
| *(anything else)* | `OTHERS` | |

`TOTAL` is computed as the row sum across all gallery columns.

## 3. Combined hybrid convention

The `fuel` column does not carry a PHEV/HEV distinction: all hybrids are
simply `hybrid_petrol` or `hybrid_diesel`, in every year. The
gallery follows the **single-Hybrid-bucket convention** also used for Türkiye,
Georgia, and Colombia:

- Combined hybrids → `HEV` column.
- `PHEV` column left empty (not zero — empty, to signal "not reported").
- Every other fuel column is written as `0.0` when the register has no vehicle
  of that fuel in a month: a counted zero, not "not reported" (#426).
- TTM split chart labels the band **"Hybrid"** (not "HEV"), via the
  `compute_ttm_long` relabelling in `R/data.R`.
- In the BEV / ICE / PHEV trajectory chart, hybrids count as **ICE**
  (same as full HEV in all other countries).

Earlier versions of this page said `plug_in_hybrid_*` values appear from
~2024. They do not. Counting `fuel` in the public parquet files on
28 Nov 2026 gave:

| File | `hybrid_petrol` | `hybrid_diesel` | `electric` | `plug_in_hybrid_*` |
|---|---|---|---|---|
| `cars_2024.parquet` | 24,523 | 3 | 21,788 | none |
| `cars_2025.parquet` | 31,176 | 14 | 44,813 | none |
| `cars_2026.parquet` (to 2026-10-31) | 45,195 | 9 | 58,129 | none |

The public catalogue defines a hybrid as one class: a vehicle that can run on
electricity or fuel is `hybrid_petrol` or `hybrid_diesel`. So the empty PHEV
column is the right signal for "not reported", not a fetcher bug (#451).
The fetcher still maps `plug_in_hybrid_*` to `PHEV`; if JPJ ever adds those
values, PHEV fills from that month and the Hybrid label in
`compute_ttm_long` reverts to the standard HEV label. A model dictionary
could tag known plug-ins inside the hybrid bucket for the brands table, but it
would not give a clean PHEV series.

## 4. Aggregation

The fetcher (`scripts/fetch_malaysia.py`) downloads one or two parquet files
(current year + previous year), groups by `(date_reg.year-month, fuel)`,
applies the fuel mapping, and sums to monthly totals. The aggregation is
simple: `groupby(["period", "gallery_col"]).size()`.

## 4b. Top brands and models (`market/malaysia_top.json`)

The parquet rows also carry `maker` and `model`, so each run keeps a
trailing-twelve-month top-brands / top-models summary per electrified class
current (source page: "Who sells the electrified cars"). The class is the same
`FUEL_MAP` bucket the CSV uses, so the page's hybrid numbers carry the same
caveat as the chart: plug-ins sit in the combined HEV bucket.

- **Window:** twelve months ending at the last complete month (never the
  running one). The current + previous yearly parquets always cover it.
- **When:** whenever the file is missing or behind. A run that finds the CSV
  already current still downloads, rebuilds the file and leaves the CSV alone.
- **Render:** a change to the file alone commits without dispatching a render
  (workflow step "Detect data change").
- **Failure:** a warning annotation; the data fetch is unaffected.

Schema and shared builder: [03-data-objects §3.16](03-data-objects.md#316-top-brands--models-market).

## 5. Schedule and publication cadence

data.gov.my typically updates the current-year parquet within **~2 weeks of
month-end**. The workflow therefore starts polling on the **15th** of each
month at 07:00 UTC (staggered between the Colombia slot at 07:30 and the
Turkey slot at 08:30). The fetcher's `csv_has_period` early-exit means all
but one run per month are no-ops.

## 6. History

The parquet files go back to **2018-01** (table start on data.gov.my). No
earlier data is available from this source. The backfill covers
2018-01 → 2026-04 (100 months at time of initial commit).

## 7. Known limitations

- **No PHEV/HEV split.** Hybrid counts are a combined bucket in every year;
  the source has no plug-in, mild-hybrid or range-extender value (#451). The gallery footnote explains this to readers.
- **Recon (used) imports included.** JPJ registers every car at its first
  Malaysian registration, so grey-market reconditioned imports (mostly from
  Japan) are in the counts; the data has no new/used field. The footnote says
  so; the charts keep the "new registrations" wording (recons are a minority).
  The gallery card carries a scope badge, and Malaysia is marked with a † in
  Compare, Rankings, Fleet and the Builder country list (#342).
- **No commercial vehicle split.** The `cars` catalogue covers passenger
  cars only. Vans, trucks, and buses are not in scope from this source.
- **greendiesel merged into diesel.** A small number of registrations use
  biodiesel blends (`greendiesel`); these are merged into DIESEL as an
  approximation. Volume is negligible (<0.1% of DIESEL).
- **`import io` duplicated in script.** Cosmetic only — `import io` appears
  at module level and again inside `download_parquet()`; the inner import is
  a no-op but harmless.

## 8. Fragility and maintenance

- **URL structure.** The parquet URL (`storage.data.gov.my/transportation/cars_{YYYY}.parquet`)
  is stable by convention but undocumented. If it changes, update `BASE_URL`
  in `scripts/fetch_malaysia.py`.
- **Schema changes.** If data.gov.my renames the `fuel` or `date_reg`
  columns, the fetcher will raise `RuntimeError("'fuel' column not found")`.
  Check `df.columns` against `FUEL_MAP` keys.
- **New fuel types.** Unknown `fuel` values fall silently into `OTHERS`.
  Run `fetch_malaysia.py --year <YYYY>` locally and inspect the OTHERS
  total — a large spike suggests a new fuel type that should be mapped
  explicitly in `FUEL_MAP`.
