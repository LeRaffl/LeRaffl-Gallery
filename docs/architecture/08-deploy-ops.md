# 08 · Deploy and Ops

Operational runbook. How to deploy, how to trigger, how to debug. Commands you can copy.

## Quick reference

| Task | Command | Section |
|---|---|---|
| Deploy worker code change | Push to `master` (Workers Builds auto-deploys); fallback `cd worker && npx wrangler@latest deploy` | [§ 8.1](#81-deploy-the-worker) |
| Re-render one country | Actions tab → "Render country charts" → Run workflow | [§ 8.2](#82-trigger-a-country-render) |
| Add a new country | Extract CSV, push, run render | [§ 8.3](#83-add-a-new-country) |
| Rotate the Worker's PAT | Edit PAT in GitHub, re-`wrangler secret put` (or re-set in Workers Builds env) | [§ 8.4](#84-rotate-secrets) |
| Merge a public submission | Review PR diff, click Merge, then [§ 8.2](#82-trigger-a-country-render) | [§ 8.5](#85-process-a-submission-pr) |
| Hide spam feedback | Add `hidden` label to the issue | [§ 8.6](#86-moderate-feedback) |
| Bulk-render all countries | Loop through countries calling [§ 8.2](#82-trigger-a-country-render) one at a time | [§ 8.7](#87-bulk-rerender) |
| Debug Worker errors | Cloudflare dashboard → Workers → Tail logs | [§ 8.8](#88-debugging) |
| Indonesia table shows ~5y 20→80 again | Frontend + backend recovery both already in place — see § "Indonesia v1=0 corruption" | [§ 8.8](#indonesia-v10-corruption) |
| Manually snapshot Builder curves | Actions tab → "Snapshot Builder curves" → Run workflow | [§ 8.9](#89-snapshot-builder-curves) |
| Look up when a country fetcher next runs | Cron schedule overview | [§ 8.11](#811-cron-schedule-overview) |
| Preview or understand the monthly release note | `python3 scripts/build_release_note.py --month YYYY-MM` | [§ 8.13](#813-monthly-release-note) |

## 8.1 Deploy the Worker

### Default path — Workers Builds (auto-deploy from Git)

The Cloudflare Worker is linked to this repository via **Workers Builds** (Cloudflare → Workers → `leraffl-gallery-feedback` → Settings → Builds → "Connect to Git"). Any push to `master` that touches the `worker/` subdirectory triggers a Cloudflare build that runs `npx wrangler deploy` from the repo root (build config: `Root directory = worker`, `Deploy command = npx wrangler deploy`, `Branch = master`). No local CLI step needed for the day-to-day case.

Required when **any** of these change:
- `worker/index.js`
- `worker/wrangler.toml` (compat date, KV bindings, account_id, vars)

**What you should see** in Cloudflare dashboard → Workers & Pages → `leraffl-gallery-feedback` → Builds:
- A "Building" row appears within ~30 s of the push
- Logs show `npx wrangler deploy` running, KV/var bindings being read, upload + deploy completing in ~10–15 s
- Final state: `Success`, with the deployed version pinned to the commit SHA

If the build fails:
- **Auth-side**: re-link the GitHub integration (the dashboard surfaces a "Reconnect" button); see the [Cloudflare Workers Builds docs](https://developers.cloudflare.com/workers/ci-cd/builds/) for the OAuth flow.
- **Build-side**: same diagnostics as a local `wrangler deploy` failure (compat date, KV binding name mismatch, missing secret).
- **Fallback**: deploy manually from the maintainer's Mac with the command below — Workers Builds is convenience, not load-bearing.

### Fallback path — manual deploy from the maintainer's Mac

Still required if Workers Builds is unavailable (CI outage, GitHub integration revoked, hotfix-out-of-band):

```bash
cd /Users/leraffl/Projects/GitHub/LeRaffl-Gallery/worker
npx wrangler@latest deploy
```

**What you should see:**
```
Total Upload: ~20 KiB / gzip: ~6 KiB
Your Worker has access to the following bindings:
  env.RATE_KV       (...)        KV Namespace
  env.GITHUB_OWNER  ("leraffl")  Environment Variable
  env.GITHUB_REPO   ("leraffl-gallery")  Environment Variable
Uploaded leraffl-gallery-feedback (~10 sec)
Deployed leraffl-gallery-feedback triggers (~5 sec)
  https://leraffl-gallery-feedback.xgwvfz7nrb.workers.dev
```

If wrangler prompts about a config diff between local and remote, **say no** and reconcile the diff first (usually means someone tweaked the worker via the Cloudflare dashboard; pull those settings into `wrangler.toml`).

> **Secrets are not auto-deployed.** Workers Builds only ships the code + `wrangler.toml`. The `GITHUB_TOKEN` secret lives in the Worker's runtime environment (set out-of-band via `wrangler secret put` or the dashboard) and is **not** read from the repository. See § 8.4 to rotate.

## 8.2 Trigger a country render

Required after:
- Merging a public submission PR
- Pushing new data via local R / direct CSV edit
- Any change to `R/*.R` that affects rendered output

Steps:
1. Open <https://github.com/LeRaffl/LeRaffl-Gallery/actions/workflows/render-country.yml>
2. Click "Run workflow" (top-right)
3. Pick branch `master`
4. Fill `country` (e.g. `Germany`) and `variant` (default `Whole`)
5. Click "Run workflow"

The action takes 30–120 s and commits four PNGs + params/weights row update + posts files + `bands/<slug>.json` (uncertainty bands for the frontend, a few seconds of the run; [44](44-uncertainty-bands.md)). It then dispatches the Build-manifest action explicitly, because workflow commits made with `GITHUB_TOKEN` do not fan out into another push-triggered workflow. Build manifest in turn dispatches Build source pages once its own commit has landed (master only), so the country briefs and source pages show the new month without waiting for the 04:37 UTC run. Build source pages ends by dispatching `deploy-site.yml`, which publishes the site ([02 § 2.8](02-components.md#28-github-pages)).

**You can also trigger via gh CLI:**
```bash
gh workflow run render-country.yml -f country=Germany -f variant=Whole
gh run watch  # follow the latest run
```

## 8.3 Add a new country

**The complete checklist is [42-adding-a-country.md](42-adding-a-country.md)** —
eleven phases from the first probe to the first render, each step naming the
file it touches. `scripts/check_country_integration.py` verifies the result
(CI: `check-country-integration.yml` on every PR). The steps people forget,
in short:

1. **Builder groups** — add the country to its region group in *both*
   `BUILDER_GROUPS` (`index.html`) and `GROUPS_STATIC`
   (`scripts/snapshot_builder.py`); ask the owner when no group fits.
2. **History** — dispatch `snapshot-builder.yml` on the PR branch with
   `backtest_only = true`, so the country is fitted into every past month and
   the Time-lapse series and GIFs include it before merge (§ 8.9). A country
   whose existing series was **redefined** (same file, new scope) also needs
   `refit = "<Country>|<Variant>"` — the backtest never re-fits a known key.
3. **Flag file name** — `assets/flags/<slug>.png` with the slug exactly as
   `R/render_country.R` builds it (`hong_kong`, not `hongkong`).
4. **Schedule labels** — `FLAG`/`LABEL` in `R/render_schedule.R`, keyed by the
   workflow slug (`fetch-hong-kong.yml` → `hong-kong`).
5. After merge, § 8.2 to render.

## 8.11 Cron schedule overview

Every scheduled GitHub Action in the repo, in one place. All times are UTC (GitHub Actions crons don't honour timezones). All schedules are best-effort — GitHub delayed scheduled runs by a median of 5.6 hours in 2026-10/11 and drops some slots outright (§ 8.12) — and every workflow also exposes a `workflow_dispatch` trigger for manual runs from the Actions UI.

### Country data-fetch actions

These are the workflows that pull the previous month's data from each national source and commit the resulting CSV change. Each one self-throttles by re-reading the latest period from the target CSV before any HTTP work, so most invocations on empty days are free (no commit, no render trigger, no downstream fan-out).

| Workflow | Human reading | Source | Country / variant scope | Self-throttle |
|---|---|---|---|---|
| [`fetch-acea.yml`](../../.github/workflows/fetch-acea.yml) | 08:40 UTC, 16th → EOM | ACEA monthly PDF press release | Always-list (10): Bulgaria, Croatia, Cyprus, Czechia, Hungary, Iceland, Malta, Romania, Slovakia, Slovenia. Conditional-list: Lithuania (Regitra fetcher, [55](55-source-lithuania.md)), Latvia (CSDD fetcher, [58](58-source-latvia.md)), Estonia (Transpordiamet fetcher, [57](57-source-estonia.md)), Belgium (DIV fetcher, [59](59-source-belgium.md)), Luxembourg, Norway, Poland (PZPM fallback), Greece (SEAA fallback) — written only if no row exists or its source is exactly `ACEA`, or `Regitra (provisional)`; on a Greek `SEAA` row ACEA only replaces HEV/PETROL/DIESEL (`scripts/acea_split.py`, [53](53-source-greece.md) §3) | `max(period)` across always-list ≥ target. A release that isn't out yet (404, 403, HTML page as HTTP 200) is a green no-op until the 28th of the following month; red from then on, or (while waiting) when the month before the target never landed ([05-flows.md § Flow K](05-flows.md#flow-k--acea-ingest), #244). `scripts/test_fetch_acea.py` gates the fetch |
| [`fetch-acea-cv.yml`](../../.github/workflows/fetch-acea-cv.yml) | 10:15 UTC — 18th-31st Jan (FY), 15th-30th Apr (Q1), 20th Jul-10th Aug (H1), 20th-31st Oct (Q1-Q3) | ACEA's quarterly-cumulative Commercial Vehicle PDF press releases ([38-source-acea-cv.md](38-source-acea-cv.md)) | `Vans` + `HDV` + `Buses` for a maintainer-curated roster (not fetch-acea.yml's list — see 38-source-acea-cv.md § 1a); conditional per (country, variant, period) row — skips any file whose existing source isn't `ACEA`. Reconstructs genuine Q1/Q2/Q3/Q4 rows from ACEA's cumulative checkpoints, yearly fallback only with no quarterly baseline yet | sentinel file (`already_have_checkpoint()`) already has this checkpoint's quarter (or a yearly row) recorded. Any HTTP error on a candidate URL (404, 520, …) moves on to the next one; none found is a green no-op ([38](38-source-acea-cv.md) §6). `scripts/test_fetch_acea_cv.py` gates the fetch |
| [`fetch-albania.yml`](../../.github/workflows/fetch-albania.yml) | 07:00 UTC, 10th → 28th | DPSHTRR Open Data via its public Looker Studio report (headless Chromium) | `Whole` + `HDV` + `Buses` + `2-Wheelers` — first registrations, new **and** imported used | change-gated commit |
| [`fetch-argentina.yml`](../../.github/workflows/fetch-argentina.yml) | 15:15 UTC, 8th → 25th | DNRPA «Inscripciones iniciales» open microdata (`datos.jus.gob.ar` CKAN; yearly zips + newest-month CSV) — powertrain classified from the model designation ([39](39-source-argentina.md)) | `Whole` (≈M1) + `Private` + `Industry` (rendered) + `Pickups` (data only, never rendered) — one download, every variant | every CSV already has the target month from `DNRPA` → no HTTP; otherwise one CKAN metadata call, and the ~100 MB of yearly zips are only downloaded once the month's CSV is listed or the year's zip was refreshed after the month ended (`month_listed()`) |
| [`fetch-austria.yml`](../../.github/workflows/fetch-austria.yml) | 09:25 UTC, 8th → 22nd | Statistik Austria DE2/DE3 `.ods` (+ `market/austria_top.json` from DE2 Tabelle 7/14) (via the Cloudflare Worker relay — the source blocks datacenter IPs) | `Whole` + `HDV` + `Vans` | per-variant early-exit |
| [`fetch-brazil.yml`](../../.github/workflows/fetch-brazil.yml) | 08:50 UTC, 10th | ANFAVEA Central de Dados (admin-ajax query) | `Whole` (cars + light commercials) | change-gated commit |
| [`fetch-canada.yml`](../../.github/workflows/fetch-canada.yml) | 06:40 UTC, 8th → 20th of Mar/Jun/Sep/Dec | StatCan WDS cube 20-10-0025 | `Whole` (EU M1) + `Pickups` + `Vans` | change-gated commit (always re-fetches latest N quarters) |
| [`fetch-chile.yml`](../../.github/workflows/fetch-chile.yml) | 08:20 UTC, 14th → EOM | ANAC (Mercado Automotor + Cero y Bajas Emisiones PDFs) | `Whole` | no month missing in `Chile.csv` up to the previous one (`months_to_fetch`) |
| [`fetch-china.yml`](../../.github/workflows/fetch-china.yml) | 11:00 UTC, 1st → 20th | CPCA monthly market analysis (article + OCR of the NEV slide) | `Whole` (retail) + `Wholesale` to a separate CSV | `latest_period` of both CSVs ≥ target |
| [`fetch-colombia.yml`](../../.github/workflows/fetch-colombia.yml) | 07:30 UTC, 5th → 25th | ANDI/FENALCO Boletín PDF (datos RUNT) — page listing, else the month's `/Uploads/` URL rebuilt (see [18](18-source-colombia.md)) | `Whole` — single combined Hybrid bucket | `latest_period(Colombia.csv) ≥ target` |
| [`fetch-greece.yml`](../../.github/workflows/fetch-greece.yml) | 11:55 UTC, 8th → EOM | SEAA registration statistics (`seaa.gr`, files found via the WordPress media API: `comp.xlsx`, `BEV.pdf`/`PHEV.pdf`, press release) + `market/greece_top.json` | `Whole` | every month from the newest SEAA row to last month, plus any row still `ACEA` or provisional; `concurrency: fetch-greece` |
| [`fetch-romania.yml`](../../.github/workflows/fetch-romania.yml) | 12:40 UTC, 2nd → 22nd | APIA monthly press release (PDF, ~1 MB) + store `data/raw/romania/apia.csv` | `Whole` | every release up to last month stored → no HTTP |
| [`fetch-czechia.yml`](../../.github/workflows/fetch-czechia.yml) | 05:25 & 13:25 UTC, 1st → 8th; 09:25 UTC, 9th → 20th | RSV vehicle register open data (`download.dataovozidlech.cz`, record level, streamed 1–2 h) + `market/czechia_top.json` / `czechia_used_top.json` | `Whole` + `Used` + `Vans` + `HDV` + `Buses` | header probe: extract date → every CSV already has its complete month; `concurrency: fetch-czechia` |
| [`fetch-lithuania.yml`](../../.github/workflows/fetch-lithuania.yml) | 06:35 UTC, daily | Regitra register statistics (table 5 + monthly totals, ~40 KB) + open register snapshot (167 MB zip, only when its date changes) + `market/lithuania_top.json` / `lithuania_used_top.json` / `lithuania_fleet.json` | `Whole` + `Used` | target month a final `Regitra` row in both CSVs and no `Regitra (provisional)` row left → exit without HTTP; `concurrency: fetch-lithuania` |
| [`fetch-belgium.yml`](../../.github/workflows/fetch-belgium.yml) | 17:10 UTC, 2nd → 20th | DIV monthly CSVs (~220 KB each; the 28 MB history file only on backfill), probed forward by file name until a 404 | `Whole` + `Private` + `Industry` + `Vans` + `HDV` + `Buses` | target month a `DIV` row in every CSV → no HTTP |
| [`fetch-estonia.yml`](../../.github/workflows/fetch-estonia.yml) | 07:05 & 13:05 UTC, 1st → 15th | Transpordiamet monthly «Infoleht» workbook (XLS/XLSX, ~0.5–1.5 MB; one per month, never restated) + `market/estonia_top.json` / `estonia_months.json` | `Whole` + `Private` + `Industry` + `Used` + `Vans` + `HDV` + `Buses` | target month a `Transpordiamet` row in every CSV → no HTTP |
| [`fetch-latvia.yml`](../../.github/workflows/fetch-latvia.yml) | 06:20 & 12:20 UTC, 8th → 25th | CSDD headline table (~50 KB) + passenger-car records (~70 MB) + lorry/bus records (~25 MB), the latter two only once the month is in the headline table (via the relay on Google Cloud Run in europe-north1 — csdd.lv answers only European IPs); + `market/latvia_top.json` / `latvia_used_top.json` | `Whole` + `Private` + `Industry` + `Used` + `Vans` + `HDV` + `Buses` | target month a `CSDD` row in every CSV → no HTTP |
| [`fetch-denmark.yml`](../../.github/workflows/fetch-denmark.yml) | 05:15 & 07:20 UTC, 1st → 15th | Statbank BIL53 (`api.statbank.dk`) | `Whole` + `Private` + `Industry` + `HDV` + `Vans` | per-variant diff vs CSV |
| [`fetch-ecuador.yml`](../../.github/workflows/fetch-ecuador.yml) | 14:05 & 23:05 UTC, 1st → 14th | SRI open data «Vehículos Nuevos» (`descargas.sri.gob.ec` — one CSV per calendar year, every processing of an invoiced new vehicle; the current year regenerated early in the month, August 2026 on Sep 4) — each vehicle once at its first processing, powertrain from the catalogue description, cross-checked against AEADE's bulletin ([48](48-source-ecuador.md)) | `Whole` + `Vans` — one set of yearly files, both variants; combined Hybrid bucket | newest complete month (file regenerated after the month ended) already in every CSV → one HEAD, no download |
| [`fetch-finland.yml`](../../.github/workflows/fetch-finland.yml) | 04:40 UTC, 1st → 15th | StatFin 121d (`pxdata.stat.fi` PxWeb) + `market/finland_top.json` (Traficom `trafi2.stat.fi`) | `Whole` + `Private` + `Industry` + `HDV` + `Vans` + `Buses` | per-variant diff vs CSV; the top file alone never renders |
| [`fetch-france.yml`](../../.github/workflows/fetch-france.yml) | 07:40 UTC, 18th → EOM | SDES motorisations série VP workbook (média link resolved from the landing page; [36](36-source-france.md)) | `Whole` | change-gated commit — no new row, no diff, no render |
| [`fetch-georgia.yml`](../../.github/workflows/fetch-georgia.yml) | 06:55 UTC, 10th → EOM of Jan/Feb, Apr/May, Jul/Aug, Oct/Nov | Geostat «Automobile» portal API (`autoapi.geostat.ge`; quarterly fuel split + treemap → `market/georgia_top.json`) ([52](52-source-georgia.md)) | `Whole` — initial registrations, every vehicle category, new + imported used; quarterly | the period picker's newest quarter already in the CSV and the top file current → one request, nothing else |
| [`fetch-south-africa.yml`](../../.github/workflows/fetch-south-africa.yml) | 12:25 UTC, 10th → EOM of Feb, May, Aug, Nov | naamsa Quarterly Review of Business Conditions (PDF via the naamsa.net media API) ([60](60-source-south-africa.md)) | `Whole` — total new-vehicle market (all segments, not M1); quarterly | the newest review's quarter (from its file name) already in the CSV → one JSON request, nothing else |
| [`fetch-germany.yml`](../../.github/workflows/fetch-germany.yml) | 06:00 UTC, 4th → 9th | KBA monthly press release (`…_merkmale.xlsx`) | `Whole` | previous month already in `data/Germany.csv` → early exit |
| [`fetch-hong-kong.yml`](../../.github/workflows/fetch-hong-kong.yml) | 03:20 UTC, 10th → EOM | Transport Department «Particulars of first registered vehicles» (`data.gov.hk` CKAN; one CSV per month, uploaded between the 13th and 28th of M+1) — fuel from the record, plug-ins from the model designation, cross-checked against TD table 4.1(e) ([41](41-source-hong-kong.md)) | `Whole` + `Used` + `Vans` — one set of files, every variant | newest portal month already in every CSV from TD → one JSON request, no download |
| [`fetch-indonesia.yml`](../../.github/workflows/fetch-indonesia.yml) | 09:35 UTC, 10th → EOM | GAIKINDO wholesales PDF (ProjectSend portal, client login) | `Whole` (auto-render) + `Pickups` + `HDV` + `Buses` (fetch-only) | newest portal file title already covered → no-op before download |
| [`fetch-ireland.yml`](../../.github/workflows/fetch-ireland.yml) | 04:00 & 13:00 UTC, 1st → 5th; 04:00 UTC to the 12th | SIMI motorstats (`stats.simi.ie`, Inertia SPA) (+ `market/ireland_top.json`, `ireland_months.json`, `ireland_snapshots.json`: make snapshots per engine type) | `Whole` + `Vans` + `HDV` + `Buses` | per-variant diff vs CSV |
| [`fetch-israel.yml`](../../.github/workflows/fetch-israel.yml) | 08:00 UTC, 10th → 20th | MoT vehicle registry on `data.gov.il` (CKAN datastore snapshot) + model-catalogue join for HEV/PHEV ([34](34-source-israel.md)) (+ `market/israel_top.json`, no render trigger) | `Whole` + `Vans` | early-exit once the previous month is present; real runs re-count the last 3 months |
| [`fetch-italy.yml`](../../.github/workflows/fetch-italy.yml) | 06:00/10:00/14:00/18:00 UTC, 1st → 3rd (passenger); 10:00/14:00/18:00 UTC, 8th → 16th (vans) | UNRAE «struttura del mercato» PDF; LCV from the separate autocarri struttura PDF | `Whole` + `Rental` + `NonRental` + `Vans` | per-variant diff vs CSV |
| [`fetch-japan.yml`](../../.github/workflows/fetch-japan.yml) | 08:00 UTC, 1st → 15th | JADA monthly registrations file (XLSX preferred, PDF fallback) + `market/japan_top.json` / `japan_months.json` | `Whole` — 登録車 only, kei cars excluded | `latest_period(Japan.csv) ≥ target` and the top file current; render only if `data/Japan.csv` changed |
| [`fetch-luxembourg.yml`](../../.github/workflows/fetch-luxembourg.yml) | 06:45 UTC, 1st → 15th | STATEC SDMX 2.1, dataflow DF_D6122 (`lustat.statec.lu`) | `Whole` + `Vans` + `HDV` | per-variant early-exit |
| [`fetch-malaysia.yml`](../../.github/workflows/fetch-malaysia.yml) | 07:00 UTC, 15th → EOM | data.gov.my cars dataset (Parquet) + `market/malaysia_top.json` | `Whole` | change-gated commit; render only if `data/Malaysia.csv` changed |
| [`fetch-nepal.yml`](../../.github/workflows/fetch-nepal.yml) | 07:50 UTC, daily | Department of Customs FTS XLSX (`customs.gov.np`) — HS 8703 **imports**, not registrations | `Whole` + `3-Wheelers` | cheap-skip when the CSV already covers every published workbook |
| [`fetch-netherlands.yml`](../../.github/workflows/fetch-netherlands.yml) | 06:30 UTC, daily | RDW via Swing BI (`duurzamemobiliteit.databank.nl`, Deno Deploy relay) (+ `market/netherlands_top.json` / `netherlands_used_top.json` and their `_months.json` stores from `opendata.rdw.nl`, direct, no render trigger) | `Whole` + `Used` + `HDV` | per-variant diff vs CSV |
| [`fetch-new-zealand.yml`](../../.github/workflows/fetch-new-zealand.yml) | 18:55 UTC, 3rd → 20th | NZTA Motor Vehicle Register (ArcGIS feature service, grouped counts; reloaded monthly around the 5th, September 2026 on Oct 6) + `market/new_zealand_top.json` / `_used_top.json` ([19](19-source-new-zealand.md)) | `Whole` + `Vans` + `HDV` + `Used` | target month in every variant's CSV and top file current → no HTTP request; register not yet reloaded → no-op, an error from the 20th |
| [`fetch-norway.yml`](../../.github/workflows/fetch-norway.yml) | 07:10 & 15:10 UTC, 1st → 12th | OFV monthly release (RSS → the article with the month's fuel table; cross-check and derived fallback: `export.json`). OFV publishes early on the 1st working day; once the month is in the CSV from OFV and `market/norway_top.json` is current, a run exits without HTTP. [54](54-source-norway.md) |
| [`fetch-paraguay.yml`](../../.github/workflows/fetch-paraguay.yml) | 16:55 & 22:55 UTC, 1st → 7th | DNIT customs open data (`datosabiertos.aduana.gov.py`, item-level CSV per month, regenerated on the 1st of M+1 in the Asunción afternoon) — NCM 87.03 **imports** for consumption, powertrain from the tariff subheading ([47](47-source-paraguay.md)) | `Whole` + `Used` (data only, never rendered) — one file, both variants | newest complete month (file generated after the month ended) already in every CSV → file list + one HEAD, no download |
| [`fetch-peru.yml`](../../.github/workflows/fetch-peru.yml) | 15:45 UTC, daily | AAP «BI-AAP» public Power BI report (SUNARP first registrations; anonymous query API, one query per month) — a month is written only when before the reload month, classified and confirmed by AAP's printed monthly report; a real run re-reads the whole history for AAP's re-classifications ([45](45-source-peru.md) §5a) | `Whole` + `Vans` — one query per month, both variants | newest classified month already in every CSV **and** the report's reload stamp (in `market/peru_top.json`) unchanged → a few small requests, no month queries; a classified month still missing from the printed report → the report is read and the run stops |
| [`fetch-poland.yml`](../../.github/workflows/fetch-poland.yml) | 09:30 & 13:30 UTC, 6th → 10th | PZPM eRegistrations XLSX (from the CEP register) | `Whole` + `Vans` + `HDV` + `Buses` | per-variant early-exit |
| [`fetch-portugal.yml`](../../.github/workflows/fetch-portugal.yml) | 17:30 & 20:30 UTC, 1st → 5th; January also 12th, 20th, 31st at 17:30 | ACAP via motordata.pt (`chartdata_novo.php`; + `market/portugal_top.json` / `portugal_months.json`, brands only, no render trigger) | `Whole` (auto-render) + `Vans` + `HDV` + `Buses` (fetch-only, thin history) | per-variant diff vs CSV |
| [`fetch-singapore.yml`](../../.github/workflows/fetch-singapore.yml) | 08:00 UTC, 15th → EOM | LTA Monthly Vehicle Statistics, file M03 (PDF) + `market/singapore_top.json` / `singapore_months.json` | `Whole` | change-gated commit (rolling ~6-month window); render only if `data/Singapore.csv` changed |
| [`fetch-south-korea.yml`](../../.github/workflows/fetch-south-korea.yml) | 03:35 & 09:35 UTC, 12th → 25th | MOTIR «자동차산업 동향» press-release PDF ([43](43-source-south-korea.md)) | `Whole` | newest release's month in the CSV and its previous month unchanged → no write |
| [`fetch-spain.yml`](../../.github/workflows/fetch-spain.yml) | 07:15 UTC, 1st → 16th (+14:15, 1st → 3rd) | DGT matriculaciones microdata (fixed-width, monthly zip; provisional sum of the daily zips until the monthly one is out on the 15th) + `market/spain_top.json` | `Whole` + `Rental` + `NonRental` + `Used` + `Vans` + `HDV` + `Buses` + `2-Wheelers` — one download, every variant | per-variant diff vs CSV |
| [`fetch-sweden.yml`](../../.github/workflows/fetch-sweden.yml) | 05:50 UTC, 1st → 15th | SCB PxWeb `PersBilarDrivMedel` (`api.scb.se`) | `Whole` | `latest_period(Sweden.csv) ≥ target` |
| [`fetch-switzerland.yml`](../../.github/workflows/fetch-switzerland.yml) | 09:20 & 15:20 UTC, 1st → 6th | ASTRA IVZ open data (`NEUZU.txt` / `GEBR.txt`, record level) + `market/switzerland_top.json` ([46](46-source-switzerland.md)) | `Whole` + `Vans` + `HDV` + `Buses` + `2-Wheelers` + `Used` | 16 KB range probe: snapshot's newest complete month already in every CSV → no download |
| [`fetch-taiwan.yml`](../../.github/workflows/fetch-taiwan.yml) | 01:45 & 09:45 UTC, 12th → 28th | MOTC statistics database (`statis.motc.gov.tw`, THB register: Seq 104 by fuel, Seq 118 by brand — the page's `Display.json` endpoint; MOTC published August 2026 on Sep 15) + `market/taiwan_top.json` ([49](49-source-taiwan.md)) | `Whole` + `Vans` + `HDV` + `Buses` | newest month in the table page's period picker already in every CSV → one page request, no query |
| [`fetch-thailand.yml`](../../.github/workflows/fetch-thailand.yml) | 04:40 UTC, 20th → EOM and 1st → 10th | TAI / AIU member portal JSON API (`taiapi.thaiauto.or.th:3000`, cookie login) | `Whole` (Passenger Car + Pickup Truck) + `HDV` + `Buses` + `3-Wheelers` | per-variant diff vs CSV |
| [`fetch-turkey.yml`](../../.github/workflows/fetch-turkey.yml) | 08:30 UTC, 15th → EOM | TÜİK «Motorlu Kara Taşıtları» bulletin (id auto-discovered; fuel table OCR'd) | `Whole` — otomobil only, combined Hybrid bucket | `latest_period(Türkiye.csv) ≥ target` |
| [`fetch-uk.yml`](../../.github/workflows/fetch-uk.yml) | 10:25 & 16:25 UTC, 1st → 15th | SMMT monthly release (WordPress posts API → the post with the month's fuel table; vehicle-data page as fallback, and for `market/uk_top.json` / `uk_months.json`) — SMMT releases at 09:00 UK time on ~the 4th working day (September 2026 on Oct 2) ([50](50-source-uk.md)) | `Whole` | target month in `data/UK.csv` from `SMMT` and `uk_top.json` current → no HTTP; a release still missing on the 11th fails the run |
| [`fetch-ukraine.yml`](../../.github/workflows/fetch-ukraine.yml) | 08:40 & 20:40 UTC, 1st → 15th; 08:55 & 20:55 UTC, 16th → EOM | MIA open vehicle register (`data.gov.ua` CKAN; yearly zips, current year re-uploaded ~the 1st) — fuel from the record, new/used from operation codes ([40](40-source-ukraine.md)) | `Whole` + `Private` + `Industry` + `Used` + `Vans` — one download, every variant; combined Hybrid bucket | every CSV already has the target month from `MIA HSC (data.gov.ua)` → no HTTP |
| [`fetch-uruguay.yml`](../../.github/workflows/fetch-uruguay.yml) | 08:10 UTC, 1st → 15th | ACAU «Compilado YYYY» xlsx + `market/uruguay_top.json` / `uruguay_months.json` | `Whole` (AUTOS + SUV) + `Vans` + `HDV` + `Buses` | `latest_period` per variant ≥ target and the top file current |
| [`fetch-usa.yml`](../../.github/workflows/fetch-usa.yml) | 10:30 UTC, 10th → EOM | ANL «Total Sales for Website» PDF | `Whole` — trailing 3-month window, re-written on each new release to absorb ANL revisions | CSV already has the cutoff month → no HTTP (until 2026-11 every run re-read the page and hit anl.gov's Cloudflare 403); explicit runs (`force`, `pdf_url`, `months=0`, year/month) always fetch; otherwise change-detection on the window |
| [`fetch-vietnam.yml`](../../.github/workflows/fetch-vietnam.yml) | 04:05 & 10:05 UTC, 8th → 28th (+ on push of `checks/vietnam_reference.csv`) | VAMA cover letter + Detail sheet (PDF), VinFast's release on vingroup.net, TC Group's Hyundai table ([64](64-source-vietnam.md)) | `Whole` — passenger-car sales ≈ M1 from three sources; also `market/vietnam_*` and `vietnam_checks.json` | `data/raw/vietnam/components.csv` already has the month complete → no HTTP |

Notes on the schedule shape:
- **The 08:00 UTC pile-up was deliberately broken up.** It used to be the
  crowded slot (Brazil, Chile, Türkiye, Uruguay and ACEA all fired at `0 8`);
  those were staggered onto their own minutes — Uruguay `:10`, Chile `:20`,
  Türkiye `:30`, ACEA `:40`, Brazil `:50` — so a stall in one no longer lands
  on top of the others. Japan, Singapore and Israel are the only ones still
  on the hour. They never conflicted (each writes a different CSV, and ACEA's render
  fan-out is serialised by `max-parallel: 1`), but a CI outage at exactly
  08:00 used to take all of them out together.
- **The early band clears that window from below:** Taiwan 01:45 & 09:45
  (12th–28th, Taipei 09:45 / 17:45 — MOTC published August 2026 on the 15th;
  `:45` at those hours is otherwise unused), Hong Kong 03:20 & 11:20
  (HK office hours — TD's upload day is unpredictable, so it polls daily),
  Ireland 04:00 & 13:00
  (SIMI publishes very early on the 1st), Thailand 04:40, Finland 04:40,
  Vietnam 04:05 & 10:05 (8th–28th, Hanoi 11:05 / 17:05 — VinFast and TC Group around the 10th, VAMA mid-month), Denmark 05:15, Sweden 05:50, Italy from 06:00, Netherlands 06:30, Canada
  06:40, Luxembourg 06:45, Georgia 06:55 (quarterly — only the two months after each quarter, 10th → EOM; Tbilisi 10:55), Albania and Malaysia 07:00, Spain 07:15 (after
  DGT's own 06:30 UTC drop; +14:15 on the 1st–3rd), Colombia 07:30, France 07:40, Nepal 07:50; South Korea 03:35 & 09:35 (MOTIR releases
  at 11:00 KST).
- **And from above:** Ukraine 08:40 & 20:40 (1st–15th; from the 16th 08:55 & 20:55 — ACEA's 08:40
  slot starts on the 16th, so they never share a slot), Argentina 09:15 & 21:15, Austria 09:25, Poland 09:30
  & 13:30, Indonesia 09:35, UK 10:25 & 16:25 (1st–15th — an hour or so after
  SMMT's 09:00 UK-time release; `:25` at those hours is otherwise unused), USA
  10:30 (off the 10th's Brazil window), China
  11:00, Ecuador 14:05 & 23:05 (1st–14th, Quito 09:05 / 18:05 — SRI regenerated
  August 2026 on the 4th at 17:33 Quito time; `:05` is otherwise unused), Peru 15:45 (Lima mid-morning), Paraguay 16:55 & 22:55 (1st–7th — the customs portal regenerates the month's files on the 1st, early afternoon in Asunción), Portugal 17:30 & 20:30 — the evening slots, because ACAP publishes
  from ~17:00 Lisbon on the 1st and DNRPA uploads in the Buenos Aires
  afternoon (~17:30 UTC).
- **Day-1 starters** (Japan, Uruguay, China, Netherlands, Denmark, Finland,
  Sweden, Spain, Thailand, Luxembourg, Ukraine, UK; Ireland, Italy, Portugal, Paraguay and
  Ecuador from the 1st too) rely entirely on the self-throttle to keep the empty days free —
  they fire many times a month but only do real HTTP on the days the source
  publishes.
- **Date-window starters** (Poland 6+, Argentina 8+, USA 10+, Indonesia 10+, Albania 10+,
  Israel 10–20, Vietnam 8–28, Chile 14+, South Korea 12–25, Taiwan 12–28, Singapore 15+, Malaysia 15+, Türkiye 15+, ACEA 16+, France 18+, and the
  matching upper cut-offs) reflect the earliest plausible publication day for
  the previous month from that source. Cutting off the empty days saves a
  handful of self-throttle checks; it doesn't change correctness.
- **Canada, Georgia and South Africa are the quarterly ones** (South Africa: naamsa's review comes 7–8 weeks after the quarter, polled 12:25 UTC on the 10th → EOM of Feb/May/Aug/Nov; Johannesburg 14:25). **Canada and Georgia:** Canada's cube is quarterly,
  so its workflow only runs in March, June, September and December (days
  8–20); Georgia's Geostat portal is quarterly too, polled in the two months
  after each quarter (Jan/Feb, Apr/May, Jul/Aug, Oct/Nov, days 10–31).
  `build_schedule.py` expects, in a polling month, the newest quarter that
  ended before it (Canada: March → Q4; Georgia: July → Q2).
- **Nepal, Hong Kong and Peru are the only unbounded daily crons**
  (`50 7 * * *`, `20 3,11 * * *`, `45 15 * * *`) — Nepali fiscal months don't
  line up with Gregorian ones, TD uploads Hong Kong's month anywhere from the
  13th to the 28th (and could slip past month end), and AAP refreshes Peru's
  BI-AAP report on no fixed day (a month becomes final only at the refresh
  after it first appears), so none has a useful day window. All three
  self-throttle before downloading anything.
- **New Zealand** polls the 3rd–20th: NZTA reloads its register once a
  month, usually around the 5th, and a run before the reload is a no-op.

Country coverage of automated fetchers: **see also**
[02-components.md](02-components.md#27-fetch-actions-overview). Countries with
a CSV but no scheduled fetcher — maintained via the legacy local R pipeline or
public-submit PRs — are **Australia** (the UK since `fetch-uk.yml` and Georgia since `fetch-georgia.yml`, both 2026-10, are automated), plus **India** (`data/India.csv` rebuilt by `scripts/build_india.py` from hand-pulled VAHAN exports; `fetch-india.yml` is a dispatch-only probe).

### Infrastructure actions

| Workflow | Cron expression | Human reading | Purpose |
|---|---|---|---|
| [`build-manifest.yml`](../../.github/workflows/build-manifest.yml) | `17 3 * * *` | Daily 03:17 UTC | Self-healing fallback: rescans `images/` and rewrites `manifest.json` if anything drifted (also triggered on every push to `images/**` and on explicit dispatch from `render-country.yml`). Its last step dispatches `build-source-pages.yml` on master. |
| [`deploy-site.yml`](../../.github/workflows/deploy-site.yml) | `26 * * * *` | Hourly at :26 UTC (+ on every push to `master` by a person; + dispatched at the end of `build-source-pages.yml`, `build-series.yml` and `snapshot-builder.yml`) | Builds the published site without the archived charts (`scripts/build_site.py`) and deploys it to GitHub Pages. The hourly run stops at once when the live site already is the newest commit. Does nothing unless Settings → Pages → Source is "GitHub Actions". On a pull request that touches it, it only builds ([02 § 2.8](02-components.md#28-github-pages)). |
| [`snapshot-builder.yml`](../../.github/workflows/snapshot-builder.yml) | `0 9 25 * *` | Monthly 25th 09:00 UTC | Dumps the aggregated Builder curves into `builder_history/<date>.csv`, **and** extends `backtest/` by the new month, then runs `scripts/build_backtest_series.py` and `scripts/build_builder_gif.py`, so the new frame reaches both the Time-lapse panel and its downloadable animation in the same commit. The 25th sits after the bulk of in-month country fetches has settled (Brazil 10th, USA 10+, ACEA 16+, ANAC/Türkiye 14–18, JADA varies) and before the next month's fetches start. |
| [`render-country.yml`](../../.github/workflows/render-country.yml) | (no cron) | On `workflow_dispatch` or `workflow_call` only | Manual or fan-out trigger from a fetch workflow — never auto-runs on its own clock. |
| [`build-series.yml`](../../.github/workflows/build-series.yml) | `20 6,18 * * *` | Daily 06:20 and 18:20 UTC (picks up the fetchers' commits, which do not trigger a workflow), and on push to `data/**` (manual commits and merged PRs) | Regenerates `series/index.json` + `series/*.json` and the generated data-quality checklist. **Since the 2026-09 redesign this output is on the page's read path** — Raw Data *and the landing hero chart* fetch it at runtime (see [Flow F](05-flows.md#flow-f--gallery-read)), so a failure here degrades the live page rather than just aging a table. Does not trigger on `series/**`, so its own commit cannot retrigger it. |
| [`refresh-fleet-data.yml`](../../.github/workflows/refresh-fleet-data.yml) | `30 6 9 * *` | Monthly 9th 06:30 UTC | Re-fetches every open-API input of the Fleet tab — stock by fuel (cars from Eurostat, StatFin for Finland and CBS for the Netherlands; cars, vans, trucks and buses for Norway from SSB; Denmark's and Austria's year-end from `fleet/fleet_stock_periodic.csv`; India derived from its last official count and `data/India.csv`, [37](37-fleet-data-harmonization.md) §4e) and by age and the registration history (Eurostat), vehicle-km by fuel (Eurostat, SSB), electricity mix (Ember via OWID) — then rebuilds `fleet/fleet_calibration.json` and `fleet/survival_fit.csv` and commits `fleet/`. All annual data; every step idempotent. One source being down does not block the others: the run fails only after committing what worked ([37](37-fleet-data-harmonization.md) §7.5) |
| [`fetch-fleet-periodic.yml`](../../.github/workflows/fetch-fleet-periodic.yml) | `40 7 10-25 * *` | Daily 10th–25th 07:40 UTC | Upserts `fleet/fleet_stock_periodic.csv`: passenger-car **stock** by drivetrain below the annual grain — Germany (KBA FZ 27.2, quarterly, through the KBA relay secrets), Denmark (Statbank BIL52, monthly), Austria (Statistik Austria, monthly, provisional), Finland (Traficom, quarterly, cars in traffic). Runs its offline tests first, commits only on change and triggers nothing (no page reads the file; `refresh-fleet-data.yml` takes the year-end stock of Denmark and Austria from it). One source being down does not block the others: the run fails only after committing what worked ([37](37-fleet-data-harmonization.md) §4d) |
| [`build-fleet-calibration.yml`](../../.github/workflows/build-fleet-calibration.yml) | `30 6 10 * *` | Monthly 10th 06:30 UTC, plus on push to a `fleet/*.csv` input or the scripts | Rebuilds `fleet/fleet_calibration.json` (observed net attrition, inflow mix, age structure and mileage per country) from the `fleet/*.csv` inputs and `data/<Country>.csv` via `scripts/build_fleet_calibration.py`, then `fleet/survival_fit.csv` via `scripts/fit_fleet_survival.py`. The Fleet tab reads it directly; deterministic, so unchanged input is a no-op ([37](37-fleet-data-harmonization.md) §7) |
| [`check-switzerland-acea.yml`](../../.github/workflows/check-switzerland-acea.yml) | `50 10 23-28 * *` | Daily 10:50 UTC, 23rd → 28th | Compares the newest ASTRA months of `data/Switzerland.csv` with ACEA's monthly release (`fetch_switzerland.py --acea-check`); a gap beyond 1 % (total) / 3 % (fuel) is a warning annotation. Writes nothing ([46](46-source-switzerland.md) §4) |
| [`vietnam-reference-reminder.yml`](../../.github/workflows/vietnam-reference-reminder.yml) | `45 2 12-28 * *`, `45 2 1-11 1,7 *` | Daily 02:45 UTC, 12th → 28th, and 1st → 11th of January and July | Lists the reference figures for Vietnam that are due and missing in `checks/vietnam_reference.csv` (media totals of the three newest months from the 20th; police H1 from 1 July, year from 5 January) and keeps **one** issue labelled `vietnam-reference` (marker `<!-- vietnam-reference -->`) up to date; closes it when nothing is due. The only workflow with `issues: write` ([64](64-source-vietnam.md) §5). |
| [`backfill-bands.yml`](../../.github/workflows/backfill-bands.yml) | (no cron) | On `workflow_dispatch` only | Recomputes `bands/<slug>.json` (uncertainty bands) for all series or the given countries and commits only `bands/`. Run once after the feature lands and after changing `R/bands.R` ([44](44-uncertainty-bands.md)). |
| [`runner-canary.yml`](../../.github/workflows/runner-canary.yml) | `29 5 20 * *` | Monthly 20th 05:29 UTC (+ dispatch, + push to the canary's own files) | Runs the OCR/PDF/Playwright fetchers, one render and the system-Python step on the pinned runner image and on the next one, and compares the results. Read-only, never commits; red when the next image changes or breaks something. See [56-runner-upgrades.md](56-runner-upgrades.md). |
| [`fetch-fleet-germany.yml`](../../.github/workflows/fetch-fleet-germany.yml) | `0 6 8 * *` | Monthly 8th 06:00 UTC | Upserts Germany's passenger-car **stock** by drivetrain (KBA FZ 13, yearly, 1 January) into `fleet/fleet_initial.csv`; a no-op outside February and March. No render: the Fleet tab reads the CSV. See [37 § 4b](37-fleet-data-harmonization.md). |
| [`tests.yml`](../../.github/workflows/tests.yml) | (no cron) | On pull requests touching code, pages or scripts | Runs every `scripts/test_*.py`, and every `scripts/test_*.R` in the R image. New tests are picked up by name. |
| [`build-r-image.yml`](../../.github/workflows/build-r-image.yml) | (no cron) | On push to `docker/r-render/**` on any branch (+ dispatch) | Builds the R image all render jobs use and pushes it to GHCR ([63](63-r-render-image.md)). |
| [`check-r-image.yml`](../../.github/workflows/check-r-image.yml) | (no cron) | On pull requests and pushes to `master` touching workflows or the image | Fails if a workflow sets up R itself or pins another image tag than `docker/r-render/IMAGE_VERSION`. |
| [`backfill-italy-rental.yml`](../../.github/workflows/backfill-italy-rental.yml) | (no cron) | On `workflow_dispatch` only | One-off backfill of Italy's `Rental` and `NonRental` history from the UNRAE PDFs; opens a PR. |
| [`fetch-morocco.yml`](../../.github/workflows/fetch-morocco.yml) | (no cron) | On `workflow_dispatch` only | Probe of the AIVAM PDFs; writes no data. Morocco is shelved ([33](33-expansion-candidates.md)). |
| [`ray-article-charts.yml`](../../.github/workflows/ray-article-charts.yml) | (no cron) | On `workflow_dispatch` only | Redraws the article charts in `exports/ray_article/`. |
| [`preview-render.yml`](../../.github/workflows/preview-render.yml) | (no cron) | On pull requests touching `R/**` (and manual dispatch) | Renders a fixed set of series with the PR's `R/` and the base branch's `R/` from the same data; uploads the side-by-side `render-preview` artifact and edits one PR comment. Read-only: commits nothing ([02 § 2.17](02-components.md#217-render-preview-githubworkflowspreview-renderyml-scriptsbuild_render_previewpy)). |
| [`check-country-integration.yml`](../../.github/workflows/check-country-integration.yml) | (no cron) | On pull requests touching data, `index.html`, R, flags, docs, `backtest/params` or a fetch workflow | Runs `scripts/check_country_integration.py`: fails a PR that leaves a country half-wired ([42](42-adding-a-country.md)). |
| [`release-stand.yml`](../../.github/workflows/release-stand.yml) | `0 3 1-3 * *` | 03:00 UTC on the 1st, with catch-up runs on the 2nd and 3rd; publishes the previous Vienna month | Monthly release note: on every push to `master` it rebuilds the current Vienna month's **draft** release; on the 1st it publishes the previous month's (and commits `CITATION.cff`). Details: [§ 8.13](#813-monthly-release-note). |
| [`build-source-pages.yml`](../../.github/workflows/build-source-pages.yml) | `37 4 * * *` | Daily 04:37 UTC (+ on push to a source doc, the stub registry, a generator, `index.html`, `params.csv`; + dispatched by `build-manifest.yml` after every manifest commit, which is how a render reaches the briefs, because bot commits fire no push trigger) | Regenerates `sources/*.html`, `sitemap.xml`, the link-preview images (`assets/og/`, [02 § 2.20](02-components.md#220-link-previews-sitemap-and-small-flags)) and `assets/theme.css`, plus the schedule JSON and the home page's Latest updates feed `sources/updates.json` (`scripts/build_updates.py`; needs the full history, so outside pull requests the checkout is `fetch-depth: 0` + `filter: blob:none`, and `pull-requests: read` for the `Release:` lines; a failure is a warning, [66](66-latest-updates.md)). On a **pull request** it only validates: `build_source_pages.py --check` for the content model and `build_theme.py --check` for palette drift — a PR that changes `index.html`'s `:root` without regenerating the stylesheet fails here. |

### Reading a cron expression quickly

GitHub uses the standard 5-field cron format `minute hour day-of-month month day-of-week`. Two patterns dominate this repo:

- `0 8 D-31 * *` — "every day from the Dth to the end of the month at 08:00 UTC". Used as a "earliest plausible publication day onward" pattern.
- `0 H DD * *` — "the DDth of each month at HH:00 UTC". Used for sources with a known fixed publication day (Brazil).

If you need the *next* fire time for one of these, the easiest sanity check is the Actions tab — each workflow's run history shows the previous fire times, and from there the next one is +1 day (for daily windows) or +1 month (for monthly fixed-day crons).

---

## 8.12 Fetch robustness (shared by every fetcher)

From a 2026-11 audit of 60 days of fetch runs (≈2,400 runs, 277 red). Most red runs were short network blips or a source that was down for days; a few were real layout changes. What every fetcher now shares:

- **Retry with backoff** — `scripts/http_retry.py`. `http_retry.mount(requests.Session())` retries connect/read errors, dropped connections, 429 and 500/502/503/504/520–524 up to 4 times (2 s, 4 s, 8 s, 16 s; honours `Retry-After`), GET/HEAD only. A download that breaks off in the response *body* is retried the same way (urllib3 alone does not see that; `stream=True` callers are left alone). It also gives every request a default timeout of 120 s. 403 and 404 are answers and are not retried. Fetchers with their own retry loop (ACEA, ACEA CV, Nepal, South Korea, Switzerland, Taiwan) keep it and are not double-wrapped. Tests: `scripts/test_http_retry.py`.
- **Output guard** — `scripts/check_fetch_diff.py` runs right before every fetch workflow's commit step. A changed `data/*.csv` that is empty or header-only, has fewer rows than at `HEAD`, gains a row with no value at all, or gains a monthly row for a month that has not begun fails the run instead of being committed and rendered. `FETCH_ALLOW_SHRINK=1` for a deliberate row removal. Tests: `scripts/test_check_fetch_diff.py`.
- **Concurrency** — every `fetch-*.yml` has a workflow-level `concurrency: fetch-<name>` group without cancel-in-progress, so a manual dispatch queues behind a running scheduled fetch instead of racing it. Cross-workflow pushes to `master` go through `pull: '--rebase --autostash'` on the commit step; no fetch lost a push in the audit. Renders did, because many of them push at the same time: `render-country.yml` therefore commits through `scripts/commit_render.py`, which repeats a rejected push ([02 § 2.5](02-components.md)).
- **Job timeouts** — every fetch job has `timeout-minutes` (30, or 60 for the big-download fetchers; Czechia 330 and Paraguay 240 as before), every render-dispatch job 10. Before, a hung request could hold a runner for GitHub's 6-hour default.

GitHub's cron is far less punctual than § 8.11 used to assume: in the audit window the median scheduled run started **5.6 h** after its cron time (p90 8.3 h), and of two slots on the same day the second was often dropped altogether (Lithuania ran 54 of 104 expected slots, Vietnam 17 of 70). An "office hours" slot is therefore a hint, not a time, and a second daily slot buys little.

## 8.13 Monthly release note

`release-stand.yml` keeps one release per Vienna month, tagged `vYYYY-MM`.

- **Draft:** every push to `master` rebuilds the draft with `scripts/build_release_note.py` (`gh release edit --notes-file`). A hand edit of the draft is overwritten at the next push. A published release is never touched again.
- **Publish:** cron `0 3 1-3 * *` publishes the previous Vienna month's draft on the 1st (04:00 or 05:00 Vienna time, usually hours later, see § 8.12). The runs on the 2nd and 3rd catch a dropped slot and leave a published release alone. The month is the Vienna date minus one month, so a late start only publishes later. The old last-evening cron (`0 21 28-31`, "is tomorrow the 1st?") published v2026-11 a day early when its run started after midnight UTC on the 30th. It commits `CITATION.cff` for that tag, then publishes the draft; Zenodo archives the published release. `workflow_dispatch` with `publish: true` does the same on demand and needs the owner's explicit approval.
- **Source of the text:** the `Release:` lines in the bodies of the PRs merged that month (search `merged:>=YYYY-MM-01`), so the note changes when a PR body is edited, but is only rebuilt by the next push or publish. The month's PR list is a link at the end of the note, not a copy.
- **Layout:** `## vYYYY-MM`, then the sections `Highlights`, `Added`, `Changed`, `Data` in that fixed order (empty ones are left out), then `Data status` (the series that are through the newest month, by name, and the ones still earlier), then the link to all merged PRs. Each line cites its PR(s) as `(#123)`.
- **Per PR:** one `Release: <short changelog sentence>` line and one `Release-section: <Added | Changed | Data>` line, written in the description (`Highlights` is rare; older `Data fetching` is treated as `Data`). Follow-up PRs of the same story reuse that exact sentence: it is listed once, citing every PR in number order, e.g. `(#450, #452, #489)`. A PR with several `Release:` lines shares its one section. A missing or unknown section puts the line under `Other`; if no PR has a section the note is one flat list. Style guide and examples: AGENTS.md, Conventions, and the PR template.
- **Also reads the lines:** the home page's Latest updates ([66](66-latest-updates.md)) shows every `Release:` line as a site entry; `Release-section:` is ignored there.
- **Tests:** `python3 scripts/test_build_release_note.py` (no network). To preview a month without publishing: `python3 scripts/build_release_note.py --month YYYY-MM` prints the note to stdout (needs `gh`).

## 8.14 Search engines (once, by the owner)

`sitemap.xml` is rebuilt with the source pages ([02 § 2.20](02-components.md#220-link-previews-sitemap-and-small-flags)),
but nobody finds it by itself: the site lives in a subfolder of `leraffl.github.io`.
In [Google Search Console](https://search.google.com/search-console) add the URL-prefix
property `https://leraffl.github.io/LeRaffl-Gallery/`, confirm it with the HTML tag
(goes into the head of `index.html`), then hand in `sitemap.xml` under Sitemaps.
Nothing has to be repeated after that.

## 8.10 Restoring from disaster

| Disaster | Recovery |
|---|---|
| Repo deleted / corrupted | Restore from any clone — every artefact is in Git |
| Cloudflare account lost | Re-create Worker via wrangler, re-set secret, re-bind KV, re-link Workers Builds to the repo (Cloudflare → Workers → Settings → Builds → "Connect to Git"). The KV's rate-limit data is lost but uncritical. |
| Workers Builds integration revoked | Manual deploy via `cd worker && npx wrangler@latest deploy` keeps the Worker fresh; re-link via the dashboard at convenience. The fallback is identical to the pre-integration deploy path, so no functional outage. |
| Maintainer's Mac lost | Clone the repo on a new machine, `wrangler login`, `gitcreds_set` for git OAuth, done. The local R scripts (`bev_share_*.R`) are off-repo and need to be restored from iCloud or a backup; if not, the in-repo `R/` pipeline alone is sufficient. Worker pushes still deploy via Workers Builds without any Mac-side setup. |
| GitHub down | Read-side serves from GitHub Pages CDN, may stay up briefly. Submit/feedback writes fail — Worker returns 502; page shows error. Workers Builds is also paused (no source to pull). Wait for GitHub. |

## See also

- [02-components.md](02-components.md) — what each component does
- [04-interfaces.md](04-interfaces.md) — request/response shapes for the Worker
- [07-secrets-trust.md](07-secrets-trust.md) — what each token can do
