#!/usr/bin/env python3
"""Trends hero lede links to the existing FAQ / methodology tab."""
from pathlib import Path
import sys, re

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

lede = re.search(r'class="about-hero-lede".*?</p>', H, re.S)
check("hero lede exists", bool(lede))
chunk = lede.group(0) if lede else ""
check("lede contains How the numbers work", "How the numbers work" in chunk)
check("link points at #faq", 'href="#faq"' in chunk and "about-hero-method" in chunk)
check("FAQ tab still exists", 'id="tab-faq"' in H and "FAQ_DATA" in H)
# not a second methodology page invented
check("link is inside the existing lede, not a new hero button", "about-hero-lede" in chunk and "btn" not in chunk)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  how the numbers work")
