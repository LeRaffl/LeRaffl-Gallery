#!/usr/bin/env python3
"""Regression tests for scripts/fetch_ukraine.py (no network).

Run:  python scripts/test_fetch_ukraine.py

The fetcher's failure modes are silent: a renamed column, a new operation
code or a new fuel string would quietly move cars between variants or
columns. These cases pin the scope (operation codes × vehicle kind × gross
weight), the fuel mapping, the published header layouts (2013–2025, the 2026
merged op column, and the file since 2026-10 whose header does not fit its
rows), the month-completeness rule and the line-level upsert. All strings are real values from the MIA register.
"""
import csv
import io
import sys
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_ukraine as fu  # noqa: E402

M1, N = "ЛЕГКОВИЙ", "ВАНТАЖНИЙ"

HDR_2025 = ["PERSON", "REG_ADDR_KOATUU", "OPER_CODE", "OPER_NAME", "D_REG", "DEP_CODE",
            "DEP", "BRAND", "MODEL", "VIN", "MAKE_YEAR", "COLOR", "KIND", "BODY",
            "PURPOSE", "FUEL", "CAPACITY", "OWN_WEIGHT", "TOTAL_WEIGHT", "N_REG_NEW"]
HDR_2026 = ["PERSON", "CD.OPER_CODE||'-'||CD.OPERAS", "D_REG", "DEP", "BRAND", "MODEL",
            "VIN", "MAKE_YEAR", "COLOR", "KIND", "PURPOSE", "BODY", "FUEL", "CAPACITY",
            "POWER_KWT", "OWN_WEIGHT", "TOTAL_WEIGHT"]


def rec_2025(op, name, d, brand, model, kind, fuel, person="P", tw="2000"):
    r = dict.fromkeys(HDR_2025, "")
    r.update(PERSON=person, OPER_CODE=str(op), OPER_NAME=name, D_REG=d, BRAND=brand,
             MODEL=model, KIND=kind, FUEL=fuel, TOTAL_WEIGHT=tw)
    return [r[h] for h in HDR_2025]


def rec_2026(op, name, d, brand, model, kind, fuel, person="P", tw="2000"):
    r = dict.fromkeys(HDR_2026, "")
    r.update({"PERSON": person, "CD.OPER_CODE||'-'||CD.OPERAS": f"{op} - {name}",
              "D_REG": d, "BRAND": brand, "MODEL": model, "KIND": kind, "FUEL": fuel,
              "TOTAL_WEIGHT": tw})
    return [r[h] for h in HDR_2026]


N105 = "ПЕРВИННА РЕЄСТРАЦІЯ НОВОГО ТЗ ПРИДБАНОГО В ТОРГОВЕЛЬНІЙ ОРГАНІЗАЦІЇ, ЯКИЙ ВВЕЗЕНО З-ЗА КОРДОНУ"
N100 = "ПЕРВИННА РЕЄСТРАЦIЯ Б/В ТЗ ПРИДБАНОГО В ТОРГОВЕЛЬНІЙ ОРГАНІЗАЦІЇ, ЯКИЙ ВВЕЗЕНО З-ЗА КОРДОНУ"
N315 = "ПЕРЕРЕЄСТРАЦІЯ ТЗ НА НОВ. ВЛАСН. ПО ДОГОВОРУ УКЛАДЕНОМУ В ТСЦ"
N69 = "РЕЄСТРАЦІЯ НОВИХ ТЗ ПО АКТУ ПРИЙОМУ-ПЕРЕДАЧІ (ДОД. 6)"


def test_fuel_map():
    cases = {
        "ЕЛЕКТРО": "BEV",
        "ЕЛЕКТРО АБО БЕНЗИН": "HEV",
        "ЕЛЕКТРО АБО ДИЗЕЛЬНЕ ПАЛИВО": "HEV",
        "БЕНЗИН, ГАЗ АБО ЕЛЕКТРО": "HEV",
        "ГАЗ ТА ЕЛЕКТРО": "HEV",
        "БЕНЗИН": "PETROL",
        " дизельне  паливо ": "DIESEL",          # whitespace / case tolerant
        "БЕНЗИН АБО ГАЗ": "OTHERS",
        "ГАЗ": "OTHERS",
        "": "OTHERS",
        "НЕ ВИЗНАЧЕНО": "OTHERS",
    }
    for fuel, want in cases.items():
        assert fu.fuel_class(fuel) == want, (fuel, fu.fuel_class(fuel), want)
    assert fu.fuel_class("ВОДЕНЬ АБО ЩОСЬ НОВЕ") is None     # unknown → reported


