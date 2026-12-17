# 14 · Data source gaps — countries investigated but not (yet) on the gallery

This document records countries we **looked into and decided not to add**, and
*why*. It exists so that a curious reader — or an LLM handed this repo and
asked "why isn't \<country\> on the map? the data clearly exists, \<org\> posts
it every month" — can find the honest answer instead of guessing.

The short version: **the gallery only ingests sources that are (a) direct from
the original registry/agency or its recognised industry body, (b) reasonably
complete for the market, and (c) obtainable without paying or handing over a
personal identity document.** A country can have abundant EV press coverage and
still fail all three. When that happens we leave it off rather than publish a
misleading trajectory.

> **The login bar moved, and this document has not always reflected it.** The
> original rule was "no login-walled portals at all". In practice two countries
> now run on a **free membership account held by the maintainer** — Thailand
> (the TAI/AIU member portal) and Indonesia (GAIKINDO's ProjectSend) — because
> the data exists nowhere else and the credential is free, personal to the
> maintainer, and stored as a GitHub Actions secret. So the operative line
> today is: **a free account is acceptable; paying money or submitting a
> national ID number is not.** Several rejections below (Colombia's RUNT
> portal, Morocco's AIVAM energy split) were made under the older, stricter
> rule and are worth revisiting on that basis — that is a maintainer decision,
> not a settled conclusion.

See also the per-source playbooks for the countries that *did* clear the bar —
there are now 22 of them, indexed in [README.md](README.md). Every gallery
country, documented or not, also has a public source page under `sources/`
generated from these docs.

## What "good enough" means here

A source has to let us build the gallery's standard fuel split — BEV, PHEV,
HEV (where it exists), PETROL, DIESEL, OTHERS (and ETHANOL/FLEXFUEL where
relevant), summing to a TOTAL — for the **whole national market**, monthly or
quarterly. The two failure modes that recur below:

- **Incompleteness.** Industry/manufacturer-association sources only count
  brands that *report* to them. If the dominant EV brand isn't a member (the
  classic case: BYD across Latin America), the BEV figure — the gallery's
  headline metric — is silently a fraction of reality. Registry-based sources
  (every registration, regardless of brand) don't have this problem, but in
  Latin America they're usually paywalled or login-walled.
- **Inaccessibility.** Paywalls, per-download identity/ID-number forms, or
  account-gated dashboards. We won't hand over a national-ID number to pull a
  PDF, and we won't build a pipeline on a login-walled portal.

A secondary aggregator does not fix either problem — it inherits the
completeness of whatever it scraped and adds its own lag/discrepancies.

> **See also:** [33-expansion-candidates.md](33-expansion-candidates.md) — the
> July-2026 investigation into Africa / MENA / Israel / India. Its "Shelved"
> section (Gulf states, Jordan, Egypt, Kenya/Ethiopia/Nigeria) is the same kind
> of record as this file, kept there with the positive candidates for context.

## Latin America (beyond Brazil / Chile / Uruguay)

We have direct, working fetchers for Brazil (ANFAVEA), Chile (ANAC) and
Uruguay (ACAU). The rest of the region was investigated in May 2026 and
shelved; Colombia (ANDI/FENALCO, 2026), Argentina (DNRPA open microdata,
2026-09), Paraguay (customs imports, 2026-10) and Ecuador (SRI invoice
register, 2026-10) have since been solved — their sections below say how.
(Peru was built from AAP's public Power BI report, see
[45-source-peru.md](45-source-peru.md); Costa Rica and Mexico remain open.)

### The zemo-la.com dashboard (regional aggregator) — not used

[zemo-la.com/data/](https://zemo-la.com/data/) is a
pan-Latin-American zero-emission-mobility observatory (the earlier
`/data-dashboard_en` address now answers 404; re-checked 2026-12-12). Tempting as a one-stop
shop, but:

- It's an **embedded Power BI "publish to web" report**
  (`app.powerbi.com/view?r=…`). The only programmatic way in is the Power BI
  `querydata` backend with model GUIDs — brittle and not a sane pipeline base.
- It carries (at most) **BEV and PHEV only**, no full fuel split.
- Its figures show **small discrepancies** against our direct Brazil/Chile/
  Uruguay sources — i.e. it's a secondary aggregation, not ground truth.

Conclusion: a dashboard, not a data source. We always prefer the same national
originals it aggregates from.

### 🇦🇷 Argentina — solved via DNRPA's open microdata (formerly shelved)

**Update (2026-09):** Argentina is now ingested. See
[39-source-argentina.md](39-source-argentina.md) and
`scripts/fetch_argentina.py`. The registry itself — DNRPA, the Justice
Ministry's motor-vehicle registry — publishes **every first registration as
a record** on its free CKAN portal (`datos.jus.gob.ar`, *Inscripciones
iniciales de autos*, monthly, since 2018): no payment, no login, no ID
number, and complete by construction (BYD and every Chinese import are in
it). The records carry no fuel field, so the powertrain is classified from
the model designation, which in Argentina spells it out for almost every
electrified car; the classifier is validated against ACARA's published
electrified totals (BEV exact, HEV/PHEV within 0.4% for H1 2026). That
also answers the "what would change the decision" line below: the free,
machine-readable DNRPA endpoint existed — it had not been looked for.

The previous shelving rationale, kept for the record:

- **Best data:** ACARA / SIOMMA "Informe de Electromovilidad". It's
  **registry-based** (patentamientos via DNRPA), so it's *complete* — BYD and
  other Chinese imports are included (BYD Dolphin Mini + Yuan Pro were ~74% of
  BEVs in Q1 2026). Granularity is the best in the region: BEV / PHEV / HEV /
  **MHEV** broken out separately.
- **Why it's shelved:** the reports are **not freely downloadable**. They are
  paid, and individual PDF downloads require entering a **national ID number
  (DNI)**. Handing over an ID number per download is an instant no for an
  automated, public pipeline. The freely-quoted figures in the press are also
  **quarterly** and cover only the electrified segment (no clean monthly
  petrol/diesel/total).
- **What would change the decision:** a free, machine-readable DNRPA/ACARA
  endpoint (or a monthly combustible breakdown of *total* patentamientos
  without the ID wall).

### 🇵🇾 Paraguay — built from customs imports, not the registry (2026-10)

**Built:** see [47-source-paraguay.md](47-source-paraguay.md). The motor-vehicle
registry (DNRA, judiciary) has a statistics portal by fuel and brand, but it
does not answer from outside Paraguay (connect timeout from GitHub runners,
2026-10-02) and publishes no monthly series; its only open data are yearly
fleet totals without fuel. CADAM, the distributors' chamber, publishes the
electrified import split only in press prose. The customs administration
(DNIT) publishes **every import declaration item** as monthly open data, with
the HS 2017 tariff line (which names the powertrain) and the declared state
new/used — complete by construction (every importer, CADAM member or not).
Paraguay builds no cars, so imports are its market; the series matches
CADAM's yearly electrified imports 2021–2025 within 2–6%. Caveat kept on
the chart: imports, not registrations.
**What would change it:** the DNRA statistics portal becoming reachable with
a monthly first-registration series by fuel — then the registry should
replace customs, as it would for Nepal.

### 🇪🇨 Ecuador — built from the tax authority's new-vehicle register (2026-10)

**Built:** see [48-source-ecuador.md](48-source-ecuador.md). AEADE, the
importers' and assemblers' association, publishes the monthly market as a
PDF bulletin (fuel split for all segments only, with that table only since
2025-05). Its source is the SRI's register of new-vehicle invoices — and the
SRI publishes that register as free record-level open data, one CSV per year
since 2017: every invoiced new vehicle with brand, catalogue description,
class and fuel. Counted once per vehicle it reproduces AEADE's annual market
within 0.2% (2019–2024) and its monthly figures within about 1%, complete by
construction (every brand). SRI has a single hybrid code, so the plug-ins
are split off by a published rule table on the model (as for Argentina);
2025 matches ZEMO's plug-in count within 0.3% and AEADE's yearbook within
5%. Full and mild hybrids stay one figure (`HEV`).
**What would change it:** SRI adding a plug-in flag — then the rule table
could be retired.

### 🇨🇷 Costa Rica — a strong curve, but no published series (checked 2026-10)

Costa Rica is one of Latin America's fastest EV markets — the press reports
battery-electric cars at about 20% of new cars in the first half of 2026,
quoting Registro Nacional (the property registry, where every vehicle is
inscribed) through the environment ministry MINAE. But nothing structured is
published: the Registro Nacional's statistics compendium has yearly EV plate
counts only, MINAE's energy site does not resolve from GitHub runners (and its
main site answers 403), and no monthly new-registration table by fuel was
found. Monthly shares quoted in the press without a total by fuel are the kind
of secondary series the bar excludes. Details: [33](33-expansion-candidates.md)
("Investigated 2026-10").
**What would change it:** MINAE or the Registro Nacional publishing the
monthly inscriptions of new vehicles by fuel (a table, an open dataset, or a
public dashboard whose query API can be read, as for Peru).

**Update 2026-12-12 (partial lead, still not a series by fuel):** MINAE's
main site now serves a PDF, «Vehículos eléctricos 2026»
([minae.go.cr/energia/movilidad sostenible/Datos TOTALES-VEs 41126.pdf](https://www.minae.go.cr/energia/movilidad%20sostenible/Datos%20TOTALES-VEs%2041126.pdf),
HTTP 200 from the dev box), with monthly new electric cars and their share of
registrations from 2023 to October 2026 (October 2026: 864 units, 24.46 %).
It has **no** PHEV, hybrid, petrol or diesel counts, and the denominator of
the «% REG.» column is not stated (all vehicle classes or cars only), so it
could carry at most a BEV-versus-rest curve. Not built; a maintainer decision.

Re-verified 2026-12-17: the PDF's tables extract cleanly with
`pdftotext -layout` — monthly BEV counts and the «% REG.» share, 2023 through
October 2026 (October 2026: 932 vehicles in total, 864 of them cars, 24.46 %).
The fuel split is still missing; the verdict is unchanged.

### 🇲🇽 Mexico — the official monthly registry omits BYD

- **The structured source:** INEGI's **RAIAVL** (Registro Administrativo de la
  Industria Automotriz de Vehículos Ligeros). Monthly, official statistics
  agency, machine-accessible (JSON-stat API / CSV / descarga masiva), with a
  hybrid-and-electric breakdown. On paper, ideal.
- **Why it fails:** RAIAVL is **manufacturer-reported** — its own methodology
  fiche states it integrates "22 AMIA-affiliated companies + 6 non-affiliated
  = 39 brands". The published brand roster includes several Chinese marques
  (Chirey, MG, Great Wall, JAC, JETOUR, Changan, BAIC…) **but not BYD**. BYD
  sells roughly **7 of every 10 EVs in Mexico** and does not report to INEGI,
  so it is absent from both the EV count *and* the total.
  - Cross-check: INEGI RAIAVL EV+PHEV ≈ **30,000** (Jan–Oct 2025) vs. the EV-
    focused EMA barometer's ≈ **96,636** (full-year 2025) and Bloomberg's
    ~100,000 *Chinese* EV+PHEV imports (BYD >80%). The official series is ~⅓
    of reality on the EV segment.
  - Because BYD is missing from numerator *and* denominator, and BYD is a large
    share of BEVs but a small share of the total market, the resulting **BEV
    share would be ~⅓ of the real value** — the gallery's headline curve would
    be wrong. No caveat label rescues that. (Coverage is also eroding: Chirey
    stopped reporting in May 2025, JETOUR in April 2025.)
- **The complete alternative, EMA:** the Electro Movilidad Asociación
  "Barómetro de Electromovilidad" *does* capture BYD and is the realistic total
  EV figure — but it is **quarterly, electrified-segment-only (no petrol/diesel/
  total), and published as a PDF/report**. Pairing EMA's BYD-inclusive EV count
  with INEGI's BYD-excluding total would mix two different universes and
  produce a distorted (even negative) ICE = TOTAL − BEV − PHEV.
- **Net:** there is no single Mexican source that is simultaneously complete
  (incl. BYD), internally consistent (EV and total from one universe), and
  structured. The official monthly one omits the market leader; the complete
  one is quarterly, EV-only, and PDF.
- **Re-checked 2026-10:** RAIAVL now reports "22 AMIA + 8 non-affiliated
  companies, 44 brands" — still without BYD (the press quotes BYD's figures
  as estimates).
