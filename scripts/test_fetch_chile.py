#!/usr/bin/env python3
"""Offline regression tests for the report discovery in scripts/fetch_chile.py.

Run:  python scripts/test_fetch_chile.py

ANAC renames its two monthly PDFs without notice (Agosto-2026, Octubre-2026).
A missed rename kept the Chile run green for weeks while it waited for a file
that was already online, so the filenames seen in the wild are pinned here, and
a half-found month has to be loud. The filenames and the listing are real
(https://www.anac.cl/category/estudio-de-mercado/, 2026-11-28); no network.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_chile as fc  # noqa: E402

UP = "https://www.anac.cl/wp-content/uploads"

# (month, year, mercado filename, emisiones filename) as published
SEEN = [
    (1, 2026, "01-ANAC-Mercado-Automotor-Enero-2026.pdf",
     "01-ANAC-Informe-Cero-y-Bajas-Emisiones-Enero-2026_.pdf"),
    (2, 2026, "02-ANAC-Mercado-Automotor-Febrero-2026.pdf",
     "02-ANAC-Informe-Cero-y-Bajas-Emisiones-Febrero-202677.pdf"),
    (4, 2026, "04-ANAC-Mercado-Automotor-Abril-202634.pdf",
     "04-ANAC-Informe-Cero-y-Bajas-Emisiones-Abril-2026.pdf"),
    (7, 2026, "07-ANAC-Mercado-Automotor-Julio-2026.pdf",
     "07-ANAC-Informe-Cero-y-Bajas-Emisiones-Julio-2026.pdf"),
    (8, 2026, "08-ANAC-Mercado-Automotor-Agosto-2026.pdf",
     "Informe-Cero-y-Bajas-Emisiones-Agosto-2026_.pdf"),
    (9, 2026, "09-ANAC-Mercado-Automotor-Septiembre-2026.pdf",
     "Informe-Cero-y-Bajas-Emisiones-Septiembre-2026.pdf"),
    (10, 2026, "ANAC-Mercado-Automotor-Octubre-2026.pdf",
     "ANAC_CyBE_Octubre_2026_Final.pdf"),
    (11, 2026, "ANAC-Mercado-Automotor-Noviembre-2026.pdf",
     "Informe_Cero_y_Bajas_Emisiones_Noviembre_2026.pdf"),
]


def _page(*names, base=f"{UP}/2026/11"):
    links = "".join(f'<li><a href="\n{base}/{n}">{n}</a></li>' for n in names)
    return f"<html><body><ul>{links}<a href='/about'>x</a></ul></body></html>"


class _Page:
    def __init__(self, html):
        self.text, self.status_code = html, 200

    def raise_for_status(self):
        pass


def _discover(html, month, year, resolvable=()):
    """discover_pdfs() against a fake listing; `resolvable` = URLs the canonical
    probe may find. Returns ((mercado, emisiones), exit message or None)."""
    saved = (fc.HTTP.get, fc._url_resolves)
    fc.HTTP.get = lambda url, **kw: _Page(html)
    fc._url_resolves = lambda url: url in resolvable
    try:
        return fc.discover_pdfs(year, month), None
    except SystemExit as e:
        return None, str(e)
    finally:
        fc.HTTP.get, fc._url_resolves = saved


def test_every_filename_seen_so_far_is_recognised():
    for month, year, mercado, emisiones in SEEN:
        m_re, e_re = fc.report_patterns(fc.SPANISH_MONTHS[month], year)
        assert m_re.search(mercado), mercado
        assert e_re.search(emisiones), emisiones
        assert not m_re.search(emisiones) and not e_re.search(mercado)


def test_cybe_pattern_variants_and_no_false_match():
    _, e_re = fc.report_patterns("Octubre", 2026)
    for ok in ("ANAC_CyBE_Octubre_2026_Final.pdf", "ANAC_CyBE_Octubre_2026.pdf",
               "ANAC-CyBE-Octubre-2026-Final.pdf", "anac_cybe_octubre_2026_final.pdf",
               "10-ANAC_CyBE_Octubre_2026_Final.pdf", "ANAC_CyBE_Octubre_2026_Final_.pdf",
               "Informe_Cero_y_Bajas_Emisiones_Octubre_2026.pdf",
               "10_ANAC_Informe_Cero_y_Bajas_Emisiones_Octubre_2026_Final.pdf"):
        assert e_re.search(ok), ok
    for bad in ("ANAC_CyBE_Septiembre_2026_Final.pdf", "ANAC_CyBE_Octubre_2025_Final.pdf",
                "ANAC-Mercado-Automotor-Octubre-2026.pdf", "ANAC_CyBE_Octubre_2026_Final.docx",
                "Informe_Cero_y_Bajas_Emisiones_Octubre_2026_vs_2025.pdf"):
        assert not e_re.search(bad), bad


def test_mercado_pattern_takes_the_same_variations():
    m_re, _ = fc.report_patterns("Noviembre", 2026)
    for ok in ("ANAC_Mercado_Automotor_Noviembre_2026.pdf", "Mercado-Automotor-Noviembre-2026_.pdf",
               "11-ANAC-Mercado-Automotor-Noviembre-2026_Final.pdf"):
        assert m_re.search(ok), ok
    for bad in ("ANAC-Mercado-Automotor-Octubre-2026.pdf", "ANAC-Mercado-Automotor-Noviembre-2025.pdf"):
        assert not m_re.search(bad), bad


def test_canonical_fallback_probes_the_newest_name_first():
    _, emisiones = fc.canonical_urls(2026, 10)
    assert emisiones[0] == f"{UP}/2026/11/Informe_Cero_y_Bajas_Emisiones_Octubre_2026.pdf"
    assert f"{UP}/2026/11/ANAC_CyBE_Octubre_2026_Final.pdf" in emisiones
    assert f"{UP}/2026/11/ANAC_CyBE_Octubre_2026.pdf" in emisiones
    # the older forms stay probed
    assert f"{UP}/2026/09/Informe-Cero-y-Bajas-Emisiones-Agosto-2026_.pdf" in \
        fc.canonical_urls(2026, 8)[1]
    assert f"{UP}/2026/08/07-ANAC-Informe-Cero-y-Bajas-Emisiones-Julio-2026.pdf" in \
        fc.canonical_urls(2026, 7)[1]


def test_discover_finds_the_october_pair_from_the_listing():
    html = _page("ANAC-Mercado-Automotor-Octubre-2026.pdf", "ANAC_CyBE_Octubre_2026_Final.pdf",
                 "Informe-Cero-y-Bajas-Emisiones-Septiembre-2026.pdf",
                 "09-ANAC-Mercado-Automotor-Septiembre-2026.pdf")
    got, err = _discover(html, 10, 2026)
    assert err is None
    assert got == (f"{UP}/2026/11/ANAC-Mercado-Automotor-Octubre-2026.pdf",
                   f"{UP}/2026/11/ANAC_CyBE_Octubre_2026_Final.pdf")


def test_discover_finds_the_october_cybe_by_canonical_probe_when_unlisted():
    url = f"{UP}/2026/11/ANAC_CyBE_Octubre_2026_Final.pdf"
    html = _page("ANAC-Mercado-Automotor-Octubre-2026.pdf")           # post lacks the PDF link
    got, err = _discover(html, 10, 2026, resolvable={url})
    assert err is None and got[1] == url


def test_mercado_without_emisiones_is_a_warning_not_a_failure():
    import io
    import contextlib
    html = _page("ANAC-Mercado-Automotor-Octubre-2026.pdf",
                 "Informe-Cero-y-Bajas-Emisiones-Septiembre-2026.pdf")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        got, err = _discover(html, 10, 2026)
    assert err is None and got[0] and got[1] is None
    assert "::warning::Chile Octubre 2026: found Mercado Automotor but not " \
           "Cero y Bajas Emisiones" in buf.getvalue()


def test_a_renamed_file_for_the_month_fails_loudly():
    # the pre-fix situation: the CyBE PDF is listed under a name no pattern knows
    html = _page("ANAC-Mercado-Automotor-Octubre-2026.pdf", "ANAC_Emisiones_Octubre_2026_v2.pdf")
    got, err = _discover(html, 10, 2026)
    assert got is None and err
    assert err.startswith("::error::") and "ANAC_Emisiones_Octubre_2026_v2.pdf" in err
    assert "Cero y Bajas Emisiones not found" in err and "Nothing written" in err


RANKING = "RANKING DE VENTAS POR MARCA - HÍBRIDOS CONVENCIONALES - "


def test_monthly_hybrids_from_both_table_layouts():
    one_line = ("Segmento Vehículo de Pasajeros SUV Camionetas Total\n1 TOYOTA 18 100,0%\n"
                "Total 18 100,0% 1.004 100,0% 41 100,0% 1.063 100,0%\n")
    # Noviembre-2026: one cell per line, a "Total" column header, a brand with 100,0%
    cells = ("Segmento Marca Rnk Camionetas Uni %Part Total Uni %Part 1 TOYOTA 31 63,3% 504 43,4% 535 43,1% "
             "5 FORD 33 2,8% 31 100,0% 64 5,2% Total 49 100,0% 1.160 100,0% 31 100,0% 1.240 100,0% INFORME")
    ytd = RANKING + "ACUMULADO A NOVIEMBRE 2026\nTotal 546 100,0% 13.509 100,0% 14.055 100,0%\n"
    for table, want in ((one_line, 1063), (cells.replace(" ", "\n") + "\n", 1240),
                        (one_line.replace("1.063 100", "1.063100"), 1063)):
        assert fc._parse_convencional_monthly(RANKING + "NOVIEMBRE 2026\n" + table + ytd) == want
    assert fc._parse_convencional_monthly(ytd) is None, "never the year-to-date table"
    broken = one_line.replace("1.004", "1.005")
    assert fc._parse_convencional_monthly(RANKING + "NOVIEMBRE 2026\n" + broken) is None, \
        "segments that do not add up are not trusted"


def test_plug_ins_from_the_one_cell_per_line_table():
    text = "\n".join("Eléctricos (BEV)|10.504|122,7%|1.300|187,0%|Híbrido Enchufable (PHEV)|7.035|171,4%|804|288,4%|"
                     "Eléct. de Rango Ext. Enchufable (P-REEV)|1.183|369,4%|116|50,6%|Total|18.722|147,6%|2.220|201,2%".split("|"))
    assert fc._parse_tech_table(text) == {"BEV": 1300, "PHEV": 920}


def _csv(*periods):
    import tempfile
    path = Path(tempfile.mkdtemp()) / "Chile.csv"
    path.write_text("period,BEV\n" + "".join(f"{p},1\n" for p in periods), encoding="utf-8")
    return str(path)


def test_a_missed_month_is_fetched_again():
    from datetime import date
    day = date(2027, 1, 14)
    assert fc.months_to_fetch(_csv("2026-09", "2026-10", "2026-11"), day) == [(2026, 12)]
    assert fc.months_to_fetch(_csv("2026-09", "2026-10"), day) == [(2026, 11), (2026, 12)], "oldest first"
    assert fc.months_to_fetch(_csv("2026-10", "2026-12"), day) == [(2026, 11)], "a hole behind the newest month"
    assert fc.months_to_fetch(_csv("2026-10", "2026-11", "2026-12"), day) == []
    assert fc.months_to_fetch(_csv("2026-12"), day) == [], "nothing before the series starts"


def test_an_overdue_month_that_cannot_be_found_warns_and_does_not_block_the_next():
    import argparse
    import contextlib
    import io
    args = argparse.Namespace(csv=_csv("2026-10"), force=False, mercado_url=None, emisiones_url=None)
    saved = fc.discover_pdfs
    fc.discover_pdfs = lambda y, m: (None, None)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            fc.fetch_month(args, 2026, 11, overdue=True)
            fc.fetch_month(args, 2026, 12)
    finally:
        fc.discover_pdfs = saved
    out = buf.getvalue()
    assert out.count("::warning::Chile is missing a month") == 1 and "2026-12" in out


def test_nothing_published_yet_stays_quiet():
    import io
    import contextlib
    html = _page("09-ANAC-Mercado-Automotor-Septiembre-2026.pdf",
                 "Informe-Cero-y-Bajas-Emisiones-Septiembre-2026.pdf")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        got, err = _discover(html, 10, 2026)
    assert err is None and got == (None, None)
    assert "::warning::" not in buf.getvalue()


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} tests passed")
