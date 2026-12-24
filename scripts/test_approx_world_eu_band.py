#!/usr/bin/env python3
"""Approximate 90 % World/EU band is wired, documented, and reuses existing helpers."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")
doc = (ROOT / "docs" / "architecture" / "44-uncertainty-bands.md").read_text(encoding="utf-8")

failed = []
def ok(cond, msg):
    if not cond:
        failed.append(msg)

ok("window.__bevApproxWorldEuBand" in html, "helper missing")
ok("WORLD_PASSENGER_REF = 91.7e6" in html, "must reuse the Builder's 91.7M world reference")
ok("Z90_OVER_Z95" in html, "must scale 95% CIs to 90%")
ok("aggregateBand(rows, weightFn, 'ci'" in html, "must reuse aggregateBand for fit uncertainty")
ok("approx. range" in html, "label missing")
ok("approx. 90 % band" not in html, "old 90 % band label still shown")
ok("uncatalogued" in html.lower() or "Uncatalogued" in html, "coverage bound not described")
ok("class=\"sh-agg\"" in html or "class='sh-agg'" in html, "Shares pinned row missing")
ok("aggRowHtml('World'" in html, "World pin missing")
ok("aggRowHtml('EU'" in html, "EU pin missing")
ok("mode !== 'modelled'" in html or "f.model && wholeOnly()" in html, "pins must be modelled-only")
ok("{ observed: true }" in html, "Standings should request a coverage-only observed band")
ok("order.push('World')" in html, "Trends hero should draw World")
ok("HERO_BAND" not in html and "shaded ribbon around World and EU" not in html,
   "Trends hero must stay free of the World/EU range")
ok("What is the approx. range around World and EU?" in html, "FAQ entry missing")
ok("## 11. Approximate range for World and EU" in doc, "docs §11 missing")
ok("ySum" not in html[html.find("window.__bevApproxWorldEuBand"):html.find("window.__bevApproxWorldEuBand")+2500],
   "helper should not invent a new weighted sum")
# Pins hidden in observed: requestAggBands bails when not modelled
ok("mode !== 'modelled' || !wholeOnly()" in html, "agg request must refuse Observed / non-whole")

if failed:
    raise SystemExit("FAIL\n - " + "\n - ".join(failed))
print("ok  approx world/eu band")
