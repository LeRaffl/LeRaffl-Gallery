---
country: Portugal
slug: portugal
method: api
summary: Passenger-car registrations for Portugal from ACAP, via the motordata.pt / autoinforma feed.
source_name: ACAP statistics portal
source_url: https://www.acap.pt/pt/estatisticas/dados
source_links:
- label: motordata.pt — the chart the figures are read from
  url: https://motordata.pt/
underlying: ACAP — Associação Automóvel de Portugal
auth: none
cadence: twice-daily cron, 1st–5th, 17:30 & 20:30 UTC
variants:
- Whole
- Vans
- HDV
- Buses
variant_notes:
  Whole: New passenger cars — Ligeiros de Passageiros (M1).
  Vans: Light commercials — Ligeiros de Mercadorias (N1, ≤ 3.5 t).
  HDV: Heavy goods vehicles incl. tractor units — Pesados de Mercadorias (N2/N3).
  Buses: Buses and coaches — Pesados de Passageiros (M2/M3).
hev_split: true
backfill: existing CSV from 2010-01 is the record
scope_note: Whole = passenger cars (Ligeiros de Passageiros). Vans, HDV and Buses are fetched too; mopeds
  and motorcycles are not ingested.
caveats:
- Full hybrids (HEV) are reported natively (petrol and diesel hybrids).
- Flexfuel is not reported — the column stays empty.
- OTHERS is a residual (all-fuels total minus the named fuels).
- 'The commercial variants start in 2025/2026 and are still thin: motordata exposes only the current calendar
  year and there is no commercial history to backfill. They are fetched and committed, but only Whole
  is rendered on a schedule — a Weibull fit on a handful of points is meaningless.'
fetcher: scripts/fetch_portugal.py
workflow: .github/workflows/fetch-portugal.yml
fragility_doc: docs/architecture/16-source-portugal.md
data_file: data/Portugal.csv
market_breakdown: market/portugal_top.json
market_window_note: The headline is ACAP's own January-to-date ranking, so it restarts every January. The source only ever returns the newest month and the year to date, so the single months are collected one per publication — the month picker starts with the first month the gallery saw and grows from there.
---

# 16 · Source: Portugal (ACAP / motordata.pt)

ACAP (Associação Automóvel de Portugal) publishes new-registration data on its
public "Dados" page (`acap.pt/pt/estatisticas/dados`), which embeds a chart
served by **motordata.pt / autoinforma**. There is no documented REST API, but
the chart's backend is a simple POST endpoint we can call directly. ACAP
publishes on the **1st of each month from ~17:00 Lisbon time** — the earliest
reliable source for the previous month.

## TL;DR

```
Source:    ACAP via motordata.pt/autoinforma (the acap.pt "Dados" page embeds it)
Auth:      None
API:       POST motordata.pt/autoinforma/chartdata_novo.php
           body: list_catveiculo=0 (passenger cars), list_combustivel=<code>
           → JSON { thisyear:[Jan..latest], lastyear:[...], result_table:[...] }
Variants:  Whole only (Ligeiros de Passageiros). LCV/HCV/Bus exist (out of scope, §5).
HEV:       Reported natively (HEV/Gasolina + HEV/Gasóleo)
FLEXFUEL:  Not reported by Portugal → column stays uniformly empty
OTHERS:    Residual = all-fuels TOTAL − (BEV+PHEV+HEV+PETROL+DIESEL)
Backfill:  Existing CSV (2010-01+) is the record. Do not re-import a spreadsheet.
Schedule:  Twice-daily cron on the 1st–5th, 17:30 & 20:30 UTC
Scripts:   scripts/fetch_portugal.py
Workflow:  .github/workflows/fetch-portugal.yml
```

## 1. Migration note

`data/Portugal.csv` was previously maintained by the legacy local R pipeline in
the **old 12-column schema (no FLEXFUEL)**. This migration normalises it to the
canonical 13 columns and re-sources the current year from ACAP. Because Portugal
never reports ethanol/flexfuel, FLEXFUEL stays **uniformly empty** — so, unlike
Ireland, there is no half-filled-column TTM hazard (an all-empty column is
skipped by `compute_ttm_long`).

## 2. The endpoint

The acap.pt "Dados" page embeds `https://motordata.pt/autoinforma/charts1t.php`
(an AUTOINFORMA chart). Its data comes from:

