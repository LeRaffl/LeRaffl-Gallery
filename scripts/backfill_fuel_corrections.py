#!/usr/bin/env python3
"""Documented corrections of past registration rows, one rule per country.

An audit of data/*.csv in December 2026 compared every European series with
ACEA's own monthly car totals and quarterly fuel tables and with Eurostat's
year figures, and Singapore, Türkiye and Chile with their own statistics
offices. It found rows that are wrong (a typo, two swapped columns, a stock
figure in place of registrations), rows invented by a fixed ratio, and
quarter or year figures divided by three or twelve that were labelled as
months. Each function below repairs one country from tables in reference/ and
says in the row's `notes` what the figure now is.

Rules every correction follows
------------------------------
* A counted figure replaces an estimate, never the other way round. Counted
  monthly BEV / PHEV stay; only what was not counted is split.
* ACEA's quarter by fuel is spread over the three months by the month's car
  registrations, so every month adds up to its TOTAL and every quarter to
  ACEA's count. The share inside a quarter is therefore constant: that is all
  the source says.
* `monthly_est` marks a row whose BEV (or TOTAL) is such an estimate.
  A row with counted BEV and TOTAL stays `monthly` and only its note says
  which fuels are split.
* A figure the source does not have is left empty, never 0.0.
* Writes are line-level (invariant 2): a cell whose value does not change
  keeps its text, a row nothing changes in is not touched. Running the script
  twice changes nothing.

    python scripts/backfill_fuel_corrections.py                 # all countries
    python scripts/backfill_fuel_corrections.py --country Chile --dry-run

Tables: reference/SOURCES.md. What was wrong in each country and why the
replacement is right: docs/architecture/67-data-corrections.md.
"""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"
FUELS = ("BEV", "PHEV", "HEV", "PETROL", "DIESEL", "OTHERS")
Q_FILE = "reference/acea_quarterly_columns.csv"
M_FILE = "reference/acea_monthly_totals.csv"
E_FILE = "reference/eurostat_car_fuels.csv"


# ------------------------------------------------------------------ tables

def _rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def num(v) -> float | None:
    s = "" if v is None else str(v).strip()
    return float(s) if s else None


def quarter(period: str) -> str:
    return f"{period[:4]}-Q{(int(period[5:7]) - 1) // 3 + 1}"


def months(start: str, end: str) -> list[str]:
    y, m = int(start[:4]), int(start[5:7])
    out = []
    while f"{y}-{m:02d}" <= end:
        out.append(f"{y}-{m:02d}")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


def by_quarter(periods: list[str]) -> list[tuple[str, list[str]]]:
    groups: dict[str, list[str]] = {}
    for p in periods:
        groups.setdefault(quarter(p), []).append(p)
    return list(groups.items())


class Tables:
    """The reference tables, read once."""

    def __init__(self, ref: Path = REF):
        self.month = {(r["country"], r["period"]): int(r["revised"] or r["first"])
                      for r in _rows(ref / "acea_monthly_totals.csv")
                      if r["revised"] or r["first"]}
        self.quarters: dict[tuple, dict] = {}
        for r in _rows(ref / "acea_quarterly_columns.csv"):
            self.quarters[r["country"], r["quarter"], r["column"]] = {
                k: int(r[k]) for k in (*FUELS, "EV") if r[k] != ""}
        self.year = {(r["country"], r["year"]): {k: int(r[k]) for k in r
                                                 if k not in ("country", "year") and r[k] != ""}
                     for r in _rows(ref / "eurostat_car_fuels.csv")}
        self.sg = _rows(ref / "singapore_lta_months.csv")
        self.nl = {r["period"]: r for r in _rows(ref / "nl_register_fuel_split.csv")
                   if r["cohort"] == "with_exports"}

    def fuels(self, country: str, q: str, revised: bool = True) -> dict[str, int]:
        """ACEA's quarter by fuel; the figure it printed a year later (the
        revised one) unless there is none or `revised` is off."""
        order = ("prior-year", "quarter") if revised else ("quarter", "prior-year")
        for col in order:
            rec = self.quarters.get((country, q, col))
            if rec and "HEV" in rec:
                return {k: v for k, v in rec.items() if k in FUELS}
        raise KeyError(f"no ACEA quarter for {country} {q}")

    def totals(self, country: str, periods: list[str]) -> dict[str, int]:
        return {p: self.month[country, p] for p in periods}


# -------------------------------------------------------------- arithmetic

def spread(counts: dict[str, float], weights: list[int], residual: str | None = None
           ) -> list[dict[str, int]]:
    """Share `counts` out over months of size `weights`, whole cars only.

    Every month adds up to its weight. A difference between the counts and
    the weights is taken proportionally from every fuel, or, with
    `residual`, from that fuel alone. Running sums are rounded, so each fuel
    but the largest also keeps its total to the car.
    """
    counts = {k: v for k, v in counts.items() if v is not None}
    size = sum(weights)
    if residual:
        counts[residual] += size - sum(counts.values())
        if counts[residual] < 0:
            raise ValueError(f"{residual} cannot absorb the difference: {counts}")
    scale = size / sum(counts.values()) if size else 0.0
    big = max(counts, key=counts.get)
    out: list[dict[str, int]] = [{} for _ in weights]
    for fuel, n in counts.items():
        if fuel == big:
            continue
        for i, x in enumerate(apportion(n * scale, weights)):
            out[i][fuel] = x
    for i, w in enumerate(weights):
        out[i][big] = w - sum(out[i].values())
        if out[i][big] < 0:
            raise ValueError(f"negative remainder: {out[i]}")
    return out


