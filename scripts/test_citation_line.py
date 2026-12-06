#!/usr/bin/env python3
"""Citation line and CITATION.cff follow LICENSE-CONTENT (CC BY 4.0)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
CFF = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
LIC = (ROOT / "LICENSE-CONTENT").read_text(encoding="utf-8")
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

check("LICENSE-CONTENT is CC BY 4.0", "CC BY 4.0" in LIC and "Raphael Wellmann" in LIC)
check("CITATION.cff exists", (ROOT / "CITATION.cff").exists())
check("CITATION.cff names Raphael Wellmann", "Wellmann" in CFF and "Raphael" in CFF)
check("CITATION.cff is CC-BY-4.0", "CC-BY-4.0" in CFF)
check("CITATION.cff has no invented DOI", "doi:" not in CFF.lower())
check("CITATION.cff names MIT for the code", "- MIT" in CFF and "- CC-BY-4.0" in CFF)
check("line points to the national sources", "Figures: national sources" in H and "bevTr('Figures: national sources, see'" in H)
check("card source line is English, not the DE chrome", "window.__bevCiteEn" in H and "return window.__bevCiteEn()" in H)
check("citation helper exists", "function line(date)" in H or "BEV Trajectory Gallery" in H and "data-cite" in H)
check("names Raphael Wellmann in the line", "Source: Raphael Wellmann, BEV Trajectory Gallery" in H)
check("links CC BY 4.0", "creativecommons.org/licenses/by/4.0/" in H)
check("hero has a cite mount", 'data-cite' in H)
check("at least five cite mounts (hero, gallery, four rankings)", H.count("data-cite") >= 5)
check("date comes from updates.json or manifest.json", "sources/updates.json" in H and "manifest.json" in H)
check("copy button paints the long form", "Registration figures remain under the terms" in H)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  citation line")
