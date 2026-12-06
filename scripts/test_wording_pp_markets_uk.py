#!/usr/bin/env python3
"""Static test for owner-approved wording changes in index.html (2026-10-29).

Run:  python scripts/test_wording_pp_markets_uk.py
 - Durations 'Numerical speed' is a slope in percentage points per year -> 'pp/year' (not '%/year')
 - hero lede does not claim the figures are open data, and does not say '40+ markets'
 - Fleet picker / chart footer show 'UK' (display only; data key stays 'United Kingdom')
"""
import pathlib, re, sys
HTML = (pathlib.Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
checks = [
    ("no '%/year' / '%/yr' left", not re.search(r"%/(year|yr)", HTML)),
    ("durations cells use pp/year", "' pp/year'" in HTML),
    ("tag tooltip uses pp/yr", "' pp/yr'" in HTML),
    ("Numerical speed header explains pp", 'data-k="_speed" title="${bevTr(\'Steepest slope' in HTML),
    ("hero lede does not claim open data",
     "Updated as new figures land. Not every market counts the same thing." in HTML
     and "Open data." not in HTML and "40+ markets" not in HTML),
    ("fleet display helper", "function fleetDisplayName(name){ return name === 'United Kingdom' ? 'UK' : name; }" in HTML),
    ("fleet option label uses helper",
     "opt.textContent = fleetDisplayName(label)" in HTML
     and "usedInWholeMark(c, 'whole')" in HTML),
    ("fleet chart footer uses helper", "selectedCountries.map(fleetDisplayName)" in HTML),
    ("fleet option value stays the data key", "opt.value = c;" in HTML),
    ("fleet option keeps full name searchable",
     "if (fleetDisplayName(label) !== label) bits.push(label);" in HTML
     and "opt.dataset.search = bits.join(' ');" in HTML),
    ("country picker search also matches dataset.search", "(o.dataset.search || '')" in HTML),
]
bad = [n for n, ok in checks if not ok]
for n, ok in checks: print(("PASS " if ok else "FAIL ") + n)
print(f"{len(checks)-len(bad)}/{len(checks)} passed"); sys.exit(1 if bad else 0)
