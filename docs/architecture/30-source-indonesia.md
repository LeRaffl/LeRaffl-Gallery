---
country: Indonesia
slug: indonesia
method: pdf
summary: Wholesale (factory-to-dealer) figures for Indonesia from GAIKINDO's monthly "Wholesales" report.
source_name: GAIKINDO — files.gaikindo.or.id (Wholesales PDF)
source_url: https://www.gaikindo.or.id/
underlying: GAIKINDO — Indonesian Automotive Industry Association
auth: client login to GAIKINDO's ProjectSend
cadence: daily 09:35 UTC, 10th–EOM (GAIKINDO publishes ~10th–15th)
variants:
- Whole
- Pickups
- HDV
- Buses
variant_notes:
  Whole: GAIKINDO Passenger Car — Sedan + 4x2 + 4x4 + LCGC.
  Pickups: Pick-ups under 5 t plus double cabins.
  HDV: Trucks of 5 t and above.
  Buses: Buses.
hev_split: true
backfill: none
scope_note: Whole = GAIKINDO Passenger Car (≈ EU M1); figures are wholesales, not registrations.
caveats:
- Figures are wholesales (manufacturer shipments), not registrations.
- Access needs a client login to GAIKINDO's ProjectSend portal.
- A full fuel split incl. Petrol and Diesel is available.
fetcher: scripts/fetch_indonesia.py
workflow: .github/workflows/fetch-indonesia.yml
fragility_doc: docs/architecture/30-source-indonesia.md
data_file: data/Indonesia.csv
---

# 30 · Source: Indonesia (GAIKINDO wholesales PDF)

GAIKINDO (Gabungan Industri Kendaraan Bermotor Indonesia, the automotive
manufacturers association) publishes monthly cumulative **wholesales** PDFs on
its ProjectSend file portal. The wholesales file is the only GAIKINDO product
with a full fuel-type split (G/D/BEV/HEV/PHEV per model), which is why we parse
it instead of the retail/by-category files. Until 2025-12 the `Whole` series
was fed from R. Andrew's aggregation of the same source; from 2026-01 the
fetcher reads GAIKINDO directly — same scope, continuous series.

## TL;DR

```
Variants:
  Whole     data/Indonesia.csv           GAIKINDO "Passenger Car" (≈ EU M1):
                                         Sedan + 4x2 + 4x4 + LCGC
  Pickups   data/Indonesia_Pickups.csv   Pick ups GVW < 5 t + Double Cabins
  HDV       data/Indonesia_HDV.csv       Trucks ≥ 5 t GVW (incl. tractor heads)
  Buses     data/Indonesia_Buses.csv     Buses (all GVW bands)

Source:    files.gaikindo.or.id (ProjectSend) -> "Wholesales Jan-XXX YYYY" PDF
Auth:      client login, plain POST {csrf_token, do=login, username, password}
           to index.php — no captcha
Secrets:   INDONESIA_GAIKINDO_USER (plain env, default "LeRaffl")
           INDONESIA_GAIKINDO_PW   (GH Actions repo secret)
Schema:    BEV,PHEV,HEV,PETROL,DIESEL,OTHERS,TOTAL  (full fuel split)
Schedule:  Daily 10th-EOM at 09:35 UTC (GAIKINDO publishes ~10th-15th)
Scripts:   scripts/fetch_indonesia.py
Workflow:  .github/workflows/fetch-indonesia.yml
```

## 1. Semantics: wholesales, not registrations

GAIKINDO reports **factory→dealer wholesales** (and, separately, retail
sales; only wholesales carries the fuel split). Everything downstream —
footnotes, article wording — must say *sales/wholesales*, not registrations.
Monthly wholesales can lead retail by a few weeks around launches and
year-end stock pushes.

## 2. Portal & auth

* Public file list: `https://files.gaikindo.or.id/list-files.php` shows all
  titles (no login), but carries **no file IDs** — links point at the portal
  root. Historical yearly files ("Wholesales 2022" … "Wholesales 2025") exist
  there too; see § 7.
* The portal is a 2018-era **ProjectSend**. Login = GET `/` (grab
  `csrf_token` from the form), then POST to `index.php` with
  `{csrf_token, do=login, username, password}`. The reCAPTCHA strings in the
  page are inert translation bundles — the install has no captcha.
* After login the portal root redirects to the client list
  **`my_files/index.php`** (date-sorted newest-first, paginated; download
  links are `process.php?do=download&id=N`). The fetcher tries
  `?search=wholesales` first, then walks the first five plain pages, and
  picks the newest title matching `Wholesales Jan-<Mon> <Year>`. Month
  abbreviations appear in English *and* Indonesian (`Mei`, `Agu`, `Okt`,
  `Des`) — both are mapped. The full-year file carries no month range: it has
  been called plain `Wholesales <Year>` since 2019, so that title counts as
  January to December (2026 onward only). A PDF that covers other months than
  its portal title says is refused. (`manage-files.php` renders its rows
  client-side and `list-files.php` carries no links even when logged in —
  neither is scrapeable.)
