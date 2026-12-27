# 33 · Expansion candidates — the running log of countries checked for the gallery

This document started as a **desk investigation (2026-07)** into regions the
gallery didn't cover at all (Africa, the Arab world, Israel, India) and has
since become the running log of every expansion check: the 2026-07 candidates,
the Western Balkans, and the large-market sweeps of 2026-09 and 2026-10 (which
built Ukraine, Hong Kong, Peru, Paraguay, Ecuador and Taiwan). It is the
forward-looking sibling of
[14-data-source-gaps.md](14-data-source-gaps.md) (which records countries we
investigated and *rejected*). Same bar applies: **(a) direct from the original
registry/agency or the de-facto complete industry body, (b) reasonably complete
for the market, (c) machine-accessible without paywalls or identity checks.**

> **Where things stand (2026-10-09; leads added 2026-12-12).**
>
> | Country | Status | Where |
> |---|---|---|
> | 🇮🇱 Israel | built (2026-07) | [34](34-source-israel.md) |
> | 🇬🇪 Georgia | on the gallery, hand-entered until 2026-10; now automated (Geostat API) | [52](52-source-georgia.md) |
> | 🇦🇺 Australia | on the gallery, hand-entered; automation checked 2026-10 — no free source | [14](14-data-source-gaps.md) |
> | 🇮🇳 India | built — semi-automated: hand-pulled VAHAN exports → `scripts/build_india.py` (the CI route stayed blocked) | `country_source_stubs.yaml`, `data/raw/india/README.md` |
> | 🇺🇦 🇭🇰 🇵🇪 🇵🇾 🇪🇨 🇹🇼 | built outside the original list (2026-09/10) | sections below |
> | 🇿🇦 South Africa | **built (2026-10)** — total new-vehicle market, not M1 | [60](60-source-south-africa.md) |
> | 🇻🇳 Vietnam | **built (2026-10)** — passenger-car sales summed from VAMA + VinFast + TC Group, the way the national press counts the market | [64](64-source-vietnam.md) |
> | 🇷🇸 Serbia | **data model confirmed, build deferred** | § Serbia |
> | 🇧🇦 Bosnia | lead, fuel granularity unverified | § Western Balkans |
> | 🇲🇦 Morocco | shelved — energy split login-walled | § Morocco |
> | 🇲🇽 🇷🇺 🇵🇭 🇰🇿 🇪🇬 🇹🇯 | shelved / no source | tables below, [14](14-data-source-gaps.md) |
> | 🇧🇬 🇬🇹 🇨🇷 | new leads (2026-12-12), not yet probed from a runner | § Leads re-checked 2026-12 |
>
> The original 2026-07 write-up was web research only; most entries have
> since been probed from GitHub runners (each says which). Older text below
> is kept as the record of what was believed at the time — the status boxes
> are what is current.
>
> **Public pages.** Every checked-but-not-built country above also has a
> reader-facing page under `sources/` (verdict, best source, findings, what
> would change it), generated from
> [`candidate_sources.yaml`](candidate_sources.yaml). When a verdict changes
> here, update that entry too; when a country is built, delete its entry
> (`build_source_pages.py --check` fails otherwise).

---

## Tier 1 — viable candidates, ordered by expected effort (lowest first)

### 🇮🇱 Israel — two complementary routes, both free

> **Status: BUILT (2026-07).** Route A implemented as `scripts/fetch_israel.py`
> — see [34-source-israel.md](34-source-israel.md). The PHEV/HEV question
> resolved unexpectedly: the registry hides regular HEVs inside the petrol
> value; the model-catalogue join recovers them (and the PHEV split) with
> 100% coverage back to 2017.

