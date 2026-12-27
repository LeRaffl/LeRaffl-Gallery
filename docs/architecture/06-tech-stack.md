# 06 · Tech Stack

What runs where, what version, what package.

## Language and runtime matrix

| Layer | Tech | Where | Version constraint |
|---|---|---|---|
| Frontend rendering | HTML5 + CSS3 + ES2020 JavaScript | `index.html` | Whatever evergreen browsers support today; no transpiler |
| Edge compute | JavaScript (V8 isolate, Workers runtime) | `worker/index.js` | `compatibility_date = 2026-04-25` in `wrangler.toml` |
| Data pipeline | R | `R/*.R`, `build_manifest.R` | R 4.6.1 in CI, from the prebuilt image `ghcr.io/leraffl/r-render` ([63](63-r-render-image.md)) |
| CI orchestration | YAML for GitHub Actions | `.github/workflows/*.yml` | GitHub Actions current |
| Build / packaging | None | — | Static site, no bundler |

## R package dependencies

### Render-country pipeline (`R/*.R`, used by `render-country.yml`)

| Package | Used in | Why |
|---|---|---|
| `ggplot2` | plots.R | All plotting |
| `scales` | plots.R | `unit_format`, `percent_format` axis labels |
| `grid` | plots.R | `rasterGrob` for flag overlays |
| `png` | render_country.R | Read flag PNG into a raster |
| `ggtext` | plots.R | `element_markdown` for rich-text caption |
| `viridis` | plots.R | TTM stack colour palette |
| `showtext` | render_country.R | Render FontAwesome glyphs in captions |
| `sysfonts` | render_country.R | `font_add` for FA OTF files |
| `glue` | render_country.R | String interpolation for the social caption |

`R/fit.R` and `R/upsert.R` are pure base R — no extra packages.

### Manifest builder (`build_manifest.R`, used by `build-manifest.yml`)

| Package | Why |
|---|---|
| `jsonlite` | Write JSON |
| `stringr` | Filename parsing |
| `dplyr` | Frame manipulation |
| `lubridate` | Date parsing from filename suffix |
| `purrr` | Map over images/ tree |
| `fs` | Filesystem traversal |
| `tibble` | Lightweight frame |

### Legacy local R (off-repo)

The maintainer's per-country scripts pull `gert` (Git ops), `readxl`, `tidyr`, `reshape2`, `xts`, `tidyquant`, `patchwork`, `lubridate`, `ggcorrplot`, `gridExtra`, `htmltools`, `fontawesome`, `emojifont`, on top of the render-pipeline set. None of those are needed in CI.

## Frontend dependencies

The page intentionally has **zero JS dependencies**. No React, Vue, jQuery, lodash, d3. Implementation:
- Plotly is loaded **on demand** from a CDN: `ensurePlotly()` adds the script the first time a view needs it (Builder, Compare, Fleet, …). Home, Charts, Standings and Sources never load it.
- All other interactivity is hand-rolled vanilla DOM manipulation.

CDN inclusions (current):
- Plotly via CDN script tag (used in Builder, Fleet)
- That's it

## Worker dependencies

Pure ES module. No npm dependencies, no build step. The Workers runtime supplies `fetch`, `Request`, `Response`, `URL`, `caches`, KV bindings, `btoa`/`atob`. All HTTP work is direct `fetch`.

`wrangler.toml` declares:
```toml
name               = "leraffl-gallery-feedback"
main               = "index.js"
compatibility_date = "2026-04-25"
account_id         = "<redacted>"
preview_urls       = false

[observability]
enabled = true
[observability.logs]
enabled = true

[vars]
GITHUB_OWNER = "leraffl"
GITHUB_REPO  = "leraffl-gallery"

[[kv_namespaces]]
binding = "RATE_KV"
id      = "<redacted>"
```

## CI runner stack

Every job runs on **`runs-on: ubuntu-24.04`**, pinned on purpose instead of
`ubuntu-latest`. GitHub moves `ubuntu-latest` to Ubuntu 26.04 in November 2026,
and that image ships different system tools: Python 3.14 instead of 3.12 as the
system Python, and newer `tesseract`/`poppler`/ImageMagick from apt. Turkey and
China read their numbers through OCR, and Italy and Colombia through
`pdftotext`, so a silent tool upgrade could change parsed values, not just break
a build. `fetch_turkey.py` also calls ImageMagick's `convert`, which ImageMagick 7
replaces with `magick`. Move to `ubuntu-26.04` deliberately: the monthly
`runner-canary.yml` compares the pinned image with the next one, and
[56-runner-upgrades.md](56-runner-upgrades.md) holds the risk register and the
checklist for the move.

All actions are on their Node 24 majors. Node 20 actions are deprecated on
GitHub-hosted runners, so don't reintroduce a Node 20 major when copying an old
workflow.

- `actions/checkout@v5` — pull source
- `actions/setup-python@v6` — Python for the fetchers and generators
- R jobs run in the container `ghcr.io/leraffl/r-render:v<N>` (R + packages preinstalled, [63](63-r-render-image.md)); `r-lib/actions` is no longer used and `check-r-image.yml` keeps it out
- `docker/login-action@v4`, `docker/setup-buildx-action@v4`, `docker/build-push-action@v7` — `build-r-image.yml` and the steps that `docker run` the R image
- `actions/upload-artifact@v6` / `actions/download-artifact@v7` — debug dumps and the render preview
- `EndBug/add-and-commit@v10` — commit and push outputs back. Every use of it in this repo sets
  `pull: '--rebase --autostash'`: CI pushes its own commits (manifest, source pages, renders,
  other fetchers) to the same branch, so a job that pushes without rebasing first can lose the
  race and drop the commit it just built — see [05-flows.md § Issues hit in production](05-flows.md).
  `render-country.yml` uses `scripts/commit_render.py` instead, because many renders push at once.

## Hosting / SaaS

| Service | Tier | What it runs |
|---|---|---|
| GitHub | Free public repo | Source, Issues, PRs, Actions, Pages |
| Cloudflare Workers | Free | The edge worker |
| Cloudflare Workers Builds | Free | Auto-deploys the worker on every push to `master` that touches `worker/` — `npx wrangler deploy` runs in a Cloudflare-managed build container, no local CLI needed. Configured per-Worker in the dashboard (Settings → Builds → Connect to Git). |
| Cloudflare KV | Free (under 1k writes/day, 100k reads/day) | Rate-limit counters |
| Posit Public Package Manager | Free | R package binaries for CI |

No paid services in the critical path. The Cloudflare account does not have a billing card attached for this project.

## Why "no build step" everywhere

For a one-maintainer project documenting public data, every minute spent fixing a Webpack config or Babel preset is a minute not spent on data quality. The codebase is small enough that vanilla JS + plain R + plain CSS is faster to evolve than any framework. If this project ever grows past one maintainer, this is a decision to revisit.

## See also

- [02-components.md](02-components.md) — what each runtime is hosting
- [08-deploy-ops.md](08-deploy-ops.md) — install/deploy commands per layer
