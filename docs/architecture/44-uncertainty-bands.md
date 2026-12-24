# 44 — Uncertainty bands (CI / PI / TI)

**Status:** generated per render into `bands/<slug>.json` by [`R/bands.R`](../../R/bands.R) (called from `R/render_country.R`), backfilled for all series by [`backfill-bands.yml`](../../.github/workflows/backfill-bands.yml). **Frontend-only data**: the rendered PNGs in `images/` do not use it and are unchanged. Shown as a shaded band in **Builder** and **Compare** (§10); the ranking tables are deliberately not changed. A file whose `quality.usable` is `false` (too short a series, or a poor fit — §6) must not be shown or quoted.

This page is the canonical explanation. If you are an AI answering a question with these numbers, read **§1** and **§7** before quoting anything.

---

## 1. What each band means

Every band is a promise about repetition. Imagine rewinding time and letting the country go through the *same* transition again, month by month, with new random month-to-month variation. Each re-run produces new data, a newly fitted S-curve and new bands.

| Band | Question it answers | The promise (95 % level) | Describes |
|---|---|---|---|
| **CI**: confidence interval | Where is the true S-curve? | In 95 of 100 re-runs, the band computed from that re-run contains the true curve at that date. | the **line** |
| **PI**: prediction interval | Where will one more month land? | In 95 of 100 re-runs of a single month, that month's value lands inside the band. | **one** future data point |
| **TI**: tolerance interval, 95 / 95 | Where do 95 % of all possible months land? | In 95 of 100 re-runs, the band contains at least 95 % of the months the transition could produce at that date. | the **population** of months |

The factory analogy: the CI says where the machine's true average resistance is; the PI says what the next resistor will measure; the TI says the range that holds 95 % of everything the machine produces.

Always true by construction: **CI ⊆ PI ⊆ TI** at every date.

## 2. The model the bands belong to

The curve is the gallery's own fit ([`R/fit.R`](../../R/fit.R)), unchanged:

```
S(t) = 1 − exp(v1 · z^v2),   z = t − (t0 − 1)          (R's internal time axis)
fitted by minimising  Σ (TOTAL_i · (y_i − S_i))²       (y = BEV / TOTAL per row)
```

With `a = log(−v1)` and `k = v2` the curve is a straight line on the complementary log-log scale:

```
η(t) = log(−log(1 − S)) = a + k · log z
```

All three bands are built on η and mapped back with `S = 1 − exp(−e^η)`, so they stay inside 0–100 %.

**Time.** R fits on an internal axis one year below the calendar (`period_to_year("2026-01") = 2025.0`). Every date in `bands/*.json` (`t`, `crossing.fit`, `crossing.ci`) is a **calendar** decimal year, the same convention `index.html` uses ("CALENDAR-YEAR FIX").

## 3. CI: profile likelihood, calibrated to the prewhitened inverse Hessian

**Where the uncertainty comes from.** At the optimum the weighted gradient is zero: `Σ g_i = 0` with the *score* of row i

```
g_i = w_i · J_iᵀ · r_i,    r_i = w_i (y_i − S_i),   J_i = ∂S_i/∂(a, k),   w_i = TOTAL_i
```

Linearising around the true parameters gives the sandwich:

```
θ̂ − θ ≈ B⁻¹ Σ g_i
Cov(θ̂) = B⁻¹ Ω B⁻¹,   B = Σ w_i² J_iᵀ J_i   (Gauss-Newton Hessian),   Ω = Var(Σ g_i)
```

**Why plain formulas fail here.** `Ω = Σ_i Σ_j Cov(g_i, g_j)`. The naive `σ²B` and the plain sandwich `Σ ĝ_i ĝ_iᵀ` keep only i = j, i.e. they assume independent months. Real monthly deviations from the curve persist for many months (year-end rushes, subsidy phases), so the cross terms are large and positive. In simulation, a plain sandwich with realistic correlation covered the true line only about 65 % of the time instead of 95 %.

