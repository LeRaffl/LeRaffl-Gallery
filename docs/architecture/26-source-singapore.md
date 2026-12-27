---
country: Singapore
slug: singapore
method: pdf
summary: New car registrations for Singapore from the LTA's monthly vehicle statistics (file M03).
source_name: lta.gov.sg — Monthly Vehicle Statistics (M03)
source_url: https://www.lta.gov.sg/content/ltagov/en/who_we_are/statistics_and_publications/statistics.html
source_links:
- label: LTA M03 — New Registration of Cars by Make (PDF)
  url: https://www.lta.gov.sg/content/dam/ltagov/who_we_are/statistics_and_publications/statistics/pdf/M03-Car_Regn_by_make.pdf
  note: the exact file parsed each month
underlying: LTA — Land Transport Authority
auth: none
cadence: daily 08:00 UTC, 15th–31st, commit-gated
variants:
- Whole
variant_notes:
  Whole: All new car registrations, summed from the per-make totals by fuel type.
hev_split: true
backfill: "2016-01 to 2022-06 was rebuilt in December 2026. Until January 2020 BEV and PHEV are the monthly change of LTA's car stock by fuel. From February 2020 to June 2022 they are LTA's published counts for each period, spread over its months, and those rows are labelled monthly_est (hollow points). Petrol, diesel and totals are LTA's monthly registrations by make throughout."
scope_note: All cars — the sum of per-make Totals grouped by fuel type.
caveats:
- Parsed positionally from a monthly PDF (Make × Importer × Fuel Type).
- Each fetch reads a rolling ~6-month window; older months persist via upsert.
- "February 2020 to June 2022: LTA published electric-car counts for whole periods only (92 for the rest of 2020, 339 and 1,400 for the two halves of 2021, 1,118 for January to May 2022, 370 for June 2022). The month-to-month pattern inside a period is an estimate, the sum is LTA's. Cars of the electric-only makes are placed in the month they were registered."
- "Until January 2020 the electric count is a net change of the car stock, so a car scrapped or exported in the same month is missing. The numbers are small (0 to 221 a month)."
fetcher: scripts/fetch_singapore.py
workflow: .github/workflows/fetch-singapore.yml
fragility_doc: docs/architecture/26-source-singapore.md
data_file: data/Singapore.csv
market_breakdown: market/singapore_top.json
market_designation_note: "M03 lists makes, not models; authorised-dealer and parallel-import rows of the same make are added together."
---

# 26 · Source: Singapore (lta.gov.sg / M03 "Cars by Make" PDF)

Singapore's Land Transport Authority (LTA) publishes new-car registrations in
its **Monthly Vehicle Statistics** as PDFs. The file **M03 "New Registration of
Cars by Make"** breaks registrations down by `Make × Importer Type × Fuel Type`
and is the only current, official source with a fuel-type split. We parse it
positionally and upsert `data/Singapore.csv`.

## TL;DR

```
Source:    lta.gov.sg — Monthly Vehicle Statistics, file M03
URL:       https://www.lta.gov.sg/content/dam/ltagov/who_we_are/
           statistics_and_publications/statistics/pdf/M03-Car_Regn_by_make.pdf
Auth:      None
Format:    PDF table; rows = Make × Importer × Fuel Type, per-month sub-columns
           HB / SDN / MPV / STW / SUV / Conv / Total
Parse:     pdfplumber, positional — sum each month's per-row Total column across
           all makes, grouped by Fuel Type (scripts/fetch_singapore.py)
Variant:   Whole (all cars)
Coverage:  Rolling current half-year (≈6 recent months per fetch); older months
           stay in the CSV (upsert keyed on (period, variant))
Cadence:   Monthly; time_interval=monthly
Schedule:  Daily days 15-31, 08:00 UTC; commit-gated
Scripts:   scripts/fetch_singapore.py
Workflow:  .github/workflows/fetch-singapore.yml
```

## 1. Why this source (and not a clean API)

Investigated and rejected:

* **data.gov.sg** "New Registration of Cars by Make" (`d_d3f4d708…`) — has a
  fuel-type column and a clean CKAN JSON API, but is **frozen at 2025-05**.
  Useful for the past: it covers 2016-01 to 2025-05 without a gap and is the
  base of the rows before 2022-07 (§ 6, "History before 2022-07").
* **SingStat Table Builder M650281** — current, but only the VQS categories
  (A/B/C/D); **no fuel/BEV split**.
* **Robbie Andrew's `singapore_carsales_monthly.csv`** — this same LTA data,
  pre-parsed and current; a convenient third-party fallback, but not the
  official primary.

The LTA M03 PDF is the official primary source that is both current and
fuel-typed.

## 2. Parsing M03 (`parse_m03`)

The PDF's text has zero-suppressed cells, so text parsing is ambiguous; we work
positionally with `pdfplumber.extract_words`:

1. The sub-header line carrying `HB SDN MPV STW SUV Conv Total` gives every body
   column's x-centre. Grouped in 7s, the **7th ("Total") of each block** is that
   month's total column; the `YYYY-MM` labels order the blocks.
2. Each data row's **fuel** is the suffix of its label (`Make Importer Fuel`),
   matched longest-first so `…(Plug-In)` wins over plain `…-Electric`.
3. Every numeric cell is assigned to its **nearest column**; only cells landing
   on a month-Total column are summed, per fuel, into the month.

Fuel mapping (`classify_fuel`, ordered rules):

```
Electric                    → BEV
Petrol-Electric (Plug-In)   → PHEV   (also Diesel-Electric (Plug-In))
Petrol-Electric             → HEV    (also Diesel-Electric; "plug" guarded
                                      against "non-plug")
Petrol                      → PETROL
Diesel                      → DIESEL
CNG / Petrol-CNG / Others   → OTHERS
```