def test_scope():
    assert fu.variants_for(105, M1, "le3500", "P") == ["Whole", "Private"]
    assert fu.variants_for(99, M1, "le3500", "J") == ["Whole", "Industry"]
    assert fu.variants_for(72, M1, "?", "") == ["Whole"]            # blank PERSON
    assert fu.variants_for(100, M1, "le3500", "P") == ["Used"]
    assert fu.variants_for(70, M1, "le3500", "J") == ["Used"]
    assert fu.variants_for(172, M1, "le3500", "P") == ["Used"]
    assert fu.variants_for(315, M1, "le3500", "P") == []            # change of owner
    assert fu.variants_for(69, M1, "le3500", "P") == []             # acceptance act
    assert fu.variants_for(105, N, "le3500", "J") == ["Vans"]       # N1
    assert fu.variants_for(105, N, "gt3500", "J") == []             # N2/N3
    assert fu.variants_for(105, N, "?", "J") == []                  # no weight → not N1
    assert fu.variants_for(100, N, "le3500", "J") == []             # used van
    assert fu.variants_for(105, "АВТОБУС", "le3500", "J") == []
    assert fu.weight_bucket("3500") == "le3500"
    assert fu.weight_bucket("3501") == "gt3500"
    assert fu.weight_bucket("") == "?" and fu.weight_bucket("0") == "?"


def test_parsers():
    assert fu.parse_op("105") == (105, "")
    assert fu.parse_op("100 - ПЕРВИННА РЕЄСТРАЦIЯ Б/В ТЗ") == (100, "ПЕРВИННА РЕЄСТРАЦIЯ Б/В ТЗ")
    assert fu.parse_op("х") == (None, "")
    assert fu.parse_period("22.08.25") == "2025-08"
    assert fu.parse_period("01.01.2019") == "2019-01"
    assert fu.parse_period("2020-03-15") == "2020-03"
    assert fu.parse_day("31.08.26") == date(2026, 8, 31)
    assert fu.parse_day("junk") is None


def test_complete_through():
    # the file name's date is the cut day, NOT included
    assert fu.cutoff_from_name("reestrtz31.08.2026.csv") == date(2026, 8, 31)
    assert fu.cutoff_from_name("tz_opendata_z01012019_po01012020.ßsv") is None
    assert fu.last_included_day(date(2026, 8, 30), date(2026, 8, 31)) == date(2026, 8, 30)
    assert fu.complete_through(date(2026, 8, 30), date(2026, 8, 31)) == "2026-08"
    assert fu.complete_through(date(2026, 9, 30), date(2026, 10, 1)) == "2026-09"
    assert fu.complete_through(date(2026, 8, 19), date(2026, 8, 20)) == "2026-07"
    # without a name date: newest record within 3 days of the month end
    assert fu.complete_through(date(2025, 12, 30)) == "2025-12"
    assert fu.complete_through(date(2026, 8, 28)) == "2026-08"
    assert fu.complete_through(date(2026, 8, 27)) == "2026-07"
    assert fu.complete_through(date(2026, 1, 15)) == "2025-12"
    assert fu.complete_through(None) is None
    assert fu.month_end("2024-02") == date(2024, 2, 29)
    assert fu.month_end("2025-12") == date(2025, 12, 31)


