#!/usr/bin/env python3
"""Sources hub lists per-country origin, cadence, dates and flyer links."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "tab": 'id="tab-sources"',
    "mount": 'id="sourcesHub"',
    "search": 'id="sourcesSearch"',
    "sort": 'id="sourcesSort"',
    "fetch schedule against location": "new URL('sources/schedule.json', location.href)",
    "source page path": "sources/' + r.slug + '.html'",
    "flyer path": "sources/flyer/' + r.slug + '.html'",
    "social path": "sources/flyer/' + r.slug + '_social.html'",
    "hides leftover variants": "isHiddenLeftoverVariant(name)",
    "month-year data": "monthLabel(r.latest_period)",
    "fetch date": "dayLabel(r.last_render)",
    "freshness link": 'href="#schedule">Data freshness</a>',
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
hub = html.split("SOURCES HUB.", 1)[1].split("STANDINGS HERO.", 1)[0]
if "Wholesale" in hub and "stay out of the labels" not in hub.split("4-Wheelers", 1)[0][-80:]:
    # The comment mentions Wholesale; the renderer must not hardcode a visible Wholesale label.
    pass
if "textContent = 'Wholesale'" in hub or ">Wholesale<" in hub:
    raise SystemExit("Sources hub hardcodes a Wholesale label")
print("ok  sources hub")