```
POST https://motordata.pt/autoinforma/chartdata_novo.php
  (Referer: https://motordata.pt/autoinforma/charts1t.php)
  body (form-encoded):
    list_catveiculo  = 0        # 0 = LIGEIROS DE PASSAGEIROS (passenger cars)
    list_combustivel = <code>   # single fuel code, OR empty = all fuels
  → JSON {
      "thisyear":  ["<Jan>","<Feb>",...],   # current calendar year, published months only
      "lastyear":  [...],                    # same months, previous year (for comparison)
      "result_table": [{ "Marca":..., "Mensal":..., "Acumulado":... }, ...]
    }
```

**No year parameter.** `ano` / `year` / `list_ano` are all ignored — the endpoint
always returns the *current calendar year*. So the fetcher maintains the current
year's months; older history stays in the committed CSV.

`thisyear` contains only **published** months (e.g. in late May it is `[Jan, Feb,
Mar, Apr]`). Index `i` → month `i+1` of `date.today().year`.

## 3. Fuel mapping and the OTHERS residual

| Fuel code | Label | Canonical |
|---|---|---|
| `7` | Elétrico (BEV) | `BEV` |
| `14` | PHEV/Gasolina | `PHEV` |
| `15` | PHEV/Gasóleo | `PHEV` |
| `17` | HEV/Gasolina | `HEV` |
| `18` | HEV/Gasóleo | `HEV` |
| `1` | Gasolina | `PETROL` |
| `2` | Gasóleo | `DIESEL` |
| (all-fuels query) | — | `TOTAL` |
| — | — | `OTHERS = TOTAL − (BEV+PHEV+HEV+PETROL+DIESEL)` |
| — | — | `FLEXFUEL` always empty |

**Why OTHERS is a residual, not a sum of "other" codes:** the fuel dropdown is
**incomplete** — codes exist that it doesn't list (e.g. 20, 23 returned data in
probing). Summing the visible GNC/GPL/GNL codes therefore undercounts. The
all-fuels query (`list_combustivel=` empty) gives the authoritative TOTAL, and
OTHERS as the residual captures every gas/hydrogen/unlisted fuel exactly.
Checked 2026-04: OTHERS = 21595 − (5010 + 3234 + 5731 + 5251 + 751) = 1618;
HEV 17+18 = 5510 + 221 = 5731.

So each run issues 8 POSTs for the passenger category: one all-fuels (TOTAL) plus
BEV, PHEV×2, HEV×2, PETROL, DIESEL.

## 3b. OTHERS history: the 2010–2017 empties and the three 2021 zeros (issue #436)

- **2010-01 … 2017-12 (96 months): OTHERS stays empty.** This predates the residual
  logic entirely (the 2017 sheet rows have no fuel mix to scale either, §4) — it is
  not a gap to backfill, it's "not computed for this period", correct as-is.
- **2018-01 … 2021-06 and 2021-10 … 2026-10: real values**, either the motordata
  residual (current year, §3) or the #411-scaled pasted quarterly mix (older
  months, §4).
- **2021-07, 2021-08, 2021-09: OTHERS = 0.0.** These three rows come from the
  pre-#411 sheet import's pasted Q3-2021 petrol/diesel/others mix. #411 scales
  that mix to `TOTAL − BEV − PHEV − HEV`, but scaling 0 by any factor is still 0 —
  so these were already 0.0 before #411 and are unchanged by it; #411 did not
  invent the zero.
  Source check (2026-11-22, for issue #436): no ACAP monthly bulletin PDF with a
  GPL/GNC/H2 breakdown for Jul–Sep 2021 specifically was located. The only public
  figures found are annual: razaoautomovel.com (citing ACAP) reports **3 524**
  Gasolina/GPL and **31** GNC registrations for *all of 2021* — both nonzero for
  the year, but small enough (under ~300/month combined, concentrated in whichever
  months GPL conversions landed) that a genuine zero in one specific quarter is
  plausible. This does **not** confirm the three months were truly zero rather
  than "the pasted sheet simply had no OTHERS line item for that quarter" — it's
  inconclusive either way.
  **Decision: left as-is.** If an ACAP quarterly/monthly bulletin for Q3 2021 with
  a GPL/GNC/hydrogen line turns up later, revisit these three cells specifically.
- Confirmed while auditing this: `fetch_portugal.py`'s residual (`fetch_motordata`,
  §3) computes `OTHERS` exactly once per month and `to_rows` only reads it back
  (`cols.get("OTHERS", 0.0)`) — there is no second code path that could default a
  fuel the residual already accounts for back to 0.0 and double-count/duplicate
  it. Future contributors: keep `OTHERS` as a single residual computation; don't
  add a second fallback for it in `to_rows` or the CSV upsert.

