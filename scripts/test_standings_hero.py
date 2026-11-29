#!/usr/bin/env python3
"""Standings hero is a compact observed current-state summary."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "mount": 'id="standingsHero"',
    "hidden until standings": "stHero.hidden = family !== 'standings'",
    "leaders list": 'id="standingsHeroLeaders"',
    "home card": 'id="standingsHeroHome"',
    "world card": 'id="standingsHeroWorld"',
    "fetch against location": "new URL('sources/shares.json', location.href)",
    "observed only comment": "No modelled / extrapolated values.",
    "new cars": "Observed TTM · New cars",
    "top N": "const TOP_N = 5",
    "aggregates only if present": "AGG_NAMES",
    "home via __bevHomeInfo": "window.__bevHomeInfo",
    "repaint on home change": "window.addEventListener('bev-home-change', paint)",
    "month-year helper": "function monthLabel(key)",
    "nbsp percent": "n.toFixed(1) + '\\u00A0%'",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))

# Must not invent a World/EU share; the tile stays empty unless a catalog row exists.
hero = html.split("STANDINGS HERO.", 1)[1].split("SHARES TAB.", 1)[0]
if "World TTM" in hero or "worldShare" in hero or "BUILDER_GROUPS" in hero:
    raise SystemExit("hero invents an aggregate share")
if "modelledAt" in hero or "curve(" in hero:
    raise SystemExit("hero must stay observed-only")
# Not under the Trends hero
about = html.split('id="tab-about"', 1)[1].split('id="tab-faq"', 1)[0]
if "standingsHero" in about or "st-hero-leaders" in about:
    raise SystemExit("standings hero leaked onto Trends")
print("ok  standings hero")