A fuel with no units in a month is written as `0.0`, a counted zero, never
as empty (#425).

Validation: the parser reproduces the known monthly fuel totals exactly, e.g.
2026-05 = BEV 2930 / PHEV 121 / HEV 1230 / PETROL 196 / DIESEL 1 (rows_ok=125,
rows_bad=0). Footnote/header lines are skipped (they carry no fuel suffix).

### 2.1 Top brands (`market/singapore_top.json`)

The same parse tallies every row's month-Total by `(month, fuel column, make)`
— M03 is make × fuel already, so the "who sells the electrified cars" section
comes for free. The make is the row label minus its fuel suffix and its
importer type (`AD` / `PI` or the spelled-out forms in `IMPORTER_TYPES`); AD
and PI rows of one make are added. A label whose importer part is unknown
stops the refresh with the label in a warning — a guessed brand is never
published. Each month's make rows must add up to the month's total. Because
the PDF only holds the current half-year, parsed months are kept in the month
store `market/singapore_months.json` and the page's twelve-month view is built
from it ([03 §3.16](03-data-objects.md#316-top-brands--models-market)). Brands
only — M03 has no models. Runs behind `market_top.guarded`; a change there
alone is committed without a render.

## 3. Fragility & maintenance

PDF layout parsing is inherently brittle. Guards in place:

* If a page's body-column count isn't a multiple of 7, that page is skipped
  (logged under `--debug`) rather than mis-parsed.
* `rows_bad` and any genuinely `unmapped` fuel labels are printed; watch these
  in the workflow log after an LTA format change.
* `--dry-run` prints the parsed monthly totals without writing — run it after
  any suspected layout change to confirm before committing.

If LTA changes the M03 layout and parsing breaks, the data.gov.sg datastore (for
≤2025-05) and Robbie Andrew's CSV (current) remain as cross-checks/fallbacks.

## 4. Upsert & idempotence

Keyed on `(period, variant)`, mirroring `fetch_malaysia.py`. The workflow's
commit step is change-gated, so steady-state daily runs are a no-op once the
latest month is present. `--since YYYY-MM` limits the upsert to recent months.

## 5. Source attribution & footnote

* **`source` column** (`data/Singapore.csv`): `lta.gov.sg` for every row. This is
  what `render_country.R` prints as **"Source: lta.gov.sg"** on the rendered
  chart. (Earlier rows historically carried a mixed `data.gov.sg / lta.gov.sg /
  robbieandrew` string; normalised to the single primary host for consistency.)
* **`footnotes.csv`** (`Singapore,Whole`): rendered as a second caption line on
  the image —
  > LTA reports BEV/PHEV/HEV per month from Jul 2022. Before that: change of LTA's
  > car stock (to Jan 2020), then LTA's counts per period spread over the months
  > (hollow points). Pre-automation series compiled by R. Andrew.

  This is where **R. Andrew** is credited (he compiled the pre-automation
  monthly series this gallery still uses for the older months) and where the
  main data caveat lives.

## 6. Peculiarities to know about

* **History before 2022-07.** LTA's registrations by make book every electrified
  car of that time under `Others`, so the split comes from two other LTA sources.
  Built by `singapore()` in `scripts/backfill_fuel_corrections.py` from
  `reference/singapore_lta_months.csv`; every row says so in `notes`.
  - **2016-01 to 2020-01, `monthly`:** BEV and PHEV are the monthly change of
    LTA's car stock by fuel (data.gov.sg `d_b876ece1…`, `d_7a0847fe…`). HEV is the
    rest of `Others`. A net change misses a car that left the register in the
    same month; the largest month is 221 cars.
  - **2020-02 to 2022-06, `monthly_est`:** the public stock series stops, but LTA
    published counts per period: 92 electric cars for February to December 2020,
    339 and 1,400 for the halves of 2021, 1,118 for January to May 2022 and 370
    for June 2022
    ([LTA stock table](https://www.lta.gov.sg/content/dam/ltagov/who_we_are/statistics_and_publications/statistics/pdf/MVP01-4_MVP_by_fuel.pdf),
    [JETRO](https://www.jetro.go.jp/biz/areareports/special/2022/0302/eef67dd74d7fb734.html),
    [Mothership](https://mothership.sg/2022/07/electric-vehicle-sold-tesla),
    [paultan.org](https://paultan.org/2022/06/15/evs-made-up-8-4-of-new-cars-registered-in-singapore-from-jan-may-2022)).
    Cars of the electric-only makes (Tesla, BYD, Bluecar, Polestar) stand in their
    real month; the rest follows the month's `Others`. The note gives the
    estimated part as `BEV incl. est. N`.
  - PETROL, DIESEL and TOTAL are LTA's monthly registrations by make in every row.
  - What this replaced: a year figure of the electric-only makes spread evenly
    (1,053 for 2021, against 1,739 counted), which was also still contained in
    `OTHERS`, so TOTAL was too high.
* **Rolling half-year file.** M03 only ever holds the current half-year, so a
  single fetch refreshes ~6 months. There is **no archive URL** for older
  half-years on the statistics page; historical months already in the CSV are
  the record and are never overwritten by old data.
* **"All cars" definition.** LTA's figures include COE- and tax-exempted cars
  but **exclude taxis** (per the PDF footnote). No body-type or
  passenger/commercial sub-split is applied — variant is `Whole`.
* **PDF, not data.** This is the gallery's only PDF-table-parsed source; see §3
  for the brittleness guards and the `--dry-run` check to run after any LTA
  layout change.
* **Dead-end sources** (don't re-investigate without reading this): data.gov.sg
  `d_d3f4d708…` is frozen at 2025-05; SingStat **M650281** is VQS categories
  only (no fuel split). See §1.
