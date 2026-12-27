---
country: Romania
slug: romania
method: pdf
summary: New passenger-car registrations for Romania from two releases of the same count.
  APIA, the importers' association, publishes the month around the 9th and counts plug-in,
  full and mild hybrids separately. ACEA follows about two weeks later with exact petrol,
  diesel and LPG figures. The chart uses APIA's plug-ins and ACEA for everything else.
source_name: APIA — monthly press release (apia.ro), and ACEA — monthly registrations
source_url: https://www.apia.ro/comunicate-de-presa
source_links:
- label: APIA — monthly press releases
  url: https://www.apia.ro/comunicate-de-presa
  note: one PDF per month since January 2023, with registrations since January by brand for electric cars, plug-in, full and (since April 2025) mild hybrids
- label: ACEA — monthly new-car registrations
  url: https://www.acea.auto/
  note: relays APIA's figures with exact petrol, diesel and LPG counts, but counts plug-ins among the hybrids
underlying: Romanian vehicle register (DGPCI), processed by APIA (Asociația Producătorilor și Importatorilor de Automobile)
auth: none
cadence: daily from the 2nd to the 22nd, 12:40 UTC — APIA's release comes out around the 9th; ACEA's figures replace the provisional ones around the 25th
variants:
- Whole
variant_notes:
  Whole: New passenger cars (EU M1), the scope of ACEA's Romanian figure.
hev_split: true
hev_note: PHEV is APIA's count. HEV is ACEA's hybrid figure less APIA's plug-ins, so it holds full and mild hybrids. Range-extender cars are inside PHEV, as at APIA.
backfill: "2010 to 2017 are one row per year, 2018 to 2021 are ACEA's months with its quarterly fuel split. Plug-ins are APIA's from January 2022; from 2018 to 2021 they are monthly figures of an earlier compilation whose source is not on record."
scope_note: New passenger cars registered in Romania. Used imports, several times as many, are not counted. APIA's own total is about 1% below ACEA's, because it moves cars that serve as commercial vehicles (nearly all diesel) out of the passenger cars; the chart uses ACEA's total once it is there.
caveats:
- "A month that only APIA has published is provisional: total, BEV, PHEV and HEV are counts, diesel comes from a share with one decimal, and petrol and LPG are split like the three months before, because APIA gives them as one figure. ACEA's release replaces them about two weeks later."
- "In November 2026 APIA moved about 1,060 plug-in cars of the months before to the full hybrids without saying which months. The months January to October 2026 therefore still hold those cars as PHEV (8% of their plug-ins). They are corrected when APIA prints the same months again in 2027."
- "2010 and 2011 have a total only: the older fuel figures counted used imports. 2012 has one figure for electric and hybrid cars together, so its BEV share is unknown. Until 2017 plug-ins are inside HEV."
- "HEV holds full and mild hybrids, as for every country ACEA supplies. In January to November 2026 about half of them were mild (APIA: 28,028 full, 27,903 mild)."
- "Vans, HDV and Buses come from ACEA's quarterly commercial-vehicle report. Buses are those over 3.5 t; smaller minibuses are in Vans, where they were more than half of the electric vehicles in 2025. The electric figure there is battery-electric and plug-in together."
processing:
- title: Find the release
  text:
  - APIA lists its releases on one page per year. The fetcher picks the PDF whose name carries the month and reads every month that is still missing. A run whose month is already stored makes no request.
- title: Read the tables
  text:
  - The release prints registrations since January, this year and last, for electric cars, plug-in, full and mild hybrids. Each total is checked against the sum of its brands and against the printed change; a release that does not add up is not used.
- title: From year to date to the month
  text:
  - A month is the difference between two releases. A year later the same month is printed again, corrected; that later figure replaces the first one. If a correction inside the table makes the difference meaningless, the month's own share in the text is used and the row says so.
- title: Put it on the chart's data
  text:
  - Where ACEA has the month, only its hybrids are split into plug-in and other hybrids. Where it has not, APIA's own figures are written as provisional.
fetcher: scripts/fetch_romania.py
workflow: .github/workflows/fetch-romania.yml
fragility_doc: docs/architecture/68-source-romania.md
data_file: data/Romania.csv
---

# 68 · Source: Romania (APIA and ACEA)

**Status: since 2026-12.** Fetcher `scripts/fetch_romania.py` (+ tests
`scripts/test_fetch_romania.py`), workflow `.github/workflows/fetch-romania.yml`,
store `data/raw/romania/apia.csv` (one row per release). ACEA keeps Romania on its
always-list; `split_plugins()` in `scripts/fetch_acea.py` takes the plug-ins from
the store.

## 1. Why two sources

ACEA prints a dash for Romania's plug-in hybrids and counts them among the hybrids.
The gallery showed 0 plug-ins from 2022 on. APIA, where ACEA's figure comes from,
counts them. The two agree:

| | APIA plug-in + full + mild | ACEA hybrids |
|---|---|---|
| 2025-05 | 5,369 | 5,371 |
| 2025-10 | 6,198 | 6,201 |
| 2026-10 | 6,629 | 6,635 |
| 2026-11 | 8,441 | 8,448 |

BEV agree to within five cars a month from August 2025 on. Before that single months
differ by up to 71, because APIA corrected its year-to-date tables later; the years agree to
within 1 %. APIA alone would not do: its petrol share
includes LPG in most releases (17.5 % of the market in November 2026) and is rounded,
its total leaves out about 1 % that it moves to the commercial vehicles, and its
releases start in 2023.