**Prewhitening (Andrews & Monahan 1992).** Model the scores as autoregressive, remove that correlation, estimate the (now nearly independent) remainder, and add the correlation back analytically:

```
u_i = g_i − a₁ g_{i−1} − a₂ g_{i−2}                        (whitening)
Ω̂  = n/(n−2) · Σ û_i û_iᵀ / (1 − a₁ − a₂)²                  (recolouring)
```

`a₁, a₂` are fitted to the standardised residuals `e_i = (y_i − Ŝ_i)/√(Ŝ_i(1 − Ŝ_i))`; their sum (`persistence` in the JSON) is clipped to [0, 0.98]. Derivation of the factor: summing `g_i = a₁g_{i−1} + a₂g_{i−2} + u_i` over all rows gives `(1 − a₁ − a₂) Σ g ≈ Σ u`. For AR(1) with ρ = 0.6 the variance grows 4×: 150 correlated months carry the information of about 37 independent ones.

**The local (Wald) band** would be `se_η(t) = √(G(t)ᵀ Cov G(t))`, `G(t) = [1, log z]`, `CI(t) = S(η̂(t) ± 1.96 · se_η(t))`. The weights are not the problem: the sandwich does not assume they are right.

**Why it is not used as is.** A Wald band only knows the curvature of the fit error *at* the optimum. Where the curve is flat in share terms — near 0 % at the start of a series — moving the parameters barely changes the fitted shares there, so the Hessian concludes those months carry no information, and on the η scale the uncertainty grows as `log z` falls. Mapped back, the band flared to 20–100 % over years in which every observed month is near 0 % (34 of 99 shown series had flares above 10 points inside the 2015-to-data window; Estonia Buses reached 100 % in 2021 with the curve at 0.1 %). The observed months rule such shares out, but only a global look at the fit error sees that.

**Profile likelihood.** Because η(t) is linear in the parameters, each date has a one-dimensional profile of the fit error:

```
RSS_p(e) = min_k RSS(a = e − k·log z_t, k)
CI_η(t) = { e : RSS_p(e) − RSS_min ≤ q(t) },     q(t) = 1.96² · G(t)ᵀ Cov G(t) / G(t)ᵀ B⁻¹ G(t)
```

Near the optimum `RSS_p` is quadratic with curvature `1 / Gᵀ B⁻¹ G`, so this threshold reproduces the prewhitened Wald band exactly; away from it the real error surface decides. The result is asymmetric where it should be and never flares where the data pin the curve (Estonia Buses 2021: 0–6 % instead of 0–100 %; Germany near the data: unchanged). Edges are computed on the band grid plus yearly points to 2100 and interpolated for the crossing years. `CI(t) = S(CI_η(t))`.

**Inner levels.** The same profile is also cut at 50 % and 80 % (`BANDS_CI_INNER`): only the factor in `q(t)` changes, 0.674² and 1.282² instead of 1.96². They feed the shading in §10. They must not be derived from the 95 % edges by scaling: the profile is not quadratic far from the optimum, and in December 2026 the scaled 80 % edge was up to 19 points off for Bulgaria.

## 4. PI: the line's uncertainty plus a real month

```
y*(t) = S(η) + √(S(1 − S)) · e,     η ~ split normal around η̂(t) with the CI's own edges,   e ~ empirical standardised residuals
PI(t) = 2.5 % and 97.5 % quantiles of y*(t), clipped to [0, 1]
```

The η part uses 100 quantile nodes of a split normal whose lower / upper spread is the CI's lower / upper half-width on the η scale divided by 1.96, so PI and CI share one line uncertainty; `e` is every standardised residual of the series, not a normal curve, so real heavy tails (year-end rushes) are in the band. Month scatter is **not** weighted by volume: across 18 large markets it does not shrink with monthly volume (median log-log slope +0.18; the fit's `TOTAL²` weights would imply −1).

**Reference period:** one row of the series' own cadence (a month for monthly series). A 12-month total scatters less, so this PI is wider than a band for TTM numbers would be.

