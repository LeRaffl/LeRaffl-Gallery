#!/usr/bin/env python3
"""Offline HTTP-contract regressions; never contact SIMI or write real data."""
import copy
import html
import json
import os
from pathlib import Path
import tempfile
import unittest
from datetime import date
from unittest.mock import Mock, patch

import requests

import fetch_ireland as fi
import market_top

fi.THROTTLE = 0

FIXTURE = json.loads((Path(__file__).parent / "fixtures/ireland/maintenance.json").read_text())


def response(status=200, payload=None, text=None, kind="application/json", **headers):
    r = requests.Response()
    r.status_code = status
    r.url = fi.BASE + "/"
    r.headers.update({"Content-Type": kind, **headers})
    r._content = (json.dumps(payload) if text is None else text).encode()
    r.encoding = "utf-8"
    return r


def bootstrap(component="Public/Passenger", version="fixture-version"):
    page = {"component": component, "version": version, "props": {}}
    return response(text='<div data-page="' + html.escape(json.dumps(page), quote=True) + '"></div>',
                    kind="text/html")


def page(variant="Whole", props=None):
    return response(payload={"component": fi.VARIANT_CONFIG[variant]["component"],
                             "props": props if props is not None else {"carsByEngineType": {"datasets": []}}})


def dataset(labels=None):
    labels = labels if labels is not None else {"Electric": 100, "Petrol": 200}
    return {"years": [2026], "datasets": [
        {"label": k, "units": [{"count": v, "change": 0}]} for k, v in labels.items()]}


def client(*gets, patches=None):
    c = fi.SimiClient()
    c.s = Mock()
    c.s.cookies = {"XSRF-TOKEN": "offline-only"}
    c.s.get.side_effect = gets
    c.s.patch.side_effect = patches or [response(303, Location=fi.BASE + "/")]
    c.version = "fixture-version"
    return c


OPTIONS = [{"value": "03", "name": "Electric"}, {"value": "01", "name": "Petrol"},
           {"value": "08", "name": "Petrol Electric (Hybrid)"},
           {"value": "10", "name": "Diesel Electric (Hybrid)"}]
SERIES = {"Electric": [10, 20, 30], "Petrol": [100, 200, 300],
          "Petrol Electric (Hybrid)": [5, 6, 7], "Diesel Electric (Hybrid)": [1, 1, 1]}


def table(counts, year=2026, labels=None, total=None):
    labels = labels if labels is not None else fi.MONTH_ABBR[:len(counts)]
    return {"years": [year], "labels": labels,
            "datasets": [{"label": year, "data": [{"count": n, "change": None} for n in counts]}],
            "totals": [{"count": sum(counts) if total is None else total, "change": None}]}


def ytd_dataset(series, year=2026):
    return {"years": [year], "datasets": [
        {"label": k, "units": [{"count": sum(v), "change": None}]} for k, v in series.items()]}


def makes_dataset(brands, year=2026):
    return {"years": [year], "datasets": [
        {"label": b, "logo": "/x.png", "units": [{"count": n, "change": None}], "shares": [0.0]}
        for b, n in brands.items()]}


