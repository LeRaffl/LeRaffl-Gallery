---
country: Netherlands
slug: netherlands
method: scrape
summary: New-vehicle registrations for the Netherlands, sourced from RDW (the Dutch vehicle authority)
  via the duurzamemobiliteit BI portal.
source_name: duurzamemobiliteit.databank.nl (Swing 7.1, ABF Research)
source_url: https://duurzamemobiliteit.databank.nl/
underlying: RDW — Rijksdienst voor het Wegverkeer
auth: none
cadence: daily cron, 1st–15th of the month
variants:
- Whole
- Used
- HDV
variant_notes:
  Whole: New passenger cars (Instroom Personenauto Nieuw).
  Used: Imported used passenger cars at first Dutch registration (Personenauto Occasion import).
  HDV: New heavy commercial vehicles (Zware bedrijfsvoertuigen) — broader than EU N2/N3.
hev_split: true
hev_note: "Whole from 2023-07: Swing's petrol is split by the RDW open-data register's counted share of non-plug-in hybrids (RDW's NOVC-HEV class, full and mild hybrids, as ACEA's HEV) of HEV + pure petrol in the month, cars still in the country; every other column stays Swing's. 2018-01 to 2023-06 carry the same split as a flagged estimate (it agrees with ACEA's quarterly share within about half a point from 2020); 2011-2017, which have no petrol/diesel split, carry HEV = TOTAL x the register's HEV share of all the month's cars. Used and HDV have no HEV column — hybrids are inside petrol/diesel."
fcev: folded into OTHERS (~1 unit/month Whole, ~30/month Used)
backfill: pre-2018 Whole rows already in data/Netherlands.csv
scope_note: HDV ≈ Zware bedrijfsvoertuigen, not a strict EU N-class.
column_map:
  BEV: BEV
  PHEV: PHEV
  Benzine: PETROL (minus HEV from 2018-01)
  NOVC-HEV (register share): HEV (from 2018-01; an estimate before 2023-07)
  Diesel: DIESEL
  Overig + FCEV: OTHERS
caveats:
- Swing doesn't split hybrids out of petrol. For Whole from 2023-07 its petrol is split by the HEV share the RDW register counts record by record; the share, not the register's absolute counts, because cars exported or scrapped since have left the register.
- "2018-01 to 2023-06 HEV is an estimate: Swing petrol × the register's HEV share of HEV + petrol in the month (reference/nl_register_fuel_split.csv). 2011–2017 rows have no petrol/diesel split, and BEV/PHEV of 2011–2016 are year figures placed by the register's months (monthly_est), so their HEV = TOTAL × the register's HEV share of all the month's cars, and petrol and diesel stay blank."
- "HEV is RDW's NOVC-HEV class from the type approval, full and mild hybrids together (as ACEA's HEV, and as Switzerland's and Estonia's register HEV here). Checked 2026-11-21 by electric power, under 25 kW being a mild hybrid. That was 19% of the class in 2019-06, 54% in 2022-06 and 40% in 2026-09 (Suzuki, Mazda, Audi 12 V, VW eTSI, Ford EcoBoost Hybrid, the Stellantis 48 V Hybrid). ACEA's 2018–2019 NL count did not include them yet: the register runs 13–30% above it then, within 5% from 2020."
- Publication date varies within the first half of the month.
- The portal blocks GitHub Actions and Cloudflare IPs; data is fetched via a Deno Deploy relay.
fetcher: scripts/fetch_netherlands.py
workflow: .github/workflows/fetch-netherlands.yml
fragility_doc: docs/architecture/10-source-netherlands.md
data_file: data/Netherlands.csv
market_breakdown: market/netherlands_top.json
market_designation_note: a "designation" is RDW's trade name with the brand prefix and the engine, power and trim codes removed, so the versions of one model rank together (ID.4 PRO 210KW and ID.4 GTX → ID.4).
market_powertrain_note: Powertrain from RDW's fuel table — BEV is electricity as the only fuel, PHEV an externally chargeable hybrid, HEV a non-plug-in hybrid (NOVC-HEV, full or mild), petrol the only combustion fuel with no hybrid class — the same split as the chart's Whole. New means first admitted on the day of the first Dutch registration, as in the chart, and cars exported since still count, as they did in the chart's month. Diesel is not ranked — the register's diesel new cars are mostly motorhomes the chart's diesel does not count. Counted from the register record by record, so a month can differ from the chart's total by about 1–3%; hybrids and petrol match the chart's petrol within about 1%, the plug-ins run about 1–2% above it.
market_breakdown_extra:
- path: market/netherlands_used_top.json
  id: market-used
  heading: Who sells the imported used electrified cars
  class_labels:
    PETROL: Petrol, hybrids included (the Used chart does not split them)
  note: "Imported used passenger cars at their first Dutch registration (the Used variant): cars that were admitted, and usually driven, abroad before they were registered here. Counted from the register as first registration in the month with a first admission before that day; about 1–3% above the Used chart's total, each class within about 1%."
---

# 10 · Source: Netherlands (duurzamemobiliteit.databank.nl / RDW)

The Netherlands pipeline is more involved than most other countries because
the upstream data is served from a proprietary BI tool, not a static Excel
or open CSV. This document records what we built, why, and how to maintain
or extend it. Audience: future contributors and LLMs picking the work up
cold.

> The same playbook is the template for Denmark, Sweden, Finland, Norway
> (planned), which all expose their registration data via BI portals rather
> than flat files. Re-use the patterns; don't expect identical endpoints.

## TL;DR

```
Source:    duurzamemobiliteit.databank.nl (Swing 7.1, vendor: ABF Research)
           Underlying data: RDW (Rijksdienst voor het Wegverkeer)
Auth:      None required (anonymous session; the server sets swing_* cookies)
API:       Three saved Swing workspace templates, opened like the viewer's SPA:
           GET /viewer?workspace_guid=T → POST api/workspace/<ws>/presentationfromurl
           → GET api/workspace/<ws>/presentation/<id> (table JSON). Since 2026-09;
           the old GetTableStart flow answers 404.
Variants:  Whole, Used, HDV   (three separate CSV files)
HEV:       Not split by RDW (folded into Benzine/Diesel upstream); no HEV column
FCEV:      Folded into OTHERS (~1 unit/month for Whole; ~30/month for Used)
Backfill:  Pre-2018 Whole rows already in data/Netherlands.csv
Schedule:  Daily cron, 06:30 UTC; early-exit per variant once last month is in
Scripts:   scripts/fetch_netherlands.py   (monthly scraper)
Workflow:  .github/workflows/fetch-netherlands.yml
IP block:  duurzamemobiliteit.databank.nl blocks GitHub Actions Azure IPs
           (TCP-drop, errno 101) AND Cloudflare egress IPs (HTTP 403).
           Fix: route via a Deno Deploy relay (Google Cloud egress). See §13.
           The relay must be the 2026-09 version (POST support) — the SPA's
           API is POST/JSON.
Secrets:   NL_FETCH_RELAY  — https://<project>.deno.dev/fetch?url=
           NL_RELAY_TOKEN  — shared secret set in Deno env + GitHub secret
           NL_PROXY        — optional socks5/http proxy (overrides relay)
```

## 1. Why this is hard

