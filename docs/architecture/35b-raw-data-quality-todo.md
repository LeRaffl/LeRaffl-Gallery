# 35b · Raw Data — data-quality checklist

**Generated, not hand-written** — `python3 scripts/build_series.py` rewrites this file on every build. Items disappear when the rows behind them are fixed, so `git diff` on this file is the progress report. Nothing here is a rendering bug: every entry is a statement about what is in `data/<Country>.csv`, phrased so it can be checked against the file.

**Status:** 61 countries · 7,188 periods drawable · 137 held back · **44 of 61 files cost the chart nothing.**

---

## Tier 1 — costs bars

Ordered by what it costs. A period lost at T1M costs up to twelve bars at T12M, because a trailing window needs every month inside it (§ 7b), so the *Symptom* line is usually much larger than the row count above it.

### Japan  ·  costs 96 periods

- [ ] **94 rows where `OTHERS` carries more than 80% of `TOTAL`** — the source broke out almost nothing, so there is no mix to stack · 2012-01…2019-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2019-11…2019-12

### Singapore  ·  costs 23 periods

- [ ] **No rows for 2019-02…2019-12** — 11 periods the CSV says nothing about.
- [ ] **6 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 12-month cycle (6 of 12 rows present)) · 2022-01…2022-06
→ *Symptom:* 2 visible gaps in the chart, 17 months (worst 2019-02…2020-12).

### Iceland  ·  costs 12 periods

- [ ] **10 rows whose bands do not add up to `TOTAL`** (worst 2018-03: bands miss TOTAL by -88.1%) · 2018-01…2018-10
- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2018-11…2018-12

### Poland  ·  costs 12 periods

- [ ] `2019-06` — OTHERS drops to 0 between 2040 and 1544.59. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] `2021-01` — OTHERS drops to 0 between 2885.19 and 84.642. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] **4 rows whose bands do not add up to `TOTAL`** (worst 2018-02: bands miss TOTAL by +10.5%) · 2018-02…2018-03, 2018-05…2018-06
- [ ] **2 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (1 of 3 rows present)) · 2018-01, 2018-04
→ *Symptom:* 1 visible gap in the chart, 6 months (worst 2018-01…2018-09).

### Slovenia  ·  costs 9 periods

- [ ] **3 rows whose bands do not add up to `TOTAL`** (worst 2017-06: bands miss TOTAL by +34.4%) · 2015-06, 2016-06, 2017-06
- [ ] **3 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (2 of 3 rows present)) · 2020-02…2020-04
→ *Symptom:* 1 visible gap in the chart, 3 months (worst 2020-02…2020-05).

### Malta  ·  costs 7 periods

- [ ] **No rows for 2026-07…2026-07** — 1 periods the CSV says nothing about.
- [ ] **3 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (2 of 3 rows present)) · 2024-08…2024-10
→ *Symptom:* 2 visible gaps in the chart, 4 months (worst 2024-08…2024-11).

### Australia  ·  costs 6 periods

- [ ] **No rows for 2020-01…2020-06** — 6 periods the CSV says nothing about.
→ *Symptom:* 1 visible gap in the chart, 6 months (worst 2020-01…2020-07).

### Portugal  ·  costs 6 periods

- [ ] **3 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (2 of 3 rows present)) · 2017-08…2017-10
→ *Symptom:* 1 visible gap in the chart, 3 months (worst 2017-08…2017-11).

### Albania  ·  costs 2 periods

- [ ] `2026-03` — BEV drops to 0 between 3126 and 1115. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] `2026-03` — HEV drops to 0 between 562 and 210. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] `2026-03` — OTHERS drops to 0 between 951 and 344. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] **1 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2026-03
→ *Symptom:* 1 visible gap in the chart, 1 months (worst 2026-03…2026-04).

### China  ·  costs 2 periods

- [ ] **1 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (1 of 3 rows present)) · 2020-03
→ *Symptom:* 1 visible gap in the chart, 1 months (worst 2020-03…2020-06).

### Uruguay  ·  costs 2 periods

- [ ] **2 rows with an exactly-zero combustion side** — only the EV columns were filled and `TOTAL` computed from them · 2021-06, 2022-06

### Vietnam  ·  costs 2 periods

- [ ] **1 rows in an incomplete cycle** — the coarse figure they carry needs the whole cycle present to be summed back (incomplete 3-month cycle (1 of 3 rows present)) · 2024-03
→ *Symptom:* 1 visible gap in the chart, 1 months (worst 2024-03…2024-06).