* `--download-url` (workflow input `download_url`) bypasses discovery if the
  portal layout shifts; `--pdf-path` bypasses the portal entirely (offline
  parse for testing).

## 3. The PDF

### 3.1 Since Jan-Nov 2026: one list with numbered blocks

The edition published in December 2026 dropped the seven titled sheets. The
file is now one continuous list over three A3 pages, titled `Wholesales 2026`,
with the column header repeated on every page and 19 numbered blocks:

| Blocks | Label | Section → variant |
|---|---|---|
| 1–3 | `SEDAN TYPE CC …` | SEDAN → Whole |
| 4–7 | `4X2 TYPE CC …` | 4X2 → Whole |
| 8–10 | `4X4 TYPE CC …` | 4X4 → Whole |
| 11–13 | `BUS GVW …` | BUS → Buses |
| 14 | `PICK UP GVW < 5 Ton` | PU_TRUCK → Pickups |
| 15–17 | `TRUCK GVW …` | PU_TRUCK → HDV |
| 18 | `DOUBLE CABIN 4X2 / 4X4` | DOUBLE_CABIN → Pickups |
| 19 | `AFFORDABLE ENERGY SAVING CARS 4X2` | LCGC → Whole |

`parse_flat()` reads it and fills the same seven sections as before, so
validation, aggregation and the upsert are shared. What differs:

* **Blocks run across page breaks**, so the current block carries over. A new
  one starts where a number stands left of the CATEGORY column; the first model
  row is on the same line. Each block ends with its own `TOTAL` row and has to
  match it. Numbers must be consecutive and labels known.
* **Coverage is not printed.** The last covered month is the last one with a
  figure in `DOMESTIC SALES TOTAL`; it is checked against the portal title.
* **Share columns** (`12.92%`) reach into the DEC band; tokens with `%` are
  dropped.
* **Negatives** are printed as `-1`, no longer as `( 1)`.
* CNG tractor heads now carry `GAS` in the fuel column → OTHERS.

**GAIKINDO also reclassified a few models in this edition**, back to January
2026. The Chery Tiggo Cross CSH and the Nissan Serena e-Power moved from petrol
to HEV and the Chery Omoda C5 CSH from BEV to HEV; blank fuel cells were filled
in. That moves about 70–390 cars a month to HEV and takes up to 194 a month off
BEV (March 2026). TOTAL changes by at most 45 a month. The names of the models
were matched to the monthly differences against our stored Jan-Oct figures.

### 3.2 Up to Jan-Oct 2026: seven Excel sheets pasted at 1.56 pt

