#!/usr/bin/env python3
"""Build sources/shares.json: trailing-12-month New-Car BEV and PHEV shares.

The Rankings "Shares" tab reads this file. CSV cells stay the source of
truth: an empty fuel cell is unknown, never 0, and a month is kept only
when a full window exists (the same window sizes as model_card.ttm_window,
applied at every period, not only the latest).

Usage:
  python3 scripts/build_shares.py            # write sources/shares.json
  python3 scripts/build_shares.py --check    # exit 1 if the file is stale
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import model_card as mc

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "sources" / "shares.json"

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if sources/shares.json does not match a fresh build")
    args = parser.parse_args(argv)
    text = build()
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print("sources/shares.json is stale; run python3 scripts/build_shares.py",
                  file=sys.stderr)
            return 1
        print("sources/shares.json is up to date")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    data = json.loads(text)
    print(f"wrote {OUT.relative_to(REPO)} "
          f"({len(data['countries'])} countries, latest {data['latest']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
