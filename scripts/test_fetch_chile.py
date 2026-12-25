#!/usr/bin/env python3
"""Offline regression tests for the report discovery in scripts/fetch_chile.py.

Run:  python scripts/test_fetch_chile.py

ANAC renames its two monthly PDFs without notice (Agosto-, Octubre- and
Noviembre-2026).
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
]

# Noviembre-2026: only the renamed Emisiones file is pinned. The run that failed
# on it (2026-12-24) had found Mercado, but its log does not print that name.
NOV_EMISIONES = "Informe_Cero_y_Bajas_Emisiones_Noviembre_2026.pdf"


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
               "10-ANAC_CyBE_Octubre_2026_Final.pdf", "ANAC_CyBE_Octubre_2026_Final_.pdf"):
        assert e_re.search(ok), ok
    for bad in ("ANAC_CyBE_Septiembre_2026_Final.pdf", "ANAC_CyBE_Octubre_2025_Final.pdf",
                "ANAC-Mercado-Automotor-Octubre-2026.pdf", "ANAC_CyBE_Octubre_2026_Final.docx"):
        assert not e_re.search(bad), bad


def test_separators_and_prefixes_are_interchangeable_in_both_names():
    m_re, e_re = fc.report_patterns("Noviembre", 2026)
    assert e_re.search(NOV_EMISIONES) and not m_re.search(NOV_EMISIONES)
    for ok in ("ANAC_Mercado_Automotor_Noviembre_2026.pdf",
               "Mercado-Automotor-Noviembre-2026_.pdf",
               "11_ANAC_Mercado_Automotor_Noviembre_2026_Final.pdf"):
        assert m_re.search(ok) and not e_re.search(ok), ok
    for bad in ("Informe_Cero_y_Bajas_Emisiones_Octubre_2026.pdf",
                "Informe_Cero_y_Bajas_Emisiones_Noviembre_2025.pdf"):
        assert not e_re.search(bad), bad


def test_discover_finds_the_november_rename_from_the_listing():
    # the listing that failed the run of 2026-12-24
    html = _page("ANAC-Mercado-Automotor-Noviembre-2026.pdf", NOV_EMISIONES,
                 "ANAC_CyBE_Octubre_2026_Final.pdf", base=f"{UP}/2026/12")
    got, err = _discover(html, 11, 2026)
    assert err is None, err
    assert got[1] == f"{UP}/2026/12/{NOV_EMISIONES}"


def test_canonical_fallback_probes_the_newest_name_first():
    assert fc.canonical_urls(2026, 11)[1][0] == f"{UP}/2026/12/{NOV_EMISIONES}"
    _, emisiones = fc.canonical_urls(2026, 10)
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