def default_makes(count):
    """A complete two-brand make list for an engine type with `count` YTD."""
    return {b: n for b, n in (("ALPHA", count - count // 3), ("BETA", count // 3)) if n}


def year_gets(variant="Whole", series=None, options=None, base=None, per_type=None,
              makes=None):
    """The scripted GET responses fetch_year consumes: one base reload plus
    one table (and make list) per engine type. `makes` maps an engine type to
    its make list; "omit" leaves carsByMake out of the answer."""
    series = series or SERIES
    options = options or OPTIONS
    n = max(len(v) for v in series.values())
    totals = [sum(v[i] for v in series.values()) for i in range(n)]
    props = {"totalRegistrationsTable": table(totals), "carsByEngineType": ytd_dataset(series),
             "engineTypes": options}
    props.update(base or {})
    gets = [page(variant, props)]
    for o in options:
        t = (per_type or {}).get(o["name"]) or table(series.get(o["name"], [0] * n))
        ytd = sum(d["count"] for d in t["datasets"][0]["data"])
        mk = (makes or {}).get(o["name"], default_makes(ytd))
        got = {"totalRegistrationsTable": t}
        if mk != "omit":
            got["carsByMake"] = makes_dataset(mk)
        gets.append(page(variant, got))
    return gets


def year_client(variant="Whole", **kw):
    gets = year_gets(variant, **kw)
    c = client(*gets, patches=[response(303, Location=fi.BASE + "/" + fi.VARIANT_CONFIG[variant]["route"])] * len(gets))
    return c


class SourceContractTests(unittest.TestCase):
    def test_observed_maintenance_redirect_fails_at_bootstrap_before_patch(self):
        evidence = FIXTURE["partial_get"]
        c = client(response(evidence["status"], text="", **evidence["headers"]))
        with self.assertRaisesRegex(fi.SimiSourceError, "updating"):
            c.bootstrap()
        c.s.patch.assert_not_called()
        self.assertFalse(c.s.get.call_args.kwargs["allow_redirects"])

    def test_maintenance_component_is_not_a_passenger_bootstrap(self):
        c = client(bootstrap(FIXTURE["destination_page"]["component"]))
        with self.assertRaisesRegex(fi.SimiSourceError, "expected Public/Passenger"):
            c.bootstrap()
        c.s.patch.assert_not_called()

    def test_bootstrap_healthy_and_invalid_pages(self):
        c = client(bootstrap())
        c.bootstrap()
        self.assertEqual(c.version, "fixture-version")
        cases = [response(text="", kind="text/html"),
                 response(text='<div data-page="{bad}"></div>', kind="text/html"),
                 bootstrap("Auth/Login"), bootstrap(version=None),
                 response(503, text="Unavailable", kind="text/html"),
                 response(302, text="", Location=fi.BASE + "/login")]
        for r in cases:
            with self.subTest(status=r.status_code, body=r.text):
                with self.assertRaises(fi.SimiSourceError):
                    client(r).bootstrap()
        c = client(bootstrap())
        c.s.cookies = {}
        with self.assertRaisesRegex(fi.SimiSourceError, "cookie"):
            c.bootstrap()

    def test_partial_rejects_maintenance_non_json_empty_http_errors_and_wrong_props(self):
        cases = [response(302, text="", Location=fi.BASE + "/updating"),
                 response(409, text="", **{"X-Inertia-Location": fi.BASE + "/updating"}),
                 response(302, text="", Location=fi.BASE + "/login"),
                 response(409, text="Version mismatch"), response(503, text="Unavailable"),
                 response(204, text=""), response(text="<html>error</html>", kind="text/html"),
                 response(text=""), response(text="not json"), response(payload=None),
                 response(payload=[]), response(payload={}),
                 response(payload={"component": "Public/Updating", "props": {}}),
                 page(props={"renamedProp": {}}),
                 page(props={"carsByEngineType": {}, "errors": {"years": "invalid"}})]
        for r in cases:
            with self.subTest(status=r.status_code, body=r.text):
                with self.assertRaises(fi.SimiSourceError):
                    client(r).fetch_month("Whole", 2026, 7)

    def test_failed_filter_never_triggers_partial_get(self):
        cases = [response(419, text="expired"), response(422, payload={"errors": {}}),
                 response(500, text="error"), response(303, Location=fi.BASE + "/updating"),
                 response(302, Location=fi.BASE + "/login"),
                 response(303, Location="https://example.invalid/"), response(303)]
        for r in cases:
            with self.subTest(status=r.status_code, headers=dict(r.headers)):
                c = client(patches=[r])
                with self.assertRaises(fi.SimiSourceError):
                    c.fetch_month("Whole", 2026, 7)
                c.s.get.assert_not_called()

    def test_network_error_is_not_a_zero_month(self):
        c = client(requests.Timeout("offline timeout"))
        with self.assertRaises(requests.Timeout):
            c.fetch_month("Whole", 2026, 7)

    def test_all_routes_use_the_page_form_filter_without_month_keys(self):
        for variant, cfg in fi.VARIANT_CONFIG.items():
            with self.subTest(variant=variant):
                c = year_client(variant)
                cols = c.fetch_month(variant, 2026, 2)
                self.assertEqual(cols, {"BEV": 20.0, "PETROL": 200.0, "HEV": 7.0})
                bodies = [json.loads(call.kwargs["data"]) for call in c.s.patch.call_args_list]
                self.assertEqual(len(bodies), 1 + len(OPTIONS))
                for body in bodies:
                    self.assertEqual(set(body), {"years", "registration_type", "engine_types"})
                    self.assertEqual(body["years"], [{"name": 2026, "value": 2026}])
                    self.assertEqual(body["registration_type"]["value"], "new-total")
                self.assertEqual(bodies[0]["engine_types"], [])
                self.assertEqual([b["engine_types"] for b in bodies[1:]],
                                 [[o] for o in OPTIONS])
                for call in c.s.patch.call_args_list:
                    self.assertEqual(call.args[0], fi.BASE + "/filter/" + cfg["filter"])
                    self.assertFalse(call.kwargs["allow_redirects"])
                first = c.s.get.call_args_list[0].kwargs["headers"]
                self.assertEqual(first["X-Inertia-Partial-Component"], cfg["component"])
                self.assertEqual(first["X-Inertia-Partial-Data"],
                                 "totalRegistrationsTable,carsByEngineType,engineTypes")
                self.assertEqual(c.s.get.call_args_list[1].kwargs["headers"]["X-Inertia-Partial-Data"],
                                 "totalRegistrationsTable,carsByMake")

    def test_months_are_per_engine_type_sums_and_cached_per_year(self):
        c = year_client()
        self.assertEqual(c.fetch_month("Whole", 2026, 1), {"BEV": 10.0, "PETROL": 100.0, "HEV": 6.0})
        self.assertEqual(c.fetch_month("Whole", 2026, 3), {"BEV": 30.0, "PETROL": 300.0, "HEV": 8.0})
        self.assertEqual(c.fetch_month("Whole", 2026, 4), {})       # no data yet: no row
        self.assertEqual(c.ytd_total("Whole", 2026), 116 + 227 + 338)
        self.assertEqual(c.s.get.call_count, 1 + len(OPTIONS))     # one flow per year
        self.assertEqual(fi.row_from_cols("Whole", "2026-04", {}), None)

    def test_hev_and_phev_labels_are_added_up_per_column(self):
        series = {"Electric": [1, 1], "Petrol/Plug-In Electric Hybrid": [2, 3],
                  "Diesel/Plug-In Electric Hybrid": [4, 5], "Petrol Electric (Hybrid)": [7, 8],
                  "Diesel Electric (Hybrid)": [9, 10], "Gas": [0, 1], "Hydrogen": [1, 0]}
        options = [{"value": str(i), "name": n} for i, n in enumerate(series)]
        c = year_client(series=series, options=options)
        self.assertEqual(c.fetch_month("Whole", 2026, 1),
                         {"BEV": 1.0, "PHEV": 6.0, "HEV": 16.0, "OTHERS": 1.0})
        self.assertEqual(c.fetch_month("Whole", 2026, 2),
                         {"BEV": 1.0, "PHEV": 8.0, "HEV": 18.0, "OTHERS": 1.0})

    def test_engine_types_that_do_not_add_up_to_the_month_total_are_refused(self):
        wrong_total = {"totalRegistrationsTable": table([117, 227, 338], total=682)}
        with self.assertRaisesRegex(fi.SimiSourceError, "add up to"):
            year_client(base=wrong_total).fetch_month("Whole", 2026, 1)

    def test_year_to_date_breakdown_must_match_the_months(self):
        ytd = ytd_dataset({**SERIES, "Electric": [10, 20, 31]})
        with self.assertRaisesRegex(fi.SimiSourceError, "year-to-date"):
            year_client(base={"carsByEngineType": ytd}).fetch_month("Whole", 2026, 1)

    def test_a_truncated_engine_type_series_cannot_pass_as_zero(self):
        short = table(SERIES["Petrol"][:2])
        with self.assertRaisesRegex(fi.SimiSourceError, "add up to"):
            year_client(per_type={"Petrol": short}).fetch_month("Whole", 2026, 3)

    def test_unmapped_engine_type_and_bad_options_are_hard_errors(self):
        extra = OPTIONS + [{"value": "99", "name": "New engine"}]
        with self.assertRaisesRegex(fi.SimiSourceError, "unmapped"):
            year_client(options=extra).fetch_month("Whole", 2026, 1)
        for options in [None, [], [{"name": "Electric"}], ["Electric"]]:
            with self.subTest(options=options):
                with self.assertRaises(fi.SimiSourceError):
                    year_client(base={"engineTypes": options}).fetch_month("Whole", 2026, 1)

    def test_table_shape_changes_are_refused(self):
        good = SERIES["Electric"]
        cases = {"renamed labels": table(good, labels=["1", "2", "3"]),
                 "labels shifted": table(good, labels=["Feb", "Mar", "Apr"]),
                 "wrong year": table(good, year=2025),
                 "totals differ": table(good, total=61),
                 "not a table": None,
                 "two years": {**table(good), "years": [2026, 2025]},
                 "bad count": {**table(good), "datasets": [{"label": 2026, "data": [{"count": -1}, {"count": 2}, {"count": 3}]}]}}
        for name, t in cases.items():
            with self.subTest(name):
                with self.assertRaises(fi.SimiSourceError):
                    year_client(base={"totalRegistrationsTable": t}).fetch_month("Whole", 2026, 1)

    def test_old_month_filter_response_is_not_accepted_as_a_month(self):
        # SIMI ignoring month_from/month_to returned the year to date under
        # carsByEngineType only. That response has no monthly table, so the
        # fetcher cannot take it for a month any more.
        old = page(props={"carsByEngineType": ytd_dataset(SERIES)})
        with self.assertRaisesRegex(fi.SimiSourceError, "missing requested"):
            client(old).fetch_month("Whole", 2026, 7)

    def test_error_mid_window_preserves_exact_historical_file_bytes(self):
        # Quoted multiline notes, scientific notation, unknown optional column,
        # CRLF and no final newline are deliberately not normalized on failure.
        original = b'period,time_interval,variant,source,BEV,TOTAL,notes,extra\r\n2020-01,monthly,Whole,legacy,1.00e+02,200.00,"a, note\r\nquoted ""text""",keep'
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Ireland.csv"
            path.write_bytes(original)
            c = Mock()
            c.fetch_month.side_effect = [{"BEV": 10, "PETROL": 90}, fi.SimiSourceError("updating")]
            with (patch.dict(fi.VARIANT_CONFIG, {"Whole": {"csv": str(path)}}),
                  patch.object(fi, "upsert_csv") as writer):
                with self.assertRaises(fi.SimiSourceError):
                    fi.run_variant(c, "Whole", (2026, 7), (2026, 8))
                writer.assert_not_called()
            self.assertEqual(path.read_bytes(), original)

    def test_main_maintenance_fails_before_any_csv_or_market_write(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            files = {}
            for cfg in fi.VARIANT_CONFIG.values():
                path = root / cfg["csv"]
                path.parent.mkdir(exist_ok=True)
                files[path] = b'period,variant,BEV,notes\r\n2008-01,Whole,1.00e+02,"keep, untouched"'
                path.write_bytes(files[path])
            c = client(response(302, Location=fi.BASE + "/updating"))
            cwd = os.getcwd()
            try:
                os.chdir(root)
                with (patch.object(fi, "SimiClient", return_value=c),
                      patch.object(fi.sys, "argv", ["fetch_ireland.py", "--force"]),
                      patch.object(fi, "upsert_csv") as writer,
                      patch.object(fi.market_top, "guarded") as market):
                    with self.assertRaises(fi.SimiSourceError):
                        fi.main()
                    writer.assert_not_called()
                    market.assert_not_called()
            finally:
                os.chdir(cwd)
            self.assertEqual({p: p.read_bytes() for p in files}, files)
            c.s.patch.assert_not_called()


def csv_row(period, bev=0, phev=0, hev=0, petrol=0, diesel=0, flex=0, other=0, variant="Whole"):
    vals = [bev, phev, hev, petrol, diesel, flex, other]
    return {"period": period, "time_interval": "monthly", "variant": variant,
            "source": fi.SOURCE, **dict(zip(fi.FUEL_COLS, [float(v) for v in vals])),
            "TOTAL": float(sum(vals)), "notes": ""}


def keyed(*rows):
    return {(r["period"], r["variant"]): r for r in rows}


# The 2026-11-28 overwrite: the year-to-date vector written to four months.
YTD_VECTOR = dict(bev=36268, phev=20138, hev=32810, petrol=25408, diesel=16087)


class GuardTests(unittest.TestCase):
    EXISTING = keyed(csv_row("2025-07", 4898, 4180, 6375, 6818, 4467),
                     csv_row("2026-06", 1119, 291, 390, 164, 221),
                     csv_row("2026-07", 9652, 4448, 6294, 5343, 3259),
                     csv_row("2026-08", 2261, 1650, 1553, 1222, 1102))

    def test_ytd_repeated_over_months_is_refused_even_with_force(self):
        new = keyed(*[csv_row(f"2026-{m:02d}", **YTD_VECTOR) for m in (7, 8, 9, 10)])
        for force in (False, True):
            with self.subTest(force=force):
                with self.assertRaisesRegex(fi.FetchGuardError, "same fuel split"):
                    fi.check_rows("Whole", new, self.EXISTING, {"2026": 130711}, force)

    def test_month_equal_to_year_to_date_is_refused_even_with_force(self):
        new = keyed(csv_row("2026-10", 100, 100, 100, 100, 100))
        for force in (False, True):
            with self.assertRaisesRegex(fi.FetchGuardError, "not below the year-to-date"):
                fi.check_rows("Whole", new, self.EXISTING, {"2026": 500}, force)
        # the first month of a year can legitimately equal its YTD
        fi.check_rows("Whole", keyed(csv_row("2027-01", 100, 100, 100, 100, 100)), self.EXISTING,
                      {"2027": 500})

    def test_more_than_fifty_percent_revision_needs_force(self):
        new = keyed(csv_row("2026-07", 36268, 4448, 6294, 5343, 3259))
        with self.assertRaisesRegex(fi.FetchGuardError, "BEV: existing=9652, new=36268"):
            fi.check_rows("Whole", new, self.EXISTING, {"2026": 10**6})
        with patch("builtins.print") as out:
            fi.check_rows("Whole", new, self.EXISTING, {"2026": 10**6}, force=True)
        self.assertIn("forced", out.call_args_list[0].args[0])

    def test_small_cells_such_as_buses_are_covered_too(self):
        existing = keyed(csv_row("2026-08", bev=10, diesel=16, variant="Buses"))
        with self.assertRaises(fi.FetchGuardError):
            fi.check_rows("Buses", keyed(csv_row("2026-08", bev=25, diesel=16, variant="Buses")), existing)
        # +-a few units on tiny counts is ordinary SIMI restating
        fi.check_rows("Buses", keyed(csv_row("2026-08", bev=7, diesel=17, variant="Buses")), existing)

    def test_realistic_restatements_pass(self):
        new = keyed(csv_row("2026-07", 9649, 4446, 6285, 5343, 3257),
                    csv_row("2026-08", 2259, 1650, 1550, 1222, 1102),
                    csv_row("2026-10", 1091, 461, 418, 273, 237))
        fi.check_rows("Whole", new, self.EXISTING, {"2026": 128231 + 2480})

    def test_implausible_against_the_same_month_last_year(self):
        last_year = keyed(csv_row("2025-07", 4898, 4180, 6375, 6818, 4467))   # 26,738
        for total, ok in [(200000, False), (1000, False), (26738, True), (100, False)]:
            new = keyed(csv_row("2026-07", diesel=total))
            with self.subTest(total=total):
                if ok:
                    fi.check_rows("Whole", new, last_year, {"2026": 10**7})
                else:
                    with self.assertRaisesRegex(fi.FetchGuardError, "same month a year earlier"):
                        fi.check_rows("Whole", new, last_year, {"2026": 10**7})
                    with patch("builtins.print"):
                        fi.check_rows("Whole", new, last_year, {"2026": 10**7}, force=True)
        # a prior-year month under 100 units is too small to compare
        fi.check_rows("Whole", keyed(csv_row("2026-12", diesel=5000)),
                      keyed(csv_row("2025-12", diesel=27)), {"2026": 10**7})

    def test_upsert_keeps_every_untouched_row_byte_for_byte(self):
        head = "period,time_interval,variant,source,BEV,PHEV,HEV,PETROL,DIESEL,FLEXFUEL,OTHERS,TOTAL,notes\n"
        rows = ["2008-01,monthly,Whole,stats.simi.ie,3.0,0.0,343.0,32647.0,14282.0,,0.0,47275.0,\n",
                "2026-06,monthly,Whole,stats.simi.ie,1119.0,291.0,390.0,164.0,221.0,0.0,0.0,2185.0,\n",
                "2026-07,monthly,Whole,stats.simi.ie,9652.0,4448.0,6294.0,5343.0,3259.0,0.0,0.0,28996.0,\n"]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Ireland.csv"
            path.write_text(head + "".join(rows))
            fi.upsert_csv(str(path), keyed(csv_row("2026-07", 9649, 4446, 6285, 5343, 3257),
                                           csv_row("2026-08", 2259, 1650, 1550, 1222, 1102)))
            lines = path.read_text().splitlines(keepends=True)
        self.assertEqual(lines[:3], [head] + rows[:2])
        self.assertTrue(lines[3].startswith("2026-07,monthly,Whole,stats.simi.ie,9649.0,"))
        self.assertTrue(lines[4].startswith("2026-08,"))

    def test_main_never_writes_when_every_month_returns_the_year_to_date(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            head = "period,time_interval,variant,source,BEV,PHEV,HEV,PETROL,DIESEL,FLEXFUEL,OTHERS,TOTAL,notes\n"
            files = {}
            for variant, cfg in fi.VARIANT_CONFIG.items():
                path = root / cfg["csv"]
                path.parent.mkdir(exist_ok=True)
                files[path] = (head + "2026-06,monthly,%s,stats.simi.ie,1119.0,291.0,390.0,164.0,221.0,0.0,0.0,2185.0,\n"
                               % variant).encode()
                path.write_bytes(files[path])
            c = Mock()
            c.version = "x"
            c.fetch_month.return_value = {"BEV": 36268.0, "PHEV": 20138.0, "HEV": 32810.0,
                                          "PETROL": 25408.0, "DIESEL": 16087.0}
            c.ytd_total.return_value = 130711.0
            cwd = os.getcwd()
            try:
                os.chdir(root)
                with (patch.object(fi, "SimiClient", return_value=c),
                      patch.object(fi, "previous_month", return_value=(2026, 10)),
                      patch.object(fi.sys, "argv", ["fetch_ireland.py", "--force"]),
                      patch.object(fi, "upsert_csv") as writer,
                      patch.object(fi.market_top, "guarded") as market):
                    with self.assertRaises(fi.FetchGuardError):
                        fi.main()
                    writer.assert_not_called()
                    market.assert_not_called()
            finally:
                os.chdir(cwd)
            self.assertEqual({p: p.read_bytes() for p in files}, files)


# ---------------------------------------------------------------------------
# Brand snapshots -> top makes
# ---------------------------------------------------------------------------

def snap(year, through, makes, monthly):
    """A brand snapshot as fetch_year builds it: `makes` {class: {brand: n}},
    `monthly` {class: [n per month so far]}; other columns are empty."""
    full_m = {c: (list(monthly.get(c, [])) + [0] * 12)[:12] for c in fi.FUEL_COLS}
    return {"year": year, "through": f"{year}-{through:02d}", "environment_date": "2026-10-31",
            "monthly": full_m, "makes": {c: dict(makes.get(c, {})) for c in fi.FUEL_COLS}}


# September: BEV 150 (A 100, B 50) after Jan-Sep; October adds A 30, B 20, C 5.
PREV = snap(2026, 9, {"BEV": {"A": 100, "B": 50}, "PETROL": {"A": 30}},
            {"BEV": [0] * 8 + [150], "PETROL": [0] * 8 + [30]})
CUR = snap(2026, 10, {"BEV": {"A": 130, "B": 70, "C": 5}, "PETROL": {"A": 40}},
           {"BEV": [0] * 8 + [150, 55], "PETROL": [0] * 8 + [30, 10]})


class SnapshotTests(unittest.TestCase):
    def test_snapshot_comes_with_the_month_fetch_without_extra_requests(self):
        c = year_client()
        c.fetch_month("Whole", 2026, 1)
        self.assertEqual(c.s.get.call_count, 1 + len(OPTIONS))
        got, why = c.snapshot("Whole", 2026)
        self.assertIsNone(why)
        self.assertEqual(got["through"], "2026-03")
        self.assertEqual(got["monthly"]["BEV"][:4], [10, 20, 30, 0])
        self.assertEqual(sum(got["makes"]["BEV"].values()), 60)
        # HEV = Petrol Electric (18) + Diesel Electric (3), brands added up
        self.assertEqual(sum(got["makes"]["HEV"].values()), 18 + 3)
        self.assertEqual(c.snapshot("Whole", 2026)[0], got)         # cached, no request
        self.assertEqual(c.s.get.call_count, 1 + len(OPTIONS))

    def test_incomplete_or_missing_make_lists_give_no_snapshot_but_keep_the_months(self):
        cases = {"truncated": {"Electric": {"A": 40}}, "omitted": {"Electric": "omit"}}
        for name, makes in cases.items():
            with self.subTest(name):
                c = year_client(makes=makes)
                self.assertEqual(c.fetch_month("Whole", 2026, 2)["BEV"], 20.0)
                got, why = c.snapshot("Whole", 2026)
                self.assertIsNone(got)
                self.assertTrue(why)

    def test_a_make_row_of_an_unexpected_shape_gives_no_snapshot(self):
        bad = {"years": [2026], "datasets": [{"label": "A", "units": []}]}
        gets = year_gets()
        gets[1] = page("Whole", {"totalRegistrationsTable": table(SERIES["Electric"]),
                                 "carsByMake": bad})
        c = client(*gets, patches=[response(303, Location=fi.BASE + "/")] * len(gets))
        c.fetch_month("Whole", 2026, 1)
        self.assertIsNone(c.snapshot("Whole", 2026)[0])

    def test_dashboard_date_is_stored_as_iso(self):
        self.assertEqual(fi.iso_date("31/10/2026"), "2026-10-31")
        for bad in (None, "", "2026-10-31", "31/13/2026", "1/2/2026", 20261031):
            self.assertIsNone(fi.iso_date(bad), bad)
        got, _ = fi.build_snapshot(2026, {1: {"BEV": 5.0}}, {"BEV": {"A": 5}}, None, "31/10/2026")
        self.assertEqual(got["environment_date"], "2026-10-31")

    def test_snapshot_file_header_reads_like_the_other_market_files(self):
        with tempfile.TemporaryDirectory() as td, patch.object(market_top, "MARKET_DIR", Path(td)):
            fi.save_snapshots({"snapshots": {"2026-10": {"Whole": {"taken": "2026-11-28"}}},
                               "underivable": {}})
            text = fi.snapshots_path().read_text(encoding="utf-8")
            self.assertTrue(text.startswith('{"country":"Ireland","source":"stats.simi.ie","note":"generated by the fetcher'))
            self.assertIn("\u2014", text.split('"snapshots"')[0])
            self.assertTrue(text.endswith("}\n"))
            self.assertEqual(list(json.loads(text)), ["country", "source", "note", "snapshots", "underivable"])

    def test_exact_difference_of_two_snapshots_is_one_month(self):
        units, total = fi.derive_month_makes(PREV, CUR, "2026-10")
        self.assertEqual(units, {("BEV", "A", ""): 30, ("BEV", "B", ""): 20, ("BEV", "C", ""): 5,
                                 ("PETROL", "A", ""): 10})
        self.assertEqual(total, 65)

    def test_january_is_the_snapshot_itself(self):
        jan = snap(2027, 1, {"BEV": {"A": 7}}, {"BEV": [7]})
        self.assertEqual(fi.derive_month_makes(None, jan, "2027-01"),
                         ({("BEV", "A", ""): 7}, 7))

    def test_a_class_that_does_not_add_up_exactly_is_refused(self):
        # SIMI restated September between the snapshots: BEV months before
        # October grew by 2, so the brands add up to 57 but October is 55.
        cur = snap(2026, 10, {"BEV": {"A": 130, "B": 72, "C": 5}, "PETROL": {"A": 40}},
                   {"BEV": [0] * 8 + [152, 55], "PETROL": [0] * 8 + [30, 10]})
        with self.assertRaisesRegex(fi.TopDeriveError, r"BEV: .*57.*55.*residual \+2.*\+2"):
            fi.derive_month_makes(PREV, cur, "2026-10")

    def test_a_make_that_shrinks_is_refused(self):
        cur = snap(2026, 10, {"BEV": {"A": 95, "B": 70, "C": 15}, "PETROL": {"A": 40}},
                   {"BEV": [0] * 8 + [150, 55], "PETROL": [0] * 8 + [30, 10]})
        with self.assertRaisesRegex(fi.TopDeriveError, "BEV A.*fell"):
            fi.derive_month_makes(PREV, cur, "2026-10")

    def test_missing_or_wrong_previous_snapshot_is_refused(self):
        with self.assertRaisesRegex(fi.TopDeriveError, "no snapshot through 2026-09"):
            fi.derive_month_makes(None, CUR, "2026-10")
        with self.assertRaisesRegex(fi.TopDeriveError, "no snapshot through 2026-09"):
            fi.derive_month_makes(snap(2026, 8, {}, {}), CUR, "2026-10")
        with self.assertRaisesRegex(fi.TopDeriveError, "runs through 2026-10, not 2026-11"):
            fi.derive_month_makes(CUR, CUR, "2026-11")

    def test_snapshot_file_is_written_stably_and_the_newest_snapshot_of_a_month_wins(self):
        with tempfile.TemporaryDirectory() as td, patch.object(market_top, "MARKET_DIR", Path(td)):
            c = Mock()
            c._snaps = {("Whole", 2026): (CUR, None), ("Vans", 2026): (None, "no makes"),
                        ("Whole", 2024): (PREV, None)}          # an old backfill year: skipped
            fi.record_snapshots(c, date(2026, 11, 28))
            first = fi.snapshots_path().read_bytes()
            doc = json.loads(first)
            self.assertEqual(list(doc["snapshots"]), ["2026-10"])
            self.assertEqual(doc["snapshots"]["2026-10"]["Whole"]["taken"], "2026-11-28")
            self.assertEqual(doc["snapshots"]["2026-10"]["Whole"]["makes"]["BEV"]["A"], 130)
            fi.record_snapshots(c, date(2026, 12, 2))           # same data: same bytes
            self.assertEqual(fi.snapshots_path().read_bytes(), first)
            # a restated October replaces October (a new `taken`), September stays
            c._snaps = {("Whole", 2026): (PREV, None)}
            fi.record_snapshots(c, date(2026, 12, 3))
            c._snaps = {("Whole", 2026): ({**CUR, "makes": {**CUR["makes"], "BEV": {"A": 131}}}, None)}
            fi.record_snapshots(c, date(2026, 12, 4))
            doc = json.loads(fi.snapshots_path().read_text())
            self.assertEqual(sorted(doc["snapshots"]), ["2026-09", "2026-10"])
            self.assertEqual(doc["snapshots"]["2026-10"]["Whole"]["taken"], "2026-12-04")
            self.assertEqual(doc["snapshots"]["2026-09"]["Whole"]["taken"], "2026-12-03")

    def test_the_committed_top_list_rebuilds_from_its_own_rows(self):
        real = json.loads((market_top.MARKET_DIR / "ireland_top.json").read_text())
        for kind in ("make", "model"):
            got = fi.months_from_top(real, kind)
            self.assertEqual(sorted(got), sorted(m["period"] for m in real["months"]))
        broken = copy.deepcopy(real)
        broken["months"][0]["classes"]["BEV"]["brands"][0]["units"] += 1
        with self.assertRaisesRegex(RuntimeError, "cannot reproduce"):
            fi.months_from_top(broken, "make")


class TopRefreshTests(unittest.TestCase):
    """refresh_top end to end in a temp market/ directory and CSV."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        root = Path(self.td.name)
        patcher = patch.object(market_top, "MARKET_DIR", root / "market")
        patcher.start()
        self.addCleanup(patcher.stop)
        (root / "market").mkdir()
        self.csv = root / "Ireland.csv"
        self.csv.write_text("period,variant\n2026-08,Whole\n2026-09,Whole\n2026-10,Whole\n")
        cfg = patch.dict(fi.VARIANT_CONFIG, {"Whole": {**fi.VARIANT_CONFIG["Whole"], "csv": str(self.csv)}})
        cfg.start()
        self.addCleanup(cfg.stop)
        # an existing top list: Aug + Sep, top-N makes + rest, with models
        def month(a, b, rest, model):
            makes = {("BEV", "A", ""): a, ("BEV", "B", ""): b, ("BEV", "", ""): rest}
            models = {("BEV", "A", "ONE"): model, ("BEV", "", ""): a + b + rest - model}
            return makes, models
        makes, models = {}, {}
        for p, args in (("2026-08", (40, 30, 10, 25)), ("2026-09", (50, 20, 5, 35))):
            mk, md = month(*args)
            makes[p], models[p] = (mk, 200), (md, 200)
        top = market_top.build_top_monthly("Ireland", fi.SOURCE, "2026-09", makes, fi.TOP_UNIT)
        market_top.splice_models(top, market_top.build_top_monthly(
            "Ireland", fi.SOURCE, "2026-09", models, fi.TOP_UNIT))
        market_top.write_top(top, fi.top_path())
        self.old = json.loads(fi.top_path().read_text())
        self.client = Mock()
        self.client.fetch_month.return_value = {"BEV": 55.0, "PETROL": 10.0}

    def put_snapshots(self, *snaps):
        doc = {"snapshots": {s["through"]: {"Whole": {k: v for k, v in s.items()
                                                      if k not in ("year", "through")}}
                             for s in snaps}, "underivable": {}}
        fi.save_snapshots(doc)

    def test_derived_month_is_added_and_history_is_kept_exactly(self):
        self.put_snapshots(PREV)
        self.client.snapshot.return_value = (CUR, None)
        fi.refresh_top(self.client)
        new = json.loads(fi.top_path().read_text())
        self.assertEqual(new["as_of"], "2026-10")
        self.assertEqual(new["months"][1:], self.old["months"])          # byte-for-byte as data
        first = new["months"][0]
        self.assertEqual((first["period"], first["total_registrations"]), ("2026-10", 65))
        bev = first["classes"]["BEV"]
        self.assertEqual([(b["brand"], b["units"]) for b in bev["brands"]],
                         [("A", 30), ("B", 20), ("C", 5)])
        self.assertEqual(bev["units"], 55)                              # = the class month total
        self.assertEqual(bev["models"], [])                             # no month-level models
        self.assertTrue(all(v["models"] for v in self.old["months"][0]["classes"].values()))
        self.assertEqual(new["classes"]["BEV"]["models"], [])           # partial window: left out
        self.assertEqual(new["window"]["months"], 3)
        store = json.loads(fi.months_path().read_text())
        self.assertEqual(sorted(store["months"]), ["2026-08", "2026-09", "2026-10"])

    def test_not_derivable_month_leaves_the_list_alone_and_is_not_retried(self):
        bad = snap(2026, 10, {"BEV": {"A": 130, "B": 72, "C": 5}, "PETROL": {"A": 40}},
                   {"BEV": [0] * 8 + [152, 55], "PETROL": [0] * 8 + [30, 10]})
        self.put_snapshots(PREV)
        self.client.snapshot.return_value = (bad, None)
        before = fi.top_path().read_bytes()
        with self.assertRaisesRegex(RuntimeError, "not derivable"):
            fi.refresh_top(self.client)
        self.assertEqual(fi.top_path().read_bytes(), before)
        self.assertFalse(fi.months_path().exists())
        self.assertIn("2026-10", fi.load_snapshots()["underivable"])
        self.assertFalse(fi.top_attempt_needed("2026-10"))              # no requests for it
        fi.refresh_top(self.client)                                     # quiet no-op
        self.assertEqual(fi.top_path().read_bytes(), before)

    def test_first_snapshot_has_nothing_to_subtract_from(self):
        self.client.snapshot.return_value = (CUR, None)
        before = fi.top_path().read_bytes()
        self.assertFalse(fi.top_attempt_needed("2026-10"))              # no S(2026-09): no fetch
        fi.refresh_top(self.client)                                     # recorded, not an error
        self.assertEqual(fi.top_path().read_bytes(), before)
        self.assertIn("no snapshot through 2026-09", fi.load_snapshots()["underivable"]["2026-10"])

    def test_attempt_needed_follows_the_snapshots(self):
        self.put_snapshots(PREV)
        self.assertTrue(fi.top_attempt_needed("2026-10"))
        self.assertFalse(fi.top_attempt_needed("2026-09"))              # list already current
        self.assertTrue(fi.top_attempt_needed("2027-01"))               # January needs no previous

    def test_no_snapshot_for_the_year_is_an_error_and_writes_nothing(self):
        self.client.snapshot.return_value = (None, "makes add up to 3")
        before = fi.top_path().read_bytes()
        with self.assertRaisesRegex(RuntimeError, "no brand snapshot"):
            fi.refresh_top(self.client)
        self.assertEqual(fi.top_path().read_bytes(), before)

    def test_snapshot_must_be_for_the_csv_month(self):
        self.put_snapshots(PREV)
        self.client.snapshot.return_value = (snap(2026, 9, {}, {}), None)
        with self.assertRaises(RuntimeError):
            fi.refresh_top(self.client)


if __name__ == "__main__":
    unittest.main()