def apportion(n: float, weights: list[float]) -> list[int]:
    """`n` units over `weights`, running sums rounded."""
    size, cum, done, out = sum(weights), 0.0, 0, []
    for w in weights:
        cum += w
        upto = round(n * cum / size) if size else 0
        out.append(upto - done)
        done = upto
    return out


# ------------------------------------------------------------------- rules
# Every rule returns {period: {column: value or None, ...}}; None empties the
# cell. "note" is the new note, "keep" keeps the old one behind it.

def note_quarter(q: str, extra: str = "") -> str:
    return (f"Estimated from quarterly data: ACEA's {q} counts by fuel spread over the quarter "
            f"by the month's car registrations ({Q_FILE}, {M_FILE}){extra}")


def note_pool(q: str, extra: str = "") -> str:
    return (f"HEV estimated (with PETROL/DIESEL/OTHERS): TOTAL-BEV-PHEV split by ACEA's {q} "
            f"shares ({Q_FILE}){extra}")


def quarter_rule(t: Tables, country: str, start: str, end: str, *, revised: bool = True,
                 residual: str | None = None, adjust=None, extra: str = "") -> dict:
    """ACEA's month total, all fuels from ACEA's quarter → monthly_est."""
    out = {}
    for q, ps in by_quarter(months(start, end)):
        tot = t.totals(country, ps)
        counts = t.fuels(country, q, revised)
        if adjust:
            counts = adjust(q, counts, sum(tot.values()))
        empty = {k: None for k in FUELS if k not in counts}
        for p, rec in zip(ps, spread(counts, [tot[p] for p in ps], residual)):
            out[p] = {**empty, **rec, "TOTAL": tot[p], "time_interval": "monthly_est",
                      "note": note_quarter(q, extra)}
    return out


def pool_rule(t: Tables, own: dict, country: str, start: str, end: str, *,
              totals: bool = False, bench: bool = False, extra: str = "") -> dict:
    """Counted monthly BEV / PHEV stay; the rest of the month is split by
    ACEA's quarter shares → monthly. `totals`: take ACEA's month total;
    `bench`: scale the month pattern of BEV / PHEV to ACEA's quarter."""
    out = {}
    for q, ps in by_quarter(months(start, end)):
        acea = t.fuels(country, q)
        tot = t.totals(country, ps) if totals else {p: round(num(own[p]["TOTAL"])) for p in ps}
        ev = {k: [round(num(own[p][k]) or 0) for p in ps] for k in ("BEV", "PHEV")}
        if bench:
            ev = {k: apportion(acea[k], v) for k, v in ev.items()}
        pool = {k: acea[k] for k in ("HEV", "PETROL", "DIESEL", "OTHERS") if k in acea}
        rest = [tot[p] - ev["BEV"][i] - ev["PHEV"][i] for i, p in enumerate(ps)]
        for i, (p, rec) in enumerate(zip(ps, spread(pool, rest))):
            out[p] = {"BEV": ev["BEV"][i], "PHEV": ev["PHEV"][i], **rec, "TOTAL": tot[p],
                      "time_interval": "monthly", "note": note_pool(q, extra)}
    return out


def partial_rule(t: Tables, country: str, start: str, end: str, tot: dict[str, int],
                 fuels: tuple[str, ...], source_note: str = "", counts=None) -> dict:
    """Quarters for which ACEA has only the alternative fuels: those are
    spread by month total, petrol and diesel stay empty → monthly_est."""
    out = {}
    for q, ps in by_quarter(months(start, end)):
        rec_q = counts(q) if counts else t.fuels(country, q)
        have = {k: rec_q[k] for k in fuels if k in rec_q}
        have["_"] = sum(tot[p] for p in ps) - sum(have.values())
        for p, rec in zip(ps, spread(have, [tot[p] for p in ps])):
            rec.pop("_")
            out[p] = {**rec, "TOTAL": tot[p], "time_interval": "monthly_est",
                      "note": note_quarter(q, source_note)}
    return out


