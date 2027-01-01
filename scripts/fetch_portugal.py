#!/usr/bin/env python3
"""
Fetch Portugal new registration data from ACAP's public data backend
(motordata.pt / autoinforma) and upsert per-variant CSVs.

Usage
-----
    python scripts/fetch_portugal.py [--variant {whole,vans,hdv,buses,all}] [--force]

Output files (one per motordata vehicle-category; same POST flow, different cat)
-------------------------------------------------------------------------------
    data/Portugal.csv         <- Whole  Ligeiros de Passageiros (M1)        cat 0
    data/Portugal_Vans.csv    <- Vans   Ligeiros de Mercadorias (N1 <=3.5t) cat 1
    data/Portugal_HDV.csv     <- HDV    Pesados de Mercadorias (N2/N3 >3.5t) cat 3
    data/Portugal_Buses.csv   <- Buses  Pesados de Passageiros (M2/M3)      cat 2

Note: motordata exposes only the CURRENT calendar year (no year param), so the
commercial variants start thin (2025/2026) and accumulate over time. They are
fetched/committed but not auto-rendered on schedule (see
.github/workflows/fetch-portugal.yml).

Sources
-------
ACAP (Associação Automóvel de Portugal) publishes registrations on the 1st of
each month from ~17:00 Lisbon time. Its public "Dados" page
(https://www.acap.pt/pt/estatisticas/dados) embeds a motordata.pt chart whose
data comes from a POST endpoint:

    POST https://motordata.pt/autoinforma/chartdata_novo.php
    body: list_catveiculo=0          (0 = LIGEIROS DE PASSAGEIROS / passenger cars)
          list_combustivel=<code>    (single fuel code; see PT_FUEL below)
    -> JSON { thisyear:[Jan..latest], lastyear:[same months prior year], result_table:[...] }

`thisyear` is the monthly series for the CURRENT calendar year (only published
months; e.g. in late May it is [Jan,Feb,Mar,Apr]). There is NO year parameter —
the endpoint returns one running year, and the answer does not say which one
(see the year-boundary note). So this fetcher maintains that year's months; older
history stays in the committed CSV.

Fuel code -> canonical column:
    BEV     <- 7  Elétrico (BEV)
    PHEV    <- 14 PHEV/Gasolina + 15 PHEV/Gasóleo
    HEV     <- 17 HEV/Gasolina  + 18 HEV/Gasóleo
    PETROL  <- 1  Gasolina
    DIESEL  <- 2  Gasóleo
    TOTAL   <- all-fuels query (empty list_combustivel) — authoritative
    OTHERS  <- TOTAL − (BEV+PHEV+HEV+PETROL+DIESEL)   [catches GNC/GPL/GNL/H2 and
               any fuel codes NOT shown in the dropdown — the dropdown is
               incomplete, e.g. codes 20/23 exist but aren't listed, so summing
               named "other" codes undercounts; the residual is exact: checked
               2026-04 OTHERS = 21595 − 19977 = 1618]
    FLEXFUEL <- (always empty — Portugal does not report ethanol/flexfuel)

Vehicle categories also exposed (out of scope; passenger cars only for now):
    0 Ligeiros passageiros | 1 Ligeiros mercadorias (Vans) |
    2 Pesados passageiros (Buses) | 3 Pesados mercadorias (HDV >3.5t goods).

Year boundary: the endpoint does not roll over on Jan 1. On 2027-01-01 it still
answered with January to December 2026, and stamping that with the calendar year
wrote twelve 2027 months. `series_year()` therefore reads the year off the number
of months: more months than the calendar year has had can only be last year's.
ACAP restates a month by roughly 10 % after its first release, and December can
only be re-read until the endpoint rolls over, so January runs never early-exit.
The committed CSV is the record; do not patch history from a spreadsheet.

Top brands (market/portugal_top.json)
-------------------------------------
The same endpoint also returns, per fuel code, a brand table (`result_table`:
`Marca`, `Mensal` = the latest published month, `Acumulado` = January to that
month). Summed over all brands they equal the fuel's monthly / year-to-date
series exactly, so the brand tables are checked against them on every run. Each
run therefore keeps a brands-only top file (the source has no models) current
for Whole, in the classes the CSV splits (BEV / PHEV = codes 14+15 / HEV =
17+18): the headline is ACAP's own January-to-date ranking (`Acumulado`), the
single months come from `Mensal` and accumulate in the month store
market/portugal_months.json — motordata never returns an earlier month, so the
picker grows by one month per publication. The headline restarts every January.
--no-top skips it.

See docs/architecture/16-source-portugal.md for the full playbook.
"""
import argparse
import csv
import os
import sys
from datetime import date
from pathlib import Path

