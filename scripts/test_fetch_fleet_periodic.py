#!/usr/bin/env python3
"""Regression tests for scripts/fetch_fleet_periodic.py (no network).

Run:  python scripts/test_fetch_fleet_periodic.py

Pins the three decoders (KBA FZ 27.2 workbook, Danmarks Statistik BIL52 CSV,
Statistik Austria .ods, Traficom PxWeb json-stat2), the sum check that refuses a row whose fuels do not add
up, the idempotent merge that never touches another country's row, and the
committed fleet/fleet_stock_periodic.csv.
"""
import csv
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_fleet_periodic as fp  # noqa: E402

checks = []


def check(ok, msg):
    checks.append((bool(ok), msg))


def raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    return False


# --- helpers ---------------------------------------------------------------
check(fp.period_before(2026, 10) == "2026-09" and fp.period_before(2026, 1) == "2025-12",
      "KBA's 1 October is the end of September, 1 January the end of December")
check(raises(lambda: fp.make_row("X", "2026-01", "monthly", "s", "", BEV=1, PETROL=2, TOTAL=4), ValueError),
      "a row whose fuels do not add up to TOTAL is refused")
check(fp.make_row("X", "2026-01", "monthly", "s", "", BEV=1, PETROL=2, TOTAL=3)["PHEV"] == "",
      "a column the source does not report stays blank, not zero")

# --- Germany ---------------------------------------------------------------
import openpyxl  # noqa: E402


