---
country: Ireland
slug: ireland
method: scrape
summary: New-registration data for Ireland from SIMI's public motorstats dashboard.
source_name: SIMI motorstats — passenger registrations
source_url: https://stats.simi.ie/filter/passenger
underlying: SIMI — Society of the Irish Motor Industry
auth: none
cadence: twice daily on the 1st–5th (04:00 and 13:00 UTC), once daily to the 12th
variants:
- Whole
- Vans
- HDV
- Buses
variant_notes:
  Whole: New passenger-car registrations.
  Vans: New light commercial vehicles (SIMI LCV).
  HDV: New heavy commercial vehicles (SIMI HCV).
  Buses: New buses and coaches.
hev_split: true
backfill: 2010-01+ re-fetched from source; 2008–2009 remain legacy rows
scope_note: Whole = passenger cars; Vans (LCV), HDV (HCV) and Buses are separate variants.
caveats:
- Full hybrids (HEV) are a large slice in Ireland and are reported natively.
- Data comes from a session-filtered SPA — there is no public REST API.
- Monthly counts per fuel come from the dashboard's monthly table with one engine-type filter at a time (SIMI no longer applies month filters, §3); every month is cross-checked against the published month totals and the year-to-date breakdown before it is written.
fetcher: scripts/fetch_ireland.py
workflow: .github/workflows/fetch-ireland.yml
fragility_doc: docs/architecture/15-source-ireland.md
data_file: data/Ireland.csv
market_breakdown: market/ireland_top.json
market_designation_note: "Makes as SIMI's dashboard shows them, one engine-type filter per class. The dashboard only ranks a whole year to date, so a month's makes are the difference of two year-to-date snapshots (exact, or the month is left out); models exist only for the months up to 2026-09."
---

# 15 · Source: Ireland (stats.simi.ie / SIMI motorstats)

The Society of the Irish Motor Industry (SIMI) publishes new-registration data
through the **motorstats** dashboard at `stats.simi.ie`. Unlike Denmark/Finland/
Sweden (clean PxWeb/JSON APIs), SIMI has **no public REST API** — the dashboard
is a Laravel + Inertia.js single-page app whose data is driven by a server-side
**session filter**. The fetcher replays that filter flow over plain HTTP. This
is the most involved of the database-fed sources; read this before touching
`scripts/fetch_ireland.py`.

> A headless browser (Playwright) was used **once, to reverse-engineer** the
> request flow. The fetcher itself needs no browser — it runs with `requests`
> in GitHub Actions, same as the others.

## TL;DR

```
Source:    stats.simi.ie (SIMI / motorstats public dashboard)
           Stack: Laravel + Inertia.js SPA, no public REST API
Auth:      None (public dashboard). members.simi.ie is a separate gated portal — not used.
API:       Session-filter flow: GET <page> → PATCH /filter/<type> (years + engine type) → GET <page> (Inertia partial `totalRegistrationsTable`)
Variants:  Whole (passenger), Vans (LCV /lcv), HDV (HCV /hcv), Buses (/bus) — see §5
           All four use the identical flow against different routes/components.
HEV:       Reported natively (Petrol/Diesel Electric (Hybrid)) — a large slice in Ireland
FLEXFUEL:  Reported natively (Ethanol/Petrol, Ethanol/Diesel)
Backfill:  Full history re-fetched from source (2010-01+); 2008-2009 remain legacy rows
Schedule:  Twice-daily cron on the 1st–5th, 04:00 & 13:00 UTC (SIMI publishes very early in the month)
Scripts:   scripts/fetch_ireland.py
Workflow:  .github/workflows/fetch-ireland.yml
```

## 1. Migration note: Ireland was legacy-local with an old schema

Before this pipeline, `data/Ireland.csv` was maintained by the legacy local R
pipeline. The file was committed but used the **older 12-column schema without a
FLEXFUEL column**. This migration normalises it to the canonical 13 columns and
re-sources the data from SIMI directly. See §6 for the FLEXFUEL backfill gotcha
that this caused.

## 2. Why there's no clean API

`stats.simi.ie` is a Vite-built Laravel + Inertia.js app. There is no
query-param REST endpoint and no JSON-stat. We confirmed this by:

