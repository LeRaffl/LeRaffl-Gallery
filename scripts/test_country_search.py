#!/usr/bin/env python3
"""Every country can be found by its German name too: "Norwegen", "Österreich",
"Oesterreich". Reads COUNTRY_NAMES_DE from index.html.

    python3 scripts/test_country_search.py
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
H = (REPO / "index.html").read_text(encoding="utf-8")
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


block = H.split("const COUNTRY_NAMES_DE = {", 1)[1].split("};", 1)[0]
names = {a or b: c for a, b, c in
         re.findall(r"(?:'([^']+)'|(\w+))\s*:\s*'([^']+)'", block)}
countries = set(json.loads((REPO / "sources" / "sources.json").read_text(encoding="utf-8")))
missing = sorted(countries - set(names))
check("every country has its German name in COUNTRY_NAMES_DE" + (f": {missing}" if missing else ""),
      not missing)
check("no name for a country the gallery does not have", not set(names) - countries)
check("spot checks", names.get("Austria") == "Österreich" and names.get("Norway") == "Norwegen"
      and names.get("Netherlands") == "Niederlande")
check("umlauts may be typed as ae, oe, ue", "'ae'" in H.split("Object.entries(COUNTRY_NAMES_DE)", 1)[1][:600])
check("Charts, its country picker and Sources ask searchAliasesFor()",
      H.count("searchAliasesFor(") >= 5)
check("region chips go by the country, not by its search words",
      "opts.nameOf || (o => o.value || o.textContent)" in H)
check("searching in a picker keeps what is already selected",
      "Object.defineProperty(sel, 'selectedOptions'" in H)
if fails:
    print(f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