## 4. Spreadsheet retired

A Google Sheet was a one-time import. `data/Portugal.csv` is the record.
Do not pull the sheet again. Months motordata no longer serves stay in the CSV.

The sheet's hybrids, petrol, diesel and others for 2018-01…2022-07 are
quarterly figures pasted onto each month. Since December 2026 those rows split
`TOTAL − BEV − PHEV` by ACEA's quarterly counts, and the note starts with
`HEV estimated`; 2014–2017 follow ACEA's quarters too and are labelled
`monthly_est`, 2010–2013 have no hybrid count
([67](67-data-corrections.md)). The scheduled fetch does not read the sheet. A manual `--sheet` run would paste the quarterly figure back.
BEV, PHEV and TOTAL there are the monthly ACAP figures, not an
estimate, so the rows stay `monthly` (a `monthly_est` mark would hollow
the BEV points).

## 5. The four variants (`list_catveiculo`)

`VARIANT_CONFIG` maps each variant to a motordata vehicle-category code via the
identical POST flow (canonical definitions: [09-glossary.md § Variant definitions](09-glossary.md#variant-definitions-canonical)):

| Variant | CSV | cat | Source category | EU class |
|---|---|---|---|---|
| `Whole` | `data/Portugal.csv` | `0` | Ligeiros de Passageiros | M1 |
| `Vans` | `data/Portugal_Vans.csv` | `1` | Ligeiros de Mercadorias | N1 (≤ 3.5 t) |
| `HDV` | `data/Portugal_HDV.csv` | `3` | Pesados de Mercadorias (incl. tractor units) | N2/N3 (> 3.5 t) |
| `Buses` | `data/Portugal_Buses.csv` | `2` | Pesados de Passageiros | M2/M3 |

(Mopeds/motorcycles categories 4–7 are not ingested.)

**Commercials are fetch-only — not auto-rendered on schedule.** motordata exposes
only the current calendar year (no year param), so Vans/HDV/Buses start very thin (2025/2026) and accumulate
month by month. A Weibull fit on 4 points is meaningless (the first eyeball
render gave "175 years" transitions and the TTM was skipped for lack of a
12-month window). So `fetch-portugal.yml` fetches + commits all four CSVs but
**dispatches a render only for `Whole`**; render the commercials on demand once
enough months have accumulated. Portuguese **buses electrify fast** (BEV often
exceeds diesel monthly) — the most interesting commercial slice once it has
depth.

## 6. The year boundary

The answer does not say which year `thisyear` is, and the endpoint does **not**
roll over on Jan 1: on 2027-01-01 it still served January to December 2026. The
fetcher stamped that with the calendar year and wrote twelve 2027 months (rows
moved back to 2026 the same day). Since then:

- `series_year()` reads the year off the number of months: more months than the
  calendar year has had so far can only be last year's. A value for the running
  month is incomplete and dropped.
- The shared output guard (`scripts/check_fetch_diff.py`) refuses monthly rows
  that lie in the future, for every country.
- **December is re-read through January** (no early-exit in January, extra slots
  on the 12th, 20th and 31st). ACAP restates a month after its first release
  (November 2026: 16,709 → 18,416; October: 14,611 → 16,595). Other months are
  corrected by the next month's run, but once the endpoint serves the new year
  December is out of reach. When it rolls over is not known; if that happens
  before the restatement, December stays at its first release. Then edit that row
  in the CSV. Do not patch it from a spreadsheet.

## 7. Schedule and idempotency

`fetch-portugal.yml` runs **twice daily on the 1st–5th at 17:30 & 20:30 UTC**
(`'30 17 1-5 * *'`, `'30 20 1-5 * *'`). ACAP publishes from ~17:00 Lisbon
(WET = UTC, WEST = UTC+1), so both slots sit after publication in either season.
In January it also runs on the 12th, 20th and 31st (§6).
The `previous_month` early-exit (not in January) makes runs no-ops once the new month is in the
CSV. Each active run re-fetches the whole current year and upserts, so ACAP's
routine revisions of recent months are absorbed (backward corrections are
acceptable). `--force` skips the early-exit.

## 8. Workflow data flow

```mermaid
flowchart TD
    Cron["Cron 1-5 * 17:30 & 20:30 UTC<br/>or workflow_dispatch"]
    Cron --> Fetch["scripts/fetch_portugal.py"]
    Fetch -->|"POST chartdata_novo.php<br/>(all-fuels + per core fuel)"| MD["motordata.pt/autoinforma"]
    MD -->|"thisyear monthly series"| Fetch
    Fetch -->|"OTHERS = TOTAL − core; FLEXFUEL empty"| CSV["data/Portugal.csv"]
    CSV -.->|"if changed"| GA["EndBug/add-and-commit"]
    GA --> Dispatch["gh workflow run render-country.yml<br/>(country=Portugal, variant=Whole)"]
    Dispatch --> Render["R/render_country.R"]
```

Single variant ⇒ no parallel-render push race.

## 9. Known fragility

| Failure mode | What happens | Diagnostic / fix |
|---|---|---|
| motordata changes the endpoint/param names | POST fails or returns unexpected JSON | Re-inspect `charts1t.php` (the `$.ajax` to `chartdata_novo.php` and its `postdata`) |
| A core fuel code is renumbered | core counts drop, OTHERS absorbs the difference silently | Re-read the dropdown codes and diff the current-year CSV |
| Year boundary | motordata still serves last year in January; `series_year()` handles it. December stays at its first release if the endpoint rolls over early | Compare with ACAP's own December release, edit the CSV row. Do not pull a spreadsheet |
| ACAP revises a month >50% | upsert prints WARNING, still commits | Verify; revert manually if wrong |

## 9b. Top brands (`market/portugal_top.json`)

The `result_table` that comes back with every POST (see §2) is a **brand
table**: `Marca`, `Mensal` (the newest published month), `Acumulado` (January to
that month), `varMensal` / `varAcumulado`. There are no models. Queried per fuel
code it gives the brands per class — BEV = 7, PHEV = 14 + 15, HEV = 17 + 18,
PETROL = 1, DIESEL = 2, the CSV's own split (OTHERS is the CSV's residual and
has no brand table) — and `refresh_top()` (Whole only, behind
`market_top.guarded`, after the CSV work, also on the no-op days of the
1st–5th; 9 requests) builds the source page's "Who sells the cars" section
from it. Petrol and diesel since 2026-10: their brand tables add up to the fuel
series exactly, like the electrified ones (verified 2026-10-10).

* **Completeness is checked, not assumed.** Verified 2026-09-28: for every fuel
  code the brands' `Mensal` add up to the last value of that fuel's `thisyear`
  series and their `Acumulado` to the series' sum, to the unit (BEV: 5 079 and
  45 388 over 56 brands; all fuels: 14 086 / 169 330 over 73 brands).
  `collect_brands` re-checks it on every run and raises otherwise (a brand
  missing from the table would make the ranking lie). The month's all-fuels total
  is compared with the CSV row by `market_top.check_scope` (1% warn, 5% abort).