- **What would change the decision:** BYD starting to report to INEGI RAIAVL,
  or EMA publishing a machine-readable series that includes a consistent total/
  ICE.

### 🇨🇴 Colombia — solved via ANDI/FENALCO (formerly shelved)

**Update:** Colombia is now ingested. See
[18-source-colombia.md](18-source-colombia.md) and `scripts/fetch_colombia.py`.
The original blockers (below) still apply to ANDEMOS/RUNT directly, but the
joint **ANDI + FENALCO** *Informe del Sector Automotor* PDF — published monthly
by ANDI and sourced from the same RUNT registry — is a free, downloadable
workaround. (Since September 2026 the Cámara Automotriz page lists only
year-end reports, so the fetcher reads each month's PDF from its
`andi.com.co/Uploads/` address instead; FENALCO's own monthly index is
login-walled. See [18-source-colombia.md](18-source-colombia.md).) We accept its narrower granularity: PHEV and
HEV are reported as a **single combined "híbridos" bucket** (handled with the
Türkiye/Georgia *single Hybrid bucket* convention — see
[09-glossary.md § Variant definitions](09-glossary.md)).

The previous shelving rationale, kept for the record:

- **Best data, conceptually:** ANDEMOS, based on **RUNT** (Registro Único
  Nacional de Tránsito — the official registry, so complete). Monthly, with
  BEV / PHEV / HEV split.
