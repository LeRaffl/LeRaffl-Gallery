#!/usr/bin/env python3
"""
Fetch the *sub-annual* passenger-car stock (Bestand) of Germany, Denmark,
Austria and Finland and upsert it into ``fleet/fleet_stock_periodic.csv``.

Why a second fleet file
-----------------------
``fleet/fleet_initial.csv`` is annual (one row per year, stock at 31 Dec) and
that is all Eurostat and most national offices give. Three offices publish the
same split much more often, so a post can set "cars on the road today" against
"new cars this year" without waiting for the next year-end:

    country   source                         cadence    newest (checked 2026-12-08)
    Germany   KBA FZ 27 (FZ 27.2, 27.9)      quarterly  stock 1 Oct 2026 (= end Q3)
    Denmark   Danmarks Statistik BIL52       monthly    end of Oct 2026
    Austria   Statistik Austria Kfz-Bestand  monthly    31 Oct 2026 (provisional)
    Finland   Traficom 040_kanta_tau_104      quarterly  30 Sep 2026

The annual file stays the Fleet tab's input (it is harmonised for 34 countries);
no page reads this file, it is meant for analysis and posts. Nothing here touches
``fleet_initial.csv``; ``build_fleet_yearend.py`` copies the December stock of
Denmark and Austria over.

Schema
------
    country,variant,period,time_interval,source,
    BEV,PHEV,EREV,HEV,MHEV,PETROL,DIESEL,GAS,CNG,LPG,FLEXFUEL,ETHANOL,OTHERS,TOTAL,notes

The fuel columns are the ones of ``fleet_initial.csv`` and mean the same. The key
columns follow ``data/*.csv``: ``period`` is YYYY-MM and names the month the stock
is counted at the END of (KBA's "1 October" is the end of September, as in
``fleet_initial.csv`` where KBA "1 Jan 2026" is year 2025), ``time_interval`` is
``monthly`` or ``quarterly``. Only passenger cars (M1), variant ``Whole``.

Per country
-----------
Germany  FZ 27.2 "Bestand ... nach Bundesländern, Kraftstoffarten", block
         "Deutschland", column Personenkraftwagen. One workbook per quarter
         (fz27_YYYYMM.xlsx, 2021-01 onward on the overview page). Petrol, diesel,
         gas (LPG + CNG, one column), BEV, hybrid incl. plug-in (HEV = hybrid
         minus plug-in, so MHEV sits in HEV like in fleet_initial), PHEV, other.
         The 1 Jan rows equal the FZ 13.2.1 rows of ``fleet_initial.csv``.
Denmark  BIL52 (API, all months from 2011). "Hybrid/petrol" and "Hybrid/diesel"
         are the plug-in hybrids (their sum equals BIL710's "Pluginhybrid" within
         2 cars); full hybrids sit in PETROL/DIESEL as in fleet_initial.csv.
Austria  Provisional monthly workbooks BestandFahrzeuge<Monat><Jahr>VorlaeufigeDaten.ods,
         sheet Pkw_nach_Kraftstoff, available from Dec 2024. The source does not
         split hybrids: HEV = Benzin/Elektro + Diesel/Elektro (PHEV + HEV, as in
         fleet_initial.csv); PHEV stays empty. Provisional figures differ from the
         final annual ones by a few cars.

Finland  PxWeb table 040_kanta_tau_104 (trafi2.stat.fi), passenger cars in traffic,
         mainland, 2008Q1 onward. Plug-in hybrids are the two "/Electricity (plug-in
         hybrid)" fuels; bi-fuel petrol/CNG/LPG/ethanol cars count as PETROL. This is
         the *in traffic* stock. fleet_initial.csv counts every registered car
         (StatFin 11ie): Dec 2025 2,696,432 cars here, 3,792,918 there.
         Compare Finland within this file, not against the annual file.

Every row is checked: the fuel columns must add up to TOTAL, else the run fails
and the file is left alone. Idempotent: an unchanged source gives an unchanged
file. Rows of a country that the source no longer lists are kept.

Usage
-----
    python scripts/fetch_fleet_periodic.py [--only DE,DK,AT] [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

PERIODIC_CSV = ROOT / "fleet" / "fleet_stock_periodic.csv"
COLUMNS = ["country", "variant", "period", "time_interval", "source",
           "BEV", "PHEV", "EREV", "HEV", "MHEV", "PETROL", "DIESEL", "GAS", "CNG", "LPG",
           "FLEXFUEL", "ETHANOL", "OTHERS", "TOTAL", "notes"]
FUELS = COLUMNS[5:18]            # BEV .. OTHERS (what must add up to TOTAL)

KBA_BASE = "https://www.kba.de"
KBA_OVERVIEW = f"{KBA_BASE}/DE/Statistik/Produktkatalog/produkte/Fahrzeuge/fz27_b_uebersicht.html"
DST_API = "https://api.statbank.dk/v1/data"
AT_BASE = "https://www.statistik.at/fileadmin/pages/75/"
AT_PAGE = "https://www.statistik.at/statistiken/tourismus-und-verkehr/fahrzeuge/kfz-bestand"
AT_FIRST = (2024, 12)           # earliest provisional monthly workbook that exists
AT_MONTHS = ["Jaenner", "Februar", "Maerz", "April", "Mai", "Juni", "Juli", "August",
             "September", "Oktober", "November", "Dezember"]


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #
def make_row(country: str, period: str, interval: str, source: str, notes: str, **vals) -> dict:
    row = {c: "" for c in COLUMNS}
    row.update(country=country, variant="Whole", period=period, time_interval=interval,
               source=source, notes=notes)
    for k, v in vals.items():
        row[k] = "" if v is None else int(v)
    got = sum(int(row[f]) for f in FUELS if row[f] != "")
    if row["TOTAL"] == "" or got != int(row["TOTAL"]):
        raise ValueError(f"{country} {period}: fuel columns add up to {got}, TOTAL is {row['TOTAL']!r}")
    return row


def period_before(year: int, month: int) -> str:
    """Stock at the start of YYYY-MM is the stock at the end of the month before."""
    return f"{year - 1}-12" if month == 1 else f"{year}-{month - 1:02d}"


# --------------------------------------------------------------------------- #
# Germany: KBA FZ 27.2, one workbook per quarter
# --------------------------------------------------------------------------- #
KBA_LABELS = {"Benzin": "PETROL", "Diesel": "DIESEL", "Gas insgesamt": "GAS",
              "Elektro (BEV)": "BEV", "Hybrid insgesamt": "_HYBRID",
              "darunter Plug-in": "PHEV", "Sonstige": "OTHERS"}


def _num(v):
    if isinstance(v, (int, float)):
        return int(round(v))
    if isinstance(v, str) and v.strip() == "-":
        return 0
    return None


class LayoutError(RuntimeError):
    """The workbook is laid out differently (KBA changed FZ 27.2 in mid-2021)."""


def parse_fz27_2(workbook) -> dict:
    """FZ 27.2 -> one quarterly row. `workbook` is a path or a file object."""
    import openpyxl
    wb = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    if "FZ 27.2" not in wb.sheetnames:
        raise RuntimeError(f"sheet FZ 27.2 missing, sheets: {wb.sheetnames}")
    rows = [list(r) for r in wb["FZ 27.2"].iter_rows(values_only=True)]
    title = next((str(c) for r in rows[:12] for c in r if isinstance(c, str) and c.startswith("FZ 27.2")), "")
    m = re.search(r"am (\d{1,2})\. (\w+) (\d{4})", title)
    months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
              "September", "Oktober", "November", "Dezember"]
    if not m or m.group(2) not in months:
        raise RuntimeError(f"no stock date in the FZ 27.2 title: {title!r}")
    day, month, year = int(m.group(1)), months.index(m.group(2)) + 1, int(m.group(3))
    if day != 1:
        raise RuntimeError(f"FZ 27.2 stock date is not a 1st: {title!r}")

    head = next((r for r in rows[:15] if "Personenkraftwagen" in r), None)
    if head is None:
        raise LayoutError(f"no Personenkraftwagen column in FZ 27.2 ({title!r}); the 2021-01 and 2021-04 "
                          "workbooks list all vehicle types in one wide table")
    col = head.index("Personenkraftwagen")
    start = next(i for i, r in enumerate(rows)
                 if any(isinstance(c, str) and c.strip() == "Deutschland" for c in r))
    block, i = {}, start
    while i < len(rows):
        lead = []                      # the text cells before the first number ("-" counts as one)
        for c in rows[i]:
            if c is None:
                continue
            if not isinstance(c, str) or c.strip() == "-":
                break
            lead.append(c.strip())
        label = lead[-1] if lead else ""   # "Deutschland | Benzin" -> Benzin
        if label == "Deutschland insgesamt":
            block["TOTAL"] = _num(rows[i][col])
            break
        if label in KBA_LABELS:
            block[KBA_LABELS[label]] = _num(rows[i][col])
        i += 1
    need = {"PETROL", "DIESEL", "GAS", "BEV", "_HYBRID", "PHEV", "OTHERS", "TOTAL"}
    if need - {k for k, v in block.items() if v is not None}:
        raise RuntimeError(f"FZ 27.2 block incomplete: {block}")
    stand = f"1.{month}.{year}"
    return make_row(
        "Germany", period_before(year, month), "quarterly", f"KBA FZ 27.2 (Stand {stand})",
        f"Stand {stand}; HEV incl. MHEV; GAS = LPG + CNG",
        BEV=block["BEV"], PHEV=block["PHEV"], HEV=block["_HYBRID"] - block["PHEV"],
        PETROL=block["PETROL"], DIESEL=block["DIESEL"], GAS=block["GAS"],
        OTHERS=block["OTHERS"], TOTAL=block["TOTAL"])


def kba_links(html: str) -> list[str]:
    hrefs = re.findall(r'href="([^"]*fz27_\d{6}\.xlsx[^"]*)"', html, re.I)
    seen, out = set(), []
    for h in hrefs:
        h = h.replace("&amp;", "&")
        key = re.search(r"fz27_(\d{6})", h).group(1)
        if key not in seen:
            seen.add(key)
            out.append(h if h.startswith("http") else KBA_BASE + h)
    return sorted(out, key=lambda h: re.search(r"fz27_(\d{6})", h).group(1))


def fetch_germany() -> list[dict]:
    from fetch_fleet_germany import _get, _make_session   # same relay/proxy switches as FZ 13
    session = _make_session()
    resp = _get(session, KBA_OVERVIEW)
    resp.raise_for_status()
    links = kba_links(resp.text)
    if not links:
        raise RuntimeError(f"no fz27_YYYYMM.xlsx link on {KBA_OVERVIEW}; the page layout may have changed")
    out = []
    for url in links:
        r = _get(session, url)
        r.raise_for_status()
        try:
            out.append(parse_fz27_2(io.BytesIO(r.content)))
        except LayoutError as e:
            if re.search(r"fz27_(\d{6})", url).group(1) >= "202107":
                raise                  # a recent workbook that does not parse is a real break
            print(f"[DE] skipped {url.rsplit('/', 1)[-1].split('?')[0]}: {e}")
            continue
        print(f"[DE] {out[-1]['period']}  BEV {out[-1]['BEV']:,}  PHEV {out[-1]['PHEV']:,}  total {out[-1]['TOTAL']:,}")
    return out


# --------------------------------------------------------------------------- #
# Denmark: Danmarks Statistik BIL52 (monthly stock by propellant)
# --------------------------------------------------------------------------- #
DST_MAP = {"Petrol": "PETROL", "Diesel": "DIESEL", "Electricity": "BEV",
           "Hybrid/petrol": "PHEV", "Hybrid/diesel": "PHEV"}
DST_OTHER = {"LPG", "N-gas", "Kerosene", "Hydrogen", "Ethanol"}


def parse_bil52(text: str) -> list[dict]:
    """CSV from api.statbank.dk (EJER;DRIV;TID;INDHOLD, English labels)."""
    by: dict[str, dict] = {}
    for rec in csv.DictReader(io.StringIO(text), delimiter=";"):
        if rec["EJER"] != "Total":
            continue
        t = rec["TID"]
        if not re.fullmatch(r"\d{4}M\d{2}", t):
            continue
        d = by.setdefault(t, {"PETROL": 0, "DIESEL": 0, "BEV": 0, "PHEV": 0, "OTHERS": 0, "TOTAL": None})
        fuel = rec["DRIV"]
        n = int(rec["INDHOLD"]) if re.fullmatch(r"-?\d+", rec["INDHOLD"].strip()) else 0   # ".." = none recorded
        if fuel == "Total propellant":
            d["TOTAL"] = n
        elif fuel in DST_MAP:
            d[DST_MAP[fuel]] += n
        elif fuel in DST_OTHER or fuel.startswith("Ethanol") or fuel == "Other propellant":
            d["OTHERS"] += n
        else:
            raise RuntimeError(f"BIL52: unknown propellant {fuel!r}")
    out = []
    for t in sorted(by):
        d = by[t]
        try:
            out.append(make_row(
                "Denmark", f"{t[:4]}-{t[5:]}", "monthly", "Danmarks Statistik BIL52",
                "end of month; HEV folded into PETROL/DIESEL; PHEV = Hybrid/petrol + Hybrid/diesel",
                **d))
        except ValueError as e:
            if t == max(by):
                raise                  # the newest month must be sound
            print(f"[DK] skipped {t}: {e}")
    return out


def fetch_denmark() -> list[dict]:
    import http_retry
    s = http_retry.session()
    body = {"table": "BIL52", "format": "CSV", "lang": "en", "delimiter": "Semicolon",
            "variables": [{"code": "EJER", "values": ["1000"]},
                          {"code": "DRIV", "values": ["*"]},
                          {"code": "Tid", "values": ["*"]}]}
    r = s.post(DST_API, json=body, timeout=120)
    r.raise_for_status()
    rows = parse_bil52(r.content.decode("utf-8-sig"))
    rows.sort(key=lambda r: r["period"])
    print(f"[DK] {len(rows)} months, {rows[0]['period']} .. {rows[-1]['period']}  "
          f"BEV {rows[-1]['BEV']:,}  total {rows[-1]['TOTAL']:,}")
    return rows


# --------------------------------------------------------------------------- #
# Austria: Statistik Austria provisional monthly workbook (.ods)
# --------------------------------------------------------------------------- #
_NS = {"t": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
       "o": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
       "x": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}


def read_ods_sheet(data: bytes, sheet: str) -> list[list]:
    """A sheet of an .ods as a list of rows (dependency-free: content.xml only)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read("content.xml"))
    tag = lambda p, n: "{%s}%s" % (_NS[p], n)
    for tbl in root.iter(tag("t", "table")):
        if tbl.get(tag("t", "name")) != sheet:
            continue
        rows = []
        for tr in tbl.iter(tag("t", "table-row")):
            row = []
            for td in tr:
                if td.tag not in (tag("t", "table-cell"), tag("t", "covered-table-cell")):
                    continue
                rep = min(int(td.get(tag("t", "number-columns-repeated"), "1")), 50)
                if td.get(tag("o", "value-type")) in ("float", "percentage", "currency"):
                    val = float(td.get(tag("o", "value")))
                    val = int(val) if val == int(val) else val
                else:
                    val = " ".join("".join(p.itertext()) for p in td.findall(tag("x", "p"))) or None
                row.extend([val] * rep)
            rows.append(row)
        return rows
    raise RuntimeError(f"sheet {sheet!r} not found in the workbook")