def singapore(t: Tables, own: dict) -> dict:
    ids = "data.gov.sg d_d3f4d708e1d0a37b4365414e2fad3a07"
    rows = {r["period"]: {k: num(v) for k, v in r.items() if k != "period"} for r in t.sg}
    out, prev = {}, rows["2015-12"]
    for p in months("2016-01", "2020-01"):
        r = rows[p]
        bev, phev = r["electric_stock"] - prev["electric_stock"], r["phev_stock"] - prev["phev_stock"]
        out[p] = {"BEV": bev, "PHEV": phev, "HEV": r["others"] - bev - phev,
                  "time_interval": "monthly",
                  "note": f"PETROL/DIESEL/TOTAL from LTA by make ({ids}); BEV and PHEV = the month's "
                          "change in LTA's car population by fuel (d_b876ece1b4a3bb5ebdc33c4394a236a2); "
                          "HEV = the rest of LTA's 'Others'"}
        prev = r
    # From here LTA published the car population by fuel only for single
    # dates; the months between two of them share the known change.
    bev_sums = [("2020-02", "2020-12", 92), ("2021-01", "2021-06", 339), ("2021-07", "2021-12", 1400),
                ("2022-01", "2022-05", 1118), ("2022-06", "2022-06", 370)]
    phev_sums = [("2020-02", "2020-12", 63), ("2021-01", "2021-12", 140), ("2022-01", "2022-06", 306)]
    bev, phev, span = {}, {}, {}
    for a, b, n in bev_sums:
        ps = months(a, b)
        brands = [rows[p]["electric_brands"] for p in ps]
        more = apportion(n - sum(brands), [rows[p]["others"] - x for p, x in zip(ps, brands)])
        for p, x, e in zip(ps, brands, more):
            bev[p], span[p] = (int(x), e), (f"{a} to {b}" if a != b else a, n)
    for a, b, n in phev_sums:
        ps = months(a, b)
        for p, x in zip(ps, apportion(n, [rows[p]["others"] for p in ps])):
            phev[p] = x
    for p, (counted, est) in bev.items():
        label, n = span[p]
        out[p] = {"BEV": counted + est, "PHEV": phev[p],
                  "HEV": rows[p]["others"] - counted - est - phev[p], "time_interval": "monthly_est",
                  "note": f"BEV incl. est. {est} (LTA counts {n:,} for {label}: {counted} of electric-only "
                          "makes known for the month, the rest spread by the month's 'Others'); PHEV "
                          f"likewise; HEV = the rest of 'Others'; PETROL/DIESEL/TOTAL from LTA by make ({ids})"}
    for p, rec in out.items():
        r = rows[p]
        rec.update(PETROL=r["petrol"], DIESEL=r["diesel"], OTHERS=0,
                   TOTAL=r["petrol"] + r["diesel"] + r["others"])
        if min(rec[k] for k in FUELS) < 0:
            raise ValueError(f"Singapore {p}: negative count {rec}")
    return out


def slovenia(t: Tables, own: dict) -> dict:
    out = {}
    # The three yearly rows had their hybrids and totals permuted: HEV, OTHERS
    # and TOTAL are ACEA's four quarters and Eurostat's year.
    for y, hev, others in (("2015", 216, 239), ("2016", 394, 299), ("2017", 1062, 378)):
        out[f"{y}-06"] = {"HEV": hev, "OTHERS": others, "TOTAL": t.year["Slovenia", y]["TOTAL"],
                          "note": f"HEV, OTHERS and TOTAL corrected: ACEA's {y} quarters ({Q_FILE}), "
                                  f"Eurostat's {y} total ({E_FILE})"}
    out.update(pool_rule(t, own, "Slovenia", "2018-01", "2021-12"))
    return out


def poland(t: Tables, own: dict) -> dict:
    out = {}
    for p in months("2011-01", "2013-12"):
        out[p] = {"HEV": None, "TOTAL": t.month["Poland", p], "time_interval": "monthly_est",
                  "note": f"TOTAL = ACEA's month ({M_FILE}); BEV and PHEV are year figures spread evenly; "
                          "hybrids not known"}
    tot = t.totals("Poland", months("2014-01", "2016-12"))
    share = t.year["Poland", "2014"]["BEV"]
    ev = {q: t.quarters["Poland", q, "prior-year"] for q in ("2014-Q1", "2014-Q2", "2014-Q3", "2014-Q4")}
    year_ev = sum(v["EV"] for v in ev.values())
    bevs = dict(zip(ev, apportion(share, [v["EV"] for v in ev.values()])))
    out.update(partial_rule(
        t, "Poland", "2014-01", "2014-12", tot, ("BEV", "PHEV", "HEV"),
        f"; BEV = Eurostat's {share} of ACEA's {year_ev} plug-ins in 2014 ({E_FILE})",
        counts=lambda q: {"BEV": bevs[q], "PHEV": ev[q]["EV"] - bevs[q], "HEV": ev[q]["HEV"]}))
    out.update(partial_rule(t, "Poland", "2015-01", "2016-12", tot, ("BEV", "PHEV", "HEV")))
    out.update(quarter_rule(t, "Poland", "2017-01", "2017-12"))
    out.update(pool_rule(t, own, "Poland", "2018-01", "2021-12", totals=True,
                         extra=f"; TOTAL = ACEA's month ({M_FILE})"))
    return out