| | Total, BEV | PHEV | HEV | Petrol, diesel, other |
|---|---|---|---|---|
| Source `APIA` (provisional) | APIA | APIA | APIA full + mild | diesel share × total; rest split like ACEA's last 3 months |
| Source `ACEA / APIA` | ACEA | APIA | ACEA hybrids − PHEV | ACEA |

If APIA has no figure when ACEA publishes, the plug-in share of the three months
before is used and the note starts with `PHEV estimated:`. The next APIA run
replaces it. Posts give one "Hybrid" figure while the newest row says so.

### Does it fit the gallery's definitions?

| Column / series | Holds | Definition ([09](09-glossary.md)) |
|---|---|---|
| `Whole` | new cars, EU M1, as the register files them. APIA moves about 1 % of them to the commercial vehicles because of their use; ACEA does not | fits; the provisional month is about 1 % low |
| `BEV` | battery-electric cars | fits |
| `PHEV` | plug-in hybrids incl. range extenders (REEV, 404 in November 2026) | fits (EREV counts with PHEV) |
| `HEV` | full **and** mild hybrids | as for every ACEA country; the glossary counts mild hybrids as combustion. No effect on the BEV, PHEV and ICE curves, where all of HEV is combustion |
| `PETROL`, `DIESEL` | without hybrids | fits |
| `OTHERS` | nearly all LPG, plus fuel cells and unknown | fits |
| `Vans` | N1 up to 3.5 t, incl. minibuses up to 3.5 t | the minibuses would be M2; ACEA does not separate them |
| `HDV` | lorries over 3.5 t, N2 + N3 | fits |
| `Buses` | over 3.5 t | the smaller part of M2 is missing. Eurostat counts 2,539 new buses of every size in 2025, ACEA 390 |
| `BEV` of Vans, HDV, Buses | battery-electric **and** plug-in | shown as "EV" ([38 § 3](38-source-acea-cv.md)) |

**Mild hybrids stay inside HEV** (owner's decision, December 2026), although APIA prints
them since April 2025. HEV then means the same as in the other ACEA countries and the
series has no break.

Electric vans are largely minibuses: [38 § 2](38-source-acea-cv.md).

### Same cars as ACEA (M1)

ACEA's Romanian total is the register's M1 count: it equals Eurostat's new passenger
cars. APIA's own total does not, because APIA moves passenger cars with a commercial
purpose, nearly all diesel, to the commercial vehicles.

| New cars | Eurostat (M1) | ACEA | APIA |
|---|---|---|---|
| 2023 | 144,609 | 144,611 | 142,791 |
| 2024 | 151,105 | 151,105 | 149,067 |
| 2025 | 156,800 | 156,803 | 155,855 |

- **A month ACEA has published** keeps ACEA's TOTAL, BEV, petrol, diesel and others, and
  PHEV + HEV is ACEA's hybrid figure. Only the line between PHEV and HEV is APIA's.
  Nothing in the BEV share changes against ACEA. `test_same_cars_as_acea` checks this.
- **The provisional month** has APIA's scope for about two weeks. In the twelve months to
  November 2026 its TOTAL would have been 0.5 to 1.6 % lower than ACEA's and its BEV share
  0.02 to 0.18 points higher.

## 2. Which print of a month

Every month is printed twice: in its own release and in the comparison column a
year later. The later one is used once both releases of the difference are there.
The prints differ by up to 13 % (January 2024: 604, then 582). The years 2022 to
2024 therefore hold 3,830, 5,497 and 6,338 plug-ins.

Eurostat has 3,309, 2,921 and 6,801 for those years. Its 2023 would mean a fall of
12 % in a year in which every APIA release reports growth of 20 to 88 %, so its
split is not used. Its sum of plug-in and other hybrids equals ACEA's.

## 3. Misprints seen so far

- **September 2026:** the plug-in table prints 1,866 as "Total", which is the month;
  its brands add up to 11,288, which fits the printed +76 %. The parser uses the
  brands' sum when it fits the printed change and refuses the release otherwise.
- **November 2026:** the year-to-date plug-ins rose by 1,227, but the text gives the
  month 15.1 % of 15,125 cars, 2,284. Full hybrids rose by 1,058 more than their share.
  Cars were moved between the lines. The month is taken from the share. January
  to October keep the first print until 2027.

A month is taken from its share when the two differ by more than 0.3 points beyond
rounding.

## 4. Runbook

| Symptom | Cause | What to do |
|---|---|---|
| `Not published yet` | release not out (it came between the 2nd and the 18th) | nothing; after the 22nd ACEA's release fills the month |
| Connection reset | apia.ro drops a connection now and then | the session retries six times; run it again |
| `APIA … not read: … table headings, … totals` | new layout | save the PDF, extend `HEAD` / `TOTAL`, add the layout to the tests |
| `Total …, brands add up to …` | misprint that nothing explains | read the PDF; correct the row in `apia.csv` by hand with a `note`, then dispatch with `rebuild` |
| warning `Romania hybrids` | APIA's three hybrid counts and ACEA's one differ by more than 1.5 % | compare both releases; a correction in APIA's table is the usual cause |

Offline: `python scripts/fetch_romania.py --from-dir DIR` with `DIR/YYYY-MM.pdf`.
`--rebuild` writes the CSV from the store without a download. Three 2023 releases
(April, August, October) need `pdftotext`; pdfplumber loses their tables.