def test_gap_note_marks_a_short_month_and_clears():
    agg = fu.Aggregator()
    agg.max_day["2025-12"] = date(2025, 12, 30)
    agg.max_day["2025-11"] = date(2025, 11, 30)
    assert "2025-12-30" in fu.gap_note("2025-12", agg)
    assert fu.gap_note("2025-11", agg) == ""
    agg.max_day["2025-12"] = date(2025, 12, 31)              # next upload
    assert fu.gap_note("2025-12", agg) == ""
    c = {"BEV": 1, "HEV": 0, "PETROL": 0, "DIESEL": 0, "OTHERS": 0, "TOTAL": 1}
    assert fu.render_line("2025-12", "Whole", c, "x, y").endswith(',"x, y"')


def test_both_header_layouts_and_scope_end_to_end():
    rows25 = [HDR_2025,
              rec_2025(105, N105, "03.08.25", "BYD", "SONG PLUS", M1, "ЕЛЕКТРО", "P"),
              rec_2025(105, N105, "04.08.25", "TOYOTA", "RAV-4 HYBRID", M1, "ЕЛЕКТРО АБО БЕНЗИН", "J"),
              rec_2025(100, N100, "04.08.25", "TESLA", "MODEL 3", M1, "ЕЛЕКТРО", "P"),
              rec_2025(315, N315, "05.08.25", "SKODA", "OCTAVIA", M1, "БЕНЗИН", "P"),
              rec_2025(105, N105, "06.08.25", "RENAULT", "MASTER", N, "ДИЗЕЛЬНЕ ПАЛИВО", "J", "3500"),
              rec_2025(105, N105, "06.08.25", "MAN", "TGX", N, "ДИЗЕЛЬНЕ ПАЛИВО", "J", "40000"),
              rec_2025(69, N69, "07.08.25", "SKODA", "KODIAQ", M1, "БЕНЗИН", "J"),
              rec_2025(105, N105, "31.07.18", "LADA", "VESTA", M1, "БЕНЗИН", "P")]   # before 2018-09
    rows26 = [HDR_2026,
              rec_2026(105, N105, "31.08.26", "ZEEKR", "7X", M1, "ЕЛЕКТРО", "P"),
              rec_2026(99, "ПЕРВИННА РЕЄСТРАЦІЯ НОВОГО ТЗ … ВИГОТОВЛЕНО В УКРАЇНІ",
                       "12.08.26", "SKODA", "KODIAQ", M1, "БЕНЗИН", "J")]
    agg = fu.Aggregator()
    n, newest, bad = fu.add_rows(iter(rows25), agg)
    assert (n, bad) == (8, 0) and newest == date(2025, 8, 7)
    assert agg.max_day["2025-08"] == date(2025, 8, 7)
    n, newest, bad = fu.add_rows(iter(rows26), agg)
    assert (n, bad, newest) == (2, 0, date(2026, 8, 31))
    a = agg.counts["2025-08"]
    assert a["Whole"] == {"BEV": 1, "HEV": 1, "PETROL": 0, "DIESEL": 0, "OTHERS": 0, "TOTAL": 2}
    assert a["Private"]["TOTAL"] == 1 and a["Industry"]["TOTAL"] == 1
    assert a["Used"]["BEV"] == 1 and a["Used"]["TOTAL"] == 1
    assert a["Vans"] == {"BEV": 0, "HEV": 0, "PETROL": 0, "DIESEL": 1, "OTHERS": 0, "TOTAL": 1}
    assert "2018-07" not in agg.counts                               # before the code set
    b = agg.counts["2026-08"]
    assert b["Whole"]["TOTAL"] == 2 and b["Industry"]["PETROL"] == 1
    # op 69 ("new vehicles by acceptance act") is not counted but reported
    assert any(k[1] == 69 for k in agg.unmapped_ops), agg.unmapped_ops
    assert fu.check_consistency(agg, ["2025-08", "2026-08"]) == []
    assert agg.units["Whole"][("2025-08", "BEV", "BYD", "SONG PLUS")] == 1
    assert agg.units["Used"] == {("2025-08", "BEV", "TESLA", "MODEL 3"): 1}


# The file of 2026-12-03 as published: 18 names, 17 fields, and the names of
# the vehicle kind and its purpose swapped.
HDR_NEW = ["koatuu", "person", "operCodeOperas", "dReg", "dep", "brand", "model", "vin",
           "makeYear", "color", "kind", "purpose", "body", "fuel", "capacity", "powerKwt",
           "ownWeight", "totalWeight"]