def portugal(t: Tables, own: dict) -> dict:
    fixed = {**own, "2019-06": {**own["2019-06"], "TOTAL": "25305"}}    # 26,305 was a typo
    tot = {p: round(num(fixed[p]["TOTAL"])) for p in months("2010-01", "2022-07")}
    out = {}
    for p in months("2010-01", "2013-12"):
        out[p] = {"HEV": None, "time_interval": "monthly_est",
                  "note": "BEV and PHEV are year figures spread evenly; hybrids not known"}
    hev = partial_rule(t, "Portugal", "2014-01", "2014-12", tot, ("HEV",))
    for p, rec in hev.items():
        rec["note"] = ("BEV and PHEV are year figures spread evenly; HEV: ACEA's "
                       f"{quarter(p)} spread by the month's TOTAL ({Q_FILE})")
    out.update(hev)
    own_total = "; TOTAL is ACAP's month"
    out.update(partial_rule(t, "Portugal", "2015-01", "2016-12", tot, ("BEV", "PHEV", "HEV"), own_total))
    for q, ps in by_quarter(months("2017-01", "2017-12")):
        for p, rec in zip(ps, spread(t.fuels("Portugal", q), [tot[p] for p in ps])):
            out[p] = {**rec, "TOTAL": tot[p], "time_interval": "monthly_est",
                      "note": note_quarter(q, own_total)}
    out.update(pool_rule(t, fixed, "Portugal", "2018-01", "2022-06"))
    # July 2022: the last estimated month, the quarter minus the two counted ones.
    acea = t.fuels("Portugal", "2022-Q3")
    july = {k: acea[k] - round(num(own["2022-08"][k]) + num(own["2022-09"][k]))
            for k in ("HEV", "PETROL", "DIESEL", "OTHERS")}
    ev = {k: round(num(own["2022-07"][k])) for k in ("BEV", "PHEV")}
    rest = tot["2022-07"] - ev["BEV"] - ev["PHEV"]
    out["2022-07"] = {**ev, **spread(july, [rest])[0], "TOTAL": tot["2022-07"], "time_interval": "monthly",
                      "note": note_pool("2022-Q3", ", less the counted August and September")}
    out["2019-06"]["note"] += "; TOTAL was 26305, a typo (ACEA: 25305)"
    return out


def romania(t: Tables, own: dict) -> dict:
    out = {}
    for y, was in (("2010", "309,952"), ("2011", "176,555")):
        total = sum(t.month["Romania", p] for p in months(f"{y}-01", f"{y}-12"))
        out[f"{y}-06"] = {**{k: None for k in FUELS}, "TOTAL": total,
                          "note": f"TOTAL = ACEA's twelve months ({M_FILE}); the old figure "
                                  f"({was}) counted used imports, so the fuels of new cars are not known"}
    out["2012-06"] = {"BEV": None, "PHEV": None, "HEV": 168,
                      "note": "HEV holds BEV and hybrids together: the source did not separate them"}
    for y in ("2013", "2014", "2015"):
        both = sum(round(num(own[f"{y}-06"][k]) or 0) for k in ("BEV", "HEV"))
        bev = t.year["Romania", y]["BEV"]
        out[f"{y}-06"] = {"BEV": bev, "PHEV": None, "HEV": both - bev,
                          "note": f"BEV held the hybrids too; BEV from Eurostat ({E_FILE}), the rest is HEV "
                                  "(incl. plug-ins)"}
    for y in ("2016", "2017"):
        out[f"{y}-06"] = {"PHEV": None, "note": "plug-in hybrids are inside HEV"}
    # 2018-2021: TOTAL and the fuels were a year divided by twelve. ACEA counts
    # Romania's plug-ins among the hybrids, so the known PHEV come out of HEV.
    for q, ps in by_quarter(months("2018-01", "2021-12")):
        acea = {k: v for k, v in t.fuels("Romania", q, revised=False).items() if k != "PHEV"}
        tot = t.totals("Romania", ps)
        bev = [round(num(own[p]["BEV"])) for p in ps]
        if q < "2020":
            bev = apportion(acea["BEV"], bev)
        phev = [round(num(own[p]["PHEV"]) or 0) for p in ps]
        pool = {k: acea[k] for k in ("HEV", "PETROL", "DIESEL", "OTHERS")}
        for i, (p, rec) in enumerate(zip(ps, spread(pool, [tot[p] - b for p, b in zip(ps, bev)]))):
            rec["HEV"] -= phev[i]
            out[p] = {"BEV": bev[i], "PHEV": phev[i], **rec, "TOTAL": tot[p], "time_interval": "monthly",
                      "note": note_pool(q, f"; TOTAL = ACEA's month ({M_FILE}); PHEV taken out of ACEA's "
                                           "hybrids, which include them")}
    # 2022-2025: PHEV were 0.0 and inside HEV.
    for y in ("2022", "2023", "2024", "2025"):
        e = t.year["Romania", y]
        ps = months(f"{y}-01", f"{y}-12")
        both = [round(num(own[p]["HEV"]) + (num(own[p]["PHEV"]) or 0)) for p in ps]
        for p, b, x in zip(ps, both, apportion(e["PHEV"] * sum(both) / (e["PHEV"] + e["HEV"]), both)):
            out[p] = {"PHEV": x, "HEV": b - x, "keep": True,
                      "note": f"PHEV estimated: ACEA's hybrids ({b}) split by Eurostat's {y} plug-in share "
                              f"({E_FILE})"}
    # 2026: APIA's plug-in share of the market, as reported in the press.
    # Months without one share what is left of January to November (11.8 %).
    known = {"2026-03": 7.7, "2026-07": 14.6, "2026-08": 15.5, "2026-09": 17.0, "2026-10": 17.0,
             "2026-11": 15.1}
    ps = months("2026-01", "2026-11")
    tot = {p: num(own[p]["TOTAL"]) for p in ps}
    units = {p: round(known[p] / 100 * tot[p]) for p in known}
    left = [p for p in ps if p not in known]
    rest = round(0.118 * sum(tot.values())) - sum(units.values())
    units.update(zip(left, apportion(rest, [tot[p] for p in left])))
    for p in ps:
        b = round(num(own[p]["HEV"]) + (num(own[p]["PHEV"]) or 0))
        how = (f"APIA's {known[p]} % of the market" if p in known
               else "what APIA's 11.8 % for January to November leaves for the months without a published share")
        out[p] = {"PHEV": units[p], "HEV": b - units[p], "keep": True,
                  "note": f"PHEV estimated: {how}, taken out of ACEA's hybrids ({b}), which include them"}
    return out