import requests
import http_retry  # shared retry/backoff, scripts/http_retry.py

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_top  # noqa: E402

CHART_URL = "https://motordata.pt/autoinforma/chartdata_novo.php"
CHART_REFERER = "https://motordata.pt/autoinforma/charts1t.php"
SOURCE = "ACAP"

# Variant -> motordata vehicle-category code (list_catveiculo) + CSV.
#   0 Ligeiros Passageiros (M1) | 1 Ligeiros Mercadorias (N1, Vans) |
#   2 Pesados Passageiros (M2/M3, Buses) | 3 Pesados Mercadorias (N2/N3 >3.5t, HDV)
VARIANT_CONFIG = {
    "Whole": {"cat": "0", "csv": "data/Portugal.csv"},
    "Vans":  {"cat": "1", "csv": "data/Portugal_Vans.csv"},
    "HDV":   {"cat": "3", "csv": "data/Portugal_HDV.csv"},
    "Buses": {"cat": "2", "csv": "data/Portugal_Buses.csv"},
}

# Core fuel code -> canonical column. OTHERS is computed as a residual against
# the all-fuels TOTAL (the dropdown's fuel list is incomplete, so enumerating
# "other" codes would undercount).
PT_CORE_FUEL = {
    "7": "BEV",
    "14": "PHEV", "15": "PHEV",
    "17": "HEV", "18": "HEV",
    "1": "PETROL", "2": "DIESEL",
}

# Fuel codes that make a ranked class: the CSV's own BEV / PHEV / HEV / petrol /
# diesel split (OTHERS is a residual, so it has no brand table to rank).
PT_TOP_CLASS = PT_CORE_FUEL
TOP_PATH = market_top.MARKET_DIR / "portugal_top.json"
STORE_PATH = market_top.MARKET_DIR / "portugal_months.json"
TOP_SOURCE = "ACAP (motordata)"
TOP_UNIT = ("registrations (brand = ACAP / motordata 'Marca'; the source "
            "publishes brands only, no models)")

CSV_COLUMNS = [
    "period", "time_interval", "variant", "source",
    "BEV", "PHEV", "HEV", "PETROL", "DIESEL", "FLEXFUEL",
    "OTHERS", "TOTAL", "notes",
]


def _num(v) -> float:
    return float(str(v).replace(".", "").replace(",", ".") or 0)