AT_FUEL = {"Benzin inkl. Flex-Fuel": "PETROL", "Diesel": "DIESEL", "Elektro": "BEV",
           "Benzin/Elektro (hybrid)": "HEV", "Diesel/Elektro (hybrid)": "HEV",
           "Erdgas": "OTHERS", "Flüssiggas": "OTHERS", "Benzin/Erdgas (bivalent)": "OTHERS",
           "Benzin/Flüssiggas (bivalent)": "OTHERS", "Wasserstoff (Brennstoffzelle)": "OTHERS"}


def parse_at_workbook(data: bytes) -> dict:
    try:
        rows = read_ods_sheet(data, "Pkw_nach_Kraftstoff")
    except RuntimeError:
        rows = read_ods_sheet(data, "Pkw")      # the Dec 2024 workbook still used this name
    title = str(rows[0][0])
    m = re.search(r"am (\d{2})\.(\d{2})\.(\d{4})", title)
    if not m:
        raise RuntimeError(f"no stock date in {title!r}")
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    vals = {"PETROL": 0, "DIESEL": 0, "BEV": 0, "HEV": 0, "OTHERS": 0}
    total = None
    for r in rows[2:]:
        label = (r[0] or "").strip() if r else ""
        if not label or r[1] is None or not isinstance(r[1], (int, float)):
            continue
        if label == "Pkw insgesamt":
            total = int(r[1])
            break                   # the brand table follows in the oldest workbooks
        elif label in AT_FUEL:
            vals[AT_FUEL[label]] += int(r[1])
        elif not label.startswith("darunter"):
            raise RuntimeError(f"Austria: unknown fuel row {label!r}")
    return make_row(
        "Austria", f"{year}-{month:02d}", "monthly",
        f"Statistik Austria Kfz-Bestand (vorläufig, {day:02d}.{month:02d}.{year})",
        "provisional; HYBRID = combined PHEV+HEV (source did not split); OTHERS = gas + hydrogen",
        TOTAL=total, **vals)


