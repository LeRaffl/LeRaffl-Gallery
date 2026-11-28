#!/usr/bin/env python3
"""
Fetch Ireland new registration data from the SIMI / motorstats public
dashboard (stats.simi.ie) and upsert per-variant CSVs.

Usage
-----
    python scripts/fetch_ireland.py [--variant {whole,vans,hdv,buses,all}]
                                    [--months N] [--since YYYY-MM] [--force]

    --variant     Which slice to fetch (default: all).
    --months N    Trailing window of recent months to (re)fetch each run
                  (default 4 — captures the new month plus revisions to the
                  preceding few; SIMI restates recent months).
    --since YYYY-MM   Backfill: fetch every month from this one to the latest
                  available (used once to populate history). Overrides --months.
    --force       Skip the 'previous month already present' early-exit AND
                  allow the two soft guards (a >50% revision of an existing
                  row, a month implausible against the same month a year
                  earlier). Structural guards can never be forced.

Output files (one per SIMI vehicle-category dashboard, same session-filter flow)
-------------------------------------------------------------------------------
    data/Ireland.csv         <- Whole  passenger cars        (root /)
    data/Ireland_Vans.csv    <- Vans   Light Commercial N1   (/lcv)
    data/Ireland_HDV.csv     <- HDV    Heavy Commercial N2/N3 (/hcv)
    data/Ireland_Buses.csv   <- Buses  buses & coaches M2/M3 (/bus)

How the source works (reverse-engineered May 2026, reworked Nov 2026)
--------------------------------------------------------------------
stats.simi.ie is a Laravel + Inertia.js SPA ("powered by motorstats"). The
public passenger-car dashboard lives at the site root (`/`, component
`Public/Passenger`). There is NO public query-param or REST API; data is driven
by a server-side session filter, exactly as the page's own filter form uses it:

  1. GET /                      -> sets XSRF-TOKEN + session cookies; the Inertia
                                  asset version is embedded in <div id=app data-page>.
  2. PATCH /filter/passenger    -> stores the filter in the session. Body is JSON:
                                  `years` is [{"name":Y,"value":Y}],
                                  `registration_type` is {"value":"new-total"},
                                  `engine_types` is [{"value":"03","name":"Electric"}, ...].
                                  Needs the X-XSRF-TOKEN header (decoded cookie).
                                  Returns 302/303 on success.
  3. GET / (Inertia partial)    -> with headers X-Inertia, X-Inertia-Version,
                                  X-Inertia-Partial-Component: Public/Passenger,
                                  X-Inertia-Partial-Data: totalRegistrationsTable,...

What changed (found 2026-11-28): until September the public filter route also
honoured `month_from`/`month_to`, so one month could be isolated and read from
`carsByEngineType`. SIMI now drops those keys (the stored filter only keeps
years, registration_type and engine_types; the public form never offered
months). Every "single month" request therefore silently returned the whole
year to date — #410's fetch on 2026-11-28 wrote YTD to July..October.

What still works, and is what this fetcher uses: `totalRegistrationsTable` is a
per-MONTH series for the filtered years (the "Total Registrations" row on the
page), and it follows the engine-type filter. So for each vehicle category and
year we read

    totalRegistrationsTable                       -> month totals (no filter)
    totalRegistrationsTable + one engine type     -> that engine type per month

for every engine type the page itself offers (`engineTypes` partial) and add
the types up per canonical column. Nothing is differenced or estimated: each
month is a published number. Before anything is written the fetcher requires

  * every engine-type label to be mapped (unknown label = hard error),
  * per month: sum over engine types == the unfiltered month total,
  * per engine type: sum of the months == its year-to-date count, and the sum
    of the unfiltered months == the year-to-date total
    (carsByEngineType / table `totals`),
  * and, at write time, the guards in `check_rows` (no repeated fuel vectors
    across months, month below YTD, plausible against the same month a year
    earlier, no >50% revision of an existing row unless --force).

Top makes (market/ireland_top.json)
-----------------------------------
The same requests also carry `carsByMake` per engine type (no extra request).
It is only available as a year-to-date list, so every fetch stores the complete
list per class as a snapshot in market/ireland_snapshots.json, and the make
counts of a month are the difference of two consecutive snapshots, accepted
only when they add up exactly to the class's month total. See the section
"Top makes ... from year-to-date snapshots" below and the architecture page.

Engine-type label -> canonical column. Ireland reports HEV and ethanol/flexifuel
natively, like Sweden:
    BEV      <- Electric
    HEV      <- Petrol Electric (Hybrid) + Diesel Electric (Hybrid)
    PHEV     <- Petrol/Plug-In Electric Hybrid + Diesel/Plug-In Electric Hybrid
    PETROL   <- Petrol
    DIESEL   <- Diesel
    FLEXFUEL <- Ethanol/Petrol + Ethanol/Diesel
    OTHERS   <- Gas + Petrol / Gas + Diesel / Gas + Hydrogen + Other
    TOTAL    <- sum

This pipeline migrates Ireland from the legacy local R pipeline. The pre-existing
data/Ireland.csv used the older 12-column schema (no FLEXFUEL); we normalise to
the canonical 13 columns on write. Months the dashboard returns as 0 (no data /
future) are skipped, so pre-dashboard historical rows already in the CSV are left
intact.

See docs/architecture/15-source-ireland.md for the full playbook.
"""
import argparse
import csv
import html
import json
import math
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
import http_retry  # shared retry/backoff, scripts/http_retry.py

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_top  # noqa: E402

BASE = "https://stats.simi.ie"
SOURCE = "stats.simi.ie"
THROTTLE = 0.2          # seconds before every dashboard request (be polite)

# Variant -> SIMI dashboard route / Inertia component / filter path / CSV.
# Each SIMI vehicle-category dashboard uses the same session-filter flow; only
# the route, the Inertia component name, and the /filter/<type> path differ.
#   Whole  = passenger cars (root /)        Vans = Light Commercial (N1, <=3.5t)
#   HDV    = Heavy Commercial (N2/N3 >3.5t)  Buses = buses & coaches (M2/M3)
VARIANT_CONFIG = {
    "Whole": {"route": "",    "component": "Public/Passenger", "filter": "passenger", "csv": "data/Ireland.csv"},
    "Vans":  {"route": "lcv", "component": "Public/Lcv",       "filter": "lcv",       "csv": "data/Ireland_Vans.csv"},
    "HDV":   {"route": "hcv", "component": "Public/Hcv",       "filter": "hcv",       "csv": "data/Ireland_HDV.csv"},
    "Buses": {"route": "bus", "component": "Public/Bus",       "filter": "bus",       "csv": "data/Ireland_Buses.csv"},
}

MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]

# carsByEngineType dataset label -> canonical column. Raise on anything new so
# we notice if SIMI adds an engine type.
LABEL_TO_COL = {
    "Petrol": "PETROL",
    "Diesel": "DIESEL",
    "Electric": "BEV",
    "Petrol Electric (Hybrid)": "HEV",
    "Diesel Electric (Hybrid)": "HEV",
    "Petrol/Plug-In Electric Hybrid": "PHEV",
    "Diesel/Plug-In Electric Hybrid": "PHEV",
    "Ethanol/Petrol": "FLEXFUEL",
    "Ethanol/Diesel": "FLEXFUEL",
    "Gas": "OTHERS",
    "Petrol / Gas": "OTHERS",
    "Diesel / Gas": "OTHERS",
    "Hydrogen": "OTHERS",
    "Other": "OTHERS",
}

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "FLEXFUEL",
    "OTHERS", "TOTAL", "notes",
]

DATA_PAGE_RE = re.compile(r'data-page="([^"]*)"')


def probe_props(page: dict) -> None:
    """Log-only probe for a future top makes / models table (docs 03 §3.16):
    the dashboard's Inertia props and the engine-type filter options, so the
    make/model partials can be wired against the real names. Never raises."""
    try:
        props = page.get("props") or {}
        print(f"[probe] SIMI props: {sorted(props)}")
        for k, v in sorted(props.items()):
            if isinstance(v, (dict, list)):
                txt = json.dumps(v, ensure_ascii=False)
                if any(w in k.lower() for w in ("make", "model", "engine", "filter", "top")):
                    print(f"[probe]   {k}: {txt[:600]}")
    except Exception as e:  # noqa: BLE001 — a probe must never break the fetch
        print(f"[probe] SIMI props listing failed: {type(e).__name__}: {e}")


def probe_bundle(client: "SimiClient") -> None:
    """--probe: the dashboard's data props are Inertia *partials*, so they are
    not in the first page. Log (1) the initial props, (2) every prop name the
    JS bundle asks for and every filter key it knows, (3) a full X-Inertia
    reload's keys — enough to wire a make / model query per engine type."""
    client.bootstrap()
    probe_props(client.page)
    root = client.s.get(f"{BASE}/", timeout=30).text
    srcs = sorted(set(re.findall(r'(?:src|href)="([^"]+\.js)"', root)))
    print(f"[probe] JS assets: {srcs}")
    names, seen = set(), set()
    queue = [urljoin(f"{BASE}/", s) for s in srcs]
    while queue and len(seen) < 40:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            js = client.s.get(url, timeout=30).text
        except requests.RequestException as e:
            print(f"[probe]   {url}: {e}")
            continue
        names |= set(re.findall(r"\b((?:cars|top|registrations|total)[A-Za-z]*(?:By|Table)[A-Za-z]*)\b", js))
        names |= set(re.findall(r'only:\s*\[([^\]]{1,200})\]', js))
        for imp in re.findall(r'["\'](\./[\w.-]+\.js|/build/assets/[\w.-]+\.js)["\']', js):
            queue.append(urljoin(url, imp))
        for m in re.finditer(r"(makes|models|engine_types)[^;]{0,160}", js):
            names.add("ctx:" + m.group(0)[:160])
    print(f"[probe] bundle names ({len(seen)} files):")
    for n in sorted(names)[:150]:
        print(f"[probe]   {n}")
    y, m = previous_month()
    for props, extra in (("carsByMake,carsByModel,engineTypes,carsByEngineType", None),):
        try:
            got = client.year_partial("Whole", y, props)
            for k, v in got.items():
                print(f"[probe] partial {k}: {json.dumps(v, ensure_ascii=False)[:1500]}")
        except Exception as e:  # noqa: BLE001
            print(f"[probe] partial {props} failed: {type(e).__name__}: {e}")
    for path in ("/filters/makes?class=Passenger", "/filters/engine-types?class=Passenger",
                 "/filters/engine_types?class=Passenger", "/filters/engineTypes"):
        try:
            rr = client.s.get(f"{BASE}{path}", headers={"Accept": "application/json"}, timeout=30)
            print(f"[probe] GET {path}: HTTP {rr.status_code} {rr.text[:400]!r}")
        except Exception as e:  # noqa: BLE001
            print(f"[probe] GET {path} failed: {e}")
    # One engine-type filter guess, to see how the value must look.
    for guess in ([{"name": "Electric", "value": "Electric"}], [{"name": "Electric", "value": "E"}]):
        try:
            got = client.year_partial("Whole", y, "carsByMake", guess)
            print(f"[probe] carsByMake with engine_types={guess}: "
                  f"{json.dumps(got.get('carsByMake'), ensure_ascii=False)[:600]}")
        except Exception as e:  # noqa: BLE001
            print(f"[probe] engine_types={guess} failed: {type(e).__name__}: {e}")
    r = client.s.get(f"{BASE}/", headers={"X-Inertia": "true",
                                          "X-Inertia-Version": client.version},
                     timeout=30)
    try:
        props = r.json().get("props", {})
        print(f"[probe] X-Inertia reload props: {sorted(props)}")
    except ValueError:
        print(f"[probe] X-Inertia reload: HTTP {r.status_code}, not JSON")


class SimiSourceError(RuntimeError):
    """The public dashboard did not provide a usable registration response."""


def check_response(response, context: str, statuses=(200,)) -> None:
    """Do not confuse redirects/maintenance/HTML with an empty dataset.

    Never follow a partial/filter redirect: a login, maintenance page or other
    destination is not registration data. Do not log response bodies/cookies.
    """
    locations = [response.url, response.headers.get("Location", ""),
                 response.headers.get("X-Inertia-Location", "")]
    if any(urlsplit(u).path.rstrip("/") == "/updating" for u in locations):
        raise SimiSourceError(
            f"{context}: SIMI is updating (/updating); registrations unavailable. "
            "Retry after the public dashboard returns; no empty/zero substitute.")
    if response.status_code not in statuses:
        kind = response.headers.get("Content-Type", "<missing>").split(";")[0]
        raise SimiSourceError(
            f"{context}: unexpected HTTP {response.status_code} ({kind}); "
            f"expected {statuses}. Refusing to parse registration data.")