def fetch_chart(session: requests.Session, cat: str, fuel_code: str) -> dict:
    """The endpoint's whole answer for one (vehicle category, fuel): the current
    year's monthly series (`thisyear`) and the brand table (`result_table`)."""
    r = session.post(
        CHART_URL,
        headers={"Referer": CHART_REFERER, "X-Requested-With": "XMLHttpRequest"},
        data={"list_catveiculo": cat, "list_combustivel": fuel_code},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def fetch_fuel_series(session: requests.Session, cat: str, fuel_code: str) -> list[float]:
    """Current year's monthly series for one (vehicle category, fuel). Index 0 = January."""
    return [_num(v) for v in fetch_chart(session, cat, fuel_code).get("thisyear", [])]


def series_year(totals: list[float], today: date) -> tuple[int, int]:
    """(year, number of complete months) of a `thisyear` series.

    The endpoint names no year and keeps serving the old one into January, so
    the calendar year alone is not enough: a series with more months than the
    calendar year has had so far is last year's. A value for the running month
    itself is incomplete and not counted."""
    n = len(totals)
    while n and not totals[n - 1]:
        n -= 1                      # zero-padded future months
    if n > 12:
        raise RuntimeError(f"motordata returned {n} months for one year")
    if n > today.month:
        return today.year - 1, n
    return today.year, min(n, today.month - 1)


def collect_brands(session: requests.Session, today: date) -> dict | None:
    """Brand counts of the newest published month and of the year to date, for
    Whole (cat 0): {'period', 'months', 'ytd_total', 'month_total', 'ytd': {(class,
    brand, ""): n}, 'month': {...}}. None before the year's first month is out.
    Every class is checked against its fuel series: the brand table must add up
    to it exactly, else a brand is missing and the ranking would lie."""
    total = fetch_chart(session, "0", "")
    series = [_num(v) for v in total.get("thisyear", [])]
    year, n = series_year(series, today)
    if not n:
        return None
    if any(series[n:]):
        print("Top brands: motordata already counts the running month; left as they are.")
        return None
    series = series[:n]
    ytd: dict = {}
    month: dict = {}
    for code, cls in PT_TOP_CLASS.items():
        chart = fetch_chart(session, "0", code)
        fuel = [_num(v) for v in chart.get("thisyear", [])][:n]
        got_m = got_y = 0.0
        for row in chart.get("result_table", []):
            brand = market_top.clean(row.get("Marca"))
            m, y = int(_num(row.get("Mensal"))), int(_num(row.get("Acumulado")))
            if not brand:
                continue
            key = (cls, brand, "")
            month[key] = month.get(key, 0) + m
            ytd[key] = ytd.get(key, 0) + y
            got_m, got_y = got_m + m, got_y + y
        if len(fuel) != len(series) or got_m != (fuel[-1] if fuel else 0) or got_y != sum(fuel):
            raise RuntimeError(
                f"fuel {code} ({cls}): brand table adds up to {got_m:g} / {got_y:g}, "
                f"the series says {fuel[-1] if fuel else 0:g} / {sum(fuel):g}")
    return {"period": f"{year}-{n:02d}", "months": n, "year": year,
            "ytd_total": int(sum(series)), "month_total": int(series[-1]),
            "ytd": ytd, "month": month}


def build_top_portugal(coll: dict, stored: dict) -> dict:
    """Monthly view from the month store (`stored` already holds the newest
    month), headline = ACAP's year-to-date ranking."""
    target = coll["period"]
    top = market_top.build_top_monthly("Portugal", TOP_SOURCE, target, stored, TOP_UNIT)
    head = market_top.build_top("Portugal", TOP_SOURCE, target, coll["ytd"],
                                coll["ytd_total"], TOP_UNIT)
    top["classes"], top["total_registrations"] = head["classes"], coll["ytd_total"]
    top["window"] = {"from": f"{coll['year']}-01", "to": target, "months": coll["months"]}
    return top


def refresh_top(session: requests.Session | None = None) -> None:
    """Re-read the brand tables (9 requests), put the newest month into the
    month store and rebuild market/portugal_top.json. Runs every real run: the
    file is only rewritten when ACAP's numbers moved (they revise a little)."""
    session = session or make_session()
    coll = collect_brands(session, date.today())
    if coll is None:
        print("Top brands: motordata has no month of this year yet.")
        return
    market_top.check_scope({coll["period"]: coll["month_total"]},
                           market_top.csv_totals(VARIANT_CONFIG["Whole"]["csv"]),
                           warn=0.01, abort=0.05)
    stored = market_top.load_store(STORE_PATH)
    stored[coll["period"]] = (coll["month"], coll["month_total"])
    market_top.save_store(STORE_PATH, stored, "Portugal", TOP_SOURCE)
    top = build_top_portugal(coll, stored)
    market_top.report(top, TOP_PATH, market_top.write_top(top, TOP_PATH))


def make_session() -> requests.Session:
    session = http_retry.mount(requests.Session())
    session.headers.update({"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
    return session


def fetch_motordata(cat: str, today: date | None = None) -> dict:
    """Build {period: {col: value, 'TOTAL': t}} for the year motordata serves."""
    session = make_session()

    # All-fuels total (empty fuel filter) — authoritative monthly TOTAL.
    total_series = fetch_fuel_series(session, cat, "")
    year, n_months = series_year(total_series, today or date.today())
    total_series = total_series[:n_months]

    # month index -> {core col: value}
    by_month: dict[int, dict[str, float]] = {}
    for fuel_code, col in PT_CORE_FUEL.items():
        series = fetch_fuel_series(session, cat, fuel_code)
        for i, val in enumerate(series):
            by_month.setdefault(i, {}).setdefault(col, 0.0)
            by_month[i][col] += val

    out: dict[str, dict[str, float]] = {}
    for i, total in enumerate(total_series):
        cols = by_month.get(i, {})
        core = sum(cols.values())
        # OTHERS is computed exactly once, here, as the residual against the
        # all-fuels TOTAL. to_rows() below only reads it back via cols.get() —
        # do not add a second OTHERS fallback anywhere else, or a fuel this
        # residual already accounts for could get double-counted/duplicated.
        # See docs/architecture/16-source-portugal.md §3b (issue #436).
        cols["OTHERS"] = max(0.0, total - core)
        cols["TOTAL"] = total
        out[f"{year}-{i + 1:02d}"] = cols
    return out


def to_rows(parsed: dict, variant: str) -> dict:
    rows: dict = {}
    for period, cols in parsed.items():
        total = cols.get("TOTAL", "")
        total_num = float(total) if total not in ("", None) else 0.0
        if total_num == 0.0:
            continue
        rows[(period, variant)] = {
            "period": period, "time_interval": "monthly", "variant": variant, "source": SOURCE,
            "BEV": cols.get("BEV", 0.0),
            "PHEV": cols.get("PHEV", 0.0),
            "HEV": cols.get("HEV", 0.0),
            "PETROL": cols.get("PETROL", 0.0),
            "DIESEL": cols.get("DIESEL", 0.0),
            "FLEXFUEL": "",  # Portugal never reports ethanol/flexfuel
            "OTHERS": cols.get("OTHERS", 0.0),
            "TOTAL": total,
            "notes": "",
        }
    return rows


def upsert_csv(csv_path: str, new_rows: dict) -> tuple[int, int]:
    existing: dict = {}
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                for c in CSV_COLUMNS:
                    row.setdefault(c, "")
                existing[(row["period"], row["variant"])] = {k: row[k] for k in CSV_COLUMNS}

    added = updated = 0
    for key, new_row in sorted(new_rows.items()):
        if key not in existing:
            existing[key] = new_row
            added += 1
            print(f"  + {key[1]} {key[0]}")
        else:
            old = existing[key]
            for c in ["BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS"]:
                ov = float(old.get(c) or 0)
                nv = float(new_row[c] or 0)
                if ov > 100 and abs(nv - ov) / ov > 0.5:
                    print(f"  WARNING {key[1]} {key[0]} {c}: existing={ov:.0f}, new={nv:.0f} "
                          f"— diff >50%, please verify")
            if not new_row.get("notes"):
                new_row["notes"] = old.get("notes", "")
            existing[key] = {**old, **new_row}
            updated += 1

    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for key in sorted(existing.keys(), key=lambda k: (k[1], k[0])):
            w.writerow(existing[key])
    return added, updated


def previous_month_period() -> str:
    t = date.today()
    if t.month == 1:
        return f"{t.year - 1}-12"
    return f"{t.year}-{t.month - 1:02d}"


def csv_has_period(csv_path: str, period: str, variant: str) -> bool:
    if not os.path.exists(csv_path):
        return False
    with open(csv_path, newline="", encoding="utf-8") as f:
        return any(r["period"] == period and r["variant"] == variant for r in csv.DictReader(f))


def run_variant(variant: str) -> None:
    cfg = VARIANT_CONFIG[variant]
    parsed = fetch_motordata(cfg["cat"])
    rows = to_rows(parsed, variant)
    if not rows:
        print(f"[{variant}] no non-zero months fetched.")
        return
    periods = sorted(p for p, _ in rows)
    print(f"[{variant}] parsed {len(rows)} months ({periods[0]} .. {periods[-1]})")
    added, updated = upsert_csv(cfg["csv"], rows)
    print(f"[{variant}] {added} added, {updated} updated -> {cfg['csv']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=["whole", "vans", "hdv", "buses", "all"],
                    default="all", help="Which slice to fetch (default: all).")
    ap.add_argument("--force", action="store_true", help="Skip the 'previous month present' early-exit.")
    ap.add_argument("--no-top", action="store_true",
                    help="Skip the top brands refresh (market/portugal_top.json).")
    args = ap.parse_args()

    aliases = {"whole": "Whole", "vans": "Vans", "hdv": "HDV", "buses": "Buses"}
    targets = list(aliases.values()) if args.variant == "all" else [aliases[args.variant]]

    wants_whole = "Whole" in targets
    # In January December is re-read on every run: see "Year boundary" above.
    if not args.force and date.today().month != 1:
        prev = previous_month_period()
        pending = [v for v in targets
                   if not csv_has_period(VARIANT_CONFIG[v]["csv"], prev, v)]
        for v in [v for v in targets if v not in pending]:
            print(f"[{v}] CSV already has {prev}; skipping.")
        targets = pending
        if not targets:
            print("All requested variants are current; nothing to do.")
            if not args.no_top and wants_whole:
                market_top.guarded(refresh_top)
            return

    for variant in targets:
        run_variant(variant)
    if not args.no_top and wants_whole:
        market_top.guarded(refresh_top)


if __name__ == "__main__":
    main()
