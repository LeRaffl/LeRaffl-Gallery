#!/usr/bin/env python3
"""Tests for scripts/fetch_romania.py. No network, no PDF library.

Run:  python scripts/test_fetch_romania.py
"""
import csv
import datetime as dt
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_romania as ro  # noqa: E402

# The layout since June 2025: one table below the other, prose mixed in.
RELEASE = """09 octombrie 2026
COMUNICAT DE PRESĂ
în luna septembrie și pe primele 9 luni din 2026
• Autoturismele “electrificate” au o creștere, realizând o cotă de piață de 64%, din care:
➢ Autoturismele mild-hybrid (MHEV) înregistrează o scădere de -11%, cu o cotă de piață de 18,2%;
➢ Autoturismele full-hybrid (FHEV) înregistrează o creștere de +1%, cu o cotă de piață de 20,8%;
➢ Autoturismele plug-in hybrid (PHEV) au o creștere de +131%, cu o cotă de piață de 17%;
➢ Autoturismele pur electrice (BEV) înregistrează o creștere de +17%, cu o cotă de piață de 7.9%;
I. Autoturismele au înregistrat, în luna septembrie 2026, un volum de 10 952 unități, cu -12% mai puțin
motorizările pe benzină* înregistrează o scădere de -45%, ajungând la o
pondere de 31,6%, în timp ce motorizările pe motorină înregistrează o scădere de -39%, ajungând la o
pondere de 3.4%.
Top Mărci – ELECTRICE
electrice sunt: Tesla Model Y cu 886 unități și BYD 1603 72 -
TESLA 1583 646 +145%
FORD 872 528 +65%
RENAULT 424 290 +46%
MERCEDES-BENZ 423 228 85%
Alte Mărci 2965 3640 -
Total 7870 5404 +45,6%
Top Mărci - PLUG-IN HYBRID
În ceea ce privește autoturismele plug-in, top 3 modele din MARCA YTD 2026 YTD 2025 var%
BYD 2570 73 -
2026 este condus de: BYD Seal U DM-i cu 1230 unități, CHERY 1403 17 -
VOLKSWAGEN 1040 890 +16,8%
TOYOTA 1031 503 +105%
MERCEDES-BENZ 867 1023 -15%
Alte Mărci 4377 3908
Total 1866 6414 +76%
Top Mărci - FULL HYBRID
au pe primul loc din top 3 din 2026: Toyota Corolla cu TOYOTA 8622 9167 -6%
Total 21493 20706 +3,8%
Top Mărci - MILD HYBRID
Total 22592 26421 -14%
"""
SIDE_BY_SIDE = """3 iunie 2024
în luna mai 2024, un volum de 15477 unități
când reprezentau 10.3%, în timp ce autoturismele plug-in hybrid dețin o cotă de piață de 2.6%, față de mai
Top Mărci – ELECTRICE Top Mărci - PLUG-IN HYBRID Top Mărci - FULL HYBRID
DACIA 1859 2550 -27.1% MERCEDES-BENZ 505 405 24.7% TOYOTA 4306 3097 39%
Total 4856 5409 -10.2% Total 2343 2137 9.6% Total 7314 5021 45.7%
"""
Y2023 = """15 Martie 2023
în luna februarie 2023, un volum de 12.338 unități
Top Marci - Electrice
TOTAL 1038 485 114.0% 2107 1055 99.7%
Top Marci - Plug-in hybrid
TOTAL 431 282 52.8% 845 626 35.0%
Top Marci - Full Hybrid
TOTAL 897 663 35.3% 2083 1405 48.3%
"""
HEADER = ["period", "time_interval", "variant", "source", "BEV", "PHEV", "HEV", "PETROL",
          "DIESEL", "OTHERS", "TOTAL", "notes"]


def raises(fn, *a):
    try:
        fn(*a)
    except ro.ParseError as e:
        return str(e)
    raise AssertionError(f"{fn.__name__} accepted it")


def store_row(period, total, ytd, prior=("", "", "", ""), **more):
    return {**{f: "" for f in ro.FIELDS}, "release": period, "total": str(total),
            **dict(zip(ro.KINDS, map(str, ytd))),
            **{f"{k}_prior": str(v) for k, v in zip(ro.KINDS, prior)}, "url": f"https://apia/{period}", **more}


