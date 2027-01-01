# 02 · Components

This is the application inventory. For each component: what it is, where it lives, what it depends on, why it exists in this shape (rationale).

## Component map

```mermaid
flowchart TB
    subgraph Frontend["Frontend (browser)"]
        SP["Static Page<br/>index.html"]
    end

    subgraph Edge["Cloudflare Edge"]
        WK["Cloudflare Worker<br/>worker/index.js"]
    end

    subgraph CI["GitHub Actions"]
        RA["Render-country Action<br/>.github/workflows/render-country.yml"]
        BA["Build-manifest Action<br/>.github/workflows/build-manifest.yml"]
    end

    subgraph R["R Code"]
        RP["Render Pipeline<br/>R/render_country.R + data/fit/plots/upsert/post_text"]
        MB["Manifest Builder<br/>build_manifest.R"]
        LR["Legacy Local R<br/>bev_share_*.R (off-repo, on maintainer's Mac)"]
    end

    subgraph Host["GitHub Hosting"]
        GP["GitHub Pages"]
        REPO["Repo: data/, posts/, images/, params.csv, weights.csv, manifest.json"]
    end

    Maintainer((Maintainer))

    SP -.served by.-> GP
    SP -- POST --> WK
    WK -- REST --> REPO
    RA -- invokes --> RP
    BA -- invokes --> MB
    RA -- commits --> REPO
    BA -- commits --> REPO
    LR -- commits --> REPO
    Maintainer -- manual dispatch --> RA
    REPO -- "push to images/**" --> BA
    REPO -- auto-deploy --> GP
```

---

## 2.1 Static Page (`index.html`)

### What it is

A single ~13,600-line HTML file with inline CSS and inline JavaScript. No build step, no framework, no transpiler. Served verbatim from `master:index.html` by GitHub Pages.

### Navigation (2026-09 redesign)

The flat tab strip was replaced by **four primary entries with a sub-nav**, each primary being a link to its family's first section:

| Primary (`data-nav`) | Target | Sub-nav |
|---|---|---|
| Trends (`trends`) | `#about` | The start page (hero chart). No sub-bar. |
| Charts (`charts`) | `#gallery` | The country-chart gallery. No sub-bar. |
| Standings (`standings`) | `#shares` | Shares, Thresholds, Durations, Time Interval. A slim `#standingsHero` sits above every Standings tab as one compact row (You / World / EU, grouped left, not a stretched grid) with the observed data month as a small caption. It shows only what the table does not: the visitor's country with rank and TTM share of New Cars, and live World / EU aggregates. Those aggregates are the same live volume-weighted TTM the Trends hero already uses (`window.__bevWeightedTtm` over `__bevWorldMembers` / `__bevEuMembers`). They are not baked into `sources/shares.json`, so the number stays live. No top-N list, no modelled figures. |
| Sources (`sources`) | `#sources` | One view for sources, shares and freshness (details in the Sources overview row below): status chips (filter), search and sort, then one per-country table in the shared ranking-table style: flag + name, 12-month BEV share, latest month, modelled now, status pill, source (official link) with cadence, and Brief / Card / Details links. The two observed shares come first; the modelled column says in its tooltip and in the lede that it is the fitted curve extrapolated to today, not a forecast. When sorted by country, rows are grouped by region under small-caps labels. On a narrow screen one label line sits on top and each country takes two lines: the name with its three shares, then status, source and links (the Details pill is dropped there, the name opens the same page). Wholesale and 4-Wheelers stay out of the labels. |
| More (`more`) | `#rawdata` | Raw Data, Compare, Map, Builder, Fleet, Submit Data, Feedback |

`.nav-sub` blocks are `hidden` and revealed only for the active family (Standings and More). Trends, Charts and Sources have no sub-bar. FAQ is deliberately **not** a primary item — it is reached from Trends / About. Feedback stays under More; the FAB and the emoji cluster only open the form (both capture tab context). Map lives under More so Trends stays a single start page.

**Existing `#hash` values stay valid.** `#about` is still the default home, and old links, bookmarks and the `context.hash` recorded in feedback issues still resolve. The one addition is `#sources` (`tab-sources`). The sections are `tab-about`, `tab-faq`, `tab-submit`, `tab-feedback`, `tab-gallery`, `tab-shares`, `tab-thresholds`, `tab-durations`, `tab-speed`, `tab-builder`, `tab-compare`, `tab-rawdata`, `tab-fleet`, `tab-worldmap`, `tab-sources`.

A small inline script measures the header and the (now wrapping, not scrolling) tab bar into `--header-h` / `--tabs-h`, so `--chrome-h` and the sticky offsets stay correct at every width. Up to 700px only the five primary items stay in view (`.tabs{display:contents}`, `.nav-primary` is sticky); the sub-bar scrolls away with the page, and `--tabs-h` measures the primary row alone.

The column heads of the rankings and of the Sources table stick right below it (`--head-top`, set on `.tab`; a card that scrolls sets it to 0). Heads can only stay in view while their card does not scroll itself, so a ranking card scrolls sideways only where its rows do not fit: Shares never, the others below 1180px, with several vehicle classes picked below 1280px.

### Tabs