- The site root (`/`) is the **public passenger dashboard** (Inertia component
  `Public/Passenger`). Public routes (domain `stats.simi.ie`): `/` (passenger),
  `/lcv`, `/hcv`, `/bus`, `/filters/makes`, `/filters/models`, `/updating` —
  **all GET**.
- `members.simi.ie/stats/passenger` is a **separate, login-gated** portal
  (redirects to `/login`). We do **not** use it.
- The dashboard's numbers are **not** in the initial HTML and **not** drivable
  by GET query params. They load via Inertia **partial reloads** after a filter
  is stored server-side.

## 3. The session-filter flow (what the fetcher replays)

```
1. GET https://stats.simi.ie/
   → Set-Cookie: XSRF-TOKEN, <app>_session
   → HTML <div id="app" data-page="{...}"> embeds the Inertia asset "version"

2. PATCH https://stats.simi.ie/filter/passenger
   Headers: X-XSRF-TOKEN: <url-decoded XSRF-TOKEN cookie>
            Content-Type: application/json, X-Requested-With: XMLHttpRequest
   Body (JSON) — exactly what the public filter form sends:
     {
       "years":[{"name":2026,"value":2026}],
       "registration_type":{"name":"Total New Registrations","value":"new-total"},
       "engine_types":[{"value":"03","name":"Electric"}]      // [] = all engine types
     }
   → 302/303 on success. Stores the filter in the session.

3. GET https://stats.simi.ie/
   Headers: X-Inertia: true
            X-Inertia-Version: <version from step 1>
            X-Inertia-Partial-Component: Public/Passenger
            X-Inertia-Partial-Data: totalRegistrationsTable[,carsByEngineType,engineTypes]
   → JSON { props: { totalRegistrationsTable: { years:[2026], labels:["Jan",…],
              datasets:[{label:2026, data:[{count,change}, …]}], totals:[{count}] } } }
```

### The two non-obvious quirks

1. **Month filters are ignored (since autumn 2026).** Until September the
   route also honoured `month_from`/`month_to` (as OBJECTS
   `{"name":"April","value":4}`; bare integers 500), which is how single months
   were isolated. The server now drops those keys: the stored filter only
   keeps `years`, `registration_type` and `engine_types` (the public form never
   offered months). A "one month" request silently returns the **whole year to
   date**. Do not send them and never read a month from `carsByEngineType`.
2. **`X-Inertia-Version` must match** the asset version embedded in the page's
   `data-page`. A stale version returns **409** (Inertia version mismatch). The
   fetcher reads it fresh from the root HTML every run, so it self-heals when
   SIMI redeploys.

### Maintenance and fail-closed response handling

SIMI can temporarily redirect the public dashboards to `/updating`
(`Public/Updating`). That is **source downtime, not an empty registration
month**. Bootstrap does not follow redirects and requires the passenger
component and a valid asset version. A maintenance response stops before any
filter request. The shared `_request()` transport used for registrations and
rankings also rejects maintenance/unexpected redirects, non-200 responses,
non-JSON/empty bodies, wrong components and missing requested props. Filter
redirects must point back to the expected public dashboard; they are never
followed to another destination. No member/login route or alternative endpoint
is used.

A valid response must carry the requested props; the month table is checked hard
(see "Monthly counts per fuel" below). Unknown engine-type labels still fail
rather than being dropped. All variants are collected and checked before any
CSV is written, so a failed request or a failed guard does not write a partial
window. Registration errors propagate to workflow failure, preventing the
commit/render steps; the fetcher does **not** turn downtime into a successful
no-op. Retry the normal fetch after the public dashboard returns. The CSV
writer/schema and fuel mapping are unchanged.