`duurzamemobiliteit.databank.nl` is a [Swing 7.1](https://www.abfresearch.nl/)
dashboard ("Swing" is ABF Research's product, formerly named "Jive" — both
strings appear in the URLs and JS bundles). It has no documented public API,
no OData/JSON-Stat endpoint, and no per-country CSV downloads at stable URLs.

The UI does expose a CSV export button per pivot, but the export is gated
behind a session-bound workspace handle that doesn't survive a fresh `curl`
unless you replay a specific sequence of dimension-selection calls. We tried
both paths:

| Approach | Verdict |
|---|---|
| Reverse-engineer the JSON endpoint and replay dimension-toggle calls | Works but ~12 HTTP calls per variant in a brittle ordering; breaks if Swing changes any one item code |
| Have the maintainer save a permalink per variant in the Swing UI and open each one | Picked. 3 HTTP calls per variant (§2). The saved permalinks (`?workspace_guid=...`) are stable as long as nobody deletes them in the maintainer's Swing account — they survived the September 2026 viewer migration |
| Use CBS Statline OData as an alternative source | Rejected — different granularity, ~6 week publication lag, and doesn't split Used / HDV the way we need |

## 2. The Swing endpoint flow

Each variant maps to one saved-permalink URL of the form:

```
https://duurzamemobiliteit.databank.nl/viewer?workspace_guid=<TEMPLATE_GUID>
```

Since **September 2026** the viewer is a client-side SPA with a REST/JSON API
(`/viewer/api/…`). Opening a permalink is no longer done by the server: the
page only creates an anonymous **session workspace**, and the SPA's own
JavaScript then asks the API to copy the saved workspace into it. The fetcher
does exactly what the SPA does (`open_presentation`):

```python
# 1. Hit the permalink with an empty cookie jar (relay: 302 → /viewer/account/login
#    → 302 back). Cookies: .AspNetCore.swing_auth_viewer, swing_token, swing_profile, …
GET /viewer?workspace_guid=<TEMPLATE_GUID>
    → HTML with   Globals.workspaceId = "<SESSION_WS>"   and  <html data-page-type="Index">

# 2. Ask the API to open the saved workspace in the session workspace. The SPA sends
#    every query parameter of its URL as "entries"; there is only workspace_guid.
POST /viewer/api/workspace/<SESSION_WS>/presentationfromurl
     headers: Content-Type: application/json, X-Page-Type: Index, Referer, Origin,
              (__RequestVerificationToken if the page has that input — it does not today)
     body:    {"entries": {"workspace_guid": "<TEMPLATE_GUID>"}}
    → {"presentationID": "<id>", "isValid": true, …}

# 3. Read the presentation. It carries the whole table — no paging.
GET /viewer/api/workspace/<SESSION_WS>/presentation/<id>
    → {"title": "Instroom Personenauto Nieuw - Nederland",
       "info": {"period": "30 september 2023 - 31 augustus 2026", "source": "Brondata: RDW - Bewerkt door: RVO"},
       "table": {"colCount": 6, "headColCount": 1, "headRowCount": 1,
                 "columnHeaderRows": [{"cells": [{"text": "Maand"}, {"text": "BEV"}, …]}],
                 "rows": [{"cells": [{"text": "30 september 2023"}, {"text": "10.075"}, …]}]}}
```

`colCount` counts the **value** columns (Whole 6, Used 12); every header level
and row carries `headColCount + colCount` cells. `swing_table_to_legacy` checks
that and raises if a level or row does not add up, instead of letting labels
slide. Where a header cell spans columns (Used: each fuel over `> 90 dgn` /
`<= 90 dgn`, `colSpan: 2`) the payload already contains the empty type-4
continuation cell behind it — adding them again once shifted every fuel two
columns while the totals still matched (found by the first dry run).

The endpoints, headers and request bodies were read from the viewer's own
bundle (`/viewer/js/common.js`: `addPresentationFromUrl`, the `fetch` wrapper
that adds `X-Page-Type` and `__RequestVerificationToken`) with the workflow's
probe mode (§11). `GET …/presentationfromurl` answers 405 — it is POST only, so
the relay has to forward POSTs (§13).

**Important nuance**: the `?workspace_guid=...` in the URL does *not* survive
into the session as-is. The GUID in the page (`Globals.workspaceId`) is a fresh
session workspace, different on every request; the template GUID only travels
in the POST body. So if you log the HTTP traffic you will see two different
GUIDs, exactly as before the migration.

### History: the old flow (until 2026-09)

Swing 7.1 rendered the workspace on the server: `GET /viewer?workspace_guid=T`
returned HTML with `WsGuid: "<session>"` and the pivot came from
`GET /viewer/Presentation/GetTableStart?workspaceGuid=<session>` (first ~70 rows)
plus `GetTableRows` for the rest, as `{headRows, headCols, rowData}`. The viewer
was migrated to the SPA in early September 2026; from 2026-09-05 every run failed
(`WsGuid not found`), and a first debugging attempt that only swapped in
`Globals.workspaceId` ended in a 404 on `GetTableStart`, which is gone. The
parsers still expect the old `{headRows, headCols, rowData}` shape — the adapter
`swing_table_to_legacy` produces it from the new JSON, so Whole, Used and HDV kept
their parse path.

## 3. The three variants and why we split them

| Variant | File | Display label | Swing pivot | Saved permalink |
|---|---|---|---|---|
| `Whole` | `data/Netherlands.csv` | Netherlands | Instroom Personenauto Nieuw | `29fcfefb-b82b-47cb-a601-b7c31ebd2901` |
| `Used` | `data/Netherlands_Used.csv` | Netherlands (Used) | Personenauto Occasion import (sum of `> 90 dgn` and `<= 90 dgn`) | `7f40022a-d4cf-4030-abaf-adf5edf412b3` |
| `HDV` | `data/Netherlands_HDV.csv` | Netherlands (HDV) | Zware bedrijfsvoertuigen Nieuw | `3ca8fa6f-52a6-4b29-8f43-7bae5200c74c` |

> **Period dimension — use the rolling window, not a fixed month list.**
> The original permalinks (`a7d36cf5…`, `ffaf2d83…`, `992eb09a…`) had a
> *static* month selection that silently capped at 2026-04: the fetch kept
> succeeding but never saw newer months, because opening the saved workspace
> reproduces exactly the months that were ticked when it was saved. Re-saved
> 2026-07 using Swing's **"last N months" option (N=36)**, which is dynamic —
> new months appear automatically. If you ever re-save these, keep the rolling
> window; don't tick individual months. The 36-month window always overlaps
> the CSV's existing tail and `upsert` never deletes rows, so the pre-2018-→
> history is untouched.

### Why three CSV files instead of one with a `variant` column

The architecture (see [03-data-objects.md](03-data-objects.md)) anticipated
per-variant files but had not activated them. Netherlands is the first
country to use the new layout because the maintainer wanted Used and HDV
to feel like distinct entries in the gallery (separate ranking rows,
separate trajectory pages, separate post text), and because the previous
single-CSV approach had two practical pain points:

1. PR diffs touched all three slices even when only one variant updated.
2. The `render-country.yml` dropdown could pick a variant that didn't exist
   in the CSV, producing a confusing "no rows for variant 'Foo'" stop
   instead of the much clearer "missing data file: data/Foo_Bar.csv" stop.

[R/render_country.R](../../R/render_country.R) resolves
`data/<Country>_<Variant>.csv` first and falls back to
`data/<Country>.csv` so countries that haven't migrated yet still work.

### Why "Used" and not "Used Imports"

Earlier the variant was called "Used Imports" in `params.csv` (matching
the literal Dutch UI label "Occasion import"). The maintainer wanted the
shorter "Used" in the UI dropdown and in the gallery card title. The
variant key, the CSV filename, the `params.csv` row, the `weights.csv`
row, and the flag asset (`assets/flags/netherlands_used.png`) all carry
the short name. There is no override map keeping the long name alive
elsewhere — search-and-replace was the cleanest path.

### Why "HDV" maps to *Zware bedrijfsvoertuigen* and not *Vrachtauto*

"Heavy Duty Vehicle" has no perfect single-category equivalent in the RDW
taxonomy. The closest single bucket is *Zware bedrijfsvoertuigen* (heavy
goods vehicles, conceptually N-class trucks at ≥3500 kg). This is an
approximation: it under-counts a few edge categories (buses) and isn't
strictly aligned with the EU N-class definitions other country sources use.
For the gallery's cross-country HDV ranking the approximation is
acceptable. Revisit if a stricter definition becomes important.

## 4. Column mapping

Source columns (Swing pivot, Dutch labels) → canonical CSV columns:

| Swing label | Canonical column | Notes |
|---|---|---|
| `BEV` | `BEV` | |
| `PHEV` | `PHEV` | |
| `Benzine` | `PETROL` | Includes non-plug-in hybrids (Swing doesn't split them out); Whole: split by the register share |
| `Diesel` | `DIESEL` | Includes diesel-HEV |
| `Overig` + `FCEV` | `OTHERS` | FCEV folded — single-digit units/month for Whole, ~30/month for Used. Negligible effect on the ICE/BEV trajectory and the headline TTM stack. |
| (register) | `HEV` | Whole: Swing petrol × the RDW register's `NOVC-HEV` share, see "HEV from the register" below (an estimate before 2023-07); blank for Used/HDV |

### HEV from the register

The Swing pivots do not separately show full-hybrid registrations. They land in
the `Benzine` or `Diesel` bucket. The record-level open-data fuel table
(`8ys7-d773`, §11b) *does* flag them — `klasse_hybride_elektrisch_voertuig =
NOVC-HEV` — so for **Whole from 2023-07** the fetcher splits Swing's petrol
with it:

- The register counts the month's plates: **HEV** = a `NOVC-HEV` row and
  electricity; **pure petrol** = petrol as the only fuel with no hybrid class
  (`plate_bucket`). A combustion car RDW files under `NOVC-FCHV` keeps its
  fuel; a real fuel-cell hybrid is OTHERS.
- The row's **HEV** = Swing's `Benzine` × register HEV / (HEV + pure petrol),
  rounded; **PETROL** = the rest of Swing's `Benzine` (`enrich_swing`).
- **TOTAL, BEV, PHEV, DIESEL and OTHERS** stay Swing's, so the row sums as
  Swing published it.
- Why the share and not the counts: the register is today's, Swing counted
  the month soon after it. Cars exported or scrapped since are missing from
  the register's counts (HEV ran about 3% low, 2023-07 – 2026-10), but they
  hardly move the share. September 2026: share method 8,617 HEV, absolute
  count 8,254, ACEA/RDC 8,601. Until 2026-11-21 the branch wrote the counts
  with OTHERS as the slack; those 40 months were re-derived from Swing's
  values.
- **What HEV holds.** `NOVC-HEV` is the hybrid class of the EU type
  approval (certificate of conformity), so it is every non-plug-in hybrid:
  full hybrids (Toyota, Renault E-Tech, Hyundai/Kia HEV, Honda e:HEV, Nissan
  e-Power) **and** mild hybrids (12 V and 48 V belt starters). The fuel
  table has the electric power (`netto_max_vermogen_elektrisch`). Checked
  2026-11-21 with a temporary CI probe, cars still in the country, under
  25 kW counted as mild (full hybrids start at about 30 kW):

  | Month | NOVC-HEV plates | of which under 25 kW | typical mild models |
  |---|---|---|---|
  | 2019-06 | 2,779 | 19% | Audi A4/A6 (2 kW), Mazda3, Suzuki Swift, Mercedes EQ Boost |
  | 2022-06 | 6,274 | 54% | Nissan Qashqai (2022), Ford Focus/Puma, Fiat 500, Kia Stonic, VW/Audi/Škoda 48 V |
  | 2026-09 | 8,254 | 40% | Peugeot 2008/208 (16 kW), Suzuki Swift, VW T-Roc, BMW 120, Ford Puma, Mazda CX-5 |

  So the column is "full + mild hybrids", the same as ACEA's HEV, Czechia's,
  Italy's, Spain's and the other EU register countries here (Switzerland,
  Estonia), and not the glossary's narrower "full hybrid" or France's and
  the UK's split, where mild hybrids sit in petrol. A power split
  would be possible for the Netherlands alone, but Finland's register has
  no such field, so both stay on the ACEA definition.
- One cohort for the whole series (`HEV_COHORT`, chosen by `--backfill-hev`'s
  `window_cohort`), and a month only where that cohort's plate count is inside
  2% of Swing's TOTAL. The row's `notes` names the cohort.

How it stays current (`fetch-netherlands.yml`, every run):

1. Swing's 36-month window is upserted as before. A month that already has the
   split keeps its HEV share, applied to Swing's new petrol; every other
   column takes Swing's new values (`carry_register_split`).
2. `fill_register_hev` counts every Whole month from 2023-07 that has no split
   yet — normally just the new month, at most `HEV_MAX_MONTHS` per run, newest
   first — and writes only those lines (invariant 2). It also runs when the CSV
   is already current, so a month RDW could not serve is retried the next day.
   It is guarded: an RDW failure never stops the Swing data from being
   committed; that month's HEV is blank until the next run fills it.
3. The brand tables (`market/netherlands_top.json`) use the same classes:
   Whole ranks HEV and pure petrol (`market_class`); Used keeps hybrids in
   petrol, like its CSV.

**Before 2023-07 (estimates, filled 2026-11-21).** The counted window starts
where one cohort stays within 2% of Swing (see the plan below). Before it,
so the charts show hybrids for their whole span, every month carries a
flagged estimate from the same register (`scripts/backfill_hev_history.py
--method register`; the split saved as `reference/nl_register_fuel_split.csv`,
2011-01 – 2024-06, both cohorts):

- **2018-01 – 2023-06**: HEV = Swing's petrol × the register's HEV share of
  HEV + pure petrol (`--cohort stay`), the same formula as the live months.
  A share hardly depends on the cohort (stay and since-exported plates
  differ by at most 0.5 points). Against ACEA's quarterly HEV share of HEV +
  petrol (`reference/acea_country_quarterly.csv`) it is within 0.5 points
  2020–2022 except 2022-Q3 (ACEA 3.5 higher), and 0.5–2.8 points above ACEA
  in 2018–2019.
- **2011-01 – 2017-12**: these rows (the maintainer's sheet) have BEV, PHEV
  and TOTAL only. Their BEV and PHEV are year figures: smoothed over the year
  until December 2026, from 2011 to 2016 now placed by the RDW register's
  months and labelled `monthly_est`. PHEV 2014 was the plug-in stock at year end
  (36,936) and is now ACEA's count (11,732); seven TOTALs were corrected
  ([67](67-data-corrections.md)). HEV =
  TOTAL × the register's HEV share of *all* the month's cars, the
  since-exported plates included (`--cohort with_exports`: many 2015–16
  plug-ins left the country). Petrol and diesel stay blank (invariant 4).
  Not the share of TOTAL − BEV − PHEV: the December 2015 plug-in rush (27%
  of the register's cars that month) was missing from the smoothed PHEV and
  would have inflated HEV to 13.5% of the month instead of 9.7%.

How close to ACEA (HEV count per year, ACEA's quarterly releases):

| | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| ACEA | 14,992 | 21,499 | 11,618 | 17,667 | 20,513 | 24,455 | 46,628 | 71,757 | 80,890 |
| this CSV | +9% | −17% | +7% | +24% | +13% | +30% | +5% | −1% | −4% |

Quarters scatter more than years (2015: register low in Q1–Q2, high in Q4,
the December rush before the 2016 company-car tax change). The 2018–2019
gap is the mild hybrids: the register's `NOVC-HEV` class holds them (19%
of the class in 2019-06, by electric power, see "What HEV holds"), ACEA's
NL count did not yet; take them out and 2019 lands about 5% above ACEA.
Every month of the series, live ones included, uses that same class, so
the series is consistent with itself. Nothing before 2014 to compare.

The TTM chart starts at 2018-12, the first full twelve months with a petrol
split, as before. TTM HEV: 5.2% (2018-12), 7.2% (2019-12), 13.9%
(2020-12), 25.5% (2022-12), 28.3% (2024-06), 26.5% (2026-10). Other
stays at Swing's own 0.3–0.8% throughout. `compute_ttm_long` would fold a
late-starting HEV column into petrol until twelve months of the split
exist ([02](02-components.md) key invariants). The post text's "(of which
X%p were HEV)" appears automatically
([`R/post_text.R::.pt_pp_if`](../../R/post_text.R)). The headline
ICE/BEV/PHEV trajectory is unaffected: ICE is `TOTAL − BEV − PHEV − EREV`.

The interactive gallery (`series/`) shows the HEV band for the whole
series, 2011 on. `build_series.py` needs every row to carry the EV columns
the series has (stage 3), so the 2011–2017 estimates are what keeps those
84 months in it. Before 2018 the rest is one residual ICE band; from 2018
it is petrol and diesel.

**If `opendata.rdw.nl` does not resolve** (it lost its DNS record on
2026-11-20 — RDW's own nameserver answered NOERROR with no address — while
Socrata's EU catalogue still listed both datasets on that domain, updated
that morning), `rdw_session` talks to Socrata's EU edge
(`api.eu.socrata.com`) with `Host: opendata.rdw.nl`: the same tenant, the same
answers. The HEV pass and the brand tables both go through it.

`python scripts/fetch_netherlands.py --fill-hev START:END` writes a range with
no per-run cap (the one-off backfill); in CI it is the `fill_hev` input of a
manual `fetch-netherlands.yml` run, which then commits and renders as usual. `--shadow-hev YYYY-MM` prints one
month's row with the register split and writes nothing. Register diesel is
mostly motorhomes, so it is never copied onto the row: diesel stays Swing's.

ACEA's Netherlands HEV is not a second register. The September 2026 release
repeats the RDC figure BOVAG and RAI publish (36,259 cars). RDC freezes the
registration; the open register is today. Of the September new cars, 753
have `export_indicator=Ja` since — 466 of them HEV, 62% of the exports
against a 23% HEV share in the cars still here. Adding them back takes HEV
from 8,255 to 8,721 against RDC's 8,601 (120 over) and the total from
35,333 to 36,086 against 36,259 (173 short). The leftover is not a missed
hybrid class: pure petrol already matches RDC (1,837 vs 1,832). For the
recent months the cohort that matches Swing is `export_indicator=Nee`, so a
gap to ACEA/RDC is expected there and is not by itself a reason to switch
scope.

A historical fill uses the same register, not ACEA. `--backfill-hev START:END`
counts both cohorts per month and writes nothing. Per month, the closer one
inside 2% of Swing's total is the gate (`choose_cohort`). The fill itself
takes **one** cohort: a per-month pick flips the scope inside one series, and
a hybrid share is not comparable across that flip. And it must reach the
newest month, because the daily run continues it — a window that stops short
leaves a hole at the live edge. So the window cohort is the one with the
longest hole-free run ending at the newest month (`window_cohort`,
`live_run`; a tie keeps stay), and the fill is that run (`fill_run`).

The counted plan, 2026-11-20, 2018-01..2026-10 (through the Socrata edge):

| | stay (`export_indicator=Nee`) | since-exported plates put back |
|---|---|---|
| 2018–2020 | −13% … −28% | −4% … −23% — the cars are gone, not just flagged |
| 2021-01 … 2021-11 | −9.6% … −11.1% | −1.8% … −3.4%, three months inside 2% |
| 2021-12 … 2023-06 | −1.6% … −10.3% | inside 2% |
| 2023-07 … 2025-02 | inside 2% | inside 2% (closer in most months) |
| 2025-03 … 2026-10 | inside 2% (−1.5% … +1.8%) | +1.3% … +3.6%, outside 2% in 12 of 20 months |

New Dutch cars are exported soon after registration often enough (about 2%;
in September 2026, 62% of them hybrids) that the since-exported plates overshoot Swing
for every recent month: Swing's figure for a month is counted soon after it,
the register keeps flagging exports later. A majority vote of the per-month
picks named the since-exported plates (36 months against 26) — and their
hole-free run, 2021-12..2025-02, reaches none of the last 20 months. Stay's
run is 2023-07..2026-10 (40 months), the live edge included, so stay is the
window cohort, `HEV_COHORT = "stay"`, `HEV_FROM = "2023-07"` — also the scope
the brand tables already validate (§11b) and proposal 66 §10 settled on.

`--shadow-hev YYYY-MM` uses the month's own pick by default.
`--cohort stay|with_exports` previews the month under the window cohort
the plan named — what the fill would write — and is still blank outside
the band.

`--acea TOTAL:HEV` adds a cross-check: both cohorts are split and
`closer_to_acea` says which one ACEA's counted HEV agrees with — the HEV
count when both register totals are within 1% of ACEA's (the
`acea_split` tolerance), the share otherwise, never a mix. September 2026:
stay, 0.36 pp against 0.44 pp. It informs the review; it never fills a
month and never changes the row. ACEA is not a fill.

### Number formatting

Dutch locale: `.` is the thousands separator (so `"10.075"` is ten-thousand-
seventy-five, not 10.075). Empty cells are the empty string (the old viewer
rendered them as the HTML entity `"&nbsp;"`, still accepted). Both are handled
by `parse_nl_number`.

## 5. Table orientations

The saved views come back in one of these orientations. The SPA's JSON is first
mapped onto the shape below (`swing_table_to_legacy`: `headRows` = the first
`headColCount` cells of each row, `headCols` = one list per `columnHeaderRows`
level without the corner cell, `rowData` = the value cells), so one parser reads
all of them:

| Orientation | Returned for | `headRows` contains | `headCols` contains |
|---|---|---|---|
| Periods-in-rows, one col/fuel | Whole, HDV | Period labels (`"31 januari 2018"` …) | Fuel labels (one level) |
| Periods-in-rows, fuel × sub-col | **Used (current)** | Period labels | Fuels on the **outer** level, each spanning two sub-columns (`Occasion import > 90 dgn` / `<= 90 dgn`) — summed |
| Fuels-in-rows | Used (legacy template) | Fuel labels (`BEV`, `FCEV`, `PHEV` …) | Period labels + `> 90`/`<= 90` sub-categories (two levels) |

`parse_table` first checks whether the first `headRows` entry is a fuel
(`NL_FUELS`) → fuels-in-rows (`_parse_fuels_in_rows`); otherwise
periods-in-rows (`_parse_periods_in_rows`). The periods-in-rows parser finds
whichever `headCols` level actually carries fuel names, propagates each fuel
label across the sub-columns it spans (blank cell = span continuation), and
sums columns per fuel — so it handles both Whole/HDV (one column per fuel)
and Used (two `> 90`/`<= 90` sub-columns per fuel).

> **Watch the Used orientation when re-saving.** Re-saving the Used workspace
> with the rolling-36-month window (2026-07) flipped it from *fuels-in-rows*
> to *periods-in-rows with fuel sub-columns*. The parser now handles that, but
> it silently produced **0 rows** until fixed — see the "variant parses 0 rows"
> diagnostic in `main()`, which dumps the pivot shape when this recurs.

## 6. Pre-2018 history

The Swing dataset only goes back to 2018-01. The 84 Whole rows before that
are already in `data/Netherlands.csv` (BEV, PHEV and TOTAL only; petrol and
diesel were not split). Do not re-import them. Without those rows the
baseline year `t0` would shift from 2010 to 2018.

## 7. Schedule and idempotency

`fetch-netherlands.yml` runs:

- **Daily at 06:30 UTC** (`cron: '30 6 * * *'`). RDW's monthly publication
  date isn't fixed — usually the first half of the month, but November 2026 was
  still missing on 16 December. Until then the cron stopped on the 15th and
  would have waited for January. Daily polling catches the new data on the day
  it appears.
- **06:30 UTC** is chosen to clear `fetch-brazil.yml`'s 08:00 UTC slot.
- The saved views are a rolling 36 months (`30 september 2023 - 31 augustus 2026`
  on 2026-09-28), so a run after an outage backfills every missed month on its own
  — the September 2026 outage (Jul + Aug) needed no manual catch-up.

The scraper's `previous_month_period()` + `csv_has_period` short-circuit:
once a variant's CSV already contains last month's row, that variant is
skipped without any HTTP call. On most days the run is a sub-second no-op.
Use `--force` to override (e.g. when RDW restates an older month and you
want it picked up the same day).

Change detection uses `git add -N` to make `git diff` include untracked
new files (so the first run when a CSV doesn't exist on master yet still
triggers renders). Only variants whose CSV actually changed get a
`render-country.yml` dispatch.

## 8. Workflow data flow

```mermaid
flowchart TD
    Cron["Cron daily 06:30 UTC<br/>or workflow_dispatch"]
    Cron --> Fetch["scripts/fetch_netherlands.py"]
    Fetch -->|"per variant"| Swing["duurzamemobiliteit.databank.nl<br/>Swing template GUID"]
    Swing -->|"JSON pivot"| Fetch
    Fetch -->|"upsert"| W["data/Netherlands.csv"]
    Fetch -->|"upsert"| U["data/Netherlands_Used.csv"]
    Fetch -->|"upsert"| H["data/Netherlands_HDV.csv"]
    W -.->|"if changed"| GA["EndBug/add-and-commit"]
    U -.->|"if changed"| GA
    H -.->|"if changed"| GA
    GA --> Dispatch["gh workflow run render-country.yml<br/>(once with the touched variants)"]
    Dispatch --> Render["R/render_country.R<br/>(four PNGs + params.csv + weights.csv + post)"]
```

## 9. Plot palette alignment

The TTM stacked-shares plot and the ICE/BEV/PHEV three-curve plot use the
same color values as the Fleet tab on the gallery page so the static PNGs
and the live HTML plot read as one visual language. See `TTM_FUEL_COLORS`
and `TRAJ_COLORS` at the top of [R/plots.R](../../R/plots.R). The
ground-truth values are the `colorMap` and top-level `COLORS` constants
near lines 1765 and 4078 of [index.html](../../index.html). If those
change, mirror the change in plots.R.

## 10. Known fragility

| Failure mode | What happens | Diagnostic |
|---|---|---|
| **Persistent** Azure IP block (`errno 101` / TCP connection drop) | All three fetch attempts fail; job fails after retry sequence | Confirmed as persistent from 2026-06-01. Fix: relay via Deno Deploy (§13). Not a transient network blip — the host silently drops TCP from GitHub's Azure ranges. |
| Relay also blocked (403 from Cloudflare egress IPs) | `_get()` returns a 403 from the relay; job fails | The Austria CF Worker relay returns 403 in ~400 ms — the host blocks Cloudflare IP ranges too. Use the Deno Deploy relay (Google Cloud egress) or `NL_PROXY` instead. |
| Deno Deploy relay unavailable or misconfigured | `_get()` raises a connection error against the Deno URL | Check `NL_FETCH_RELAY`/`NL_RELAY_TOKEN` secrets. Re-deploy `worker/deno-relay.ts` at dash.deno.com. See §13. |
| Relay reaches databank.nl but returns 500/512 | Fetch fails right after `[Whole] init:`; the Python side prints the relay response body | A crash *inside* the relay (not a block). A plain `Internal Server Error` body = Deno-runtime throw; a `relay handler error: …` body = caught with stack. Usually a `worker/deno-relay.ts` change that wasn't redeployed to the playground. See §13 "Two relay bugs". |
| Maintainer deletes a saved permalink in Swing | `presentationfromurl gave no valid presentation (…)` for that variant | Look at the failing variant in the Action log; recreate the permalink in the Swing UI; update `TEMPLATES` in `fetch_netherlands.py` |
| Swing changes the viewer page again | `Globals.workspaceId not found in /viewer` | Run the workflow with `probe` (structure + bundle strings) and `probe_grep` / `probe_get` (§11); the flow in §2 was read that way |
| Swing changes an API path or body | HTTP 4xx from `presentationfromurl` / the presentation GET | Same probe; `addPresentationFromUrl` in `/viewer/js/common.js` is the reference |
| Relay predates POST support | `presentationfromurl` answers 404 (`Not found`) | Redeploy `worker/deno-relay.ts` (§13) — it must be the 2026-09 version |
| Swing changes the table JSON shape | `Swing header level has N columns, the table declares M` / `Swing row i has …` | Run `probe_open` (prints title, dimensions, header levels and sample rows) and adapt `swing_table_to_legacy`. Deliberately a hard error: a shifted label once mis-assigned every fuel while the totals still matched. |
| Swing changes the pivot layout of a variant | Parser returns 0 rows or fails noisily; render aborts before commit | `probe_open` with the `variant` input; adapt `parse_table` / `_parse_periods_in_rows` / `_parse_fuels_in_rows` |
| RDW retroactively restates a month with values that differ >50% from what's in the CSV | Upsert prints `WARNING` to the action log but still commits the new values | Decide whether the restatement is real and revert with a manual edit if not |
| The maintainer reconfigures a saved Swing template (e.g. drops a year, changes Aandrijfcategorie selection) | Scraper succeeds but produces wrong-shaped data | The "Captured caption" line in the action log doesn't match `Instroom Personenauto Nieuw - Nederland`. Re-save the workspace with the correct configuration. |
| **Silent period cap** — a saved workspace with a *static* month list stops at the last month that was ticked when saved | Scraper keeps succeeding (`committed: false`, render skipped) but the CSV never advances — looks exactly like "source hasn't published yet" | The `[Whole] parsed … (2018-01 .. YYYY-MM)` line in the log shows a max period that stops advancing while the portal (opened in a browser) has newer months. Fix: re-save the 3 workspaces with the **rolling "last N months"** option, not individual month ticks (see §3). This bit us 2026-07 — the fetch had silently capped at 2026-04 for months. |

## 11. Maintenance recipes

### Rotate one of the three Swing template GUIDs

1. Open the existing permalink in a logged-in Swing UI session, click the
   pencil/edit icon to adjust the pivot (e.g. add a newly-available year).
2. Click the share icon (chain links). Swing saves the modified workspace
   and shows a new permalink URL with a new `?workspace_guid=...`.
3. Replace the corresponding entry in `TEMPLATES` in
   [`scripts/fetch_netherlands.py`](../../scripts/fetch_netherlands.py).
4. Commit. Next run uses the new GUID.

### Add a fourth variant (e.g. Buses, Motorcycles)

1. In Swing, set up the pivot with the desired `Voertuigsoort` /
   `Aanvoertype` / `Aandrijfcategorie` combination and full-year range.
2. Share-icon → permalink.
3. Add a new entry to both `TEMPLATES` and `CSV_PATHS` in the scraper.
4. Add the variant name to the `render-country.yml` choice list.
5. Add a flag asset at `assets/flags/netherlands_<lowercase variant>.png`.
6. Update this doc's variant table.

### Re-deploy the Deno relay after expiry or rotation

1. Generate a new random token: `python3 -c "import secrets; print(secrets.token_hex(32))"`.
2. Update `RELAY_TOKEN` in Deno Deploy project settings.
3. Update the `NL_RELAY_TOKEN` GitHub secret to match.
4. No code change needed; the relay reads the token from the env at request time.

If the project URL changed (e.g. new deployment), also update `NL_FETCH_RELAY`.

### Force-refetch an older month (RDW restated something)

```sh
python scripts/fetch_netherlands.py --variant whole --force
```

The `--force` flag skips the early-exit check; the scraper re-fetches all
available months and the upsert overwrites existing rows (logging a
WARNING for any cell that moved by >50%).

### Diagnose the portal (workflow inputs)

The portal drops datacentre IPs (§13), so diagnostics run where the relay
secrets are: `fetch-netherlands.yml` → *Run workflow*, on the branch to test.
Probe runs skip change detection and the commit, so nothing is written.

| Input | What it does |
|---|---|
| `dry_run` | Fetch and parse all variants, print per variant which months are `NEW`, which `CHANGED` (cell by cell, old→new) and how many are identical to the CSV. Writes nothing, no render, no top-brands refresh. The way to check a repair against the historic CSV. |
| `probe_open` (+ `variant`) | Open that variant's workspace like the SPA and print title, period, table dimensions, the header levels and sample rows. Needs the POST-capable relay. |
| `probe` | Structure of the page: `Globals.*`, script tags, and the URL-like strings / ajax call sites of the same-origin bundles. |
| `probe_grep` | With `probe`: regexes (separated by `\|\|`) — prints the bundle code around each match. |
| `probe_get` | With `probe`: API paths to GET through the relay; `{ws}` = the session workspace id, `{pres}` = its first presentation, `{tpl}` = the Whole template GUID. |

Example that found the whole SPA flow: `probe` + `probe_grep`
`presentationfromurl||apiUrl||method:"POST"` + `probe_get`
`/viewer/api/configuration /viewer/api/workspace/{ws}`.

### Validate the flow by hand

Only from a network the portal does not block (a home connection, not a cloud VM):

```sh
T=29fcfefb-b82b-47cb-a601-b7c31ebd2901          # Whole template
curl -sL -c /tmp/c "https://duurzamemobiliteit.databank.nl/viewer?workspace_guid=$T" -o /tmp/p.html
WS=$(grep -oE 'Globals.workspaceId = "[0-9a-f-]+"' /tmp/p.html | grep -oE '[0-9a-f-]{36}')
curl -s -b /tmp/c -H 'Content-Type: application/json' -H 'X-Page-Type: Index' \
  -d "{\"entries\":{\"workspace_guid\":\"$T\"}}" \
  "https://duurzamemobiliteit.databank.nl/viewer/api/workspace/$WS/presentationfromurl"
# → {"presentationID":"…","isValid":true,…}
curl -s -b /tmp/c "https://duurzamemobiliteit.databank.nl/viewer/api/workspace/$WS/presentation/<presentationID>" \
  | python3 -m json.tool | head -60
# → title, info.period, table.columnHeaderRows, table.rows
```

If step 2 says `"isValid":false`, the template GUID is gone. If step 1 leaves
`$WS` empty, Swing changed the page.

## 11b. Top brands / models (`market/netherlands_top.json`)

The Swing pivots carry no make. The same register is published record by record
as RDW open data (`opendata.rdw.nl`, Socrata, no key, no relay — RDW's open-data
host is not blocked from GitHub the way the BI portal is), so
`refresh_top()` in `scripts/fetch_netherlands.py` builds the source page's "Who
sells the cars" section from it. Classes BEV, PHEV and (since 2026-10) PETROL —
petrol as the only combustion fuel; for Whole since the HEV split also HEV
(`market_class`: NOVC-HEV, full and mild), for Used hybrids stay in petrol as in its CSV; no
DIESEL: RDW's diesel new passenger cars are mostly motorhomes (≈ 300 a month)
that Swing's Diesel (≈ 15) does not count. A stored month without petrol rows
is read again on the next refresh. For two
variants: Whole (`netherlands_top.json`) and Used (`netherlands_used_top.json`,
a second section on the page — see "Used" below).

| Piece | Dataset | Used for |
|---|---|---|
| Gekentekende voertuigen (`m9d7-ebf2`) | one row per plate | scope filter, `merk` (brand), `handelsbenaming` (trade name) |
| …brandstof (`8ys7-d773`) | one row per plate × fuel | class: `brandstof_omschrijving`, `klasse_hybride_elektrisch_voertuig` |

**Scope — rebuilding the Swing "Personenauto Nieuw" instroom** (`TOP_SCOPE`,
since 2026-12, issue #417).
`voertuigsoort = Personenauto`, first registration in NL inside the month
(`datum_eerste_tenaamstelling_in_nederland_dt`) **and** first admission on that
same day (`datum_eerste_toelating_dt = datum_eerste_tenaamstelling_in_nederland_dt`,
compared server-side), plates exported since **included**. Looser scopes miss
by 3–60% (first admission alone: +6%; first registration alone: +70%, it
contains every used import).

Why those two choices — both read off Swing itself:

- **The day, not the month.** Swing's Aanvoertype splits Nieuw from
  "Occasion import <= 90 dgn" and "> 90 dgn". The <= 90 bucket starts at one
  day: the register's plates admitted 1–90 days before their first Dutch
  registration match Swing's <= 90 column for HEV + petrol within 0.6% over
  2025-11 → 2026-10 (1,760 vs 1,770). The old month line counted a car
  admitted abroad on the 3rd and registered here on the 20th as new — about
  120 cars a month, two thirds of them PHEV (October 2026: 67 PHEV, 23 BEV,
  35 HEV + petrol).
- **Exports kept.** The measure is "Mutatie van de voorraad: instroom"
  (Swing metadata): a car in the stock at the end of its month counts there,
  whatever happens to it later. RDW's `export_indicator` marks every plate
  exported *since*, and new-car re-exports are lopsided: 3.0% of HEV +
  petrol, 0.9% of BEV, 1.0% of PHEV. Dropping them (the scope until 2026-12)
  cost the brand tables 2.9% of HEV + petrol against the chart and inflated
  the plug-in shares.

**Class totals against the chart** (2025-11 → 2026-10, market store vs
`data/Netherlands.csv`, counted 2026-12-12; HP = HEV + petrol):

| Scope | TOTAL | BEV | PHEV | HEV + petrol | share gap BEV / PHEV / HP |
|---|---|---|---|---|---|
| month line, exports dropped (before) | +0.5% | +0.6% | +2.1% | **−2.8%** | +0.41 / +0.46 / −0.87 pp |
| same day, exports kept (now) | +1.9% | +1.4% | +2.2% | **−0.0%** | +0.16 / +0.22 / −0.38 pp |

October 2026: PHEV 5,320 (chart) vs 5,461 before / 5,433 now; HEV + petrol
8,871 vs 8,447 before / 8,885 now. The total runs higher than before only
because the register's ~260 diesel motorhomes a month (Swing's diesel: ~15)
are in it; they were hiding the petrol gap.

**What is left.** The plug-ins sit 1–2% above the chart in every month
(PHEV −1% … +5%, BEV +0.7% … +2.3%), petrol does not. The same excess shows
in the recent used imports (Swing <= 90 dgn: PHEV +3.4%, BEV +10% on small
numbers) but not in the older ones (> 90 dgn: PHEV −0.3%). Nothing in the
register isolates it: `taxi_indicator` (1.4% of new BEVs, 0.1% of PHEVs),
`wam_verzekerd`, `tenaamstellen_mogelijk`, the WLTP electric range / consumption
fields, the fuel-row combinations (99.96% of PHEVs are Benzine + Elektriciteit
OVC-HEV), the body type and the EU category were all tried. The likeliest
cause is snapshot timing that the live register cannot replay — a quickly
re-exported plug-in that left the stock before the month end, or a fuel
record completed after Swing's cut — so it stays a documented residual. The
source page's powertrain note says plug-ins run about 1–2% above the chart. `market_top.check_scope` logs every month and stops the refresh if the
window drifts more than 10% — a changed scope must not publish tables that no
longer describe the charts.

**Class — the CSV's split.** BEV = electricity as the only fuel row; PHEV = a
fuel row with `klasse_hybride_elektrisch_voertuig = OVC-HEV`. Non-plug-in
hybrids (`NOVC-HEV`) are ranked as HEV for Whole, the same class the CSV
splits out of petrol ("HEV from the register"); Used keeps them in petrol,
as its CSV does (`market_class`). Fuel-cell cars are OTHERS in the CSV and not ranked. A plate
without a fuel row counts in the total only.

**Cost and store.** The month stores carry the scope they were counted under
(`scope`, `market_top.store_scope`); a store of another scope is read again in
full on the next run, so a scope change never mixes two definitions in one
window. The fuel table cannot be joined server-side (Socrata
answers "joins are not supported"), so a month's ~30 000 plates go in as `IN`
lists of `FUEL_BATCH` = 800 (the URL limit is ~1 000): ~40 queries, about a
minute. `market/netherlands_months.json` (the month store of
`market_top.py`) keeps every month already read, so a normal run reads only the
month the CSV just gained; the first run reads twelve (about 12 minutes). RDW
answers an occasional HTTP 500 — `rdw_get` retries five times with backoff.

**Display names.** Only the table sees them. `merk` has a few duplicate
spellings (`DS AUTOMOBILES` → `DS`, `LYNK&CO` → `LYNK & CO`);
`handelsbenaming` is the type-approval trade name with engine, power and trim
(`ID.4 PRO 210KW`, `IX3 50 XDRIVE`, `CLA 250+`, `Q3 200KW TFSI E`), so
`display_model` removes the brand prefix, power figures and equipment words and
applies a few per-brand rules (BMW/Porsche: first word; Mercedes: letters up to
the first number; Audi: family + `E-TRON`; Škoda: number suffixes). Versions of
one model then rank together (ID.4 PRO / PURE / GTX → `ID.4`). It is a
heuristic: a new naming scheme shows up as a stray row, never as a wrong
number; extend `display_model` and re-run with an empty store
(`rm market/netherlands_*.json`) to re-key history.

**Used — the imported used cars** (`market/netherlands_used_top.json`, its own
month store, a second section on the source page through front-matter
`market_breakdown_extra`). The Swing "Personenauto Occasion import" column is
the register's mirror image of Whole: first registration in NL inside the month
**and** first admission *before the registration day* (the car had been
admitted, and driven, abroad first; since 2026-12, before that before the
month), `export_indicator = Nee` — `fetch_new_cars(..., "Used", same_day=True)`,
the same class logic as Whole. Used keeps dropping the since-exported plates:
with them its classes run 2–3% over the chart (BEV +3.2%, HEV + petrol +1.9%
for > 90 dgn), without them within about 1% (2025-11 → 2026-10, counted
2026-12-12: BEV +1.2%, PHEV −0.0%, petrol incl. hybrids +0.4%, TOTAL +2.0%). Tested against `data/Netherlands_Used.csv` on
2026-09-28: every month of 2025-07 → 2026-06 is +1.3% … +2.4% above the CSV
(the same live-register-vs-snapshot gap as Whole, but one-sided: the register
keeps a few plates Swing's instroom does not count). Per class, June 2026 BEV
2,650 vs 2,645 and PHEV 9,280 vs 9,319; September 2025 BEV 953 vs 936, PHEV
7,972 vs 8,037. Nothing in the register isolates the residual (`taxi_indicator`,
a first admission cut-off year, `wam_verzekerd` and the body type were all
tried and none explains it), so the scope note on the page says "about 1–3%
above". Used is a different market from Whole: a third of it is PHEV (leased
plug-ins coming off foreign lease books — Volvo XC60/XC40, Lynk & Co 01, Ford
Kuga), BEV only about 5%, the brand ranking is led by Audi and Tesla. It costs
the same as a Whole month (~25 000 plates → ~2 minutes) and shares the check
(`market_top.check_scope`, 10% abort).

**Also in the register:** motorhomes (`ADRIA`, `HYMER`, …) are `Personenauto`
with a camper body and are in the total like in Swing; they are diesel, so
they never reach the BEV/PHEV lists.

Runs with the daily fetch, behind `market_top.guarded` (one guard per variant
— a failure in Whole never stops Used), and alone when the data is current but
the top file is not; `--no-top` skips it.

## 12. What is **not** in this pipeline

- Authentication. JIVE_AUTH is a server-side anti-CSRF token, not a user
  credential. The whole flow works for any anonymous client. Do not commit
  the maintainer's logged-in cookies anywhere.
- A non-Swing fallback. If Swing is persistently unreachable, there is no
  automatic switch to CBS Statline or anywhere else. Connection errors are
  retried; a failure that survives all retries fails the action. If the
  relay is also blocked, the maintainer must fix the routing (see §13).
- Real-time updates. The cron is daily, not hourly. There is no webhook
  from RDW or Swing.
- Backfill for Used/HDV before 2018. The maintainer's sheet doesn't have
  those slices that far back. They start 2018-01 in both the sheet and
  Swing.

## 13. IP routing and relay architecture

### The blocking problem (observed 2026-06-01)

`duurzamemobiliteit.databank.nl` (hosted in the Netherlands) began silently
dropping TCP connections from GitHub Actions (Azure) IP ranges on or around
2026-06-01, producing `[Errno 101] Network is unreachable` after a ~25 s
IPv4 connect timeout. Nine consecutive daily runs failed before diagnosis.

Investigation showed:
- **GitHub Actions Azure IPs**: TCP-dropped (errno 101).
- **Cloudflare egress IPs** (CF Worker relay used for Austria): HTTP 403
  returned in ~400 ms. The host blocks Cloudflare CDN ranges too.
- **Anthropic API infrastructure**: HTTP 403 (same block list).
- **Google Cloud egress** (Deno Deploy): not (yet) blocked — confirmed by
  successful test fetches.

### Solution: Deno Deploy relay (`worker/deno-relay.ts`)

`worker/deno-relay.ts` is a Deno Deploy serverless function that speaks the
same `/fetch?url=<encoded>` contract as the Austria CF Worker
(`worker/index.js`). Because Deno Deploy's free tier egresses from **Google
Cloud** IP ranges rather than Cloudflare or Azure, it is not caught by the
current block. The same file also runs on Google Cloud Run in Europe for the
Latvia fetcher (`worker/Dockerfile`): CSDD (`www.csdd.lv`) answers only
European IPs, and Deno Deploy serves a US caller (a GitHub runner) from a US
region; its large XLSX files are streamed through (`STREAM_HOSTS`)
([58](58-source-latvia.md) §7).

The relay is session-aware (required for Swing's JIVE_AUTH cookie flow):

| Header from client → relay | Forwarded upstream as |
|---|---|
| `X-Relay-Token` | auth check against `RELAY_TOKEN` env var |
| `X-Fwd-User-Agent` | `User-Agent` |
| `X-Fwd-Cookie` | `Cookie` |
| `X-Fwd-Referer` | `Referer` |
| `X-Fwd-Accept-Language` | `Accept-Language` |
| `X-Fwd-Content-Type` | `Content-Type` (POST bodies) |
| `X-Fwd-Accept` | `Accept` (default `text/html,…`) |
| `X-Fwd-Page-Type` | `X-Page-Type` (Swing SPA) |
| `X-Fwd-Antiforgery` | `__RequestVerificationToken` (Swing SPA) |
| `X-Fwd-Origin` | `Origin` |
| ← `X-Upstream-Set-Cookie-B64` | upstream `Set-Cookie` headers, `\n`-joined **then base64-encoded** |

**GET and POST.** Until 2026-09 the relay only forwarded GET (a `POST` answered
404). The SPA's API needs POST, so `POST /fetch?url=…` now forwards the request
body and the headers above; anything else still answers 404, and only these
headers travel (the relay stays a narrow, host-allowlisted pipe). The change is
backward compatible — a GET without the extra headers behaves as before — and
was tested locally with Deno against a fake upstream (GET unchanged, POST
forwarded, PUT rejected) before it was deployed. **The relay is not deployed by
CI: after editing `worker/deno-relay.ts` paste it into the Deno Deploy playground
and *Save & Deploy* (§ "Setting up the Deno Deploy relay").**

`scripts/fetch_netherlands.py::_get()` (GET) and `_post_json()` (POST) transparently
use the relay when `session.relay_base` is set, accumulating upstream cookies in
`session.relay_cookies` across the bootstrap → presentationfromurl → presentation
call sequence. It base64-decodes `X-Upstream-Set-Cookie-B64` (falling back to
a plain `X-Upstream-Set-Cookie` header for the single-cookie CF-worker path).

### Two relay bugs found on first live run (2026-07, fixed)

The relay reached databank.nl on the first try but its *response handling*
crashed, so the fetch still failed. Both bugs are fixed in `worker/deno-relay.ts`;
recorded here because they're easy to reintroduce when porting the relay:

1. **Opaque `500 Internal Server Error`.** `Headers.getSetCookie()` isn't
   available in the Deno Deploy runtime; calling it threw a `TypeError` that
   surfaced as a generic Deno 500. Fixed with a `readSetCookies()` helper
   (uses `getSetCookie()` when present, else the combined header) and a
   top-level `try/catch` that returns a readable `512` + stack instead of an
   opaque 500. The Python side prints the relay response body on any non-200
   init — that diagnostic is what made both bugs visible.
2. **`TypeError: Invalid header value`.** databank.nl returns **6** session
   cookies; the relay joined them with `\n` into one header, but HTTP header
   values can't contain newlines. Austria only issues one cookie so it never
   hit this. Fixed by base64-encoding the `\n`-joined blob (see the header
   table above). This is why the response header is `X-Upstream-Set-Cookie-B64`,
   not the older plain `X-Upstream-Set-Cookie`.

The live relay is deployed at `perky-terrapin-5228.leraffl.deno.net`
(Deno Deploy playground on the `leraffl` org). Note the domain is
`.leraffl.deno.net`, not the older `<project>.deno.dev` form some examples
below still show.

### Priority order for routing

```
1. NL_PROXY (socks5:// or http://)        — highest priority; set if you have
                                             a self-hosted proxy with NL egress
2. NL_FETCH_RELAY + NL_RELAY_TOKEN        — Deno Deploy relay (preferred)
3. AUSTRIA_FETCH_RELAY + AUSTRIA_RELAY_TOKEN  — CF Worker fallback (will 403
                                               for this host, kept as last-resort)
4. Direct connection                       — fails for GitHub Actions runners
```

The workflow maps these in priority order via `${{ secrets.NL_PROXY || secrets.AUSTRIA_PROXY }}` etc.

### Setting up the Deno Deploy relay

1. Go to [dash.deno.com](https://dash.deno.com) → sign in with GitHub → **New Playground**.
2. Paste `worker/deno-relay.ts`, click **Save & Deploy**.
3. In the project's **Settings → Environment Variables**, add:
   `RELAY_TOKEN` = `<a long random string>`.
4. Note the deployed URL, e.g. `https://purple-whale-12.deno.dev`.
5. In GitHub repo Settings → Secrets → Actions, add:
   - `NL_FETCH_RELAY` = `https://purple-whale-12.deno.dev/fetch?url=`
   - `NL_RELAY_TOKEN` = same random string from step 3.

The relay is free and needs no credit card. Deno Deploy's free tier allows
1 000 000 requests/month; the Netherlands workflow runs at most ~45 × 3 requests/month.

### If Deno Deploy is also blocked in the future

Options in order of effort:
1. Deploy a second Deno project (new outbound IP pool — may differ).
2. Deploy to Fly.io / Render / Railway / another free PaaS with different IP
   ranges. The relay contract is simple enough to port in <50 lines.
3. Set `NL_PROXY` to a residential or datacenter proxy URL (`socks5://user:pass@host:port`).
4. Run a one-off local fetch and commit the result manually:
   `python scripts/fetch_netherlands.py --force && git add data/ && git commit -m "chore: manual Netherlands update"`