def at_urls(page_html: str = "") -> list[tuple[str, str]]:
    """(label, url): every month from AT_FIRST to the current one, plus whatever the page links."""
    from datetime import date
    today = date.today()
    seen: dict[str, str] = {}
    y, m = AT_FIRST
    while (y, m) <= (today.year, today.month):
        name = f"BestandFahrzeuge{AT_MONTHS[m - 1]}{y}VorlaeufigeDaten.ods"
        seen[name] = AT_BASE + name
        m += 1
        if m == 13:
            y, m = y + 1, 1
    for name in re.findall(r"/(BestandFahrzeuge\w+?\d{4}VorlaeufigeDaten\.ods)", page_html):
        seen.setdefault(name, AT_BASE + name)
    return list(seen.items())          # chronological, then anything extra the page links


def fetch_austria() -> list[dict]:
    import http_retry
    s = http_retry.session({"User-Agent": "Mozilla/5.0 (LeRaffl-Gallery fleet fetch)"})
    page = s.get(AT_PAGE, timeout=60)
    html = page.text if page.ok else ""
    out, missing = [], []
    for name, url in at_urls(html):
        r = s.get(url, timeout=60)
        if r.status_code == 404:
            missing.append(name)          # next month not out yet, or never published
            continue
        r.raise_for_status()
        out.append(parse_at_workbook(r.content))
    if not out:
        raise RuntimeError("Austria: no monthly workbook could be read")
    out.sort(key=lambda r: r["period"])
    print(f"[AT] {len(out)} months, {out[0]['period']} .. {out[-1]['period']}  "
          f"BEV {out[-1]['BEV']:,}  total {out[-1]['TOTAL']:,}  ({len(missing)} not published)")
    return out