def rec_new(op, name, d, brand, model, kind, fuel, person="P", tw="2000", purpose="ЗАГАЛЬНИЙ"):
    return [person, f"{op} - {name}", d, "ТСЦ 0542 - ТСЦ 0542", brand, model, "VIN", "2026", "БІЛИЙ",
            purpose, kind, "УНІВЕРСАЛ", fuel, "", "160", "1800", tw]


def test_header_that_does_not_fit_its_rows():
    data = [rec_new(105, N105, "2026-11-30", "ZEEKR", "7X", M1, "ЕЛЕКТРО"),
            rec_new(105, N105, "2026-11-03", "RENAULT", "MASTER", N, "ДИЗЕЛЬНЕ ПАЛИВО", "J", "3500",
                    "СПЕЦІАЛІЗОВАНИЙ"),
            rec_new(100, N100, "2026-11-04", "KIA", "NIRO", M1,
                    "ЕЛЕКТРО, БЕНЗИН ТА (ЗНГ) ЗРІДЖЕНИЙ НАФТОВИЙ ГАЗ")]
    want = {"Whole": 1, "Private": 1, "Vans": 1, "Used": 1}
    fixed = list(HDR_NEW)                       # the same file once somebody corrects its header
    fixed[10], fixed[11] = "purpose", "kind"
    for rows in ([HDR_NEW] + data, [fixed[1:]] + data, [fixed] + [["05420"] + r for r in data]):
        agg = fu.Aggregator()
        n, newest, bad = fu.add_rows(iter(rows), agg)
        assert (n, bad, newest) == (3, 0, date(2026, 11, 30))
        got = {v: c["TOTAL"] for v, c in agg.counts["2026-11"].items()}
        assert got == want, got
        assert agg.counts["2026-11"]["Used"]["HEV"] == 1 and not agg.unknown_fuel


def test_columns_that_hold_something_else_are_fatal():
    good = rec_new(105, N105, "2026-11-30", "ZEEKR", "7X", M1, "ЕЛЕКТРО")
    names = [HDR_NEW[1:][i] for i in range(17)]
    names[9], names[10] = "purpose", "kind"
    for rows in ([HDR_NEW, good[1:]],                                     # two fields short
                 [names, good[:12] + ["1998", "ЕЛЕКТРО"] + good[14:]]):    # fuel and capacity swapped
        try:
            fu.add_rows(iter(rows), fu.Aggregator())
        except SystemExit as e:
            assert "schema drift" in str(e)
        else:
            raise AssertionError("counted a file whose columns do not fit")


