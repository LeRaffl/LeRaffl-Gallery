#!/usr/bin/env python3
"""Seven small UI bugs found on 2026-12-27 stay fixed (index.html).

Run:  python scripts/test_small_ui_fixes.py   (two checks need node on PATH)

1. Column heads of the rankings and the Sources table stay in view.
2. Time Interval names the same month as Thresholds for the same date.
3. The gallery's filter column slides under the navigation, not over it.
4. The five German tabs fit in one row on 375 and 360px phones.
5. Each line on the home chart has its own colour, diesel is the lighter brown in
   Raw Data and in Fleet, and the German Raw Data chart has no English words.
6. A feedback list that cannot be loaded says so.
7. "How the numbers work" lands on what is modelled, not on the tags.
"""
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f" ({detail})" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def grab(name):
    """Source of one function, by counting braces."""
    i = re.search(r"^[ \t]*(?:async )?function %s\s*\(" % name, SRC, re.M).start()
    depth = 0
    for k in range(SRC.index("{", SRC.index(")", i)), len(SRC)):
        depth += (SRC[k] == "{") - (SRC[k] == "}")
        if depth == 0:
            return SRC[i:k + 1]


def node(js):
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


# 1 ── column heads
check("shared ranking heads take their offset from --head-top", "position:sticky;top:var(--head-top,0px);z-index:2;" in SRC)
check("no later rule pins a ranking head back to the top edge",
      not re.search(r"#(shares|thresholds|durations|speed)Mount thead th\{[^}]*top:0", SRC))
check("the offset is set on the tab, where --chrome-h is the measured height", "\n.tab{--head-top:var(--chrome-h)}" in SRC)
# In a card that scrolls, the offset would push the heads over the first rows.
check("a card that scrolls has no offset", "\n.tablecard{--head-top:0px}" in SRC)
takes = re.findall(r"([^{}]*)\{--head-top:inherit;([^}]*)\}", SRC)
for mount in ("#sharesMount", "#thresholdsMount", "#durationsMount", "#speedMount"):
    check(f"{mount} lets its heads stick below the navigation", any(mount in sel for sel, _ in takes))
check("only cards that do not scroll take the offset",
      takes and all(body in ("overflow:visible", "overflow-x:clip") for _, body in takes))
check("a row reached with Shift+Tab stops below the heads", ".rank-table tbody :is(a,button,summary){scroll-margin-top:" in SRC)
check("the phone's year axis takes it too", "position:sticky;top:var(--head-top,0px);z-index:3;" in SRC)

# 2 ── months
if shutil.which("node"):
    diff = node("const calendarYearOrNaN = () => NaN;\n" + grab("yearsIndexToDate") + "\n" + grab("yearToPeriod") + """
const diff = [];
for (let y = 2012; y < 2061; y += 0.0137) {
  const a = yearsIndexToDate(y).slice(0, 7), b = yearToPeriod(y);
  if (a !== b) diff.push([y.toFixed(3), a, b]);
}
console.log(JSON.stringify([diff.length, diff.slice(0, 3), yearToPeriod(NaN)]));""")
    check("Time Interval and Thresholds agree on every month", diff[0] == 0, f"{diff[0]} differ, e.g. {diff[1]}")
    check("no date stays no date", diff[2] == "")
else:
    print("SKIP months: node not found")

# 3 ── gallery filter column
side = max(int(z) for z in re.findall(r"^\.side\{[^}]*z-index:(\d+)", SRC, re.M))
nav = min(int(z) for z in re.findall(r"^\.tabs\{[^}]*?z-index:(\d+)", SRC, re.M))
check("filter column is below the navigation", side < nav, f"{side} vs {nav}")

# 4 ── tabs on a phone: the German labels are 268px of text at 14px
phone = re.search(r"@media \(max-width:380px\)\{(\n  \.nav-primary .*?)\n\}", SRC, re.S)
pad = re.search(r"\.nav-primary \.tablink\.active\{padding-left:(\d+)px;padding-right:\1px\}", phone.group(1)) if phone else None
check("German tabs fit in one row at 360px", bool(pad) and 268 + 5 * 2 * int(pad.group(1)) + 2 * 10 <= 360)

# 5 ── colours and fuel names
series = re.findall(r"#[0-9a-f]{6}", re.search(r"var SERIES = \[(.*?)\]", SRC).group(1))
pool = re.findall(r"'(\w+)'", re.search(r"var POOL = \[(.*?)\]", SRC).group(1))
check("a colour for every country line (pool and home)", len(set(series)) == len(series) >= len(pool) + 1)
check("World and EU take no colour from the country palette", "SERIES[used++%SERIES.length]" in SRC)