def kba_book(title, wide=False, plugin_dash=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FZ 27.2"
    ws.append([])
    ws.append([None, "zurück zum Inhaltsverzeichnis"])
    ws.append([])
    ws.append([None, "Fahrzeugzulassungen (FZ)"])
    ws.append([None, "Bestand an Kraftfahrzeugen"])
    ws.append([None, title])
    ws.append([])
    if wide:
        ws.append(["Land", "Benzin", "Diesel", "Gas insgesamt"])
        ws.append(["Bayern", 1, 2, 3])
        return wb
    ws.append([None, "Land", "Kraftstoffart", "Krafträder", "Personenkraftwagen", "Kraftomnibusse"])
    ws.append([None, "Bayern", "Benzin", 9, 9, 9])
    ws.append([None, "Deutschland", "Benzin", 100, 28000, 5])
    ws.append([None, None, "Diesel", 1, 13000, "-"])
    ws.append([None, None, "Gas insgesamt", 1, 340, "-"])
    ws.append([None, None, "Elektro (BEV)", 1, 2500, "-"])
    ws.append([None, None, "Hybrid insgesamt", 1, 5000, "-"])
    ws.append([None, None, "darunter Plug-in", 1, 1200, "-"])
    ws.append([None, None, "Sonstige", 1, 10, "-"])
    ws.append([None, "Deutschland insgesamt", None, 108, 48850, 5])
    return wb


def save(wb):
    b = io.BytesIO()
    wb.save(b)
    b.seek(0)
    return b


de = fp.parse_fz27_2(save(kba_book("FZ 27.2 Bestand an Kraftfahrzeugen am 1. Oktober 2026 nach Bundesländern, Kraftstoffarten und Fahrzeugklassen")))
check(de["period"] == "2026-09" and de["time_interval"] == "quarterly" and de["country"] == "Germany",
      f"Germany: 1 Oct 2026 is period 2026-09, quarterly: {de['period']}")
check((de["BEV"], de["PHEV"], de["HEV"], de["PETROL"], de["DIESEL"], de["GAS"], de["OTHERS"], de["TOTAL"])
      == (2500, 1200, 3800, 28000, 13000, 340, 10, 48850),
      "Germany: HEV is hybrid minus plug-in, the Deutschland block (not a Land) is read, TOTAL checks")
check(raises(lambda: fp.parse_fz27_2(save(kba_book("FZ 27.2 Bestand an Kraftfahrzeugen am 1. Januar 2021 nach Bundesländern und Kraftstoffarten", wide=True))), fp.LayoutError),
      "Germany: the old wide layout raises LayoutError (skipped only for pre-2021-07 files)")
html = ('<a href="/SharedDocs/x/fz27_202607.xlsx?__blob=publicationFile&amp;v=3">a</a>'
        '<a href="/SharedDocs/x/fz27_202610.xlsx?__blob=publicationFile&amp;v=3">b</a>'
        '<a href="/SharedDocs/x/fz27_202610.xlsx?__blob=publicationFile&amp;v=3">dup</a>')
links = fp.kba_links(html)
check(len(links) == 2 and links[-1].startswith("https://www.kba.de/") and "&amp;" not in links[-1] and "202610" in links[-1],
      f"Germany: links are de-duplicated, absolute, oldest first: {links}")

# --- Denmark ---------------------------------------------------------------
dk_csv = "\n".join(["EJER;DRIV;TID;INDHOLD"] + [
    f"Total;{d};{t};{n}" for t, vals in {
        "2026M09": [("Total propellant", 100), ("Petrol", 40), ("Diesel", 20), ("LPG", 1), ("N-gas", 1), ("Electricity", 30),
                    ("Kerosene", 0), ("Hybrid/petrol", 5), ("Hybrid/diesel", 2), ("Hydrogen", 1), ("Ethanol", 0), ("Ethanol", 0)],
        "2026M10": [("Total propellant", 110), ("Petrol", 40), ("Diesel", 20), ("LPG", 1), ("N-gas", 1), ("Electricity", 40),
                    ("Kerosene", 0), ("Hybrid/petrol", 5), ("Hybrid/diesel", 2), ("Hydrogen", 1), ("Ethanol", ".."), ("Ethanol", "..")],
    }.items() for d, n in vals] + ["Households;Total propellant;2026M10;999"])
dk = fp.parse_bil52(dk_csv)
check([r["period"] for r in dk] == ["2026-09", "2026-10"], f"Denmark: YYYYMmm -> YYYY-MM, households ignored: {[r['period'] for r in dk]}")
check((dk[1]["BEV"], dk[1]["PHEV"], dk[1]["PETROL"], dk[1]["DIESEL"], dk[1]["OTHERS"], dk[1]["TOTAL"]) == (40, 7, 40, 20, 3, 110),
      "Denmark: hybrids are PHEV, gas/hydrogen/kerosene/ethanol are OTHERS, '..' counts as none")
bad = dk_csv.replace("Total;Petrol;2026M09;40", "Total;Petrol;2026M09;41")
check(len(fp.parse_bil52(bad)) == 1, "Denmark: an older month that does not add up is skipped, the newer one is kept")
check(raises(lambda: fp.parse_bil52(bad.replace("Total;Petrol;2026M10;40", "Total;Petrol;2026M10;41")), ValueError),
      "Denmark: the newest month that does not add up fails the run")

# --- Austria ---------------------------------------------------------------


def ods(sheets):
    def cell(v):
        if v is None:
            return "<table:table-cell/>"
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
    body = "".join(
        f'<table:table table:name="{n}">' + "".join("<table:table-row>" + "".join(cell(c) for c in r) + "</table:table-row>" for r in rows) + "</table:table>"
        for n, rows in sheets.items())
    xml = ('<?xml version="1.0"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
           f"<office:body><office:spreadsheet>{body}</office:spreadsheet></office:body></office:document-content>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("content.xml", xml)
    return b.getvalue()


at_rows = [["Vorläufiger Pkw-Bestand nach Kraftstoffart bzw. Energiequelle und Bundesland am 31.10.2026", None],
           ["Kraftstoffart bzw. Energiequelle", "Österreich"],
           ["Benzin inkl. Flex-Fuel", 50], ["darunter Benzin Flex-Fuel", 3], ["Diesel", 40], ["Elektro", 8],
           ["Benzin/Elektro (hybrid)", 6], ["Diesel/Elektro (hybrid)", 2], ["Erdgas", 1], ["Flüssiggas", 1],
           ["Wasserstoff (Brennstoffzelle)", 1], ["Pkw insgesamt", 109], ["Q: STATISTIK AUSTRIA", None],
           ["Marke", "Oktober 2026"], ["AUDI", 7]]
at = fp.parse_at_workbook(ods({"Fahrzeuge": [["x"]], "Pkw_nach_Kraftstoff": at_rows}))
check((at["period"], at["BEV"], at["HEV"], at["PETROL"], at["DIESEL"], at["OTHERS"], at["TOTAL"], at["PHEV"]) == ("2026-10", 8, 8, 50, 40, 3, 109, ""),
      f"Austria: month-end period, hybrids combined in HEV (PHEV blank), Flex-Fuel not double counted: {at}")
old = fp.parse_at_workbook(ods({"Fahrzeuge": [["x"]], "Pkw": [["Vorläufiger Pkw-Bestand am 31.12.2024 nach Kraftstoffart bzw. Energiequelle", None]] + at_rows[1:12] + [["Marke", "x"], ["AUDI", 7]]}))
check(old["period"] == "2024-12" and old["TOTAL"] == 109, "Austria: the Dec 2024 workbook (sheet 'Pkw', brand table below) reads too")
check(raises(lambda: fp.parse_at_workbook(ods({"Pkw_nach_Kraftstoff": at_rows[:2] + [["Neuer Treibstoff", 5]] + at_rows[2:]})), RuntimeError),
      "Austria: an unknown fuel row fails the run instead of vanishing")
names = [n for n, _ in fp.at_urls()]
check(names[0] == "BestandFahrzeugeDezember2024VorlaeufigeDaten.ods" and all(n.endswith(".ods") for n in names),
      "Austria: month URLs start at the first workbook that exists")

# --- Finland ---------------------------------------------------------------
fuels = ["YH", "01", "02", "04", "39", "44", "38", "Y"]
qs = ["2025Q4", "2026Q1"]
data = {"YH": [100, 110], "01": [50, 52], "02": [30, 28], "04": [10, 14], "39": [5, 6], "44": [1, 1], "38": [3, 8], "Y": [1, 1]}
fi_doc = {"id": ["Maakunta", "Ajoneuvoluokka", "Käyttövoima", "Vuosineljännes"], "size": [1, 1, len(fuels), len(qs)],
          "dimension": {"Maakunta": {"category": {"index": {"MA1": 0}}}, "Ajoneuvoluokka": {"category": {"index": {"01": 0}}},
                        "Käyttövoima": {"category": {"index": {f: i for i, f in enumerate(fuels)}}},
                        "Vuosineljännes": {"category": {"index": {q: i for i, q in enumerate(qs)}}}},
          "value": [data[f][i] for f in fuels for i in range(len(qs))]}
fi = fp.parse_fi_quarterly(fi_doc)
check([r["period"] for r in fi] == ["2025-12", "2026-03"] and fi[0]["time_interval"] == "quarterly",
      "Finland: 2025Q4 is period 2025-12, quarterly")
check((fi[1]["BEV"], fi[1]["PHEV"], fi[1]["PETROL"], fi[1]["DIESEL"], fi[1]["OTHERS"], fi[1]["TOTAL"]) == (14, 7, 60, 28, 1, 110),
      "Finland: both plug-in fuels are PHEV, bi-fuel petrol joins PETROL")
fi_doc["value"][0] = 90
check(raises(lambda: fp.parse_fi_quarterly(fi_doc), ValueError), "Finland: a quarter whose fuels do not add up fails the run")
fi_doc["value"][0] = 100
fi_doc["dimension"]["Käyttövoima"]["category"]["index"]["99"] = 7
fi_doc["dimension"]["Käyttövoima"]["category"]["index"].pop("Y")
check(raises(lambda: fp.parse_fi_quarterly(fi_doc), RuntimeError), "Finland: an unknown driving-power code fails the run")

# --- merge -----------------------------------------------------------------
d = Path(tempfile.mkdtemp()) / "periodic.csv"
a = fp.make_row("Austria", "2026-10", "monthly", "s", "n", BEV=1, PETROL=2, TOTAL=3)
b = fp.make_row("Denmark", "2026-10", "monthly", "s", "n", BEV=4, PETROL=5, TOTAL=9)
check(fp.upsert([a, b], d) == (2, 0, 0), "merge: first write adds both rows")
first = d.read_text(encoding="utf-8")
check(fp.upsert([a, b], d) == (0, 0, 2) and d.read_text(encoding="utf-8") == first, "merge: unchanged source -> unchanged file")
b2 = dict(b, BEV=5, PETROL=4)
check(fp.upsert([b2], d) == (0, 1, 1), "merge: a revised month is replaced, the other country's row is kept")
a_line = [l for l in d.read_text(encoding="utf-8").splitlines() if l.startswith("Austria")][0]
check(a_line == [l for l in first.splitlines() if l.startswith("Austria")][0], "merge: Austria's line is byte-for-byte unchanged")
check(fp.upsert([fp.make_row("Denmark", "2026-11", "monthly", "s", "n", BEV=1, TOTAL=1)], d) == (1, 0, 2), "merge: a new month is appended")

# --- committed file --------------------------------------------------------
rows = fp.read_rows()
check(rows, "fleet/fleet_stock_periodic.csv exists and has the schema header")
keys = [(r["country"], r["variant"], r["period"]) for r in rows]
check(len(keys) == len(set(keys)) and keys == sorted(keys), "committed file: unique keys, sorted")
check(all(sum(int(r[f]) for f in fp.FUELS if r[f]) == int(r["TOTAL"]) for r in rows), "committed file: every row's fuels add up to TOTAL")
check({r["country"] for r in rows} >= {"Austria", "Denmark", "Germany", "Finland"}, "committed file: all four countries present")
check(all(r["time_interval"] == ("quarterly" if r["country"] in ("Germany", "Finland") else "monthly") for r in rows),
      "committed file: Germany and Finland quarterly, Denmark and Austria monthly")

bad = [m for ok, m in checks if not ok]
for ok, m in checks:
    print(("ok   " if ok else "FAIL ") + m)
print(f"{len(checks) - len(bad)}/{len(checks)} checks passed")
sys.exit(1 if bad else 0)