**Observed failure, 2026-11-07 14:31 CET:** a public partial GET returned HTTP
302, `Content-Type: text/html`, `Location: https://stats.simi.ie/updating`.
The destination exposed component `Public/Updating` and the same asset version
as failed run [42301838042](https://github.com/LeRaffl/LeRaffl-Gallery/actions/runs/42301838042).
The old bootstrap followed the redirect, accepted that maintenance page, and
then attempted `.json()` on an unchecked partial redirect. This reproduces the
failure mechanism; the original run did not log its HTTP response, so its exact
status/body cannot be recovered from that log. This is a fail-closed client
repair, **not a claim that SIMI's maintenance is fixed**. Sanitized evidence and
offline synthetic healthy/error cases are covered by
`scripts/fixtures/ireland/maintenance.json` and `scripts/test_fetch_ireland.py`.

### Monthly counts per fuel

`totalRegistrationsTable` is the per-**month** series behind the page's "Total
Registrations" row, and it follows the engine-type filter. For every vehicle
category and every year the fetch window touches, the fetcher reads

1. the unfiltered table (month totals) together with `carsByEngineType`
   (year-to-date count per engine type) and `engineTypes` (the filter values the
   page offers), then
2. the same table once per engine type (`engine_types:[{"value":"03","name":"Electric"}]`, …),

and adds the engine types up per canonical column (§4). Nothing is estimated or
differenced; each cell is a number SIMI publishes. A year is accepted only if

- every engine-type label is mapped,
- the table has years `[Y]`, month labels `Jan, Feb, …` and `totals` equal to the
  sum of its months (shorter engine-type series are padded with zero, which the
  next check would catch if wrong),
- for **each month** the engine types add up to the unfiltered month total,
- for **each engine type** the months add up to its `carsByEngineType`
  year-to-date count, and the month totals to the year-to-date total.

Validation of 2026-11-28 (public pages): all four variants, Jan–Oct, 0 mismatches;
Jul–Sep within 0–34 units of the 2026-10-01 fetch (SIMI restated), October cars
2,480 (monthly table; press release 2,501, BEV 1,091 vs 1,092), LCV 1,739 (press
1,727), HGV 205, buses 7; the year-to-date totals 130,711 / 33,666 / 2,585 / 484
match the page.

**What went wrong on 2026-11-28:** the old flow isolated a month
via `month_from`/`month_to` and read `carsByEngineType`. After SIMI stopped
applying month filters every request returned the year to date, the fetch wrote
130,711 (cars) to July–October and the flyers/posts were rendered from it. The
repair above plus the guards in §9 make that impossible to repeat silently.

## 4. Column mapping

`carsByEngineType` dataset **label** → canonical column (Ireland reports HEV and
ethanol/flexifuel natively, like Sweden):

| SIMI engine-type label | Canonical |
|---|---|
| `Electric` | `BEV` |
| `Petrol Electric (Hybrid)` | `HEV` |
| `Diesel Electric (Hybrid)` | `HEV` |
| `Petrol/Plug-In Electric Hybrid` | `PHEV` |
| `Diesel/Plug-In Electric Hybrid` | `PHEV` |
| `Petrol` | `PETROL` |
| `Diesel` | `DIESEL` |
| `Ethanol/Petrol` | `FLEXFUEL` |
| `Ethanol/Diesel` | `FLEXFUEL` |
| `Gas`, `Petrol / Gas`, `Diesel / Gas`, `Hydrogen`, `Other` | `OTHERS` |

`TOTAL` is the sum of the mapped cells. The mapper raises `RuntimeError` on an
unknown label so a newly-introduced engine type is caught rather than dropped.
Like Denmark/Finland/Sweden, FLEXFUEL gets its own TTM stacked-shares slice and
folds into the brown ICE line of the BEV/PHEV/ICE three-curve; HEV is a large
slice in Ireland and renders distinctly.

## 5. The four variants

Each SIMI vehicle-category dashboard is its own Inertia page driven by the
*identical* session-filter flow — only the route, the component name, and the
`/filter/<type>` path change. `VARIANT_CONFIG` in the fetcher maps them:

| Variant | CSV | Route | Component | Filter | Definition |
|---|---|---|---|---|---|
| `Whole` | `data/Ireland.csv` | `/` | `Public/Passenger` | `passenger` | Passenger cars (M1) |
| `Vans` | `data/Ireland_Vans.csv` | `/lcv` | `Public/Lcv` | `lcv` | Light Commercial — N1, ≤ 3.5 t (vans/pickups) |
| `HDV` | `data/Ireland_HDV.csv` | `/hcv` | `Public/Hcv` | `hcv` | Heavy Commercial — N2/N3, > 3.5 t goods (lorries, box vans, articulated tractor units) |
| `Buses` | `data/Ireland_Buses.csv` | `/bus` | `Public/Bus` | `bus` | Buses & coaches (M2/M3) |

This matches the cross-country convention (Vans = N1, HDV = N2/N3 heavy goods,
Buses = M2/M3) used for Denmark/Finland/Netherlands. **Note** Ireland's HDV
(Heavy Commercial) *includes* articulated tractor units — the full N2+N3 goods
definition; Denmark's HDV was deliberately narrower (Lorries only, excluding
road tractors). Both are defensible; the difference is documented here and in
[11-source-denmark.md](11-source-denmark.md).

