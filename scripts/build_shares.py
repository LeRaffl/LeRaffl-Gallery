#!/usr/bin/env python3
"""Build the Shares table feed and the LLM-ready observed-share catalog.

`sources/shares.json` is what the Rankings "Shares" tab reads (observed
windows plus the fit coefficients the Modelled slider needs, which
extrapolates the fitted curve and is not a forecast).

`data/derived/shares.json`, `shares.csv` and `shares.md` are the
machine-readable catalog for preparing posts: observed trailing-12-month
BEV shares by country and vehicle class, no modelled or forecast values.
Same windows as the tab, same empty-cell rule (unknown, never 0).
schema_version 2 is one row per (country, variant); version 1 was
New Cars only. Rank and laggard are within each variant.

Usage:
  python3 scripts/build_shares.py            # write the files
  python3 scripts/build_shares.py --check    # exit 1 if any output is stale
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import model_card as mc

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "sources" / "shares.json"
DERIVED_DIR = REPO / "data" / "derived"
DERIVED_JSON = DERIVED_DIR / "shares.json"
DERIVED_CSV = DERIVED_DIR / "shares.csv"
DERIVED_MD = DERIVED_DIR / "shares.md"

SCHEMA_VERSION = 2
SEGMENT = "New Cars"  # default view; each catalog row has its own segment

# Display labels match the rankings Variant filter (VARIANT_DISPLAY in
# index.html). Leftover Custom / Non-Passenger series are excluded.
VARIANT_LABEL = {
    "Whole": "New Cars",
    "Used": "Used Cars (imports)",
    "Resale": "Used Cars (all registrations)",
    "Private": "New Private Cars",
    "Industry": "New Company Cars",
    "Rental": "New Rental Cars",
    "NonRental": "New Non-rental Cars",
    "Vans": "New Vans",
    "HDV": "New Heavy Trucks",
    "Buses": "New Buses",
    "Pickups": "New Pickups",
    "2-Wheelers": "New 2-Wheelers",
    "3-Wheelers": "New 3-Wheelers",
    "4-Wheelers": "4-Wheelers (legacy model)",
    "Wholesale": "Wholesale",
}

HIDDEN_VARIANT_KEYS = frozenset({"custom", "non-passenger", "nonpassenger"})

# ISO 3166-1 alpha-2 for every gallery country name. UK is GB, USA is US,
# Czechia is CZ, Türkiye is TR. A new country must be added here; the
# build refuses to write a row without a code.
ISO_ALPHA2 = {
    "Albania": "AL", "Argentina": "AR", "Australia": "AU", "Austria": "AT",
    "Belgium": "BE", "Brazil": "BR", "Bulgaria": "BG", "Canada": "CA",
    "Chile": "CL", "China": "CN", "Colombia": "CO", "Croatia": "HR",
    "Cyprus": "CY", "Czechia": "CZ", "Denmark": "DK", "Ecuador": "EC",
    "Estonia": "EE", "Finland": "FI", "France": "FR", "Georgia": "GE",
    "Germany": "DE", "Greece": "GR", "Hong Kong": "HK", "Hungary": "HU",
    "Iceland": "IS", "India": "IN", "Indonesia": "ID", "Ireland": "IE",
    "Israel": "IL", "Italy": "IT", "Japan": "JP", "Latvia": "LV",
    "Lithuania": "LT", "Luxembourg": "LU", "Malaysia": "MY", "Malta": "MT",
    "Nepal": "NP", "Netherlands": "NL", "New Zealand": "NZ", "Norway": "NO",
    "Paraguay": "PY", "Peru": "PE", "Poland": "PL", "Portugal": "PT",
    "Romania": "RO", "Singapore": "SG", "Slovakia": "SK", "Slovenia": "SI",
    "South Africa": "ZA", "South Korea": "KR", "Spain": "ES", "Sweden": "SE",
    "Switzerland": "CH", "Taiwan": "TW", "Thailand": "TH", "Türkiye": "TR",
    "UK": "GB", "USA": "US", "Ukraine": "UA", "Uruguay": "UY",
    "Vietnam": "VN",
}

# Same compact bar colours as the flyer mix chart, for the tab to share.
# The JSON does not need them; they live here so a test can pin the contract.


# Series whose "new" figures include used imports — the † in the Gallery.
# Mirrors USED_IN_WHOLE in index.html (scripts/test_build_shares.py keeps the
# two in step). A post must not call these shares "new cars".
USED_IMPORTS_IN_WHOLE = {
    "Albania": ("all", "first registrations including imported used vehicles — "
                       "not new-vehicle sales; no new/used split is published"),
    "Georgia": ("all", "first registrations of all vehicle categories, including used imports"),
    "Malaysia": (("whole",), "passenger-car registrations including recon (used) imports; "
                             "the recon share is not published"),
}
_USED_SERIES_KEYS = {"used", "used imports", "resale"}


# A row whose BEV holds an estimated part says so with this fixed phrase at
# the start of a notes clause (docs/architecture/03-data-objects.md, "A partly
# estimated BEV column"); a monthly_est row is a month partly estimated from a year or quarter.
EST_RE = re.compile(r"(?:^|;\s*)BEV incl\. est\. (\d+)")


def row_estimate(row: dict) -> tuple[bool, int]:
    """(has an estimate, estimated BEV units if stated) for one CSV row."""
    m = EST_RE.search(row.get("notes") or "")
    if m:
        return True, int(m.group(1))
    if (row.get("time_interval") or "").strip().lower() == "monthly_est":
        return True, 0
    return False, 0


def estimate_windows(rows: list[dict], ends: list[str]) -> dict[str, dict]:
    """Window end → {"units", "months", "monthly_est"} for windows holding estimates.

    Only monthly windows (12 months ending at the period) are looked at;
    quarterly series carry no estimate flag today."""
    est = {}
    for row in rows:
        has, units = row_estimate(row)
        if has and row.get("period"):
            est[row["period"][:7]] = (units, (row.get("time_interval") or "").strip().lower() == "monthly_est")
    out = {}
    if not est:
        return out
    for end in ends:
        months = [add_months(end, -k) for k in range(12)]
        hit = [est[m] for m in months if m in est]
        if hit:
            out[end] = {"units": sum(u for u, _ in hit), "months": len(hit),
                        "monthly_est": any(me for _, me in hit)}
    return out


def estimate_note(info: dict | None, bev_units: float | None = None) -> str:
    if not info:
        return ""
    bits = []
    if info["units"]:
        part = f"{info['units']:,} estimated BEV units"
        if bev_units:
            part += f" ({info['units'] / bev_units:.1%} of the window's BEV)"
        bits.append(part + f" in {info['months']} of 12 months")
    if info["monthly_est"]:
        bits.append("months partly estimated (monthly_est)")
    return "Window includes " + "; ".join(bits) + ". See the CSV notes and the source page."


def _ranges(periods: list[str]) -> list[list[str]]:
    """Consecutive YYYY-MM periods → [[from, to], ...]."""
    out: list[list[str]] = []
    for p in sorted(periods):
        if out and add_months(out[-1][1], 1) == p:
            out[-1][1] = p
        else:
            out.append([p, p])
    return out


def used_imports_scope(country: str, variant: str) -> str:
    """The scope note when this series includes used imports, else ''."""
    rec = USED_IMPORTS_IN_WHOLE.get(country)
    if not rec:
        return ""
    key = variant_key(variant)
    if key in _USED_SERIES_KEYS:
        return ""
    variants, note = rec
    if variants != "all" and key not in variants:
        return ""
    return note


def hidden_variant(variant: str) -> bool:
    key = (variant or "").strip().lower().replace(" ", "-")
    return key in HIDDEN_VARIANT_KEYS


def variant_label(variant: str) -> str:
    v = variant or "Whole"
    return VARIANT_LABEL.get(v, v)


def variant_key(variant: str) -> str:
    """Canonical key, aligned with normalizeBase() in index.html."""
    k = (variant or "Whole").strip().lower()
    if k in {
        "all", "total", "overall", "whole", "total market", "market total",
        "entire", "entire market", "total vehicles", "fleet total",
    }:
        return "whole"
    if k in {
        "hdv", "heavy duty", "heavy-duty", "heavy duty vehicles",
        "trucks", "truck", "commercial heavy", "heavy vehicles",
    }:
        return "hdv"
    if k in {"bus", "buses"}:
        return "buses"
    if k in {"non rental", "non-rental", "nonrental"}:
        return "nonrental"
    return k


def data_file_for(country: str, variant: str = "Whole") -> str | None:
    """Path of the series CSV, relative to the repo, or None if missing."""
    if variant in ("", "Whole", None):
        name = f"data/{country}.csv"
    else:
        name = f"data/{country}_{variant}.csv"
    return name if (REPO / name).is_file() else None


def window_at(rows: list[dict], end_row: dict) -> tuple[float, float | None] | None:
    """BEV share and PHEV share (or None) for the full window ending at end_row.

    Window size follows the end row's interval: 12 consecutive months or
    4 consecutive quarters. BEV and TOTAL must be present in every period.
    PHEV is a number when every period fills it (EREV, when fully present,
    is included). If the series never reports PHEV, the share is 0 — there
    is no plug-in column, not an unknown one. If PHEV is reported in some
    months but missing in this window, it stays unknown (None).
    """
    interval = mc.interval_of(end_row)
    size, step = {"monthly": (12, 1), "quarterly": (4, 3)}.get(interval, (0, 0))
    if not size:
        return None
    end = mc.month_index(end_row["period"])
    if end is None:
        return None
    by_idx: dict[int, dict] = {}
    for row in rows:
        idx = mc.month_index(row["period"])
        if idx is not None:
            by_idx[idx] = row
    window = []
    for k in range(size):
        idx = end - (size - 1 - k) * step
        row = by_idx.get(idx)
        if not row or mc.interval_of(row) != interval:
            return None
        window.append(row)
    total = mc._full_sum(window, "TOTAL")
    bev = mc._full_sum(window, "BEV")
    if total is None or bev is None or total <= 0:
        return None
    bev_share = bev / total
    phev = mc._full_sum(window, "PHEV")
    if phev is None:
        phev_share = 0.0 if not mc._used(rows, "PHEV") else None
    else:
        erev = mc._full_sum(window, "EREV") if mc._used(window, "EREV") else 0.0
        if erev is None:
            erev = 0.0
        phev_share = (phev + erev) / total
    return bev_share, phev_share


def latest_period_share(rows: list[dict]) -> list | None:
    """[period, BEV / TOTAL, interval] of the newest row with both present."""
    for row in sorted(rows, key=lambda r: r.get("period") or "", reverse=True):
        total, bev = _finite(row.get("TOTAL")), _finite(row.get("BEV"))
        if total is None or bev is None or total <= 0:
            continue
        return [row.get("period") or "", round(bev / total, 6), mc.interval_of(row)]
    return None


def all_windows(rows: list[dict]) -> list[list]:
    """[[period, bev, phev_or_null], ...] in period order, one row per end."""
    seen: dict[str, list] = {}
    for row in rows:
        period = row.get("period") or ""
        got = window_at(rows, row)
        if got is None:
            continue
        bev, phev = got
        seen[period] = [
            period,
            round(bev, 6),
            None if phev is None else round(phev, 6),
        ]
    return [seen[k] for k in sorted(seen)]


def _finite(raw) -> float | None:
    value = mc._f(raw)
    return value if __import__("math").isfinite(value) else None


def payload() -> dict:
    params = mc.read_keyed("params.csv")
    countries = []
    ends_by_variant: dict[str, list[str]] = {}
    for (country, variant), row in params.items():
        if hidden_variant(variant):
            continue
        path = data_file_for(country, variant)
        if not path:
            continue
        rows = mc.series_rows(path, variant)
        obs = all_windows(rows)
        if not obs:
            continue
        rel = mc.fit_reliability(row)
        rec = {
            "country": country,
            "variant": variant,
            "variant_key": variant_key(variant),
            "variant_label": variant_label(variant),
            "data_per": row.get("data_per") or obs[-1][0],
            "fit": rel["status"],
            "v1": _finite(row.get("v1")),
            "v2": _finite(row.get("v2")),
            "t0": _finite(row.get("t0")),
            "ice_v1": _finite(row.get("ice_v1")),
            "ice_v2": _finite(row.get("ice_v2")),
            "ice_t0": _finite(row.get("ice_t0")),
            "flag": mc.flag_filename(country=country) or "",
            "obs": obs,
        }
        last = latest_period_share(rows)
        if last:
            # The most recent single month (or quarter), for the Sources
            # overview's "Latest month" column: [period, bev_share, interval].
            rec["last"] = last
        est = estimate_windows(rows, [o[0] for o in obs])
        if est:
            # windows whose BEV holds an estimate (the table marks them "est.")
            rec["est"] = _ranges(list(est))
            last = est.get(obs[-1][0])
            if last:
                bev_units = mc._full_sum([r for r in rows if r.get("period", "")[:7] in
                                          {add_months(obs[-1][0], -k) for k in range(12)}], "BEV")
                rec["est_note"] = estimate_note(last, bev_units)
        countries.append(rec)
        ends_by_variant.setdefault(variant, []).append(obs[-1][0])
    countries.sort(key=lambda c: (
        c["country"],
        0 if c["variant"] == "Whole" else 1,
        c["variant"],
    ))
    latest_by_variant = {v: _mode_latest(ends) for v, ends in ends_by_variant.items()}
    latest = latest_by_variant.get("Whole") or _mode_latest(
        [c["obs"][-1][0] for c in countries]
    )
    return {
        "latest": latest,
        "latest_by_variant": latest_by_variant,
        "countries": countries,
    }


def _mode_latest(ends: list[str]) -> str:
    """The most frequent last-window month; ties go to the later month.

    Nepal can already be a month ahead of everyone else. Using the max
    would make almost every country a laggard on the default view.
    """
    if not ends:
        return ""
    counts: dict[str, int] = {}
    for end in ends:
        counts[end] = counts.get(end, 0) + 1
    return max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def build() -> str:
    return dumps(payload())


def add_months(period: str, n: int) -> str:
    """Shift a YYYY-MM period by n calendar months."""
    year, month = (int(p) for p in period.split("-", 1))
    month = month + n
    year += (month - 1) // 12
    month = (month - 1) % 12 + 1
    return f"{year:04d}-{month:02d}"


def _obs_share(obs: list[list], period: str) -> float | None:
    for row in obs:
        if row[0] == period:
            return row[1]
    return None


def _source_notes() -> dict[str, str]:
    """Human source names, briefs first, params.csv as fallback."""
    notes: dict[str, str] = {}
    params = mc.read_keyed("params.csv")
    for (country, variant), row in params.items():
        if variant != "Whole":
            continue
        src = (row.get("source") or "").strip()
        if src:
            notes[country] = src
    briefs = REPO / "sources" / "briefs.json"
    if briefs.is_file():
        data = json.loads(briefs.read_text(encoding="utf-8"))
        for country, rec in data.items():
            src = (rec.get("source") or "").strip()
            if src:
                notes[country] = src
    return notes


def generated_at_iso() -> str:
    """UTC timestamp, reproducible when SOURCE_DATE_EPOCH / GENERATED_AT is set."""
    import datetime as dt
    when = mc._generated_now()
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    else:
        when = when.astimezone(dt.timezone.utc)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def catalog(data: dict) -> dict:
    """Observed-only catalog for post preparation. No modelled values."""
    notes = _source_notes()
    latest_by_variant = data.get("latest_by_variant") or {}
    grouped: dict[str, list[dict]] = {}
    missing_iso = []
    for c in data["countries"]:
        iso = ISO_ALPHA2.get(c["country"])
        if not iso:
            missing_iso.append(c["country"])
            continue
        variant = c.get("variant") or "Whole"
        obs = c["obs"]
        end, bev = obs[-1][0], obs[-1][1]
        prev = _obs_share(obs, add_months(end, -1))
        yoy = _obs_share(obs, add_months(end, -12))
        var_latest = latest_by_variant.get(variant) or data["latest"]
        grouped.setdefault(variant, []).append({
            "country": c["country"],
            "iso": iso,
            "variant": variant,
            "variant_key": c.get("variant_key") or variant_key(variant),
            "variant_label": c.get("variant_label") or variant_label(variant),
            "segment": variant_label(variant),
            "rank": 0,
            "ttm_bev_share": bev,
            "window_end": end,
            "window_end_label": mc.period_label(end),
            "laggard": bool(end and var_latest and end < var_latest),
            "delta_vs_previous_month": None if prev is None else round(bev - prev, 6),
            "delta_vs_12_months_ago": None if yoy is None else round(bev - yoy, 6),
            "includes_used_imports": bool(used_imports_scope(c["country"], variant)),
            "scope_note": used_imports_scope(c["country"], variant),
            "includes_estimates": bool(c.get("est_note")),
            "estimate_note": c.get("est_note", ""),
            "source_note": notes.get(c["country"], ""),
        })
    if missing_iso:
        raise SystemExit(
            "build_shares: no ISO alpha-2 for " + ", ".join(sorted(set(missing_iso)))
            + ". Add them to ISO_ALPHA2."
        )
    rows = []
    # Whole (New Cars) first, then the other classes in name order.
    order = ["Whole"] + sorted(v for v in grouped if v != "Whole")
    for variant in order:
        items = grouped[variant]
        items.sort(key=lambda r: (-r["ttm_bev_share"], r["country"]))
        for i, row in enumerate(items, 1):
            row["rank"] = i
        rows.extend(items)
    latest = data["latest"]
    latest_labels = {
        v: mc.period_label(p) for v, p in latest_by_variant.items() if p
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at_iso(),
        "segment": SEGMENT,
        "latest": latest,
        "latest_label": mc.period_label(latest) if latest else "",
        "latest_by_variant": latest_by_variant,
        "latest_label_by_variant": latest_labels,
        "contents": "observed_ttm_only",
        "countries": rows,
    }


CATALOG_FIELDS = [
    "country", "iso", "variant", "variant_key", "variant_label", "segment",
    "rank", "ttm_bev_share",
    "window_end", "window_end_label", "laggard",
    "delta_vs_previous_month", "delta_vs_12_months_ago",
    "includes_used_imports", "scope_note", "includes_estimates", "estimate_note", "source_note",
]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def catalog_csv(cat: dict) -> str:
    import csv
    import io
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CATALOG_FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in cat["countries"]:
        writer.writerow({k: _cell(row.get(k)) for k in CATALOG_FIELDS})
    return buf.getvalue()


def catalog_md(cat: dict) -> str:
    lines = [
        "# Observed TTM BEV share by vehicle class",
        "",
        f"schema_version: {cat['schema_version']}",
        f"generated_at: {cat['generated_at']}",
        f"latest (New Cars): {cat['latest_label']} ({cat['latest']})",
        "contents: observed_ttm_only — no modelled or forecast values.",
        "One row per country and variant. Rank and laggard are within that variant.",
        "ttm_bev_share and the deltas are fractions (0–1). Empty deltas are unknown.",
        "laggard: the series' last full window ends before that variant's latest common month.",
        "†: includes used imports (includes_used_imports) — not a new-vehicle share; see scope_note in the JSON/CSV.",
        "est.: the window's BEV includes an estimated part (includes_estimates); see estimate_note in the JSON/CSV.",
        "",
    ]
    def fmt(value):
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.4f}"
        if isinstance(value, bool):
            return "yes" if value else ""
        return str(value)
    current = None
    for row in cat["countries"]:
        label = row.get("variant_label") or row.get("segment") or row["variant"]
        if label != current:
            if current is not None:
                lines.append("")
            lines.append(f"## {label}")
            lines.append("")
            lines.append(
                "| rank | country | iso | ttm_bev_share | window_end | laggard | d_month | d_year | source_note |"
            )
            lines.append("| ---: | --- | --- | ---: | --- | --- | ---: | ---: | --- |")
            current = label
        lines.append(
            "| {rank} | {country} | {iso} | {share} | {end} | {lag} | {dm} | {dy} | {src} |".format(
                rank=row["rank"],
                country=row["country"] + (" †" if row.get("includes_used_imports") else "")
                + (" est." if row.get("includes_estimates") else ""),
                iso=row["iso"],
                share=fmt(row["ttm_bev_share"]),
                end=row["window_end_label"],
                lag=fmt(row["laggard"]),
                dm=fmt(row["delta_vs_previous_month"]),
                dy=fmt(row["delta_vs_12_months_ago"]),
                src=(row["source_note"] or "").replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def _pin_generated_at(text: str, pinned: str = "PINNED") -> str:
    data = json.loads(text)
    data["generated_at"] = pinned
    return dumps(data)


def _pin_md(text: str, pinned: str = "PINNED") -> str:
    return "\n".join(
        ("generated_at: " + pinned) if line.startswith("generated_at:") else line
        for line in text.splitlines()
    ) + ("\n" if text.endswith("\n") else "")


def write_all(ui_text: str, cat: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(ui_text, encoding="utf-8")
    DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    DERIVED_JSON.write_text(dumps(cat), encoding="utf-8")
    DERIVED_CSV.write_text(catalog_csv(cat), encoding="utf-8")
    DERIVED_MD.write_text(catalog_md(cat), encoding="utf-8")


def stale_messages(ui_text: str, cat: dict) -> list[str]:
    msgs = []
    current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
    if current != ui_text:
        msgs.append("sources/shares.json is stale; run python3 scripts/build_shares.py")
    want_json = _pin_generated_at(dumps(cat))
    have_json = _pin_generated_at(
        DERIVED_JSON.read_text(encoding="utf-8") if DERIVED_JSON.is_file() else "{}"
    )
    if have_json != want_json:
        msgs.append("data/derived/shares.json is stale; run python3 scripts/build_shares.py")
    want_csv = catalog_csv(cat)
    have_csv = DERIVED_CSV.read_text(encoding="utf-8") if DERIVED_CSV.is_file() else ""
    if have_csv != want_csv:
        msgs.append("data/derived/shares.csv is stale; run python3 scripts/build_shares.py")
    want_md = _pin_md(catalog_md(cat))
    have_md = _pin_md(DERIVED_MD.read_text(encoding="utf-8") if DERIVED_MD.is_file() else "")
    if have_md != want_md:
        msgs.append("data/derived/shares.md is stale; run python3 scripts/build_shares.py")
    return msgs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if any Shares output does not match a fresh build")
    args = parser.parse_args(argv)
    ui_text = build()
    cat = catalog(json.loads(ui_text))
    if args.check:
        msgs = stale_messages(ui_text, cat)
        if msgs:
            print("\n".join(msgs), file=sys.stderr)
            return 1
        print("sources/shares.json and data/derived/shares.* are up to date")
        return 0
    write_all(ui_text, cat)
    print(f"wrote {OUT.relative_to(REPO)} and {DERIVED_DIR.relative_to(REPO)}/shares.{{json,csv,md}} "
          f"({len(cat['countries'])} series, latest New Cars {cat['latest']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
