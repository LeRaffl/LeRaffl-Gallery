#!/usr/bin/env python3
"""Time Interval and Modelled keep their names and gain short subtitles."""
from pathlib import Path
import sys, re

ROOT = Path(__file__).resolve().parent.parent
# data-de* attributes (German UI) are not part of what these checks pin.
H = re.sub(r'\s+data-de(?:-[a-z]+)?="[^"]*"', "", (ROOT / "index.html").read_text(encoding="utf-8"))
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

speed = re.search(r'id="tab-speed".*?</h2>.*?<p class="rank-lede">', H, re.S)
chunk = speed.group(0) if speed else ""
check("Time Interval heading kept", "Time Interval" in chunk)
check("Time Interval subtitle is Years from 20% to 80%", "Years from 20% to 80%" in chunk)
check("nav still says Time Interval", 'href="#speed"' in H and "Time Interval" in H)
check("Modelled badge keeps the name", 'id="sharesModelledBadge"' in H and "Modelled" in H)
badge = re.search(r'id="sharesModelledBadge".*?</span></span>', H, re.S)
check("Modelled subtitle is Extrapolation, not a forecast", bool(badge) and "Extrapolation, not a forecast" in badge.group(0))
check("Modelled toggle keeps the name", 'data-mode="modelled"' in H and ">Modelled</button>" in H)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  standings subtitles")