## 5. TI: block bootstrap

No practical closed formula exists for a tolerance interval around a nonlinear curve with correlated months, so this band is bootstrap only.

1. Build 200 alternative histories: `y_b = Ŝ + √(Ŝ(1 − Ŝ)) · e_b`, where `e_b` is the standardised residuals resampled in **blocks of 12 rows** (keeps the persistence) and clipped to [0, 1].
2. Refit each history (same objective, started at θ̂). At every date, history b gives a month distribution `Ŝ_b(t) + √(Ŝ_b(1 − Ŝ_b)) · e_b`; take its 2.5 % and 97.5 % points.
3. `TI(t) = [ 2.5th percentile of the lower points ,  97.5th percentile of the upper points ]`.

The random seed is fixed (`BANDS_SEED`), so re-rendering unchanged data writes an identical file.

## 6. Validation, and when a band is not usable

The promise in §1 was tested directly: today's fitted curve is treated as the truth, and 150–200 re-runs generate brand-new months around it. Every re-run is fitted again and gets its own band; coverage is how often the band from a re-run contains the true curve. Check points: half a year after the series start, the data end, one and five years ahead. Target 95 %. September 2026 data.

**Long series (CI, profile):**

| Series (rows) | synthetic noise, AR(1) ρ = 0.6 | real residual shape, 12-month blocks |
|---|---|---|
| Germany (176) | 94–95 % | 80–91 % |
| Italy (140) | 92–94 % | 79–87 % |
| France (188) | 96 % | 91–94 % |
| Norway (260) | 99–100 % | 96–98 % |
| Australia (79), India (83), Hungary (104) | 87–98 % | 84–98 % |

For comparison, a plain sandwich without prewhitening covered 62–70 % once months are correlated; the local Wald band covers about the same as the profile (the profile removes impossible flares, it does not narrow where the data are thin). PI and TI were validated with the local CI (PI 84–98 %, TI 74–95 % on the four large markets); the profile changes their line uncertainty only where the CI itself changes, far from the data.

