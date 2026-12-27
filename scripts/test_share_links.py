#!/usr/bin/env python3
"""Links that open the same chart: Builder, Compare, Fleet and Raw Data.

    python scripts/test_share_links.py

Runs the shared helper and Raw Data's country codes from index.html in Node.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def grab(start, end="\n}\n"):
    i = H.index(start)
    return H[i:H.index(end, i) + len(end)]


for tab in ("builder", "compare", "fleet", "rawdata"):
    check(f"{tab}: has the button", H.count(f'data-share-tab="{tab}"') == 1)
    check(f"{tab}: has a link behind it", f"shareableTab('{tab}'" in H or f"SHARE_LINKS.{tab} =" in H)
check("the button's text stands in both languages", H.count('data-de="Link kopieren">Copy link<') == 5)
check("the Fleet starts from an address with settings", "split('?')[0] === '#fleet'" in H)

countries = json.loads((ROOT / "series" / "index.json").read_text(encoding="utf-8"))["countries"]
js = """
const SHARE_LINKS = {}, handlers = [];
const window = { addEventListener: (t, f) => handlers.push(f) };
let location = { hash: '#tool', href: 'https://x/#tool' };
const go = h => { location = { hash: h, href: 'https://x/' + h }; handlers.forEach(f => f()); return location.hash; };
const history = { replaceState: (a, b, u) => { location = { hash: u.slice(u.indexOf('#')), href: u }; } };
""" + grab("function shareQuery(") + grab("function shareableTab(") + grab("  function nameCode(", "\n  }\n") + f"""
let state = 'World';
const link = shareableTab('tool', {{ read: () => [['c', state]], apply: p => {{ state = p.get('c') || 'World'; }} }});
const out = {{}};
out.early = go('#tool?c=Norway'), out.earlyState = state;      // before the data is there
link.start(); out.opened = state;                              // now it applies
state = 'South Korea,Chad'; link.changed(); out.changed = location.hash;
out.link = SHARE_LINKS.tool();
out.elsewhere = go('#other'); state = 'Chad'; link.changed(); out.untouched = location.hash;
out.back = go('#tool');                                        // the menu: settings stay
out.pasted = go('#tool?c=South%20Korea%2CChad'), out.pastedState = state;
state = 'World'; location = {{ hash: '#fresh', href: 'https://x/#fresh' }};
const fresh = shareableTab('fresh', {{ read: () => [['c', state]], apply: () => {{}} }});
fresh.start(); fresh.changed(); out.short = location.hash;
out.codes = {json.dumps([c["country"] for c in countries])}.map(nameCode);
console.log(JSON.stringify(out));
"""
r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
check("settings wait until the tool has its data", (r["earlyState"], r["opened"]) == ("World", "Norway"))
check("a change lands in the address, commas readable", r["changed"] == "#tool?c=South%20Korea,Chad")
check("the button's link is the address on the live site", r["link"] == "https://leraffl.github.io/LeRaffl-Gallery/" + r["changed"])
check("another tab's address stays alone", r["untouched"] == "#other")
check("coming back through the menu keeps the settings", r["back"] == "#tool?c=Chad")
check("a pasted link applies and is tidied", (r["pastedState"], r["pasted"]) == ("South Korea,Chad", "#tool?c=South%20Korea,Chad"))
check("nothing changed: the address stays short", r["short"] == "#fresh")
check("Raw Data: every country has its own three characters",
      len(set(r["codes"])) == len(countries) and all(len(c) == 3 for c in r["codes"]))
print()
print("FAILED: " + ", ".join(fails) if fails else "all good")
sys.exit(1 if fails else 0)