- **Why ANDEMOS directly is unworkable:** ANDEMOS surfaces the data through
  **embedded Google Looker Studio dashboards** (no clean download/API on the
  public pages), and the underlying RUNT portal is **account-gated**.
  Note two things have changed since this was written: Albania proved a public
  Looker Studio report *can* be driven (headless Chromium intercepting the
  report's own `batchedDataV2` calls — see
  [27-source-albania.md](27-source-albania.md)), and a free account is no
  longer an automatic disqualifier (see the note at the top). Neither has been
  re-tried against ANDEMOS/RUNT; the ANDI/FENALCO PDF works and there has been
  no reason to.
- **What would change the decision again:** a free, machine-readable
  ANDEMOS/RUNT export (CSV/API) without the login wall — at which point we
  could replace the ANDI/FENALCO PDF parser with a clean API call **and**
  recover the PHEV/HEV split.

## Africa (used-import markets)

South Africa (built 2026-10, see below) is the only sub-Saharan country on
the gallery; for the rest of the region the reasons are structural, not
incidental. Three features recur and each one collides with a different
gallery assumption:

- **Used-import dominance.** Most African car markets are 70–90% *used*
  imports (Ethiopia ~85%, ~90% of those Toyotas). The gallery models the
  **flow of new registrations** as an organic S-curve; a market whose flow
  is second-hand imports is a *different population* (only the Netherlands
  `Used` variant touches this) and its BEV share moves for import-policy
  reasons, not domestic adoption.
