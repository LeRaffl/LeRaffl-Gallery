# 67 · Corrections of past rows (December 2026)

An audit in December 2026 compared every European `Whole` series with ACEA's
own monthly car totals and quarterly fuel tables and with Eurostat's year
figures, and Singapore, Türkiye, Chile and Vietnam with their national
sources. This page says what was wrong, what the rows hold now and what was
left alone. The corrections are code: one function per country in
[`scripts/backfill_fuel_corrections.py`](../../scripts/backfill_fuel_corrections.py),
run once, reproducible, and without effect when run again
(`scripts/test_backfill_fuel_corrections.py`). Vietnam is corrected in its own
components file ([64 § 2a](64-source-vietnam.md)).

Invariant 3 ("don't rewrite the past") protects old labels and definitions. It
does not protect wrong numbers; the owner asked for these corrections.

## 1. Rules

1. **A counted figure replaces an estimate, never the other way round.**
   Counted monthly BEV and PHEV stay. Only what was not counted is split.
2. **ACEA's quarter by fuel, spread by the month's car registrations.** Every
   month adds up to its TOTAL, every quarter to ACEA's count. Inside a quarter
   the share is constant; that is all the source says.
3. **`monthly_est`** marks a row whose BEV or TOTAL is such an estimate (drawn
   hollow). A row with counted BEV and TOTAL stays `monthly`, and its note says
   which fuels are split.
4. **Not in the source means empty, never `0.0`.**
5. **Every changed row says so in `notes`**, with the table it came from.

Of ACEA's two prints of a quarter the later one (the "previous year" column of
the release twelve months on) is used unless noted.

## 2. Tables

All in `reference/`, described in [`SOURCES.md`](../../reference/SOURCES.md):

| File | Holds | Built by |
|---|---|---|
| `acea_quarterly_columns.csv` | ACEA's quarters by country and fuel, 2014-Q1 to 2022-Q4, first print and revision kept apart | `scripts/build_acea_quarterly.py --columns-out` |
| `acea_monthly_totals.csv` | ACEA's monthly car registrations, 2009 to 2022-08 | `scripts/build_acea_monthly_totals.py` |
| `eurostat_car_fuels.csv` | Eurostat `road_eqr_carpda`, the country-years used here | extract |
| `singapore_lta_months.csv` | LTA registrations by make and car stock by fuel, monthly | extract of three data.gov.sg datasets |

## 3. What was wrong and what the rows hold now