# --------------------------------------------------------------------------- #
# Finland: Traficom via PxWeb (trafi2.stat.fi), vehicles in traffic per quarter
# --------------------------------------------------------------------------- #
FI_API = ("https://trafi2.stat.fi/PXWeb/api/v1/en/TraFi/Liikennekaytossa_olevat_ajoneuvot/"
          "040_kanta_tau_104.px")
FI_FUEL = {"04": "BEV", "39": "PHEV", "44": "PHEV",
           "01": "PETROL", "38": "PETROL", "40": "PETROL", "42": "PETROL", "33": "PETROL", "34": "PETROL",
           "02": "DIESEL", "43": "DIESEL", "67": "DIESEL", "10": "DIESEL",
           "03": "OTHERS", "05": "OTHERS", "06": "OTHERS", "11": "OTHERS", "13": "OTHERS",
           "31": "OTHERS", "37": "OTHERS", "56": "OTHERS", "65": "OTHERS", "Y": "OTHERS"}


def parse_fi_quarterly(doc: dict) -> list[dict]:
    """json-stat2 of table 040 (one region, passenger cars, all fuels, all quarters)."""
    ids, size = doc["id"], doc["size"]
    cats = {k: list(doc["dimension"][k]["category"]["index"]) for k in ids}
    for k, n in zip(ids, size):
        if len(cats[k]) != n:
            raise RuntimeError(f"Finland: dimension {k} size mismatch")
    fuel_ax, q_ax = ids.index("Käyttövoima"), ids.index("Vuosineljännes")
    if q_ax != len(ids) - 1 or fuel_ax != len(ids) - 2:
        raise RuntimeError(f"Finland: unexpected dimension order {ids}")
    nq, values = len(cats["Vuosineljännes"]), doc["value"]
    out = []
    for qi, q in enumerate(cats["Vuosineljännes"]):
        m = re.fullmatch(r"(\d{4})Q([1-4])", q)
        if not m:
            raise RuntimeError(f"Finland: unexpected quarter {q!r}")
        acc = {"BEV": 0, "PHEV": 0, "PETROL": 0, "DIESEL": 0, "OTHERS": 0}
        total = None
        for fi, code in enumerate(cats["Käyttövoima"]):
            v = values[fi * nq + qi]
            v = 0 if v is None else int(v)
            if code == "YH":
                total = v
            elif code in FI_FUEL:
                acc[FI_FUEL[code]] += v
            else:
                raise RuntimeError(f"Finland: unknown driving-power code {code!r}")
        if not total:
            continue                   # quarter not published
        out.append(make_row(
            "Finland", f"{m.group(1)}-{int(m.group(2)) * 3:02d}", "quarterly", "Traficom 040_kanta_tau_104",
            "in traffic (liikennekäytössä), end of quarter; HEV folded into PETROL/DIESEL; "
            "without the registered cars off the road that fleet_initial.csv counts (StatFin 11ie)",
            TOTAL=total, **acc))
    return out