def lightness(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r ** 2.2 + 0.7152 * g ** 2.2 + 0.0722 * b ** 2.2


fleet = dict(re.findall(r"(\w+):\s*'(#[0-9a-f]{6})'", re.search(r"const colorMap = \{(.*?)\}", SRC, re.S).group(1)))
check("diesel is the lighter brown in Fleet, as in Raw Data", lightness(fleet["DIESEL"]) > lightness(fleet["PETROL"]))
stack = re.findall(r"key:'(\w+)'", re.search(r"const categoryDefs = \[(.*?)\];", SRC, re.S).group(1))
raw_order = re.findall(r"'(\w+)'", re.search(r"const ORDER = \[(.*?)\]", SRC).group(1))
check("petrol comes before diesel in both stacks",
      stack.index("PETROL") < stack.index("DIESEL") and raw_order.index("PETROL") < raw_order.index("DIESEL"))
for en, de in (("Petrol", "Benzin"), ("Other", "Sonstige"), ("Fuels: ", "Antriebe: "), ("Selected", "Gewählt"),
               ("TOTAL (all bands)", "TOTAL (alle Antriebe)"), (" (FCEV not separated)", " (FCEV nicht getrennt)")):
    raw = SRC[SRC.index("const LAB = {BEV:'BEV'"):SRC.index("// -------- Plotly chart download helper")]
    check(f"Raw Data: {en.strip()} has its German", f"bevTr('{en}', '{de}')" in raw)

# 6 ── feedback list
class Ids(HTMLParser):
    found = []

    def handle_starttag(self, tag, attrs):
        self.found += [v for k, v in attrs if k == "id"]


Ids().feed(SRC)
twice = [i for i, n in Counter(Ids.found).items() if n > 1]
# #fbError belongs to the form: a second one takes the messages of a failed submission.
check("no id is used twice", len(Ids.found) > 300 and not twice, str(twice))
if shutil.which("node"):
    out = node("""
const FB_API = 'x', els = {}, console_ = console;
const document = {getElementById: id => els[id] = els[id] || {hidden: false, innerHTML: '', querySelectorAll: () => []}};
const fbRenderThread = () => '<div></div>';
const FB_STATE = {};
let answer;
const fetch = async () => { if (!answer) throw new Error('offline'); return answer; };
console = {...console, warn() {}};
""".replace("console = ", "globalThis.console = ") + grab("fbLoad") + "\n" + grab("fbRender") + """
const shown = () => ['fbLoadError', 'fbEmpty'].filter(id => !document.getElementById(id).hidden);
async function load(a, cat) {
  answer = a;
  Object.assign(FB_STATE, {issues: [], loaded: false, failed: false, sort: 'newest', filters: {cat, status: 'all', search: ''}});
  await fbLoad();
  return shown();
}
const one = {ok: true, json: async () => ({issues: [{number: 1, title: 'a', body: '', category: 'bug', status: 'open'}]})};
(async () => {
  const r = {bad: await load({ok: false, status: 502}, 'all'), offline: await load(null, 'all')};
  FB_STATE.issues.unshift({number: 2, title: 'b', body: '', category: 'bug', status: 'open'}); fbRender();
  r.sentAfterFailure = shown();
  r.filtered = await load(one, 'idea');
  r.fine = await load(one, 'all');
  console_.log(JSON.stringify(r));
})();""")
    check("a failed load shows the error, not the empty filter text",
          out["bad"] == ["fbLoadError"] and out["offline"] == ["fbLoadError"], str(out))
    check("a topic sent after a failed load is shown", out["sentAfterFailure"] == [], str(out))
    check("filters without a match still say so", out["filtered"] == ["fbEmpty"] and out["fine"] == [], str(out))
else:
    print("SKIP feedback: node not found")

# 7 ── FAQ
faq = SRC[SRC.index("const FAQ_DATA = ["):]
first = re.findall(r"\n  \{ tag: '\w+', label: '\w+', q: '([^']*)'", faq)[:3]
check("the FAQ opens with the project, the model and the forecast question",
      first == ["What does this project do?", "What exactly is being modeled?", "Is this a forecast?"], str(first))

if fails:
    print(f"\n{len(fails)} failed")
    sys.exit(1)
print("ok  small UI fixes")