def austria(t: Tables, own: dict) -> dict:
    out = {}
    for p in months("2012-01", "2012-12"):
        out[p] = {"PHEV": None, "HEV": None, "OTHERS": None, "TOTAL": t.month["Austria", p],
                  "time_interval": "monthly_est",
                  "note": f"TOTAL = ACEA's month ({M_FILE}); BEV is the year figure spread evenly; "
                          "other fuels not known"}
    for y in ("2013", "2014"):
        e = dict(t.year["Austria", y])
        total = e.pop("TOTAL")
        e["OTHERS"] = total - sum(e.values())
        ps = months(f"{y}-01", f"{y}-12")
        tot = t.totals("Austria", ps)
        for p, rec in zip(ps, spread(e, [tot[p] for p in ps])):
            out[p] = {**rec, "TOTAL": tot[p], "time_interval": "monthly_est",
                      "note": f"Estimated from annual data: Eurostat's {y} counts by fuel ({E_FILE}) spread "
                              f"by ACEA's monthly car registrations ({M_FILE})"}

    def with_year_split(q: str, counts: dict, size: int) -> dict:
        if "PETROL" in counts:
            return counts
        e = t.year["Austria", q[:4]]
        rest = size - sum(counts.values())
        petrol = round(rest * e["PETROL"] / (e["PETROL"] + e["DIESEL"]))
        return {**counts, "PETROL": petrol, "DIESEL": rest - petrol}

    out.update(quarter_rule(t, "Austria", "2015-01", "2016-12", adjust=with_year_split,
                            extra=f"; petrol:diesel as in Eurostat's year ({E_FILE})"))
    out.update(quarter_rule(t, "Austria", "2017-01", "2017-12"))
    return out


def germany(t: Tables, own: dict) -> dict:
    kba = {"2013": 1385, "2014": 4527}
    out = {}
    for y in ("2012", "2013", "2014", "2015"):
        for q, ps in by_quarter(months(f"{y}-01", f"{y}-12")):
            both = [round((num(own[p]["PHEV"]) or 0) + num(own[p]["HEV"])) for p in ps]
            if y == "2015":
                a = t.fuels("Germany", q)
                phev = apportion(sum(both) * a["PHEV"] / (a["PHEV"] + a["HEV"]), both)
            for i, p in enumerate(ps):
                if y == "2012":
                    out[p] = {"PHEV": None, "HEV": both[i],
                              "note": "HEV holds all hybrids: KBA counted plug-ins separately only from 2013"}
                elif y == "2015":
                    out[p] = {"PHEV": phev[i], "HEV": both[i] - phev[i],
                              "note": f"PHEV/HEV: KBA's hybrids split by ACEA's {q} counts ({Q_FILE})"}
                else:
                    out[p] = {"_both": both[i]}
        if y in kba:
            ps = months(f"{y}-01", f"{y}-12")
            both = [out[p].pop("_both") for p in ps]
            for p, b, x in zip(ps, both, apportion(kba[y], both)):
                out[p] = {"PHEV": x, "HEV": b - x,
                          "note": f"PHEV/HEV: KBA's hybrids split by its {y} plug-in count ({kba[y]:,})"}
    for p in months("2012-01", "2014-12"):
        out[p]["time_interval"] = "monthly_est"
        if p < "2014":
            out[p]["note"] += "; BEV is not a monthly count"
    for rec in out.values():
        rec["keep"] = True
    return out


def italy(t: Tables, own: dict) -> dict:
    out = {}
    for q, ps in by_quarter(months("2015-01", "2017-01")):
        a = t.fuels("Italy", q)
        both = [round(num(own[p]["PHEV"]) + num(own[p]["HEV"])) for p in ps]
        for p, b, x in zip(ps, both, apportion(sum(both) * a["PHEV"] / (a["PHEV"] + a["HEV"]), both)):
            out[p] = {"PHEV": x, "HEV": b - x,
                      "note": f"PHEV/HEV: the month's hybrids split by ACEA's {q} counts ({Q_FILE})"}
    return out


def italy_part(t: Tables, own: dict, part: str) -> dict:
    """Rental / NonRental 2015-01 ... 2017-01 follow the corrected Whole rows
    (scripts/estimate_italy_rental_history.py: Whole x the 2019-H2 share)."""
    whole = {r["period"]: r for r in _rows(ROOT / "data" / "Italy.csv")}
    rental = {r["period"]: r for r in _rows(ROOT / "data" / "Italy_Rental.csv")}
    ref = months("2019-06", "2019-12")
    out = {}
    for p in months("2015-01", "2017-01"):
        out[p] = {}
        for k in ("PHEV", "HEV"):
            share = sum(num(rental[r][k]) for r in ref) / sum(num(whole[r][k]) for r in ref)
            n = round(num(whole[p][k]))
            rent = round(n * share)
            out[p][k] = rent if part == "Rental" else n - rent
    return out