- **No registration-statistics agency.** There is rarely a KBA/ACEA-style
  body publishing a monthly registration series with a fuel split. What
  exists is customs trade data (by HS code) and occasional ministry *stock*
  estimates — not a clean monthly flow.
- **Fragmented, unverified data.** Headline EV numbers routinely disagree by
  multiples between the national ministry and outside trackers, so even when
  a number exists it often can't be trusted as ground truth.

The two markets that *did* have an industry-association series were
**South Africa** (naamsa — **built 2026-10**,
[60](60-source-south-africa.md); correction to the earlier note here: the
drivetrain split is *quarterly* and for the *whole* new-vehicle market, not
monthly and not passenger cars — the monthly releases carry totals only) and **Morocco** (AIVAM — a monthly series exists, but the
energy split sits behind a login on `statistique.aivam.ma`; shelved under the
old no-login rule, so worth a second look now that Thailand and Indonesia set
the free-account precedent). Kenya, Nigeria and Egypt have manufacturer/importer associations but
no freely machine-readable fuel-split series.

### 🇪🇹 Ethiopia — a 100% EV import *mandate*, but the signal is a policy step over a used-import market, not an adoption curve

Ethiopia is the one African market people ask about, because in January 2024
it became the first country in the world to **ban the import of
internal-combustion passenger vehicles** (extended in 2025 to SKD/CKD kits
and, in stages, to commercial vehicles). "Ethiopia is going 100% electric"
is the headline. It still fails the gallery's bar, for four compounding
reasons:

- **The market is used imports, so "new registrations" is the wrong lens.**
  ~85% of vehicle imports are second-hand, ~90% of those Toyotas; genuine
  new-car sales are a rounding error (excise up to 100% on >1,800 cc under
  Proclamation 1287/2023, plus 15% VAT and surcharges push a new car's
  landed cost past 5× its import value). The meaningful quantity for Ethiopia
  is the BEV share of *all vehicle imports* (new **and** used together) — a
  different population from every other country in the gallery.
- **It's a policy step, not an organic transition.** The import ban forces
  the BEV share of incoming vehicles toward 100% by decree, independent of
  demand. The Weibull/logistic model describes *organic* S-curves; a
  mandated step-change either fits degenerately or breaks (the mirror image
  of the Japan/Croatia "no transition" breakdown).
- **Too little post-ban history.** Meaningful data only starts ~2023/24, so
  there are ~2 years of a step — nowhere near enough shape for a stable fit.
- **The data is fragmented and unverified.** There is no monthly
  registration series with a fuel split. The candidate sources are:
  - **Ethiopian Customs Commission (ERCA)** — the trade portal
    (`customs.erca.gov.et/trade/`) would carry HS-8703 imports (the Nepal
    pattern), but its machine-accessibility is unproven and the prevalence of
    third-party customs-data resellers (Volza, TradeInt) suggests there is no
    clean public export. It would also inherit the **same HS-8703.80
    electric-code granularity problem documented for Nepal** ([32-source-nepal.md
    § 7](32-source-nepal.md)).
  - **Ministry of Transport & Logistics** — publishes only coarse
    *cumulative stock* estimates, and they conflict badly: the ministry has
    cited ~100,000 EVs while the US ITA estimates ~30,000 — a 3× disagreement
    in the headline number.

- **Re-checked 2026-10-14 (from the shared box, not a runner):** the
  `.gov.et` hosts (motl, ecc, customs.erca, statsethiopia, fta, aatb,
  data.gov.et) did not connect; `ess.gov.et` and `mofed.gov.et` answer but
  publish no vehicle statistics. Monthly HS-8703.80 import values exist only
  at paid resellers (ExportGenius); JICA's 2026 study uses monthly customs
  data it does not publish. Verdict unchanged.
- **What would change the decision:** a free, machine-readable **ERCA monthly
  import export with a BEV/ICE split** *and* enough post-ban history to fit.
  Even then Ethiopia would be a documented special case — a policy-driven
  *import flow* (new+used), explicitly flagged as a mandate, not a modelled
  organic transition.

## 🇷🇺 Russia — the monthly fuel split exists, but only for sale

Investigated 2026-09-28 (the maintainer's preferred candidate for the next
country; Peru was built instead — [45](45-source-peru.md)). Russia has no
public registry dataset: the MVD/GIBDD registration data reaches the public
only through **Autostat** (autostat.ru), a private analytics agency that
licenses it, and resellers of Autostat's tables such as **Autostat Info**
(avtostat-info.ru).

- **What is free:** Autostat's news items and their press echo — a monthly
  count of new BEVs registered (August 2026: 2,216) with a top-5 to top-10
  model list, and, in *separate* articles, the total new passenger-car
  market. No petrol / diesel / hybrid split of that total, no PHEV series, no
  complete brand or model table. Hand-assembling BEV ÷ TOTAL from two press
  articles a month is exactly the kind of secondary, prose-scraped series the
  bar excludes (see the Serbia and CEauto notes in
  [33](33-expansion-candidates.md)).
- **What has the data:** Autostat's and Autostat Info's monthly reports and
  Excel tables ("Регистрации новых легковых автомобилей", by brand, model,
  region and engine type) — **3,000–10,000 ₽ per report**. Fails (c).
- **Access is not the obstacle — price is.** `autostat.ru` and
  `avtostat-info.ru` answer normally from GitHub runners (checked 2026-09-28;
  `autostat.ru` only 403s the dev sandbox). There is no official alternative:
  Rosstat/EMISS publish the fleet stock by engine type only annually, and the
  AEB's monthly sales release is brand totals without a fuel split.
