#!/usr/bin/env python3
"""Primary nav is Trends / Charts / Standings / Sources / More; hashes stay valid."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# data-de* attributes (German UI) are not part of what these checks pin.
html = re.sub(r'\s+data-de(?:-[a-z]+)?="[^"]*"', "", (ROOT / "index.html").read_text(encoding="utf-8"))

checks = {
    "trends primary": 'href="#about" class="tablink nav-primary-link" data-nav="trends">Trends</a>',
    "charts primary": 'href="#gallery" class="tablink nav-primary-link" data-nav="charts">Charts</a>',
    "standings primary": 'href="#shares" class="tablink nav-primary-link" data-nav="standings">Standings</a>',
    "sources primary": 'href="#sources" class="tablink nav-primary-link" data-nav="sources">Sources</a>',
    "more primary": 'href="#rawdata" class="tablink nav-primary-link" data-nav="more">More</a>',
    "standings sub": 'data-for="standings"',
    "more sub": 'data-for="more"',
    "time interval hash": 'href="#speed" class="tablink">Time Interval</a>',
    "map under more": 'href="#worldmap" class="tablink">Map</a>',
    "family about trends": "about:'trends'",
    "family shares standings": "shares:'standings'",
    "family sources": "sources:'sources'",
    "family gallery charts": "gallery:'charts'",
    "family worldmap more": "worldmap:'more'",
    "family rawdata more": "rawdata:'more'",
    "sources tab": 'id="tab-sources"',
    # the Sources tab IS the overview now; sources/index.html only redirects
    "about card to sources": 'class="about-card about-card--link" href="#sources"',
    "wordmark home": '<a class="wordmark" href="#about">',
    "no shares table on about": True,
}
# About must not grow a mini ranking table under the hero.
about = html.split('id="tab-about"', 1)[1].split('id="tab-faq"', 1)[0]
if "sharesMount" in about or "id=\"sharesMount\"" in about:
    raise SystemExit("mini Shares table under the Trends hero")

failed = [name for name, needle in checks.items() if needle is not True and needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
# existing hashes still have their sections
for hid in ("about", "gallery", "shares", "thresholds", "durations", "speed",
            "worldmap", "builder", "compare", "rawdata", "fleet",
            "submit", "feedback", "faq", "sources"):
    if f'id="tab-{hid}"' not in html:
        raise SystemExit(f"missing section tab-{hid}")
# Data freshness is part of Sources now: no tab, no nav entry, old hash redirects
if 'id="tab-schedule"' in html or 'href="#schedule"' in html:
    raise SystemExit("Data freshness tab leftover: it lives in Sources now")
if "=== '#schedule'" not in html or "u.hash = '#sources'" not in html:
    raise SystemExit("#schedule no longer redirects to #sources")
if 'data-nav="tools"' in html or 'data-for="tools"' in html:
    raise SystemExit("Tools family leftover in the nav")
if 'data-for="trends"' in html:
    raise SystemExit("Trends should have no sub-bar after Map moved to More")
print("ok  nav area shells")