def fetch_finland() -> list[dict]:
    import http_retry
    s = http_retry.session()
    body = {"query": [
        {"code": "Maakunta", "selection": {"filter": "item", "values": ["MA1"]}},
        {"code": "Ajoneuvoluokka", "selection": {"filter": "item", "values": ["01"]}},
        {"code": "Käyttövoima", "selection": {"filter": "all", "values": ["*"]}},
        {"code": "Vuosineljännes", "selection": {"filter": "all", "values": ["*"]}}],
        "response": {"format": "json-stat2"}}
    r = s.post(FI_API, json=body, timeout=120)
    r.raise_for_status()
    rows = parse_fi_quarterly(r.json())
    if not rows:
        raise RuntimeError("Finland: no quarter parsed")
    print(f"[FI] {len(rows)} quarters, {rows[0]['period']} .. {rows[-1]['period']}  "
          f"BEV {rows[-1]['BEV']:,}  total {rows[-1]['TOTAL']:,}")
    return rows


# --------------------------------------------------------------------------- #
# Merge into the CSV
# --------------------------------------------------------------------------- #
def read_rows(path: Path = PERIODIC_CSV) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        if rdr.fieldnames != COLUMNS:
            raise RuntimeError(f"{path.name}: header differs from the schema\n  {rdr.fieldnames}\n  {COLUMNS}")
        return list(rdr)