def netherlands(t: Tables, own: dict) -> dict:
    out: dict[str, dict] = {}
    how = "(reference/nl_register_fuel_split.csv, with_exports cohort)"
    shape = {p: {k: int(r[k]) for k in ("BEV", "PHEV")} for p, r in t.nl.items()}
    for y in ("2011", "2012", "2013"):
        ps = months(f"{y}-01", f"{y}-12")
        for k in ("BEV", "PHEV"):
            n = sum(round(num(own[p][k])) for p in ps)
            for p, x in zip(ps, apportion(n, [shape[p][k] for p in ps])):
                out.setdefault(p, {})[k] = x
        for p in ps:
            out[p]["note"] = f"BEV and PHEV estimated: the year figure spread by the RDW register's months {how}"
    # 2014: PHEV was 36,936, the number of plug-ins on the road at the end of
    # the year. ACEA counts BEV and PHEV together by quarter; BEV is Eurostat's.
    ps = months("2014-01", "2014-12")
    bev = dict(zip(ps, apportion(t.year["Netherlands", "2014"]["BEV"], [shape[p]["BEV"] for p in ps])))
    for q, qs in by_quarter(ps):
        ev = t.quarters["Netherlands", q, "prior-year"]["EV"]
        for p, x in zip(qs, apportion(ev - sum(bev[p] for p in qs), [shape[p]["PHEV"] for p in qs])):
            out[p] = {"BEV": bev[p], "PHEV": x,
                      "note": f"BEV and PHEV estimated: ACEA's {q} plug-ins ({Q_FILE}) less Eurostat's BEV "
                              f"({E_FILE}), spread by the RDW register's months {how}; PHEV held the number "
                              "of plug-ins on the road before"}
    for q, qs in by_quarter(months("2015-01", "2016-12")):
        a = t.fuels("Netherlands", q)
        cols = {k: apportion(a[k], [shape[p][k] for p in qs]) for k in ("BEV", "PHEV")}
        for i, p in enumerate(qs):
            out[p] = {"BEV": cols["BEV"][i], "PHEV": cols["PHEV"][i],
                      "note": f"BEV and PHEV estimated: ACEA's {q} counts ({Q_FILE}) spread by the RDW "
                              f"register's months {how}"}
    for p in ["2012-10", "2013-11", "2016-10", *months("2014-01", "2014-12")]:
        total = t.month["Netherlands", p]
        reg = t.nl[p]
        out[p].update(TOTAL=total, HEV=round(total * float(reg["HEV"]) / float(reg["plates"])))
        out[p]["note"] += f"; TOTAL = ACEA's month ({M_FILE})"
    for rec in out.values():
        rec.update(time_interval="monthly_est", keep=True)
    return out


def lithuania(t: Tables, own: dict) -> dict:
    inside = "; plug-in hybrids are inside HEV"

    def no_phev(q, counts, size):
        return {k: v for k, v in counts.items() if k != "PHEV"}

    out = quarter_rule(t, "Lithuania", "2017-01", "2020-12", adjust=no_phev, extra=inside)

    def year_2021(q, counts, size):
        # The release a year later moves the mild hybrids to petrol and diesel;
        # this series keeps them in HEV, so only BEV, PHEV and OTHERS are taken.
        first = t.fuels("Lithuania", q, revised=False)
        return {"BEV": counts["BEV"], "PHEV": counts["PHEV"], "HEV": first["HEV"] - counts["PHEV"],
                "PETROL": first["PETROL"], "DIESEL": first["DIESEL"], "OTHERS": counts["OTHERS"]}

    out.update(quarter_rule(t, "Lithuania", "2021-01", "2021-12", adjust=year_2021,
                            extra="; HEV includes mild hybrids, as in the months after"))
    for q, ps in by_quarter(months("2022-01", "2022-12")):
        both = [round(num(own[p]["HEV"]) + (num(own[p]["PHEV"]) or 0)) for p in ps]
        n = t.fuels("Lithuania", q)["PHEV"]
        for p, b, x in zip(ps, both, apportion(n, both)):
            out[p] = {"PHEV": x, "HEV": b - x, "keep": True,
                      "note": f"PHEV estimated: ACEA's {q} count ({n}) spread by the month's hybrids ({Q_FILE}) "
                              "and taken out of HEV, which held them"}
    return out


def iceland(t: Tables, own: dict) -> dict:
    out = pool_rule(t, own, "Iceland", "2018-01", "2019-12", totals=True, bench=True,
                    extra=f"; BEV and PHEV: the month pattern of the former figures, scaled to ACEA's quarter; "
                          f"TOTAL = ACEA's month ({M_FILE})")
    for rec in out.values():
        rec["time_interval"] = "monthly_est"
    out.update(quarter_rule(t, "Iceland", "2020-01", "2021-12"))
    return out


def estonia(t: Tables, own: dict) -> dict:
    def cars_only(q, counts, size):
        e = t.year["Estonia", q[:4]]
        keep = {k: counts[k] for k in ("BEV", "PHEV", "HEV", "OTHERS")}
        rest = size - sum(keep.values())
        petrol = round(rest * e["PETROL"] / (e["PETROL"] + e["DIESEL"]))
        return {**keep, "PETROL": petrol, "DIESEL": rest - petrol}

    out = quarter_rule(t, "Estonia", "2018-01", "2019-12", adjust=cars_only,
                       extra="; that release counted light vans too, so petrol and diesel are what is left of "
                             f"ACEA's car total, split as in Eurostat's year ({E_FILE})")
    out.update(quarter_rule(t, "Estonia", "2020-01", "2020-12"))
    return out