def test_stacked_layout_and_a_misprinted_total():
    r = ro.parse_release(RELEASE, "2026-09")
    assert r["published"] == "2026-10-09" and r["total"] == "10952"
    # "Total 1866" is September alone; the brands add up to 11,288 (+76 %).
    assert [r[k] for k in ro.KINDS] == ["7870", "11288", "21493", "22592"]
    assert [r[f"{k}_prior"] for k in ro.KINDS] == ["5404", "6414", "20706", "26421"]
    assert "1866" in r["note"]
    assert [r[f"share_{k}"] for k in (*ro.KINDS, "petrol", "diesel")] == [
        "7.9", "17.0", "20.8", "18.2", "31.6", "3.4"]
    # Neither the total nor the brands fit the printed change: refused.
    raises(ro.parse_release, RELEASE.replace("+76%", "+12%"), "2026-09")


def test_older_layouts():
    r = ro.parse_release(SIDE_BY_SIDE, "2024-05")
    assert [r[k] for k in ro.KINDS] == ["4856", "2343", "7314", ""] and r["share_phev"] == "2.6"
    r = ro.parse_release(Y2023, "2023-02")
    assert (r["phev"], r["phev_prior"], r["phev_month"], r["phev_month_prior"]) == ("845", "626", "431", "282")


def test_wrong_or_unreadable_release_is_refused():
    assert "not the one for 2026-05" in raises(ro.parse_release, RELEASE, "2026-05")
    raises(ro.parse_release, RELEASE.replace("volum de 10 952", "volum"), "2026-09")
    raises(ro.parse_release, RELEASE.split("Top Mărci")[0], "2026-09")
    raises(ro.parse_release, RELEASE.replace("10 952", "1 095 200"), "2026-09")


def test_months_out_of_cumulative_tables():
    st = {r["release"]: r for r in (
        store_row("2025-01", 10000, (300, 500, 2000, 2500)),
        store_row("2025-02", 10000, (500, 1100, 4000, 5000)),
        store_row("2026-01", 10000, (400, 900, 2000, 2500), (290, 480, 2010, 2500)),
        store_row("2026-02", 10000, (900, 2000, 4200, 5000), (500, 1070, 4020, 5000)),
        store_row("2026-03", 10000, (1500, 2100, 7600, 7500), share_phev="12.0"))}
    c = ro.month_counts(st, "2025-02")
    assert (c["PHEV"], c["BEV"]) == (590, 210), "the later print: 1070 - 480"
    assert "a year later" in c["how"]["PHEV"]
    c = ro.month_counts(st, "2026-02")
    assert (c["PHEV"], c["FHEV"]) == (1100, 2200) and "release 2026-02" in c["how"]["PHEV"]
    # March: the table says 100 plug-ins, the text 12 %. Cars were moved to
    # another line since January, so the month is the share.
    c = ro.month_counts(st, "2026-03")
    assert c["PHEV"] == 1200 and "12 %" in c["how"]["PHEV"]
    # A missing release leaves both months open, never a two-month sum.
    del st["2026-02"]
    assert ro.month_counts(st, "2026-03")["PHEV"] is None and ro.plugins("2026-02", st) is None


def _write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)


def test_rows():
    st = {"2026-01": store_row("2026-01", 1000, (100, 120, 200, 180), share_diesel="5.0"),
          "2026-02": store_row("2026-02", 2000, (300, 350, 700, 480), share_diesel="4.0")}
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "Romania.csv"
        _write(path, [["2025-12", "monthly", "Whole", "ACEA", "1.50", "0.0", "7", "300", "50", "100", "458.5", "x"],
                      ["2026-01", "monthly", "Whole", "ACEA", "100.0", "0.0", "505.0", "300.0", "60.0", "100.0",
                       "1065.0", "PHEV estimated: by a guess; derived: y; https://acea/jan"]])
        assert ro.update_csv(st, path) == ["2026-01", "2026-02"]
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[1] == "2025-12,monthly,Whole,ACEA,1.50,0.0,7,300,50,100,458.5,x", "untouched row keeps its bytes"
        jan, feb = list(csv.DictReader(lines))[1:]
        # ACEA's month: only the hybrids are split, its total and fuels stay.
        assert (jan["source"], jan["PHEV"], jan["HEV"], jan["TOTAL"]) == ("ACEA / APIA", "120.0", "385.0", "1065.0")
        assert jan["notes"].endswith("; derived: y; https://acea/jan") and "guess" not in jan["notes"]
        # Not at ACEA yet: APIA's own counts; petrol and LPG like the month before (3 : 1).
        assert feb["source"] == "APIA" and feb["notes"].startswith("provisional")
        assert [float(feb[k]) for k in ("BEV", "PHEV", "HEV", "DIESEL", "TOTAL")] == [200, 230, 800, 80, 2000]
        assert (float(feb["PETROL"]), float(feb["OTHERS"])) == (518, 172)
        assert ro.update_csv(st, path) == [], "a second run changes nothing"