| Country, period | Was | Now |
|---|---|---|
| **Singapore** 2016-01 … 2022-06 | Year BEV spread evenly and counted twice (also in OTHERS); 11 months of 2019 missing from the split; no hybrids | Counted to 2020-01: the monthly change of LTA's car stock by fuel gives BEV and PHEV. After that LTA's published counts per period, spread by month. Details: [26 § 6](26-source-singapore.md) |
| **Slovenia** 2015–2021 | 2018–2021 without petrol and diesel, HEV a fixed fraction of PHEV; TOTAL 2015–2017 belonged to other years | Eurostat's years 2015–2017; ACEA's quarters from 2018, counted BEV, PHEV and TOTAL kept |
| **Poland** 2011–2021 | 2015's TOTAL 21 % too high; hybrids at a fixed ratio; "0" hybrids 2011–2013 | ACEA's monthly TOTAL; ACEA's quarters from 2014. 2011–2013 HEV empty |
| **Portugal** 2010–2022-07 | Quarter figures pasted on months, hybrids at a fixed ratio, "0" hybrids 2010–2011; a typo in 2019-06 (TOTAL 1,000 too high) | ACEA's quarters from 2014. 2010–2013 HEV empty |
| **Romania** 2010–2026 | 2010 and 2011 counted used imports; BEV 2012–2015 held the hybrids; 2018–2021 was a year divided by twelve; plug-ins 0 from 2022 | See § 4 |
| **Austria** 2012–2017 | One twelfth of the year each month, no fuel split, "0" hybrids | ACEA's monthly TOTAL. Eurostat's fuels 2013–2014, ACEA's quarters 2015–2017 |
| **Germany** 2012–2015 | More plug-ins than KBA counted (2013: 10,842 instead of 1,385) | KBA's plug-in counts; 2012 has one hybrid figure, in HEV |
| **Italy** 2015-01 … 2017-01 | PHEV and HEV swapped, at one fixed ratio | ACEA's quarterly PHEV share of the month's hybrids. `Rental` / `NonRental` follow |
| **Netherlands** 2011–2016 | PHEV 2014 was the stock at year end (36,936), not registrations; BEV and PHEV flat within each year; seven wrong totals | PHEV 2014: 11,732 (ACEA's plug-in cars less Eurostat's BEV). Months follow the RDW register |
| **Lithuania** 2017–2022 | Thirds of a quarter; plug-ins 0 | ACEA's monthly TOTAL; PHEV empty to 2020 (inside HEV), ACEA's or Eurostat's year from 2021 |
| **Iceland** 2018–2021 | PHEV above ACEA's count, 2018 without petrol and diesel | ACEA's quarters; BEV and PHEV of 2018–2019 keep their monthly pattern, scaled to them |
| **Estonia** 2018–2020, **Bulgaria** 2018–2021 | TOTAL and diesel included vans | ACEA's cars only |
| **Slovakia** 2018–2022-02 | Thirds of a quarter; February 2022 6 % too high | ACEA's quarters and months; PHEV 2018 empty |
| **Cyprus** 2020–2022-03 | Thirds of a quarter; February 2022 was January and February added up | ACEA's quarters and months |
| **Croatia** 2019-10 … 2021, **Greece** 2018–2021, **Hungary** 2018–2021 | Thirds of a quarter | ACEA's quarters on real months |
| **Türkiye** 2021 … 2022-06 | 5,277 hybrids sat in OTHERS (LPG); BEV summed to 4,051 instead of 3,575 | Year sums equal TÜİK's; months from TÜİK's cumulative shares of electric and hybrid cars |
| **Chile** 2015–2022 | OTHERS repeated HEV, and ICE was short by it | OTHERS 0, ICE complete. BEV and PHEV of 2015–2018 split at a fixed ratio: marked |
| **Brazil** 2012–2022 | PHEV "0" although plug-ins are inside HEV | PHEV empty. Fractional BEV (a fixed share of the electrified cars) marked as estimated |
| **China** 2017–2020 | Year or quarter BEV and PHEV spread evenly, labelled as months | Same figures, marked `monthly_est` |
| **Vietnam** 2023-08 … 2024-08 | VinFast's year remainder spread evenly | The same sum, following VinFast's quarterly deliveries; July 2024 from the press. October 2026 added |

## 4. Romania: plug-ins inside the hybrids

ACEA prints a dash for Romania's plug-in hybrids and counts them among the
hybrids. The proof is Eurostat: its PHEV and HEV of 2022 to 2025 add up to
ACEA's HEV within 0.3 %. The CSV therefore splits ACEA's figure and starts the
note with `PHEV estimated:`:

- 2018–2021: plug-ins per month as the CSV already had them, taken out of HEV.
- 2022–2025: Eurostat's plug-in share of the year.
- 2026: APIA's plug-in share of the market as the Romanian press reported it
  (March 7.7 %, July 14.6 %, August 15.5 %, September and October 17 %,
  November 15.1 %). The other months share what January to November (11.8 %)
  leaves.
- New months: `split_plugins()` in `scripts/fetch_acea.py` takes the plug-in
  share of the three months before. It never replaces a split that adds up to
  the same total, so a better share can be entered at any time, and it stops
  once ACEA counts plug-ins itself.

Post texts quote the published sum as "Hybrid" and give no plug-in figure
while the newest row is split this way (`.pt_fold_plugins()` in
`R/post_text.R`).

## 5. Checked and left alone

- Denmark, Spain, France, Sweden, Norway, Switzerland, Belgium, Finland,
  Czechia, Ireland, Latvia, Luxembourg: no error found in the compared years.
- **Bulgaria 2022-03**: ACEA's later quarter would make the month's diesel
  negative. The first print stays.
- **Türkiye 2020**: the CSV has 23,994 electrified cars, TÜİK later printed
  21,574. Which months are affected is not known.
- **Greece 2016–2017**: one row per quarter, correct and labelled so.
- **Hybrids before 2014** in Poland, Portugal and Austria (2012): no source
  found, so the cells are empty. The Raw Data tab leaves those rows out,
  because the combustion remainder would contain an unknown number of hybrids.
- Differences between ACEA and Eurostat of a few percent (definitions of new
  cars, late corrections) are not errors of ours.