def bulgaria(t: Tables, own: dict) -> dict:
    out = quarter_rule(t, "Bulgaria", "2018-01", "2019-12", residual="DIESEL",
                       extra="; that release counted light vans too, the excess over ACEA's car total is "
                             "taken off DIESEL")
    out.update(quarter_rule(t, "Bulgaria", "2020-01", "2021-12"))
    return out


def slovakia(t: Tables, own: dict) -> dict:
    out = quarter_rule(t, "Slovakia", "2018-01", "2018-12",
                       adjust=lambda q, c, size: {k: v for k, v in c.items() if k != "PHEV"},
                       extra="; no plug-in figure published")
    out.update(quarter_rule(t, "Slovakia", "2019-01", "2021-12"))
    # February 2022 was 6 % too high. January and March are ACEA's, and what
    # they leave of ACEA's quarter adds up to ACEA's February to the car.
    p = "2022-02"
    q = t.fuels("Slovakia", "2022-Q1")
    rest = {k: q[k] - sum(num(own[m][k]) for m in ("2022-01", "2022-03")) for k in FUELS}
    if sum(rest.values()) == t.month["Slovakia", p]:
        out[p] = {**rest, "TOTAL": t.month["Slovakia", p],
                  "note": f"ACEA's 2022-Q1 less January and March ({Q_FILE}); TOTAL = ACEA's month ({M_FILE})"}
    return out


def cyprus(t: Tables, own: dict) -> dict:
    # Q3 2020: ACEA prints "-" for PHEV both times: not known, not zero.
    out = quarter_rule(t, "Cyprus", "2020-01", "2021-12")
    out.update(quarter_rule(t, "Cyprus", "2022-01", "2022-03", revised=False,
                            extra="; the February row was January and February added up"))
    return out


def chile(t: Tables, own: dict) -> dict:
    out = {}
    for p in months("2015-01", "2022-12"):
        r = own.get(p)
        if not r:
            continue
        rec: dict = {}
        hev, oth = num(r["HEV"]), num(r["OTHERS"])
        if oth and oth == hev:              # the hybrids a second time
            rec = {"OTHERS": 0, "ICE": num(r["TOTAL"]) - sum(num(r[k]) or 0 for k in ("BEV", "PHEV", "HEV")),
                   "note": "OTHERS repeated HEV and was missing from ICE; corrected"}
        if p < "2019" and (num(r["BEV"]) or 0) % 1:
            rec["time_interval"] = "monthly_est"
            rec["note"] = ((rec["note"] + "; ") if rec.get("note") else "") + \
                "BEV/PHEV estimated: ANAC's plug-ins split at a fixed 2.55 : 1"
        if rec:
            rec["keep"] = True
            out[p] = rec
    return out


def brazil(t: Tables, own: dict) -> dict:
    out = {}
    for p in months("2012-01", "2022-12"):
        if p not in own:
            continue
        rec = {"PHEV": None, "note": "plug-in hybrids are inside HEV", "keep": True}
        if num(own[p]["BEV"]) % 1:
            rec.update(time_interval="monthly_est",
                       note="BEV estimated: a fixed share of ANFAVEA's electrified cars; plug-in hybrids are "
                            "inside HEV")
        out[p] = rec
    return out


def turkiye(t: Tables, own: dict) -> dict:
    """TÜİK published electric and hybrid cars as one figure until June 2022
    and only shares for the year so far. In 2021 the CSV had 5,277 of them
    under OTHERS (LPG)."""
    out: dict[str, dict] = {}
    y21, y22 = t.year["Türkiye", "2021"], t.year["Türkiye", "2022"]
    ps = months("2021-01", "2021-12")
    both = {p: num(own[p]["BEV"]) + num(own[p]["HEV"]) for p in ps}
    lpg = {p: num(own[p]["OTHERS"]) for p in ps}
    # TÜİK's electric or hybrid share of January to March / April / May / August.
    cum = {"2021-03": 7.3, "2021-04": 7.9, "2021-05": 7.9, "2021-08": 8.5}
    tot = {p: num(own[p]["TOTAL"]) for p in ps}
    known: dict[str, float] = {}
    done, start = 0.0, 0
    for end, share in cum.items():
        i = ps.index(end) + 1
        target = share / 100 * sum(tot[p] for p in ps[:i])
        group = [p for p in ps[start:i] if p not in ("2021-06", "2021-07")]     # these two agree
        fixed = sum(both[p] for p in ps[start:i] if p not in group)
        for p in group:
            known[p] = both[p] * (target - done - fixed) / sum(both[q] for q in group)
        known.update({p: both[p] for p in ps[start:i] if p not in group})
        done, start = target, i
    known["2021-12"] = both["2021-12"]
    autumn = ["2021-09", "2021-10", "2021-11"]
    rest = y21["BEV"] + y21["HEV"] - sum(known.values())
    for p in autumn:
        known[p] = both[p] * rest / sum(both[q] for q in autumn)
    if sum(both.values()) == y21["BEV"] + y21["HEV"]:       # corrected before
        known = both
    whole = dict(zip(ps, apportion(y21["BEV"] + y21["HEV"], [known[p] for p in ps])))
    bev = dict(zip(ps, apportion(y21["BEV"], [num(own[p]["BEV"]) for p in ps])))
    for p in ps:
        out[p] = {"BEV": bev[p], "HEV": whole[p] - bev[p], "OTHERS": both[p] + lpg[p] - whole[p],
                  "time_interval": "monthly_est",
                  "note": "BEV/HEV estimated: TÜİK gave electric and hybrid cars as one share of the year so far; "
                          f"the year adds up to its count, BEV {y21['BEV']:,}, HEV {y21['HEV']:,} ({E_FILE})"}
    first, second = months("2022-01", "2022-06"), months("2022-07", "2022-12")
    n = y22["BEV"] - sum(num(own[p]["BEV"]) for p in second)
    b6 = [num(own[p]["BEV"]) + num(own[p]["HEV"]) for p in first]
    for p, b, x in zip(first, b6, apportion(n, b6)):
        out[p] = {"BEV": x, "HEV": b - x, "time_interval": "monthly_est",
                  "note": f"BEV estimated: TÜİK's 2022 count ({y22['BEV']:,}, {E_FILE}) less July to December, "
                          "spread by the month's electric and hybrid cars, one figure at TÜİK until June 2022"}
    return out