All four are backfilled to 2010-01 (Vans/HDV 196 months, Buses 183 — early
months with zero bus registrations are skipped). Commercials are diesel-dominated
with electrification just starting (HDV BEV ≈ 1–2% recently), so their fits are
deliberately noisy — that volatility is itself the signal.

## 6. Backfill & the FLEXFUEL completeness gotcha

The first migration only wrote FLEXFUEL on the trailing-window months it
fetched, leaving the legacy rows with an **empty** FLEXFUEL. That half-filled
column broke the TTM stacked-shares plot: `compute_ttm_long`
([R/data.R](../../R/data.R)) uses a **strict** rolling sum — a fuel column's
12-month window is only valid when *every* month in it is non-NA, and *every*
present column must have a complete window. A column that's empty for older
months but populated recently makes the strict window NA for the recent period
→ the whole plot is skipped ("nothing to plot").

**Fix:** re-fetch the **full source history** so every month carries the
complete engine-type split (`python scripts/fetch_ireland.py --since 2008-01`).
The SIMI dashboard has data from **2010-01**; months it returns as 0 are skipped
(`TOTAL == 0`), so:

- 2010-01 → present: FLEXFUEL populated (ethanol split out correctly, e.g.
  2010-12 = 18 — previously folded into OTHERS in the legacy data).
- 2008-2009: remain legacy rows with empty FLEXFUEL (SIMI has no data that far
  back). They're > 1 year before the plotted TTM window, so the TTM simply
  starts ~2011 and is unaffected.

**Lesson for future migrations:** when adding a new fuel column to a country
that already has history, populate it for the *entire* span you intend to plot,
not just the months you happen to touch — otherwise the strict TTM window
silently drops the plot.

## 7. Schedule and idempotency

`fetch-ireland.yml` runs **twice daily on the 1st–5th and once daily to the
12th** (`cron: '0 4 1-12 * *'` and `'0 13 1-5 * *'`). SIMI publishes the new
month very early, usually on the 1st, so we poll early and often within that
window; the early-exit makes runs no-ops once the previous month is in the CSV.
The days to the 12th cover a late month: in November 2026 SIMI showed its
`/updating` page through the whole 1st–5th.