* **Headline = year to date.** ACAP's own `Acumulado` ranking, so it restarts every
  January and the page says so (`market_window_note`). There is no way to ask for
  an earlier month or a rolling twelve months — same limitation as §2's "no year
  parameter".
* **Single months accumulate.** `Mensal` is stored in `market/portugal_months.json`
  (the month store of `market_top.py`, newest month overwritten on each run so ACAP
  revisions land), so the month picker starts with the first month the gallery saw
  (2026-08) and gains one per publication. Nothing is back-filled: splitting the
  year to date into months would be inventing numbers.
* **Brands as ACAP spells them** (`DONG FENG`, `KGM`, `VAUXHALL`, …), upper-cased;
  no aliasing.

## 10. Maintenance recipes

```sh
# Normal recent-window refresh (current year)
python scripts/fetch_portugal.py --force

# The brands file (§9b) is refreshed by every run, incl. the no-op ones;
# --no-top skips it.

# Validate the endpoint by hand (BEV, current year)
curl -s -X POST 'https://motordata.pt/autoinforma/chartdata_novo.php' \
  -e 'https://motordata.pt/autoinforma/charts1t.php' \
  --data 'list_catveiculo=0&list_combustivel=7' | python3 -m json.tool
```

## 11. What is **not** in this pipeline

- Mopeds / motorcycles (categories 4–7). The four car/van/lorry/bus variants
  are ingested; commercials are fetch-only (not auto-rendered) — see §5.
- A year parameter / arbitrary historical fetch from motordata (current year only) —
  which is also why the brands file cannot show a rolling twelve months (§9b).
- The PDF on the ACAP page (it publishes a few hours later than the chart data —
  the live chart is the earlier source).
- FLEXFUEL (Portugal doesn't report ethanol/flexfuel).
