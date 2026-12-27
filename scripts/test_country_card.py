#!/usr/bin/env python3
"""The country card, the search and Compare's chips in index.html.

    python3 scripts/test_country_card.py

Runs the page's own functions in Node (skipped without Node): the rank on the
card is the place in the Shares table, the change is against the same month a
year earlier, and the search puts names before vehicle classes. The rest are
static checks on the wiring. No network, writes nothing.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
SHARES = ROOT / "sources" / "shares.json"
fails = []


def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  {info}" if info and not cond else ""))
    if not cond:
        fails.append(name)


def cut(start, end):
    i = H.index(start)
    return H[i:H.index(end, i) + len(end)]


# --- wiring ---
for ident in ("countryCard", "finder"):
    check(f"#{ident} is a dialog", f'<dialog id="{ident}"' in H)
check("both are reachable for the other tabs",
      "window.__bevCountryCard = " in H and "window.__bevFinder = " in H)
check("search opens from the header and from the start page", len(re.findall(r"<button[^>]*data-find", H)) >= 2)
check("the hash shim leaves #country? to the card", "#country?" in H[:H.index("<body")])
check("a card link does not switch the tab", re.search(r"function activateTabByHash\(\)\{[\s\S]{0,900}?#country\?", H))
check("the card has a link of its own", "SHARE_LINKS.country =" in H and 'data-share-tab="country"' in H)
check("a sheet on a phone takes a history entry and gives it back",
      "history.pushState({ ...history.state, layer: true }" in H and "if (history.state && history.state.layer) history.back();" in H)
for fn in ("rankCountryCell(r.country", "rankCountryCell(d.country"):
    check(f"rankings link names through {fn})", fn in H)
areas = re.findall(r"^    \['([a-z]+)', '", cut("const AREAS = [", "];"), re.M)
check("every area in the search is a tab", len(areas) >= 12 and all(f'id="tab-{a}"' in H for a in areas), str(areas))

# --- Compare ---
check("Compare lists its series as chips", 'id="compareSeries"' in H and 'class="cmp-chip' in H)
check("a chip can be removed by name", re.search(r"bevTr\([`']Remove ", H))
check("Compare adds series through the search", "function openCompareSearch(" in H and "window.__bevFinder({" in H)
check("the old numbered slots are gone", not re.search(r"compareSlot[123]|addCompareExtra|\.compare-slot", H))

# --- behaviour ---
if shutil.which("node"):
    js = """
const low = s => s;
%s
%s
const normalizeBase = v => ({ Whole:'whole', '':'whole' }[v||''] || String(v).toLowerCase());
const isHiddenLeftoverSeries = () => false;
const keyOf = c => c.variant_key || normalizeBase(c.variant) || 'whole';
const monthNo = key => +key.slice(0, 4) * 12 + (+key.slice(5, 7)) - 1;
const monthKey = n => Math.floor(n / 12) + '-' + String(n %% 12 + 1).padStart(2, '0');
const DATA = JSON.parse(require('fs').readFileSync(%s, 'utf8'));
%s
%s
const items = [
  { label:'Albania', sub:'New Heavy Trucks', typed:true, words:'albanien' },
  { label:'Sweden', sub:'New Vans', typed:true, words:'schweden' },
  { label:'Sweden', words:'schweden' }, { label:'Switzerland', words:'schweiz' },
  { label:'South Korea', words:'suedkorea sudkorea korea' }, { label:'Norway', sub:'Neue Transporter', typed:true, words:'norwegen' },
  { label:'Belgium', sub:'Neue schwere Lkw', typed:true, words:'belgien' }];
const find = q => items.map((it, i) => [score(it, plain(q)), i, it]).filter(h => h[0] < 9)
  .sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(h => h[2].label + (h[2].typed ? '*' : ''));
const out = { find: Object.fromEntries(['schw','sweden','norwegen transporter','südkorea','lkw','zzz'].map(q => [q, find(q)])) };
out.rank = DATA.countries.filter(c => c.obs && c.obs.length).map(c => { const r = rankOf(c); return [c.country, keyOf(c), r && r.place, r && r.of]; });
out.change = change([['2025-05', .1], ['2025-06', .2], ['2026-05', .3], ['2026-06', .45]]);
out.noChange = change([['2026-05', .3], ['2026-06', .45]]);
console.log(JSON.stringify(out));
""" % (cut("  const plain = s =>", ";\n"), cut("  function score(item, q){", "\n  }\n"), json.dumps(str(SHARES)),
       cut("  function rankOf(rec){", "\n  }\n"), cut("  function change(obs){", "\n  }\n"))
    run = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    check("the page's functions run", run.returncode == 0, run.stderr[:400])
    out = json.loads(run.stdout) if run.returncode == 0 else {"find": {}, "rank": []}
    want = {"schw": ["Sweden", "Switzerland", "Sweden*", "Belgium*"], "sweden": ["Sweden", "Sweden*"],
            "norwegen transporter": ["Norway*"], "südkorea": ["South Korea"], "lkw": ["Belgium*"], "zzz": []}
    for q, names in want.items():
        check(f"search {q!r}", out["find"].get(q) == names, str(out["find"].get(q)))
    check("change is against the same month a year earlier", abs(out.get("change", 0) - 25) < 1e-9 and out.get("noChange", 0) is None)

    # the same places, worked out here from the published file
    data = json.loads(SHARES.read_text(encoding="utf-8"))
    latest = {("whole" if v in ("", "Whole") else v.lower()): m for v, m in data["latest_by_variant"].items()}
    place = {}
    by_class = {}
    for c in data["countries"]:
        by_class.setdefault(c.get("variant_key") or "whole", []).append(c)
    for key, rows in by_class.items():
        at = []
        for c in rows:
            seen = [o for o in c.get("obs") or [] if o[0] <= latest.get(key, data["latest"])]
            if seen:
                at.append((-seen[-1][1], c["country"].lower(), c["country"]))
        for i, (_, _, name) in enumerate(sorted(at), 1):
            place[(name, key)] = (i, len(at))
    wrong = [r for r in out["rank"] if r[2] and place.get((r[0], r[1])) != (r[2], r[3])]
    check("the rank on the card is the place in the Shares table", out["rank"] and not wrong, str(wrong[:4]))
else:
    print("skip  node not installed: behaviour checks")

if fails:
    print(f"\n{len(fails)} failed")
    sys.exit(1)
print("ok  country card, search, Compare chips")