class SimiClient:
    def __init__(self):
        self.s = http_retry.mount(requests.Session())
        self.s.headers.update({"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
        self.version = None
        self._years: dict = {}
        self._snaps: dict = {}      # (variant, year) -> (snapshot | None, why not)

    def bootstrap(self) -> None:
        r = self.s.get(f"{BASE}/", allow_redirects=False, timeout=30)
        check_response(r, "SIMI bootstrap")
        m = DATA_PAGE_RE.search(r.text)
        if not m:
            raise SimiSourceError("SIMI bootstrap: Inertia data-page not found; "
                                  "the public dashboard is unavailable or changed.")
        try:
            page = json.loads(html.unescape(m.group(1)))
        except ValueError as e:
            raise SimiSourceError("SIMI bootstrap: invalid Inertia data-page JSON") from e
        if not isinstance(page, dict) or page.get("component") != VARIANT_CONFIG["Whole"]["component"]:
            raise SimiSourceError("SIMI bootstrap: expected Public/Passenger dashboard, "
                                  "not a maintenance/login/other page.")
        if not isinstance(page.get("version"), str) or not page["version"]:
            raise SimiSourceError("SIMI bootstrap: missing Inertia asset version")
        if "XSRF-TOKEN" not in self.s.cookies:
            raise SimiSourceError("XSRF-TOKEN cookie not set by stats.simi.ie root.")
        self.version = page["version"]
        self.page = page

    def _xsrf(self) -> str:
        return requests.utils.unquote(self.s.cookies.get("XSRF-TOKEN"))

    def _request(self, variant: str, body: dict, props: str, context: str,
                 optional: tuple = ()) -> dict:
        """Store `body` as the session filter and return the Inertia partial
        reload of the comma-separated `props` (same two calls as the page's
        own filter form). Props in `optional` may be absent from the answer."""
        if THROTTLE:
            time.sleep(THROTTLE)
        cfg = VARIANT_CONFIG[variant]
        page_url = f"{BASE}/{cfg['route']}" if cfg["route"] else f"{BASE}/"
        p = self.s.patch(
            f"{BASE}/filter/{cfg['filter']}",
            headers={"X-XSRF-TOKEN": self._xsrf(), "Content-Type": "application/json",
                     "Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                     "Origin": BASE, "Referer": page_url},
            data=json.dumps(body), allow_redirects=False, timeout=30,
        )
        check_response(p, context + " filter PATCH", (200, 302, 303))
        if p.status_code in (302, 303):
            target = urlsplit(urljoin(page_url, p.headers.get("Location", "")))
            expected = urlsplit(page_url)
            if (not p.headers.get("Location") or
                    (target.scheme, target.netloc, target.path.rstrip("/")) !=
                    (expected.scheme, expected.netloc, expected.path.rstrip("/"))):
                raise SimiSourceError(context + ": unexpected filter redirect; "
                                      "refusing an unconfirmed session filter.")
        g = self.s.get(page_url, headers={
            "X-Inertia": "true", "X-Inertia-Version": self.version,
            "X-Inertia-Partial-Component": cfg["component"],
            "X-Inertia-Partial-Data": props}, allow_redirects=False, timeout=30)
        check_response(g, context)
        kind = g.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if kind != "application/json":
            raise SimiSourceError(f"{context}: expected JSON, got {kind or '<missing>'}; "
                                  "not an empty registration month.")
        try:
            page = g.json()
        except ValueError as e:
            raise SimiSourceError(f"{context}: invalid/empty JSON response") from e
        if not isinstance(page, dict) or page.get("component") != cfg["component"]:
            raise SimiSourceError(f"{context}: unexpected Inertia component/page")
        result = page.get("props")
        if not isinstance(result, dict) or any(k not in result for k in props.split(",") if k not in optional):
            raise SimiSourceError(f"{context}: missing requested Inertia props; "
                                  "not an empty registration month.")
        if result.get("errors"):
            raise SimiSourceError(f"{context}: dashboard returned filter errors")
        return result

    def year_partial(self, variant: str, year: int, props: str,
                     engine_types: list | None = None, optional: tuple = ()) -> dict:
        """Filter exactly like the public form (year, registration type and
        optionally engine types — no month keys, SIMI ignores them) and
        return the partial reload of `props`."""
        body = {
            "years": [{"name": year, "value": year}],
            "registration_type": {"name": "Total New Registrations", "value": "new-total"},
            "engine_types": [{"value": o["value"], "name": o["name"]}
                             for o in (engine_types or [])],
        }
        return self._request(variant, body, props,
                             f"[{variant} {year}] SIMI {props}", optional)

    # -- monthly counts per engine type (the supported route) ---------------

    def fetch_year(self, variant: str, year: int) -> dict[int, dict[str, float]]:
        """{month: {column: count}} for every month of `year` the dashboard
        has data for, built from `totalRegistrationsTable` (month totals) and
        the same table once per engine type. Validated against the month
        totals and the year-to-date breakdown before it is returned."""
        key = (variant, year)
        if key in self._years:
            return self._years[key]
        ctx = f"[{variant} {year}]"
        base = self.year_partial(variant, year,
                                 "totalRegistrationsTable,carsByEngineType,engineTypes")
        totals = parse_month_table(base["totalRegistrationsTable"], year, ctx + " month totals")
        ytd = ytd_by_column(base["carsByEngineType"], year, ctx)
        options = base["engineTypes"]
        if (not isinstance(options, list) or not options or
                any(not isinstance(o, dict) or not o.get("value") or not isinstance(o.get("name"), str)
                    for o in options)):
            raise SimiSourceError(f"{ctx}: missing/invalid engineTypes options")
        unknown = [o["name"] for o in options if o["name"] not in LABEL_TO_COL]
        if unknown:
            raise SimiSourceError(f"{ctx}: unmapped engine-type label {unknown[0]!r} "
                                  "— add it to LABEL_TO_COL.")
        per_type = {}
        makes_by_col: dict[str, dict[str, int]] = {}
        why = None            # first reason the brand snapshot cannot be taken
        for opt in options:
            t = self.year_partial(variant, year, "totalRegistrationsTable,carsByMake",
                                  [opt], optional=("carsByMake",))
            per_type[opt["name"]] = parse_month_table(
                t["totalRegistrationsTable"], year, f"{ctx} {opt['name']!r} months")
            if why is None:
                try:
                    got = parse_makes(t.get("carsByMake"), sum(per_type[opt["name"]]),
                                      f"{ctx} {opt['name']!r} makes")
                except SimiSourceError as e:
                    why = str(e)
                else:
                    col = makes_by_col.setdefault(LABEL_TO_COL[opt["name"]], {})
                    for brand, n in got.items():
                        col[brand] = col.get(brand, 0) + n
        months = combine_months(totals, per_type, ytd, ctx)
        self._years[key] = months
        self._snaps[key] = build_snapshot(year, months, makes_by_col, why,
                                          (getattr(self, "page", None) or {})
                                          .get("props", {}).get("environmentDate"))
        return months

    def snapshot(self, variant: str, year: int) -> tuple[dict | None, str | None]:
        """(brand snapshot of the year table, why it is missing). The snapshot
        is only ever built from the same validated fetch as the month counts."""
        self.fetch_year(variant, year)
        return self._snaps.get((variant, year), (None, "not fetched"))

    def fetch_month(self, variant: str, year: int, month: int) -> dict[str, float]:
        """One month's per-column counts ({} if the dashboard has none yet)."""
        return dict(self.fetch_year(variant, year).get(month, {}))

    def ytd_total(self, variant: str, year: int) -> float:
        """Year-to-date total of the (already validated) year table."""
        return sum(sum(cols.values()) for cols in self.fetch_year(variant, year).values())


MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _count(raw, ctx: str, what: str) -> int:
    try:
        n = float(raw) if raw is not None and not isinstance(raw, bool) else math.nan
    except (TypeError, ValueError):
        n = math.nan
    if not math.isfinite(n) or n < 0 or not n.is_integer():
        raise SimiSourceError(f"{ctx}: invalid/missing count for {what}")
    return int(n)


def parse_month_table(table, year: int, ctx: str) -> list[int]:
    """`totalRegistrationsTable` -> 12 monthly counts (Jan..Dec).

    The page lists months up to the current one and the engine-type filtered
    series may stop earlier; months it does not list are zero. The shape is
    checked hard so a renamed field or a changed series cannot pass as zeros.
    """
    if not isinstance(table, dict) or not isinstance(table.get("datasets"), list):
        raise SimiSourceError(f"{ctx}: missing/invalid totalRegistrationsTable")
    if table.get("years") != [year] or len(table["datasets"]) != 1:
        raise SimiSourceError(f"{ctx}: expected exactly the year {year}, got "
                              f"years={table.get('years')!r}")
    ds = table["datasets"][0]
    if not isinstance(ds, dict) or str(ds.get("label")) != str(year) \
            or not isinstance(ds.get("data"), list):
        raise SimiSourceError(f"{ctx}: unexpected dataset for {year}")
    labels = table.get("labels")
    if (not isinstance(labels, list) or len(labels) != len(ds["data"]) or
            labels != MONTH_ABBR[:len(labels)]):
        raise SimiSourceError(f"{ctx}: month labels are not Jan..; the table layout changed")
    counts = [_count(d.get("count") if isinstance(d, dict) else None, ctx,
                     MONTH_ABBR[i]) for i, d in enumerate(ds["data"])]
    totals = table.get("totals")
    if (not isinstance(totals, list) or len(totals) != 1 or not isinstance(totals[0], dict)
            or _count(totals[0].get("count"), ctx, "totals") != sum(counts)):
        raise SimiSourceError(f"{ctx}: table totals do not equal the sum of its months")
    return counts + [0] * (12 - len(counts))


def ytd_by_column(ce, year: int, ctx: str) -> dict[str, int]:
    """carsByEngineType (whole-year filter) -> year-to-date count per column."""
    if not isinstance(ce, dict) or not isinstance(ce.get("datasets"), list) \
            or ce.get("years") != [year]:
        raise SimiSourceError(f"{ctx}: missing/invalid carsByEngineType for {year}")
    out: dict[str, int] = {}
    for ds in ce["datasets"]:
        label = ds.get("label") if isinstance(ds, dict) else None
        col = LABEL_TO_COL.get(label) if isinstance(label, str) else None
        if col is None:
            raise SimiSourceError(f"{ctx}: unmapped engine-type label {label!r} "
                                  "— add it to LABEL_TO_COL.")
        units = ds.get("units")
        if units == []:
            out[col] = out.get(col, 0)
        elif isinstance(units, list) and len(units) == 1 and isinstance(units[0], dict):
            out[col] = out.get(col, 0) + _count(units[0].get("count"), ctx, repr(label))
        else:
            raise SimiSourceError(f"{ctx}: expected one year-to-date count for {label!r}")
    return out


def parse_makes(raw, expect: int, ctx: str) -> dict[str, int]:
    """carsByMake (one year, one engine type) -> {brand: units}. The list must
    be complete: its units have to add up to `expect`, the year-to-date count
    of the same engine type from the month table, or it is no snapshot."""
    if raw is None:
        raise SimiSourceError(f"{ctx}: the dashboard did not serve carsByMake")
    if not isinstance(raw, dict) or not isinstance(raw.get("datasets"), list):
        raise SimiSourceError(f"{ctx}: invalid carsByMake")
    out: dict[str, int] = {}
    for ds in raw["datasets"]:
        units = ds.get("units") if isinstance(ds, dict) else None
        if (not isinstance(ds.get("label") if isinstance(ds, dict) else None, str)
                or not isinstance(units, list) or len(units) != 1
                or not isinstance(units[0], dict)):
            raise SimiSourceError(f"{ctx}: unexpected make row {ds!r:.80}")
        n = _count(units[0].get("count"), ctx, ds["label"])
        brand = market_top.clean(ds["label"])
        if not brand:
            raise SimiSourceError(f"{ctx}: make row without a name")
        if n:
            out[brand] = out.get(brand, 0) + n
    if sum(out.values()) != expect:
        raise SimiSourceError(f"{ctx}: makes add up to {sum(out.values())} but the "
                              f"engine type has {expect} year-to-date; the list is not complete.")
    return out


def iso_date(text) -> str | None:
    """The dashboard's own "dd/mm/yyyy" (`environmentDate`) as yyyy-mm-dd, or
    None when it is not a date."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", text) if isinstance(text, str) else None
    try:
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat() if m else None
    except ValueError:
        return None


def build_snapshot(year: int, months: dict, makes_by_col: dict, why: str | None,
                   environment_date) -> tuple[dict | None, str | None]:
    """One year table -> the brand snapshot (or None and the reason).

    A snapshot is "year to date through month `through`", where `through` is
    the last month the same fetch's month table has data for. Because the
    fetch is only accepted when the month table, the engine-type breakdown and
    (here) the make lists all add up to the same year-to-date, the brands
    can never contain a month the table does not have (no November part-data
    in an October snapshot)."""
    if why:
        return None, why
    if not months:
        return None, "the year has no registrations yet"
    through = max(months)
    monthly = {c: [int(months.get(i, {}).get(c, 0)) for i in range(1, 13)] for c in FUEL_COLS}
    for c in FUEL_COLS:
        if sum(makes_by_col.get(c, {}).values()) != sum(monthly[c]):
            return None, f"{c}: makes add up to {sum(makes_by_col.get(c, {}).values())}, months to {sum(monthly[c])}"
    return {
        "year": year, "through": f"{year}-{through:02d}",
        "environment_date": iso_date(environment_date),
        "monthly": monthly,
        "makes": {c: dict(sorted(makes_by_col.get(c, {}).items())) for c in FUEL_COLS},
    }, None


def combine_months(totals: list[int], per_type: dict[str, list[int]],
                   ytd: dict[str, int], ctx: str) -> dict[int, dict[str, float]]:
    """Add the engine types up per column and prove the result consistent."""
    cols_by_month: dict[int, dict[str, float]] = {}
    sums = {c: [0] * 12 for c in set(LABEL_TO_COL.values())}
    for name, series in per_type.items():
        col = LABEL_TO_COL[name]
        for i, n in enumerate(series):
            sums[col][i] += n
    for i in range(12):
        fuel_total = sum(v[i] for v in sums.values())
        if fuel_total != totals[i]:
            raise SimiSourceError(
                f"{ctx} {MONTH_ABBR[i]}: engine types add up to {fuel_total} but the "
                f"month total is {totals[i]}; refusing to guess the difference.")
    for col, series in sums.items():
        if sum(series) != ytd.get(col, 0):
            raise SimiSourceError(
                f"{ctx}: {col} months add up to {sum(series)} but the year-to-date "
                f"breakdown says {ytd.get(col, 0)}.")
    if sum(totals) != sum(ytd.values()):
        raise SimiSourceError(f"{ctx}: months add up to {sum(totals)} but the "
                              f"year-to-date total is {sum(ytd.values())}.")
    for i in range(12):
        if totals[i]:
            cols_by_month[i + 1] = {c: float(v[i]) for c, v in sums.items() if v[i]}
    return cols_by_month


def row_from_cols(variant: str, period: str, cols: dict[str, float]) -> dict | None:
    total = sum(cols.values())
    if total == 0.0:
        return None
    return {
        "period": period, "time_interval": "monthly", "variant": variant, "source": SOURCE,
        "BEV": cols.get("BEV", 0.0), "PHEV": cols.get("PHEV", 0.0), "HEV": cols.get("HEV", 0.0),
        "PETROL": cols.get("PETROL", 0.0), "DIESEL": cols.get("DIESEL", 0.0),
        "FLEXFUEL": cols.get("FLEXFUEL", 0.0), "OTHERS": cols.get("OTHERS", 0.0),
        "TOTAL": total, "notes": "",
    }


FUEL_COLS = ["BEV", "PHEV", "HEV", "PETROL", "DIESEL", "FLEXFUEL", "OTHERS"]

# Guard thresholds (see check_rows).
REVISION_LIMIT = 0.5          # relative change of an existing cell
REVISION_MIN_ABS = 10         # ...and at least this many units (small buses/HDV cells)
REPEAT_MIN_TOTAL = 20         # identical fuel vectors only count above this month total
YOY_MIN_PRIOR = 100           # prior-year month needs this many units to be compared
YOY_BOUNDS = (0.1, 5.0)       # allowed month / same-month-last-year ratio


class FetchGuardError(RuntimeError):
    """A fetched value failed a plausibility guard; nothing is written."""


def _num(x) -> float:
    return float(x) if x not in (None, "") else 0.0


def read_existing(csv_path: str) -> dict:
    existing: dict = {}
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                # Normalise: older rows may lack FLEXFUEL — fill missing keys.
                for col in CSV_COLUMNS:
                    row.setdefault(col, "")
                existing[(row["period"], row["variant"])] = {k: row[k] for k in CSV_COLUMNS}
    return existing


def check_rows(variant: str, new_rows: dict, existing: dict, ytd_totals: dict | None = None,
               force: bool = False) -> None:
    """Refuse implausible fetched rows before any file is written.

    `ytd_totals` maps a year ("2026") to the dashboard's year-to-date total for
    this variant.

    Structural (never forced) — these are the signatures of the 2026-11
    year-to-date overwrite:
      * two months of one run with the same non-trivial fuel vector,
      * a month whose total reaches the year-to-date total although other
        months of that year are already known (a month can only equal the YTD
        in the first month of a year).
    Soft (override with --force):
      * an existing cell revised by more than 50 % (and by >= 10 units),
      * a month total outside 0.1x..5x of the same month a year earlier
        (only when that month had >= 100 registrations).
    """
    problems: list[str] = []
    hard: list[str] = []
    seen: dict = {}
    for (period, _), row in sorted(new_rows.items()):
        vec = tuple(_num(row[c]) for c in FUEL_COLS)
        total = _num(row["TOTAL"])
        if total >= REPEAT_MIN_TOTAL and any(vec):
            if vec in seen:
                hard.append(f"{variant} {period} has exactly the same fuel split as "
                            f"{seen[vec]} — the month filter did not isolate a month")
            seen.setdefault(vec, period)
        ytd = (ytd_totals or {}).get(period[:4])
        others = any(_num(r["TOTAL"]) > 0 for (q, v), r in
                     list(existing.items()) + list(new_rows.items())
                     if v == variant and q[:4] == period[:4] and q != period)
        if ytd is not None and others and total >= ytd:
            hard.append(f"{variant} {period}: month total {total:.0f} is not below the "
                        f"year-to-date total {ytd:.0f}")
    for (period, _), new in sorted(new_rows.items()):
        old = existing.get((period, variant))
        if old is not None:
            for col in FUEL_COLS + ["TOTAL"]:
                o, n = _num(old.get(col)), _num(new[col])
                if o > 0 and abs(n - o) >= REVISION_MIN_ABS and abs(n - o) / o > REVISION_LIMIT:
                    problems.append(f"{variant} {period} {col}: existing={o:.0f}, new={n:.0f} "
                                    f"— revision of more than {REVISION_LIMIT:.0%}")
        prior = existing.get((f"{int(period[:4]) - 1}-{period[5:]}", variant))
        if prior is not None and _num(prior["TOTAL"]) >= YOY_MIN_PRIOR:
            ratio = _num(new["TOTAL"]) / _num(prior["TOTAL"])
            if not YOY_BOUNDS[0] <= ratio <= YOY_BOUNDS[1]:
                problems.append(f"{variant} {period}: total {_num(new['TOTAL']):.0f} is "
                                f"{ratio:.2f}x the same month a year earlier "
                                f"({_num(prior['TOTAL']):.0f}); allowed {YOY_BOUNDS[0]}x..{YOY_BOUNDS[1]}x")
    if hard:
        raise FetchGuardError("; ".join(hard) + ". Nothing was written.")
    if problems and not force:
        raise FetchGuardError("; ".join(problems) + ". Nothing was written; check the "
                              "source and re-run with --force only if the change is real.")
    for msg in problems:
        print(f"  WARNING (forced) {msg}")


def upsert_csv(csv_path: str, new_rows: dict) -> tuple[int, int]:
    existing = read_existing(csv_path)

    added = updated = 0
    for key, new_row in sorted(new_rows.items()):
        if key not in existing:
            existing[key] = new_row
            added += 1
            print(f"  + {key[1]} {key[0]}")
        else:
            old = existing[key]
            if not new_row.get("notes"):
                new_row["notes"] = old.get("notes", "")
            existing[key] = {**old, **new_row}
            updated += 1

    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for key in sorted(existing.keys(), key=lambda k: (k[1], k[0])):
            writer.writerow(existing[key])
    return added, updated


def previous_month() -> tuple[int, int]:
    t = date.today()
    return (t.year - 1, 12) if t.month == 1 else (t.year, t.month - 1)


def month_range(start: tuple[int, int], end: tuple[int, int]):
    y, m = start
    while (y, m) <= end:
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def csv_has_period(csv_path: str, period: str, variant: str) -> bool:
    if not os.path.exists(csv_path):
        return False
    with open(csv_path, newline="", encoding="utf-8") as f:
        return any(r["period"] == period and r["variant"] == variant for r in csv.DictReader(f))


# ---------------------------------------------------------------------------
# Top makes (market/ireland_top.json) from year-to-date snapshots
# ---------------------------------------------------------------------------
#
# SIMI stopped applying month filters (2026-11), so the dashboard can only rank
# makes (carsByMake) for a whole year to date, never for a single month. Every
# fetch therefore stores the complete year-to-date make list of each class —
# one carsByMake answer per engine type, requested together with the month
# table, so it costs no extra request — as a SNAPSHOT in
# market/ireland_snapshots.json, keyed by the month it runs through:
#
#   snapshot "2026-10" = Jan..Oct 2026 per class and make, plus the monthly
#                        class series of the very same fetch.
#
# `through` is the last month of that fetch's month table, and the fetch is
# only accepted when the makes, the month table and the engine-type breakdown
# add up to the same year to date — so a snapshot never contains part-data of
# the month after `through`. Make counts of month M are the difference of the
# snapshots M and M-1 (January: the snapshot itself). They are accepted only
# when, in every ranked class, the makes add up EXACTLY to that class's month
# total of the month table; SIMI restates earlier months now and then, and
# then the difference contains the restatement — the month is recorded as
# "underivable" and the existing top list is left alone (no guessing).
# Accepted months are appended to market/ireland_months.json (the month store
# every `*_months.json` fetcher uses) and market/ireland_top.json is rebuilt
# from it. The store is seeded once from the existing top list, whose older
# months only carry their top ten makes + the rest, and which is reproduced
# exactly before anything is added. The dashboard has no month-level models,
# so months derived this way have none and the twelve-month model ranking is
# left out until every month of its window has them.

TOP_SLUG = "ireland"
TOP_UNIT = "registrations (SIMI make as shown on stats.simi.ie)"
TOP_CLASSES = ("BEV", "PHEV", "HEV", "PETROL", "DIESEL")
SNAPSHOT_KEEP = 15            # newest snapshot months kept in the file


def snapshots_path() -> Path:
    return market_top.MARKET_DIR / f"{TOP_SLUG}_snapshots.json"


def months_path() -> Path:
    return market_top.MARKET_DIR / f"{TOP_SLUG}_months.json"


def top_path() -> Path:
    return market_top.MARKET_DIR / f"{TOP_SLUG}_top.json"


class TopDeriveError(RuntimeError):
    """A month's make counts cannot be derived exactly from the snapshots."""


def load_snapshots() -> dict:
    try:
        doc = json.loads(snapshots_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    doc.setdefault("snapshots", {})
    doc.setdefault("underivable", {})
    return doc


def save_snapshots(doc: dict) -> bool:
    """Write the file (newest SNAPSHOT_KEEP months, one month per line, byte
    stable). True if it changed."""
    keep = sorted(doc["snapshots"])[-SNAPSHOT_KEEP:]
    def line(v) -> str:
        return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    head = json.dumps({"country": "Ireland", "source": SOURCE,
                 "note": "generated by the fetcher (scripts/fetch_ireland.py) \u2014 complete "
                         "year-to-date make counts per class, one snapshot per month they run "
                         "through, never hand-edit"},
                      ensure_ascii=False, separators=(",", ":"))[:-1]
    text = "%s,\"snapshots\":{%s},\"underivable\":%s}\n" % (
        head, ",\n".join(f"{line(k)}:{line(doc['snapshots'][k])}" for k in keep),
        line(dict(sorted(doc["underivable"].items()))))
    path = snapshots_path()
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def record_snapshots(client: "SimiClient", today: date | None = None) -> None:
    """Store the snapshot of every variant-year this run fetched (the newest
    snapshot of a `through` month wins — it carries SIMI's latest restatements;
    a month's snapshot stops changing once the next month is published)."""
    today = today or date.today()
    doc = load_snapshots()
    for (variant, year), (snap, why) in sorted(client._snaps.items()):
        if year < today.year - 1:
            continue                    # an old backfill year, not a live snapshot
        if snap is None:
            print(f"[{variant} {year}] no brand snapshot: {why}")
            continue
        entry = doc["snapshots"].setdefault(snap["through"], {})
        body = {k: v for k, v in snap.items() if k not in ("year", "through")}
        old = entry.get(variant) or {}
        same = all(old.get(k) == v for k, v in body.items())
        entry[variant] = {"taken": old["taken"] if same else today.isoformat(), **body}
        print(f"[{variant} {year}] brand snapshot through {snap['through']} "
              f"({'unchanged' if same else 'stored'})")
    if save_snapshots(doc):
        print(f"market/{snapshots_path().name}: updated")


def derive_month_makes(prev: dict | None, cur: dict, period: str) -> tuple[dict, int]:
    """({(class, brand, ""): units}, month total) of `period`: the difference
    of the snapshot through `period` (`cur`) and the one before (`prev`; none
    needed in January). Raises TopDeriveError unless every ranked class adds
    up exactly to its month total in `cur`'s own month table."""
    y, m = map(int, period.split("-"))
    if cur.get("through") != period or cur.get("year") != y:
        raise TopDeriveError(f"snapshot runs through {cur.get('through')}, not {period}")
    if m > 1:
        want = f"{y}-{m - 1:02d}"
        if not prev or prev.get("through") != want:
            raise TopDeriveError(f"no snapshot through {want} to subtract")
    else:
        prev = None
    units: dict = {}
    for cls in TOP_CLASSES:
        expected = cur["monthly"][cls][m - 1]
        now, before = cur["makes"].get(cls, {}), (prev or {}).get("makes", {}).get(cls, {})
        listed = 0
        for brand in sorted(set(now) | set(before)):
            d = now.get(brand, 0) - before.get(brand, 0)
            if d < 0:
                raise TopDeriveError(f"{cls} {brand}: year to date fell by {-d} between the "
                                     "snapshots (SIMI restated earlier months)")
            if d:
                units[(cls, brand, "")] = d
                listed += d
        if listed != expected:
            drift = (sum(cur["monthly"][cls][:m - 1]) - sum(prev["monthly"][cls][:m - 1])
                     if prev else 0)
            raise TopDeriveError(
                f"{cls}: the makes add up to {listed} but the month total is {expected} "
                f"(residual {listed - expected:+d}; months before {period} changed by "
                f"{drift:+d} since the previous snapshot)")
    return units, sum(cur["monthly"][c][m - 1] for c in FUEL_COLS)


def months_from_top(doc: dict, kind: str) -> dict:
    """{period: ({(class, brand, model): n}, total)} of an existing top file's
    single months — `kind` "make" rows (top-ten makes + the rest) or "model"
    rows — refusing the file unless every month rebuilds to exactly what it
    shows (historical entries must survive byte for byte)."""
    out = {}
    for m in doc.get("months") or []:
        units: dict = {}
        shown: dict = {}
        for cls, v in (m.get("classes") or {}).items():
            rows = v.get("brands" if kind == "make" else "models") or []
            for r in rows:
                units[(cls, r["brand"], r.get("model", ""))] = r["units"]
            if v["units"] > sum(r["units"] for r in rows):
                units[(cls, market_top.REST, "")] = v["units"] - sum(r["units"] for r in rows)
            shown[cls] = {k: x for k, x in v.items()
                          if (k != "models") == (kind == "make") or k in ("units", "share_of_market")}
        rebuilt = market_top._classes(units, m["total_registrations"],
                                      market_top.TOP_BRANDS_MONTH, market_top.TOP_MODELS_MONTH)
        if {c: {k: x for k, x in v.items() if k in shown[c]} for c, v in rebuilt.items()} != shown:
            raise RuntimeError(f"cannot reproduce the {kind} rows of {m['period']} in the "
                               "existing top file from themselves; refusing to rebuild it")
        out[m["period"]] = (units, m["total_registrations"])
    return out


def top_attempt_needed(prev_period: str) -> bool:
    """Is a top-list update for `prev_period` worth any request? Not when the
    list is current, when that month was recorded as underivable, or when the
    snapshot before it does not exist (the difference could never be taken)."""
    if market_top.top_is_current(top_path(), prev_period):
        return False
    doc = load_snapshots()
    if prev_period in doc["underivable"]:
        return False
    y, m = map(int, prev_period.split("-"))
    return m == 1 or "Whole" in doc["snapshots"].get(f"{y}-{m - 1:02d}", {})


def refresh_top(client: "SimiClient") -> None:
    """Add the newest month's make ranking to the top list (see above)."""
    csv_path = VARIANT_CONFIG["Whole"]["csv"]
    with open(csv_path, newline="", encoding="utf-8") as f:
        have = sorted(r["period"] for r in csv.DictReader(f)
                      if r.get("variant", "Whole") == "Whole")
    target = have[-1]
    ty, tm = map(int, target.split("-"))
    if market_top.top_is_current(top_path(), target):
        print(f"{top_path().name}: already current for {target}")
        return
    doc = load_snapshots()
    if target in doc["underivable"]:
        print(f"{top_path().name}: {target} was recorded as underivable "
              f"({doc['underivable'][target]}); leaving the list alone")
        return
    cur, why = client.snapshot("Whole", ty)
    if cur is None:
        raise RuntimeError(f"no brand snapshot for {ty}: {why}")
    prev = doc["snapshots"].get(f"{ty}-{tm - 1:02d}" if tm > 1 else "", {}).get("Whole")
    if prev:
        prev = {"year": ty, "through": f"{ty}-{tm - 1:02d}", **prev}
    elif tm > 1:
        doc["underivable"][target] = (f"no snapshot through {ty}-{tm - 1:02d}: this month's makes "
                                      "cannot be separated from the year to date")
        save_snapshots(doc)
        print(f"{top_path().name}: {target} not derivable, {doc['underivable'][target]}")
        return
    try:
        units, total = derive_month_makes(prev, cur, target)
    except TopDeriveError as e:
        doc["underivable"][target] = str(e)
        save_snapshots(doc)
        raise RuntimeError(f"make ranking of {target} not derivable, existing list kept: {e}")
    if total != sum(client.fetch_month("Whole", ty, tm).values()):
        raise RuntimeError(f"{target}: month total of the snapshot differs from the CSV fetch")
    try:
        old_top = json.loads(top_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old_top = {}
    store = months_path()
    monthly = market_top.load_store(store)
    if not monthly:
        monthly = months_from_top(old_top, "make")
    models = months_from_top(old_top, "model")      # months already in the file, as shown
    monthly[target] = (units, total)
    market_top.save_store(store, monthly, "Ireland", SOURCE)
    top = market_top.build_top_monthly("Ireland", SOURCE, target, monthly, TOP_UNIT)
    window = [p for p in market_top.month_window(target) if p in monthly]
    with_models = {p: models[p] for p in window if p in models}
    if with_models:
        market_top.splice_models(top, market_top.build_top_monthly(
            "Ireland", SOURCE, target, with_models, TOP_UNIT))
    if len(with_models) < len(window):
        # The dashboard has no month-level models, so a month derived from
        # snapshots has none: a twelve-month model ranking would be a partial one.
        for v in top["classes"].values():
            v["models"] = []
    path = top_path()
    market_top.report(top, path, market_top.write_top(top, path))


def refresh_brands(client: "SimiClient", want_top: bool) -> None:
    """Snapshots of what this run fetched, then (if wanted) the top list."""
    if want_top:
        client.fetch_year("Whole", previous_month()[0])      # cached if already fetched
    record_snapshots(client)
    if want_top:
        refresh_top(client)


def collect_variant(client: "SimiClient", variant: str, start, end) -> tuple[dict, dict]:
    """(new rows, {year: YTD total}) for one variant; touches no file."""
    print(f"[{variant}] fetching {start[0]}-{start[1]:02d} .. {end[0]}-{end[1]:02d}")
    new_rows: dict = {}
    ytd: dict = {}
    for y, mo in month_range(start, end):
        cols = client.fetch_month(variant, y, mo)
        row = row_from_cols(variant, f"{y}-{mo:02d}", cols)
        if row is None:
            continue
        new_rows[(f"{y}-{mo:02d}", variant)] = row
        ytd[str(y)] = client.ytd_total(variant, y)
    return new_rows, ytd


def run_variant(client: "SimiClient", variant: str, start, end, force: bool = False) -> None:
    cfg = VARIANT_CONFIG[variant]
    new_rows, ytd = collect_variant(client, variant, start, end)
    if not new_rows:
        print(f"[{variant}] no non-zero months fetched.")
        return
    check_rows(variant, new_rows, read_existing(cfg["csv"]), ytd, force)
    added, updated = upsert_csv(cfg["csv"], new_rows)
    print(f"[{variant}] {added} added, {updated} updated -> {cfg['csv']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=["whole", "vans", "hdv", "buses", "all"],
                    default="all", help="Which slice to fetch (default: all).")
    ap.add_argument("--months", type=int, default=4,
                    help="Trailing window of recent months to (re)fetch (default 4).")
    ap.add_argument("--since", type=str, default=None,
                    help="Backfill start 'YYYY-MM' (fetch through latest). Overrides --months.")
    ap.add_argument("--force", action="store_true",
                    help="Skip the 'previous month already present' early-exit and allow "
                         "the soft guards (>50%% revision, implausible vs last year).")
    ap.add_argument("--probe", action="store_true",
                    help="Bootstrap only: log the dashboard props (probe_props) and exit.")
    args = ap.parse_args()
    if args.probe:
        probe_bundle(SimiClient())
        return

    aliases = {"whole": "Whole", "vans": "Vans", "hdv": "HDV", "buses": "Buses"}
    targets = list(aliases.values()) if args.variant == "all" else [aliases[args.variant]]

    py, pm = previous_month()
    prev_period = f"{py}-{pm:02d}"
    end = (py, pm)

    if args.since:
        m = re.match(r"(\d{4})-(\d{2})$", args.since)
        if not m:
            sys.exit("--since must be YYYY-MM")
        start = (int(m.group(1)), int(m.group(2)))
    else:
        total = py * 12 + (pm - 1) - (args.months - 1)
        start = (total // 12, total % 12 + 1)

    # Per-variant early-exit (skip variants already current), unless --since/--force.
    if not args.since and not args.force:
        pending = [v for v in targets
                   if not csv_has_period(VARIANT_CONFIG[v]["csv"], prev_period, v)]
        for v in [v for v in targets if v not in pending]:
            print(f"[{v}] CSV already has {prev_period}; skipping.")
        targets = pending
    top_stale = top_attempt_needed(prev_period)
    if not targets and not top_stale:
        print("All requested variants are current; nothing to do.")
        return

    client = SimiClient()
    client.bootstrap()
    print(f"Inertia version {client.version}")
    # Collect and check every variant first, write only when all are plausible.
    collected = {}
    for variant in targets:
        new_rows, ytd = collect_variant(client, variant, start, end)
        if new_rows:
            check_rows(variant, new_rows, read_existing(VARIANT_CONFIG[variant]["csv"]),
                       ytd, args.force)
            collected[variant] = new_rows
        else:
            print(f"[{variant}] no non-zero months fetched.")
    for variant, new_rows in collected.items():
        cfg = VARIANT_CONFIG[variant]
        added, updated = upsert_csv(cfg["csv"], new_rows)
        print(f"[{variant}] {added} added, {updated} updated -> {cfg['csv']}")
    # Brand snapshots of everything fetched; the top list when Whole is new or
    # the list is behind and a month can still be derived.
    market_top.guarded(refresh_brands, client, "Whole" in targets or top_stale)


if __name__ == "__main__":
    main()
