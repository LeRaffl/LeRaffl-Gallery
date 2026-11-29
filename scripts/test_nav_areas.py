#!/usr/bin/env python3
"""Primary nav is Trends / Standings / Sources / Tools; hashes stay valid."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "trends primary": 'href="#about" class="tablink nav-primary-link" data-nav="trends">Trends</a>',
    "standings primary": 'href="#shares" class="tablink nav-primary-link" data-nav="standings">Standings</a>',
    "sources primary": 'href="#sources" class="tablink nav-primary-link" data-nav="sources">Sources</a>',
    "tools primary": 'href="#gallery" class="tablink nav-primary-link" data-nav="tools">Tools</a>',
    "trends sub overview": 'data-for="trends"',
    "standings sub": 'data-for="standings"',
    "time interval hash": 'href="#speed" class="tablink">Time Interval</a>',
    "charts under tools": 'href="#gallery" class="tablink">Charts</a>',
    "family about trends": "about:'trends'",
    "family shares standings": "shares:'standings'",
    "family sources": "sources:'sources'",
    "family gallery tools": "gallery:'tools'",
    "family worldmap trends": "worldmap:'trends'",
    "sources tab": 'id="tab-sources"',
    "sources link out": 'href="sources/"',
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
            "worldmap", "builder", "compare", "rawdata", "fleet", "schedule",
            "submit", "feedback", "faq", "sources"):
    if f'id="tab-{hid}"' not in html:
        raise SystemExit(f"missing section tab-{hid}")
print("ok  nav area shells")