Each active run re-fetches a **trailing window** of recent months
(`--months`, default 4) and upserts, so SIMI's routine revisions of recent
months are absorbed (the maintainer accepted backward corrections). The
`previous_month` early-exit stops the daily polling once the new month lands;
revisions to a month after it's locked are picked up in the next month's polling
window. `--since YYYY-MM` overrides the window for a one-off backfill;
`--force` skips the early-exit and allows the two soft guards of §9 (a >50%
revision, a month far from last year's). It cannot override the structural ones.

04:00 / 13:00 UTC are free slots (clear of the 03:17–11:00 fetch crowd).

## 8. Workflow data flow

```mermaid
flowchart TD
    Cron["Cron 1-5 * 04:00 & 13:00 UTC<br/>or workflow_dispatch"]
    Cron --> Fetch["scripts/fetch_ireland.py"]
    Fetch -->|"GET /"| Boot["stats.simi.ie<br/>cookies + Inertia version"]
    Fetch -->|"per year and engine type: PATCH /filter/passenger"| Filter["session filter"]
    Fetch -->|"GET / Inertia partial totalRegistrationsTable"| Data["monthly counts per engine type"]
    Data --> Fetch
    Fetch -->|"consistency + guards, then write"| Fetch
    Fetch -->|"upsert (13-col)"| CSV["data/Ireland.csv"]
    CSV -.->|"if changed"| GA["EndBug/add-and-commit"]
    GA --> Dispatch["gh workflow run render-country.yml<br/>(country=Ireland, once with the touched variants)"]
    Dispatch --> Render["R/render_country.R"]
```

Single variant ⇒ no parallel-render push race.

## 9. Known fragility

| Failure mode | What happens | Diagnostic / fix |
|---|---|---|
| SIMI redirects to `/updating` | explicit maintenance error, nonzero exit; no fabricated data or success | Wait for the public dashboard to return, then retry the normal fetch |
| Unexpected redirect, non-JSON or malformed partial | explicit source error, not an empty month | Inspect the public response; do not follow login/member routes or substitute zeros |
| SIMI redeploys (new asset version) | `X-Inertia-Version` mismatch → 409 | Self-heals: the fetcher reads the version fresh from `/` each run |
| Month filter ignored (current behaviour) | `month_from`/`month_to` are dropped, a "month" request returns the year to date | The fetcher no longer sends them; it reads `totalRegistrationsTable` (§3) |
| Engine types do not add up to the month total, or months not to the year-to-date breakdown | `SimiSourceError`, nothing written | Inspect the public page; never fill the gap by hand-differencing |
| Same fuel split in two months of one run, or a month total ≥ the year-to-date total | `FetchGuardError`, nothing written, **not** overridable | The month was not isolated — the 2026-11-28 signature |
| Existing cell revised >50% (and ≥10 units), or month outside 0.1×–5× of the same month a year earlier (prior ≥100) | `FetchGuardError`, nothing written | Check the source; re-run with `--force` only if the change is real |
| SIMI adds a new engine type | mapper raises `RuntimeError("unmapped engine-type label …")` before commit | Add the label to `LABEL_TO_COL` |
| Inertia prop renamed (`carsByEngineType`) or invalid/missing counts | explicit source error; no partial-window upsert | Verify the public dashboard contract before changing the parser |
| `/filter/passenger` route/shape changes | PATCH 404/422/500 | Re-inspect the dashboard's filter PATCH (capture the real request in a browser) |
| SIMI restates recent months | small restatements are upserted; >50% moves fail the guard (above) | Verify against the public page |
| New FLEXFUEL/other column left half-filled | TTM plot skipped ("nothing to plot") | Backfill the column across the full plotted span (see §6) |

## 10. Maintenance recipes

### Force a full re-backfill

```sh
python scripts/fetch_ireland.py --since 2008-01    # skips the 2008-09 empty months
```

### Force-refetch just the recent window

```sh
python scripts/fetch_ireland.py --force --months 6
```

### Re-capture the request flow if SIMI changes the SPA

The flow was reverse-engineered with a headless Playwright trace:
1. Load `https://stats.simi.ie/`, log all non-asset XHR/fetch responses → reveals
   the Inertia partial prop names (`carsByEngineType`, `totalRegistrationsTable`, …).
2. Open the FILTERS panel, click "Apply Filters", capture the PATCH to
   `/filter/passenger` (method, body shape, 303 status).
3. Replicate with `requests` (cookies + `X-XSRF-TOKEN` + Inertia headers).

## 10b. Top makes (`market/ireland_top.json`) from year-to-date snapshots

The dashboard ranks makes (`carsByMake`) only for the stored filter, which is a
whole year to date since SIMI dropped the month filter (§3) — there is no
single-month make or model ranking any more. Two files carry what the
fetcher derives instead:

| file | content |
|---|---|
| `market/ireland_snapshots.json` | **Snapshots**: the complete year-to-date make list per class (BEV, PHEV, HEV, PETROL, DIESEL, FLEXFUEL, OTHERS) of **all four variants**, plus the monthly class series of the same fetch. One snapshot per month it runs through (`"2026-10"` = Jan–Oct 2026), newest 15 kept. Also `underivable`: months whose makes could not be derived, with the reason. |
| `market/ireland_months.json` | The month store (as for every `*_months.json` fetcher): make counts per month and class. Created at the first derived month, seeded from the existing top file. |
| `market/ireland_top.json` | The published top list (schema 3), rebuilt from the store by `market_top.build_top_monthly`. |

**Capture (every fetch, no extra request).** The per-engine-type request that
reads the month table also asks for `carsByMake` (`totalRegistrationsTable,carsByMake`,
`carsByMake` optional). A snapshot is stored only if, per engine type, the make
units add up exactly to that engine type's year-to-date count from the month
table, and per class to the monthly series — an incomplete list is no snapshot
(the month counts of the fetch are unaffected). The newest snapshot of a
`through` month replaces the older one (it carries SIMI's latest restatements);
once the next month is published nobody writes to it any more.

**Cut-off and month reference.** `through` is the last month with data in the
month table of the very same fetch, and the fetch is only accepted when that
table, the engine-type breakdown and the make lists all give the same
year-to-date. Hence a snapshot never contains part-data of a later month: the
dashboard's daily data may run to late November (`environments[].data_up_to`,
26/11/2026), but the year-to-date on the page — and every snapshot — ends with
the monthly table (`environmentDate` 31/10/2026, stored with each snapshot as `environment_date` 2026-10-31).
The first snapshot (all four variants, through **2026-10**, taken 2026-11-28)
is committed with the repair; its October month table matches the CSVs
(passenger cars 2,480).

**Derivation (`derive_month_makes`).** Make counts of month M = snapshot(M) −
snapshot(M−1) of the same year (January: the snapshot itself). Accepted only if
in each of the five ranked classes the makes add up **exactly** to that class's
month total in the month table, no make shrinks, and the two snapshots are
consecutive. SIMI restates earlier months from time to time; the difference
then contains the restatement, the residual is non-zero, and the month is
written to `underivable` (no guessing, nothing changes, one warning). Such a
month stays a gap in the list (`window.missing`); the next month is derived on
its own. A month with no snapshot before it is not derivable either — this is
the case for **2026-10** (the first snapshot is the October one), so the list
resumes with **2026-11**, derived on the first run after SIMI publishes it.
`top_attempt_needed` skips every request for a month that can never be derived.

**Build.** An accepted month is added to the store; `ireland_top.json` is rebuilt
from it. The store is seeded once from the existing top file — whose single
months only carry their top ten makes plus the rest — and `months_from_top`
refuses to start unless every historical month rebuilds to exactly what the file
shows, so the historical entries are kept as they are. Consequences: months
derived from snapshots carry all their makes (top ten + the class total, as
before) but **no models** (the dashboard has none per month), so the
twelve-month model ranking is left empty until its whole window consists of
models-bearing months; and the twelve-month brand ranking sums months of which
the pre-2026-11 ones only know their top ten, so a brand that sat outside a
month's top ten there is under-counted until those months leave the window.

**Considered and rejected: October from the stored months (checked 2026-11-28).**
October per make = year to date minus the stored Jan–Sep months works only for
makes that sit in the stored top ten of *every* month; that is 5–7 makes per
class (BEV: VW, Skoda, Kia, BYD, Hyundai = 457 of 1,091; Tesla, MG, Toyota,
Renault, BMW, … are not), so no October top ten is determinable and no make
outside the list can be shown to be smaller than place ten. The stored months
are also pre-restatement: Jan–Sep per class are now 5 / 1 / 20 / 1 / 2 units
lower (BEV / PHEV / HEV / PETROL / DIESEL) than stored, which lands in the
subtracted makes in unknown shares. October therefore stays a gap. Part-data of
November is excluded (month table November = 0 and the make lists add up to the
table through October).

The workflow commits `market/ireland_snapshots.json`, `market/ireland_months.json`
and `market/ireland_top.json`, listed as the one pathspec `market/ireland_*.json`:
the commit action runs a single `git add`, and a path that does not exist yet
(`ireland_months.json` before the first derivable month) would abort it and
leave the CSVs uncommitted while the run still shows green. The top refresh runs behind `market_top.guarded`
(a warning annotation, never a failed fetch). `--probe` (workflow input `probe`)
logs the dashboard props and filter options without writing.

## 11. What is **not** in this pipeline

- members.simi.ie. The gated member portal is unused; everything comes from the
  public dashboard.
- Mopeds / motorcycles and other non-car SIMI categories (only the four
  car/commercial/bus dashboards are ingested — see §5).
- Pre-2010 history from SIMI (the dashboard has none; 2008-2009 are legacy rows).
- A browser at runtime (Playwright was reverse-engineering only).