def china(t: Tables, own: dict) -> dict:
    out = {}
    ps = months("2017-01", "2020-12")
    for p in ps:
        same = [q for q in ps if q[:4] == p[:4] and num(own[q]["BEV"]) == num(own[p]["BEV"])]
        if len(same) >= 3:
            out[p] = {"time_interval": "monthly_est", "keep": True,
                      "note": ("BEV/PHEV are the year figure spread evenly" if len(same) == 12 else
                               "BEV/PHEV are one figure spread evenly over the months without a published count")
                              + "; TOTAL is the month's"}
    return out


RULES = {
    "Singapore": singapore, "Slovenia": slovenia, "Poland": poland, "Portugal": portugal,
    "Romania": romania, "Austria": austria, "Germany": germany, "Italy": italy,
    "Italy_Rental": lambda t, own: italy_part(t, own, "Rental"),
    "Italy_NonRental": lambda t, own: italy_part(t, own, "NonRental"),
    "Netherlands": netherlands, "Lithuania": lithuania, "Iceland": iceland, "Estonia": estonia,
    "Bulgaria": bulgaria, "Slovakia": slovakia, "Cyprus": cyprus,
    "Croatia": lambda t, own: quarter_rule(t, "Croatia", "2019-10", "2021-12"),
    "Greece": lambda t, own: quarter_rule(t, "Greece", "2018-01", "2021-12"),
    "Hungary": lambda t, own: pool_rule(t, own, "Hungary", "2018-01", "2021-12", totals=True,
                                        extra=f"; TOTAL = ACEA's month ({M_FILE})"),
    "Chile": chile, "Brazil": brazil, "Türkiye": turkiye, "China": china,
}


# ----------------------------------------------------------------- writing

def fmt(v) -> str:
    return "" if v is None else f"{float(v):.1f}"


def merge(rec: dict, upd: dict) -> bool:
    """Apply one update to one CSV record; True if any cell changed."""
    changed = False
    for k, v in upd.items():
        if k in ("note", "keep", "time_interval"):
            continue
        old = num(rec.get(k))
        if k not in rec or (v is None) == (old is None) and (v is None or float(v) == old):
            continue
        rec[k] = fmt(v)
        changed = True
    label = upd.get("time_interval")
    if label and rec["time_interval"] != label:
        rec["time_interval"] = label
        changed = True
    if upd.get("note"):
        old = (rec.get("notes") or "").strip()
        new = upd["note"]
        if upd.get("keep") and old:
            new = old if new in old else f"{new}; {old}"
        if new != old:
            rec["notes"] = new
            changed = True
    return changed


def write(path: Path, variant: str, updates: dict[str, dict], dry_run: bool = False) -> int:
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    header = next(csv.reader([lines[0]]))
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"
    out, n, seen = [lines[0]], 0, set()
    for line in lines[1:]:
        rec = dict(zip(header, next(csv.reader([line]))))
        upd = updates.get(rec.get("period")) if rec.get("variant") == variant else None
        if upd is not None:
            seen.add(rec["period"])
            if merge(rec, upd):
                buf = io.StringIO()
                csv.writer(buf, lineterminator=eol).writerow([rec.get(h, "") for h in header])
                line = buf.getvalue()
                n += 1
        out.append(line)
    missing = set(updates) - seen
    if missing:
        raise SystemExit(f"{path.name}: no row for {sorted(missing)}")
    if n and not dry_run:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("".join(out))
    return n


def run(name: str, tables: Tables, dry_run: bool = False) -> int:
    path = ROOT / "data" / f"{name}.csv"
    variant = name.split("_")[1] if "_" in name else "Whole"
    own = {r["period"]: r for r in _rows(path) if r["variant"] == variant}
    return write(path, variant, RULES[name](tables, own), dry_run)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", action="append", choices=list(RULES), help="repeatable; default all")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    tables = Tables()
    for name in args.country or RULES:
        print(f"{name}: {run(name, tables, args.dry_run)} rows"
              + (" would change" if args.dry_run else " changed"))


if __name__ == "__main__":
    main()