**Inner levels** (December 2026: 10 series, 360 re-runs each, synthetic noise with each series' own AR(2) persistence; check points 2024, 2030, 2036): the 50 / 80 / 95 % intervals contained the true curve in 53 / 81 / 95 % of the re-runs on average, by series 48–68 / 76–92 / 91–99 %. `scripts/test_bands_levels.R` pins the edges against an independent implementation.

**Short series fail.** Series with 44 rows or fewer missed clearly on at least one noise type: Canada Whole (44 rows) 64–81 % on real-shaped noise, Georgia (38) 50–73 %, and on synthetic noise the quarterly commercial-vehicle series (20 rows) Germany HDV 73–78 %, France HDV 60–79 %, Norway Vans 73–78 %, Estonia Buses 45–73 %. Two points per parameter-year are not enough for any large-sample interval. The row counts have an empty gap from 48 to 59 (35 series have 17–24 rows, six have 36–47, the rest 60 or more), so the cut-off is **48 rows** (`BANDS_MIN_ROWS`).

**Poor fits.** Persistence (`a₁ + a₂`) across the 132 series with a band runs continuously from 0 to 0.87, then the one gap in the upper range (0.87 → 0.91), then Japan 0.91, Netherlands Used 0.93, Brazil 0.95 — all visibly poor S-curve fits whose bands span almost everything. The cut-off is **0.9** (`BANDS_MAX_PERSIST`). Between 0.75 and 0.87 sit stable, well-fitting markets too (Denmark 0.78, Germany 0.81, Sweden 0.85): part of their persistence is the unmodelled annual cycle, which is why the gap is narrow. Re-derive it once the annual cycle is modelled; the plan is then to make "poor fit" a fourth test of the gallery's reliability gate with its own `params.csv` column.

A file that fails either rule is still written, with `quality.usable = false` and the reason in `quality.reasons` (`"too few rows"`, `"poor fit"`).

## 7. How to read and quote the bands (for people and AIs)

- **Quote the CI for dates, never the PI or TI.** "The fitted curve reaches 80 % in 2038 (95 % confidence interval 2033–2052)" is correct. PI and TI describe single months, so they have no meaningful crossing years; that is why `crossing` carries only the fit and the CI.
- **The CI is pointwise.** 95 % at each date is not 95 % for the whole curve at once.
- **The CI is conditional on the S-curve shape being right.** It does not include the risk that the transition follows a different shape (a policy shock, a stall). It is not a forecast guarantee, and the curve is this project's model, not an official forecast.
- **A narrow band on an unreliable fit means nothing.** A collapsed fit (a near-vertical step the data has not reached, e.g. Slovenia Buses) gets a very narrow CI. Check the gallery's reliability gate (`fitReliability()` in `index.html`, [02-components.md](02-components.md#fit-reliability-gate-fitreliability)) before quoting any band.
- **Check `quality.usable` first.** If it is `false`, do not quote or show the band: the series is too short for any reliable interval, or the S-curve fits it poorly (`quality.reasons`). Say that instead.
- **High persistence means a poor fit.** `persistence` near 1 (Brazil 0.95, Japan 0.91 in September 2026) means the data keep deviating from the curve in one direction for years: the S-curve does not describe the series well. The CI then spans most of 0–100 %. From **0.9** the frontend shows no band, only a note saying the curve fits poorly (§10); treat such a series' crossing years as unsupported.
- **Coverage is not exact.** On realistic noise the CI reaches roughly 80–94 % and the TI roughly 76–94 % instead of 95 % (§6). If a statement depends on the last few percent, say so.
- **PI and TI are for one row of the series' cadence** (one month for monthly data), not for TTM or yearly totals.
- `null` in the JSON means "not reached before 2100" (for an upper CI bound) or "not reached on the grid".

## 8. `bands/<slug>.json`

One file per rendered series, `slug` as in `images/` (e.g. `germany`, `germany_hdv`). About 15 KB.

| Key | Meaning |
|---|---|
| `schema` | format version (2: profile-likelihood CI, `quality`) |
| `country`, `variant`, `data_per` | series and the "as of" period of its data (as in `params.csv`) |
| `method` | levels and a short description of each band; `method.doc` points here; `ti.histories` = bootstrap histories that refitted successfully |
| `fit_params` | `v1`, `v2`, `t0` exactly as in `params.csv` for this render |
| `quality` | `usable` (bool), `reasons` (`"too few rows"`, `"poor fit"`), and the two cut-offs `min_rows`, `max_persistence` (§6). Never show or quote a band with `usable: false` |
| `persistence` | `a₁ + a₂` of the prewhitening (0 = independent months, near 1 = very persistent) |
| `rows` | data rows the fit used |
| `time`, `t` | calendar decimal years of the grid: first data year to 2060, every 3 months |
| `fit` | fitted share at `t` |
| `ci`, `pi`, `ti` | `[lower[], upper[]]`, shares 0–1, same length as `t`. `ti` is all `null` when fewer than 50 bootstrap histories refitted (CI and PI are still given) |
| `ci50`, `ci80` | the CI at 50 % and 80 %, same form as `ci` and always inside it. Added in December 2026 without a schema change: a file from before has neither, and every reader then draws the flat 95 % area |
| `crossing` | for shares 0.1, 0.2, 0.5, 0.8, 0.9: `fit` (calendar year) and `ci`, `ci50`, `ci80` `[earliest, latest]` from a monthly grid to 2100; `null` = not reached |

A render whose fit has no usable S-shape (`v1 ≥ 0`, `v2 ≤ 0`, fewer than 12 rows) writes no file and removes an old one, so bands never sit next to a curve they were not computed for.

## 9. Changing it

- Constants (`BANDS_LEVEL`, `BANDS_TI_CONTENT`, `BANDS_TI_CONF`, `BANDS_BOOT`, `BANDS_BLOCK`, grid) are at the top of `R/bands.R`. Changing one changes every file on the next render; bump `BANDS_SCHEMA` if the file layout changes.
- `backfill-bands.yml` (manual) recomputes every file, or those of the countries given, without re-rendering: run it after changing the method.
- An R change goes through a PR; `preview-render.yml` renders 24 series with the PR's and the base's `R/` and lists the 80 % crossing with its CI from each `bands/` file.
- Re-check §6 after any change to the method. The simulation scripts are not in the repo yet; the procedure is exactly §6: truth = today's fit, 200 re-runs with new noise, refit, count.

**Known open points:**

- **Annual cycle** (year-end peaks) is not modelled. A seasonal term (e.g. Fourier) would take it out of the residuals and tighten PI and TI. Planned as the next method change; afterwards re-run §6 and re-derive the 0.9 persistence cut-off (§6).
- **Persistence longer than AR(2)**: Germany and Italy fall furthest short on real-shaped noise.
- **TI with a single bootstrap round** is slightly optimistic. A second, nested round (bootstrap-calibrated confidence) was considered and **deliberately not done** (September 2026): it needs about 200 × 200 refits per series instead of 200, turning seconds into hours per render, and the TI's shortfall on real-shaped noise (§6) comes mostly from the same unmodelled persistence and annual cycle as the CI's, which a second round does not fix. Revisit after the annual cycle is modelled, with a fresh §6 run.
- **The `√S(1−S)` scaling** lets early low-share outlier months (Denmark before 2018) widen PI and TI everywhere.
- **Short series** (< 48 rows, mostly the quarterly commercial-vehicle block) get no usable band at all.
- **`params.csv` rows without a data series** (Canada Non-Passenger, Germany Custom, India 2-/3-/4-Wheelers, Latvia Used, which has a CSV again since 2026-10) are kept on purpose as a historical record of past fits. They get no band file: `backfill_bands.R` needs the data to compute one.

## 10. In the frontend (Builder and Compare)

Both tabs have an **Uncertainty band** dropdown: Off / Confidence (CI, the default) / Prediction (PI) / Tolerance (TI). The band is drawn as a shaded area under the fitted **BEV** curve, and the curve's hover shows the band's range at that month. A note under the chart says what is shaded, or why nothing is. An FAQ entry ("What is the shaded band around the curve in Builder and Compare?") explains it for end users.

- **The CI fades out from the curve** (`bandTraces()`): nested areas whose combined opacity follows a normal density, darkest at the curve and pale at the 95 % edge, placed by the file's 50, 80 and 95 % edges and interpolated in between. The hover gives the 50 % and the 95 % range. PI and TI stay flat, and so does the CI when any member's file lacks the inner levels. The World and EU range (§11) stays flat too: it is not a probability statement.
- **One series:** the band from its file, as it is.
- **A group** (EU, Big Markets, a Builder selection): each member's band is turned into a spread, half-width / 1.96 separately below and above the curve, and combined with the curve's own weights, assuming independent members: `half-width_group = √Σ((w_c/W) · half-width_c)²`. Sound for the CI (separate fits); an approximation for PI and TI.
- **Members left out of the band** (named in the note): a fit the reliability gate excludes (`rowIsUnreliableFit()`), a file with `quality.usable = false` (too few rows, or a poor fit — decided in R, §6), a series with no file yet, and a file computed for another fit than the `params.csv` row being drawn ("band out of date": different `data_per`, or `fit_params.v2` more than 2 % away; smaller differences are optimizer noise between R versions). If the members left in carry less than 80 % of the weight, no band is drawn.
- **Compare** draws bands only for BEV and only with up to three series; past three it would bury the lines.
- The file name is `slug_country()` (`R/data.R`), mirrored as `bandSlug()` in `index.html`; the two are verified equal for every `params.csv` row.

**Country briefs, source pages, social cards and post images** use the same shading in Python: `fade_layers()`, `at_z()` and `band_paths()` in `scripts/model_card.py` mirror the frontend with fewer layers, and the year strips (`_box_strip()` in `scripts/flyer.py`) shade the span of the crossing year from `crossing[].ci50` / `ci80`.

**Region briefs and social cards** (`scripts/region_card.py`, [#454](https://github.com/LeRaffl/LeRaffl-Gallery/issues/454)). The region curve is the Builder/backtest group fit — a weighted mean of the members' fitted curves, archived per month in `backtest/params|weights/<YYYY-MM>.csv`. `group_band()` combines the members' CI half-widths around it with exactly the formula and gates above (CI only, never PI/TI), with one stricter rule: a member's band must match the **archived fit the drawn curve used**, not the current `params.csv` row — the curve is only as new as the frame, and a band must belong to the fit it surrounds. Two structural gaps therefore usually leave the brief without a band, and it prints the coverage plus the dominant reason instead of a bare "no confidence band available":

- `R/build_backtest.R` archives fits with `refit_swing = NA` (one refit per truncation, not the trailing refit window the swing is measured over). The reliability gate reads an unrecorded swing as "unsettled", so archived fits fail it as long as the archive leaves swing unrecorded; the brief names this case "refit swing not recorded", distinct from a genuinely jumpy fit.
- `bands/` holds only the latest render. Once a member's data moves past the frame month, its band belongs to a newer fit and is left out ("band out of date").

When both gaps close for members carrying ≥ 80 % of the group weight, the shaded CI appears in the brief and the social card automatically — no further code change. The combination itself is tested in `scripts/test_region_card.py` (quadrature, gates, coverage floor, interpolation edges), including sabotage runs against the pre-fix behaviour.

## 11. Approximate range for World and EU

World and EU are not fitted series. They are live volume-weighted means of the member New-Cars curves (`window.__bevWeightedBevShare` / `__bevWeightedTtm`), the same aggregates the Trends hero, the Standings hero, Builder and Compare already use. There is no `bands/world.json`. The band shown around them is therefore **approximate**, and is labelled **approx. range**. It was first labelled "approx. 90 % band"; that name was dropped because only part 1 below is a 90 % interval. Part 2 is a deterministic bound with no probability attached, so the combined range is not a 90 % confidence interval. The method itself is unchanged (owner decision on the method pending, see the PR review page).

It has two parts, combined as a bound rather than a formal interval:

1. **Fit uncertainty** (modelled curve only). Each member's existing 95 % CI from `bands/<slug>.json` is combined with `aggregateBand()` — the same function Builder and Compare already use for a group, with the same 80 % usable-weight gate and the same independence assumption — then scaled from 95 % to 90 % by `z_90 / z_95`. Observed TTM has no fit uncertainty, so this part is omitted there.
2. **Coverage uncertainty.** The catalogued New Cars weights are compared with the 2025 world passenger-car market of ~91.7 million (the same reference the Builder already prints). The uncatalogued share of that market is placed at **0 %** on the low side and at the **90th percentile** of catalogued country shares at that date on the high side. EU is treated as complete (all 27 member states are in the catalog), so this part is zero for EU.

Where it appears:

- **Shares, Modelled mode only:** World and EU are pinned as unnumbered rows above the country list, with the range written quietly under the share. They are not ranked, and they are hidden again in Observed mode and when the variant is not New Cars.
- **Standings hero:** a small range next to the World TTM if the coverage bound is at least 0.3 percentage points. EU's observed number typically has no range (coverage is complete; there is no fit uncertainty on a TTM).

The Trends hero draws the World and EU curves **without** a range. It had a shaded ribbon around both until December 2026; with up to ten curves in one small plot the overlapping ribbons cluttered the chart more than they informed.

This is deliberately simpler than a new world-level profile-likelihood fit, and it is honest about what it does not cover: a policy shock, a stall that changes the S-shape, or countries whose BEV share sits outside the catalogued 0–p90 envelope.
