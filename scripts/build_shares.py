#!/usr/bin/env python3
"""Build the Shares table feed and the LLM-ready observed-share catalog.

`sources/shares.json` is what the Rankings "Shares" tab reads (observed
windows plus the fit coefficients the projection slider needs).

`data/derived/shares.json`, `shares.csv` and `shares.md` are the
machine-readable catalog for preparing posts: observed trailing-12-month
New-Car BEV shares only, no projections. Same windows as the tab, same
empty-cell rule (unknown, never 0).

Usage:
  python3 scripts/build_shares.py            # write the files
  python3 scripts/build_shares.py --check    # exit 1 if any output is stale
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import model_card as mc

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "sources" / "shares.json"
DERIVED_DIR = REPO / "data" / "derived"
DERIVED_JSON = DERIVED_DIR / "shares.json"
DERIVED_CSV = DERIVED_DIR / "shares.csv"
DERIVED_MD = DERIVED_DIR / "shares.md"

SCHEMA_VERSION = 1
SEGMENT = "New Cars"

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


def data_file_for(country: str) -> str | None:
    """Path of the Whole CSV, relative to the repo, or None if missing."""
    for name in (f"data/{country}.csv",):
        if (REPO / name).is_file():
            return name
    return None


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
    last_ends: list[str] = []
    for (country, variant), row in sorted(params.items(), key=lambda kv: kv[0][0]):
        if variant != "Whole":
            continue
        path = data_file_for(country)
        if not path:
            continue
        rows = mc.series_rows(path, "Whole")
        obs = all_windows(rows)
        if not obs:
            continue
        rel = mc.fit_reliability(row)
        rec = {
            "country": country,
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
        countries.append(rec)
        last_ends.append(obs[-1][0])
    latest = _mode_latest(last_ends)
    return {"latest": latest, "countries": countries}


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
    """Observed-only catalog for post preparation. No projections."""
    latest = data["latest"]
    notes = _source_notes()
    rows = []
    missing_iso = []
    for c in data["countries"]:
        iso = ISO_ALPHA2.get(c["country"])
        if not iso:
            missing_iso.append(c["country"])
            continue
        obs = c["obs"]
        end, bev = obs[-1][0], obs[-1][1]
        prev = _obs_share(obs, add_months(end, -1))
        yoy = _obs_share(obs, add_months(end, -12))
        rows.append({
            "country": c["country"],
            "iso": iso,
            "segment": SEGMENT,
            "rank": 0,
            "ttm_bev_share": bev,
            "window_end": end,
            "window_end_label": mc.period_label(end),
            "laggard": end < latest,
            "delta_vs_previous_month": None if prev is None else round(bev - prev, 6),
            "delta_vs_12_months_ago": None if yoy is None else round(bev - yoy, 6),
            "source_note": notes.get(c["country"], ""),
        })
    if missing_iso:
        raise SystemExit(
            "build_shares: no ISO alpha-2 for " + ", ".join(missing_iso)
            + ". Add them to ISO_ALPHA2."
        )
    rows.sort(key=lambda r: (-r["ttm_bev_share"], r["country"]))
    for i, row in enumerate(rows, 1):
        row["rank"] = i
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at_iso(),
        "segment": SEGMENT,
        "latest": latest,
        "latest_label": mc.period_label(latest),
        "contents": "observed_ttm_only",
        "countries": rows,
    }


CATALOG_FIELDS = [
    "country", "iso", "segment", "rank", "ttm_bev_share",
    "window_end", "window_end_label", "laggard",
    "delta_vs_previous_month", "delta_vs_12_months_ago", "source_note",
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
        "# Observed TTM BEV share of new cars",
        "",
        f"schema_version: {cat['schema_version']}",
        f"generated_at: {cat['generated_at']}",
        f"latest: {cat['latest_label']} ({cat['latest']})",
        "contents: observed_ttm_only — no projections.",
        "ttm_bev_share and the deltas are fractions (0–1). Empty deltas are unknown.",
        "laggard: the country's last full window ends before the latest common month.",
        "",
        "| rank | country | iso | ttm_bev_share | window_end | laggard | d_month | d_year | source_note |",
        "| ---: | --- | --- | ---: | --- | --- | ---: | ---: | --- |",
    ]
    def fmt(value):
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.4f}"
        if isinstance(value, bool):
            return "yes" if value else ""
        return str(value)
    for row in cat["countries"]:
        lines.append(
            "| {rank} | {country} | {iso} | {share} | {end} | {lag} | {dm} | {dy} | {src} |".format(
                rank=row["rank"],
                country=row["country"],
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
          f"({len(cat['countries'])} countries, latest {cat['latest']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
