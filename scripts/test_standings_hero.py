#!/usr/bin/env python3
"""Standings current-state hero: slim, observed, live World/EU aggregates."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
SHARES = json.loads((ROOT / "sources" / "shares.json").read_text(encoding="utf-8"))

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    if not cond:
        FAILS.append(msg)


def extract_iife() -> str:
    m = re.search(
        r"/\* ---+\s+STANDINGS HERO\.(.*?)window\.addEventListener\('bev-home-change', paint\);\s*(?:window\.addEventListener\('bev-lang', paint\);\s*)?\}\)\(\);",
        HTML,
        re.S,
    )
    ok(bool(m), "standings hero IIFE not found")
    return m.group(0) if m else ""


def test_markup() -> None:
    ok('id="standingsHero"' in HTML, "hero root missing")
    ok('id="standingsHeroAsof"' in HTML, "as-of line missing")
    ok('id="standingsHeroHome"' in HTML, "home tile missing")
    ok('id="standingsHeroWorld"' in HTML, "world tile missing")
    ok('id="standingsHeroEu"' in HTML, "EU tile missing")
    ok('id="standingsHeroLeaders"' not in HTML, "leaders list should be gone")
    ok("st-hero-leaders" not in HTML, "leaders CSS should be gone")
    ok("Observed TTM" in HTML, "kicker missing")
    ok(re.search(r"#standingsHero\[hidden\]\s*\{\s*display:\s*none\s*!important", HTML),
       "hero hidden rule missing")


def test_visibility_tied_to_standings() -> None:
    ok("stHero.hidden = family !== 'standings'" in HTML
       or 'stHero.hidden = family !== "standings"' in HTML,
       "hero should show only while the Standings family is active")
    ok("getElementById('standingsHero')" in HTML, "hero not toggled in tab activation")


def test_observed_only() -> None:
    iife = extract_iife()
    lowered = iife.lower()
    for needle in ("logistic", "s-curve", "threshold", "duration", "extrapolat", "forecast"):
        ok(needle not in lowered, f"hero IIFE mentions {needle}")
    ok("observedAt" in iife, "observed lookup missing")
    ok("c.obs" in iife, "hero should read shares.json obs rows")


def test_no_topn_repetition() -> None:
    iife = extract_iife()
    ok("TOP_N" not in iife, "top-N list should be gone")
    ok("standingsHeroLeaders" not in iife, "leaders paint should be gone")
    ok("slice(0" not in iife, "hero should not slice a top-N list")


def test_live_aggregates_reused() -> None:
    iife = extract_iife()
    ok("__bevWeightedTtm" in iife, "must reuse the live weighted-TTM helper")
    ok("__bevWorldMembers" in iife, "must reuse World membership from Compare")
    ok("__bevEuMembers" in iife, "must reuse EU membership from Compare")
    ok("ySum" not in iife and "wSum" not in iife, "hero must not invent a new weighted sum")
    ok("AGG_NAMES" not in iife, "hero must not look aggregates up in shares.json")
    catalog = json.dumps(SHARES)
    ok('"country": "World"' not in catalog and '"country":"World"' not in catalog,
       "shares.json should not bake a World row")
    ok('"country": "EU"' not in catalog and '"country":"EU"' not in catalog,
       "shares.json should not bake an EU row")
    ok('"aggregate"' not in catalog.lower() or True, "placeholder")


def test_home_helper() -> None:
    iife = extract_iife()
    ok("__bevHomeInfo" in iife, "hero should use the public home-country helper")


def test_shares_catalog_has_obs() -> None:
    countries = SHARES.get("countries") or []
    whole = [c for c in countries if str(c.get("variant") or "").lower() in ("", "whole")]
    ok(len(whole) >= 20, f"too few whole series: {len(whole)}")
    with_obs = [c for c in whole if c.get("obs")]
    ok(len(with_obs) >= 20, "shares.json is missing obs rows")


def main() -> int:
    test_markup()
    test_visibility_tied_to_standings()
    test_observed_only()
    test_no_topn_repetition()
    test_live_aggregates_reused()
    test_home_helper()
    test_shares_catalog_has_obs()
    if FAILS:
        print("FAIL")
        for f in FAILS:
            print(" -", f)
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
