---
country: Austria
slug: austria
method: file
summary: New- and used-registration data for Austria from Statistik Austria's monthly .ods publications.
source_name: Statistik Austria — Kfz-Neuzulassungen / Kfz-Gebrauchtzulassungen
source_url: https://www.statistik.at/statistiken/tourismus-und-verkehr/fahrzeuge/kfz-neuzulassungen
underlying: Statistik Austria
auth: none, but the source blocks datacenter IPs (fetched via a Cloudflare Worker relay)
cadence: daily cron, 8th–22nd, 09:25 UTC
variants:
- Whole
- HDV
- Vans
- Resale
variant_notes:
  Whole: New passenger cars, class M1 (Pkw).
  HDV: Lorries N2 + N3 plus articulated tractors (Sattelzugfahrzeuge).
  Vans: Lorries N1, up to 3.5 t.
  Resale: Every used passenger-car registration (Pkw Gebrauchtzulassungen) - owner changes within Austria plus used imports, no split published. Was called Used until 2026-10.
hev_split: true
backfill: Whole from 2012-01 (totals are ACEA's monthly registrations to 2017; the fuels are Eurostat's years 2013 and 2014 and ACEA's quarters 2015 to 2017, spread by month and labelled monthly_est; 2012 has BEV only); HDV/Vans from 2024 (annual) + 2025-01 onward; Resale from 2019-01
scope_note: Whole = Pkw (M1); HDV = Lkw N2+N3+articulated; Vans = Lkw N1; Resale = Pkw used registrations (owner changes + used imports).
caveats:
- The source blocks datacenter IPs; data is routed through a Cloudflare Worker relay.
- PHEV/HEV are split for Whole and Resale; for HDV and Vans hybrids are lumped into HEV.
- Resale (used registrations) comes from a separate listing page (kfz-gebrauchtzulassungen) whose filenames changed twice across publication eras.
- Resale = Statistik Austria's Pkw-Gebrauchtzulassungen: every registration of a used car, mostly changes of owner within Austria (about 3x new registrations), plus used imports. No public table splits the two, so Austria has no used-imports Used variant (09-glossary; renamed from Used in 2026-10, #342).
fetcher: scripts/fetch_austria.py
workflow: .github/workflows/fetch-austria.yml
fragility_doc: docs/architecture/20-source-austria.md
data_file: data/Austria.csv
market_breakdown: market/austria_top.json
market_designation_note: "Statistik Austria publishes the top 10 battery-electric makes and types (make + model) per month and year to date; all other BEVs are counted in the class total but not ranked. Plug-ins and hybrids are not broken down by make."
market_window_note: "The headline view is Statistik Austria's own January-to-date ranking (its Tabelle 14), not a sum of monthly top-10 lists, so it restarts every January; single months come from Tabelle 7."
---

# 20 · Source: Austria (Statistik Austria DE2 / DE3 / GE2 .ods via Cloudflare relay)

Statistik Austria publishes new- and used-registration data as monthly **.ods**
spreadsheets on `www.statistik.at`. Four variants are derived from three file
families (DE2 for new cars, DE3 for the vehicle-class × fuel matrix, GE2 for
used cars). Austria is the
only source in this repo that cannot be fetched directly from a GitHub Actions
runner — **Statistik Austria silently blocks GitHub's datacenter IP ranges** —
so every request goes through the project's Cloudflare Worker as a relay.

## TL;DR

```
Source:    www.statistik.at .ods publications (DE2 + DE3 + GE2),
           /fileadmin/pages/<id>/ (77 = Neuzulassungen; GE2 on the
           kfz-gebrauchtzulassungen page)
Auth:      None on the source — but the source BLOCKS datacenter IPs
Reach:     Runner → Cloudflare Worker /fetch relay → www.statistik.at
           (relay egresses from a non-blocked IP; raw bytes streamed back)
Variants:  Whole (Pkw M1) · HDV (Lkw N2+N3+Sattelzug) · Vans (Lkw N1)
           · Resale (Pkw Gebrauchtzulassungen)
PHEV/HEV:  Split for Whole & Resale ("darunter Plug-In" rows); HDV/Vans lumped → HEV
Backfill:  Whole from 2012-01 · HDV/Vans 2024 annual + 2025-01 onward
           · Resale: every cumulative GE2 file on the listing page
Schedule:  Daily cron 8th–22nd, 09:25 UTC; per-variant early-exit
Script:    scripts/fetch_austria.py
Workflow:  .github/workflows/fetch-austria.yml
Secrets:   AUSTRIA_FETCH_RELAY, AUSTRIA_RELAY_TOKEN (GitHub Actions)
           AUSTRIA_RELAY_TOKEN (Cloudflare Worker) ← same value, two locations
```

---

## 1. The players — who and what is involved

Before diving into flows and diagrams, here's a plain-language description of
every system that participates.

| System | What it is | Who controls it |
|---|---|---|
| **Statistik Austria** (`www.statistik.at`) | Austrian statistics authority. Publishes monthly `.ods` spreadsheets with vehicle registration data. No login needed — but they block datacenter IPs. | Austrian government |
| **GitHub Actions** | CI/CD service built into GitHub. Runs automated scripts on a schedule (cron) or manually. Free for public repos. | GitHub / Microsoft |
| **GitHub Actions Runner** | The actual virtual machine (VM) that executes the workflow. Hosted by GitHub in Microsoft Azure datacenters. Has a "datacenter IP" that Statistik Austria blocks. | GitHub |
| **Cloudflare Worker** (`leraffl-gallery-feedback.xgwvfz7nrb.workers.dev`) | A small JavaScript program that runs on Cloudflare's global network — not in a datacenter, so its outgoing IP is not blocked. Acts as a relay: receives a request from the runner, fetches the real file from Statistik Austria, streams the bytes back. | Cloudflare account owner (you) |
| **GitHub Repo** (`LeRaffl/LeRaffl-Gallery`) | The repository that stores everything: workflow YAMLs, the Python script, the output CSVs, and this documentation. | You |
| **GitHub Actions Secrets** | Encrypted key-value store for sensitive config. Values are injected into the runner as environment variables at runtime and never appear in logs. | You (via repo Settings) |
| **Cloudflare Secrets** | Encrypted key-value store on the Worker side. Values are injected into the Worker at runtime and are never visible in the dashboard or logs. | You (via `wrangler secret put`) |

---

## 2. The problem — why not just download directly?

Statistik Austria's servers **silently drop TCP connections from Azure IP
ranges**. This is not an HTTP error — the SYN packets are dropped at the network
level, so the runner hangs until the connection attempt times out (~20 seconds),
then fails. There is no "403 Forbidden" or helpful error message.

Both Austria-related hosts are affected:

| Host | What's there | From a GitHub runner |
|---|---|---|
| `www.statistik.at` | the `.ods` files we need | ⛔ silent timeout |
| `data.statistik.gv.at` | the OGD open-data API (alternative) | ⛔ same block, same host |
| `data.gv.at`, `data.europa.eu` | open-data catalog metadata only | ✅ reachable — but the actual file links point back to the blocked host |

The "open-data API" workaround does not help: the files are served from the same
blocked infrastructure, and the DE2 PHEV/HEV split we depend on is only in the
original `.ods`, not the OGD exports.

The only fix is to fetch from a **non-blocked IP**. Cloudflare's egress IPs are
not in the blocked range, so the existing Worker can act as a pass-through relay.

---

## 3. System overview

All the pieces, how they connect, and where secrets live:

```mermaid
graph TB
    subgraph internet["Public Internet"]
        SA["🗄 www.statistik.at\n.ods files (public, no login)\nbut blocks Azure IPs"]
    end

    subgraph gh["GitHub (public repo: LeRaffl/LeRaffl-Gallery)"]
        direction TB
        Repo["📁 Repo\n• workflow YAMLs\n• scripts/fetch_austria.py\n• data/Austria*.csv\n• worker/index.js (Worker source)"]
        GHSecrets["🔒 GitHub Actions Secrets\n(encrypted, injected at runtime)\n• AUSTRIA_FETCH_RELAY\n• AUSTRIA_RELAY_TOKEN"]
        Runner["🖥 GitHub Actions Runner\n(Azure VM — blocked IP)\nruns fetch_austria.py"]
        Repo --> Runner
        GHSecrets -. "env vars at runtime" .-> Runner
    end

    subgraph cf["Cloudflare (your account)"]
        Worker["☁️ Worker: leraffl-gallery-feedback\n• GET /fetch?url=… endpoint\n• host allow-list (statistik.at only)\n• streams raw bytes"]
        CFSecret["🔒 Cloudflare Secret\n• AUSTRIA_RELAY_TOKEN"]
        CFSecret -. "injected at runtime" .-> Worker
    end

    Runner -- "GET /fetch?url=<encoded-ods-url>\nX-Relay-Token: ***" --> Worker
    Worker -- "GET real .ods" --> SA
    SA -- "raw .ods bytes" --> Worker
    Worker -- "200 + raw bytes" --> Runner
    Runner -- "git commit data/Austria*.csv" --> Repo
```

**Key design decisions:**

- The Worker source code (`worker/index.js`) is in the public repo — anyone can
  read it. Security comes from the *token*, not from hiding the code.
- The relay Worker is also used for the feedback/submissions feature (the same
  `leraffl-gallery-feedback` Worker). The `/fetch` endpoint is just one route
  added to it.
- Cloudflare Workers Builds auto-deploys the Worker when changes are pushed to
  `worker/**`. Manual deploy via `npx wrangler@latest deploy` is also possible.

---

## 4. What happens during a workflow run — step by step

```mermaid
sequenceDiagram
    participant Cron as ⏰ Cron / workflow_dispatch
    participant Runner as 🖥 GitHub Runner (Azure IP)
    participant Script as fetch_austria.py
    participant Worker as ☁️ Cloudflare Worker
    participant SA as 🗄 www.statistik.at
    participant Repo as 📁 GitHub Repo

    Cron->>Runner: trigger "Fetch Austria data" (daily 09:25 UTC, 8th–22nd)
    Runner->>Runner: checkout repo, pip install requests

    Runner->>Script: python fetch_austria.py [--variant whole] [--force]

    Note over Script: reads AUSTRIA_FETCH_RELAY env var<br/>→ "routing via AUSTRIA_FETCH_RELAY (token set)"<br/>early-exit: already up to date? → skip

    Script->>Worker: GET /fetch?url=https%3A%2F%2Fwww.statistik.at%2F...April2026.ods<br/>X-Relay-Token: <secret>

    Note over Worker: 1. check X-Relay-Token header<br/>   must match AUSTRIA_RELAY_TOKEN secret<br/>   → 401 Unauthorized if wrong<br/>2. parse ?url= param<br/>   must be https://www.statistik.at/...<br/>   → 403 if host not in allowlist<br/>3. fetch from real source

    Worker->>SA: GET /fileadmin/pages/77/DE2_...April2026.ods<br/>(egresses from Cloudflare IP — not blocked)
    SA-->>Worker: 200 OK + raw .ods bytes (binary zip format)
    Worker-->>Script: 200 OK + raw .ods bytes (passed through unchanged)

    Note over Script: parse .ods spreadsheet<br/>find "Tabelle 2" sheet<br/>map rows → BEV / PHEV / HEV / PETROL / DIESEL / OTHERS<br/>upsert into data/Austria.csv

    alt data changed
        Script->>Repo: git commit data/Austria.csv
        Repo->>Runner: trigger render-country.yml (variant=Whole)
        Runner->>Runner: R script generates PNGs + posts update
    else already current
        Script->>Runner: exit (no commit, no render)
    end
```

**Notes on the early-exit:**
The script checks whether the CSV already contains a row for the current year's
latest period before fetching the `.ods`. If yes, it exits immediately — making
the daily cron runs that happen *after* the data is already current essentially
free (no download, no write). Pass `--force` (or check "Skip early-exit" in
`workflow_dispatch`) to bypass this and re-fetch unconditionally.

---

## 5. The relay endpoint — how the Worker gates access

The relay is deliberately locked down so it cannot be abused as a general-purpose
open proxy. Two mechanisms protect it:

```mermaid
flowchart TD
    Req["Incoming request\nGET /fetch?url=..."]
    T{"X-Relay-Token\nheader matches\nAUSTRIA_RELAY_TOKEN\nsecret?"}
    H{"hostname of ?url=\nin allow-list?\n(www.statistik.at\ndata.statistik.gv.at)"}
    P{"protocol\nhttps: ?"}
    Fetch["fetch from real URL\nstream bytes back (200)"]
    R401["401 Unauthorized"]
    R403["403 host not allowed"]
    R400["400 bad url"]

    Req --> T
    T -- no --> R401
    T -- yes (or secret unset) --> P
    P -- no --> R400
    P -- yes --> H
    H -- no --> R403
    H -- yes --> Fetch
```

- If `AUSTRIA_RELAY_TOKEN` is **not set** on the Worker, the token check is
  skipped (allow-list still applies). Setting the token is strongly recommended.
- The allow-list is hardcoded in `worker/index.js` as
  `['www.statistik.at', 'data.statistik.gv.at']`. Adding hosts requires a code
  change and redeploy.
- The Worker only proxies bytes — it does not log URLs or payloads to any
  external system.

---

## 6. Secrets — the keys and locks

### Where each secret lives

```mermaid
graph LR
    subgraph cf["☁️ Cloudflare Worker secrets\n(set via: wrangler versions secret put)"]
        CFS["AUSTRIA_RELAY_TOKEN\n= shared token"]
    end
    subgraph gh["🐙 GitHub Actions Secrets\n(repo Settings → Secrets → Actions)"]
        GHS1["AUSTRIA_RELAY_TOKEN\n= same shared token"]
        GHS2["AUSTRIA_FETCH_RELAY\n= https://leraffl-gallery-feedback\n  .xgwvfz7nrb.workers.dev/fetch?url="]
        GHS3["AUSTRIA_PROXY (optional)\n= http(s):// or socks5:// proxy\nas fallback if relay is blocked"]
    end

    CFS -. "must be\nidentical" .-> GHS1
    GHS1 -- "sent as\nX-Relay-Token header" --> CFS
    GHS2 -- "tells script\nwhere the relay is" --> Script["fetch_austria.py"]
    GHS3 -. "fallback only" .-> Script
```

### What each secret does

| Secret | Where | What it does |
|---|---|---|
| `AUSTRIA_RELAY_TOKEN` | **Cloudflare Worker** | The token the Worker checks against the `X-Relay-Token` request header. Blocks anyone who knows the relay URL but not the token. |
| `AUSTRIA_RELAY_TOKEN` | **GitHub Actions** | Injected into the runner as an env var. The script reads it and sends it as the `X-Relay-Token` header with every relay request. |
| `AUSTRIA_FETCH_RELAY` | **GitHub Actions** | The base URL of the relay: `https://<worker-host>/fetch?url=`. The script appends the URL-encoded target to this and makes the request. |
| `AUSTRIA_PROXY` | **GitHub Actions** (optional) | A real `http(s)://` or `socks5://` proxy as a fallback if the Cloudflare relay itself is also blocked. Only used if `AUSTRIA_FETCH_RELAY` is unset. |

### The critical invariant

`AUSTRIA_RELAY_TOKEN` **must be the same value** in both places (Worker + GitHub
Actions). If they differ, every relay request returns `401 Unauthorized`. There
is no automatic synchronization — if you rotate the token, update both.

To rotate the token:
```sh
cd worker
NEW=$(openssl rand -hex 32)
echo "$NEW"  # ← copy this, you'll need it for GitHub
echo "$NEW" | npx wrangler@latest versions secret put AUSTRIA_RELAY_TOKEN
npx wrangler@latest versions deploy
# then update AUSTRIA_RELAY_TOKEN in GitHub repo Settings → Secrets
```

---

## 7. What is public, what is private

A common question: given that the repo is public and logs are visible, what can
a random person see?

| Asset | Who can see it | Notes |
|---|---|---|
| `data/Austria.csv` and the other CSVs | **Everyone** | Public repo. The output data is intentionally public. |
| `scripts/fetch_austria.py` | **Everyone** | Public repo. Shows exactly what URLs are fetched and how data is parsed. |
| `worker/index.js` | **Everyone** | Public repo. The relay code is readable — security comes from the token, not from hiding the code. |
| `.github/workflows/fetch-austria.yml` | **Everyone** | Public repo. Shows how the workflow is triggered and what secrets it uses (by name, not value). |
| **GitHub Actions run logs** | **Everyone** | Public repo. The relay URL host is logged as `https://<host>/fetch?url=` (masked). Secret *values* never appear — GitHub replaces them with `***`. |
| The relay endpoint URL (`...workers.dev/fetch`) | **Anyone who reads wrangler.toml or logs** | The URL is not secret — it's in `wrangler.toml`. But it's useless without the token (you get `401`). |
| `AUSTRIA_RELAY_TOKEN` value | **Only repo admins** (GitHub Settings) and **Cloudflare account owner** | Never visible in logs. Can only be read back by someone with admin access to the repo or Cloudflare account. |
| `AUSTRIA_FETCH_RELAY` value | **Only repo admins** (GitHub Settings) | The full URL with host. Not sensitive in itself, but kept private as a secret anyway. |
| Cloudflare dashboard (metrics, logs, deployments, secrets) | **Only Cloudflare account owner** | No public access. |

**Bottom line:** Anyone can read the code and understand *how* it works. Nobody
outside your GitHub admin list or Cloudflare account can *use* the relay (token
required) or modify secrets.

---

## 8. The four data variants

| Variant | Output file | Source file family | Vehicle classes |
|---|---|---|---|
| `Whole` | `data/Austria.csv` | DE2 — "Fahrzeug-Neuzulassungen" Tabelle 2 | Pkw Klasse M1 (passenger cars, new) |
| `HDV` | `data/Austria_HDV.csv` | DE3 — class × fuel matrix | Lkw N2 + N3 + Sattelzugfahrzeuge (heavy trucks) |
| `Vans` | `data/Austria_Vans.csv` | DE3 — class × fuel matrix | Lkw N1, ≤ 3.5 t (light commercial vehicles) |
| `Resale` | `data/Austria_Resale.csv` | GE2 — "Fahrzeug-Gebrauchtzulassungen" Tabelle 2 | Pkw (passenger cars, every used registration: owner changes + used imports) |

**PHEV/HEV split:** For `Whole` and `Resale`, the DE2/GE2 Tabelle 2 has explicit
"darunter Plug-In" rows that let us separate PHEV from HEV. For `HDV` and
`Vans`, DE3 lumps all hybrids together in the Lkw rows — so PHEV is left blank
and HEV holds the combined lump.

**GE2 listing page:** unlike DE2/DE3 (both on the kfz-neuzulassungen page),
GE2 files are discovered on
`https://www.statistik.at/statistiken/tourismus-und-verkehr/fahrzeuge/kfz-gebrauchtzulassungen`.
Filenames vary by publication era — all three are matched, and per year the
file covering the most months wins:

| Years | Filename pattern |
|---|---|
| 2019–2021 | `kfz-gebrauchtzulassungen_jaenner_bis_<month>_<yyyy>.ods` |
| 2022–2023 | `GebrauchtzulassungenFahrzeugeJaennerBis<Month><YYYY>.ods` |
| 2024– | `KfzGebrauchtzulassungenJaennerBis<Month><YYYY>.ods` (2025 spells it `Jaennerbis`) |

The page also lists a Bundesland × Kraftstoff matrix family
(`Kfz-Gebrauchtzulassungen…Bundesland…Energiequelle…`), which has a different
layout and is deliberately excluded. Any Gebraucht-looking .ods link that no
regex matches is printed as a `[discover] NOTE:` in the logs, so future
renames surface instead of silently truncating year coverage.

### Column mapping

**Whole** (DE2 Pkw Tabelle 2) / **Resale** (GE2 Pkw Tabelle 2):

| CSV column | Source label |
|---|---|
| `BEV` | Elektro |
| `PHEV` | "darunter Plug-In" (Benzin/Elektro) + (Diesel/Elektro) |
| `HEV` | (Benzin/Elektro hybrid) − Plug-In + (Diesel/Elektro hybrid) − Plug-In |
| `PETROL` | Benzin (DE2) / Benzin inkl. Flex-Fuel (GE2) |
| `DIESEL` | Diesel |
| `OTHERS` | Pkw insgesamt − Σ above (sweeps Erdgas / LPG / Wasserstoff) |

GE2 row labels are matched on a *normalised* form (whitespace stripped, dashes
unified, trailing footnote markers removed, lowercased) because the used-car
tables write "Benzin inkl. Flex-Fuel" and put footnote digits on the Plug-In
rows. DE2 keeps its original exact-label matching.

**HDV / Vans** (DE3 class × fuel matrix):

| CSV column | Source label |
|---|---|
| `BEV` | Elektro |
| `PHEV` | _(blank — not available at Lkw row level)_ |
| `HEV` | Benzin/Elektro (hybrid) + Diesel/Elektro (hybrid) _(lumped)_ |
| `PETROL` | Benzin |
| `DIESEL` | Diesel |
| `OTHERS` | Erdgas + Flüssiggas + bivalent + Wasserstoff |

> **The DE3 mapping matches on exact label strings**, so the literal keys
> matter — they are `_DE3_FUEL_RAW` in `fetch_austria.py`:
> `Benzin`, `Benzin inkl.Flex-Fuel`, `Benzin inkl. Flex-Fuel` (both spellings
> are carried deliberately — Statistik Austria is inconsistent about the space
> after the full stop), `Diesel`, `Elektro`, `Benzin/Elektro (hybrid)`,
> `Diesel/Elektro (hybrid)`, `Erdgas`, `Flüssiggas`,
> `Benzin/Erdgas (bivalent)`, `Benzin/Flüssiggas (bivalent)` and
> `Wasserstoff (Brennstoffzelle)`. A third spelling variant, or a renamed
> column, drops silently out of the sum rather than raising — if a month's
> `TOTAL` looks light for HDV or Vans, diff the sheet's header row against
> that list first.
| `TOTAL` | sum of the above |

---

## 8b. Top BEV makes and types (`market/austria_top.json`)

Every DE2 month sheet also carries **Tabelle 7** "Pkw-Neuzulassungen nach TOP
10 Marken und Typen mit Elektroantrieb" (that month) and **Tabelle 14** (the
same, January to that month). Each has a "Marke" block and a "Marke/Type"
block of ten rows, closed by "Sonstige Pkw mit Elektroantrieb" and "Pkw mit
Elektroantrieb insgesamt" — which equals Tabelle 2's `Elektro`, i.e. the CSV's
BEV (checked every month; a mismatch publishes nothing). `build_austria_top()`
turns them into the shared schema ([03 §3.16](03-data-objects.md#316-top-brands--models-market)):
single months from Tabelle 7, the headline from Tabelle 14 of the newest
sheet — Statistik Austria's own year-to-date top 10, so it restarts every
January (`market_window_note` says so on the page). "Sonstige" is counted in
the class but never ranked (`market_top.REST`). Only BEV is published per make.
Runs with the Whole parse of the newest DE2 file (or alone when the data is
current but the top file is not), behind `market_top.guarded`; `--probe`
lists the DE2 table titles without writing anything.

## 9. End-to-end data flow

```mermaid
flowchart TD
    SA["🗄 www.statistik.at\n/fileadmin/pages/<id>/\nDE2_...ods (Pkw new)\nDE3_...ods (Lkw×fuel)\nGebrauchtzulassungen...ods (Pkw used)"]

    subgraph relay["Cloudflare Worker (relay)"]
        R["/fetch?url= endpoint\ncheck token → check host\n→ stream raw .ods bytes"]
    end

    subgraph runner["GitHub Actions Runner"]
        Script["fetch_austria.py\n_get() routes via relay\nparses .ods spreadsheet\nupserts CSV rows"]
    end

    SA -->|raw .ods bytes| R -->|raw .ods bytes| Script

    Script -->|"parse DE2 Tabelle 2"| CSV1["data/Austria.csv\n(Whole — Pkw M1)"]
    Script -->|"parse DE3 Lkw N2+N3+Sattel"| CSV2["data/Austria_HDV.csv\n(HDV — heavy trucks)"]
    Script -->|"parse DE3 Lkw N1"| CSV3["data/Austria_Vans.csv\n(Vans — ≤ 3.5 t)"]
    Script -->|"parse GE2 Tabelle 2"| CSV4["data/Austria_Resale.csv\n(Resale — Pkw Gebrauchtzulassungen)"]

    CSV1 & CSV2 & CSV3 & CSV4 -->|"git commit\n(if rows changed)"| Repo["📁 GitHub Repo"]
    Repo -->|"trigger once with the touched variants"| Render["render-country.yml\n→ R script per variant → PNGs + post"]
```

---

## 10. Operations

### Re-rotating the shared token

```sh
cd worker
NEW=$(openssl rand -hex 32)
echo "New token: $NEW"   # ← copy this for GitHub

# Set on Worker (creates a new version):
echo "$NEW" | npx wrangler@latest versions secret put AUSTRIA_RELAY_TOKEN
npx wrangler@latest versions deploy   # deploy the new version to production

# Then update in GitHub:
# Settings → Secrets and variables → Actions → AUSTRIA_RELAY_TOKEN → Update
```

### Manually triggering the workflow

GitHub → Actions → "Fetch Austria data" → Run workflow:

| Field | Typical values |
|---|---|
| Branch | `master` (for production) |
| variant | `whole` / `hdv` / `vans` / `used` / `all` |
| year | leave blank for the year of the previous month (in January: last year); set e.g. `2024` to re-fetch a specific year |
| force | check to skip the "already current" early-exit |

### Verifying the relay is reachable by hand

```sh
TOKEN="<your AUSTRIA_RELAY_TOKEN>"
RELAY="https://leraffl-gallery-feedback.xgwvfz7nrb.workers.dev"

curl -s -o /dev/null -w "%{http_code}" \
  -H "X-Relay-Token: $TOKEN" \
  "$RELAY/fetch?url=https%3A%2F%2Fwww.statistik.at%2Fstatistiken%2Ftourismus-und-verkehr%2Ffahrzeuge%2Fkfz-neuzulassungen"
# expect: 200
```

A `401` means the token is wrong. A `403` means the host is not in the
allow-list. A `502` means the Worker reached the source but got an error.

---

## 11. Troubleshooting

| Symptom in logs | Cause | Fix |
|---|---|---|
| `[net] WARNING: no relay/proxy set` | `AUSTRIA_FETCH_RELAY` secret missing from GitHub Actions | Add the secret (Settings → Secrets → Actions) |
| `relay returned 401 Unauthorized` | Token mismatch: Worker token ≠ GitHub secret | Rotate token (§10) or check both values match |
| `relay returned 403 host not allowed` | Bug in `RELAY_ALLOW_HOSTS` or wrong target URL | Check `worker/index.js` line ~323; redeploy if needed |
| `relay returned 404 Not found` | Wrong Worker URL in `AUSTRIA_FETCH_RELAY` (wrong host, missing `/fetch`) | Check the secret value ends with `/fetch?url=` |
| `ConnectTimeout` directly (no relay) | `AUSTRIA_FETCH_RELAY` unset, direct fetch attempted | Set the secret |
| `ConnectTimeout` via relay | Cloudflare's egress is also blocked (rare) | Set `AUSTRIA_PROXY` to a real EU proxy as fallback |
| `RuntimeError: no .ods found` | Statistik Austria renamed the file | Update `FILE_RE_*` regexes in `fetch_austria.py` |
| `WARNING: no GE2 files matched` (with a list of .ods links) | Used-registration filename pattern changed | The warning prints the .ods links actually on the page — adjust `FILE_RE_GE2` accordingly |
| `[Resale ...] WARNING: missing [...] (labels seen: ...)` | GE2 Tabelle-2 row labels changed | Extend `GE2_LABELS` with the new normalised label |
| `Touched variants: <none>` | Data already up to date (normal most days) | Not a problem; re-run with `force: true` to confirm |

---

## 12. What is deliberately NOT here

- **A direct runner→source path.** Blocked at the IP level; the relay is
  mandatory in CI.
- **The OGD open-data API** (`data.statistik.gv.at`). Runs on the same blocked
  infrastructure and lacks the DE2 PHEV/HEV split.
- **An open proxy.** The `/fetch` endpoint is host-allowlisted and token-gated —
  it will not relay arbitrary URLs.
- **Binary mangling.** The relay passes `.ods` bytes through verbatim. The
  zip-based `.ods` format is preserved byte-for-byte so the Python parser works
  unchanged.
- **Pre-2024 HDV/Vans data.** Statistik Austria does not publish DE3 monthlies
  before 2024. Only annual 2024 and monthly 2025-01 onward are available.
- **Resale data beyond the listing page.** The Resale backfill covers exactly the
  cumulative GE2 files linked on the kfz-gebrauchtzulassungen page; years that
  Statistik Austria has removed from the listing are not fetched.
- **A Resale split by vehicle class.** GE2's Tabelle 2 is Pkw only; there is no
  used-registration equivalent of the DE3 class × fuel matrix.
- **A `Used` (used imports) variant.** Gebrauchtzulassungen count every vehicle
  registered before "im In- bzw. Ausland", and nothing public separates the
  imports from the owner changes: not the yearly GE2 tables, not the OGD table
  (brand only), not STATcube's documented features. Checked 2026-10. The only
  route would be a Sonderauswertung from Statistik Austria (Gebrauchtzulassungen
  by previous registration abroad). Until then Austria has `Resale` but no `Used`.