**Route A (registry, preferred): data.gov.il vehicle registry.**
The Ministry of Transport's licensing database is published as an open dataset
— "מספרי רישוי של כלי רכב פרטיים ומסחריים" (private & commercial vehicles),
[data.gov.il/dataset/private-and-commercial-vehicles](https://data.gov.il/dataset/private-and-commercial-vehicles)
— behind a standard **CKAN datastore API** (same tech as data.gov.my /
Malaysia, so `fetch_malaysia`-style code applies). Fields include fuel type
(`sug_delek_nm`) and road-entry date (`moed_aliya_lakvish`), so monthly new
registrations by fuel can be derived by grouping on the entry month.

- Caveat 1: this is a **stock snapshot**, not an events feed — deregistered
  vehicles drop out over time. Negligible for recent months (the gallery's
  use case), but don't backfill deep history from it without noting this.
- Caveat 2 (**verify first**): whether `sug_delek_nm` separates **PHEV from
  HEV** (the raw values are along the lines of בנזין/דיזל/חשמל/חשמל־בנזין —
  the hybrid value may not carry a plug-in flag). If not separable at the
  registry level, join against the model (degem) dataset on the same portal,
  or fall back to Route B for the PHEV/HEV split.

**Route B (industry body): I-VIA monthly reviews.**
The Israel Vehicle Importers Association ([car-importers.org.il](https://www.car-importers.org.il/Monthly_reviews),
OICA member) publishes **free English monthly review PDFs** and quarterly
trend analyses with a full powertrain split (petrol / diesel / HEV / PHEV /
BEV). Israel has no domestic car manufacturing — the market *is* imports via
licensed importers — so coverage is effectively complete, and I-VIA's figures
are licensing-data-based. A Chile/Colombia-style monthly PDF parser would work.

**Recommendation:** try Route A first (structured API beats PDF); keep Route B
as the PHEV/HEV disambiguator and as a cross-check.

### 🇮🇳 India — Vahan (MoRTH national registry)

> **Status: BUILT (semi-automated).** The "pragmatic plan" below is what
> shipped: the maintainer exports the VAHAN4 "Fuel × Month Wise" table by
> hand, and `scripts/build_india.py` turns the workbooks into
> `data/India.csv` (monthly from 2020, yearly before). Recipe:
> `data/raw/india/README.md`; source page entry in
> `country_source_stubs.yaml`. The 2-/3-wheeler variants below are still
> open.

The **Vahan** platform (Ministry of Road Transport & Highways) is the national
vehicle register, and its public analytics dashboard
([vahan.parivahan.gov.in/analytics](https://vahan.parivahan.gov.in/analytics/))
exposes monthly registrations by fuel — with categories that map cleanly onto
the gallery split: PURE EV → BEV, PLUG-IN HYBRID EV → PHEV, STRONG HYBRID
EV → HEV, PETROL, DIESEL, CNG/LPG/others → OTHERS. Registry-based, so no
BYD-style completeness hole.

> **Status updates (2026-07-10, CI probes v1–v3 — `scripts/fetch_india.py --probe`):**
> - `vahan.parivahan.gov.in` **resets connections from GitHub runners** (geo/WAF
>   block — matches the maintainer's own need for a VPN). Dashboard scraping
>   from CI is dead; a Cloudflare relay wouldn't help (also foreign egress).
> - `api.data.gov.in` is reachable, but the docs' public sample key is
>   **globally dead** (403 even on their own demo resource) and keyless calls
>   get 400 — a personal key is mandatory, and **foreign registration is
>   broken** (SMS verification never arrives on non-Indian numbers).
> - **IndiaDataPortal CKAN** (`ckan.indiadataportal.com`) is open and keyless
>   with Vahan mirrors at RTO-office granularity — but the fuel-type resource
>   has **no vehicle-category dimension** (all vehicle types lumped, 2W
>   dominate) and the mirror is **stale: 2019-01…2024-05**. Unusable as
>   primary; useful as a historical plausibility reference at most.
> - The maintainer's historical Vahan Excel extract (2010-01…2026-04, LMV +
>   2W/3W wheeler groups) has header/data vintage misalignment in its raw
>   sheets and is a **cross-check reference only**, not a bootstrap.
>
> **Net:** no route is simultaneously automated, key-less, current, and
> fuel×category-crossed. Pragmatic plan: **semi-automated ingestion** — the
> maintainer pulls the Vahan reportview XLSX exports via VPN (the workflow
> they already have), a converter script validates alignment and builds the
> gallery CSVs (Türkiye/Georgia-style manual cadence). Full automation
> unlocks if a data.gov.in key is ever obtained.

Access routes, in order of preference:

1. **data.gov.in OGD API** — dataset "All India Level Year, Month, Vehicle
   Category and Fuel Type-wise Total Number of Vehicles Registered"
   ([API detail page](https://www.data.gov.in/apis/76192d23-59ba-4be8-9ccb-a469e83dc552)),
   free API key, refreshed monthly. If the refresh cadence holds in practice,
   this is the fetcher base.
2. **Scrape the Vahan analytics dashboard** — it's a JSF/PrimeFaces app
   (POST-back, viewstate), scrapeable but brittle; several public mirrors
   (India Data Portal CKAN, dataful.in) do exactly this and can serve as
   parsing references. **Ruled out 2026-07: geo-blocked from CI (see above).**

Caveats:

- **Registrations ≠ dispatches.** SIAM publishes wholesales; Vahan is retail
  registrations. Registrations are what the gallery prefers anyway.
- **Telangana structural break:** Telangana ran its own registration IT and
  only joined Vahan on **2026-03-15**. All-India Vahan series before that date
  exclude Telangana (~3–4% of the market); after it, the state flows in. Needs
  a footnote (footnotes.csv) and possibly a level-shift sanity check around
  Mar 2026. Lakshadweep is also absent (negligible).
- **Category filter:** Vahan counts every vehicle class. `Whole` should filter
  to the four-wheeler passenger category (LMV / "Motor Car" class), otherwise
  two-wheelers dominate the total.

**Variant upside:** Vahan's category dimension makes `India_2-Wheelers` and
`India_3-Wheelers` nearly free — and India's 3W segment is one of the most
electrified vehicle markets on earth, which would be a genuinely novel curve
for the gallery (precedent: `Albania_2-Wheelers`).

### 🇲🇦 Morocco — AIVAM (importers' association)

AIVAM ([aivam.ma](https://www.aivam.ma/fr/documentation-et-etudes)) publishes
monthly market statistics with an unusually fine energy split — press relays
(Medias24, EcoActu, Le Matin) consistently quote **BEV / PHEV / HEV / MHEV /
REEV** unit counts plus petrol/diesel for passenger cars. Morocco's formal new
market flows through AIVAM member importers, and the stats already count the
21 Chinese brands (11.3% share H1 2026), so the LatAm-style BYD hole does not
appear to exist here.

- Mapping per existing conventions: REEV → PHEV (EREV convention, see
  [09-glossary.md](09-glossary.md)), MHEV → OTHERS or PETROL (Uruguay maps
  MHEV → OTHERS; stay consistent).

> **Status: SHELVED (2026-07-12, CI probes v1–v4 — `scripts/fetch_morocco.py --probe`).**
> The open verification question resolved negatively:
> - AIVAM's **monthly press PDF** is a one-pager (VP/VUL totals + brand
>   table) and the **monthly "Statistiques des ventes … FP.xls"** is
>   machine-readable but brand×VP/VUL only — **neither carries the energy
>   split** the press quotes.
> - The energy data lives in AIVAM's stats portal `statistique.aivam.ma`
>   (Angular SPA): the API has an explicit `statistics/energy` resource, but
>   only under **`/api/v1/private/` → 401 Unauthenticated** (role
>   `read_statistics_energy`); `/api/v1/public/` has no statistics at all.
>   Login-walled member portal = the Colombia/RUNT access failure mode.
> - The annual "Bilan" deck has a *Focus NEV* section — yearly only.
>
> **What would change the decision:** AIVAM portal credentials (if
> membership/registration is attainable, the fetcher authenticates with a
> repo-secret token and Morocco becomes a clean JSON-API source), or AIVAM
> starting to publish the energy table in the monthly XLS/PDF.

### 🇿🇦 South Africa — naamsa (quarterly granularity)

> **Status: BUILT (2026-10-14)** — `scripts/fetch_south_africa.py`, `fetch-south-africa.yml`,
> [60-source-south-africa.md](60-source-south-africa.md). Built as planned below: quarterly
> middle-month rows, `Whole` = the **whole new-vehicle market** (naamsa's NEV table has no
> segment split — checked in all ten reviews 2024-Q1…2026-Q2, the monthly releases and
> the flash reports; no passenger-only or per-model drivetrain data exists, so no own M1
> classification was possible), ICE = TOTAL − NEVs. The roster is now "30 industry brands"
> (2026). The original probe (`fetch_southafrica.py --probe`) was replaced.
>
> *Earlier status: VERIFIED VIABLE (2026-07-12, CI probes).*
> naamsa.net is open from CI, the press-release archive reaches back to 2017,
> and the **Quarterly Business Review** (found via the WP sitemap; the
> newest lives under `naamsa.net/wp-content/uploads/...Quarterly-Review...`)
> parses cleanly with pdfplumber. Its NEV page carries the full drivetrain
> table — Q1-2026 edition: Plug-in hybrid / Traditional hybrid / Electric /
> Total NEVs with **yearly columns 2020–2025 plus quarterly columns**
> (Q1:2025, Q1:2026) — i.e. one current PDF bootstraps the yearly history
> for free, and the review archive backfills the quarters. Monthly flash
> reports carry totals only (no NEV split).
> Open design decision for the fetcher: the NEV table is all-vehicles
> (no passenger/LCV split), so `Whole` should be the **total market** with a
> footnote (mixing naamsa's passenger-only total with the all-vehicle NEV
> count would repeat the Mexico two-universes mistake).

naamsa, the Automotive Business Council
([naamsa.net/press-releases](https://naamsa.net/press-releases/)), publishes
free monthly **flash reports** (total sales by segment, PDF) and a
**Quarterly Review of Business Conditions** with the NEV breakdown
(BEV / PHEV / HEV unit counts; 2025: BEV 1,088, PHEV 2,810, HEV 12,818).
Manufacturer-reported, but naamsa's reporting roster covers effectively the
whole formal market including BYD, Chery, GWM — so completeness looks OK
(**verify: the quarterly NEV table says "21 industry brands"; confirm no
significant EV importer is outside it**).

- Cadence: NEV split is **quarterly** → Canada-style quarterly ingestion
  (store under the middle month).
- No public petrol/diesel split of the ICE remainder → USA convention
  (ICE = TOTAL − BEV − PHEV − HEV in one bucket, OTHERS = 0).
- Realistically this is a *slow* curve (BEV share ≈ 0.2%), but it would be
  the gallery's first African market and an honest early-stage data point.

---

## Built outside this list — 🇺🇦 Ukraine (2026-09)

> **Status: BUILT (2026-09).** Not a candidate above because nobody had
> looked: the Ministry of Internal Affairs publishes its whole vehicle
> register — one record per registration operation, **with a fuel field**,
> brand, model, kind, gross weight and owner type — on data.gov.ua (CKAN,
> free, no key). New vs used comes from the register's own operation codes
> (clean from 2018-09); hybrids are one combined bucket. Validated against
> Ukrautoprom (BEV within 1%). See [40-source-ukraine.md](40-source-ukraine.md).
> The Serbia build below stayed deferred in the same session: its
> importers' association publishes the fuel split only in irregular
> quarter/half-year prose articles (Q1, H1, 9M), too thin for a monthly fit.

---

## Built outside this list — 🇭🇰 Hong Kong (2026-09)

> **Status: BUILT (2026-09).** Found while looking for the largest markets
> still missing (next section): the Transport Department publishes every
> vehicle first registered in Hong Kong as one CSV row a month on
> DATA.GOV.HK — make, model, fuel, TD's own new/used-import status, gross
> weight — free, no key, from 2019-11. Whole / Used / Vans; BEV from the fuel
> field, plug-ins from the model designation (the fuel field has no hybrid
> value). Matches TD's own aggregate table exactly. Small market (~45,000 new
> cars a year), very high BEV share (86% in 2025). See
> [41-source-hong-kong.md](41-source-hong-kong.md).

## Built outside this list — 🇵🇪 Peru (2026-09)

> **Status: BUILT (2026-09-28).** Found while re-checking Russia (the
> maintainer's preferred candidate, which still fails the bar — table below).
> Peru's open-data portal has no registration dataset, but the Asociación
> Automotriz del Perú publishes SUNARP's first registrations as a public
> Power BI report, "BI-AAP", and the report's anonymous query API returns
> brand × model × class × body × powertrain for any month from 2019-01.
> Whole (M1) and Vans (N1); BEV / PHEV / HEV (full + mild) from AAP's own
> powertrain class; matches AAP's printed monthly report exactly for all 90
> months. ≈ 190,000 new light vehicles a year, BEV 0.5%, PHEV 0.8% in 2026.
> See [45-source-peru.md](45-source-peru.md). The same technique (a public
> "publish to web" Power BI report) is worth trying wherever a registry or
> association shows an interactive dashboard but no download.

## Built outside this list — 🇵🇾 Paraguay (2026-10)

> **Status: BUILT (2026-10-02).** The registry (DNRA) is unreachable from
> outside Paraguay and has no monthly series, so the source is the customs
> administration's record-level open data (DNIT, `datosabiertos.aduana.gov.py`):
> every import declaration item, monthly, free, with the HS 2017 tariff line
> (powertrain) and the declared state new/used. Whole (new cars, NCM 87.03) from
> 2017-01, Used (used-car imports) as a data-only CSV; **imports, not registrations** — as for
> Nepal. Validated against CADAM's yearly electrified imports (2021–2025 within
> 2–6%) and OLACDE's EV fleet count. ≈ 30,000 new cars a year, electrified
> share 13.4% in 2025, 24% in 2026 to September (BEV 2.4% → 4.0%). See
> [47-source-paraguay.md](47-source-paraguay.md).

## Built outside this list — 🇪🇨 Ecuador (2026-10)

> **Status: BUILT (2026-10-04).** The SRI (tax authority) publishes its
> register of new-vehicle invoices as free record-level open data
> (`descargas.sri.gob.ec`, one CSV per year from 2017) — the register AEADE's
> official monthly sales statistics are built from. Whole (cars + SUVs) and
> Vans (pickups + vans) from 2018-01, each vehicle counted once at its first
> processing; powertrain from SRI's catalogue description; plug-ins split off
> the hybrids by a published rule table (2025 within 0.3% of ZEMO). Matches AEADE's annual market 2019–2024 within 0.2%
> and every monthly bulletin since 2024-05 within about 1%. ≈ 80,000 new cars
> and SUVs a year; BEV share 5.1% in 2025, 11.5% in January–August 2026
> (August 18.9%), hybrids another 27%. See
> [48-source-ecuador.md](48-source-ecuador.md).

## Built outside this list — 🇹🇼 Taiwan (2026-10)

> **Status: BUILT (2026-10-04).** The 2026-09 verdict ("blocked, not dead")
> held for THB's own statistics site, but the same tables live in the
> Ministry of Transportation's statistics database (`statis.motc.gov.tw`,
> found through the "交通統計名詞定義" link on THB's statistics page), which
> answers runners. Table Seq 104 has new registrations by vehicle kind × fuel
> monthly from 2012-01, with THB's own BEV / plug-in / range-extender / hybrid
> categories. Whole (小客車) / Vans / HDV / Buses from 2021-01 (THB's old
> plug-in code still held conventional hybrids until December 2020); every
> month cross-checked against THB's separately compiled brand table (identical
> for all 272 variant-months). ≈ 400,000 new passenger cars a year, BEV 8.9%
> in 2025 and 10.4% in January–August 2026, hybrids another 41%; buses 60%
> electric. Brands only, every powertrain (no brand × fuel table). See
> [49-source-taiwan.md](49-source-taiwan.md).

## Automated, not new — 🇬🇧 UK (2026-10)

> **Status: AUTOMATED (2026-10-04).** Not a new country: the UK (≈ 2 million
> new cars a year) had been on the gallery since the start, transcribed by
> hand from SMMT's monthly release. It was the largest market still without
> a fetcher. Since the November 2024 release SMMT's news post carries its
> tables as HTML, and the site's WordPress REST API lists the posts without
> a key, so `scripts/fetch_uk.py` finds the month's post and reads the fuel
> table by row label. Over all 23 releases 2024-11 → 2026-09 it reproduces
> the hand-entered rows exactly; the history before 2024-11 (image tables)
> stays as transcribed. Also writes `market/uk_top.json` from SMMT's open
> marque table (every powertrain). See [50-source-uk.md](50-source-uk.md).
> Still by hand: Australia (VFACTS, FCAI's paid report) and Georgia
> (Geostat, quarterly), plus India's semi-automated VAHAN import. *(Georgia
> automated 2026-10-09, Australia checked again and still not automatable —
> next section.)*

## Automated, not new — 🇬🇪 Georgia (2026-10)

> **Status: AUTOMATED (2026-10-09).** The session that set out to add one
> more country (Greece and New Zealand were being handled in parallel)
> first re-checked **🇦🇺 Australia** (≈ 1.2 million new vehicles a year,
> the largest market still entered by hand): the FCAI's monthly release
> gives only the BEV share and growth rates in prose, its tables are images
> without a fuel split, and VFACTS is paid — no free source with counts by
> powertrain ([14](14-data-source-gaps.md#-australia--on-the-gallery-but-no-free-source-to-automate-it)).
> The large-market sweeps above had already exhausted the new candidates,
> so the session automated **Georgia**, the other hand-entered country.
> Geostat's «Automobile» portal reads a public JSON API
> (`autoapi.geostat.ge`, no key, Origin/Referer of the portal) that answers
> GitHub runners; `scripts/fetch_georgia.py` reads the quarter's fuel split
> and reproduces the hand-entered history 2017-Q1 → 2026-Q2 in the same
> columns — 37 of 38 quarters exactly; 2023-Q3 was a transcription
> slip (10 BEV) and was corrected. The scope stays what it always was: every
> vehicle initially registered, all categories, new and imported used (the
> source has no filter for either). Also writes `market/georgia_top.json`
> from Geostat's treemap (brands and models, every powertrain). See
> [52-source-georgia.md](52-source-georgia.md).

## Automated, not new — 🇳🇴 Norway (2026-10)

> **Status: AUTOMATED (2026-10-09).** Not a new country: Norway (130k new cars
> in 2024, 180k in 2025; BEV 96% in 2025) had been on the gallery since the start,
> hand-transcribed from OFV and since 2026-04 filled from ACEA's copy. Since
> the September 2026 release OFV's monthly article carries its fuel, brand
> and model tables as HTML, and OFV publishes an open JSON export (CC BY
> 4.0) with the monthly totals and the year-to-date fuel mix, so
> `scripts/fetch_norway.py` finds the article through the RSS feed, reads
> the fuel table by row label and checks it exactly against the export.
> Also writes `market/norway_top.json` (top-30 brands and models). See
> [54-source-norway.md](54-source-norway.md).
>
> Checked first and rejected in the same session: 🇷🇴 Romania (data.gov.ro
> has only the yearly fleet), 🇧🇪 Belgium (Statbel / mobilit: yearly files, the
> monthly view is interactive only — but the report's source CSVs turned out
> to be on a plain file server: built 2026-10, see below), and SSB table 14020 for Norway (lumps
> all hybrids — a coarser split than the legacy series, not allowed).

## Automated, not new — 🇧🇪 Belgium (2026-10)

Belgium moved from ACEA (Whole monthly, CV quarterly) to the **FPS Mobility's
DIV registration files**. The open-data page's Power BI report "Maandcijfers
van de inschrijvingen" links, on its last page, monthly CSVs on
`datafiles.mobilit.belgium.be/OPENDATA/DGTRSR/MonthlyRegistrations/`
(`YYYYMM_Immatriculations-Inschrijvingen.csv` from 2025-01, plus a 2013–2024
history file; CC0). The web page sits behind a CAPTCHA for scripts, the file
server does not. They are ACEA's source (Whole ~0.4% above ACEA, BEV within
~30 cars) and add `Private`, `Industry` and monthly `Vans` / `HDV` / `Buses`
from 2013. No make/model (no market table), no clean Used. See
[59](59-source-belgium.md).

### 🇮🇸 Iceland — blocked (re-checked 2026-10-15)

Samgöngustofa's statistics site `bifreidatolur.samgongustofa.is`
(Nýskráningar, Lykiltölur, monthly PDFs) is the only free source of monthly
first registrations by fuel. It is unreachable from automation: the sandbox
gets a TLS reset during the handshake (also with `--tlsv1.2`, `--http1.1` and
lowered cipher levels), and a throwaway runner probe on 2026-10-15 timed out
on every URL (the root, each `partial/*.html` page, `robots.txt`) — most
likely the site only answers from Iceland. The site's scripts (via the Web
Archive) load only HTML partials; no data API is visible. Statistics Iceland
(PxWeb) has yearly vehicle tables only, and the trade association BGS sells
the weekly register extracts (subscription). Iceland stays on ACEA. What would
change it: Samgöngustofa opening the site (or an API) to non-Icelandic
networks, or a data agreement.

## Automated, not new — 🇱🇹 Lithuania (2026-10)

> **Status: AUTOMATED (2026-10-09).** Lithuania was an ACEA always-list
> country. Regitra, the register keeper, publishes a yearly XLSX of first
> registrations of M1 by new/used status × fuel field (table 5, from 2024)
> and an open register snapshot with the EU hybrid category and brand/model;
> both answer GitHub's runners (the 2026-09-28 CAPTCHA did not recur).
> `scripts/fetch_lithuania.py` writes `Whole` from 2024-01 (−0.2% against
> ACEA, exact against Regitra's own totals) and adds `Used` — the used-import
> market, 3.6× the new one. The PHEV/HEV split is derived (ACEA's counted
> split, else the snapshot's share). See
> [55-source-lithuania.md](55-source-lithuania.md).
>
> The same session (2026-10-09) probed the other EU registers still on ACEA,
> from GitHub runners; none had a monthly fuel series that could be fetched:
>
> | Country | Probed | Finding |
> |---|---|---|
> | 🇷🇴 Romania | `data.gov.ro` (CKAN), `drpciv.ro` | the API timed out or answered 503; the datasets found are yearly (fleet "parc auto", licences); DRPCIV's site is a script-rendered app with no data files |
> | 🇭🇺 Hungary | `data.gov.hu`, KSH STADAT | the portal timed out; KSH's STADAT transport page answered but was not searched for a monthly table by fuel |
> | 🇭🇷 Croatia | `data.gov.hr` (CVH datasets) | yearly vehicle datasets, the newest for 2022 |
> | 🇸🇮 Slovenia | `podatki.gov.si`, SURS PxWeb | the record-level register extract stopped in 2023 (data protection); SURS's monthly first registrations have no fuel |
> | 🇱🇻 Latvia | `data.gov.lv` (CSDD) | stock snapshots only, the newest 2025-02 — but CSDD's own statistics page has monthly first-registration records: **built 2026-10**, see below |
> | 🇪🇪 Estonia | `avaandmed.eesti.ee` (Transpordiamet "Infoleht") | a monthly XLSX of first and new registrations exists (to 2025-12); **built 2026-10** — see the section below |
> | 🇮🇸 Iceland | `bifreidatolur.samgongustofa.is` | timed out from runners |
> | 🇧🇬 Bulgaria | `data.egov.bg` | 403 (**2026-12 update:** a lead after all; the 2026-12-17 runner probe re-confirmed the block from three networks — see § Leads re-checked 2026-12) |
> | 🇸🇰 Slovakia | `data.gov.sk` | the CKAN API answered an HTML page |

## Automated, not new — 🇱🇻 Latvia (2026-10)

Latvia moved from ACEA (Whole, quarterly CV) to **CSDD**, the register keeper. Its
statistics page (`csdd.lv/transportlidzekli/transportlidzeklu-ikmenesa-dati`) has XLSX
record files of every first registration since 2000 — passenger cars by make, model,
fuel, new/used status and keeper type; lorries and buses by EU category — free, no
login, replaced about ten days after month end. They reproduce ACEA's Latvian series to
the car and add `Private`, `Industry`, `Used`, monthly `Vans` / `HDV` / `Buses` and
brand/model tables. HEV is not reported (full and mild hybrids are filed under their
fuel). See [58](58-source-latvia.md).

Re-check of the remaining ACEA-primary countries in the same round (2026-10-15):

> | Country | Probed | Finding |
> |---|---|---|
> | 🇧🇪 Belgium | FOD Mobiliteit open data (`mobilit.belgium.be`, `data.gov.be`), Statbel, FEBIAC | the record-level yearly files are booked at year end; the monthly figures are interactive Power BI pages; FEBIAC's monthly files are press tables. The FOD site sits behind a bot challenge for scripts. Not monthly machine-readable — but the report's source CSVs sit on a plain file server: built 2026-10, see the Belgium section above. |
> | 🇸🇮 Slovenia | OPSI `prvic-registrirana-vozila-po-mesecih` | publication suspended on data-protection grounds (notice on the dataset); no current files |
> | 🇭🇷 Croatia | `data.gov.hr` (CVH), `cvh.hr` | new/used M1 and the electric/hybrid tables are yearly to 2022; CVH posts yearly PDFs and half-year press figures |
> | 🇷🇴 Romania | `data.gov.ro`, DGPCI portal, APIA | only the yearly fleet ("parc auto", to 2025-12); DGPCI's portal is an app with no statistics files; APIA's monthly releases are PDFs (detail in its paid CarS platform). **Superseded 2026-12:** the PDFs carry year-to-date counts for BEV, plug-in, full and mild hybrids and are read by `scripts/fetch_romania.py` ([68](68-source-romania.md)) |
> | 🇸🇰 Slovakia | `data.slovensko.sk`, ZAP SR | the open-data portal is a script app (no API answer); ZAP's monthly releases are PDFs |
> | 🇧🇬 Bulgaria | `data.egov.bg`, `testdata.egov.bg`, MVR | `data.egov.bg` timed out / 403 from the sandbox; the MVR monthly datasets visible on the test portal stop in 2022; MVR's monthly bulletins are PDFs. **Superseded 2026-12-12:** the production portal carries current MVR monthly datasets, see § Leads re-checked 2026-12 |
> | 🇨🇾 Cyprus | CYSTAT PxWeb API, `data.gov.cy` | monthly registrations as machine-readable PxWeb tables, but only by category and new/used — the energy type is in the monthly PDF release only (and annual tables). The closest miss. |
> | 🇲🇹 Malta | NSO, Transport Malta | NSO publishes quarterly "Motor Vehicles" releases; both sites refuse the sandbox (403 / TLS) |
> | 🇮🇸 Iceland | `bifreidatolur.samgongustofa.is`, Statistics Iceland PxWeb | Samgöngustofa's dashboard still fails TLS from the sandbox (and timed out from runners earlier); Statistics Iceland has only yearly vehicle tables |

## Automated, not new — 🇪🇪 Estonia (2026-10)

Estonia moved from ACEA (Whole, quarterly CV) to **Transpordiamet**'s monthly
«Infoleht» register workbook — free, no login, one XLS/XLSX per month on
`transpordiamet.ee/soidukitega-tehtud-toimingute-statistika`, reachable
from GitHub's runners. It lists every new vehicle with EU category, engine
type, EU hybrid type (from 2021), owner type, make and model, so one file
gives `Whole`, `Private`, `Industry`, `Used`, monthly `Vans` / `HDV` /
`Buses` and the brand/model tables. Whole agrees with ACEA within about
+0.6% overall (2022–2026). ACEA is now only a conditional fallback. See
[57](57-source-estonia.md).

On top of the Latvia re-check table above, Hungary was probed in the same round: no
monthly drivetrain table on KSH, `data.gov.hu` or `kormany.hu` — only green-plate stocks.

## Automated, not new — 🇳🇿 New Zealand (2026-10)

> **Status: AUTOMATED (2026-10-09).** Not a new country: New Zealand had
> been on the gallery since the start, but its fetcher (transport.govt.nz)
> was switched off in 2026-06 when both endpoints went behind Imperva, and
> months were entered by hand. NZTA publishes the Motor Vehicle Register
> itself as open data (an ArcGIS feature service, CC BY 4.0, reloaded
> monthly), reachable from runners; `scripts/fetch_new_zealand.py` asks it
> for grouped counts. With the legacy scope — new **and used-import** light
> vehicles, which the old doc had wrongly called "new" — it reproduces the
> Ray Willis rows to about 1% in every column through 2026-03; the six
> hand-entered months 2026-04..09 ran 5–15% high in petrol and diesel only
> and were rewritten. Since the same PR New Zealand is split into EU-class variants like the other countries — `Whole` (new M1), `Vans` (new N1), `HDV` (new N2+N3), `Used` (used-import M1) — all from the same query; the old light-vehicle series is parked in `data/New Zealand_legacy.csv`. It also writes `market/new_zealand_top.json`. See
> [19-source-new-zealand.md](19-source-new-zealand.md).
> Rejected on the way (same session): Australia (FCAI's VFACTS is paid; the
> parallel session checked it), India (VAHAN still blocks foreign
> connections, see above), South Africa (quarterly, all-vehicle NEV table).
> Still by hand: Australia, Georgia (another session is on it), India.

## Investigated 2026-10 — the rest of the large-market list

The Taiwan session (2026-10-04) re-checked the remaining larger markets
before settling; probes ran from GitHub runners, "desk" is web research only.

| Market (new cars/yr) | Best source | Finding | Verdict |
|---|---|---|---|
| 🇲🇽 Mexico (~1.5M) | INEGI RAIAVL | re-checked: the roster grew to "22 AMIA + 8 non-affiliated companies, 44 brands" (2026 bulletins), but BYD still does not report — the press quotes BYD as an estimate (desk) | shelved, unchanged ([14](14-data-source-gaps.md)) |
| 🇨🇷 Costa Rica (~70k, BEV ≈ 20% in 2026) | Registro Nacional (registrations), MINAE (EV statistics) | the press quotes monthly BEV units and shares from Registro Nacional data, but nothing structured is published: the Registro Nacional's statistics compendium (2025) has only yearly EV plate counts; MINAE's energy site (`energia.minae.go.cr`) does not resolve from runners and `minae.go.cr` answers 403; `registronacional.go.cr` fails TLS; the national portal `datos.go.cr` answers runners but its catalogue was not searched in depth | **no source** — a strong curve, worth a re-check if MINAE or the Registro publish a monthly table ([14](14-data-source-gaps.md)). *2026-12-12: MINAE's PDF now has monthly BEV counts and share (BEV only) — § Leads re-checked 2026-12* |
| 🇵🇭 Philippines (~0.5M) | CAMPI + TMA | the electrified split (HEV / BEV / PHEV) is published monthly, but for member brands only — the press adds "including brands not affiliated with CAMPI" as an estimate (desk) | shelved — completeness |
| 🇰🇿 Kazakhstan (~0.2M) | AKAB / KAU (dealer sales), stat.gov.kz | NEV counts from "official dealers" only, no full fuel split; `data.egov.kz`'s API answers 403 to runners | shelved |
| 🇺🇿 Uzbekistan (~0.4M) | Statistics Agency (stat.uz) | quarterly EV **fleet** totals (122.7k on 2026-07-01), no new-registration flow by fuel (desk) | shelved |
| 🇹🇯 Tajikistan (~64k imported cars in 2025, EV ≈ 22% of H1 2026 imports) | Customs Service (customs.tj), Ministry of Transport | added 2026-11-01 (desk, plus plain requests from the dev box): only press relays of customs import counts — H1 2026 31,900 passenger cars, ≥7,069 electric; no monthly series, no registrations, no new/used split (pre-2013 cars banned only since 2023-10), no hybrid figure, no brand or model data; UN Comtrade empty; figures inconsistent between sources. Details in [14](14-data-source-gaps.md#-tajikistan--customs-import-counts-only-from-the-press-checked-2026-11) | not viable — no monthly series, wrong population |
| 🇬🇹 Guatemala / 🇩🇴 Dominican Republic | SAT / DGII | yearly fleet reports and ad-hoc import figures; no monthly first-registration series by fuel (desk) | shelved. *Guatemala 2026-12-12: SAT now lists monthly import files with fuel type — § Leads re-checked 2026-12* |
| 🇲🇩 Moldova (small) | Public Services Agency open data | the portal's CKAN endpoints guessed (`date.gov.md`, `dataset.gov.md`) answered 404 in 2026-10 — not pursued further (a small, used-import market). Re-checked 2026-12-12: `dataset.gov.md` now answers (HTTP 200); no registration dataset by fuel was looked for, and the stock composition published by the agency is not a new-registration flow | not pursued |
| 🇿🇦 South Africa (~0.5M) | naamsa quarterly NEV table | unchanged (above): quarterly, all-vehicle NEV table, no brand or model by drivetrain | **built 2026-10-14** ([60](60-source-south-africa.md)) |

## Investigated 2026-09 — large markets still missing

The 2026-09 session set out to add the **largest** car market not yet on the
gallery. Probes ran from GitHub runners on 2026-09-24 (the dev sandbox reaches
almost nothing); "desk" means web research only.

| Market (new cars/yr) | Best source | Finding | Verdict |
|---|---|---|---|
| 🇹🇼 Taiwan (~450k) | ~~Highway Bureau statistics site `stat.thb.gov.tw`~~ → **MOTC statistics database `statis.motc.gov.tw`** (the ministry's copy of THB's tables) | THB's own site is still blocked (2026-10-04: Imperva "Error 16" for plain requests, TLS-impersonating clients and a real headless browser alike), but the Ministry's statistics database republishes THB's monthly new registrations by vehicle kind × fuel (table Seq 104, from 2012-01) and × brand (Seq 118), with a JSON endpoint runners reach | **BUILT 2026-10-04** — see below and [49](49-source-taiwan.md) |
| 🇲🇽 Mexico (~1.5M) | INEGI RAIAVL | unchanged — omits BYD ([14](14-data-source-gaps.md)) | shelved |
| 🇷🇺 Russia (~1.5M) | Autostat (MVD/GIBDD data, licensed) | re-checked 2026-09-28: the fuel-split tables are sold per report (3,000–10,000 ₽, also via the Autostat Info reseller); the free part is news prose — a monthly BEV count and a top-10 model list, no split of the total market. Reachable from runners — the obstacle is price, not access. Details in [14](14-data-source-gaps.md#-russia--the-monthly-fuel-split-exists-but-only-for-sale) | shelved |
| 🇻🇳 Vietnam / 🇵🇭 Philippines (~0.5M each) | VAMA / CAMPI+TMA industry releases | member-reported, key EV sellers not in the roster, no free fuel split (desk) | Philippines shelved. **Vietnam built 2026-10** ([64](64-source-vietnam.md)): the two big non-members publish their own monthly figures (VinFast — all electric — and Hyundai Thành Công), and VAMA's member sheet splits BEV and hybrids by model, so VAMA + VinFast + TC reproduces the national total the press quotes; only VAMA's non-member import estimate (~10%) has no fuel split |
| 🇿🇦 South Africa (~0.5M) | naamsa quarterly NEV table | viable (§ South Africa above) but quarterly, all-vehicle NEV table, brand/model not per drivetrain | built 2026-10-14 ([60](60-source-south-africa.md)) |
| 🇷🇸 Serbia (~35k) | data.gov.rs | the national portal's search returns **no MoI registration dataset** (only a municipal bus-fleet list) — the importers' quarterly prose remains the only fuel split (§ Serbia) | unchanged |
| 🇵🇪 Peru (~190k) | ~~datosabiertos.gob.pe~~ → **AAP's public BI-AAP report (SUNARP)** | the open-data portal has nothing usable, but AAP publishes SUNARP first registrations as a public Power BI report whose query API is open — brand × model × body × powertrain, day by day, from 2019-01 | **BUILT 2026-09-28** — see below and [45](45-source-peru.md) |

---

## Shelved — investigated 2026-07, no viable source

Same spirit as [14-data-source-gaps.md](14-data-source-gaps.md); listed here
so the next session doesn't redo the search.

- **🇦🇪🇸🇦 Gulf states (UAE, Saudi Arabia, Qatar, …):** no official monthly
  registration statistics by fuel type anywhere in the public domain. What
  exists is annual/ad-hoc ministry claims (Saudi Ministry of Investment EV
  counts), Dubai RTA EV-fleet totals, and paid market research. Fails
  access + format. Re-check if Saudi GASTAT or UAE MoI start publishing.
- **🇯🇴 Jordan:** the EV story is dramatic (EVs ≈ 55% of vehicle imports) but
  the only recurring numbers are **Zarqa Free Zone customs-clearance figures**
  relayed through press releases — clearances include re-exports, cadence is
  irregular, and there is no structured publication. Clearance ≠ registration;
  shelved.
- **🇪🇬 Egypt:** AMIC (Automotive Marketing Information Council) has exactly
  the right data — and sells it. Paywalled; shelved.
- **🇰🇪 Kenya / 🇪🇹 Ethiopia / 🇳🇬 Nigeria:** registries capture a fuel field
  (Kenya NTSA does), but **no agency publishes a monthly fuel-split series**.
  Kenya's NTSA/KNBS output is totals by vehicle type; Ethiopia — despite the
  most aggressive ICE-import restrictions in Africa — publishes nothing
  machine-readable; Nigeria's NBS is quarterly totals only. Ethiopia is the
  one to re-check periodically, since the policy story will eventually force
  official numbers into the open.

---

## Tier — Western Balkans / former Yugoslavia gap (2026-07)

The gallery covers Croatia, Slovenia and Albania in the region but has a hole
across the rest of former Yugoslavia (Serbia, Bosnia, North Macedonia,
Montenegro, Kosovo). Desk investigation below. Serbia's data model is now
**confirmed from the actual published reports** (see the Serbia subsection); the
other countries remain web-research only — verify machine-access + the
BEV/PHEV/HEV split before building.

**On CEauto (Central European Automotive Report).** It surfaces Balkan car
numbers (e.g. via Best Selling Cars Blog) but is a **paid B2B aggregator**, not
a registry — fails the bar at (a) *secondary source* and (c) *subscription
paywall*, and its public teasers carry only totals + brand ranking, no free
6-way fuel split. **Do not build a fetcher on CEauto.** Its only use is as a
cross-check (the role BSCB played for Albania) and as a pointer to each
country's underlying primary source.

| Country | Best primary source | Cadence | Fuel split | Scope | Verdict |
|---|---|---|---|---|---|
| 🇷🇸 Serbia | **Uvoznici vozila** (importers' assoc.; MoI first-reg data) — "Overview of the New Vehicle Market (M1/N1/L)" | monthly totals; **fuel split only quarterly** | Petrol/Diesel/**Hybrid (combined)**/BEV/Other — *no* PHEV/HEV split (confirmed) | **New only, ACEA-style** | ⭐ **Build candidate #1** — see §Serbia below |
| 🇧🇦 Bosnia | bhas.gov.ba monthly TRANSPORT bulletin (from IDDEEA) | monthly PDF | may lump "alternative fuel" (~3.6%) — **verify granularity** | first-reg **incl. imported used** (Albania-like) | Candidate — verify fuel split |
| 🇲🇰 North Macedonia | stat.gov.mk | thin | thin | — | Weak (≈190 BEV total; signal too small) |
| 🇲🇪 Montenegro | MONSTAT | ~annual | thin | — | Weak |
| 🇽🇰 Kosovo | Kosovo Agency of Statistics | ~annual | thin | — | Weak |
| all (backfill/cross-check) | **Eurostat `road_eqr_carpda`** + **UNECE** road-fleet PX tables | **annual only, ~1yr lag** | motor-energy, ACEA-congruent | new | annual backfill / cross-check, not a monthly primary |

**🇧🇦 Bosnia — findings (2026-07, web-research only).** Primary source is the
**BHAS** monthly *TRANSPORT* statistical bulletin (`bhas.gov.ba`, First Release
series), which draws registered-vehicle data from **IDDEEA** (Agency for
Identification Documents, Registers and Data Exchange). Free HTML/PDF, monthly.
Two open risks before building: (1) the fuel breakdown seen is coarse —
2024 registered-car stock split as **diesel 77.6% / petrol 18.9% / alternative
fuel 3.6%**, i.e. "alternative fuel" is likely a **single lumped bucket** with no
BEV/PHEV/HEV separation → verify the monthly *flow* table is finer before
building; (2) figures are **first registrations incl. imported used** (March-2025
≈ 630 new passenger cars, petrol 52.8% / diesel 35.3% — a used-import-heavy
mix), so Bosnia is Albania-lens, **needs the incl.-imported-used footnote** and
is not ACEA-new-car comparable. Verdict: candidate, but only after confirming the
monthly fuel granularity — could fail the fuel-split bar the way it stands.

**ACEA-consistency caveat (matters for this region).** Only Serbia
(importers' association) and the Eurostat/UNECE annuals are *new-car* series.
The statistical-office / IDDEEA routes (Bosnia, and the same lens we already use
for Albania) count **first registrations including imported used vehicles** —
fine for the gallery's whole-flow view of a used-import-dominated market
(§14 principle), but **not comparable to ACEA new-registration counts** and must
carry a footnote saying so. Mixing the two reproduces the Albania-vs-CEauto
denominator break (~5× on the total, BEV share 9% vs ~50%). Every
incl.-imported-used country therefore needs the standard footnote already
attached to Albania in `footnotes.csv`.

**Order of attack:** Serbia first (biggest market, real industry body,
ACEA-clean, growing EV signal) → Bosnia (only after confirming the bulletin
separates BEV/PHEV/HEV) → skip North Macedonia / Montenegro / Kosovo for now
(EV signal ≈ 0, monthly data too thin — same failure mode as the §14 rejects).

### 🇷🇸 Serbia — verification status (2026-07)

> **Status: DATA MODEL CONFIRMED from published reports; BUILD DEFERRED.** The
> candidate endpoint `uvoznicivozila.rs` was **egress-blocked** in the
> investigating session, so the maintainer pulled three reports manually
> (Q1-2025, H1-2025, H1-2026). Findings below are from those actual reports, not
> speculation. The domains `uvoznicivozila.rs`, `ec.europa.eu`, `w3.unece.org`
> have since been **added to the environment's Custom network allowlist** — a
> *new* session can fetch and probe directly. Build is deferred to that session.

Confirmed against the gallery bar and peer countries:

| Criterion | Status | Finding (from the actual reports) |
|---|---|---|
| (a) Primary / de-facto industry body | ✅ | Serbian Association of Importers of Vehicles & Parts (Uvoznici vozila); source line reads *"Ministry of Internal Affairs of the Republic of Serbia, Cube Team"* → **MoI first-registration** data. Same class as AIVAM / naamsa |
| Scope = new M1 passenger cars | ✅ | "first registrations of **new** passenger vehicles (M1)"; N1 (LCV) and L (moto/moped) reported separately → genuinely ACEA-equivalent, and a multi-variant lead (M1=Whole, N1=Vans, L=2-Wheelers) like Spain |
| BEV separated | ✅ | "Electric" is its own line (H1-2025: 161 = 0.98%) |
| **PHEV vs HEV split** | ❌ **NO — combined** | reported as **"Hybrids (all types)"** in one bucket (H1-2025: 6,039 = 36.66%). No PHEV/HEV separation. ⟹ Serbia is the **Türkiye / Georgia / Colombia / Malaysia pattern**: map to a single 'Hybrid'/HEV column, PHEV stays 0/blank, count within ICE in the BEV/ICE/PHEV trajectory, add the standard combined-hybrid footnote |
| Fuel categories | ✅ (maps cleanly) | Petrol→PETROL, Diesel→DIESEL, Hybrids(all)→HEV(combined), Electric→BEV, Other→OTHERS (LPG/CNG) |
| **Cadence of the fuel split** | ⚠ **QUARTERLY, not monthly** | the *drivetrain* breakdown is published only per **quarter / half-year**. Monthly figures exist but only as **totals in prose** (e.g. "In January 2025, 1,492 passenger cars…"), **not** a monthly fuel split. So Serbia is a **quarterly-fuel-split** source (South-Africa-style cadence), or monthly-total + quarterly-mix |
| (c) Machine-access / format | ⚠ **HTML PROSE ONLY** | **no PDF / Excel / API.** Numbers are embedded in article body text + bullet lists. Fragile: each period is a new article with an **unstable slug** (no stable listing/data endpoint found). A monthly auto-fetcher that guesses URLs will break — needs a news-index crawl or search-driven article discovery, to be worked out with live access |
| (b) Completeness — BYD / Chinese direct imports | ⚠ VERIFY | brand lists seen were Škoda/Toyota/VW/Hyundai/Renault/BMW; confirm BYD/Chinese EVs appear once EV volume grows (the §14 completeness hole) |
| Fuel-split history depth | ⚠ VERIFY | reports show current + prior-year comparison; how far back the quarterly split runs is unknown |

**Captured reference data** (for future cross-check / bootstrap — M1 passenger, first registrations):

| Period | Petrol | Diesel | Hybrids (all) | Electric | Other | Total |
|---|---|---|---|---|---|---|
| H1 2024 | 7,326 | 2,960 | 4,438 | 116 | 318 | 15,158 |
| H1 2025 | 7,836 | 2,105 | 6,039 | 161 | 332 | 16,473 |
| H1 2026 (total only) | — | — | — | — | — | 19,515 |

Monthly M1 totals seen in prose: Jan-2025 1,492 · Feb-2025 1,888 · Mar-2025 2,673 (Q1 6,053); Apr-2025 3,786 (peak, Belgrade Auto Show effect). N1 (LCV) H1-2025 drivetrain: Petrol 299 / Diesel 1,814 / Other 207.

**Consistency verdict.** Serbia is a genuine ACEA-style *national* source (new
M1, industry body, MoI data) and a better ACEA fit than Albania — but **not the
clean monthly full-split source first hoped for**. Two real constraints shape the
build: (1) **combined hybrids** → it joins the Türkiye/Georgia/Colombia/Malaysia
combined-hybrid pattern with the standard footnote (still fully repo-consistent),
and (2) **quarterly fuel split in HTML prose with unstable article URLs** → the
fetcher is closer to a quarterly / manual-cadence parser (South Africa / Türkiye
class) than a monthly API scrape, and article discovery must be solved with live
access. **Next step (new session, domains now allowed):** load the news index,
work out stable article discovery, decide monthly-total-vs-quarterly-mix cadence,
then build `scripts/fetch_serbia.py` + a §-source doc on the Albania/Israel model.

---

## Leads re-checked 2026-11 — Eurostat `road_eqr_carpda` and 🇧🇾 Belarus (#491)

Two leads from comparing our list with another site's (#491). Nothing was
copied from that site (no licence); everything below was checked at the
source on 28 Nov 2026.

**Eurostat `road_eqr_carpda`** (*New passenger cars by type of motor
energy*). Probed: the public dissemination API answers without a key
(`https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/road_eqr_carpda?format=JSON&unit=NR&...`).
Annual, 2013–2025, last updated 6 Oct 2026, so about a year's lag. Energy
codes: `TOTAL`, `PET`, `PET_X_HYB`, `ELC_PET_HYB`, `ELC_PET_PI`, `DIE`,
`DIE_X_HYB`, `ELC_DIE_HYB`, `ELC_DIE_PI`, `ELC`, `HYD_FCELL`, `GAS`, `LPG`,
`REN_OTH`, `OTH`, `ALT`. So it does carry a BEV / PHEV / HEV split. 2025
`ELC` / `TOTAL`, as reported:

| Geo | 2025 BEV | 2025 total | BEV share |
|---|---|---|---|
| Albania | 5,517 | 80,567 | 6.8% |
| Bosnia and Herzegovina | 71 | 9,964 | 0.7% |
| Montenegro | 129 | 7,285 | 1.8% |
| North Macedonia | — | 42,159 | no `ELC` value |
| Serbia | 873 | 52,826 | 1.7% |
| Kosovo | 539 | 39,378 | 1.4% |
| Moldova | 1,990 | 55,095 | 3.6% |

Caveat: "new" follows each country's own definition. Several of these totals
are clearly first registrations including used imports (Albania 80,567 for 2025, close to the
80,739 first registrations incl. used imports in `data/Albania.csv`;
Kosovo is about 86% used imports, per #491; Serbia 52,826 against 16,473 new
cars in H1 2025 from the importers' association, see Serbia above).
So it can serve as an annual cross-check for ACEA countries and a scope-labelled
annual series for the Western Balkans, not a monthly primary and not a
new-car-only series there. Verdict: **lead** for annual cross-checks; not
built.

**🇧🇾 Belarus** (desk research only, not probed from a runner). Monthly
figures exist, but only in press releases and association statements, and
the definitions do not agree:

- BAA (importers' association) via BelTA, 4 Nov 2026: almost 10,000 new
  passenger cars sold in October 2026, about 3,400 of them electric. These
  are sales, not registrations.
- BETA (EV association), via sb.by, 19 Oct 2026 and proinfo.news, 17 Nov 2026:
  traffic-police (GAI) registrations of green-plate cars. 2,665 BEV in October
  2026, 1,295 to 4,911 per month in Jan–Sep 2026. Green plates include PHEV
  and REEV but not parallel hybrids (e.g. Belgee X80). The two articles give
  different September BEV figures (4,227 and 3,198).
- "New" includes private imports under 24 months old at registration, per #491.

Blockers: no table, file or API, only article prose with changing URLs; sales
and registrations mixed; no consistent PHEV split. Verdict: **lead**,
deferred until a published monthly table (BAA or GAI) turns up.

## Alternative axis — variant leads for countries already on the gallery

Leads from the 2026-07 list (originally unverified, training-knowledge level).
Status checked against `data/` on 2026-12-12: the Germany, France, Sweden and
Norway variants have since been built; `UK_Vans` and the Indian two- and
three-wheelers are still open. Confirm the publication + fuel split before
building any of the open ones.

| Variant | Source lead | Status / note |
|---|---|---|
| `Germany_Vans` / `Germany_HDV` / `Germany_Buses` | KBA monthly FZ-series | **Built** — `data/Germany_Vans.csv`, `Germany_HDV.csv`, `Germany_Buses.csv` exist. (The earlier claim here that Germany "has no variants at all" is obsolete.) |
| `UK_Vans` | SMMT monthly LCV registrations | **Open.** Monthly, free; BEV split in prose only, HTML tables are by weight class and top models (checked 2026-12-04 release); HGV/bus only quarterly |
| `France_Vans` / `France_HDV` | SDES / data.gouv.fr (RSVERO-based immatriculations by energy) | **Built** — `data/France_Vans.csv`, `France_HDV.csv` (and `France_Buses.csv`) exist |
| `Sweden_Vans` / `Sweden_HDV` / `Sweden_Buses` | Mobility Sweden monthly press stats | **Built** — `data/Sweden_Vans.csv`, `Sweden_HDV.csv`, `Sweden_Buses.csv` exist |
| `Norway_Vans` | OFV monthly varebil registrations | **Built** — `data/Norway_Vans.csv` exists (with `Norway_HDV.csv`, `Norway_Buses.csv`) |
| `India_2-Wheelers` / `India_3-Wheelers` | Vahan (see above) | **Open.** Same hand-pulled export with a different vehicle-class filter |

## Leads re-checked 2026-12 — Bulgaria, Guatemala, Costa Rica

Desk re-check from the dev box on 2026-12-12 (the Bulgarian and Guatemalan
files themselves could not be downloaded from there — both answered 403 — so
the next step for each is a one-off runner probe). Nothing is built and no
verdict is changed; these are the three entries whose old "no source" reason
no longer holds.

- **🇧🇬 Bulgaria — MVR monthly datasets on `data.egov.bg`.** The aggregator
  registri.bg ([data page](https://registri.bg/en/data/),
  [vehicles page](https://registri.bg/en/registered-vehicles/)) states that it
  builds on МВР's monthly «Регистрирани ППС» datasets on `data.egov.bg`
  (CC BY 4.0): up to 13 tables a month since June 2016, with fleet by category,
  make, model, fuel, age and Euro class plus first registrations (new and
  used, year-to-date in the source) and terminated registrations. This
  replaces the 2026-10 reading that MVR's monthly datasets stop in 2022. Open
  before any build: whether first registrations are cross-tabbed by fuel (or
  only the fleet is), and the new/used flag. Today Bulgaria runs on ACEA.
- **🇬🇹 Guatemala — SAT import files.** The tax authority's page
  [Alza e Importación de Vehículos](https://portal.sat.gob.gt/portal/alza-e-importacion-vehiculos/)
  lists one file per month, `importación_de_vehiculos_YYYY_mes`, from
  2025-01; the newest, November 2026, was added on 2026-12-08. Secondary
  sources describe record-level rows with fuel type, brand, model and model
  year, which would make it a Paraguay-style import series (imports, not
  registrations; no explicit new/used flag, so at best derivable from the model
  year in a used-heavy market). Columns unverified until a file is opened.
- **🇨🇷 Costa Rica — MINAE PDF.** Monthly new electric cars and their share of
  registrations to October 2026, but BEV only and with an unclear denominator;
  details in [14](14-data-source-gaps.md) (Costa Rica section).

### Runner-probe results, 2026-12-17

One-off read-only probes from a throwaway branch (three GitHub-Actions runs;
the branch is deleted afterwards — master's canary workflow is untouched):

- **🇧🇬 Bulgaria — the MVR path is blocked; ACEA stays.** `data.egov.bg`
  answered 403 (Apache) from every network we have: the dev box (AT), a real
  browser session (AT) and GitHub's runners (US Azure). Both open questions
  stay open — whether first registrations are cross-tabbed by fuel, and the
  new/used flag. registri.bg remains an aggregator; it fails the
  original-source criterion. Bulgaria keeps running on ACEA until MVR opens
  the portal to foreign IPs or a Bulgarian egress exists.
- **🇬🇹 Guatemala — verified, buildable.** SAT answers 200 from the runners;
  the Austrian IPs get an explicit geo-block page (the block names the
  country). Category 1683 «Alza de Importación» holds 20 monthly files,
  April 2025 → November 2026, the newest added 2026-12-08. Each ZIP wraps a
  pipe-delimited `web_alz_*.txt`: Pais, Aduana, Fecha de la Poliza, HS-Code,
  Modelo (year), Marca, Linea, CC, Asientos, Puertas, Tonelaje, Distintivo,
  Tipo de Vehiculo, Tipo de Importador and **Tipo Combustible** — so the
  secondary sources were right about the columns. The November 2026 file
  holds 66,873 rows: Gasolina 58,433, Diesel 6,096, **Híbrido 1,611**, Otro
  460, **Eléctrico 272**, Gas Propano 1. MOTO dominates the raw file (40,963)
  and 85 % of importers are OCASIONAL (private) — a used-import market, so a
  Paraguay-style import series fits and the model year gives the new/used
  proxy. Open for the build: the listing shows 20 files (April 2025 →
  November 2026); whether the series reaches 2025-01 behind pagination is
  unverified, so a fetcher should scrape every page. The fetcher must run
  from CI — Austrian IPs are blocked.
- **🇨🇷 Costa Rica — re-verified, still BEV-only.** The MINAE «Datos
  TOTALES-VEs» PDF is live (HTTP 200 from the dev box) and its tables extract
  cleanly with `pdftotext -layout`: monthly BEV counts and the «% REG.»
  share, 2023 → October 2026 (October 2026: 932 vehicles in total, 864 of
  them cars, 24.46 %). No fuel split; the share's denominator is unspecified.
  Unchanged: at best a BEV-versus-rest curve, a maintainer decision.

## Suggested order of attack

The 2026-07 list (Israel → India → Morocco → South Africa) is done or
decided: Israel and India are built, Morocco is shelved. What is left, in
order of value per effort:

1. ~~**South Africa**~~ — built 2026-10 ([60](60-source-south-africa.md)).
2. **Serbia** — solve article discovery on `uvoznicivozila.rs`, then a
   quarterly parser (§ Serbia).
3. **Bosnia** — only if the BHAS monthly table has an electric line.
4. ~~Runner probes of the 2026-12 leads~~ — done 2026-12-17: Bulgaria stays
   blocked (403 from three networks), Guatemala is verified buildable (a
   Paraguay-style import series from CI), Costa Rica stays BEV-only. The
   probe branch is deleted; results in § Leads re-checked 2026-12. Next:
   build Guatemala, or wait for MVR/MINAE.
5. Re-checks when something changes: Morocco (portal credentials), Mexico
   (BYD reporting to INEGI), Costa Rica (a MINAE / Registro Nacional table
   with more than BEV), Russia (a free Autostat table).