def test_plain_csv_is_read_like_a_zip():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "register"
        with open(path, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows([HDR_NEW, rec_new(105, N105, "2026-11-30", "ZEEKR", "7X", M1, "ЕЛЕКТРО")])
        agg = fu.Aggregator()
        assert fu.ingest_file(path, "https://x/registeredvehicles.csv", agg) == (1, date(2026, 11, 30), None)
    assert fu.complete_through(date(2026, 11, 30)) == "2026-11"


CURRENT = {"metadata_modified": "2026-12-15T15:49:46.662598",
           "resources": [{"name": "registeredVehicles", "url": "https://x/registeredvehicles.csv",
                          "description": "Дані щодо транспортних засобів за 2026 рік",
                          "last_modified": "2026-12-03T13:33:23.000000"}]}


def test_the_current_file_wins_over_the_archive():
    pkg = fu.fetch_portal(_Session(_Resp(200, PKG), _Resp(200, CURRENT)))
    assert fu.years_from_package(pkg) == {2025: "https://x/reestrtz2025.zip",
                                          2026: "https://x/registeredvehicles.csv"}
    assert fu.file_predates_month_end(pkg, "2026-11") is None
    assert fu.file_predates_month_end(pkg, "2026-12") is not None
    assert fu.warn_if_stale(pkg, now=datetime(2026, 12, 27)) is False
    # no year in the description: the year of the month before the upload
    for stamp, year in (("2027-01-04T10:00:00", 2026), ("2027-02-03T10:00:00", 2027)):
        assert fu.year_of_resource({"name": "registeredVehicles", "url": "u/registeredvehicles.csv",
                                    "last_modified": stamp}) == year


def test_a_past_year_that_stops_early_changes_nothing():
    """2027-02: the current file holds 2027, the portal's 2026 is the archive's
    zip to August. The new month is written, 2026 and the brand tables stay."""
    pkg = {"resources": PKG["resources"] + [
        {"name": "registeredVehicles", "url": "u/registeredvehicles.csv",
         "description": "за 2027 рік", "last_modified": "2027-02-03T10:00:00"}]}

    def ingest(session, url, agg):
        year, last = (2026, date(2026, 8, 30)) if "2026" in url else (2027, date(2027, 1, 31))
        agg.add(f"{last:%Y-%m}", 105, N105, M1, "le3500", "ЕЛЕКТРО", "P", "ZEEKR", "7X", 7)
        agg.max_day[f"{last:%Y-%m}"] = last
        return 1, last, None
    wrote, tops = {}, []
    names = ("make_session", "fetch_portal", "ingest_year", "upsert_lines", "looks_incomplete")
    saved, argv, guarded = [getattr(fu, n) for n in names], sys.argv, fu.market_top.guarded
    fu.make_session, fu.fetch_portal, fu.ingest_year = (lambda: object()), (lambda s: pkg), ingest
    fu.upsert_lines = lambda path, updates, force: wrote.update({k[0]: 1 for k in updates}) or {"added": 0, "updated": 0}
    fu.looks_incomplete, fu.market_top.guarded = (lambda *a: False), (lambda *a: tops.append(a))
    sys.argv = ["fetch_ukraine.py", "--period", "2027-01", "--github-output", "", "--step-summary", ""]
    try:
        assert fu.main() == 0
    finally:
        for n, f in zip(names, saved):
            setattr(fu, n, f)
        sys.argv, fu.market_top.guarded = argv, guarded
    assert wrote == {"2027-01": 1} and tops == [], (wrote, tops)


def test_schema_drift_is_fatal():
    for hdr in (["PERSON", "D_REG", "KIND"],                               # no op column
                [h for h in HDR_2025 if h != "FUEL"]):                     # no fuel column
        try:
            fu.resolve_columns(hdr)
        except SystemExit:
            continue
        raise AssertionError(f"accepted {hdr}")


def test_zip_member_encodings():
    for enc in ("utf-8", "cp1251"):
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(HDR_2025)
        w.writerow(rec_2025(105, N105, "03.08.25", "BYD", "SEAL", M1, "ЕЛЕКТРО"))
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w") as z:
            z.writestr("reestrtz31.08.2025.csv", buf.getvalue().encode(enc))
        z = zipfile.ZipFile(io.BytesIO(zb.getvalue()))
        rows = list(fu.iter_member(z, "reestrtz31.08.2025.csv"))
        assert rows[1][fu.resolve_columns(rows[0])["FUEL"]] == "ЕЛЕКТРО", enc


def test_consistency_catches_a_lost_person_split():
    agg = fu.Aggregator()
    agg.add("2026-01", 105, "", M1, "le3500", "БЕНЗИН", "P", "X", "Y")
    agg.counts["2026-01"]["Private"]["TOTAL"] -= 1
    assert fu.check_consistency(agg, ["2026-01"])


def test_upsert_is_line_level():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "Ukraine.csv"
        c = {"BEV": 5, "HEV": 3, "PETROL": 10, "DIESEL": 2, "OTHERS": 0, "TOTAL": 20}
        l1 = fu.render_line("2026-07", "Whole", c)
        assert l1 == "2026-07,monthly,Whole,MIA HSC (data.gov.ua),5.0,3.0,10.0,2.0,0.0,20.0,"
        assert fu.upsert_lines(p, {("2026-07", "Whole"): l1}, False)["added"] == 1
        before = p.read_text(encoding="utf-8")
        s = fu.upsert_lines(p, {("2026-07", "Whole"): l1}, False)
        assert s["unchanged"] == 1 and p.read_text(encoding="utf-8") == before
        foreign = l1.replace("MIA HSC (data.gov.ua)", "manual")
        p.write_text(before.replace(l1, foreign), encoding="utf-8")
        assert fu.upsert_lines(p, {("2026-07", "Whole"): l1}, False)["skipped"] == 1
        assert fu.upsert_lines(p, {("2026-07", "Whole"): l1}, True)["updated"] == 1


def test_market_top_uses_csv_classes():
    agg = fu.Aggregator()
    for m in ("2025-09", "2026-08"):
        agg.add(m, 105, "", M1, "le3500", "ЕЛЕКТРО", "P", "BYD", "BYD SONG PLUS")
        agg.add(m, 105, "", M1, "le3500", "ЕЛЕКТРО АБО БЕНЗИН", "P", "TOYOTA", "CAMRY")
        agg.add(m, 105, "", M1, "le3500", "БЕНЗИН", "P", "SKODA", "OCTAVIA")
    agg.add("2025-08", 105, "", M1, "le3500", "ЕЛЕКТРО", "P", "TESLA", "MODEL Y")  # outside
    top = fu.build_top(agg, "2026-08")
    assert top["total_registrations"] == 6
    assert top["classes"]["BEV"]["models"][0] == {"brand": "BYD", "model": "SONG PLUS",
                                                  "units": 2, "share_of_class": 1.0}
    assert top["classes"]["HEV"]["units"] == 2
    assert top["classes"]["PETROL"]["models"][0]["model"] == "OCTAVIA"   # petrol as in the CSV


def test_market_top_used_has_its_own_table():
    agg = fu.Aggregator()
    agg.add("2026-08", 105, "", M1, "le3500", "ЕЛЕКТРО", "P", "BYD", "SEAL")
    agg.add("2026-08", 100, "", M1, "le3500", "ЕЛЕКТРО", "P", "NISSAN", "NISSAN LEAF")
    agg.add("2026-08", 100, "", M1, "le3500", "ЕЛЕКТРО АБО БЕНЗИН", "P", "TOYOTA", "PRIUS")
    agg.add("2026-08", 100, "", M1, "le3500", "БЕНЗИН", "P", "AUDI", "A4")
    top = fu.build_top(agg, "2026-08", "Used")
    assert top["variant"] == "Used" and top["total_registrations"] == 3
    assert top["classes"]["BEV"]["models"] == [{"brand": "NISSAN", "model": "LEAF",
                                                "units": 1, "share_of_class": 1.0}]
    assert top["classes"]["HEV"]["units"] == 1                     # the combined Hybrid
    assert fu.build_top(agg, "2026-08")["classes"]["BEV"]["brands"][0]["brand"] == "BYD"


class _Resp:
    def __init__(self, code, result=None):
        self.status_code, self._result = code, result

    def raise_for_status(self):
        if self.status_code >= 400:
            raise fu.requests.HTTPError(f"{self.status_code} Error")

    def json(self):
        return {"result": self._result}


class _Session:
    """Plays a script of responses/exceptions for package_show."""
    def __init__(self, *script):
        self.script, self.calls = list(script), 0

    def get(self, url, timeout=None):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


PKG = {"metadata_modified": "2026-09-01T11:06:18.663799",
       "resources": [
           {"name": "reestrTZ2025", "url": "https://x/reestrtz2025.zip",
            "last_modified": "2026-05-08T08:49:11.714256"},
           {"name": "reestrTZ2026", "url": "https://x/reestrtz2026.zip",
            "last_modified": "2026-09-01T11:02:10.508375"}]}


def _fetch(session, **kw):
    pauses = []
    kw.setdefault("backoff", 20.0)
    return fu.fetch_package(session, sleep=pauses.append, **kw), pauses


def test_package_retries_403_and_5xx_then_succeeds():
    s = _Session(_Resp(403), _Resp(503), _Resp(200, PKG))
    got, pauses = _fetch(s)
    assert got is PKG and s.calls == 3 and pauses == [20.0, 40.0]


def test_package_retries_connection_errors():
    s = _Session(fu.requests.ConnectionError("reset"), fu.requests.Timeout("slow"),
                 _Resp(200, PKG))
    got, pauses = _fetch(s)
    assert got is PKG and s.calls == 3 and len(pauses) == 2


def test_package_gives_up_loudly_after_three_attempts():
    s = _Session(_Resp(403), _Resp(403), _Resp(403))
    try:
        _fetch(s)
    except SystemExit as e:
        assert "failed 3 times" in str(e) and "HTTP 403" in str(e)
    else:
        raise AssertionError("expected SystemExit")
    assert s.calls == 3


def test_package_does_not_retry_a_plain_404():
    s = _Session(_Resp(404))
    try:
        _fetch(s)
    except fu.requests.HTTPError:
        pass
    else:
        raise AssertionError("a 404 is an answer, not a blip")
    assert s.calls == 1


def test_list_year_urls_uses_the_retrying_fetch():
    s = _Session(_Resp(429), _Resp(200, PKG), _Resp(200, {"resources": []}))
    fu.PACKAGE_BACKOFF, old = 0.0, fu.PACKAGE_BACKOFF
    try:
        years = fu.list_year_urls(s)
    finally:
        fu.PACKAGE_BACKOFF = old
    assert years == {2025: "https://x/reestrtz2025.zip", 2026: "https://x/reestrtz2026.zip"}


def test_staleness_warning_after_45_days():
    assert fu.warn_if_stale(PKG, now=datetime(2026, 11, 28)) is True      # 88 days
    assert fu.warn_if_stale(PKG, now=datetime(2026, 10, 17)) is False     # 45 days
    assert fu.warn_if_stale(PKG, now=datetime(2026, 10, 18)) is True      # 46 days
    assert fu.warn_if_stale({"resources": []}) is False                   # no stamp, no claim
    # a refreshed resource keeps an old metadata stamp from alarming
    fresh = {"metadata_modified": "2026-01-01T00:00:00",
             "resources": [{"name": "reestrTZ2026", "url": "u/reestrtz2026.zip",
                            "last_modified": "2026-11-20T00:00:00"}]}
    assert fu.warn_if_stale(fresh, now=datetime(2026, 11, 28)) is False


def test_download_skipped_when_file_predates_the_month_end():
    # the portal file was uploaded 2026-09-01: it can hold August, not September
    assert fu.file_predates_month_end(PKG, "2026-08") is None
    assert fu.file_predates_month_end(PKG, "2026-09") == datetime(2026, 9, 1, 11, 2, 10)
    assert fu.file_predates_month_end(PKG, "2026-12") is not None
    # December target: the year file of that year, month end rolls into January
    dec = {"resources": [{"name": "reestrTZ2026", "url": "u/reestrtz2026.zip",
                          "last_modified": "2027-01-01T09:00:00"}]}
    assert fu.file_predates_month_end(dec, "2026-12") is None
    # unknown year / missing stamp → never skip on a guess
    assert fu.file_predates_month_end(PKG, "2027-01") is None
    assert fu.file_predates_month_end({"resources": [{"name": "reestrTZ2026",
                                                      "url": "u/reestrtz2026.zip"}]},
                                      "2026-09") is None


def test_main_skips_the_download_while_the_portal_file_is_old():
    """End to end with the real CSVs: target 2026-09, portal file from 2026-09-01
    → warns, makes no download and writes nothing."""
    calls = []
    saved = (fu.make_session, fu.fetch_portal, fu.ingest_year, sys.argv)
    fu.make_session = lambda: object()
    fu.fetch_portal = lambda session: PKG
    fu.ingest_year = lambda *a: calls.append(a)
    sys.argv = ["fetch_ukraine.py", "--period", "2026-09", "--github-output", ""]
    try:
        assert fu.main() == 0
    finally:
        fu.make_session, fu.fetch_portal, fu.ingest_year, sys.argv = saved
    assert calls == []


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} tests passed")
