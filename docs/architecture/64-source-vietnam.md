---
country: Vietnam
slug: vietnam
method: pdf
summary: New passenger-car sales in Vietnam (as close to EU category M1 as the sources
  allow), built from three published sources — the industry association VAMA (its
  members' sales plus its estimate of non-member imports), VinFast's monthly delivery
  release and TC Group's monthly Hyundai sales. Trucks, pick-ups, buses and special
  vehicles are taken out. Sales, not police registrations.
source_name: VAMA monthly sales report + VinFast delivery release + TC Group (Hyundai)
source_url: http://vama.org.vn/en/sales-report.html
source_links:
- label: VAMA — monthly sales report, cover letter (ENG, PDF)
  url: http://vama.org.vn/Data/upload/files/2026/BCBH/Cover%20Letter%20Sales%20report%20-%20September%202026%20(ENG).pdf
  note: total industry (members + non-member imports) split into passenger cars, commercial and special-purpose vehicles; the members' passenger-car, BEV and Hybrid subtotals
- label: VAMA — monthly sales report, Detail sheet (PDF)
  url: http://vama.org.vn/Data/upload/files/2026/BCBH/VAMA%20sales%20report%20September%202026%20-%20%20Detail.pdf
  note: members only — one row per brand × model with VAMA's segment (Sedan, SUV, … Hybrid, BEV), month and year to date
- label: VinFast — monthly delivery release (vingroup.net, Vietnamese)
  url: https://www.vingroup.net/vi/tin-tuc-su-kien/bai-viet/9096/vinfast-ban-giao-23624-o-to-dien-tai-viet-nam-trong-thang-9
  note: domestic deliveries of the month and the year to date, top models; the same figures as VinFast's Form 6-K to the SEC
- label: VinFast — Form 6-K filings (SEC EDGAR, CIK 1913510)
  url: https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1913510&type=6-K
  note: the history 2024-10 … 2026-09 was read from these; sec.gov refuses GitHub's runners, so the monthly fetch reads vingroup.net
- label: VinFast — Form F-1/A (SEC, March 2023)
  url: https://www.sec.gov/Archives/edgar/data/1913510/000119312523066067/d422592df1a.htm
  note: 2022 year figures (ICE ≈ 16,800; VF e34 ≈ 4,000, VF 8 ≈ 3,200 cars) — the base of the September/October 2022 estimate
- label: VinFast — FY2024 results (Form 6-K, exhibit 99.1)
  url: https://www.sec.gov/Archives/edgar/data/1913510/000110465925038262/tm2512847d1_ex99-1.htm
  note: 87,890 cars delivered in Vietnam in 2024, +171% on 2023 — the base of the 2023-08 … 2024-08 estimates
- label: VAMA — sales-report archive (cover letters 2021 … 2024)
  url: http://vama.org.vn/en/sales-report.html
  note: the history 2021-01 … 2024-08; 2023-02 and 2024-01 are missing from the listing and were taken from media copies (laodongdoanthe.vn, thoidai.com.vn)
- label: TC Group — Hyundai monthly sales
  url: https://thanhcong.vn/tin-tuc/tc-group-thong-bao-doanh-so-ban-hang-xe-hyundai-thang-9-2026.html
  note: one row per model with a CKD/CBU flag, a commercial-vehicle row ("XE THƯƠNG MẠI"), the total; this and the previous month
- label: Traffic Police (CSGT) — new registrations, year 2025
  url: https://vov.vn/o-to-xe-may/o-to/gan-625000-o-to-dang-ky-moi-nam-2025-post1257567.vov
  note: 624,300 cars registered 15 Dec 2024 – 14 Dec 2025, incl. 122,235 trucks; cross-check only
- label: Traffic Police (CSGT) — first nine months of 2026
  url: https://tuoitre.vn/ca-nuoc-co-hon-33-trieu-xe-duoc-dang-ky-moi-trong-9-thang-dau-nam-2026-100260924115759761.htm
  note: 513,679 cars; the half-year report is in VnExpress (https://vnexpress.net/hon-2-1-trieu-oto-xe-may-dang-ky-moi-nua-dau-nam-5094742.html)
underlying: VAMA members' sales (dealer reports) and VAMA's estimate of non-member imports; VinFast delivery records; Hyundai Thành Công sales records
auth: none
cadence: twice daily on the 8th–28th (04:05 and 10:05 UTC) — VinFast and TC Group publish around the 10th, VAMA in the middle of the month; a month is written once all three are in
variants:
- Whole
variant_notes:
  Whole: "Passenger cars ≈ M1: VAMA's total-industry passenger cars (members + non-member imports) + every VinFast delivery + Hyundai minus TC's commercial row. Pick-ups, vans, trucks, buses and special vehicles are left out. The all-vehicle total the media quote is rebuilt from the same inputs and compared every month (\"Why other figures differ\")."
hev_split: true
hev_full: true
hev_note: "HEV = full hybrids, per model from VAMA's Detail sheet: VAMA's Hybrid segment minus the mild hybrids Suzuki XL7 Hybrid and Ertiga Hybrid (→ MHEV, counted as ICE like everywhere in the gallery) plus full hybrids VAMA files under a body style (Toyota Land Cruiser Hybrid, SUV). Kia's \"New Sorento HEV/PHEV\" is one line and counts as HEV. No PHEV is reported. Hyundai has no fuel split (counted as ICE); non-member imports have none either and are their own column OTHERS (shown as Other)."
scope_note: "Passenger cars ≈ M1, sales and deliveries (VAMA's members' sales, VinFast deliveries, Hyundai sales), not registrations — the charts say \"new sales\". Not covered: brands that sell without reporting (VAMA estimates only the imported ones), personal and used imports — except their battery-electric cars, which are estimated from published brand figures from 2023-07 and flagged. VinFast's EC Van stays in (named only in some months). Police registrations differ by timing, period and definition; see \"Why other figures differ\"."
backfill: "2021-01 onwards. 2024-09 … is fetched every month; 2021-01 … 2024-08 was assembled once from VAMA's archive, VinFast's releases and SEC filings and TC Group's releases. 14 months with no VinFast monthly figure (2022-09/10, 2023-08 … 2024-06, 2024-08) carry a yearly residual, from 2023-08 spread by VinFast's quarterly deliveries, and are labelled monthly_est (partly estimated; hollow points in the charts); before 2024 VAMA has no Hybrid block, so hybrids sit in ICE."
caveats:
- "VinFast reports deliveries, which include handovers to dealers (Thanh Niên: \"bàn giao đến tay khách hàng cũng như các đại lý\"); this is one reason the BEV share here is well above registration-based figures (2025: 28.9% here vs 17.8% in police registrations)."
- "VinFast's monthly figures are preliminary and are sometimes revised through the year-to-date figure: the August 2026 release's year to date (154,073) is 3,785 below the July one plus August. The month before is then rewritten from the year to date (July 2026: 17,996, not 21,781); see \"How it works\"."
- "VinFast's figures before 2025-04 are rounded (\"more than 9,300\"); VinFast and Hyundai sometimes include a few dozen exported or commercial units."
- "Non-member imports (VAMA: 5,044 cars in 2026-09, 9.9%) are an association estimate without brand or fuel split: they are the column OTHERS (shown as Other in the fuel breakdown), never ICE. In the three-curve BEV / PHEV / ICE view every non-plug-in column falls in the ICE band, as for every country. Their estimated battery-electric part (BYD, Geely, GAC Aion; 698 in 2026-09) is moved from OTHERS to BEV and flagged in the notes (\"BEV incl. est.\"); their plug-in hybrids stay inside OTHERS. Whether the estimate already contains some of Hyundai's imported (CBU) models cannot be verified (at most 0.5–2.7% of the total)."
- "Estimated non-VinFast BEV (from 2023-07): BYD, Geely and GAC Aion (imported, moved out of OTHERS) and Wuling (assembled locally, added to BEV and TOTAL) publish no monthly figures by powertrain. Their BEV part is estimated from published year or year-to-date brand figures (registrations, brand statements), split over the months and flagged in each row's notes as \"BEV incl. est. N\". About 3,950 cars in January–September 2026 (2% of BEV), about ±30%; +0.8 pp on the TTM BEV share. Months after the latest published figure carry its rate and say \"carried\". The brand tables stay observed-only."
- "History estimates: VinFast published no monthly figure for 2022-09/10 and 2023-08 … 2024-08; for July 2024 the press reported more than 4,000. The other months carry a yearly residual (the year figure from VinFast's SEC filings minus the published months); from 2023-08 it follows VinFast's quarterly deliveries worldwide, before that it is spread evenly. The rows are labelled monthly_est (counted as months everywhere, drawn as hollow points in the charts) and noted. VAMA and Hyundai in the same rows are the real monthly figures. Uncertainty: 2022-09/10 ±50 ICE / ±100 BEV per month. For 2023-08 … 2024-08 the sum of each block is known to about 3%; the split between quarters assumes that exports had the same share throughout, and months inside a quarter are equal because nothing says otherwise."
- "Before 2024 VAMA reported no Hybrid block: full and mild hybrids are in its passenger-car block and therefore in ICE; HEV and MHEV are empty before 2024-01 and the TTM chart shows them from the first full twelve months (2024-12). VinFast sold petrol cars (Fadil, Lux A/SA) until late 2022: they count as ICE, its EVs as BEV."
- "Lexus and BMW/MINI are VAMA members whose model figures VAMA publishes in separate sheets; they count in the totals and in ICE, but not in the brand/model tables."
- "VAMA has twice uploaded January's Detail sheet under another month (May 2025, February 2026). Those months' mild hybrids and model figures are rebuilt from the neighbouring sheets' year-to-date columns; the totals come from the cover letter and are unaffected."
- "Reference figures (media totals, police half-year and year) are entered by hand in checks/vietnam_reference.csv; a scheduled workflow keeps a GitHub issue open while one is due."
notes:
- "What goes where. BEV = every VinFast delivery (VinFast has built only electric vehicles since 2022 and reports \"electric vehicles\") plus VAMA's BEV segment (Ford Mustang Mach-E) and BEVs VAMA files under a body style. HEV = the full-hybrid models of VAMA's Detail sheet. MHEV = Suzuki XL7 Hybrid and Ertiga Hybrid. ICE = all other VAMA member passenger cars plus every Hyundai passenger model. Other = VAMA's estimate of non-member imported passenger cars, minus their estimated BEVs. PHEV stays empty. BEV also holds the non-VinFast estimate (§2c). September 2026: BEV 24,364 (47.7%, of which 737 estimated), HEV 2,171 (4.3%), MHEV 113, ICE 20,058, Other 4,346 — Whole 51,052 (51,013 observed + 39 estimated Wuling)."
- "How the total is built. The police publish registrations only as occasional aggregates, with no monthly fuel or brand split. The national total the media quote each month is VAMA's total industry plus the two big non-members that publish their own numbers, VinFast and Hyundai Thành Công. We take the same documents and check every month that our inputs add up to the published total: from 2024-09 to 2026-09 they did in every one of the 20 months with a published figure, within the media's rounding — except July 2026, where the media used VinFast's first figure (21,781) before its revision. The history back to 2021 is checked against the year figures VAMA, VinFast and TC Group published (\"Why other figures differ\")."
reconciliation:
- title: "From the media headline to the charted total — September 2026"
  lead: "The figure Vietnamese media print every month (VnEconomy: 62,590 cars) is every vehicle type of VAMA, VinFast and Hyundai. The charts keep the passenger cars."
  rows:
  - cells: ["Published national total (VnEconomy)", "62,590"]
    url: https://vneconomy.vn/automotive/cu-hich-500000-xe-sau-9-thang-quy-mo-thi-truong-o-to-viet-nam-tien-sat-dinh-lich-su.htm
  - ["= VAMA total industry (members + non-member imports)", "35,094"]
  - ["+ VinFast deliveries", "23,624"]
  - ["+ Hyundai (TC Group)", "3,872"]
  - ["− VAMA commercial vehicles (pick-ups, vans, trucks, buses)", "−9,807"]
  - ["− VAMA special-purpose vehicles", "−632"]
  - ["− Hyundai commercial vehicles", "−1,138"]
  - ["= Whole as published (passenger cars ≈ M1)", "51,013"]
  - ["+ estimated Wuling BEV (assembled locally, in no source; §2c)", "39"]
  - ["= Whole in the CSV", "51,052"]
  - ["of which BEV · HEV · MHEV · ICE · Other", "24,364 · 2,171 · 113 · 20,058 · 4,346"]
  note: "BEV = VinFast 23,624 + VAMA BEV 3 + estimated non-VinFast 737 (698 BYD/Geely/Aion out of the import pool, 39 Wuling). ICE = VAMA members' passenger cars 17,440 − the Land Cruiser Hybrid (116, to HEV) + Hyundai passenger 2,734. Other = VAMA passenger cars 24,655 − members' passenger cars, Hybrid and BEV (5,044) − the estimated imported BEV (698)."
- title: "History 2021 … 2024 — sources per period"
  lead: "Monthly wherever a monthly figure exists. Where VinFast published none, the month carries its share of a year figure and the row is labelled monthly_est (partly estimated)."
  head: [Period, VAMA (cover letter), VinFast, TC Group (Hyundai), Row]
  rows:
  - ["2021-01 … 2021-12", "monthly", "monthly release; Fadil / Lux → ICE, VF e34 (Dec, 85) → BEV; January = year 35,723 − Feb … Dec", "monthly (media copies)", "monthly"]
  - ["2022-01 … 2022-08", "monthly", "monthly release, ICE / EV split", "monthly (media copies to 2022-05, then thanhcong.vn)", "monthly"]
  - {cells: ["2022-09 … 2022-10", "monthly", "estimate 538 / month (ICE 478 + BEV 60)", "monthly", "monthly_est"], url: "https://www.sec.gov/Archives/edgar/data/1913510/000119312523066067/d422592df1a.htm", note: "SEC F-1/A year figures"}
  - ["2022-11 … 2023-07", "monthly (2023-02 from a media copy)", "monthly release; all BEV from 2023", "monthly", "monthly"]
  - {cells: ["2023-08 … 2023-12", "monthly", "estimate 3,024 / month to September, 3,901 from October", "monthly", "monthly_est"], url: "https://www.sec.gov/Archives/edgar/data/1913510/000110465925038262/tm2512847d1_ex99-1.htm", note: "FY2024 6-K: 87,890 = +171% → 2023 ≈ 32,430"}
  - {cells: ["2024-01 … 2024-06, 2024-08", "monthly + Hybrid block (2024-01 media copy, 2024-06 Vietnamese only)", "estimate 2,764 / month (Q1), 3,967 (Q2), 7,396 (August)", "monthly", "monthly_est"], url: "https://www.sec.gov/Archives/edgar/data/1913510/000110465925038262/tm2512847d1_ex99-1.htm", note: "87,890 − 56,300 published Sep–Dec"}
  - {cells: ["2024-07", "monthly", "more than 4,000 (press)", "monthly", "monthly"], url: "https://vnexpress.net/vf-5-dong-gop-chu-yeu-doanh-so-vinfast-thang-7-4780807.html", note: "VnExpress"}
  - ["2024-09 …", "monthly (live)", "monthly (live)", "monthly (live)", "monthly"]
  note: "HEV / MHEV start 2024-01 (VAMA's Hybrid block); before that every hybrid is in ICE. Non-member imports (Other) are in VAMA's total industry for the whole history."
- title: "History — VinFast estimates"
  head: [Months, Per month, Derivation, Uncertainty]
  rows:
  - ["2022-09, 2022-10", "538", "ICE ≈ 16,800 − 15,844 (Jan–Aug, Nov–Dec) = 956; EV cars ≈ 4,000 + 3,200 − 7,080 = 120; each ÷ 2", "±50 ICE · ±100 BEV"]
  - ["2023-08 … 2023-12", "3,024 · 3,901", "2023 ≈ 87,890 ÷ 2.71 = 32,430; − 14,680 (Jan–Jul) = 17,750; split 6,985 (Q3 10,027 − July 3,042) : 13,513 (Q4)", "sum ≈ ±500"]
  - ["2024-01 … 2024-08", "2,764 · 3,967 · July 4,000 · August 7,396", "2024 = 87,890; − 56,300 (Sep–Dec, 'more than' figures) = 31,590; split 9,176 (Q1) : 13,172 (Q2) : 12,612 (Q3 21,912 − September 9,300)", "sum ≤ −900 (Sep–Dec are lower bounds)"]
  note: "Quarters are VinFast's published worldwide deliveries (Q4 2023, Q2 2024 and Q3 2024 results); August 2024 is high because VF 3 deliveries began that month. Until December 2026 the two blocks were spread evenly (3,550 and 3,948.75), which put January level with August. VinFast's 7,400 EVs of 2022 include over 100 e-buses; the cars-only 7,200 is used."
- title: "History — our year sums against the published year figures"
  head: [Year, VAMA total industry, VinFast, TC Group, All three]
  rows:
  - {cells: ["2021", "303,821 vs 304,149", "35,723 = 35,723", "70,518 = 70,518", "410,062 vs 410,390 (−0.08%)"], url: "https://vtv.vn/kinh-te/vuot-bao-covid-19-thi-truong-o-to-tai-viet-nam-nam-2021-tang-truong-20220112064433898.htm", note: "VTV / TTXVN year report"}
  - {cells: ["2022", "404,435 vs 404,635", "24,000 vs ≈ 16,800 ICE + 7,200 EV cars", "81,580 vs 81,582", "510,015"], url: "https://vtv.vn/kinh-te/nam-2022-moi-phut-nguoi-viet-mua-gan-mot-chiec-o-to-20230111213833432.htm", note: "VAMA: April 2022's letter heads 42,359, its PC + CV + SPV = 42,159 — the year figure keeps the headline"}
  - {cells: ["2023", "301,981 vs 301,989", "32,430 (derived)", "67,450", "401,861"], url: "https://theinvestor.vn/vietnams-2023-auto-sales-fall-25-to-301989-units-d8212.html", note: "VAMA passenger cars 230,696 vs 230,706 (February 2023 from a media copy)"}
  - {cells: ["2024", "340,144 vs 340,142", "87,890 = 87,890", "67,165", "495,201 vs 494,310 (+0.18%)"], url: "https://vietnamnet.vn/luong-o-to-tieu-thu-nam-2024-dat-340-142-chiec-pre2362405.html", note: "VAMA passenger cars 257,900 = 257,900; the all-three year total is VnExpress's"}
  note: "Our sums are the monthly figures as published; VAMA's year figures carry small later corrections and headline typos. The 2021 and 2024 all-three totals are also in the checks table below."
checks_file: market/vietnam_checks.json
market_breakdown: market/vietnam_top.json
market_total_word: new
market_powertrain_note: "BEV = VinFast and VAMA members' battery-electric models; HEV = full-hybrid models (Toyota, Honda, Kia Sorento HEV/PHEV, Land Cruiser Hybrid); MHEV = Suzuki XL7 and Ertiga Hybrid; ICE = VAMA members' other models plus Hyundai; OTHERS = VAMA's estimate of non-member imports. Sales, not registrations: VAMA's members, VinFast's release and TC Group's release. Lexus and BMW/MINI (separate VAMA sheets, not parsed yet) are counted in ICE but not ranked."
market_class_labels:
  ICE: "combustion models of VAMA's members plus Hyundai; Hyundai's release has no fuel split, so all of it is counted ICE, as in the chart's ICE column, a classification and not a measured split"
  OTHERS: "non-member imports (VAMA's estimate): one pooled row for every powertrain, no brand split"
market_designation_note: "Model names as the sources print them (CKD/CBU and model-year tags dropped). VinFast pools some models (VF 5 + Herio Green, VF 2 + Minio Green) and names only its top models — the rest is unranked. Non-member imports (BYD, Mercedes-Benz, …) are one pooled row: VAMA publishes no brand split for them."
market_breakdown_extra:
- path: market/vietnam_all_top.json
  id: market-all
  heading: Who sells the cars — every powertrain
  note: "Every passenger car of the series by brand and model: VAMA members (Detail sheet), VinFast and Hyundai (their releases), and VAMA's estimate of non-member imports as one row. Lexus and BMW/MINI (separate VAMA sheets) count in the total but are not ranked."
  class_labels:
    ALL: "Every powertrain (Hyundai and the non-member imports have no fuel split)"
processing:
- title: Download
  text:
  - "Three publishers per month. VAMA posts a cover letter (totals) and a Detail sheet (members' models) as PDFs on its sales-report page; VinFast posts a press release on vingroup.net (the same figures it files with the SEC as a Form 6-K); TC Group posts a press release with a Hyundai model table on thanhcong.vn. Each figure is kept with its URL in data/raw/vietnam/components.csv, and the month is written to the chart's CSV only when all three are in."
  decision:
    ask: Are VAMA, VinFast and TC Group all published for the month?
    branches:
    - when: "yes"
      then: read all three and write the month
    - when: one or two missing
      then: keep what arrived in the components file, write no chart row, retry next run
    - when: the cover letter is for another month, or a required figure cannot be read
      then: fail the run — never guess
- title: Build the total
  text:
  - "VAMA's total industry contains its members and its estimate of non-member imports, split into passenger cars (PC), commercial vehicles (CV) and special-purpose vehicles (SPV). VinFast and Hyundai are not VAMA members and are added on top. Whole keeps only passenger cars; each source line is mapped once, by the table below."
  rules_head: [Source line, Whole (M1) · column]
  rules:
  - ["VAMA members, passenger-car block (Sedan, SUV, Cross-over, MPV, Hatchback, Others, Peugeot; Lexus and BMW/MINI)", "yes · ICE"]
  - ["… a hybrid filed under a body style (Toyota Land Cruiser Hybrid)", "yes · HEV"]
  - ["VAMA members, Hybrid block (Toyota, Honda, Kia Sorento HEV/PHEV)", "yes · HEV"]
  - ["… Suzuki XL7 Hybrid, Ertiga Hybrid (12 V mild hybrids)", "yes · MHEV (counted as ICE)"]
  - ["VAMA members, BEV block (Ford Mustang Mach-E)", "yes · BEV"]
  - ["VAMA members, pick-ups, vans, trucks, buses", "no (N1–N3, M2/M3)"]
  - ["VAMA members, special-purpose vehicles", "no"]
  - ["Non-member imports, passenger cars (total-industry PC − members' PC, Hybrid, BEV)", "yes · Other"]
  - ["Non-member imports, CV + SPV", "no"]
  - ["VinFast domestic deliveries (all models)", "yes · BEV"]
  - ["Hyundai passenger models (Grand i10 … Stargazer) and \"Mẫu khác\"", "yes · ICE"]
  - ["Hyundai \"XE THƯƠNG MẠI\" (commercial)", "no"]
  decision:
    ask: Which source is the line from?
    branches:
    - when: VAMA Detail sheet (members)
      then:
        ask: VAMA segment?
        branches:
        - when: BEV
          then: BEV
        - when: Hybrid
          then:
            ask: Suzuki XL7 Hybrid or Ertiga Hybrid?
            branches:
            - when: "yes"
              then: MHEV
            - when: "no"
              then: HEV
        - when: Sedan / SUV / Cross-over / MPV / Hatchback / Others
          then:
            ask: Model name says hybrid, or is a known BEV?
            branches:
            - when: hybrid (Land Cruiser Hybrid)
              then: HEV
            - when: BEV
              then: BEV
            - when: "no"
              then: ICE
        - when: Pick-up / Van / truck / bus / SPV
          then: not in Whole
    - when: VAMA non-member imports
      then:
        ask: Passenger cars or CV/SPV?
        branches:
        - when: passenger cars
          then: Other
          note: BYD and other imported EVs and plug-ins sit here; VAMA gives no fuel split
        - when: CV / SPV
          then: not in Whole
    - when: VinFast release
      then: BEV
    - when: TC Group (Hyundai)
      then:
        ask: Row "XE THƯƠNG MẠI" (commercial)?
        branches:
        - when: "yes"
          then: not in Whole
        - when: no — passenger model or "Mẫu khác"
          then: ICE
          note: TC Group publishes no fuel per model
- title: VAMA's Detail sheet
  text:
  - "The cover letter gives the totals; the Detail sheet only decides which hybrids are mild and which hybrids or BEVs VAMA filed under a body style. VAMA has uploaded another month's sheet twice (May 2025 and February 2026 hold January's figures)."
  decision:
    ask: Does the sheet's header name the month?
    branches:
    - when: "yes"
      then: use it
      note: if its Hybrid lines disagree with the cover letter (April and June 2025), the cover letter wins and the run warns
    - when: no — another month's sheet
      then:
        ask: Is next month's sheet out?
        branches:
        - when: "yes"
          then: "rebuild the month: next month's year to date − next month − the year to date before"
        - when: not yet
          then: write the month with no mild hybrids split out; the next run rebuilds it
- title: VinFast revisions
  text:
  - "VinFast's release gives the month and the year to date. When this month's year to date minus this month is not last month's year to date, VinFast has revised last month."
  decision:
    ask: Does last month's year to date equal this year to date − this month?
    branches:
    - when: "yes"
      then: write the month
    - when: no (same year, both figures exact)
      then: rewrite last month as this year to date − this month − the year to date before it, and note it
      note: 2026-08 release — YTD 154,073 − 20,161 = 133,912; July becomes 133,912 − 115,916 = 17,996 (was 21,781)
    - when: the rewrite would give zero or a negative month, or the year to date is below the month it contains
      then: keep last month as stored, warn ("VinFast revision refused"), and check which figure was read as the year to date
      note: 2026-10 release — the model line "VF MPV 7 … lũy kế 10 tháng đạt 13.297 xe" was read as VinFast's year to date (the brand's is 200,593), which would have made September −163,672. The parser now reads the brand sentence ("đưa tổng lượng xe bán ra … lên 200.593 chiếc"), drops any candidate that names a model, and never takes a year to date below the month.
- title: History 2021-01 … 2024-08
  text:
  - "Assembled once from the same three publishers' archives (VAMA's cover letters back to 2021, VinFast's releases on vinfastauto.com, TC Group's releases and their media copies) plus VinFast's SEC filings for the months VinFast published nothing. The rows sit in the same components file with a URL per figure; the monthly fetch never rewrites them."
  decision:
    ask: Is there a monthly VinFast figure for the month?
    branches:
    - when: "yes"
      then: write the month as monthly
    - when: "no"
      then: "spread the year residual (VinFast year figure − its published months) by VinFast's quarterly deliveries, label the row monthly_est and note the estimate"
      note: VAMA and Hyundai in that row stay the real monthly figures
  rules_head: [Before 2024, Column]
  rules:
  - ["VAMA hybrids (no Hybrid block yet; in the passenger-car block)", "ICE — HEV / MHEV empty"]
  - ["VinFast Fadil, Lux A2.0, Lux SA2.0, President (to 2022)", "ICE"]
  - ["VinFast VF e34, VF 8 (from 2021-12)", "BEV"]
- title: Check
  text:
  - "Our inputs are compared with independent figures entered by hand in checks/vietnam_reference.csv; the result is market/vietnam_checks.json, shown below under \"Why other figures differ\"."
  rules_head: [Check, Tolerance]
  rules:
  - ["VAMA total industry = PC + CV + SPV", "exact — the sum wins (2024-11 letter: 40,200 for 44,200)"]
  - ["Our all-vehicle sum vs the national total in the media", "±0.1% · ±0.5% if the article rounds (\"hơn / khoảng\")"]
  - ["Year sum vs the media's year total", "±1%"]
  - ["Our sum vs police registrations (CSGT, 15 Dec → 14 Jun / 14 Dec)", "information only — another measure"]
  - ["Reference figure present (media total of the three newest months from the 20th; police H1 from 1 July, year from 5 January)", "missing → reminder issue; the data are written anyway"]
fetcher: scripts/fetch_vietnam.py
workflow: .github/workflows/fetch-vietnam.yml
fragility_doc: docs/architecture/64-source-vietnam.md
data_file: data/Vietnam.csv
---

# 64 · Source: Vietnam (VAMA + VinFast + TC Group)

**Status: LIVE since 2026-10.** Fetcher `scripts/fetch_vietnam.py` (+ tests
`scripts/test_fetch_vietnam.py`, VAMA PDFs in `scripts/fixtures/vietnam/`), workflow
`.github/workflows/fetch-vietnam.yml`; inputs `data/raw/vietnam/components.csv`
([README](../../data/raw/vietnam/README.md)); reference figures
`checks/vietnam_reference.csv` → `scripts/check_vietnam_reference.py` →
`market/vietnam_checks.json`, reminder `.github/workflows/vietnam-reference-reminder.yml`.
Was on the candidate list ([33](33-expansion-candidates.md)) as shelved — no source
publishes Vietnam's market by fuel.

## TL;DR

```
Sources:   VAMA   vama.org.vn/en/sales-report.html — cover letter + Detail sheet (PDF)
           VinFast vingroup.net news (Vietnamese release; = the SEC 6-K figures)
           TC     thanhcong.vn/tin-tuc — Hyundai release with a model table
Auth:      none. sec.gov and vinfastauto.com refuse GitHub's runners (403); csgt.vn
           times out — hence vingroup.net and the hand-kept police figures.
Timing:    VinFast and TC ~10th, VAMA mid-month; polled 8th–28th twice daily.
Variant:   Whole — passenger cars ≈ M1, sales (charts say "new sales").
Columns:   BEV (VinFast + VAMA BEV) · HEV · MHEV (XL7/Ertiga Hybrid) · ICE (VAMA
           members' PC + Hyundai) · OTHERS (VAMA's non-member import estimate) ·
           TOTAL = VAMA PC + VinFast + Hyundai passenger. PHEV empty.
Estimate:  BEV also holds an estimate for non-VinFast brands from 2023-07
           (BYD, Geely, Aion out of OTHERS; Wuling added) — notes "BEV incl. est." (§2c).
History:   2021-01 … (69 months). Fetched monthly from 2024-09; 2021-01 … 2024-08
           assembled once. 14 months with a VinFast year residual are labelled
           monthly_est, hollow points (§2a). HEV/MHEV from 2024-01. September 2026: 51,052, BEV 47.7% (46.3% without the estimate).
Check:     our all-vehicle sum = the media's national total in all 20 months with a
           figure (within rounding), except 2026-07 (VinFast revision).
```

## 1. Why three sources

Vietnam has no open registration data: the traffic police (CSGT) publish new
registrations only as half-year and year aggregates in press conferences, without a
fuel or brand split, and csgt.vn is not reachable from GitHub. What the Vietnamese
press calls "the market" each month is the sum of three company publications, and this
series is built the same way:

| Publisher | What it covers | Fuel detail |
|---|---|---|
| VAMA (association, ~20 members: Toyota, Ford, Honda, Mitsubishi, Suzuki, THACO's Kia/Mazda/Peugeot, Isuzu, Hino, …) | its members' sales by model, and one estimate of non-member imported (CBU) vehicles | BEV and Hybrid blocks; mild hybrids by model name |
| VinFast (not a member) | its domestic deliveries, every model electric | all BEV |
| TC Group / Hyundai Thành Công (not a member) | Hyundai sales by model, commercial row | none |

Brands outside all three — non-member brands assembling locally and personal imports —
are not covered; their imported cars are in VAMA's estimate. The battery-electric
part of both (BYD, Geely, Aion; Wuling) is estimated from published brand figures
(§2c).

## 2. From documents to columns

The composition (the `notes` front-matter item and `data/raw/vietnam/README.md` give
the formulas) was checked by hand for every month 2024-09 … 2026-09 against the
published national total (§3). Parsing:

- **Cover letter** (`pdftotext -layout`; pdfplumber breaks the bold totals
  apart): the period sentence, the total-industry sentence (PC / CV / SPV) and the
  "Subtotal" line of the members' Passenger cars, BEV and Hybrid sections (4th number =
  the month's total). All 25 months reproduce the hand-read figures.
- **Detail sheet** (pdfplumber words → cells by gaps; the header month is checked):
  maker, model, segment, month, year to date. THACO's makers map to Kia / Mazda /
  Peugeot, TCIEV to Nissan; CKD/CBU and model-year tags are dropped.
- **VinFast release**: month and units ("hơn" / "more than" = rounded), year to date,
  and the per-model figures of the month (sentences about year-to-date figures are
  ignored; a model list adding up to more than the month is dropped).
- **TC Group release**: the HTML table (this month = second-last column, previous
  month = third-last); "TỔNG" total and "XE THƯƠNG MẠI" commercial.

### 2a. History 2021-01 … 2024-08

Assembled once (2026-10) from the publishers' archives; the rows carry a URL per
figure in `data/raw/vietnam/components.csv` and the monthly fetch only reads them.

- **VAMA**: the cover letter of every month from its archive (368 PDFs). Wording
  drifted: "28,491units" (2022-03), a Vietnamese-only letter (2024-06) — both
  parsed (`parse_cover`, tested). 2023-02 and 2024-01 are not in the listing: the
  total-industry split comes from media copies of the letter, the members' passenger
  cars from the next month's previous-month column (2023-02) and the Summary sheet
  (2024-01). Headline typos (2021-10, 2022-04, 2023-10) → the PC + CV + SPV sum,
  noted in the row. There is no Hybrid block before 2024 and the Detail sheets name no
  hybrids then, so HEV / MHEV are empty (inside ICE); from 2024-01 the block equals
  Detail HEV + MHEV in every month.
- **VinFast**: monthly releases 2021-01 … 2023-07 except 2022-09/10 (vinfastauto.com;
  ICE and EVs separate until 2022). The 14 months without one (and without a press figure, 2024-07) get a share of a
  year residual from the SEC filings (front matter: "History — VinFast estimates");
  their rows are labelled `monthly_est` (docs/architecture/03-data-objects.md): a
  month like any other for every calculation, marked as an estimate in the charts.
- **TC Group**: monthly for the whole history (thanhcong.vn from 2022-06, media
  copies before).

`monthly_est` rows are monthly rows everywhere — `load_country_csv()` turns them into
`monthly` plus `estimated = TRUE`, so the fit, the time chart, the post texts and the
upsert use them as months (no straight line across the estimate blocks). Only the
charts look at the flag: the main and ICE/BEV charts draw those points hollow in
their usual colour (quarter colour / fuel colour), with a legend entry "Monthly
(partly estimated)" that appears only when such points exist — the same
"hollow = provisional" reading as the gallery's provisional tags (doc 61). The
notes, the source page and the footnote still name the months as estimates. The TTM
chart runs on a calendar month grid for Vietnam (`compute_ttm_long(calendar = TRUE)`,
`TTM_CALENDAR_COUNTRIES` in `R/data.R`), so the hybrid bands start after twelve
months of their own data (before that their partial window stays in ICE).
2020 is not added: TC Group's 2020 months were not collected.

### 2c. Estimated non-VinFast BEV (from 2023-07)

VinFast is not the only battery-electric brand in Vietnam, but it is the only
one that publishes monthly figures. Chinese and other non-member brands
publish no monthly sales by powertrain; VAMA counts their imported cars only
inside one pooled estimate (OTHERS), and Wuling, assembled locally by TMT
Motors, is in no source at all. Without an estimate the BEV share would be
too low by about 0.4–0.8 percentage points (TTM). The estimate is therefore
added, and flagged in every row it touches.

**Method.** `data/raw/vietnam/bev_estimates.csv` holds one row per published
brand figure (a year, or a year to date), the assumed BEV part of it, a low /
high range, the reasoning and the source URL. `bev_estimates()` in
`fetch_vietnam.py` turns them into months:

| Pool | Brands | Monthly split | Where it goes |
|---|---|---|---|
| `import` | BYD, Geely (EX5, EX2), GAC Aion | in proportion to VAMA's import pool of the month | moved from OTHERS to BEV; TOTAL unchanged |
| `local` | Wuling (Mini EV, Bingo; TMT) | evenly over the window | added to BEV **and** TOTAL |

The BEV part of a brand figure is the brand's figure minus its known
plug-in and combustion models (BYD minus the Sealion 6 PHEV; Geely: the EX5 /
EX2 share). Months after the last published window carry the latest rates
(import: the same share of the pool; local: the monthly mean) and their notes
say "carried"; they are replaced when a new figure is entered. Before 2023-07
no estimate is added: Wuling's Mini EV went on sale in mid-2023, BYD in
July 2024, and earlier non-VinFast BEVs (a few Porsche, Mercedes-Benz,
Hyundai Ioniq 5) are not documented in any figure.

| Window | Imported BEV (central, range) | Wuling | Total estimated |
|---|---|---|---|
| 2023-07 … 2023-12 | — | 591 (TMT) | 591 |
| 2024 | 485 BYD (from July) | 1,358 (TMT) | 1,843 |
| 2025 | 2,300 BYD (1,900–2,700) + 400 Geely (150–650) + 2 Aion | 1,061 | 3,763 |
| 2026-01 … 09 | 2,600 BYD (2,200–3,000) + 1,000 Geely (500–1,500, from April) | 351 | 3,951 |

Effect on the TTM BEV share: +0.2 pp at 2023-12, +0.4 pp at 2024-12, +0.7 pp
at 2025-12, +0.8 pp at 2026-09 (43.7% → 44.5%). Vietnam stays 10th among
the New-Car shares; its tags (Fast, On track, no timing pill) are far from
any cut-off.

**Uncertainty.** The brand figures are registrations collected by VnExpress
(2024, 2025; first and re-registrations) and a media compilation (2026), or
the brand's own statement (BYD 2024, TMT 2023/2024). The BEV part is an
assumption where no model split is published (Geely). Taken together the
estimated part is uncertain by about ±30%, i.e. ±0.25 pp on the TTM share.
A media estimate of "more than 210,000 electric cars" in January–October
2026 (Vietbao, 17 Nov 2026; VinFast 200,593) would leave up to 9,400 for
other brands; it likely counts plug-in hybrids, so it is an upper bound,
not an anchor.

**Where it shows.**

- `data/Vietnam.csv`: the row stays `monthly`; its `notes` begin with
  `BEV incl. est. N non-VinFast (…)` (03-data-objects.md, "A partly
  estimated BEV column").
- The chart footnote (`footnotes.csv`) and this source page say so.
- `market/vietnam_top.json` stays observed-only: the brand and model
  tables list what a source names, so the estimated brands are not ranked,
  and its OTHERS row is VAMA's full pool. Its class totals therefore differ
  from the CSV by the estimate.
- The shares catalog marks any window containing such a row (`includes_estimates`,
  `estimate_note`) once the Shares table is merged.
- The reference check (§5) compares the components, not the CSV, so the
  estimate does not affect it.

**Maintenance.** When a new year figure appears (VnExpress publishes the
Chinese brands' registrations each January; BYD, Geely/Tasco and TMT give
figures at launches and AGMs), add a row to `bev_estimates.csv` and run
`python scripts/fetch_vietnam.py --rebuild`. If VAMA, a brand or the police
publish a real monthly BEV split, replace the estimate for those months and
drop the anchor.

### Workflow

```mermaid
flowchart TD
  CRON[fetch-vietnam.yml<br/>04:05 & 10:05 UTC, 8th–28th] --> T[unit tests]
  T --> L[VAMA sales-report page<br/>cover letter + Detail sheet]
  T --> V[vingroup.net news<br/>VinFast release]
  T --> H[thanhcong.vn<br/>Hyundai release]
  L --> C[(data/raw/vietnam/components.csv<br/>one row per month, with URLs)]
  V --> C
  H --> C
  C --> Q{all three in<br/>for the month?}
  Q -- no --> N[keep the components,<br/>no chart row]
  Q -- yes --> W[data/Vietnam.csv<br/>market/vietnam_*top/months.json]
  REF[checks/vietnam_reference.csv<br/>hand-kept] --> K[check_vietnam_reference.py]
  W --> K
  K --> J[market/vietnam_checks.json]
  W --> R[render-country.yml<br/>country=Vietnam]
  REF -.-> REM[vietnam-reference-reminder.yml<br/>one open issue while a figure is due]
```

## 3. Reconciliation

Results 2024-09 … 2026-09 (all in `market/vietnam_checks.json`):

- **Media monthly totals** — 20 months with a published figure: 14 exact, 5 within the
  article's rounding or a media slip (2025-07: −11, the article used VinFast 11,490
  instead of 11,479), and 2026-07 −6.4% because the media used VinFast's first figure
  (21,781) and we use the revised 17,996.
- **Media year totals** — 2021: 410,062 vs VTV 410,390 (−0.08%); 2024: 495,201 vs
  VnExpress 494,310 (+0.18%); 2025: 603,551 vs VnExpress 604,134 (−0.1%).
- **History 2021 … 2024** — year sums per publisher against the published year
  figures (front matter): VAMA within 0.1% (gaps = headline typos and later
  corrections), VinFast equal by construction where an estimate closes the year,
  TC Group within 2 units.
- **CSGT registrations**, our months Dec → May / Dec → Nov against the police's
  15 Dec → 14 Jun / 14 Dec: H1 2025 +0.6%, year 2025 −6.8%, H1 2026 −3.2%, 9M 2026
  +0.1%. A different event (registration follows sale) and the police count includes
  trucks (122,235 in 2025), so this is shown for scale only.

## 4. Brand and model tables

`market/vietnam_top.json` ranks BEV / HEV / MHEV / ICE / OTHERS; `market/vietnam_all_top.json`
ranks every powertrain (class ALL). Month store: 15 months each (`*_months.json`).

ICE and OTHERS are the CSV's columns, shown so the fuel tables carry the whole market
(they used to rank the electrified classes only, and a reader saw five makers for half a
million cars). They are not read from a fuel field — no source has one for them — but
derived from the two stores (`fuel_units`): every row of the every-powertrain store that
the electrified rows do not account for, model by model, is ICE (VAMA members' combustion
models, **Hyundai** — its release has no fuel split, counted ICE exactly as in the CSV and
labelled so on the page — and the members' rest); the non-member import estimate is OTHERS,
one pooled row ("Other imports (all brands)"), never split into brands. `python
scripts/fetch_vietnam.py --rebuild` rebuilds the file offline from the stores. Every month's
BEV / HEV / MHEV / ICE / OTHERS add up to the CSV's columns (`scripts/test_fetch_vietnam.py`).
VinFast's unnamed models and Lexus/BMW-MINI (separate VAMA sheets, not parsed — they sit in the
unranked rest of ICE, not dropped) are the unranked remainder; "Other imports (all brands)" is
skipped as the leading brand. A VinFast month revised downwards after its release has its models scaled to the
revised total.

## 5. Reference figures and the reminder

`checks/vietnam_reference.csv` (by hand): `kind,period_from,period_to,figure,rounded,url,note`
with kind `media_total` (a month), `media_year` (a calendar year) or `csgt` (police,
dates as published). `fetch-vietnam.yml` re-runs the comparison on every run and on
every push of the file. `vietnam-reference-reminder.yml` (02:45 UTC on the 12th–28th,
and the 1st–11th of January and July) lists what is due — the media total of each of
the three newest months from the 20th of the following month, CSGT H1 from 1 July, the
CSGT year from 5 January, rows without a URL — in its run summary and in ONE open issue
labelled `vietnam-reference` (found by the marker `<!-- vietnam-reference -->`), which
it closes once nothing is due. It is the first workflow here with `issues: write`.

## 6. Fragility and runbook

| Symptom | Cause | Fix |
|---|---|---|
| "cover letter … is for 2026-xx, not …" | VAMA posted the wrong file | dispatch with `vama_cover` = the right URL |
| warning: Detail Hybrid lines ≠ cover letter | VAMA's sheet and letter disagree (2025-04, 2025-06) | none — the letter is used |
| month stays incomplete after the 20th | a release not found (new URL pattern or wording) | dispatch with `vinfast_url` / `tc_url`; if a parser fails, fix it with a test |
| VinFast release never appears | vingroup.net changed its news pages | enter `vinfast`, `vinfast_ytd`, `vinfast_kind=manual` in the components file and dispatch with `rebuild` |
| notice "VinFast revision" | next month's YTD implies another figure | expected; the row is rewritten and noted |
| warning "VinFast revision refused" | the YTD read would make last month zero or negative | nothing was rewritten; check the release's brand-level YTD sentence and, if the parser misread it, fix the pattern (never enter a negative month) |
| TC Group answers with a bot check for the whole window (2026-10) | thanhcong.vn's protection | the next release fills the month from its previous-month column (`fill_previous_tc()`); or enter `tc_total` / `tc_commercial` in the components file and dispatch with `rebuild`. The next run then stores the month's models |
| "2026-xx is not in its list", warning "Vietnam 2026-xx is overdue" (from the 18th) | the release is there under a title or address the fetcher does not know (2026-11: "Sales report - November 2026"; the letter of 10 December was missed until the 27th) | open the publisher's page; dispatch with the URL (`vama_cover`, `vama_detail`, …) and widen the pattern in `vama_listing()` with a test |
| vama.org.vn unreachable | the site is http-only and slow | the run retries; dispatch later |

Reachability from GitHub's runners (2026-10 probe): vama.org.vn, thanhcong.vn,
vingroup.net and bocongan.gov.vn answer; sec.gov and vinfastauto.com return 403;
csgt.vn times out.
