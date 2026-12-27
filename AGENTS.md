# AGENTS.md — LeRaffl BEV Trajectory Gallery

Guidance for any AI/LLM working with this repository.

**What this repo is.** A public, fully client-side static site (GitHub Pages,
<https://leraffl.github.io/LeRaffl-Gallery/>) that models and visualises the
BEV / PHEV / ICE share of new-vehicle registrations across countries worldwide:
per-country charts, a fitted generalized Weibull distribution ("S-curve") model,
and interactive tools (Builder, Thresholds, Durations, World Map, Fleet).

There are **two ways to use this file**. Read the part that fits your task:
Part 1 if you're *answering a question about the data*, Part 2 if you're
*changing the repo*.

The **canonical, always-current detail** lives in `docs/architecture/` (start at
`01-overview.md`, `02-components.md`, `05-flows.md`; per-country playbooks are
`NN-source-<country>.md`). This file is deliberately compact and stable — it
**links** to the living docs rather than copying volatile specifics (the country
list, exact schemas, cron times). If this file and the code/docs ever disagree,
the code and `docs/architecture/` win — treat the gap as a bug.

---

## Part 1 — Answering a question about the data

Use this when someone asks the repo for numbers, sources, or definitions.

**The one rule:** `data/<Country>.csv` is the **single source of truth**. Every
chart, PNG, parameter and aggregate is *derived* from it. Never quote a number
off a rendered image — read it from the CSV.

**Where things are:**

| You want… | Look at |
|---|---|
| A country's headline series (passenger cars) | `data/<Country>.csv` |
| A sub-slice (vans, trucks, private, used, …) | `data/<Country>_<Variant>.csv` |
| What a variant *means* | `docs/architecture/09-glossary.md` (canonical) |
| Fitted model parameters | `params.csv` (one row per `country,variant`) |
| Trailing-12-month totals (for aggregates) | `weights.csv` |
| The chart image index | `manifest.json` → `images/YYYY-MM/…png` |
| Human-readable per-country source write-up | `docs/architecture/NN-source-<country>.md`, or the published page under `sources/` |
| Where a specific row came from | the `source` column of that CSV row |
| Chart caveats / footnotes | `footnotes.csv` (keyed by `country,variant`) |
| How a fleet, energy or CO2 figure in the Fleet tab comes about | `sources/fleet.html` (source: `docs/architecture/65-fleet-model.md`); inputs per country in `fleet/fleet_calibration.json` |
| How uncertain a fitted curve / crossing year is | `bands/<slug>.json`; what CI, PI and TI mean and how to quote them: `docs/architecture/44-uncertainty-bands.md` |
| Observed TTM BEV share by country and vehicle class, for preparing a post | `data/derived/shares.json` (also `.csv` and `.md`); observed only, no modelled values. `schema_version` 2 is one row per (country, variant). Schema: `docs/architecture/03-data-objects.md` §3.18 |

**CSV schema.** One row per `(period, variant)`. Columns: `period,
time_interval, variant, source,` then the fuel columns `BEV, PHEV, EREV, HEV,
MHEV, PETROL, DIESEL, GAS, CNG, LPG, FLEXFUEL, ETHANOL, OTHERS, TOTAL,` then
`notes`. Only the columns a country actually reports are present.

**Reading the numbers correctly:**

- **BEV share = `BEV / TOTAL`**, where `TOTAL` is exactly the source's scope.
  Scopes differ by country (e.g. weight caps), so absolute volumes are **not**
  directly comparable across countries — see the scope discussion in
  `09-glossary.md` before comparing.
- Variants are anchored to **EU vehicle classes**: `Whole` = M1 passenger cars
  (the default, no suffix), `Vans` = N1, `HDV` = N2+N3, `Buses` = M2+M3;
  `Private`/`Industry`/`Used`/`Rental`/`NonRental` are M1 sub-slices. Not every
  country has every variant — check the CSV and the `09-glossary.md` table.
- **The EU-class anchoring is the *intent*, not a guarantee — country scopes
  deviate, and the exceptions matter.** A source may exclude a segment (e.g.
  Japan's kei cars), split off pickups into their own slice, or change coverage
  over time (older history missing a body type). Never assume a variant means
  exactly its EU class for a given country: the real per-country scope — and
  every such caveat — is written up in that country's
  `docs/architecture/NN-source-<country>.md`, the per-country scope table in
  `09-glossary.md`, and `footnotes.csv`. Read those before comparing.
- Where a source publishes **no petrol/diesel split**, `PETROL`/`DIESEL` are
  left **empty** and the combustion total sits in ICE/`TOTAL − electrified`.
  Empty ≠ 0.
- `EREV` is a real column but folds into `PHEV` in the 3-curve plot.
- `MHEV` (mild hybrids) is **not** classified consistently across sources:
  depending on the country it's its own column, folded into `HEV`, or counted on
  the combustion side (`ICE`, or `PETROL`/`DIESEL`). Don't assume `MHEV ⊂ HEV` —
  check the country's `NN-source-<country>.md` for how that source treats it.
- Rows whose value is **modelled/estimated** say so in their `notes` column.
- **Uncertainty bands** (`bands/<slug>.json`) answer three different
  questions. The **CI** is about the fitted *line* and is the only one with
  meaningful crossing years ("80 % in 2038, 95 % CI 2033–2052"). The **PI** is
  about one more *month*, and the **TI** about 95 % of all possible months.
  Never quote a PI/TI as a range for a date. A file with `quality.usable:
  false` (too short a series, or a poor S-curve fit) must not be quoted at all.
  All three assume the S-curve shape is right; a narrow band on an unreliable
  fit means nothing. Read §7 of
  `docs/architecture/44-uncertainty-bands.md` before quoting any band.

**Don't:** cite an image as data; assume a variant/country exists without
checking; compare TOTALs across countries without checking scope; treat the
fitted curve as an official forecast (it's this project's own model); read the
ribbon on the PNGs as a confidence interval (it is not one; `bands/` is).

---

## Part 2 — Changing this repo

Use this when you (the owner, or a dev agent) are editing or extending the repo.

### Repository map

| Path | What it is |
|---|---|
| `data/<Country>[_<Variant>].csv` | **Source of truth.** Registration data. |
| `data/derived/shares.json` (also `.csv`, `.md`) | Generated observed TTM BEV-share catalog for post preparation. One row per country and variant. No modelled or forecast values. |
| `scripts/fetch_<country>.py` | Per-country data ingesters (one per source; intentionally country-local). |
| `scripts/build_*.py`, `build_manifest.R` | Generators for series, source pages, schedule, manifest. |
| `R/` | Render pipeline: `render_country.R` (orchestrator) → `fit.R` (model), `plots.R`, `data.R`, `upsert.R`, `post_text.R`; `render_schedule.R` (only its `FLAG`/`LABEL` registry is still read). |
| `.github/workflows/` | `fetch-*.yml` (cron ingesters), `render-country.yml` (chart render), `build-manifest.yml`, `build-series.yml`, `build-source-pages.yml`, `snapshot-builder.yml`. |
| `index.html` | The entire single-file frontend (all tabs, JS, `SD_COUNTRIES`, `SD_FUEL_ORDER`). |
| `worker/` | Cloudflare Worker: feedback issues + Submit-Data → opens a PR touching one `data/<Country>.csv`. |
| `market/` | Generated top brands / models per electrified class (`<slug>_top.json`), written by record-level fetchers via `scripts/market_top.py`; shown on source pages via `market_breakdown:`. See `docs/architecture/03-data-objects.md` §3.16. |
| `fleet/` | Vehicle **stock** for the Fleet tab: `fleet_initial.csv` is the source of truth (`country, variant, year`); `fleet_age.csv`, `registrations_history.csv`, `mileage.csv`, `grid_mix.csv` and the sub-annual `fleet_stock_periodic.csv` are fetched, `fleet_calibration.json` and `survival_fit.csv` derived. See `docs/architecture/37-fleet-data-harmonization.md` §7. |
| `classification/` | Derived-powertrain classification (Argentina): `<slug>_rules.csv` is **hand-edited** and the classifier's source of truth; `<slug>_models.csv` + `<slug>_top.json` are generated by the fetcher. See `classification/README.md`. |
| `docs/architecture/` | **Canonical architecture docs** (numbered). The spec. |
| `sources/`, `series/`, `manifest.json`, `params.csv`, `weights.csv`, `images/`, `posts/`, `bands/`, `assets/theme.css`, `assets/og/<slug>.png`, `assets/og-image.png`, `assets/flags/small/`, `sitemap.xml`, `builder_history/`, `backtest/`, `market/` | **Generated** — do not hand-edit (see below). |
| `assets/` | Flags, fonts, variant icons (embedded at render time), plus the generated `theme.css`. |

### The pipeline

`fetch-<country>.yml` (cron/dispatch, self-throttling) → upsert
`data/<Country>.csv` → change-gated commit → dispatch **`render-country.yml`
once with the touched variants** (it renders them serially in one run and
commits `images/`+`params.csv`+`weights.csv`+`posts/`) → `build-manifest.yml`
reindexes, then dispatches `build-source-pages.yml` (country briefs and source
pages) → `deploy-site.yml` publishes (current charts only; older ones are served
from the repo, so never delete files in `images/`). `fetch-acea.yml` is the one
multi-**country** fetcher and fans render-country out via a `workflow_call`
matrix instead.

### Invariants — never break these

1. `data/<Country>.csv` is the single source of truth. **Never hand-edit**
   `params.csv`, `weights.csv`, `manifest.json`, `images/`, `posts/`, `bands/`,
   `sources/`, `series/`, `assets/theme.css`,
   `builder_history/`, `backtest/`, `classification/*_models.csv`,
   `classification/*_top.json`, `market/`, `fleet/fleet_calibration.json`,
   `fleet/survival_fit.csv`, `fleet/grid_mix.csv`, `fleet/fleet_age.csv`,
   `fleet/registrations_history.csv`, `fleet/mileage.csv`,
   `fleet/fleet_stock_periodic.csv`,
   `data/derived/shares.json`, `data/derived/shares.csv`,
   `data/derived/shares.md` — they are generated.
2. CSV writes are **line-level upserts** keyed on `(period, variant)`
   (`R/upsert.R`). Never round-trip a whole CSV through read/write — it
   reformats untouched numbers (scientific notation, trailing zeros) and
   creates noisy, wrong diffs.
3. **Don't rewrite the past.** Historical `source` labels / values that predate
   a definition or parser fix are left as-is; the series converges forward.
4. **No-split fuel column → leave empty, never `0.0`.** A `0.0` wrongly asserts
   "zero petrol cars" and breaks the TTM strict-window logic (see the
   production issues in `05-flows.md`).
5. Variant definitions stay anchored to EU vehicle classes (`09-glossary.md`)
   so countries remain comparable.
6. Estimated/modelled rows are flagged in their `notes` column.
7. **`builder_history/` and `backtest/` are different quantities — never one
   series.** `builder_history/` is what the gallery *actually estimated* on a
   date, recovered from git, and cannot reach before 2025-09. `backtest/` is
   what *this* model says re-fitted on data truncated to a date, and reaches
   2015. Anything rendering the backtest must also carry its caveat: it
   truncates today's **revised** CSVs, so it is an upper bound, not a clean
   out-of-sample test. See `docs/architecture/03-data-objects.md` §3.7/§3.8.

### When you change X, also update Y

- **A data source's logic** → `scripts/fetch_<c>.py` **and** `.github/workflows/fetch-<c>.yml` **and** `docs/architecture/NN-source-<c>.md` (and `footnotes.csv` if a caveat changed).
- **A workflow or the render/dispatch mechanism** → mirror it in `docs/architecture/02-components.md`, `05-flows.md`, `08-deploy-ops.md`, `architecture/bev-gallery-architecture-brief.md` **and** `README.md`. These are the canonical architecture; leaving them stale is a bug.
- **The model / plots / render** → `R/*.R`, then re-render the affected countries, then update the docs if behaviour changed. The PR's `preview-render.yml` run shows base vs PR charts before merging.
- **The uncertainty bands** → `R/bands.R` **and** `docs/architecture/44-uncertainty-bands.md` (the explanation end users and AIs rely on; re-check its §6 validation after any method change), then dispatch `backfill-bands.yml`. The file slug is `slug_country()` in `R/data.R`, mirrored by `bandSlug()` in `index.html` — change both or neither.
- **Country source pages** (`sources/*.html`) → edit the source doc `docs/architecture/*-source-*.md` or an entry in `docs/architecture/country_source_stubs.yaml` (a country checked but not built: `docs/architecture/candidate_sources.yaml`); the HTML is regenerated by `scripts/build_source_pages.py`. Likewise `sources/schedule.json` (freshness and release calendar in the Sources tab) comes from `scripts/build_schedule.py` and `manifest.json` from `build_manifest.R`; `schedule.html` is only a static redirect to `#sources`.
- **The home page's Latest updates** → `scripts/build_updates.py` (writes `sources/updates.json`) **and** `scripts/test_build_updates.py` **and** `docs/architecture/66-latest-updates.md`; never a hand-kept list.
- **The Shares table or its post-prep catalog** → `scripts/build_shares.py` (writes `sources/shares.json` and `data/derived/shares.{json,csv,md}`) **and** `scripts/test_build_shares.py` **and** `docs/architecture/03-data-objects.md` §3.18; never hand-edit the outputs. The catalog is observed TTM only — do not add modelled or forecast values to it. A series that also counts used imports goes into `USED_IMPORTS_IN_WHOLE` **and** gets the `†` in `index.html` (`test_used_imports_mirror_index_html` pins the mirror).
- **A data CSV by hand in a PR** → also run `python3 scripts/build_shares.py` and commit `sources/shares.json` and `data/derived/shares.*`; the PR check `build_shares.py --check` fails otherwise.
- **Policy notes on the Shares rows** → `sources/policy-context.json` only (schema `03-data-objects.md` §3.19). Official public sources only, every entry with `source`, https `url` and `as_of`; no entry means unknown. Review it when a national incentive starts or ends, bump `updated`, and run `scripts/test_policy_context.py`.
- **UI text (EN/DE)** → every string a reader sees in `index.html` exists in English **and** German, side by side: static markup carries the German next to the English (`data-de`, `data-de-html`, `data-de-title`, `-placeholder`, `-aria`, `-label`, `-tip`), script-built text is `bevTr('English', 'Deutsch')`, FAQ entries have `qDe` / `answersDe`. Write the German as natural everyday German that addresses the reader with **du**, never "Sie", not as a word-for-word translation. Data, numbers, country names, the gallery's chart images, CSV exports, PNG social cards, the World Map GIF and article titles stay English (charts drawn in the page follow its language); so do the names *Time Interval* and *Modelled*. Language order: `?lang=`, then localStorage `bev-lang`, then the browser language; switching reloads. Text a script fills, or that stays English on purpose, gets `data-i18n-skip`. `scripts/test_german_ui.py` fails on visible English without German.
- **Frontend / UI** → `index.html` (single file; the country registry `SD_COUNTRIES` and fuel order `SD_FUEL_ORDER` live there).
- **What the published site contains** → `scripts/build_site.py` **and** `scripts/test_build_site.py` **and** `docs/architecture/02-components.md` § 2.8. A workflow whose bot commit has to go live dispatches `deploy-site.yml`.
- **Link previews or the sitemap** → `scripts/build_og_cards.py` (cards: observed figures only, never the curve) and `scripts/page_head.py` (tags, `sitemap.xml`) **and** `scripts/test_page_head.py` **and** `docs/architecture/02-components.md` § 2.20.
- **The palette or type stack** → edit `index.html`'s `:root` block only (and
  its dark twin `:root[data-theme="dark"]` — a new colour token needs a value
  in both), then re-run `scripts/build_theme.py`. Charts stay light in dark
  mode on purpose (`docs/architecture/02-components.md` §2.12). It is the single source of truth: the
  generated `assets/theme.css` is what `sources/*.html` link, so those
  pages follow automatically and cannot drift
  (`build_theme.py --check` fails the build if the stylesheet is stale).
- **The Builder aggregation or its groups** → `scripts/snapshot_builder.py` **and** `index.html`'s `BUILDER_GROUPS` (they mirror each other; `SPOTLIGHT_COUNTRIES` is deliberately *outside* that mirror), then re-run `scripts/build_backtest_series.py` **and** `scripts/build_builder_gif.py` so the Time-lapse panel and its downloadable animation see the change. `backtest/series/<group>.json` is what the browser actually reads; `backtest/params|weights/<YYYY-MM>.csv` and `builder_history/<date>.csv` are the two archives behind it (invariant 7).
- **The Fleet projection, its defaults or its calibration** → `index.html` (`projectCountryFleet*`, `fleetTurnover`, the `haz*` defaults) **and** `scripts/build_fleet_calibration.py` **and** `docs/architecture/37-fleet-data-harmonization.md` §7 **and** the Fleet entries of the in-page FAQ **and** the public explainer `docs/architecture/65-fleet-model.md` (→ `sources/fleet.html`, charts in `assets/fleet_figures.js`); `scripts/test_fleet_model.py` pins the behaviour. Energy / emissions factors → `energy_factors.csv`, then `scripts/gen_energy_factors.py`, and `architecture/energy-view-methodology.md`.
- **Add a country** → follow **`docs/architecture/42-adding-a-country.md`** end to end (probe → scope → fetcher + tests → workflow → data → gallery wiring → **Builder groups in both mirrors** → docs → **backtest history on the PR branch** → checks → after-merge render), and make `scripts/check_country_integration.py` pass — CI runs it on every PR and fails on anything left out. A fetched-but-never-rendered series goes into `DATA_ONLY_SERIES` in `R/build_backtest.R`.
- **A derived-powertrain rule (Argentina)** → edit `classification/argentina_rules.csv` (ordered, first match wins; fill `reason`, `evidence` and a real example), run `scripts/test_fetch_argentina.py`, add a line to the decision log in `docs/architecture/39-source-argentina.md` §4.5, then dispatch the fetch with `force` so the whole history is re-classified. Never widen a brand-wide rule to fix one model.
- **Top brands / models for a country** → only for sources with brand + model per registration: count `(class, brand, model)` in the fetcher with the *same* class logic as its CSV — PETROL / DIESEL too where the CSV has its own petrol / diesel split, never where it leaves them empty — write `market/<slug>_top.json` via `scripts/market_top.py` (behind `guarded`, never in the render trigger), add it to the workflow's commit list and `market_breakdown:` to the source doc front-matter; a `Used` variant gets its own `market/<slug>_used_top.json` under `market_breakdown_extra`; extend `scripts/test_market_top.py`. Recipe: `03-data-objects.md` §3.16.
- **Add/rename a variant** → the `09-glossary.md` variant table, the fetcher, and the country's `variants` list in `SD_COUNTRIES`.

### Conventions

- **Validate every workflow change with `actionlint`** before pushing. YAML
  parsing is *not* enough: GitHub evaluates `${{ … }}` expressions anywhere in
  a `run:` block — **including inside shell comments** — so a stray or empty
  `${{ }}` makes the whole file "Invalid workflow file".
- Commit messages: conventional prefixes (`chore:`/`fix:`/`feat:`/`ci:`). Data
  commits read `chore: update <Country> data from <source>`; render commits
  `chore: render <Country> (<variant>)`.
- Keep changes **surgical** and single-concern. A Submit-Data PR must touch
  exactly one `data/<Country>.csv` and nothing else.
- **The monthly release note is written in PR descriptions.**
  `release-stand.yml` rebuilds the month's draft release on every push to
  `master` and publishes it on the 1st of the next month; Zenodo archives
  what is published (`scripts/build_release_note.py`, [08 § 8.13](docs/architecture/08-deploy-ops.md)).
  Its visible part is every line that starts with `Release:` in a PR merged
  that month, grouped by that PR's `Release-section:` line, each sentence
  citing its PR. So every PR that a person or an agent opens and that touches
  data, fetcher or workflow behaviour, or anything a reader sees (a new view, a
  changed method or definition, corrected past data, a new country or variant,
  a fetcher that is repaired, made more robust or now warns, the licence) ends
  its description with these two lines, at the start of the line, outside any
  list or quote:
  `Release: <one short changelog sentence>` and
  `Release-section: <Added | Changed | Data>`
  (`Highlights` also exists, for the rare headline). Only changes with no
  effect on data, fetcher behaviour or what is shown get no line: pure CI
  infrastructure, refactors without effect, docs-only changes, and the bots'
  routine data updates (`chore: update <Country> data from <source>`, which are
  commits, not PRs). Never write `Release: none`; if in doubt, write the line.
  If the PR changes after the line was written, rewrite the line; it is read
  again at every build, also after the merge.
  **Style: a changelog, not an explanation.** One sentence, English, verb-led or
  "X now …" / "X can be read again", for a reader who has not seen the PR. Say
  what changed, never why or how: no justification, no method detail in
  parentheses, no table or file names, no PR numbers. Vary the wording; do not
  start every Added line with "Added". Examples: `Added an A4 brief per
  country.` · `Ireland source can be read again.` · `Switched the source for
  <country> from ACEA to <source>.` · `Japan and South Korea now log monthly
  hydrogen cars.` · `The Fleet tab is now calibrated per country.` · `Removed
  the Buy Me a Coffee icon from chart captions.`
  **Sections.** **Added** = a genuinely new feature a reader can use, not a
  small addition to a feature that is itself new this month. **Changed** = an
  existing view, method or licence behaves differently. **Data** = figures
  corrected, extended or reclassified, a source that can be read again, or a
  more robust fetcher (older PRs may still say `Release-section: Data
  fetching`, which is treated as Data).
  **One story, one line.** If several PRs in the same month make one feature
  or fix, they all reuse that exact `Release:` sentence and the same
  `Release-section:`. The script lists the sentence once and cites every PR,
  e.g. `(#450, #452, #489)`. Leave `Release:` empty on follow-ups whose change
  the sentence does not mention (fixes to something new this month, or a small
  addition to it). A PR with several `Release:` lines shares its one section;
  use that only when the PR truly belongs to two stories. A missing or unknown
  section lands in "Other".
- **Never commit secrets/tokens.** Fetchers use repo secrets and relays
  (`docs/architecture/07-secrets-trust.md`, `08-deploy-ops.md` §8.4); the Worker
  holds a fine-grained PAT set via `wrangler secret`.

Keep this file compact and permanent. Push volatile detail down into the linked
living docs and link to it — don't duplicate it here.

### Optional fuel-cell detail

`FCEV` is an optional numeric registration-data column for confirmed fuel-cell
vehicles (UI: **FCEV / H₂**), not hydrogen combustion (HICEV). It is disjoint
from `OTHERS` and explicit `ICE`; never subtract it twice or add it to BEV.
Blank means unknown; only a reported zero is `0`. JP/KR writers activate it
only for future new periods beyond the pre-write CSV watermark; an old blank
stays unknown even on `--force`. Other source mapping/history changes require
a separate review. Legacy three curves retain FCEV in their residual ICE; legacy TTM and
`series.b` retain it in inclusive Other. `series.breakdown.FCEV` is a
non-additive subset, not an extra legacy band. Raw Data separates it only for
fully known whole-resolution windows. Preserve original source TOTAL as the
share denominator. See architecture 03, 04, 09 and 35 for the contract.