A3 pages (three in earlier 2026 editions; two from the Jan-Okt 2026 file),
each a paste-up of per-model Excel sheets in ~1.56 pt font. The tighter
two-page layout shifts some columns right and is what the parser has to
tolerate from that edition on.
Sheet titles carry an Excel-artifact backtick date (`` `JAN-JUN 2026 ``) that
doubles as the coverage marker:

```
1. SEDAN TYPE SALES                    → Whole
2. 4X2 TYPE SALES                      → Whole      (spans pages; repeats title+header)
3. 4X4 TYPE SALES                      → Whole
4. BUS SALES                           → Buses
5. PICK UP/TRUCK SALES                 → Pickups (PICK UP GVW < 5 t subsection)
                                         / HDV (TRUCK GVW ≥ 5 t subsections)
6. DOUBLE CABIN SALES                  → Pickups
7. AFFORDABLE ENERGY SAVING CARS 4X2   → Whole      (LCGC; no "SALES" in title)
```

The last page ends with three summary rows — `PASSENGER CAR SALES TOTAL`,
`COMMERCIAL VEHICLE SALES TOTAL`, `DOMESTIC SALES TOTAL` — which confirm
GAIKINDO's own PC definition (they print "SEDAN, 4X2, 4X4, KBM HEMAT ENERGI &
TERJANGKAU") and anchor the validation.

Parsing gotchas, all handled in `scripts/fetch_indonesia.py`:

* **Tolerances**: at 1.56 pt, pdfplumber's default `y_tolerance=3` merges
  ~2 pt-high *rows* into word soup. Extraction runs at `x_tolerance=0.7`,
  `y_tolerance=0.4`; `pdftotext` silently drops most rows — don't use it.
* **Split numbers**: cells sometimes tokenize as `3 00` (= 300). Values are
  reassembled by concatenating all tokens inside a month's x-band (bands come
  from each sheet's own JAN..DEC header row; `.`/`,` are thousands separators,
  `-` = 0).
* **Wrapped rows**: long tyre-size texts push a row's numbers onto a second
  visual row (vertical cell centering). Value rows without a fuel cell are
  re-attached to the nearest fuel row within 1.8 pt.
* **The TOTAL trap**: on several sheets the right edge of the
  "… SALES TOTAL" label lands exactly inside the FUEL column band. Row type
  (TOTAL/CUMULATIVE, decided from tokens left of the JAN band) is classified
  *before* fuel detection, else every section double-counts.
* **First row inside the header band**: rows up to 3.5 pt below the JAN..DEC
  header row are the column-header block and are skipped — *unless* the row
  carries a real fuel token (`G`/`D`/`BEV`/`HEV`/`PHEV`) and month data. In
  the Jan-Sep 2026 edition the DOUBLE CABIN sheet's first model row (Ford
  Ranger DC Wildtrak 2.0L, 1-6 units/month) sat inside that band and was
  dropped, failing the section checksum for every month. On a checksum
  failure the fetcher now prints the rows it skipped with month data
  (header block, read-as-subtotal, unparseable cells, numeric rows above a
  page's first sheet title) so the next layout drift is readable from the log.
* **Fuel column**: token under the FUEL header → `G`→PETROL, `D`→DIESEL,
  `BEV`/`EV`/`HEV`/`PHEV`→ same-named columns (`EV` is a synonym some rows
  print instead of `BEV`, e.g. the Mazda 6e); `-` (blank spec rows, a few
  dozen units/month) and rarities (`CNG` tractor heads) → OTHERS with a warning.
* **Origin overflow into January**: on the two-page Jan-Okt 2026 layout,
  a long ORIGIN value such as "South Korea" can straddle the January
  column. Alphabetic tokens in a month band are ignored so the sales
  figure is kept.
* **Parenthetical negatives**: GAIKINDO writes returns/adjustments as
  `( 1)` / `(1)`. These are -1, not unparseable cells. Coercing with
  `v or 0` would also turn -1 into 0 and must not be used.
* **PU/TRUCK category labels**: "PICK UP GVW < 5 Ton" and the truck GVW
  bands sit in the leftmost category column. The right edge of that
  column is read from the sheet's BRAND header (fallback x=240 if the
  header is missing), and only GVW-band tokens are kept — so a return to
  the older 3-page layout (labels at x0 < 190) and the tighter two-page
  layout (labels ~197–229, some brand names starting left of the header)
  use the same rule.
* **Corrupt digits**: some spec columns render `0` as `-`
  (`462-X1776X146-`) — a font-encoding defect in the source file. Sales
  columns are unaffected; if it ever bleeds into them the checksums below
  catch it.

## 4. Validation (hard fail, no partial writes)

Every layer of printed totals in the PDF is cross-checked per month before
any CSV is touched:

1. per section: Σ model rows == printed `<SECTION> SALES TOTAL`;
2. Σ(Sedan, 4x2, 4x4, LCGC) == `PASSENGER CAR SALES TOTAL`,
   Σ(Bus, PU/Truck, DC) == `COMMERCIAL VEHICLE SALES TOTAL`;
3. PC + CV == `DOMESTIC SALES TOTAL`;
4. Pickups + HDV subsection split == PU/TRUCK section total;
5. all seven sections must be present and agree on the `JAN-XXX` coverage;
6. single-list layout: every numbered block == its own `TOTAL` row, and no row
   with figures may fall outside a block or lack a fuel.

Any mismatch exits non-zero (workflow fails visibly), so a silent format
change cannot write wrong rows.

## 5. Upsert semantics

Each cumulative file restates the whole year to date, so a run rewrites
**all covered months** of that year (absorbing GAIKINDO's revisions) and
leaves earlier years untouched. `source` = `GAIKINDO`, `notes` = portal file
title. Self-throttle: if the newest portal title's last month already exists
as a GAIKINDO-sourced row in `Indonesia.csv`, the run stops before the
download. Only `Whole` is auto-rendered; the three variant CSVs accumulate
data without a params/render entry until deliberately onboarded.

A fuel cell is written as the literal `0` only when that category had an
actual model row somewhere in the PDF's fuel table for that section/variant
(even if every month's value for that row happens to be 0 — a reported zero
stays a zero). A category that never appears as a model row anywhere in the
PDF (e.g. no HEV listed at all in a given edition) is written **empty**, not
`0` — the two are not interchangeable: empty means "this edition's fuel
table doesn't carry this category", `0` means "GAIKINDO reported zero
units". `OTHERS` is always written as a number since it is the fetcher's own
catch-all bucket, not a GAIKINDO taxonomy entry a PDF edition can omit.
Separately, if a sheet's FUEL column is missing entirely (no section has
one), `validate()` aborts before any CSV write rather than defaulting
anything to 0 — see § 4.

## 6. Series continuity (R. Andrew handoff)

The pre-2026 rows in `data/Indonesia.csv` come from robbieandrew.github.io's
carsales aggregation of the same GAIKINDO passenger-car scope. Verified at
handoff: 2026-03 TOTAL identical (46 466); 2026-01/02/04 within a few dozen
units (GAIKINDO's own revisions); BEV/HEV/PHEV columns matched to the unit.
2026-01 onward is fetched directly and minor revisions of those months are
expected and fine.

## 7. Backfill option (not implemented)

The portal also hosts full-year files ("Wholesales 2025", "Wholesales 2024",
… back to at least 2022) in the same sheet format. If the Pickups/HDV/Buses
variants ever need pre-2026 history, the same parser should apply to those
files (`--download-url` + a year override would be the starting point).
Until then the variant series simply start at 2026-01.
