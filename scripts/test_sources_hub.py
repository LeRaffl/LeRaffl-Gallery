#!/usr/bin/env python3
"""One Sources view: origin, status, freshness, window, links and the calendar.

The Sources tab replaced the separate "Data freshness" tab. Both read
sources/schedule.json, so there is one table (source link, status pill, data
month, fetch date, publication window, source page / A4 brief / social card)
and one release calendar below it. Chart cards carry an inline source line
that points at the country's row (#sources?c=<Country>).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "tab": 'id="tab-sources"',
    "mount": 'id="sourcesHub"',
    "search": 'id="sourcesSearch"',
    "sort": 'id="sourcesSort"',
    "status chips": 'id="sourcesSummary"',
    "calendar in the same tab": 'id="schedCalendar"',
    "fetch schedule against location": "new URL('sources/schedule.json', location.href)",
    "source page path": "sources/' + r.slug + '.html'",
    "flyer path": "sources/flyer/' + r.slug + '.html'",
    "social path": "sources/flyer/' + r.slug + '_social.html'",
    "official source link": 'target="_blank" rel="noopener" title="${esc(srcName)}"',
    "status pill": 'class="pill pill--${esc(r.status)}"',
    "month-year data": "monthLabel(r.latest_period)",
    "fetch date": "dayLabel(r.last_render)",
    "publication window": "windowText(r)",
    "behind text": "function behindText(r)",
    "rank table": 'class="rank-table"',
    "region grouping": 'class="src-group"',
    "short cadence from interval": "interval === 'monthly'",
    "focus from card link": "/[?&]c=([^&]*)/",
    "source page icon": "Source page",
    "A4 icon": "A4 brief",
    "social icon": "Social card",
    "static directory link": 'href="sources/"',
    "briefs link": 'href="sources/flyer/"',
    "inline source line": "function sourceInlineLine(",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))

# the old second view must be gone, not just hidden
for gone in ('id="tab-schedule"', 'id="schedMount"', 'id="schedSearch"', 'href="#schedule"', "btn--source"):
    if gone in html:
        raise SystemExit("leftover of the old freshness view: " + gone)

# every status schedule.json can emit has a pill style and a label
sched = json.loads((ROOT / "sources" / "schedule.json").read_text(encoding="utf-8"))
for status in {c["status"] for c in sched["countries"]}:
    if f".pill--{status}" not in html:
        raise SystemExit(f"no .pill--{status} style")
    if f"{status}:'" not in html:
        raise SystemExit(f"no label for status {status}")

# Wholesale and 4-Wheelers stay out of hard-coded labels
tab = html.split('id="tab-sources"', 1)[1].split('id="tab-shares"', 1)[0]
if ">Wholesale<" in tab or "textContent = 'Wholesale'" in html:
    raise SystemExit("Sources view hardcodes a Wholesale label")
print("ok  sources view")
