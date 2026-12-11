#!/usr/bin/env python3
"""One Sources overview: every country, its shares, freshness, source and briefs.

The Sources tab (#sources) is the single overview. It replaced the Data
freshness tab, sources/index.html, sources/flyer/index.html and the
schedule*.html / schedule.ics pages; those index pages are redirect stubs now.
One sortable table (modelled share now, 12-month share, latest month, status,
source, Brief / Card / Details), region briefs, the release calendar, and the
checked candidates in a <details>.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "tab": 'id="tab-sources"',
    "mount": 'id="sourcesHub"',
    "search": 'id="sourcesSearch"',
    "sort": 'id="sourcesSort"',
    "status chips": 'id="sourcesSummary"',
    "all chip": "chip('', rows.length",
    "calendar in the same tab": 'id="schedCalendar"',
    "region briefs": 'id="sourcesRegions"',
    "region modelled now": "groupModelNow(r.model, t)",
    "region sort": "REG_COLS",
    "region latest month": "r.last ? r.last[1] : null",
    "candidates collapsible": '<details id="sourcesCandidates"',
    "fetch schedule against location": "new URL('sources/schedule.json', location.href)",
    "shares feed": "loadJson('sources/shares.json'",
    "overview feed": "loadJson('sources/overview.json'",
    "modelled now from the fit": "1 - Math.exp(v1 * Math.pow(d, v2))",
    "ttm from obs": "r._ttm = obs ? obs[1] : null",
    "latest month from last": "r._last = c && c.last ? c.last[1] : null",
    "sortable headers": 'class="src-sort" data-sort=',
    "sort direction": "aria-sort=",
    "default sort ttm desc": "let sortKey = 'ttm', sortDir = 'desc';",
    "sort options": '<option value="model"',
    "source page path": "sources/' + r.slug + '.html'",
    "flyer path": "sources/flyer/' + r.slug + '.html'",
    "social path": "sources/flyer/' + r.slug + '_social.html'",
    "official source link": 'target="_blank" rel="noopener" title="${esc(srcName)}"',
    "status pill": 'class="pill pill--${esc(r.status)}"',
    "region grouping": 'class="src-group"',
    "focus from card link": "/[?&]c=([^&]*)/",
    "inline source line": "function sourceInlineLine(",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))

# the old views must be gone, not just hidden
for gone in ('id="tab-schedule"', 'id="schedMount"', 'href="#schedule"', "btn--source",
             'class="src-hub-links"', 'href="sources/flyer/"'):
    if gone in html:
        raise SystemExit("leftover of an old overview: " + gone)

# every status schedule.json can emit has a pill style and a label
sched = json.loads((ROOT / "sources" / "schedule.json").read_text(encoding="utf-8"))
for status in {c["status"] for c in sched["countries"]}:
    if f".pill--{status}" not in html or f"{status}:'" not in html:
        raise SystemExit(f"status {status}: no pill style or label")

# shares.json carries the newest single period for every Whole series
shares = json.loads((ROOT / "sources" / "shares.json").read_text(encoding="utf-8"))
whole = [c for c in shares["countries"] if c["variant"] == "Whole"]
missing_last = [c["country"] for c in whole if not c.get("last")]
if missing_last:
    raise SystemExit("no `last` in shares.json for: " + ", ".join(missing_last))
for c in whole:
    period, share, interval = c["last"]
    if not (0 <= share <= 1) or interval not in ("monthly", "quarterly"):
        raise SystemExit(f"bad last for {c['country']}: {c['last']}")

# overview.json: region briefs and candidates
ov = json.loads((ROOT / "sources" / "overview.json").read_text(encoding="utf-8"))
if not ov.get("regions") or "candidates" not in ov:
    raise SystemExit("overview.json lacks regions/candidates")
for r in ov["regions"]:
    if not (ROOT / "sources" / "flyer" / f"{r['slug']}.html").is_file():
        raise SystemExit(f"region brief missing: {r['slug']}")
    # all three numbers for every region: 12-month share, latest month, member fits
    if r.get("share") is None or not r.get("last") or not r.get("model"):
        raise SystemExit(f"region {r['slug']} lacks share / last / model in overview.json")
    if not (isinstance(r["last"][0], str) and 0 <= r["last"][1] <= 100):
        raise SystemExit(f"region {r['slug']}: bad last {r['last']}")
    if any(len(m) != 4 for m in r["model"]):
        raise SystemExit(f"region {r['slug']}: model rows must be [w, v1, v2, t0]")

# the old index pages only forward to #sources; target pages stay
for path, target in (("sources/index.html", "../#sources"),
                     ("sources/flyer/index.html", "../../#sources"),
                     ("schedule.html", "./#sources")):
    page = (ROOT / path).read_text(encoding="utf-8")
    if f'url={target}"' not in page or "location.replace" not in page or len(page) > 2000:
        raise SystemExit(f"{path} is not a redirect stub to {target}")
if list(ROOT.glob("schedule-*.html")) or (ROOT / "schedule.ics").exists():
    raise SystemExit("schedule-YYYY-MM.html / schedule.ics should be gone")
for keep in ("sources/germany.html", "sources/fleet.html", "sources/tags.html",
             "sources/flyer/germany.html", "sources/flyer/germany_social.html"):
    if not (ROOT / keep).is_file():
        raise SystemExit("target page missing: " + keep)

import build_source_pages as bsp
stub = bsp.redirect_stub("../#sources", "Data sources")
assert 'content="0; url=../#sources"' in stub and 'location.replace("../#sources")' in stub
payload = bsp.overview_payload([{"country": "EU", "slug": "eu", "share": 23.21, "delta": 6.94,
                                 "head": "h", "through": "Nov 2026",
                                 "last": ["2026-10", 29.84], "model": [(2.0, -0.5, 1.2, 2015.0)]}],
                               [{"country": "X", "slug": "x", "verdict": "lead",
                                 "summary": "s", "checked": "2026-07"}])
assert payload["regions"][0]["last"] == ["2026-10", 29.8]
assert payload["regions"][0]["model"] == [[2.0, -0.5, 1.2, 2015.0]]
assert payload["regions"][0]["share"] == 23.2 and payload["candidates"][0]["verdict_label"] == "Lead"
wf = (ROOT / ".github" / "workflows" / "build-manifest.yml").read_text(encoding="utf-8")
if "render_schedule.R'); build_schedule()" in wf or "schedule.ics" in wf.split("Commit manifest", 1)[-1][:400]:
    raise SystemExit("build-manifest.yml still renders schedule*.html / schedule.ics")
print("ok  sources overview")
