#!/usr/bin/env python3
"""EN/DE chrome: toggle, navigator.language, localStorage, ?lang=, months, no decimal years in the formatter."""
from pathlib import Path
import sys, re

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

check("lang toggle exists", 'id="langToggle"' in H)
check("resolver reads ?lang=", "searchParams" in H and "bev-lang" in H)
check("resolver reads localStorage bev-lang", "localStorage.getItem(KEY)" in H or "localStorage.getItem('bev-lang')" in H)
check("de* from navigator.language maps to de", "navigator.language" in H and "indexOf('de')" in H)
check("t() and __bevSetLang are exposed", "__bevT" in H and "__bevSetLang" in H)
check("German nav has Rangliste and Quellen", "'nav.standings':'Rangliste'" in H and "'nav.sources':'Quellen'" in H)
check("Time Interval and Modelled names kept in DE", "'nav.speed':'Time Interval'" in H and "'modelled':'Modelled'" in H)
check("German month list has Okt and Mär", "'Okt'" in H and "'Mär'" in H)
check("month formatter goes through __bevMonthLabel / rankMonthLabel", "__bevMonthLabel" in H and "function rankMonthLabel" in H)
check("wmYearFmt uses month-year, not a decimal year", "function wmYearFmt" in H and "__bevMonthLabel" in H[H.find("function wmYearFmt"):H.find("function wmYearFmt")+400])
check("data-i18n on primary nav", 'data-i18n="nav.trends"' in H and 'data-i18n="nav.standings"' in H)
check("hero title and how-the-numbers keys exist", 'data-i18n="hero.title"' in H and 'data-i18n="hero.method"' in H)
check("search placeholder is localisable, country names stay English in the hint", "Austria, Norway, Indonesia" in H and 'data-i18n-placeholder="hero.search.ph"' in H)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  german ui")
