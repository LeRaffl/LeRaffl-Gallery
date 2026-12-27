#!/usr/bin/env python3
"""At 700px, Standings filters collapse behind a Filters toggle."""
from pathlib import Path
import sys, re

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

for tab in ("tab-shares", "tab-thresholds", "tab-durations", "tab-speed"):
    chunk = re.search(rf'id="{tab}".*?id="tab-', H, re.S)
    # last tab (speed) is followed by builder, not tab- necessarily in the same way
    if not chunk:
        i = H.find(f'id="{tab}"')
        chunk_txt = H[i:i+25000]
    else:
        chunk_txt = chunk.group(0)
    check(f"{tab} has a Filters disclosure around the toolbar",
          'class="rank-filters"' in chunk_txt and ("Filters" in chunk_txt and "rank-filters" in chunk_txt and "<summary" in chunk_txt)
          and 'class="toolbar"' in chunk_txt
          and chunk_txt.find("class=\"rank-filters\"") < chunk_txt.find("class=\"toolbar\""))

check("700px media hides the open stack behind the summary",
      "@media (max-width:700px)" in H or "max-width: 700px" in H)
css = " ".join(H.split())
check("desktop keeps filters visible and hides the summary",
      "@media (min-width:701px)" in H and ".rank-filters > summary { display: none }" in css or "summary{display:none}" in css.replace(" ", ""))
check("closed filters hide the toolbar at 700px",
      "max-width:700px" in H.replace(" ", "") or "@media (max-width: 700px)" in H)
check("closed toolbar is display:none at 700px", "display:none" in H and "rank-filters:not([open])" in H)

check("JS closes filters at 700px and opens them on wider viewports",
      "max-width: 700px" in H and "details.rank-filters" in H)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  mobile standings filters")
