# 35b · Raw Data — data-quality checklist

**Generated, not hand-written** — `python3 scripts/build_series.py` rewrites this file on every build. Items disappear when the rows behind them are fixed, so `git diff` on this file is the progress report. Nothing here is a rendering bug: every entry is a statement about what is in `data/<Country>.csv`, phrased so it can be checked against the file.

**Status:** 61 countries · 7,719 periods drawable · 196 held back · **49 of 61 files cost the chart nothing.**

---

## Tier 1 — costs bars

Ordered by what it costs. A period lost at T1M costs up to twelve bars at T12M, because a trailing window needs every month inside it (§ 7b), so the *Symptom* line is usually much larger than the row count above it.

### Japan  ·  costs 96 periods

- [ ] **94 rows where `OTHERS` carries more than 80% of `TOTAL`** — the source broke out almost nothing, so there is no mix to stack · 2012-01…2019-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2019-11…2019-12

### Portugal  ·  costs 48 periods

- [ ] **46 rows whose bands do not add up to `TOTAL`** (worst 2010-01: bands miss TOTAL by -100.0%) · 2010-01…2013-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2013-11…2013-12

### Poland  ·  costs 36 periods

- [ ] **34 rows whose bands do not add up to `TOTAL`** (worst 2011-01: bands miss TOTAL by -100.0%) · 2011-01…2013-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2013-11…2013-12

### Austria  ·  costs 12 periods

- [ ] **10 rows whose bands do not add up to `TOTAL`** (worst 2012-01: bands miss TOTAL by -99.9%) · 2012-01…2012-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2012-11…2012-12

### Australia  ·  costs 6 periods

- [ ] **No rows for 2020-01…2020-06** — 6 periods the CSV says nothing about.
→ *Symptom:* 1 visible gap in the chart, 6 months (worst 2020-01…2020-07).

### Romania  ·  costs 2 periods

- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2010-06, 2011-06

### Uruguay  ·  costs 2 periods

- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2021-06, 2022-06

### Malta  ·  costs 1 periods

- [ ] **No rows for 2026-07…2026-07** — 1 periods the CSV says nothing about.
→ *Symptom:* 1 visible gap in the chart, 1 months (worst 2026-07…2026-08).

### Costs no bars, but still wrong

**Colombia**
- [ ] `2020-04` — BEV drops to 0 between 110 and 51. The row still closes to `TOTAL`, so no sum check sees it.

**Hungary**
- [ ] `2026-07` — OTHERS drops to 0 between 135 and 135. The row still closes to `TOTAL`, so no sum check sees it.

**Norway**
- [ ] `2009-01` — BEV drops to 0 between 65 and 28. The row still closes to `TOTAL`, so no sum check sees it.

**Peru**
- [ ] `2020-05` — HEV drops to 0 between 41 and 36. The row still closes to `TOTAL`, so no sum check sees it.

---

## Tier 2 — the shape of the file

Real, and already handled by the pipeline. Listed so the provenance of each file is on record and so nobody re-discovers it as a bug. Fixing these buys resolution, not bars.

### Austria

- A coarse figure is written across finer rows in **`BEV`** — up to 12 rows, 2012-01…2012-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Bulgaria

- A coarse figure is written across finer rows in **`PHEV`** — up to 9 rows, 2018-05…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### China

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `ICE`, `TOTAL`** — up to 127 rows, 2010-01…2020-09. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Estonia

- A coarse figure is written across finer rows in **`OTHERS`** — up to 12 rows, 2018-06…2024-02. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Germany

- A coarse figure is written across finer rows in **`BEV`, `HEV`** — up to 26 rows, 2012-01…2014-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Italy

- `time_interval` says **quarterly** on 24 rows whose spacing is **monthly**. Nothing reads the label except § 3.2b (a row alone in its cycle), but it misleads every future consumer.

### Japan

- A coarse figure is written across finer rows in **`BEV`, `PHEV`** — up to 96 rows, 2012-01…2019-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Luxembourg

- A coarse figure is written across finer rows in **`OTHERS`** — up to 23 rows, 2011-05…2022-03. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Norway

- A coarse figure is written across finer rows in **`OTHERS`** — up to 9 rows, 2016-02…2022-09. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Paraguay

- A coarse figure is written across finer rows in **`HEV`** — up to 9 rows, 2017-04…2019-03. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Poland

- A coarse figure is written across finer rows in **`BEV`** — up to 42 rows, 2011-01…2015-06. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Portugal

- A coarse figure is written across finer rows in **`BEV`, `PHEV`** — up to 60 rows, 2010-01…2014-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Türkiye

- A coarse figure is written across finer rows in **`BEV`, `HEV`, `TOTAL`** — up to 36 rows, 2016-01…2018-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

---

## Costs the chart nothing

Albania, Argentina, Belgium, Brazil, Bulgaria, Canada, Chile, China, Croatia, Cyprus, Czechia, Denmark, Ecuador, Estonia, Finland, France, Georgia, Germany, Greece, Hong Kong, Iceland, India, Indonesia, Ireland, Israel, Italy, Latvia, Lithuania, Luxembourg, Malaysia, Nepal, Netherlands, New Zealand, Paraguay, Singapore, Slovakia, Slovenia, South Africa, South Korea, Spain, Sweden, Switzerland, Taiwan, Thailand, Türkiye, UK, USA, Ukraine, Vietnam