def upsert(new: list[dict], path: Path = PERIODIC_CSV) -> tuple[int, int, int]:
    """Merge on (country, variant, period); new wins. Returns (added, changed, kept)."""
    old = {(r["country"], r["variant"], r["period"]): r for r in read_rows(path)}
    added = changed = 0
    for r in new:
        k = (r["country"], r["variant"], r["period"])
        if k not in old:
            added += 1
        elif {c: str(old[k][c]) for c in COLUMNS} != {c: str(r[c]) for c in COLUMNS}:
            changed += 1
        old[k] = {c: str(r[c]) for c in COLUMNS}
    kept = len(old) - added - changed
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for k in sorted(old):
        w.writerow([old[k][c] for c in COLUMNS])
    text = buf.getvalue()
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return added, changed, kept


FETCHERS = {"DE": fetch_germany, "DK": fetch_denmark, "AT": fetch_austria, "FI": fetch_finland}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="DE,DK,AT,FI", help="comma list of DE, DK, AT, FI")
    ap.add_argument("--dry-run", action="store_true", help="fetch and parse, do not write")
    args = ap.parse_args()
    failed = []
    for code in [c.strip().upper() for c in args.only.split(",") if c.strip()]:
        try:
            rows = FETCHERS[code]()
        except Exception as e:           # one source down must not block the others
            print(f"[{code}] FAILED: {e}", file=sys.stderr)
            failed.append(code)
            continue
        if args.dry_run:
            continue
        a, c, k = upsert(rows)
        print(f"[{code}] {PERIODIC_CSV.name}: {a} added, {c} changed, {k} other rows kept")
    if failed:
        print(f"::error::fleet stock fetch failed for {', '.join(failed)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