### Peru  ·  costs 1 periods

- [ ] `2020-05` — HEV drops to 0 between 41 and 36. The row still closes to `TOTAL`, so no sum check sees it.
- [ ] **No rows for 2020-04…2020-04** — 1 periods the CSV says nothing about.
→ *Symptom:* 1 visible gap in the chart, 1 months (worst 2020-04…2020-05).

### Costs no bars, but still wrong

**Colombia**
- [ ] `2020-04` — BEV drops to 0 between 110 and 51. The row still closes to `TOTAL`, so no sum check sees it.

**Hungary**
- [ ] `2026-07` — OTHERS drops to 0 between 135 and 135. The row still closes to `TOTAL`, so no sum check sees it.

**Norway**
- [ ] `2009-01` — BEV drops to 0 between 65 and 28. The row still closes to `TOTAL`, so no sum check sees it.

**Romania**
- [ ] `2021-12` — OTHERS drops to 0 between 43 and 1420. The row still closes to `TOTAL`, so no sum check sees it.

---

## Tier 2 — the shape of the file

Real, and already handled by the pipeline. Listed so the provenance of each file is on record and so nobody re-discovers it as a bug. Fixing these buys resolution, not bars.

### Austria

- A coarse figure is written across finer rows in **`BEV`, `TOTAL`** — up to 72 rows, 2012-01…2017-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Bulgaria

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 48 rows, 2018-01…2022-01. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### China

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `ICE`, `TOTAL`** — up to 127 rows, 2010-01…2020-09. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Croatia

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 27 rows, 2019-10…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Cyprus

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `TOTAL`** — up to 24 rows, 2020-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Estonia

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 36 rows, 2018-01…2024-02. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Germany

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`** — up to 26 rows, 2012-01…2014-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Greece

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 48 rows, 2018-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Hungary

- A coarse figure is written across finer rows in **`HEV`, `PETROL`, `DIESEL`, `OTHERS`** — up to 48 rows, 2018-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Iceland

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 12 rows, 2021-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Japan

- A coarse figure is written across finer rows in **`BEV`, `PHEV`** — up to 96 rows, 2012-01…2019-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Lithuania

- A coarse figure is written across finer rows in **`BEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 60 rows, 2017-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Luxembourg

- A coarse figure is written across finer rows in **`OTHERS`** — up to 23 rows, 2011-05…2022-03. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Netherlands

- A coarse figure is written across finer rows in **`BEV`, `PHEV`** — up to 72 rows, 2011-01…2016-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Norway

- A coarse figure is written across finer rows in **`OTHERS`** — up to 9 rows, 2016-02…2022-09. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Paraguay

- A coarse figure is written across finer rows in **`HEV`** — up to 9 rows, 2017-04…2019-03. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Poland

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `DIESEL`** — up to 87 rows, 2011-01…2021-06. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Portugal

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `OTHERS`** — up to 93 rows, 2010-01…2021-03. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Romania

- A coarse figure is written across finer rows in **`HEV`, `PETROL`, `DIESEL`, `TOTAL`** — up to 45 rows, 2018-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Singapore

- A coarse figure is written across finer rows in **`BEV`** — up to 66 rows, 2016-01…2022-06. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Slovakia

- A coarse figure is written across finer rows in **`BEV`, `PHEV`, `HEV`, `PETROL`, `DIESEL`, `OTHERS`, `TOTAL`** — up to 48 rows, 2018-01…2021-12. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

### Türkiye

- A coarse figure is written across finer rows in **`BEV`, `HEV`, `TOTAL`** — up to 36 rows, 2016-01…2022-06. Recovered by summing the cycle; the cycle is then the finest resolution the chart can offer for that span.

---

## Costs the chart nothing

Argentina, Austria, Belgium, Brazil, Bulgaria, Canada, Chile, Croatia, Cyprus, Czechia, Denmark, Ecuador, Estonia, Finland, France, Georgia, Germany, Greece, Hong Kong, India, Indonesia, Ireland, Israel, Italy, Latvia, Lithuania, Luxembourg, Malaysia, Nepal, Netherlands, New Zealand, Paraguay, Slovakia, South Africa, South Korea, Spain, Sweden, Switzerland, Taiwan, Thailand, Türkiye, UK, USA, Ukraine
