# scripts/fixtures — source samples

Real upstream files kept for offline tests and as the record of what a parser
was validated against. They are **not data**: `data/` holds only the
`<Country>[_<Variant>].csv` series (plus `data/raw/` build inputs), and nothing
here is ever read by a fetcher's scheduled run.

| File | What it is | Used by |
|---|---|---|
| `202605081028169165.xlsx` | JADA «燃料別メーカー別登録台数（乗用車）» workbook, May 2026 release (months 2026-01 … 04) | `scripts/test_market_top.py` (`test_japan_maker_rows`); validation record in `docs/architecture/05-flows.md` § Flow J |
| `202605081027423166.pdf` | The same JADA publication as PDF | validation record, 05-flows § Flow J |
| `燃料別登録台数統計（2022年1月~12月）.xlsx` | JADA full-year 2022 rollup | validation record, 05-flows § Flow J |
| `Press_release_car_registrations_March_2026.pdf` | ACEA monthly car-registrations release, March 2026 | `scripts/test_fetch_acea.py` (`test_parse_fixtures`); validation record, 05-flows § Flow K (`fetch_acea.py`) |
| `Press_release_car_registrations_April_2026.pdf` | ACEA release, April 2026 (Word-generated layout) | `scripts/test_fetch_acea.py` (`test_parse_fixtures`); validation record, 05-flows § Flow K |
| `Total Sales for Website_April 2026.pdf` | ANL «Total Sales for Website», April 2026 | validation record, 05-flows § Flow N (`fetch_usa.py`) |
| `greece/2026-8-comp.xlsx`, `greece/2023-5-comp-1.xlsx` | SEAA passenger-car comparison workbooks (TOTAL by brand), August 2026 and May 2023 | `scripts/test_fetch_greece.py`; [53-source-greece.md](../../docs/architecture/53-source-greece.md) |
| `greece/2026-8-BEV.pdf`, `greece/2026-8-PHEV.pdf`, `greece/2026-3-BEV-1.pdf` | SEAA BEV / PHEV registrations by segment, brand and model (2026-03: the shifted "700,00%" volume line) | `scripts/test_fetch_greece.py` |
| `greece/2023-5-electric-1.pdf` | SEAA combined BEV + PHEV file of the 2021-12..2023-12 layout, May 2023 (printed month in Greek capitals, a few model lines missing) | `scripts/test_fetch_greece.py` |
| `greece/Δελτίο-τύπου-ΣΕΑΑ-…-Αυγούστου-2026.pdf`, `greece/…-Μαΐου-2023.pdf` | SEAA monthly press releases (fuel shares; 2026 also preliminary counts) | `scripts/test_fetch_greece.py` |
| `colombia/fenalco_informe-del-sector-automotor-a-{septiembre-2026-9171,agosto-2026-9088,julio-2026-9021}.html` | FENALCO blog posts for the Sep/Aug/Jul 2026 automotive report (public press text; PDF itself behind login) | `scripts/test_fetch_colombia.py` (`test_fenalco_*`); [18-source-colombia.md](../../docs/architecture/18-source-colombia.md) § FENALCO press-text fallback |
| `colombia/fenalco_blog_gremial-4.html` | FENALCO gremial-4 blog index (lists the monthly car and motorcycle reports) | `scripts/test_fetch_colombia.py` (`test_fenalco_*`) |
| `colombia/andi_noticias.html`, `colombia/andi_noticia_18083.html`, `colombia/andi_noticia_18084.html` | ANDI press-note listing; the Aug-2026 car note (boletín embedded as iframe) and the motorcycle note beside it | `scripts/test_fetch_colombia.py` (`test_andi_news_*`, `test_resolve_bulletin_tries_press_notes_before_guessing`) |
| `colombia/eh_bulletin_{2026-01,2026-02,2026-10}.txt` | `pdftotext -layout` text of the FENALCO/ANDI "Boletín de Vehículos Eléctricos e Híbridos" for Jan 2026 (no "Acumulado" tables), Feb 2026 ("Ene-feb 2025" column labels over 2026 figures, "DONG FENG") and Oct 2026 (Drive copy; month brand tables whose "OTRAS MARCAS" line does not match the total; chart pages removed) | `scripts/test_fetch_colombia.py` (`test_eh_*`); [18-source-colombia.md](../../docs/architecture/18-source-colombia.md) § 10 |
| `colombia/fenalco_eh_post_octubre-2026-9253.html` | FENALCO gremial-4 post for the Oct 2026 EV & hybrid bulletin, which embeds the PDF as a Google Drive preview (anonymous CSRF tokens replaced by `REDACTED`) | `scripts/test_fetch_colombia.py` (`test_eh_fenalco_post_drive_link`) |
| `vietnam/vama-cover-2026-09.pdf`, `vietnam/vama-detail-2026-09.pdf` | VAMA cover letter (total industry, members' PC / BEV / Hybrid subtotals) and Detail sheet (member models), September 2026 | `scripts/test_fetch_vietnam.py`; [64-source-vietnam.md](../../docs/architecture/64-source-vietnam.md) |
| `south_africa/20261112-Q3-2026-naamsa-review-pages-6-7.pdf` | pages 6-7 of the naamsa Q3-2026 Quarterly Review (section 7 sales sentence, NEV table), images stripped; its CID fonts ship wrong ToUnicode maps, so the plain text layer is garbled | `scripts/test_fetch_south_africa.py` (`test_q3_2026_garbled_text_layer_is_repaired`); [60-source-south-africa.md](../../docs/architecture/60-source-south-africa.md) §6 |

All were uploaded by the maintainer (`Add files via upload`) while the dev
sandbox could not reach the source, and moved here from `data/` in 2026-10 (the `greece/` files were mirrored
from seaa.gr by a GitHub Actions run in 2026-10, the sandbox being blocked; the `colombia/` pages were saved from
andi.com.co / fenalco.com.co on 2026-10-24, anonymous CSRF tokens replaced by `REDACTED`; the `vietnam/`
files were downloaded from vama.org.vn by a GitHub Actions run in 2026-10).
Add a file here only together with the test or doc that uses it, and list it
in this table.