| Tab | Source of data | What it shows |
|---|---|---|
| Gallery | `manifest.json` + `images/<period>/<slug>_*.png` | Grid of all PNGs filterable by country, type, period |
| Thresholds | `params.csv` | When each country reaches 20%/50%/80% BEV under the current model. **Region** filter (#336): All / a `COUNTRY_REGION` continent / a Builder quick group (EU, Western/Northern/Southern/Eastern Europe); hides the other countries and re-ranks `#` within the region (CSV/PNG export and the "Left out" note follow it; with a region set, the PNG/SVG title gets ` · <Region>` and the filename `_<Region>`, e.g. `bev_thresholds_EU_….png`; *All* keeps the old title and filename). Same control on Durations and Time Interval. |
| Durations | `params.csv` | How many years each country needs to traverse 20→80% |
| Time Interval | `params.csv` | The Speed ranking: one HTML table row per country, in the shared ranking style. The Interval column is a horizontal bar from From%→To% BEV share with a dot at Mid%; From / Mid / To use month-year labels (e.g. Oct 2026) and Duration is `6y 1m`. Sortable by start/mid/end/duration. Custom From/Mid/To inputs default to 20/50/80. Region filter like Thresholds/Durations. PNG and SVG export still render the poster-style interval chart with `@LeRaffl` tag, created timestamp (incl. time, UTC) and `data per <oldest> (<country>) – <newest>` footer. |
| Builder | `params.csv` + `weights.csv` (+ `bands/<slug>.json` for the uncertainty band) | Weighted aggregate BEV/ICE/PHEV curves for arbitrary country sets or predefined groups (EU, World, …). Plots **real monthly dates** (`monthGrid(2015, 2050)`), not index time. ICE and PHEV always draw — the old "Show ICE & PHEV" toggle is gone (`showICE` is a `const true`). There is no Build button: every change redraws (`builderChanged()`; a run token drops a result that a newer choice has overtaken). The observed group line runs to the newest month in which countries carrying at least 10% of the group's weight have reported (`GROUP_MIN_COVERAGE`, `maxDataPer()`), so a single tiny early reporter is never drawn as the whole group. A country that has not reported a month yet counts with the average of its last three months, for at most a year (`GROUP_CARRY_MONTHS`); left out, a large late reporter moved the line (without India, "Asia" jumped from 34% to 39% in October 2026). From the month where less than 95% (`GROUP_SETTLED_COVERAGE`) has reported the line is dotted and the hover names the reported part. `obsMonthlySteps()` spreads a country's lone quarterly figure over its three months and a lone yearly one over twelve before weighting; counting them only in the stamped month made the vans, trucks and buses lines jump every third month. A row whose `BEV` is empty is unknown and left out (`obsCounts()`), e.g. ACEA's TOTAL-only yearly rows for 2021 and 2022. |
| Compare | `params.csv` + `weights.csv` + `data/<Country>.csv` (+ `bands/<slug>.json` for the uncertainty band) | Overlay of **any number** of curves (same powertrain, same variant) for individual countries or aggregated regions. Each series is a chip in the colour of its curve with ✕ to remove it; **+ Add** opens the search (next section) with countries, their vehicle classes and the groups, and stays open for several. *Or straight to the top* fills in the countries of a region with the highest 12-month BEV share. Changing the vehicle class moves countries and groups together; a country without that class stays as a grey chip. The first three keep their labels; past three only fitted curves draw (no monthly steps) and the others are named on hover. Overlays the observed months (volume-weighted share from raw CSVs, summed across member countries for aggregates) — it reads `data/*.csv` directly, *not* `series/`. Redraws on every change, like the Builder, and its group lines follow the same rules (10%, carried forward, dotted, quarterly). |
| Raw Data | `series/index.json` + `series/<slug>.json` | The country CSVs as stacked bars, one bar per rolling trailing window. Hand-drawn SVG, not Plotly — it renders up to 51 charts at once, and the bar geometry is the feature. Build-time half is `scripts/build_series.py`; spec in [35-proposal-raw-data-tab.md](35-proposal-raw-data-tab.md). |
| Fleet | `fleet/fleet_initial.csv`, `fleet/fleet_calibration.json`, `fleet/grid_mix.csv`, `params.csv`, `weights.csv` | Bestand projection (separate from new-registrations data). Attrition is **calibrated per country** to its observed net turnover by default (switch in the Hazard section; `37-fleet-data-harmonization.md` §7); the Energy sub-view charges each country from its own grid (`architecture/energy-view-methodology.md` §6a). The tab links to its public explainer, `sources/fleet.html` (`65-fleet-model.md`). A **Vehicle class** selector (Cars / Vans / Trucks / Buses) appears where stock exists for more than cars (Norway so far; doc 37 §8); energy and CO2 stay car-only. The **10% and 15% electric** sub-view lists when each country's fleet passes those battery shares, observed or projected to 2040 (doc 37 §7.4). View modes **Number** / **Share** (several countries are summed into one fleet over their common years) and **Compare countries** (#288: one BEV-share-of-fleet line per country over all of its own observed years, dashed projection from its own last observed year). Everything redraws on change (no Build button); countries and drivetrains are folded lists above the chart, the projection's assumptions are folds below it, and the charts use the Builder's `publicationLayout()` through `fleetLayout()`. The first year of **Period** (default `VIEW_START_YEAR` = 2015, the year the Builder chart's x-axis starts; clear it for every observed year, e.g. Denmark from 1992) trims the chart's x-range only, the projection is unchanged: the same view-only rule as the Raw Data timeframe. A start year after the last drawn year shows a *No fleet data from <year>* note (as Raw Data notes "nothing to draw") instead of an empty chart. |
| Sources overview | `sources/schedule.json`, `sources/shares.json`, `sources/overview.json`, `sources/briefs.json` | The one overview page (`#sources`): status chips, search, a table sortable by column header or dropdown with 12-month share (`obs[-1]`), latest month (`last`, written by `scripts/build_shares.py`), modelled BEV share now (fitted curve `1 - exp(v1·(t−t0)^v2)` at today's date, from `shares.json` v1/v2/t0; `—` for excluded fits; labelled an extrapolation, not a forecast; default sort is the 12-month share), status pill, source link + cadence, and Brief / Card / Details links; then region briefs (a sortable table with the same three numbers in the same order, plus the brief's one-line headline, which the German page leaves out because the briefs are English only: modelled now = the Builder's group curve, i.e. the weighted sum of the members' fits shipped as `[w, v1, v2, t0]` rows in `overview.json` and evaluated at `schedule.today`; 12-month share and latest month from `region_card.load`, i.e. the weighted members over one common window), checked candidates (`sources/overview.json`, from `scripts/build_source_pages.py`) and the release calendar. `#schedule` redirects here. `sources/index.html`, `sources/flyer/index.html` and `schedule.html` are redirect stubs to `#sources`; `schedule-<YYYY-MM>.html` and `schedule.ics` are no longer built (`R/render_schedule.R` remains only as the FLAG/LABEL registry). |
| World Map | `params.csv` + `weights.csv` | Choropleth of current BEV share. **Colour scale is a single-hue blue ramp, light → dark** — the data is a magnitude with no meaningful midpoint, and a monotonic lightness ramp stays readable under every form of colour blindness because luminance is preserved. It replaced two opposed red↔green scales, the pair protanopes and deuteranopes cannot separate ([#226](https://github.com/LeRaffl/LeRaffl-Gallery/issues/226)); measured, the old scale put two adjacent steps at ΔE 1.9 under deuteranopia and 4.3 under *normal* vision. Dark always means further along, so `year`/`duration` set `reversescale` rather than carrying a second scale. The two off-scale categories — `pioneer` (amber `#c2701a`) and `stalled` (warm dark grey `#6e6258`) — sit outside the ramp **and** carry a heavier outline, because five ramp steps plus two categories is more than colour alone can separate. `stalled` uses the tables' own `rowHasNoTransition()` rule (plus "no crossing within a reasonable horizon"), so a market the tables list as *shows no transition* is never painted on the ramp — and never as a pioneer: `wmClassify()` returns a dedicated `notrans` class **before** any value-based check (a collapsed fit such as Portugal HDV yields a fitted crossing year in the past and used to land in *Pioneers*, [#266](https://github.com/LeRaffl/LeRaffl-Gallery/issues/266)); `wmRender()` draws `notrans` in the grey layer and *No transition* list, never on the ramp or in *Pioneers* (share mode keeps its fitted share). Regression test: `scripts/test_worldmap_classify.py` (before 2026-09 Japan and Peru were painted blue with 80 % years around 2100–2140). All map colours live in one `WM_COLORS` object that also paints the swatches in the legend and in front of the Leaders / Laggards / Pioneers / No-transition headings (dark / light ramp step, amber, grey) — the headings used to be green and red, the exact pair red-green colour blindness cannot separate. Checked with the dataviz validator (Machado 2009 simulation): amber ΔE ≥ 21 to every ramp step, the grey ≥ 13 (the old `#8a877e` was 10.6 against the mid step). **Every variant uses the Cars scale:** the P5..P95 range is computed from the Cars (`whole`) rows for the chosen mode and threshold, so the same colour means the same year on the Cars, Vans, HDV, Buses and Used-imports maps (`WM_REFERENCE_VARIANT`; the variant list is `allow` in `wmLoadData()`). Unreliable fits (`rowIsUnreliableFit`) stay off the map on purpose, like in the tables. Has a **variant selector** (`#wmVariant`, revealed once more than one variant is available) — no longer whole-market passenger cars only. |
| About | inline + `sources/updates.json` | Landing section; the default active tab. Its **Latest updates** section (new figures and site changes, never renders) reads `sources/updates.json`, see [66](66-latest-updates.md). |
| FAQ | inline `FAQ_DATA` array | Searchable Q&A. It starts with what the project does and what is modelled, because *How the numbers work* on the home page lands here |
| Submit Data | Worker `POST /submissions` | Form for new monthly data points + corrections |
| Feedback & Questions | Worker `GET/POST /issues` | Public discussion thread mirrored from GitHub Issues. If the list cannot be loaded, the tab says so and links to the issues on GitHub |

**Links that open the same chart.** The settings of Builder, Compare, Fleet and Raw Data travel in the hash (`#builder?g=eu&v=vans`, `#compare?s=@eu,Norway:Vans&p=PHEV`, `#fleet?c=Norway,Germany&m=compare&to=2040`, `#rawdata?c=Germany&n=12`), and so does the country card (`#country?c=Norway&v=vans`). The address follows every change, and **Copy link** (the share sheet on a phone) hands out the same address; a pasted link applies at once. `shareableTab()` serves the first three with a `read()` / `apply()` pair per tab; Raw Data keeps its own `stateHash()` / `readHash()`, which also feeds its QR code. What a link does not name goes to its default. In the Fleet every number, tick and radio input is covered under its `id` or `name` and appears only when it differs from the value in the HTML, so a new assumption needs no extra line. Links carry names, not positions: Raw Data's short form for more than eight countries is three characters made from each name (`h.…`, or `n.…` for the ones left out). Its old bitmask form (`b…`) is still read, but it shifted whenever a country was added. `scripts/test_share_links.py` pins this.

**Country card and search.** Two dialogs at the end of `index.html`, both fed only with data the site already loads:

- **Card** (`#countryCard`, `openCard(country, variant)`): the observed 12-month share with its place in the Shares table, the change in percentage points against the same month a year earlier, the observed series as a chart to read with a finger, the 20/50/80% dates (the same functions as Thresholds, with the same "no transition" and "no reliable curve" cases), the tags, the policy notes, and links into every tab for that country. Country names in the rankings, Sources, the start page and the gallery open it, and so does a click on the World Map. It has its own link, `#country?c=Norway&v=vans`, which lies over the start page or the tab that is open.
- **Search** (`#finder`): countries under all their names (`searchAliasesFor()`) plus the pages of the site. A typed word has to match a name, or, in Compare, a vehicle class; names come first ("schw" finds Schweden before schwere Lkw). `window.__bevFinder()` offers the same list to a tab that wants something picked; Compare uses it.
- On a phone both are sheets over the page and take one history entry, so the back gesture closes them; the card can also be pulled down. On a desktop the card sits at the side and the page stays usable.
- `#gallery?c=Germany` opens Charts filtered to a country.

`scripts/test_country_card.py` pins the rank, the change, the order of the search and the wiring.

**On a phone.** Rules that hold for every tab:

- **A chart never catches the page.** Plotly charts get `dragmode: false` on a touch screen: up and down scrolls, sideways reads the values (the handlers next to `downloadPlotlyChart()`). The World Map pans only once it is zoomed in (`wmDragmode()`).
- **A new tab opens at its top, going back returns to the old place**, and the link of the open tab scrolls to the top (`activateTabByHash()`; visited history entries carry `seen`). Code that calls `history.replaceState` passes `history.state` on.
- **The rankings never scroll sideways.** Up to 700px a row is laid out as a small card: place, country and value on the first line, below it the bar or the dates in boxes, then the tags. The whole row opens the country card. The filters fold behind one button at the same width.
- **Fields are 16px** (iOS zooms into smaller ones) and small marks have a larger touch area; both in the "Phones and tablets" block of the stylesheet, for `pointer: coarse` only.
- **The wordmark scrolls away, the five main tabs stay**; the feedback button steps aside while reading down.
- **The large view of a chart** goes to the next one by swipe, arrow keys or ‹ ›; the back gesture closes it.

**Downloads.** A Plotly chart is exported at 1200 × 675 (16:9, twice the pixels), on a phone at 540 × 675 (4:5, 1080 × 1350 pixels) in the phone's own layout. The export swaps "Source Serif 4" for Georgia: Plotly cannot quote a font name with a number in it and writes a broken SVG. Everything is saved through `saveBlobAs()`: on iPhone and iPad it opens the share sheet, where "Save Image" leads to Photos, elsewhere it downloads. `scripts/test_downloads.py` pins formats, fonts and that choice.

### Notable in-page features

- **Landing hero chart** (`#galHeroPlot`): a **hand-rolled inline SVG**, not Plotly — it is the first paint and must not wait on the plotting library. Its "home market" comes from the browser timezone (`Intl.DateTimeFormat().resolvedOptions().timeZone` against `TZ_COUNTRY` / `TZ_PREFIX`), falling back to Germany; **no IP lookup, no geolocation prompt.** `homeCountry()` is shared with Compare via `window.__bevHomeCountry` so the timezone table is maintained once. The chart fails soft: if `params.csv` is unavailable the figure hides itself and the rest of the page still works.
- **Search** (`#heroSearch` on the start page, the magnifier in the header, `/` or Ctrl/⌘ K): one list of countries and pages, see *Country card and search* below
- **Copy-post button** on every Gallery card: fetches `posts/<slug>.txt` and writes to clipboard
- **FAB** (floating action button) bottom-right: opens the feedback modal from any tab with the current tab's filters captured as context
- **Math captcha** on feedback submit (3 + 4 = ?), **honeypot** on both feedback and submit
- **Lightbox** on chart click → larger image + Download link

### Runtime data dependencies

Beyond `manifest.json` / `params.csv` / `weights.csv`, the page fetches **`series/index.json` once and `series/<slug>.json` per country on demand**. That is a runtime dependency on the output of [`scripts/build_series.py`](../../scripts/build_series.py) — a stale or missing `series/` directory degrades those surfaces, it does not merely age them. Per-country files mean picking one country costs one request and a single-country data update invalidates one cache entry.

Two consumers, and it is worth keeping them straight:

| Surface | Observations come from |
|---|---|
| Raw Data | `series/index.json` + `series/<slug>.json` |
| Landing hero chart | `series/index.json` + `series/<slug>.json` (home market only) — so `series/` is on the **first-paint** path, not just behind a tab switch |
| Compare | `data/<Country>[_<Variant>].csv`, fetched and parsed in the page (`fetchObsCsv`) |

### Reconstructed rows (`v1 = 0` anchor recovery)

`params.csv` stores `v1` at CSV precision. A curve whose real `v1` is small
enough rounds to a literal `0` in the file, which is not a usable Weibull. The
page does not drop those rows: `recoverV1FromAnchor()` / `applyV1Recovery()`
reconstruct `v1` at load time by anchoring the model to the row's most recent
observation, and every `params.csv` consumer on the page (Thresholds, Durations,
Time Interval, Builder, World Map) then works off the recovered value.

**Consequence worth knowing when quoting these rows:** a recovered curve is
pinned to one observation rather than fitted across the series, so its dates can
sit a few months either side of what a full re-fit would produce.

**Where `v1 = 0` comes from** is documented in full in
[08-deploy-ops.md § Indonesia v1=0 corruption](08-deploy-ops.md#indonesia-v10-corruption)
— that section is canonical for the cause, the backend self-heal
(`R/upsert.R::heal_v1_zero_rows()`) and why both layers are kept. Read it before
changing anything here.

**Do not hardcode a country list.** The trigger is `v1 == 0` *exactly*: a
property of a row's rounding at a point in time, not of a country. It moves as
parameters are re-fitted and as the corruption in §8.8 recurs. A note on the
Thresholds tab used to name Indonesia; it was dropped in the 2026-09 redesign and
had by then gone stale anyway — Indonesia's `v1` currently reads `-6.7e-17`, near
zero but not *at* zero, so it is fitted normally. Note that this is **not** a
permanent state: §8.8 describes the corruption as episodic, so Indonesia can
re-enter the recovery path at any time. To see what is affected right now, read
`params.csv` and select `float(v1) == 0`.

### Fit reliability gate (`fitReliability()`)

Not every fitted curve can carry a ranking. One function in `assets/fit_core.js` (loaded by `index.html`),
`fitReliability(row)` (next to `rowHasNoTransition`), classifies each
`params.csv` row as `ok`, `provisional` or `excluded`, and **every** consumer
reads that verdict: Thresholds, Durations, Time Interval, the World Map, the
gallery tags and the per-group quartile pools behind the *Fast/Slow* and *Early/Late starter* tags (see [61-tag-system.md](61-tag-system.md)). Keep it
one function — a second, slightly different copy in one tab is how rankings and
tags start to disagree.

A row is **excluded** when any one of three tests fails:

| Test | Rule | Why a separate test |
|---|---|---|
| unsettled | `refit_swing > FIT_UNSETTLED_SWING` (25 y), or `Inf` | The 80 % date still jumps with each new month. |
| collapsed | no valid shape (`v2 ≤ 0`, `v1 ≥ 0` or non-finite), or 10 %→80 % in `< FIT_COLLAPSE_SPAN` (3 y) while `ttm_bev_share < FIT_COLLAPSE_OBS` (80 %) | A near-vertical step the data has not reached. It can repeat identically on every refit (Argentina), so `refit_swing` alone does not catch it. The fastest *observed* transitions take 5–8 years. |
| stale | `data_per` more than `FIT_STALE_MONTHS` (12) before today | The curve describes a market no longer observed (Belgium Vans ended 2023-03). |

`provisional` = swing between `FIT_PROVISIONAL_SWING` (5 y) and the unsettled
cut-off; tags stay, drawn hollow.

What exclusion does: the row drops out of the three ranking tabs and the map (a
note under each table names what was left out), its gallery cards carry a
single *Unreliable fit* pill whose popover lists the failed tests, and the
gallery's **Fit** filter can hide those charts. The chart PNGs themselves are
never touched. Rows that already read "shows no transition" keep that label and
stay in the tables: `rowIsUnreliableFit()` checks `rowHasNoTransition` first.
The Builder is deliberately **not** gated — it aggregates by volume weight and
mirrors `scripts/snapshot_builder.py`, and changing its inputs is a Builder
change (see AGENTS.md).

The gate is a browser-side reading of the fit, not a fix for it. Some collapses
are optimizer failures in `R/fit.R` (Belgium Vans/HDV, Romania Vans, Slovakia
HDV: Nelder-Mead from the single start `(-0.1, 4)` stops far from the
least-squares minimum). Fixing that belongs in `R/fit.R` and needs review.

**Known gap, as of 2026-09.** The two rows currently on `v1 = 0` are
`Uruguay|Buses` and `Cyprus|HDV`, and neither is the §8.8 corruption pattern:
both carry `v2 = 4.15` exactly — a round number where every genuine `optim()`
output in the file is a long float — together with `ttm_bev_share = 0`. They look
like placeholder rows for which no fit was ever produced, rather than clobbered
ones. Two consequences follow:

- `heal_v1_zero_rows()` will never touch them. Its fingerprint is
  `abs(v1) < 1e-25 **AND v2 >= 10**`, and 4.15 fails the second test, so the
  backend layer does not apply and they sit permanently on the frontend net.
- `recoverV1FromAnchor()` anchors them at the `v2 < 10` branch, i.e. **50 % BEV
  share at `data_per`** — for two rows whose measured TTM share is `0`. Whatever
  those rows render is an artefact of that assumption, not a fit.

Not fixed here because it is a data question rather than a frontend one, but do
not quote either row until it is resolved.

### EN/DE interface

The whole interface exists in English and German. English is the page as
written; the German sits right next to it, so whoever edits one sees the
other:

| Where the text is | How the German is written |
|---|---|
| Static markup | `data-de` (text), `data-de-html`, `data-de-title`, `data-de-placeholder`, `data-de-aria` (aria-label), `data-de-label` (optgroup), `data-de-tip` (info bubbles) on the same element |
| Text built by a script | `bevTr('English', 'Deutsch')` |
| Larger blocks (FAQ, glossaries) | `qDe` / `answersDe` next to `q` / `answers`, or an `X_EN` / `X_DE` pair picked with `window.__bevLang()` |

The first inline script resolves the language from `?lang=`, then
localStorage `bev-lang`, then `navigator.language` (`de*` → German). On
DOMContentLoaded it swaps every `data-de*` attribute in (`applyDe`;
`window.__bevApplyDe(root)` does the same for markup inserted later) and
fires a `bev-lang` window event. The toggle in the header stores the choice
and reloads the page, so script-built text only has to call `bevTr` when it
renders. Months come from `window.__bevMonthLabel` (`Okt`, `Mär`, …); there
is no `de-DE` number format, numbers keep the page-wide English format.

**Tone.** The German is everyday German that addresses the reader with
*du*, never *Sie*, and reads as if it had been written in German. It is not
a word-for-word translation: shorter sentences are fine, and a label may say
what the thing does rather than repeat the English noun.

**What stays English.** Data, numbers, country names, the gallery's chart
images (rendered in R), CSV exports, the PNG social cards (their citation line comes from
`window.__bevCiteEn()`), the World Map GIF, article titles, source pages,
release notes and source names. The names *Time Interval* and *Modelled*
are kept on purpose. Plotly chart titles and footers follow the page
language, and so does a PNG downloaded from those charts.

**Guard.** `scripts/test_german_ui.py` parses the markup and fails on any
visible English text, `title`, `placeholder`, `aria-label`, `label` or
info-bubble text without German next to it. Text that a script fills, or
that stays English on purpose, carries `data-i18n-skip`; a short list of
words that read the same in both languages (BEV, PNG, Play, Region, …) is
allowed. It also checks that every FAQ entry has its German, and that the
German never addresses the reader as *Sie*.

### Why a single file with no build?

- The maintainer runs the project solo and wants to be able to edit the page in any text editor without setting up Node/Webpack/etc.
- GitHub Pages serves it as-is. No CI build required for the read path.
- LLMs and AI agents can read the entire UI in one pass.
- Trade-off accepted: harder to organise, no component reuse, no type safety.

---

## 2.2 Cloudflare Worker (`worker/index.js`)

### What it is

A ~600-line JavaScript module deployed to Cloudflare's V8-isolate runtime. The single bridge between the read-only static page and the write-side of GitHub.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET`  | `/issues` | List feedback issues (cached 60 s) |
| `POST` | `/issues` | Create a feedback issue |
| `POST` | `/submissions` | Open a PR with one or more upserted rows in `data/<Country>.csv` |
| `OPTIONS` | * | CORS preflight |

Full contracts → [04-interfaces.md](04-interfaces.md).

### What's in the env

- `GITHUB_TOKEN` (secret) — fine-grained PAT with Issues R/W, Contents R/W, Pull requests R/W, Metadata R, scoped to this repo
- `RATE_KV` (binding) — Cloudflare KV namespace used as a per-IP counter with 1-hour TTL
- `GITHUB_OWNER`, `GITHUB_REPO` (vars) — non-secret config

### How it gets deployed

The Worker is linked to this repository via **Cloudflare Workers Builds** (configured in the Cloudflare dashboard → Workers → `leraffl-gallery-feedback` → Settings → Builds). Any push to `master` that touches `worker/` triggers `npx wrangler deploy` from the `worker/` subdirectory inside a Cloudflare-managed build container. No local CLI step needed for routine deploys; `wrangler` from the maintainer's Mac is the manual fallback. Secrets (`GITHUB_TOKEN`) live in the Worker's runtime env and are not read from the repo. Full deploy runbook in [08-deploy-ops.md § 8.1](08-deploy-ops.md#81-deploy-the-worker).

### Why a Worker and not Lambdas / Vercel functions / a tiny VPS?

- Cloudflare Workers free tier covers our load comfortably (we'd need >100k requests/day to leave it)
- Cold-start time is essentially zero (V8 isolates, not containers), so the page never feels slow
- The same Worker now hosts Feedback **and** Submit — adding new write endpoints is just another route, no new infrastructure
- Trade-off accepted: limited runtime API (no Node `fs`, no native modules), but everything we do is HTTP fetches so this is a fit

---

## 2.3 R Render Pipeline (`R/`)

### What it is

A set of small, focused R modules that turn `data/<Country>.csv` into the four canonical PNGs for that country, plus a `params.csv` row, a `weights.csv` row, a `posts/<slug>.txt` social-media text, and `bands/<slug>.json` (the CI / PI / TI uncertainty bands for the frontend, [44](44-uncertainty-bands.md)).

### Files

| File | Responsibility | Shape |
|---|---|---|
| `R/data.R` | CSV loader, share derivations, TTM (rolling-12-month) aggregation | `load_country_csv(path)`, `compute_ttm_long(df)`, `ttm_bev_latest(df)` |
| `R/fit.R` | Weighted regression with full time-history loop | `fit_history(df, extrapol = 2200, confidence_level = 0.999)` |
| `R/plots.R` | The four ggplot2 plot constructors. Both trajectory charts share one year axis (`trajectory_x_scale()`): labelled lines on the round years (Jan 2015, 2020, 2025, …), thin lines on every year between | `plot_bev_trajectory`, `plot_ice_bev_phev`, `plot_timer`, `plot_ttm_shares` |
| `R/upsert.R` | Line-level upsert into `params.csv` and `weights.csv` | `upsert_params`, `upsert_weights`, `data_per_from_df`, `compute_weight` |
| `R/post_text.R` | Build the social-media post text per country. When the newest row's notes say `HEV/PETROL/DIESEL estimated` (Czechia's register rows until ACEA replaces them — [51](51-source-czechia.md)), both posts leave HEV out: no "(of which … HEV)", no HEV band, peak or crossing; ICE then includes HEV | `build_post_text(df, country, last_period = NULL)` |
| `R/bands.R` | Confidence / prediction / tolerance bands around the fit, for the frontend only (never drawn on the PNGs). Canonical explanation: [44-uncertainty-bands.md](44-uncertainty-bands.md) | `compute_bands(df, fit)`, `write_bands_json(path, bands, country, variant, data_per)` |
| `R/render_country.R` | Entry point: orchestrates everything | `Rscript R/render_country.R <Country> [<Variant>]` |

### Key invariants

- `R/fit.R::fit_history` is **byte-for-byte the historical Germany script's regression code**, only renamed for country-agnostic use. Do not change the math without coordinating with the maintainer; threshold reproducibility for old runs depends on it.
- `R/data.R::ttm_bev_latest` is the headline: `ttm_bev_share` in `params.csv` and in the backtest. It is `sum(BEV) / sum(TOTAL)` over the 12 monthly or 4 quarterly rows that end with the newest one. If BEV or TOTAL is empty in one of them, or a period is missing, the field stays **empty**; an older window is never shown as current. A gap in another fuel does not matter. The Shares table has the same rule (`build_shares.py::window_at`). Empty means unknown: `ttmBevShare()` in `index.html` reads it as NaN, because `normNumber('')` is 0. Pinned by `scripts/test_ttm_headline.R` and `scripts/test_ttm_empty.py`.
- `R/data.R::compute_ttm_long` (the stacked chart) only emits a row when **every present fuel column except `OTHERS`** has a complete 12-month non-NA window. This is what makes the TTM stack hit 100% from the very first plotted period. `OTHERS` cannot hide a month because it is drawn as the residual, TOTAL minus the other fuels. A gap in another fuel still does: its cars would turn up in "Other" ([#421](https://github.com/LeRaffl/LeRaffl-Gallery/issues/421)).
  Two exceptions keep a late-starting split from cutting the history, both the same rule: **EREV** inside PHEV (China), and an **HEV** column that is empty before a month while its host is filled — the host is `PETROL` (full hybrids sat in petrol until the split starts: Czechia from 2022-01, Netherlands and Finland where their HEV fill starts), or `ICE` in calendar mode (Vietnam, HEV and MHEV). Those empty months count as 0, and until a trailing window lies wholly after the first split month the partial HEV mass stays in the host and the HEV band is 0. MHEV never folds into PETROL (booked inconsistently across sources). **Uruguay** (`TTM_PHEV_IN_HEV_COUNTRIES`) has it the same way for `PHEV` inside `HEV`, there in the middle of the series: the source has no plug-in figure for 2024 and counts those cars as hybrids. Opt-in, because an empty PHEV cell can also mean unknown. Pinned by `scripts/test_ttm_late_hev.R` and `scripts/test_ttm_calendar.R`.
- `R/upsert.R::upsert_params` writes line-level — only the touched country/variant row changes. Previous attempts that round-tripped the whole CSV through `read.csv`/`write.table` caused noisy reformatting (scientific → decimal, trailing zero changes) and were reverted.
- **A chart never claims a split its source does not publish.** Two flags in `render_country.R` carry this, both derived per country/variant and passed through `meta`:
  - `bev_label` — `"EV"` instead of `"BEV"` where the source folds PHEV *into* the BEV column (ACEA's CV release; gated on source **and** variant).
  - `has_phev_split` — `FALSE` where the source publishes a single combined hybrid figure, which the pipeline parks in `HEV` with `PHEV`/`EREV` left empty (Türkiye, Georgia, Colombia, Malaysia, Ukraine, Lithuania's and Estonia's `Used`, and every ACEA CV variant). `compute_shares()` reads an empty column as `0`, so the trajectory plot used to draw a PHEV curve, ribbon, points and legend entry pinned at a zero the source never measured — the chart-level twin of the "leave empty, never `0.0`" CSV invariant ([#210](https://github.com/LeRaffl/LeRaffl-Gallery/issues/210)). When `FALSE`, `plot_ice_bev_phev()` omits the PHEV series and titles the chart `<BEV> / ICE`.

  `has_phev_split` is read **from the data**, never from a country list: which sources split PHEV changes over time (`data.gov.my` gained `plug_in_hybrid_petrol` around 2024), so the curve returns by itself the moment a real value lands. Neither flag touches the fit — hybrids stay inside ICE, so `params.csv`, thresholds and durations are unchanged and countries stay comparable.

### Why split into so many files?

- The original Germany R script was 1360 lines mixing IO, math, plotting, Git operations, and Google Sheets. It was unreadable.
- Splitting by responsibility lets each module have a contract that's testable in isolation. `fit.R` doesn't know about plots; `plots.R` doesn't know about CSVs; `render_country.R` is the only orchestrator.
- The math file is now small enough to audit in one screen, which is essential because of invariant #1 above.

---

## 2.4 Manifest Builder (`build_manifest.R`)

### What it is

An R script that scans `images/` and writes `manifest.json`. The manifest is what the Static Page's Gallery tab fetches at load.

### Inputs and outputs

```
INPUT:  images/<YYYY-MM>/<slug>_<type>_<YYYYMMDD>.png   (recursively)
OUTPUT: manifest.json   (top-level, committed to repo)
```

`manifest.json` shape:

```json
{
  "updated": "2026-05-08",
  "images": [
    {
      "country": "Germany",
      "country_slug": "germany",
      "type": "ICE_BEV",
      "period": "2026-04",
      "date": "2026-05-08",
      "filename": "germany_ICE_BEV_20260508.png",
      "url": "images/2026-04/germany_ICE_BEV_20260508.png",
      "alt": "Germany ICE-BEV-Hybrid trajectory"
    }
  ]
}
```

### Why a separate manifest instead of letting the page list directories?

- GitHub Pages does not support directory listings. The page would have to either (a) hardcode every filename or (b) hit a backend.
- Pre-computing the manifest at push-time is free, fast, and lets the page stay completely static.

---

## 2.5 Render-country Action (`.github/workflows/render-country.yml`)

### What it is

A GitHub Action with two entry points and three inputs:

- **`workflow_dispatch`** — the maintainer's Run-workflow UI button, with a `country` and a single `variant` (dropdown).
- **`workflow_call`** — the reusable-workflow entry point, used only by the genuinely multi-**country** fetcher `fetch-acea.yml`, which fans it out one country at a time (`max-parallel: 1`) passing a single `variant` per country.
- **`variants`** — an optional pipe-separated list (`"Whole|Private|HDV"`) accepted on both triggers. When set it **overrides** `variant`, and the run renders each entry serially in one job. This is how the single-country fetchers (fetch-finland.yml, …) ask for all their touched variants at once: they `gh workflow run render-country.yml -f country=X -f variants=…`, which produces one top-level **"Render: X"** run in this workflow's history rather than a matrix of jobs nested inside the fetcher's own run.

### What it does

1. Checks out the repo (pinned to the branch tip via `ref: github.ref_name`, so a fetcher's just-committed data rows are present)
2. Runs in the prebuilt R image `ghcr.io/leraffl/r-render` (R and the package set ggplot2, scales, grid, png, ggtext, viridis, showtext, sysfonts, glue are already installed — [63](63-r-render-image.md))
3. (No per-job package install: R and the packages come with the image, frozen to a P3M snapshot date.)
4. Builds the variant work-list (`variants` if set, else the single `variant`) and runs `Rscript R/render_country.R <country> <v>` for each entry **serially**, collecting any failures without aborting the rest (mirrors the old fail-fast:false matrix)
5. Commits the resulting `images/<period>/*.png`, `params.csv` row updates, `weights.csv` row updates, `posts/<slug>.txt`, `posts/<slug>_<period>.txt` and `bands/<slug>.json` **once** for all rendered variants via `scripts/commit_render.py`, which repeats a rejected push and merges the shared CSVs by row (see below)
6. Dispatches `build-manifest.yml` explicitly so the generated images are indexed immediately (one dispatch per run, not per variant)
7. Fails the run at the end if any variant failed — so a broken render shows as a red **"Render: X"** entry in the Actions list, while the variants that did render are still committed and deployed

### Why serial-in-one-run for multiple variants?

Every render upserts the **shared** `params.csv`/`weights.csv` (and `heal_v1_zero_rows` rewrites them wholesale). Two renders for the same country running concurrently race on that commit — an earlier per-variant `gh workflow run` fan-out did exactly this and failed intermittently with "conflicting files". Rendering the variants serially inside a single run removes the race without a `max-parallel: 1` matrix, and keeps the whole country's refresh as one scannable run. The per-country `concurrency` group additionally prevents two runs for the *same* country from overlapping.

Renders of **different** countries do run at the same time. `scripts/commit_render.py` commits, then fetches, rebases and pushes, up to 10 times with a random pause, so a commit that lands in between only costs another attempt. `params.csv`, `weights.csv` and `series_meta.csv` are merged by row (key `country,variant`) through a git merge driver that is set up for the job's clone only: git's own line merge calls two neighbouring rows a conflict even when they belong to different countries. The same row changed differently on both sides still fails the run and pushes nothing. Tests: `scripts/test_commit_render.py`.

### Why manual trigger only and not on `data/` push?

Submission PRs typically batch multiple corrections in one merge. Auto-rendering on every `data/` push would re-render before the maintainer's review of the merge result. Manual trigger (plus the fetchers' explicit dispatch) keeps the maintainer in the loop and lets them choose which country to refresh.

---

## 2.6 Build-manifest Action (`.github/workflows/build-manifest.yml`)

### What it is

A GitHub Action that rebuilds `manifest.json` whenever PNG files change.

### Triggers

- Push to `images/**` (any new/deleted/renamed image)
- Push to `build_manifest.R` (the builder itself changed)
- Daily cron at 03:17 UTC as a self-healing fallback
- Manual dispatch, including the explicit dispatch from Render-country after a successful render commit

### Why the cron?

Defensive — if a manual upload bypasses the Render action (legacy local R workflow), the cron still picks it up within a day.

### After the commit

On `master` the last step dispatches `build-source-pages.yml` (which also rebuilds the home page's Latest updates feed, `sources/updates.json`, [66](66-latest-updates.md)). The country briefs (`sources/flyer/<slug>.html`) read the fitted curve a render has just written to `params.csv` and `bands/`, and the source pages read their newest charts from `manifest.json`. A commit pushed with `GITHUB_TOKEN` fires no push trigger, so without this dispatch both would show last month's data until the daily 04:37 UTC run. The dispatch sits here and not in render-country.yml so that the build already sees the new `manifest.json`. A fan-in of renders (ACEA) still ends in one source-pages build: both workflows cancel superseded runs in their own concurrency group. A failed dispatch is a warning annotation, not a red manifest run; the daily run catches up.

---

## 2.7 Fetch Actions (overview)

A family of country-specific `fetch-<source>.yml` workflows that scrape national registration sources, upsert the new monthly row into the relevant `data/<Country>.csv`, and — when a CSV actually changed — dispatch `render-country.yml` to redraw the charts. Each follows the same shape (`workflow_dispatch` + `schedule`, Python script under `scripts/fetch_<source>.py`, EndBug commit, then `gh workflow run render-country.yml`) but the parser is intentionally country-local — every statistics agency has its own URL scheme, file layout, and quirks that don't justify a generic abstraction.

A single-country fetcher dispatches **once** with the pipe-separated list of its touched variants (`-f country=X -f variants="Whole|HDV|…"`); render-country.yml renders them serially in one run, so each fetcher's render is one top-level **"Render: X"** entry in the Render-country-charts history (easy to scan from the mobile GitHub app). The one exception is the multi-**country** fetcher `fetch-acea.yml`, which still calls render-country.yml as a reusable workflow via a `max-parallel: 1` matrix over the changed countries — see [05-flows.md § Flow N](05-flows.md).

The schedules here repeat [08 § 8.11](08-deploy-ops.md), which also lists the workflows without a section in this document (tests, R image, backfills, probes). If a cron changes, change both tables and the `cadence:` line of the source doc.

| Workflow | Source | Variants written | Schedule (UTC) |
|---|---|---|---|
| [`fetch-acea.yml`](../../.github/workflows/fetch-acea.yml) | ACEA monthly PDF press release | Always-list (10): Bulgaria, Croatia, Cyprus, Czechia, Hungary, Iceland, Malta, Romania, Slovakia, Slovenia. Conditional-list: Lithuania (Regitra fetcher, [55](55-source-lithuania.md)), Latvia (CSDD fetcher, [58](58-source-latvia.md)), Estonia (Transpordiamet fetcher, [57](57-source-estonia.md)), Belgium (DIV fetcher, [59](59-source-belgium.md)), Luxembourg, Norway, Poland (PZPM fallback), Greece (SEAA fallback) — written only if no row exists or its source is exactly `ACEA`, or `Regitra (provisional)`; on a Greek `SEAA` row ACEA only replaces HEV/PETROL/DIESEL (`scripts/acea_split.py`, [53](53-source-greece.md) §3) | 08:40 UTC, 16th → EOM |
| [`fetch-acea-cv.yml`](../../.github/workflows/fetch-acea-cv.yml) | ACEA's quarterly-cumulative Commercial Vehicle PDF press releases (`scripts/fetch_acea_cv.py`) | `Vans` + `HDV` + `Buses` for a maintainer-curated roster (not the same list as fetch-acea.yml — adds Germany/France/Sweden, which have no national commercial-vehicle source despite having one for passenger cars; excludes Austria/Belgium/Czechia/Denmark/Estonia/Finland/Latvia/Luxembourg/Netherlands/Spain/Switzerland, which do; Poland stays in as a conditional case). Skips any file whose existing source isn't `ACEA`, so Poland's national HDV/Vans/Buses CSVs are left untouched. Reconstructs genuine Q1/Q2/Q3/Q4 rows from ACEA's cumulative Q1/H1/Q1-Q3/FY checkpoints, falling back to a yearly row only with no quarterly baseline yet — see [38-source-acea-cv.md](38-source-acea-cv.md) § 1a for the roster reasoning | 10:15 UTC, four windows (Jan/Apr/Jul-Aug/Oct) — see 08-deploy-ops.md § 8.11 |
| [`fetch-albania.yml`](../../.github/workflows/fetch-albania.yml) | DPSHTRR Open Data via its public Looker Studio report (headless Chromium) | `Whole` + `HDV` + `Buses` + `2-Wheelers` — first registrations, new **and** imported used | 07:00 UTC, 10th → 28th |
| [`fetch-argentina.yml`](../../.github/workflows/fetch-argentina.yml) | DNRPA "Inscripciones iniciales" open microdata (`datos.jus.gob.ar` CKAN) — record-level registry; powertrain classified from the model designation by the hand-edited rule table `classification/argentina_rules.csv`, which also yields the generated mapping `classification/argentina_models.csv` and top-models file `classification/argentina_top.json` rendered on the source page ([39](39-source-argentina.md)) | `Whole` (≈M1) + `Private` + `Industry` (rendered) + `Pickups` (**data only**, never rendered) | 15:15 UTC, 8th → 25th |
| [`fetch-austria.yml`](../../.github/workflows/fetch-austria.yml) | Statistik Austria DE2/DE3 `.ods` (+ `market/austria_top.json` from DE2 Tabelle 7/14) (via the Cloudflare Worker relay — the source blocks datacenter IPs) | `Whole` + `HDV` + `Vans` | 09:25 UTC, 8th → 22nd |
| [`fetch-brazil.yml`](../../.github/workflows/fetch-brazil.yml) | ANFAVEA Central de Dados (admin-ajax query) | `Whole` (cars + light commercials) | 08:50 UTC, 10th |
| [`fetch-canada.yml`](../../.github/workflows/fetch-canada.yml) | StatCan WDS cube 20-10-0025 | `Whole` (EU M1) + `Pickups` + `Vans` | 06:40 UTC, 8th → 20th of Mar/Jun/Sep/Dec |
| [`fetch-chile.yml`](../../.github/workflows/fetch-chile.yml) | ANAC (Mercado Automotor + Cero y Bajas Emisiones PDFs) | `Whole` | 08:20 UTC, 14th → EOM |
| [`fetch-china.yml`](../../.github/workflows/fetch-china.yml) | CPCA monthly market analysis (article + OCR of the NEV slide) | `Whole` (retail) + `Wholesale` to a separate CSV | 11:00 UTC, 1st → 20th |
| [`fetch-colombia.yml`](../../.github/workflows/fetch-colombia.yml) | ANDI/FENALCO Boletín PDF (datos RUNT) | `Whole` — single combined Hybrid bucket | 07:30 UTC, 5th → 25th |
| [`fetch-czechia.yml`](../../.github/workflows/fetch-czechia.yml) | Ministry of Transport open-data extract of the RSV vehicle register (`download.dataovozidlech.cz/vypiszregistru/vypisvozidel`, one CSV row per vehicle ever registered, ~19 M rows / ~7.5 GB gzip, regenerated on the 1st) — a header-only probe first; one streamed pass a month, nothing stored; also writes `market/czechia_top.json` + `czechia_used_top.json` ([51](51-source-czechia.md)) | `Whole` (new M1/M1G: BEV/PHEV/OTHERS/TOTAL from the register, HEV/PETROL/DIESEL estimated; replaced by ACEA's always-list write when it publishes) + `Used` + `Vans` + `HDV` + `Buses` (monthly from 2016-01) | 05:25 & 13:25 UTC, 1st → 8th; 09:25 UTC, 9th → 20th |
| [`fetch-lithuania.yml`](../../.github/workflows/fetch-lithuania.yml) | Regitra's register statistics (`regitra.lt/paslaugos/duomenu-teikimas/statistika/` — table 5, first registrations of M1 by new/used status × fuel field, one XLSX per year; cross-checked against Regitra's monthly totals, must match exactly) + the open register snapshot (`regitra.lt/imone/atviri-duomenys/`, ~2.5 M rows, about quarterly) for the PHEV/HEV split and `market/lithuania_top.json` + `lithuania_used_top.json` ([55](55-source-lithuania.md)) | `Whole` (new M1/M1G from 2024-01; PHEV/HEV split from ACEA's counted split, else the snapshot, else provisional `Regitra (provisional)`) + `Used` (used imports, from 2024-01) | 06:35 UTC, daily |
| [`fetch-belgium.yml`](../../.github/workflows/fetch-belgium.yml) | FPS Mobility (DIV) monthly registration CSVs (`datafiles.mobilit.belgium.be/OPENDATA/DGTRSR/MonthlyRegistrations/` — `YYYYMM_Immatriculations-Inschrijvingen.csv` per month from 2025-01 + a 2013–2024 history file; open data, CC0; no index, months found by probing the name forward) ([59](59-source-belgium.md)) | `Whole` (new cars) + `Private` / `Industry` (keeper not VAT-registered / VAT-registered) + `Vans` (light goods vehicles) + `HDV` (lorries + tractor units) + `Buses`, all monthly from 2013-01; PHEV and HEV counted (HEV = full + mild hybrids); the former ACEA rows in `data/Belgium_legacy.csv` | 17:10 UTC, 2nd → 20th |
| [`fetch-estonia.yml`](../../.github/workflows/fetch-estonia.yml) | Transpordiamet's monthly «Infoleht» workbook (`transpordiamet.ee/soidukitega-tehtud-toimingute-statistika` — XLS/XLSX, one per month, never restated): sheet «Uued sõidukid» (every new vehicle with EU category, engine type, EU hybrid type OVC/NOVC-HEV, owner type, make, model), «Kytus_esm» (first registrations by category × engine type) and the headline table, cross-checked every run ([57](57-source-estonia.md)) + `market/estonia_top.json` / `estonia_months.json` | `Whole` (new M1+M1G, from 2021-01; ACEA before) + `Private` + `Industry` (owner type) + `Used` (first registrations − new; hybrids combined in HEV) + `Vans` (N1) + `HDV` (N2+N3) + `Buses` (M2+M3), all monthly from 2021-01; the former quarterly ACEA CV rows in `data/Estonia_legacy.csv` | 07:05 & 13:05 UTC, 1st → 15th |
| [`fetch-latvia.yml`](../../.github/workflows/fetch-latvia.yml) | CSDD's first-registration workbooks (`csdd.lv/transportlidzekli/transportlidzeklu-ikmenesa-dati` — XLSX, full history, replaced monthly): the headline table, the passenger-car records (make, model, fuel, new/used status, keeper type) and the lorry/bus records (+ EU category), cross-checked against the headline table ([58](58-source-latvia.md)); fetched via the relay on Google Cloud Run in europe-north1 (csdd.lv answers only European IPs) + `market/latvia_top.json` / `latvia_used_top.json` | `Whole` (new cars) + `Private` / `Industry` (keeper FP / JP) + `Used` (status Lietots / 180 dienas) + `Vans` (N1) + `HDV` (N2+N3) + `Buses` (M2+M3), all monthly from 2015-01; BEV and PHEV counted, HEV not reported; the former ACEA CV rows in `data/Latvia_legacy.csv` | 06:20 & 12:20 UTC, 8th → 25th |
| [`fetch-denmark.yml`](../../.github/workflows/fetch-denmark.yml) | Statbank BIL53 (`api.statbank.dk`); Whole's HEV split (`scripts/denmark_hev.py`, ACEA's shares via fetch-acea.yml, forward-only and gated — see 11-source-denmark.md §3) | `Whole` + `Private` + `Industry` + `HDV` + `Vans` | 05:15 and 07:20 UTC, 1st → 15th |
| [`fetch-finland.yml`](../../.github/workflows/fetch-finland.yml) | StatFin 121d (`pxdata.stat.fi` PxWeb); Traficom's make / model-series tables (`trafi2.stat.fi`) also write `market/finland_top.json` | `Whole` + `Private` + `Industry` + `HDV` + `Vans` + `Buses` | 04:40 UTC, 1st → 15th |
| [`fetch-france.yml`](../../.github/workflows/fetch-france.yml) | SDES «Immatriculations mensuelles de voitures neuves par motorisation» workbook (série VP neuves par énergie; the média id rotates, so the link is resolved from the SDES landing page each run — `url` input overrides) ([36](36-source-france.md)) | `Whole` (EU M1, full énergie split incl. a real HEV column, from 2011) — Vans/HDV/Buses come from ACEA CV | 07:40 UTC, 18th → EOM |
| [`fetch-indonesia.yml`](../../.github/workflows/fetch-indonesia.yml) | GAIKINDO wholesales PDF (ProjectSend portal, client login) | `Whole` (auto-render) + `Pickups` + `HDV` + `Buses` (fetch-only) | 09:35 UTC, 10th → EOM |
| [`fetch-ireland.yml`](../../.github/workflows/fetch-ireland.yml) | SIMI motorstats (`stats.simi.ie`, Inertia SPA) (+ `market/ireland_top.json`, `ireland_months.json`, `ireland_snapshots.json`: make snapshots per engine type) | `Whole` + `Vans` + `HDV` + `Buses` | 04:00 & 13:00 UTC, 1st → 5th; 04:00 UTC to the 12th |
| [`fetch-israel.yml`](../../.github/workflows/fetch-israel.yml) | Ministry of Transport open vehicle registry on `data.gov.il` (CKAN datastore; a daily-updated snapshot of currently registered vehicles) — HEV/PHEV recovered by joining the model catalogue ([34](34-source-israel.md)) (+ `market/israel_top.json`, manufacturer translated from Hebrew, no render trigger) | `Whole` (private cars) + `Vans` (light commercials ≤ 3.5 t); re-counts the last 3 months each real run | 08:00 UTC, 10th → 20th |
| [`fetch-italy.yml`](../../.github/workflows/fetch-italy.yml) | UNRAE «struttura del mercato» PDF; LCV from the separate autocarri struttura PDF | `Whole` + `Rental` + `NonRental` + `Vans` | 06:00/10:00/14:00/18:00 UTC, 1st → 3rd (passenger); 10:00/14:00/18:00 UTC, 8th → 16th (vans) |
| [`fetch-japan.yml`](../../.github/workflows/fetch-japan.yml) | JADA monthly registrations file (XLSX preferred, PDF fallback); its maker rows also write `market/japan_top.json` (+ month store `japan_months.json`) | `Whole` — 登録車 only, kei cars excluded | 08:00 UTC, 1st → 15th |
| [`fetch-luxembourg.yml`](../../.github/workflows/fetch-luxembourg.yml) | STATEC SDMX 2.1, dataflow DF_D6122 (`lustat.statec.lu`) | `Whole` + `Vans` + `HDV` | 06:45 UTC, 1st → 15th |
| [`fetch-malaysia.yml`](../../.github/workflows/fetch-malaysia.yml) | data.gov.my cars dataset (Parquet) — record-level; also writes the top brands/models summary `market/malaysia_top.json` ([3.16](03-data-objects.md#316-top-brands--models-market)), which alone never dispatches a render | `Whole` | 07:00 UTC, 15th → EOM |
| [`fetch-nepal.yml`](../../.github/workflows/fetch-nepal.yml) | Department of Customs FTS XLSX (`customs.gov.np`) — HS 8703 **imports**, not registrations | `Whole` + `3-Wheelers` | 07:50 UTC, daily |
| [`fetch-ecuador.yml`](../../.github/workflows/fetch-ecuador.yml) | SRI open data «Vehículos Nuevos» (`descargas.sri.gob.ec` — one CSV per calendar year, one row per processing of an invoiced new vehicle; the current year regenerated early each month) — each vehicle counted once, at its first processing (two-year lookback); powertrain from the end of SRI's catalogue description (EV / HYBRID / DIESEL; e-POWER → hybrid), else the invoice fuel code; hybrids split into PHEV / EREV / HEV by the hand-edited `classification/ecuador_rules.csv`; every run cross-checked against AEADE's monthly bulletin (same register); also writes `market/ecuador_top.json` ([48](48-source-ecuador.md)) | `Whole` (AUTOMOVIL + JEEP, M1) + `Vans` (CAMIONETA, ≈ N1) — one set of files, both variants | 14:05 & 23:05 UTC, 1st → 14th |
| [`fetch-georgia.yml`](../../.github/workflows/fetch-georgia.yml) | Geostat «Automobile» portal — the public JSON API behind it (`autoapi.geostat.ge`, no key, the portal's Origin/Referer): the period picker (`mobile-text/ratings`), the quarter's fuel split (`mobile/fuels`, `table=true` = registered during the period) and the treemap (`mobile/treemap`) → `market/georgia_top.json` (last four quarters, every powertrain, class `ALL`); checks: Geostat's year figure (`quarter=99`) = sum of the quarters, new quarter ≥ 50 % of a year earlier; appends new quarters only (hand-entered history 2017-Q1 → 2026-Q2, reproduced exactly; one transcription slip, 2023-Q3, corrected) ([52](52-source-georgia.md)) | `Whole` — initial registrations, every vehicle category, new and imported used; combined Hybrid bucket; quarterly (middle-month rows) | 06:55 UTC, 10th → EOM of Jan/Feb, Apr/May, Jul/Aug, Oct/Nov |
| [`fetch-south-africa.yml`](../../.github/workflows/fetch-south-africa.yml) | naamsa «Quarterly Review of Business Conditions» PDFs, listed through naamsa.net's public WordPress media API and read with `pdftotext -layout`: the NEV drivetrain table (Electric / Plug-in hybrid / Traditional hybrid / Total NEVs) and section 7's aggregate passenger + commercial sales; checks: column sums, the year's quarters vs the annual column (a PHEV↔HEV row swap that reconciles is undone — the Q4-2025 review's print error), newest total ≥ 75 % of a year earlier; newest review wins on restatements ([60](60-source-south-africa.md)) | `Whole` — the **whole new-vehicle market** (cars + LCV incl. bakkies/minibuses + MCV + HCV + XHCV + buses), **not M1**; ICE = TOTAL − NEVs; quarterly (middle-month rows), 2021/2022 yearly | 12:25 UTC, 10th → EOM of Feb, May, Aug, Nov |
| [`fetch-germany.yml`](../../.github/workflows/fetch-germany.yml) | KBA monthly press release (`…_merkmale.xlsx`, "Kraftstoffarten" block; release page derived from the newest one recorded in the CSV's `notes` — KBA retired its listing page in 2026; relay/proxy secrets for datacenter-IP blocks) | `Whole` (Neuzulassungen, M1) — Vans/HDV/Buses come from ACEA-CV | 06:00 UTC, 4th → 9th |
| [`fetch-greece.yml`](../../.github/workflows/fetch-greece.yml) | SEAA monthly registration statistics (`seaa.gr`, files found via the WordPress media API): `comp.xlsx` (TOTAL), `BEV.pdf`/`PHEV.pdf` (BEV/PHEV + brand/model), press release (fuel shares; preliminary counts since 2025-11); also writes `market/greece_top.json` ([53](53-source-greece.md)) | `Whole` (new M1 incl. taxis: TOTAL/BEV/PHEV exact, HEV/PETROL/DIESEL/OTHERS derived from the shares until ACEA's counted HEV/PETROL/DIESEL replace them — `scripts/acea_split.py`, source `SEAA / ACEA`; a press-release-only month is provisional) — from 2022-01, replacing ACEA, which keeps Greece on its conditional list | 11:55 UTC, 8th → EOM |
| [`fetch-romania.yml`](../../.github/workflows/fetch-romania.yml) | APIA's monthly press release (PDF, `apia.ro/comunicate-de-presa`): total and year-to-date tables for BEV, plug-in, full and mild hybrids; months are the differences between releases, kept in `data/raw/romania/apia.csv` ([68](68-source-romania.md)) | `Whole`: a provisional row (source `APIA`) until ACEA has the month, then only PHEV, taken out of ACEA's hybrids (source `ACEA / APIA`) | 12:40 UTC, 2nd → 22nd |
| [`fetch-hong-kong.yml`](../../.github/workflows/fetch-hong-kong.yml) | Transport Department «Particulars of first registered vehicles» (`data.gov.hk` CKAN — one CSV per month, one row per vehicle, with TD's own fuel field and first-registration status); plug-in hybrids classified from the model designation; every run cross-checked against TD table 4.1(e); also writes `market/hong_kong_top.json` ([41](41-source-hong-kong.md)) | `Whole` (M1, status A/B/C1) + `Used` (status C2) + `Vans` (LGV ≤ 3.5 t) — one set of files, every variant; no HEV column | 03:20 UTC, 10th → EOM |
| [`fetch-netherlands.yml`](../../.github/workflows/fetch-netherlands.yml) | RDW via Swing BI (`duurzamemobiliteit.databank.nl`, Deno Deploy relay) (+ `market/netherlands_top.json` / `netherlands_used_top.json` and their `_months.json` stores from the RDW open-data register, `opendata.rdw.nl`, direct) | `Whole` + `Used` + `HDV` | 06:30 UTC, daily |
| [`fetch-new-zealand.yml`](../../.github/workflows/fetch-new-zealand.yml) | NZTA Motor Vehicle Register (open data, ArcGIS feature service resolved from its Hub item; grouped count queries, no record download) — first registrations by NZTA class and import status; also writes `market/new_zealand_top.json` + `new_zealand_used_top.json` ([19](19-source-new-zealand.md)) | `Whole` (new MA/MB/MC, M1) + `Vans` (new NA, N1) + `HDV` (new NB/NC, N2+N3) + `Used` (used-import M1) — one query, every variant; the series as it was until 2026-10 (new + used light vehicles) is parked in `data/New Zealand_legacy.csv`, not written | 18:55 UTC, 3rd–20th; automated 2026-10 (the transport.govt.nz fetcher it replaces was switched off in 2026-06, Imperva) |
| [`fetch-norway.yml`](../../.github/workflows/fetch-norway.yml) | OFV's monthly new-car release (from the Statens vegvesen register) — the article is found through the RSS feed (sitemap fallback): the one whose "Fordeling per drivstoff" table is for the month and whose brand table is not the van release; checked exactly against OFV's open `api/statistikk/export.json` (CC BY 4.0), which is also the derived fallback after the 10th. Also writes `market/norway_top.json` (+ `norway_months.json`) from OFV's top-30 brand and model tables. ACEA keeps Norway on its conditional list as the fallback writer. See [54-source-norway.md](54-source-norway.md) | `Whole` | 07:10 & 15:10 UTC, 1st → 12th |
| [`fetch-paraguay.yml`](../../.github/workflows/fetch-paraguay.yml) | DNIT customs open data (`datosabiertos.aduana.gov.py` — one item-level CSV per month, every import declaration item, ≈ 300 MB, fetched as parallel byte ranges) — NCM 87.03 cars imported for consumption, **imports, not registrations** (Paraguay builds no cars); powertrain from the HS 2017 tariff subheading, new vs used from the declaration's `USO`; also writes `market/paraguay_top.json` + month store ([47](47-source-paraguay.md)) | `Whole` (new, rendered) + `Used` (data only, not rendered) — one file per month, both variants | 16:55 & 22:55 UTC, 1st → 7th |
| [`fetch-peru.yml`](../../.github/workflows/fetch-peru.yml) | AAP «BI-AAP» public Power BI report — SUNARP first registrations by brand × model × class × body × powertrain, read through the report's anonymous query API (key and cluster discovered from the embedding page); a month is written only when it is before the reload month, classified and confirmed by AAP's printed monthly report; every real run re-reads the whole history (AAP re-classifies old months) and self-checks each month against an aggregate query; also writes `market/peru_top.json` ([45](45-source-peru.md)) | `Whole` (M1) + `Vans` (N1) — one query per month, both variants | 15:45 UTC, daily |
| [`fetch-poland.yml`](../../.github/workflows/fetch-poland.yml) | PZPM eRegistrations XLSX (from the CEP register) | `Whole` + `Vans` + `HDV` + `Buses` | 09:30 & 13:30 UTC, 6th → 10th |
| [`fetch-portugal.yml`](../../.github/workflows/fetch-portugal.yml) | ACAP via motordata.pt (`chartdata_novo.php`; its brand tables also write `market/portugal_top.json` / `portugal_months.json`, brands only, no render trigger) | `Whole` (auto-render) + `Vans` + `HDV` + `Buses` (fetch-only, thin history) | 17:30 & 20:30 UTC, 1st → 5th |
| [`fetch-singapore.yml`](../../.github/workflows/fetch-singapore.yml) | LTA Monthly Vehicle Statistics, file M03 (PDF); its make rows also write `market/singapore_top.json` (+ `singapore_months.json`) | `Whole` | 08:00 UTC, 15th → EOM |
| [`fetch-south-korea.yml`](../../.github/workflows/fetch-south-korea.yml) | MOTIR «자동차산업 동향» monthly press release (`motir.go.kr` board, PDF parsed with pdfplumber) — current + revised previous month per release ([43](43-source-south-korea.md)) | `Whole` — domestic sales, all vehicle types, domestic makers + KAIDA imports; aggregate ICE | 03:35 & 09:35 UTC, 12th → 25th |
| [`fetch-spain.yml`](../../.github/workflows/fetch-spain.yml) | DGT matriculaciones microdata (fixed-width, monthly zip; daily zips as the provisional fallback) — also writes `market/spain_top.json` (top brands/models, Whole, trailing 12 months; [3.16](03-data-objects.md#316-top-brands--models-market)) once per new month | `Whole` + `Rental` + `NonRental` + `Used` + `Vans` + `HDV` + `Buses` + `2-Wheelers` — one download, every variant; until the monthly file is out (15th) a provisional month summed from DGT's daily files (source `DGT (daily)`) | 07:15 UTC, 1st → 16th (+14:15, 1st → 3rd) |
| [`fetch-sweden.yml`](../../.github/workflows/fetch-sweden.yml) | SCB PxWeb `PersBilarDrivMedel` (`api.scb.se`) | `Whole` | 05:50 UTC, 1st → 15th |
| [`fetch-switzerland.yml`](../../.github/workflows/fetch-switzerland.yml) | ASTRA's IVZ register extracts (`opendata.astra.admin.ch/ivzod`, tab-separated, one row per vehicle: `NEUZU.txt` new registrations, `GEBR.txt` used imports) — a 16 KB range probe first; months attributed by the ACEA rule, cross-checked against ACEA by [`check-switzerland-acea.yml`](../../.github/workflows/check-switzerland-acea.yml); also writes `market/switzerland_top.json` ([46](46-source-switzerland.md)) | `Whole` (M1 Personenwagen) + `Vans` + `HDV` + `Buses` + `2-Wheelers` + `Used` — CH + FL, one pass per file | 09:20 & 15:20 UTC, 1st → 6th |
| [`fetch-taiwan.yml`](../../.github/workflows/fetch-taiwan.yml) | Highway Bureau (THB) register as republished in the MOTC statistics database (`statis.motc.gov.tw`, table Seq 104 new registrations by vehicle kind × fuel, read through the page's own `Display.json` endpoint; ROC-year periods) — THB's own statistics site blocks runners (Imperva), the ministry's copy does not; BEV / PHEV / EREV / HEV straight from THB's fuel categories, from 2021-01; every month cross-checked against THB's separately compiled brand table (Seq 118, must be identical); also writes `market/taiwan_top.json` (brands of new passenger cars, every powertrain — class `ALL`) ([49](49-source-taiwan.md)) | `Whole` (小客車, M1) + `Vans` (小貨車 ≈ N1) + `HDV` (大貨車) + `Buses` (大客車) — one query per vehicle kind | 01:45 & 09:45 UTC, 12th → 28th |
| [`fetch-thailand.yml`](../../.github/workflows/fetch-thailand.yml) | TAI / AIU member portal JSON API (`taiapi.thaiauto.or.th:3000`, cookie login) | `Whole` (Passenger Car + Pickup Truck) + `HDV` + `Buses` + `3-Wheelers` | 04:40 UTC, 20th → EOM and 1st → 10th |
| [`fetch-turkey.yml`](../../.github/workflows/fetch-turkey.yml) | TÜİK «Motorlu Kara Taşıtları» bulletin (id auto-discovered; fuel table OCR'd) | `Whole` — otomobil only, combined Hybrid bucket | 08:30 UTC, 15th → EOM |
| [`fetch-uk.yml`](../../.github/workflows/fetch-uk.yml) | SMMT's monthly new-car release (from DVLA data) — the news post is found through the site's WordPress REST API (`/wp-json/wp/v2/posts`, posts of the publication window, the one whose fuel table is for the month; the vehicle-data page `/vehicle-data/car-registrations/` is the fallback); HTML tables since the 2024-11 release, read by row label; checks: sums, printed shares / % change recomputed, YTD − CSV months, ×0.5–2 a year earlier; appends new months only (hand-entered history 2015-01 → 2026-09, same `source` `SMMT`); also writes `market/uk_top.json` (marque table + SMMT's top-10 models, every powertrain — class `ALL`, January-to-date headline) + `uk_months.json` ([50](50-source-uk.md)) | `Whole` (new cars, M1; MHEV inside PETROL / DIESEL) | 10:25 & 16:25 UTC, 1st → 15th |
| [`fetch-ukraine.yml`](../../.github/workflows/fetch-ukraine.yml) | MIA open vehicle register (`data.gov.ua` CKAN — one record per registration operation, with the register's own fuel field; yearly zips) — new vs used from the register's first-registration operation codes, combined Hybrid bucket; also writes `market/ukraine_top.json` ([40](40-source-ukraine.md)) | `Whole` (M1) + `Private` + `Industry` + `Used` (used imports) + `Vans` (N1 ≤ 3.5 t) | 08:40 & 20:40 UTC, 1st → 15th; 08:55 & 20:55 UTC, 16th → EOM |
| [`fetch-uruguay.yml`](../../.github/workflows/fetch-uruguay.yml) | ACAU «Compilado YYYY» xlsx; its per-model rows also write `market/uruguay_top.json` (+ `uruguay_months.json`) | `Whole` (AUTOS + SUV) + `Vans` + `HDV` + `Buses` | 08:10 UTC, 1st → 15th |
| [`fetch-usa.yml`](../../.github/workflows/fetch-usa.yml) | ANL «Total Sales for Website» PDF | `Whole` — trailing 3-month window, re-written each run to absorb ANL revisions | 10:30 UTC, 10th → EOM |
| [`fetch-vietnam.yml`](../../.github/workflows/fetch-vietnam.yml) | VAMA cover letter + Detail sheet (PDF, `vama.org.vn`, `pdftotext -layout` / pdfplumber), VinFast's monthly delivery release (vingroup.net — sec.gov refuses runners) and TC Group's Hyundai table (thanhcong.vn); every figure kept with its URL in `data/raw/vietnam/components.csv`, a month written only when all three are in; VinFast's previous month revised from the year to date; also writes `market/vietnam_top.json` (BEV / HEV / MHEV) and `vietnam_all_top.json` (class `ALL`) + month stores, and `market/vietnam_checks.json` (media / police comparison from `checks/vietnam_reference.csv`, [03](03-data-objects.md) §3.16b) ([64](64-source-vietnam.md)) | `Whole` — passenger-car **sales** ≈ M1 (VAMA PC incl. non-member imports + VinFast + Hyundai passenger); HEV / MHEV per model, non-member imports = OTHERS, no PHEV | 04:05 & 10:05 UTC, 8th → 28th (+ on push of `checks/vietnam_reference.csv`) |

Countries with a `data/<Country>.csv` but **no** scheduled fetcher are maintained by hand (legacy local R pipeline or public-submit PRs): **Australia** (no free source with counts by powertrain — [14](14-data-source-gaps.md)), plus **India** — `data/India.csv` is rebuilt by `scripts/build_india.py` from VAHAN Excel exports the maintainer pulls by hand into `data/raw/india/` (VAHAN resets foreign connections; `fetch-india.yml` is a dispatch-only reachability probe) (Germany has been automated since `fetch-germany.yml`; the UK since `fetch-uk.yml`, New Zealand since `fetch-new-zealand.yml` reads the NZTA register and Georgia since `fetch-georgia.yml`, all in 2026-10; see their rows.) ACEA's conditional-list countries (Luxembourg, Norway, Lithuania, Greece, Poland) have national sources and ACEA only fills gaps; Switzerland flipped to ASTRA in 2026-10 ([46](46-source-switzerland.md)).

For countries that were **investigated and deliberately not added** — and why (e.g. Mexico — structural undercount of BYD) — see [14-data-source-gaps.md](14-data-source-gaps.md). That's the reference for the "why isn't \<country\> on the map?" question. Colombia and Argentina were originally shelved there and are now ingested — Colombia via ANDI/FENALCO ([18-source-colombia.md](18-source-colombia.md)), Argentina via DNRPA's free record-level open data instead of the paid, ID-gated ACARA report ([39-source-argentina.md](39-source-argentina.md)).

Fleet-side fetchers write vehicle **stock**, not registrations, and are not in this table: `refresh-fleet-data.yml` (the annual Fleet-tab inputs) and `fetch-fleet-periodic.yml` (sub-annual stock in `fleet/fleet_stock_periodic.csv`); see [08 § 8.11](08-deploy-ops.md#811-cron-schedule-overview) and [37](37-fleet-data-harmonization.md).

Per-flow design notes, sequence diagrams, and validation tables live in [05-flows.md](05-flows.md) (Flows H–P). Cron schedules in one place: [08-deploy-ops.md § 8.11](08-deploy-ops.md#811-cron-schedule-overview).

---

## 2.8 GitHub Pages

### What it is

A built-in GitHub feature that serves `master:/index.html` (and any referenced static asset) at `https://leraffl.github.io/LeRaffl-Gallery/`. Configured in repo Settings → Pages, Source = **GitHub Actions**.

### How it is published

[`deploy-site.yml`](../../.github/workflows/deploy-site.yml) builds a folder with [`scripts/build_site.py`](../../scripts/build_site.py) and deploys it. Pages allows a site of at most 1 GB; `images/` alone was 1.87 GB in December 2026 and grows by 200–350 MB a month. So the site carries everything in the repo except the **archived** charts (428 MB at the switch):

| | On the site | From the repository (`raw.githubusercontent.com`) |
|---|---|---|
| Newest render of every chart (country + type) | ✓ | |
| Charts a page embeds (`sources/`, `articles/`) | ✓ | |
| The render before the newest, for 2 days after a new one | ✓ | |
| Every older chart | | ✓ |

**Every chart stays viewable in the Gallery.** The site's copy of `manifest.json` lists all of them; for an archived one `url` is the repository copy and `archived` is `true`. The `manifest.json` in the repo keeps its plain `images/…` paths. A direct link to an old chart on the site lands on `404.html`, which forwards to the same file in the repository. Only an old chart *embedded* on another website by its site address breaks. So never delete old files from `images/`: they are the archive.

The build fails when a listed chart is in neither place, or above 950 MB, and warns above 700 MB. `site-build.json` on the site names the deployed commit.

**Rollback:** set Source back to "Deploy from a branch" (`master`, `/`). The workflow then does nothing, and the branch is published as before.

### What it serves

The page references:
- `index.html` (entry)
- `manifest.json`
- `params.csv`, `weights.csv`
- `images/<period>/*.png`
- `posts/<slug>.txt`
- `bands/<slug>.json` (the Builder / Compare uncertainty band)
- `fleet/*.csv`, `fleet/fleet_meta.json`

### Caching

GitHub Pages serves with default `Cache-Control: max-age=600`. The page uses `cache: 'no-store'` on critical fetches (manifest, posts) so corrections appear fast.

---

## 2.9 Builder Snapshot Script (`scripts/snapshot_builder.py`)

### What it is

A small Python script that mirrors the in-page Builder logic and writes a snapshot of the aggregated BEV / ICE / PHEV curves to `builder_history/<date>.csv` plus a metadata entry into `builder_history/index.json`. One snapshot per run; the run is driven by `.github/workflows/snapshot-builder.yml` on a monthly cron.

### Inputs and outputs

```
INPUT:  params.csv, weights.csv
OUTPUT: builder_history/<YYYY-MM-DD>.csv   (14 groups × 351 year-steps)
        builder_history/index.json         (updated in place)
```

### Key invariants

- Mirrors `index.html`'s `bevShareIndex` / `iceShareIndex` / `getT0Years` / `baselineYearOf` / `calendarYearOrNaN`. The JS quirk that `Number('') === 0` is **not** something either side leans on: both guard every calendar-year field through `calendarYearOrNaN` / `calendar_year_or_nan()`, so an absent `baseline_year` column reads as NaN rather than "baseline year 0". **2026-06 calendar-year fix:** both `index.html` and this script feed the calendar year directly (`x = year`) instead of `year + 1`; see the `verschiebung` glossary entry and `inv_x_years` comment in `index.html`.
- `baseline_year_of()` returns NaN for a production row (no `baseline_year` column, empty `baseline_date`) and is **not** part of the finiteness gate in `compute_group_curve()` — `index.html` computes it and does not gate on it either. Gating on it would silently empty every snapshot.
- > ℹ️ **`builder_history/` spans two x-bases; snapshots dated 2026-06-25 through 2026-09-09 are one year off.** Resolved in
  > [#219](https://github.com/LeRaffl/LeRaffl-Gallery/issues/219); the seam is a
  > closed band, not an open bug, but read this before comparing snapshots across it.
  >
  > `get_t0_years()` used to read an absent `baseline_year` as `0` and return
  > `(t0 - 0) + 1`. Before the 2026-06 calendar-year fix that cancelled against
  > the `x = year + 1` the script also used, so `z = x - t0` came out right by
  > accident. The 2026-06 fix removed the first offset and left the second
  > exposed, putting those snapshots one year **late**; #219 removed the second.
  > Measurable in the committed files: the world 50%-crossing jumps +1.08 years
  > at 2026-06-25 against ~0.05 years of normal drift.
  >
  > **Those snapshots were rebuilt, not annotated**, so the series is on one
  > basis end to end and no correction is needed to compare any two entries.
  > #219 assumed the band could not be regenerated "without a historical
  > parameter store ([#220](https://github.com/LeRaffl/LeRaffl-Gallery/issues/220))";
  > that premise was wrong — `params.csv` and `weights.csv` are versioned, so
  > **git is that store**. See 2.13.
- Same v1=0 anchor recovery as `index.html::recoverV1FromAnchor()` (see *Reconstructed rows* under 2.1). A v1=0 row produces the same recovered Weibull on the page and in the snapshot — **this part of the mirror is genuinely still intact.** `applyV1Recovery()` passes the raw `r.t0` straight through on both sides and never calls `getT0Years()`, so the drift above cannot reach it. The recovery keeps R's own `verschiebung - 1` convention internally (`dt = year_model - (t0n - 1)`), which is why it is unaffected and must stay that way.
- Idempotent: running twice on the same `--date` overwrites the file; the workflow only commits on a content change. `update_index_json()` rewrites only `snapshots` and `updated`, leaving `basis_history` and any other top-level key intact.
- Regression tests: [`scripts/test_snapshot_builder.py`](../../scripts/test_snapshot_builder.py) (`python scripts/test_snapshot_builder.py` — no network, no dependencies, not wired into CI). They pin the #219 fix, the baseline branches that must still work, and `baseline_year_of()` staying out of the finiteness gate.
- No render trigger downstream — snapshots are pure read-only artefacts; the static page is not (yet) a consumer.

### Why a separate script instead of extending `R/render_country.R`?

The render pipeline produces per-country PNGs and updates `params.csv` / `weights.csv` — its output feeds the page. The snapshot is *downstream* of those files; it has no dependency on the R toolchain or on data ingestion. Keeping it as a small Python script (zero dependencies, matches the `scripts/fetch_*.py` pattern) means the snapshot workflow installs in ~5 s and doesn't have to re-mount the R action runner.

---

## 2.10 Snapshot-Builder Action (`.github/workflows/snapshot-builder.yml`)

### What it is

A GitHub Action that runs on the 25th of each month at 09:00 UTC (after the bulk of in-month country fetches has settled), doing two separate jobs in one run and committing both back to master:

1. `scripts/snapshot_builder.py` → `builder_history/<date>.csv`, freezing what the Builder tab shows **today**. Nothing renders it any more, but it is the only record of what was actually shown and cannot be reconstructed later.
2. `R/build_backtest.R` → `backtest/params|weights/<YYYY-MM>.csv`, extending the backtest by the months that have appeared since the last run (~95 fits, a couple of minutes), and backfilling any series that is in no month yet (a newly added country) into every existing month once. Then `build_backtest_series.py` and `build_builder_gif.py`, so the new month reaches the **Time-lapse panel** and its animation in the same commit.

The two are different quantities and must never be mixed in one series — see [2.13b](#213b-backtest-rbuild_backtestr).

Manual dispatch takes `date` (label a back-dated snapshot), `backtest_only` (skip step 1 — use it to backfill a newly added country right away without writing an off-schedule `builder_history/` file) and `refit` (`Country|Variant` keys whose fits are deleted and redone in every month — after a series was redefined under the same key, see 2.13b).

`timeout-minutes: 25` (raised from 10 when the backtest step was added): the snapshot itself finishes in seconds, and the budget is the fits plus R setup plus the GIF render. Still capped, so a hang fails fast and visibly instead of burning ~40 min then being cancelled — as happened on the 2026-07-25 scheduled run.

`fit.R`/`data.R` are base R plus `parallel`; the backtest step runs them with `docker run` in the R image ([63](63-r-render-image.md)).

### Triggers

- Monthly cron at 09:00 UTC on the 25th
- Manual dispatch with optional `--date YYYY-MM-DD` override (useful for testing or labelling a back-dated run)

### Why the 25th and not the 1st?

Most country fetchers (Brazil, Chile, Japan, ACEA) run during the first half of the month and finish writing their target month between the 10th and the 23rd. Snapshotting on the 25th means the recorded snapshot reflects the most complete picture available for the previous month before the next month's data starts arriving — the curve we store is the one a visitor would have seen on the page that day.

---

## 2.11 Legacy Local R Pipeline

### What it is

Per-country R scripts that used to live on the maintainer's Mac (`bev_share_<Country>_*.R`). Off-repo; not part of CI. They used to read a spreadsheet. That path is retired.

### Status

Retired as a data path. The CSVs in this repo are the record. The local R
scripts, if they still exist on the maintainer's Mac, are not a source.

---

## Country model cards (`scripts/model_card.py`)

Each `sources/<slug>.html` is the country's **model card**: what the numbers say first, where they come from second. `scripts/build_source_pages.py` builds the page; the card sections come from `scripts/model_card.py` and are derived at build time, never hand-maintained.

| Section | Read from | Left out when |
|---|---|---|
| Reference line ("Data through …, curve fitted …") | last Whole row of `data/<Country>.csv`, `model_date` in `params.csv` | no CSV |
| Key figures | the CSV; `params.csv` / `weights.csv` only when the CSV has no two full windows | a figure cannot be computed |
| Who gained, who lost | the CSV: last 12 months against the 12 before (4 quarters against 4 for a quarterly tail) | the tail has a gap, mixes cadences, or `BEV` / `TOTAL` has an empty cell |
| The latest periods | the last 13 Whole rows | fewer than two rows |
| The fitted curve | `params.csv`, `bands/<slug>.json`, `manifest.json` | no parameters and no charts |
| Using this card | front-matter | never |

Rules that keep the card honest:

- **A powertrain is its own row only where every period of both windows fills that column.** Everything else is one residual row (`TOTAL − named`), so the changes sum to zero and an empty cell is never read as 0 (invariant 4). EREV folds into PHEV, as in the three-curve chart.
- **Dates come from the fitted line and its CI only** ([44-uncertainty-bands.md](44-uncertainty-bands.md) §7). The milestone table is shown only when the row passes the reliability gate and is not a "no transition" row; the CI column only when `quality.usable` is true and the band was built for the same `data_per`.
- `fit_reliability()` / `has_no_transition()` mirror `fitReliability()` / `rowHasNoTransition()` in `assets/fit_core.js`, and `band_slug()` mirrors `slug_country()` / `bandSlug()`. Change them together.
- The page carries no build date, only the data month and the model date, so a rebuild without new data produces no diff.

### The country brief (`scripts/flyer.py` → `sources/flyer/<slug>.html`)

The source page is for checking a series; the brief is for a reader who wants to see at a glance where a country stands, and for passing on. One fixed A4 sheet per country (794 × 1123 px, scaled down on a narrow screen). *Save as PDF* opens the browser print dialog and prints the sheet 1:1, with the toolbar hidden; *Download PNG* saves the same white sheet as a 2× image (1588 × 2246, no nav, no desk, no shadow), always the paper page even if the visitor's system theme is dark. The PNG is drawn in the browser from the live page, not stored in the repo: committing ~70 A4 images would rewrite a large binary on every source-page rebuild. For a 200 dpi PNG plus PDF of one country, `export_post_kit.py` still renders in headless Chrome on demand. The brief is built in the same run from the same computed figures as the source page, so the two cannot disagree. `sources/flyer/index.html` lists all briefs, highest BEV share first; the source page and `sources/index.html` link to it. Each brief's top bar has *previous / next* links (and the ← / → keys) that step through that same order, wrapping around, with the position ("22 / 61"); region briefs form their own ring. The briefs are built first and the links filled in afterwards (`flyer.NAV_SLOT`, `flyer_nav()` in the generator), because the order needs every brief's share. The bar is hidden in print and left out of the PNG, so neither export changes; with a dark system theme only the desk around the sheet and the bar go dark (screen only), the sheet stays paper; the social cards get no navigation, being fixed 1080×1350 canvases for PNG export. `scripts/test_flyer_nav.py` pins it.

**Segment briefs** (`sources/flyer/<slug>-<variant>.html`, e.g. `thailand-buses.html`): the same A4 sheet for one vehicle-class variant of a country: `HDV`, `Buses`, `Vans`, `Pickups`, `2-Wheelers`, `3-Wheelers` (`scope_words.VARIANT_NOUNS`). Buyer or channel subsets (`Private`, `Used`, `Rental`, ...) are still cars and get none. A country gets one per such variant with a 12-month window (`segment_variants()`); `build_segment_page()` runs `flyer.build_flyer()` on the variant CSV, its own `params.csv` row and `bands/<slug>_<variant>.json`, and `scope_words.apply_variant()` turns the car wording into the vehicle ("About 1 in 18 new buses …"). The kicker reads *Segment brief · Buses*; the sources link and footer point at the country's page, the QR code at the segment brief itself. *How it compares* uses only the countries holding the same variant ("the 11 countries in the Gallery with bus figures"); region and reference markers are left out because they are car figures. The top bar links the country's car brief and its other segments instead of previous / next; segment briefs are not in the directory or the Sources table. For a post, `export_post_kit.py <slug> --variant Buses --out DIR` writes the 200 dpi PNG, the PDF and a kit.json with the share and rank figures the sheet prints. Car briefs are unchanged. `test_build_source_pages.py` and `test_scope_words.py` pin it.

On the sheet, top to bottom:

| Block | Says |
|---|---|
| Header | Country, "data through" month (the reference date) |
| Verdict (`verdict()`) | How many new cars in N are battery electric, which way the share moved in a year, and which powertrain moved most. Stated as a fact, never as a cause |
| Hero | The 12-month BEV share as the one large number, next to the mix over time with direct labels |
| Who gained, who lost · In numbers | At most six bars; four facts |
| Where the curve points | Curve, band and milestone years, or, for a fit that carries no dates, only the observed shares on a zoomed axis and one sentence why there is no projection |
| How it compares | Every country's 12-month BEV share (`params.csv`) on one line, this one marked, with its rank. Shares are comparable across countries, volumes are not |
| Footer | What BEV / plug-in hybrid / hybrid mean, source and scope, link to the source page, licence, and a QR code to the brief's own URL (current edition, and from there all countries) |

No pipeline detail belongs on it.

- The same gates as the source page apply: no dates from an unreliable fit, no interval from an unusable band. An unreliable fit is **not drawn at all** on the brief (the source page dashes it): a sheet that gets passed on must not show a curve nobody should quote.
- **The sheet must not overflow.** Everything that varies in length is bounded (at most six bars, a clipped scope line), and the layout leaves room for every country at build time. Fonts are system fonts and differ between machines, so the page also shrinks its content as a whole when it is taller than the sheet (`fitIn()` in the template). After a layout change, open a few long cases (India, Czechia, Slovenia) and check the footer.
- In the mix, plug-ins and hybrids are their own band only where the 12-month window fills that column; before that they are inside the combustion band.
- The QR code is drawn by `segno` (pinned in `build-source-pages.yml`, the only dependency besides `pyyaml`) as one SVG path, error level L so the modules stay large. It spans all three footer rows (122 px before `fitIn()` shrinks the sheet): at the earlier 68 px it could not be scanned off a monitor (#580).

#### Region briefs (`scripts/region_card.py`)

The region briefs (EU, World and the Builder groups) use the same sheet. The headline is a weighted average of the members' 12-month BEV shares (`weights.csv`), not a pool of raw units. A member counts only with a genuinely full 12-month window: monthly, no gap, BEV and TOTAL filled every month (an empty cell is unknown, never 0). All members are measured to one common end month T: the latest month at which the members that can form such a window ending at T carry at least 80 % of the group's known weight (if no month reaches 80 %, the month with the highest coverage). So a member may contribute a window that is not its own latest month, and a member that is a month behind drops out of the figure rather than pulling T back. **The EU brief is the exception:** it quotes ACEA's own EU27 total month by month from October 2024 (`reference/acea_eu_monthly.csv`, #485), with the plain sum of the 27 members' national rows before that, so its headline matches ACEA's release and does not depend on every member series being current. Checked for #455: the 16-of-27 EU coverage seen on 17 Nov 2026 (before #485) was timing, not broken series. ACEA's October release reached the CSVs on 23 Nov and Ireland's fetcher was repaired on 28 Nov (#502). On 28 Nov 2026 all 27 members have monthly rows through 2026-10; the one hole in the last 12 months is Malta 2026-07 (ACEA published no July release and, unlike the other ACEA countries, Malta has no derived July row).

#### In the Gallery (`#galCountryHub`, `sources/briefs.json`)

The briefs and source pages are also put where people look, the Charts tab, so nobody has to go card → *ⓘ Source* → source page → *Country brief* to find them:

- **No country picked:** one slim strip above the charts points to all briefs (`sources/flyer/`) and all data sources (`sources/`).
- **One country picked** (a variant such as *Austria (Vans)* counts as its base country): a panel above its charts with live previews of the brief and the social card (the generated pages themselves in scaled, non-interactive iframes, so the preview is always what opens), the brief's verdict line, the 12-month BEV share and its change, the "data through" month, the data source, and one-click links to the brief (PDF), the social card, the source page and the raw CSV.
- **Every chart card** has a quiet *Brief* action next to *ⓘ Source*.

The panel reads `sources/briefs.json`, written by `build_source_pages.py` (`briefs_map()`) from the same `flyer_summary()` figures as the brief directory, keyed by country like `sources.json`. If it is missing, the panel still links the brief, card and source page, just without the numbers. `scripts/test_country_hub.py` pins both halves.

#### Observed share catalog (`scripts/build_shares.py`)

`build_shares.py` writes `sources/shares.json` for the Rankings Shares tab
and, from the same windows, `data/derived/shares.json` / `.csv` / `.md` for
preparing posts. The catalog is observed trailing-12-month BEV shares
by country and vehicle class (`schema_version` 2, one row per
country+variant); modelled values stay in the tab, as an extrapolation
of the fitted curve, not a forecast. Schema: `03-data-objects.md` §3.18.

#### The post kit (`scripts/snippet_card.py`, `scripts/export_post_kit.py`)

A thread about a country needs more than the card and the sheet: it needs the sections of the sheet as images of their own. The post kit lays out one section per image, 1080 px wide, with the flag, the country, the data month and a QR code on top and the source, scope note, address and licence below. Nothing is cropped from a finished page. `snippet_card.py` takes the same builder functions the brief calls (`hero_number()`, `bars_section()`, `facts_section()`, `two_block()`, `compare_strips()`) and sets the result larger, so a changed brief changes its snippets and every figure is the brief's figure.

| Role | Shows | Offered when |
|---|---|---|
| `mix` | Verdict, the 12-month BEV share, the mix over time | A full 12-month window exists |
| `shift` | Who gained, who lost; in numbers | The same window |
| `brands` | Top brands | `market/<slug>_top.json` passes the brief's gates |
| `share` | Box plot: 12-month BEV share against all countries | At least 10 countries rank |
| `year50`, `year80` | Box plot: year the fitted curve reaches 50 % / 80 % | The brief draws a fit with dates, and at least 10 countries do |

A role the data cannot support is absent, never half drawn: a country without a full 12-month window gets no snippet that needs one, a country without a dated fit gets no year strip. The fitted curve itself is not a role yet; it joins when the Gallery has a version of it that stands alone.

**Oil trade card** (`scripts/oil_card.py`, [#548](https://github.com/LeRaffl/LeRaffl-Gallery/issues/548)): `sources/flyer/oil_trade_social.html`, one card that compares the net oil exporters with the net oil importers. Observed 12-month shares only, no fitted curve. Both groups are also drawn without their largest market (USA, China). The lines go back up to 60 months and use only members with data for all of it; they get shorter if that would drop more than 2 % of a group's weight. The Compare tab links to it. `scripts/test_oil_card.py` pins it.

`export_post_kit.py <slug> --out DIR` builds the pages from the repo data (not from the committed `sources/` files), draws each in headless Chrome and writes `<slug>_<role>.png`, `<slug>_social.png`, `<slug>_brief_a4.png` (and the PDF) plus `<slug>_kit.json`: the data month, the source and the rank figures behind the box plots, so the text of a post can quote what the images print. It needs Chrome, and `pdftoppm` or macOS `sips` for the A4 PNG. Like the social cards it is run on demand and writes nothing into the repo: the images belong to the post that uses them, and the data behind them is in git history. A region has no kit yet.

Tests: `scripts/test_snippet_card.py` (HTML only; runs on pull requests in `build-source-pages.yml`).

## 2.12 Theme Extractor (`scripts/build_theme.py`)

### What it is

A small, dependency-free Python script that lifts the design tokens out of `index.html` and writes them to `assets/theme.css`, the stylesheet the **generated standalone pages** link.

### Inputs and outputs

```
INPUT:  index.html            (the :root block carrying --bg, the :root[data-theme="dark"] block,
                               + the Google Fonts <link>)
OUTPUT: assets/theme.css      (generated — never hand-edit)
```

### Why it exists

The 2026-09 redesign ([#218](https://github.com/LeRaffl/LeRaffl-Gallery/issues/218)) moved `index.html` to a light editorial theme. `sources/*.html` and `schedule*.html` did not follow — they carried a dark palette and a third, older one respectively. Since **"Data sources" is linked straight from the Tools nav**, a visitor went from the new design to the old one in a single click ([#221](https://github.com/LeRaffl/LeRaffl-Gallery/issues/221)).

Hand-porting the palette into each generator would have left three copies to drift. Instead `index.html` **stays the single source of truth** and the other two surfaces link a stylesheet derived from it.

### Key invariants

- **`index.html` is the only place a colour or font is defined.** Change its `:root` block, re-run the script. Never edit `assets/theme.css`.
- **A shared *file*, not a shared module, is the only option.** The two generators were in different languages — `scripts/build_source_pages.py` (Python) and `R/render_schedule.R` (R) — so a Python constant could not reach the R side. The R-built schedule pages were retired in December 2026 (their content is in the Sources tab); the file stays the mechanism for `sources/`.
- **Extraction is strict and fails loudly.** The `:root` block is located by the `--bg:` token (there is an earlier, unrelated `:root` in `index.html`) and brace-matched, not lazy-regexed. If the block or the font `<link>` cannot be found, the script exits non-zero rather than emitting a stylesheet that quietly lost half the palette.
- **`--check` proves the committed stylesheet matches `index.html`** without writing, so `build-source-pages.yml` fails a PR that changes the palette without regenerating.
- **Legacy aliases are deliberate and minimal.** `sources/*.html` was written against an older vocabulary (`--panel`, `--border`, `--chip-bg`, `--ok-tx`); theme.css maps exactly those four onto canonical tokens so the port did not have to rewrite ~80 unrelated rules. Aliases nothing uses are not carried on spec. New rules should use the canonical names.
- The generated pages **link** the stylesheet rather than inlining it, so a palette change reaches them without a re-render.

### Dark mode

- **One set of tokens, two sets of values.** The light palette block is scoped `:root,[data-theme="light"]`; the dark values live once, in a second block `:root[data-theme="dark"]{…}` right after it. Nothing else in the stylesheet knows which mode is on — every rule reads tokens. Colours that cannot read a token (the data-URI dropdown arrow) are themselves tokens (`--select-arrow`). White text on a filled accent is `--on-accent`, because the dark accent is light.
- **Switching (gallery).** A small inline script at the top of `<head>` sets `data-theme` on `<html>` before first paint: the stored choice (`localStorage` key `bev-theme`, `light`/`dark`) or else `prefers-color-scheme`, following live OS changes. The header button cycles Auto → Light → Dark.
- **Switching (generated pages).** `sources/*.html` have no script. The extractor therefore emits the dark block twice: as-is, and wrapped in `@media (prefers-color-scheme: dark)` on `:root:not([data-theme="light"])`. Those pages follow the OS setting, not the gallery's toggle.
- **Charts stay light — deliberately.** They are quoted, printed and downloaded; a figure must not depend on the viewer's theme. Chart hosts carry `data-theme="light"`, which re-applies the light palette inside them, and `tok()` reads tokens from a hidden `data-theme="light"` probe, so every Plotly/SVG/canvas chart and every PNG/SVG export draws in the light palette in both modes. The R-rendered gallery PNGs are on white anyway. Changing this is a design decision, not a fix: it would need `tok()` to follow the page *and* its cache to be cleared and every visible chart redrawn on toggle.
- **Light mode is unchanged.** The dark-mode rules are all gated on `data-theme="dark"`, so the light page renders as it did before.

### Why not just give `index.html` the same `<link>`?

It would make the single-file page depend on a second file and add a render-blocking request to the first paint — the one surface where that matters. `index.html` keeps its tokens inline and *exports* them; the secondary pages import. See § 2.1 *Why a single file with no build?*.
## 2.13 Builder-History Rebuilder (`scripts/rebuild_builder_history.py`)

### What it is

A script that regenerates **any** past `builder_history/` snapshot from the `params.csv` / `weights.csv` that git holds for that date, by resolving the newest commit touching each file at or before the target date and re-running `snapshot_builder.py` over the recovered blobs.

### Why it exists

[#219](https://github.com/LeRaffl/LeRaffl-Gallery/issues/219) offered two ways to handle the one-year basis error and ruled out the better one:

> *"Cannot be regenerated without a historical parameter store, so this is blocked on #220."*

**That premise was wrong. `params.csv` and `weights.csv` are versioned — git is the historical parameter store.** The snapshots were therefore repaired rather than merely labelled, and #220 is no longer a prerequisite for a correct history (it remains useful for other reasons, but not for this).

### Evidence it reconstructs rather than approximates

| check | result |
|---|---|
| Rebuild `2026-09-09` from that date's commit vs the committed file | identical to **0.0000 pp** once the known one-year shift is applied |
| Rebuild the four May snapshots (already on the correct basis) | reproduced to within **0.008 years** — residual is params moving inside the snapshot day |
| Rebuild the six offset snapshots | each moved by exactly **−1.000 years** |
| Largest step between consecutive snapshots after the rebuild | **0.442 years**, i.e. ordinary drift — the +1.08-year seam is gone |

### Key invariants

- **The date list is explicit** (`SNAPSHOT_DATES`), not a resampling of git. The ten dates that were really taken are preserved — a snapshot records that a run happened, and renaming that is worse than correcting it — plus a monthly backfill on the 25th, the snapshot-builder cron day.
- **`weights.csv` first exists 2025-12-22**, which is the hard floor for a *weighted* aggregate. Earlier params-only dates are skipped rather than aggregated unweighted, because an unweighted curve is a different quantity wearing the same name.
- `params.csv` and `weights.csv` are resolved **independently**; they usually move in one commit but not always (2025-12-25, 2026-05-31 and 2026-08-25 each draw them from different commits).
- Re-running is safe and idempotent: the output depends only on git history and the current `snapshot_builder.py`.

### Consequence for the series

The history now spans **2025-12-25 → 2026-09-09** (15 snapshots) instead of starting 2026-05-20, because the inputs existed in git long before anyone took the first snapshot. The world-aggregate 50 %-crossing estimate visibly drifts 2030.9 → 2032.0 → 2031.7 across that span, which is the "what did I estimate back then?" question [#220](https://github.com/LeRaffl/LeRaffl-Gallery/issues/220) asks — now answerable for dates before the feature existed.

### The cohort set (`--cohort`)

`rebuild_builder_history.py --cohort` writes a **second** series into `builder_history/cohort/`, where every frame is restricted to the countries present on *all* snapshot dates (currently **44**).

This exists because the `world` group grows from 44 to 52 countries across the series, so a naive time-lapse animates the gallery being built as much as the market moving. Measured on the 50 %-crossing:

| | span across the 15 frames |
|---|---|
| all countries as of each date | 2030.87 → 2032.01 — **1.13 years** |
| fixed 44-country cohort | 2030.87 → 2031.50 — **0.63 years** |

So roughly **half** of the apparent drift is composition, not the model changing its mind. Both sets are kept; the difference between them is the finding.

Countries are matched on **identity, not spelling**: `params.csv` carried `New Zealand` until 2026-01, `NewZealand` through 2026-03, then `New Zealand` again. A cohort built on raw strings silently drops it and reports 43.

### Spotlight countries

`snapshot_builder.py::SPOTLIGHT_COUNTRIES` adds a handful of single-country series — currently Germany, China, Norway, USA, Japan, France — written under a `country_<slug>` key.

They are **not** added to `BUILDER_GROUPS`, which mirrors `index.html`; a country is not a group there. The separate key space keeps the mirror intact and cannot collide with a group name, and the slug is safe as a filename and a URL.

A country belongs on the list only if it is worth a single-case discussion **and** appears in every snapshot — otherwise its time-lapse has holes. Check `builder_history/cohort/index.json` before adding one.

## 2.13b Backtest (`R/build_backtest.R`)

### Responsibility

Answers **"what would this model have said at date X, given the data available at date X"** by re-fitting every country series from `data/<Country>.csv` truncated to that month.

```
INPUT:  data/<Country>[_<Variant>].csv   (truncated to <= <month>)
OUTPUT: backtest/params/<YYYY-MM>.csv    (same schema as params.csv)
        backtest/weights/<YYYY-MM>.csv   (same schema as weights.csv)
```

### Why it exists alongside `builder_history/`

They answer different questions and **must never share a series**:

| | `builder_history/` ([2.13](#213-builder-history-rebuilder-scriptsrebuild_builder_historypy)) | `backtest/` |
|---|---|---|
| question | what the gallery *actually estimated* on date X | what *this* model would say given data to date X |
| recovered from | git (`params.csv` at that commit) | today's CSVs, truncated |
| earliest date | **2025-09** — the repo does not exist before it | fits run from **2015-01**; the animation starts **2017-01** (see below) |
| carries | the coverage and the bugs we had that day | today's code throughout |

The hard 2025-09 wall is why the Time-lapse shows the backtest: a dozen frames is not a time-lapse. `builder_history/` keeps being written anyway, because it is the only record of what was actually shown and it cannot be reconstructed later.

### The limitation every consumer must state

This truncates **today's** CSVs, which hold **revised** figures. The numbers as first published are not recoverable (they exist in git only from 2025-09 — the same wall). So the model is handed a corrected past, which flatters it: a real forecaster would have had the first-release numbers. It is an **upper bound** on how well the model would have done, not a clean out-of-sample test.

Both consumers say so: the panel prints `doc.caveat` under the chart, and every GIF frame carries `re-fitted on revised data, not clean out-of-sample` in its footer.

### Cost, and why the cron can afford it

A fit is ~1.8 s and does **not** get cheaper with a smaller `extrapol` — the cost is the optimiser, not the projection. Monthly from 2015 is ~9,200 fits, about an hour across 4 cores, **once**. Each new month afterwards is only ~95 fits, roughly three minutes, which is what `snapshot-builder.yml` runs.

Output is written per month and skipped when present, so an interrupted backfill resumes where it stopped and the monthly run is automatically incremental.

**New countries are backfilled once, automatically.** "Skip what exists" alone would mean a country added later never appears in the months already on disk. So each run first collects every `country|variant` present in *any* month file; a data series in *none* of them (a newly added country or variant) is fitted into every existing month where it has ≥ `MIN_ROWS` rows, and its rows are merged in as **pure line insertions** — existing lines stay byte-identical and in place, the new ones land next to their alphabetical neighbours. After that one run the series is known and the normal incremental path takes over. Series listed in `DATA_ONLY_SERIES` (currently `Argentina|Pickups`, which is fetched but never rendered) are left out of the backtest entirely. To backfill right after adding a country instead of waiting for the 25th, dispatch **Snapshot Builder curves** with `backtest_only = true` (skips the `builder_history/` snapshot, which should only come from the regular run). **A redefined series is re-fitted on request.** A series already in some month is never re-fitted, so a CSV redefined under the same key (New Zealand's `Whole` became new M1 cars in 2026-10, from new + used light vehicles) would keep its old fits. Dispatch with `refit = "New Zealand|Whole"` (comma-separated `Country|Variant` keys, env `BACKTEST_REFIT`): its rows are deleted from every month file as pure line deletions and it is then backfilled like a new series. A key that is no longer a series (a dropped variant) is only deleted.

`MIN_ROWS = 24`: a Weibull fit on a handful of points is noise wearing a curve's clothes. Twenty-four months is where the shape parameter stops swinging on one extra observation. Coverage therefore *grows* — 23 fittable series in 2015-01, ~95 by 2026 — which is exactly the composition problem the cohort answers (see 2.15).

### Where the animation starts, and why it is not where the fits start

The fits run from **2015-01**. The animation starts **2017-01** (`DEFAULT_FROM` in `build_backtest_series.py`), and the earlier months stay on disk — filtered at series-build time rather than deleted, so the choice is reversible for the cost of a flag.

The cohort is "countries fittable in *every* frame", so the earliest frame caps it. Measured over the full backfill:

| start | frames | cohort |
|---|---|---|
| 2015-01 | 140 | 18 |
| 2016-11 | 118 | 20 |
| **2017-01** | **116** | **25** |
| 2018-01 | 104 | 27 |
| 2020-01 | 80 | 41 |

2017-01 is a cliff edge: five more countries than two months earlier, and they include **Italy, Spain and the UK** — three major European markets whose absence from a curve labelled "World" is conspicuous. 2018-01 buys only Singapore and Türkiye for another year of history, which is the worse trade. Weight at the newest frame goes 50.2M → 55.8M vehicles/yr.

### `ttm_bev_share` comes from `ttm_bev_latest()`

The column mirrors the one `render_country.R` writes into `params.csv`, and it must mean the same thing in both files — a consumer reads them the same way.

It did not, briefly: an earlier version wrote `tail(d$bev_share, 1)`, the most recent single period's share, under a name that says trailing-twelve-month. Seasonality makes that a different number entirely and all 87 comparable rows disagreed. A hand-rolled "sum(BEV)/sum(TOTAL) over the last 12 rows" is *also* not equivalent: `ttm_bev_latest()` restricts the window to rows sharing the series' last `time_interval` (so a mixed yearly/monthly history does not blend the two), sums strictly, and returns NA when a period is missing. Both callers use the one function. Until December 2026 it was the last BEV value of `compute_ttm_long()`, so a gap in any fuel could freeze or blank it (#421); months archived before that keep their old value until the backtest is rebuilt.

Checked against `params.csv` at the matching `data_per`: **84 of 87 rows identical**, the other three (France, Spain, Thailand) within 0.03 and attributable to data revised after those countries were last rendered — which is this component's headline caveat, not a formula difference.

### `obs_*_share`: what the Time-lapse actually plots

Three more columns — `obs_bev_share`, `obs_phev_share`, `obs_ice_share` — carry the **observed** TTM shares of the 3-curve rollup. They are what the panel and the GIFs draw as data points, and they are deliberately *not* `compute_ttm_long()`.

That function keeps a month only when **every** fuel column it found has a complete window. Correct for a stacked bar, which has to sum to 100 %; wrong here. Germany has 61 monthly rows by 2017-01 and still yields nothing, because a column it does not need lacks a full window — so China, Germany and Italy all had no observed point in 2017. Countries would drop in and out of the aggregate frame by frame, which is the composition artefact the cohort exists to remove, reintroduced in the observed series.

`obs_shares()` uses instead the rollup `load_country_csv()` derives and `fit.R` actually fits: `bev_share`, `phev_share` (EREV folded in) and `ice_share` (the residual, hybrids included), summed over the trailing window weighted by `overall`. Each point is then compared against a curve fitted to the same quantity, and the three sum to 1 per country by construction — verified across all 116 frames of the world aggregate.

**Reading them back needs care.** `norm_number("")` is `0.0`, not NaN — the same `Number('') === 0` trap as [#219](https://github.com/LeRaffl/LeRaffl-Gallery/issues/219). An empty cell means the country has no full trailing window yet, and counting it as a real zero is not a rounding error: China carries 28M of the cohort's weight, and reading its blank as 0 % ICE dragged the 2017 world aggregate from ~99 % down to 47 %. `build_backtest_series.py` checks the raw string before the number.

## 2.14 Time-lapse Series Builder (`scripts/build_backtest_series.py`, `scripts/build_builder_series.py`)

### Responsibility

Two scripts, one shape. [`build_backtest_series.py`](../../scripts/build_backtest_series.py) aggregates `backtest/` into `backtest/series/<group>.json` — **this is what the panel and the GIFs read**. [`build_builder_series.py`](../../scripts/build_builder_series.py) does the same for `builder_history/`; nothing renders its output today, but it still owns the grid/sampling/labelling helpers that the backtest builder imports, so the two aggregations cannot drift.

```
INPUT:  backtest/params/<YYYY-MM>.csv    backtest/weights/<YYYY-MM>.csv
OUTPUT: backtest/series/<group>.json     (one group, all months, both sets)
        backtest/series/index.json       (groups, months, cohort list)
```

The backtest builder deliberately imports `load_params` / `resolve_groups` / `compute_group_curve` from `snapshot_builder.py` rather than reimplementing them. A backtest curve and a snapshot curve have to be produced identically, or a difference between them is a difference in the code rather than in the model.

**Thresholds are precomputed here**, not in the browser: each frame carries `cross_all` / `cross_cohort`, the linearly-interpolated year the BEV curve first reaches 20/50/80 %. `null` when it never does inside the range — in the early frames the model did not think 80 % was reachable by 2050 at all, and faking that with an endpoint would show a crossing nobody predicted.

### The older path, for reference

Pivots `builder_history/` into the shape a browser wants: one file per group carrying **every** snapshot date for **both** country sets.

```
INPUT:  builder_history/<date>.csv          (all groups, one date)
        builder_history/cohort/<date>.csv
OUTPUT: builder_history/series/<group>.json (one group, all dates, both sets)
        builder_history/series/index.json   (groups, dates, cohort list)

        -- not currently written; nothing renders it. Kept because this module
           owns the grid/sampling/label helpers the backtest builder imports.
```

### Why a separate artefact

The archive is 197 KB per snapshot and 5.8 MB in total. A reader looking at one group would otherwise download all fourteen, fifteen times over. The pivoted form is **~39 KB per group**, and the panel fetches only the group on screen.

Resolution drops from 0.1-year to **0.5-year steps**. The stored curves are smooth fits; at animation speed the finer grid is invisible and costs five times the bytes.

**Empty cells stay empty.** `params.csv` carried no ICE fit before 2026-01, so the oldest frame has no `ice_share`/`phev_share` at all. Those become `null` and the chart sets `connectgaps: false`, drawing a gap — a `0.0` there would assert "no combustion cars", the chart-level form of the no-split-column invariant in `AGENTS.md`.

### Regeneration

`.github/workflows/snapshot-builder.yml` runs `build_backtest_series.py` right after extending the backtest, so a new month reaches the panel in the same commit. Output is byte-identical on re-run.

## 2.15 Time-lapse panel (`index.html`, Builder tab)

Reads `backtest/series/`, lazily — only when `#builder` is opened, and only the selected group. Titled *"Time-lapse — what the model said, as the data came in"*.

- **Group** — the 14 aggregate groups, then the spotlight countries, in two `<optgroup>`s. Display names come from the series files, so the country list lives only in `snapshot_builder.py`.
- **Countries** — `Fixed cohort` (default) or `All covered on each date`. Choosing the latter surfaces a marked warning naming the coverage growth, because that view genuinely mixes two effects.
- **Transport** — play (one pass, resting on the newest frame), step, and a scrub slider.
- **Observed points.** BEV, ICE and PHEV as dots for every frame up to the current one, plotted at the month each belongs to, each series' last point ringed. The fitted lines run 2015–2050 whatever frame you are on, so without these nothing on screen says where the evidence stopped and the extrapolation began; the gap between a ring and the rest of that curve *is* the prediction. Drawn in a darker shade of each curve's colour — in the same colour they read as a second fitted line, and the page's convention everywhere else is points for what was measured and a line for what was modelled.
- Behind the current frame, the BEV curve of **earlier** frames is drawn faint, so the movement reads as a shape and the trail builds as the animation plays. Earlier only: drawing the whole fan on every frame would put a later estimate faintly behind an earlier one — knowledge that did not exist on the date the frame is labelled with. Capped at 24 ghosts (stride-sampled): 116 monthly frames drawn in full turn the fan into a solid block and lose the individual revisions.
- **Threshold corners.** At 20/50/80 % a dotted horizontal runs from the axis to the predicted crossing and a vertical drops from there, bracketing "below this threshold, before this year", with the year at the corner. The horizontals are scaffolding and never move; the verticals slide as the model revises, which is the whole point. A threshold the model never reaches in range gets **no vertical** and an explicit note — dropping the line silently would read as "zero" when it means "never, as far as this model could see".
  - They are drawn in a neutral grey ramp (darker = higher threshold), **not** the fuel palette. These are all *BEV* crossings; giving 20 % the PHEV blue and 80 % the ICE brown would paint each marker in the colour of a curve it has nothing to do with — and put a blue line across the blue PHEV curve at 20 %, and a brown one across the brown ICE curve exactly where ICE itself passes 80 %.
- **Convergence chart** (`#tlConv`) below the animation: predicted threshold year against the month of prediction, one line per threshold. The animation shows a curve moving; this shows *how far* it moved and whether it is settling. `connectgaps: false`, so a stretch where the model predicted no crossing is a gap, not a bridge across a prediction never made.
- Readout: month, data-through period, country count, weighted volume, and the BEV-50 %/80 % years.
- **Download** — links the GIF the workflow already committed (see 2.16). Nothing is encoded in the browser, and the button hides itself if that group has no file yet.

It is deliberately a **separate panel** rather than a mode of the Builder above: the series holds fixed aggregate *groups*, not arbitrary country picks, so folding it into the country selector would promise a view the data cannot produce.

There is only **one** time-lapse. The backtest covers 2015 onward and carries strictly more information, so a second panel on `builder_history/` would be a shorter, weaker version of the same chart next to it — and two time-lapses that answer different questions invite exactly the mixing that 2.13b forbids.

## 2.16 Time-lapse GIF (`scripts/build_builder_gif.py`)

### Responsibility

Renders each group's series into `backtest/series/<group>.gif` — one animated GIF per group, **overwritten in place** on every run.

**Subsampled.** The backtest is monthly, so 116 frames — at a readable rate that is well over a minute of footage for something meant to be glanced at. `--step` (default 3, i.e. quarterly) keeps the drift continuous and lands the loop around 14 s. The newest frame is always kept whatever the stride lands on: the last thing the animation shows has to be the current estimate.

Not dated. Each rebuild is the same animation with one more frame on the end, so keeping `timelapse-2026-09.gif` beside `timelapse-2026-10.gif` would store the same seconds of footage over and over.

### Why server-side, and why Pillow

Encoding in the browser would ship a GIF encoder to every visitor for a button almost nobody presses, and this repo already generates and commits its images (`images/`, `posts/`). So `snapshot-builder.yml` renders it once and the page links to the file.

Pillow rather than matplotlib: the chart is three polylines and a pair of axes. That costs one small dependency instead of matplotlib + numpy, and the frame uses the gallery's own palette instead of a plotting library's defaults.

### Size

`disposal=1` lets Pillow store only what changed between frames. The axes and grid are identical throughout, so this roughly halves the file. Verified rather than assumed: every decoded frame is pixel-identical to the source render, so the optimiser is emitting the erase regions the moving curves need.

Against the backtest the per-file figure is ~200–260 KB for a quarterly 22-frame loop — higher than the `builder_history` era's 107 KB, because the ghost fan now accumulates across many more frames and so is no longer static between them.

### Which series get one

`GIF_GROUPS` — a curated list, **not** every series. Four blocs (`world`, `eu`, `asia`, `north_america`) and the six spotlight countries: ten files, ~970 KB, rewritten monthly. Rendering all twenty would double that for an artefact whose job is to be shared rather than exhaustive. `--all` overrides it; the panel still scrubs and plays every series either way, and the download button hides itself for the ones without a file.

### Which country set

The **cohort**. The "all countries as of each date" view is honest but mixes two effects, and a GIF travels without the panel's warning around it — so the shareable artefact is the one that does not need the warning. The frame says which set it is showing, and the download button repeats it. A spotlight country is a group of one, where "44-country cohort" would be nonsense, so those frames read `single market` instead.

### Honesty in the frame

A frame names only the series it actually has. `params.csv` carried no ICE fit before 2026-01, so the oldest frame is titled *"World — BEV share"* with a single legend entry and *"(ICE/PHEV not fitted in this snapshot)"*. A title promising three curves over a chart with one reads as "the other two are at zero" rather than "the other two were never computed".

The frame also carries the observed points and their rings, for the same reason the panel does — more so, because a still has no scrubber or readout, so the rings are the only thing on the image saying where the data ended.

Each frame also carries `LeRaffl BEV Gallery · fitted model, not a forecast · re-fitted on revised data, not clean out-of-sample`, because the still travels without the page — and without the caveat paragraph — around it. That second clause is the one limitation a reader cannot recover on their own (see 2.13b).

The subtitle reads *"What the model said using data through Apr 2020"*, taken from the series file's own `headline`. The `builder_history` wording (*"as estimated <date> · data through <period>"*) says one thing twice here: in a backtest the estimate date and the data cutoff are the same month by construction.

## 2.17 Render preview (`.github/workflows/preview-render.yml`, `scripts/build_render_preview.py`)

Before/after chart renders for a pull request that changes `R/`, so a model or
plot change can be looked at **before** it is merged. Nothing else renders on a
PR: `render-country.yml` commits to the branch it runs on, so dispatching it on a
PR branch would push generated files into the PR.

- **Trigger:** `pull_request` touching `R/**`, the workflow or its script; or
  `workflow_dispatch` on any branch (`series` = `"Country:Variant; …"`, `base` =
  the branch whose `R/` is the "before" side, default `master`).
- **Shape:** `plan` turns the series list (default: 24 series from settled —
  Norway, Germany — to collapsed — Argentina, Belgium Vans, Slovenia Buses) into
  a matrix. Each `render` job runs `R/render_country.R` **twice from the same
  data**: once with the PR's `R/`, then `R/` is deleted and restored from the
  base branch and it renders again. Deleting first matters — `git checkout
  <base> -- R/` alone would keep files the PR *added* under `R/`. Between the
  two renders `images/`, `params.csv`, `weights.csv`, `posts/` and `bands/` are reset.
- **Output:** `collect` runs `build_render_preview.py`, which pairs the PNGs by
  filename and writes `compare/<series>__<chart>.png` (base | PR side by side,
  labelled, readable on a phone), `index.html` (everything, identical charts
  dimmed, the `params.csv` row, the 10/50/80 % years before/after and the 80 %
  crossing with its CI from each render's `bands/<slug>.json`) and `summary.md`.
  All years in the sheet are calendar years. Uploaded as the `render-preview` artifact (30 days); the summary
  also goes to the run summary and to **one** PR comment, found by the marker
  `<!-- render-preview -->` and edited in place on each push.
- **Read-only:** `contents: read`; only `collect` gets `pull-requests: write`, for
  the comment, which is `continue-on-error` so a fork PR's read-only token does
  not fail the run. No commit, no push, no dispatch of `render-country.yml` or
  `build-manifest.yml` — production cannot change through it.

## 2.18 Bands backfill (`.github/workflows/backfill-bands.yml`, `scripts/backfill_bands.R`)

Manual only (`workflow_dispatch`, optional `countries` input, `;`-separated).
Recomputes `bands/<slug>.json` for every `params.csv` series, or the given
countries, with the render's own code path (`fit_history()` → `compute_bands()`
→ `write_bands_json()`) and commits **only** `bands/` to the branch it runs on.
No PNGs, no `params.csv` / `weights.csv` / `posts` changes. For the first fill
after the bands feature lands and after a change to `R/bands.R`; renders keep
the files current afterwards. See [44](44-uncertainty-bands.md).

## 2.19 Runner canary (`.github/workflows/runner-canary.yml`, `scripts/runner_canary.py`)

Monthly (20th, 05:29 UTC), on dispatch and on a push to its own files. Runs the
jobs most exposed to an OS change (the OCR, `pdftotext` and Playwright fetchers
with `--force`, a Sweden render, the system-Python step of the render preview)
on the pinned runner image and on the next one, then compares every file each
run changed and every step's exit code. Read-only permissions, never commits;
the verdict goes to the run summary and the run is red when the next image
changes or breaks something. It exists so that moving the `ubuntu-24.04` pin is
decided on evidence. See [56](56-runner-upgrades.md).

## 2.20 Link previews, sitemap and small flags

What the site looks like from outside, and what it costs to load. Three small
generators; the first two run in `build-source-pages.yml` (not on pull
requests), the third by hand when a flag is added.

| Script | Writes | Rule |
|---|---|---|
| `scripts/build_og_cards.py` | `assets/og/<slug>.png` per country, `assets/og-image.png` for everything else (1200×630) | Observed 12-month share only (`sources/shares.json`), **never the fitted curve**: a card stays in someone's timeline for years. Wording follows `scope_words.py` ("new vehicles", "newly registered cars"). Drawn with Pillow (pinned in the workflow, so an unchanged card stays the same file) and the fonts in `assets/fonts/og/` (OFL). |
| `scripts/page_head.py` | canonical, `og:url`, `og:image` and `twitter:card` in every page under `sources/`; `sitemap.xml` | Called at the end of `build_source_pages.py`. The image address ends in `?v=<newest month>`, because platforms keep an image by its address. Redirect stubs (`noindex`) and post kits (`*_social.html`) are left out. No `lastmod`: a wrong one is worse than none. |
| `scripts/build_flag_thumbs.py` | `assets/flags/small/<slug>.webp` (at most 96 px wide, ~1 kB) | For lists on the site (`smallFlagImg()`); the originals, up to 370 kB, stay for charts, briefs and exported cards. |

`index.html` and the articles carry their preview tags by hand. The site lives
in a subfolder of `leraffl.github.io`, so search engines do not look for its
`robots.txt`; the sitemap has to be handed in once in Google Search Console
([08 § 8.14](08-deploy-ops.md)). Tests: `scripts/test_page_head.py`.

## See also

- [03-data-objects.md](03-data-objects.md) — what each component reads/writes
- [04-interfaces.md](04-interfaces.md) — Worker endpoint contracts
- [05-flows.md](05-flows.md) — how the components dance together for each user journey
- [08-deploy-ops.md](08-deploy-ops.md) — how to deploy/trigger each component