def test_acea_replaces_the_provisional_row():
    import fetch_acea as fa
    st = {"2026-01": store_row("2026-01", 1000, (100, 120, 200, 180), share_diesel="5.0")}
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "Romania.csv"
        _write(path, [["2025-12", "monthly", "Whole", "ACEA", "90.0", "0.0", "400.0", "300.0", "60.0", "100.0",
                       "950.0", ""]])
        assert ro.update_csv(st, path) == ["2026-01"]
        original, ro.load_store = ro.load_store, lambda: st
        try:
            acea = {"BEV": (101, 0), "PHEV": (0, 0), "HEV": (502, 0), "PETROL": (290, 0), "DIESEL": (62, 0),
                    "OTHERS": (55, 0), "TOTAL": (1010, 0)}
            assert fa.update_country(Path(d), "Romania", {k: v for k, v in acea.items()}, "2026-01", "https://acea/jan")
        finally:
            ro.load_store = original
        jan = [r for r in csv.DictReader(open(path, encoding="utf-8")) if r["period"] == "2026-01"][0]
        assert (jan["source"], jan["PHEV"], jan["HEV"], jan["DIESEL"], jan["TOTAL"]) == (
            "ACEA / APIA", "120.0", "382.0", "62.0", "1010.0"), jan


def test_links_and_dates():
    page = ('<a href="https://static.apia.ro/uploads/comunicate/Comunicat-de-pres%C4%83-APIA---Pia%C8%9Ba-Auto-'
            'Mai-2026,-analiza-(1).pdf">x</a><a href="https://static.apia.ro/uploads/Garantie-legala.pdf">y</a>'
            '<a href="https://static.apia.ro/uploads/comunicate/Piata-Auto---Noiembrie-2024.pdf ">z</a>')
    links = ro.release_links(page)
    assert sorted(links) == ["2024-11", "2026-05"] and links["2026-05"].endswith("Mai-2026,-analiza-(1).pdf")
    assert ro.last_month(dt.date(2027, 1, 4)) == "2026-12"
    assert ro.wanted({"2026-10": {}}, "2027-01") == ["2026-11", "2026-12", "2027-01"]
    assert ro.wanted({"2026-12": {}}, "2026-12") == []


def test_the_repo():
    """The stored releases and data/Romania.csv say the same."""
    st = ro.load_store()
    assert len(st) >= 47 and ro.update_csv(st, dry_run=True) == []
    rows = {r["period"]: r for r in csv.DictReader(open(ro.CSV_PATH, encoding="utf-8"))}
    year = lambda y: sum(float(r["PHEV"]) for p, r in rows.items() if p.startswith(y))   # noqa: E731
    assert (year("2022"), year("2023"), year("2024")) == (3830, 5497, 6338), "APIA's yearly tables"
    assert ro.cross_check(st) == [], "plug-in + full + mild = ACEA's hybrids"


def test_same_cars_as_acea():
    """The switch changes the split of ACEA's hybrids and nothing else: the
    year is still Eurostat's M1 count (= ACEA's), not APIA's narrower one."""
    rows = [r for r in csv.DictReader(open(ro.CSV_PATH, encoding="utf-8")) if r["source"] == ro.MERGED]
    m1 = {r["year"]: float(r["TOTAL"]) for r in csv.DictReader(
        open(ROOT / "reference" / "eurostat_car_fuels.csv", encoding="utf-8")) if r["country"] == "Romania"}
    for y in ("2022", "2023", "2024", "2025"):
        total = sum(float(r["TOTAL"]) for r in rows if r["period"].startswith(y))
        assert abs(total - m1[y]) <= 20, (y, total, m1[y])
    for r in rows:
        parts = sum(float(r[k]) for k in ("BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS"))
        assert abs(parts - float(r["TOTAL"])) <= 1, r
        both = float(r["notes"].split("ACEA's hybrids (")[1].split(")")[0])
        assert abs(float(r["PHEV"]) + float(r["HEV"]) - both) <= 0.5, r


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} tests passed")
