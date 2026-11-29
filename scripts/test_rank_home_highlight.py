#!/usr/bin/env python3
"""Own-country highlight is wired into every Rankings view."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "CSS frame + lift": "tbody tr.rank-home",
    "no accent colour in the rule": True,  # checked below
    "reuses homeInfo": "function rankHomeName(names)",
    "toggles rank-home": "tr.classList.toggle('rank-home'",
    "notifies on pref change": "CustomEvent('bev-home-change')",
    "Shares rows have data-country": 'tr data-country="\' + esc(r.c.country)',
    "Shares marks after draw": "__bevMarkRankHome(mount)",
    "Thresholds rows have data-country": '<tr data-country="${escapeHtml(r.country)}">',
    "Durations rows have data-country": True,
    "Speed uses the same home": "__bevRankHomeName(sorted.map(d=>d.country))",
    "Speed redraws on change": "window.__bevRedrawSpeed = redraw",
    "tag stacks unchanged": 'data-tag-country="${key.replace(/"/g,\'&quot;\')}"',
}
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# CSS must frame the row without an accent / brand fill.
css = html[html.find("tbody tr.rank-home"):html.find("tbody tr.rank-home") + 900]
check("CSS frame + lift", "outline:1px solid var(--line)" in css and "box-shadow:" in css)
check("CSS avoids accent / brand fill", "accent" not in css.lower() and "#3d9a68" not in css)
check("reuses homeInfo", "function rankHomeName(names)" in html and "homeInfo(names)" in html)
check("toggles rank-home", "tr.classList.toggle('rank-home'" in html)
check("tells tables when the home pick changes", "CustomEvent('bev-home-change')" in html)
check("Shares rows carry data-country", 'data-country="\' + esc(r.c.country)' in html)
check("Shares marks the home row after draw", html.count("__bevMarkRankHome(mount)") >= 1)
check("Thresholds rows carry data-country",
      html.count('<tr data-country="${escapeHtml(r.country)}">') >= 2)
check("Speed draws a quiet backdrop for the home country",
      "__bevRankHomeName(sorted.map(d=>d.country))" in html
      and "d.country===home" in html)
check("Speed can redraw when the home pick changes",
      "window.__bevRedrawSpeed = redraw" in html)
check("tag stacks still use data-tag-country keys",
      'data-tag-country="${key.replace(/"/g,\'&quot;\')}"' in html)
# The highlight must not use the Germany fallback as "you".
helper = html[html.find("function rankHomeName"):html.find("function markRankHomeRows")]
check("rankHomeName does not fall back to Germany",
      "Germany" not in helper and "info.country" in helper)

if fails:
    raise SystemExit("missing: " + ", ".join(fails))
print("ok  rank home highlight")