- **What would change the decision:** a free, machine-readable Autostat (or
  MVD) table with new registrations by engine type — or a maintainer decision
  to pay for the monthly Autostat table, which would also need a licence that
  allows republishing the derived series.

## 🇹🇯 Tajikistan — customs import counts only, from the press (checked 2026-11)

Checked 2026-11-01 as desk research plus plain requests from the dev box (not
from GitHub runners), after a follower suggested the country. The EV story is
real — electric cars are about 22% of H1 2026 passenger-car imports and are
exempt from customs duties — but everything published is an **import count
relayed by the press**. There is no registry series, and nothing monthly by
fuel.

- **Only press relays of customs figures.** H1 2026: about 31,900 passenger
  cars imported ($350.3M, +5.6%), at least 7,069 of them electric (22.2%),
  6,875 from China ([Asia-Plus, 2026-07-31](https://asiaplus.news/en/2026/07/31/nearly-32-thousand-cars-in-half-a-year-where-does-tajikistan-import-them-from/);
  the full text is subscriber-only, the figures are repeated by
  [MOFCOM](https://www.mofcom.gov.cn/zwjg/jmxw/oy/art/2026/art_e50c95e967024dc8bd4d5cf944664815.html)
  and in the [Russian original](https://asiaplus.news/2026/08/02/pochti-32-tysyachi-avtomobilej-za-polgoda-otkuda-tadzhikistan-ih-vvozit/)).
  FY 2025: 63,961 passenger cars ($684.9M) against 47,294 in 2024, but the
  customs chief did not give the number of electric cars
  ([Asia-Plus, 2026-03-06](https://asiaplus.news/en/2026/03/06/from-which-countries-cars-are-imported-into-to-tajikistan/)).
  The only electric counts are 17,695 (2024) and 12,821 (Jan–May 2025), via
  [Avesta, 2025-07-17](https://en.avesta.tj/2025/07/17/tajikistan-is-actively-implementing-a-program-for-the-development-of-electric-transport/),
  and the climate-adaptation dashboard's indicator
  [VI.9](https://climate.stat.tj/indicator/VI.9) (20,489 for 2025, from a
  Transport Ministry / Customs form; its 2021–2023 values are flagged "test"
  and the page says "unofficial — test data").
- **No registry data, no monthly series.** The Customs Service's statistics
  page ([customs.tj](https://customs.tj/index.php/2020-10-11-20-11-15/2018-06-14-07-44-16)) lists
  "Statistics of foreign trade" and "Express information on export and import
  of essential goods", but no machine-readable passenger-car table by fuel
  was found, and the site is slow enough to time out. The Agency on
  Statistics' [analytical tables](https://www.stat.tj/en/analytical-tables/)
  carry imports by product **yearly** (1993–2025). UN Comtrade has no
  Tajikistan data by month (empty for 2023-01 … 2025-02, checked
  2026-11-01). No traffic-police first-registration statistics were found.
- **No new/used split.** The flow includes used cars: Tajikistan imported
  more than 36,000 pre-2013 cars in H1 2023 alone, and only banned imports of
  cars built before 2013 from 2023-10-02 ([Asia-Plus, 2023-08-11](https://asiaplus.news/en/2023/08/11/customs-service-the-ban-on-the-import-of-old-cars-will-take-effect-in-tajikistan-from-october-2/)).
  In H1 2026 South Korea, Japan, Germany and the US — typical used-car
  suppliers — still account for 22,000 of 31,900 units. No official used share
  exists, so the series would fall under principle 4 below (and the Africa
  notes above): a mostly import-driven flow, not a new-registration S-curve.
- **No hybrid figure.** Only electric vehicles are broken out. HEV and PHEV
  imports (likely large, given the Japanese and Korean origin) are not
  published, so petrol and diesel could not be derived either.
- **The figures don't line up.** Jan–May 2025 had 12,821 electric imports,
  yet H1 2026 shows 7,069 — a real drop (tax relief now covers only vehicles
  under a year old) or a different definition: the ministry's "electric
  vehicles" include buses and trolleybuses, and the customs number is for
  passenger cars. The origin mix differs too: FY 2025 is quoted as China 28%,
  Russia 26.7%, Kazakhstan 13.3% (South Korea 2.4%), H1 2026 as South Korea
  35%, China 29%. No brand or model data was found.

**What would change it:** the Customs Service or the Ministry of Transport
publishing a monthly table of passenger-car imports by fuel (BEV, PHEV, HEV,
petrol, diesel) *with a new/used flag* — or traffic-police first-registration
data by fuel — in a downloadable form. Until then the yearly import count is a
cross-check, not a series.

## 🇦🇺 Australia — on the gallery, but no free source to automate it

Checked 2026-10-09, looking for a fetcher to replace the hand-entered
`data/Australia.csv` (VFACTS, monthly, with Tesla/Polestar from the EV
Council). Australia stays on the gallery; only the automation fails.

- **FCAI media release** (`fcai.com.au`, one WordPress post a month, readable
  through the site's public REST API `/wp-json/wp/v2/posts?categories=8`,
  no key). The text gives the market total, the battery-electric share "from
  all sources" (September 2026: 24.2%) and growth rates for PHEV, HEV,
  petrol and diesel — **percentages, no counts**. The tables in the post are
  **images** (sales by class, top-10 brands, top-10 models, sales by state);
  none of them is a fuel-type table, in any of the 2024–2026 releases.
  Reconstructing counts from "PHEV +122.7% on a year earlier" chains
  rounding errors month after month and is not a source.
- **VFACTS itself** (counts by powertrain, brand, model) is the FCAI's paid
  report. Fails (c).
- **No official alternative:** the ABS stopped its monthly new-vehicle sales
  series in 2017; the Motor Vehicle Census is an annual fleet count.
  `electricvehiclecouncil.com.au` (Tesla and Polestar, which do not report to
  VFACTS) does not answer the dev sandbox and publishes EV counts only.
- **What would change the decision:** the FCAI publishing its fuel-type
  table as text or a spreadsheet in the monthly post, or a state-level open
  registration dataset with fuel type for every state.

## 🇻🇳 Vietnam — no registration data, so the series counts sales (built 2026-10)

The traffic police (CSGT) publish new registrations only as half-year and year
totals in press conferences — no month, fuel or brand — and csgt.vn does not
answer GitHub's runners. The association VAMA covers only its members, and the
market's biggest seller, VinFast (all electric), is not one. The gap closes
because the two big non-members publish their own monthly figures (VinFast's
delivery release, TC Group's Hyundai table) and VAMA estimates the remaining
imports: the three together are exactly the national total the press quotes
every month. The price: the series counts **sales, not registrations** (VinFast
counts deliveries, which run ahead of registrations), and VAMA's ~10% of
non-member imports carries no fuel split (OTHERS). Built as
[64-source-vietnam.md](64-source-vietnam.md); the police figures are kept by hand
as a cross-check (`checks/vietnam_reference.csv`).

## General principle (for the LLM being asked "why isn't X on the map?")

If someone points at one of these countries and says "but the data exists,
\<org\> posts it monthly" — the data usually *does* exist, but it fails one of:

1. **Completeness** — the freely-available source omits a dominant brand
   (BYD is the recurring culprit in LatAm), so the BEV share would be wrong.
2. **Access** — it's paywalled, ID-gated (the ACARA electromobility report),
   or login-walled (Colombia/RUNT). Check for the registry's own open-data
   portal before concluding: Argentina's DNRPA publishes record-level
   registrations for free and is how Argentina got on the map.
3. **Format/consistency** — only an aggregated dashboard (Power BI / Looker)
   with no full fuel split, or an EV-only segment with no total to compute ICE.
4. **Wrong population / not an organic transition** — the market's *flow* is
   used imports rather than new registrations (much of Africa), or the BEV
   share is moving by government mandate (Ethiopia's ICE import ban) rather
   than organic adoption, so even complete, accessible data doesn't describe
   the S-curve the model is built for — and often there isn't yet enough of
   it to fit anything stable.

The gallery deliberately omits a country rather than publish a trajectory it
knows is incomplete or misleading. If a better source appears (free, direct,
complete, machine-readable) **and** the market fits the new-registration,
organic-transition frame, adding the country is a small job — it follows the
same fetcher + `render-country.yml` + manifest pattern as every other
database-fed country.
