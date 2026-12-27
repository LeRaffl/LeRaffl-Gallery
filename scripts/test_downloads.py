#!/usr/bin/env python3
"""Pictures and files the page hands out: format, fonts, and the way to a phone.

    python scripts/test_downloads.py

Runs the download helpers from index.html in Node, with Plotly and the browser
replaced by doubles.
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


code = grab("function downloadPlotlyChart(") + grab("const IOS = ", ";\n") + \
    grab("function saveBlobAs(") + "function downloadBlobAs(b, n){ log.push('download ' + n); }\n"
js = """
const code = %s;
const wait = () => new Promise(r => setTimeout(r, 0));
async function run({ width = 1366, ua = 'Mozilla/5.0 (Windows NT 10.0)', share = null, can = true, plot = 'builderPlot' }, act) {
  const log = [], sent = [];
  const gd = { data: [1], layout: { margin: { t: 64, r: 28, b: 72, l: 56 },
    title: { text: 'T', x: 0, font: { family: '"Source Serif 4", Georgia, serif', size: 18 } } } };
  const Plotly = { toImage: async (fig, opts) => { sent.push({ fig, opts }); return 'data:'; } };
  const navigator = { userAgent: ua, platform: '', maxTouchPoints: 0,
    ...(share && { canShare: () => can, share: async f => { log.push('share ' + f.files[0].name + ' ' + f.files[0].type); if (share !== 'ok') throw { name: share }; } }) };
  const document = { getElementById: id => id === plot ? gd : { textContent: 'x' } };
  class File { constructor(p, n, o) { this.name = n; this.type = o.type; } }
  const f = new Function('log', 'window', 'document', 'Plotly', 'navigator', 'File', 'bevTr', 'alert', 'stampedFilename', 'saveDataUrlAs',
    code + 'return { downloadPlotlyChart, saveBlobAs };');
  const api = f(log, { innerWidth: width }, document, Plotly, navigator, File, e => e, () => log.push('alert'), n => n, (u, n) => log.push('saved ' + n));
  act(api); await wait(); await wait();
  return { log, sent, untouched: gd.layout.title.font.family.includes('Source Serif') };
}
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)';
const save = a => a.saveBlobAs({ type: 'text/csv;charset=utf-8' }, 'a.csv');
(async () => console.log(JSON.stringify({
  desk: await run({}, a => a.downloadPlotlyChart('builderPlot', 'b.png')),
  phone: await run({ width: 390 }, a => a.downloadPlotlyChart('builderPlot', 'b.png')),
  map: await run({ width: 390, plot: 'worldMapPlot' }, a => a.downloadPlotlyChart('worldMapPlot', 'm.png')),
  windows: await run({ share: 'ok' }, save),
  iphone: await run({ ua: IPHONE, share: 'ok' }, save),
  dismissed: await run({ ua: IPHONE, share: 'AbortError' }, save),
  late: await run({ ua: IPHONE, share: 'NotAllowedError' }, save),
  old: await run({ ua: IPHONE, share: 'ok', can: false }, save),
})))();
""" % json.dumps(code)
r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


def fmt(x):
    o = x["sent"][0]["opts"]
    return round(o["width"] / o["height"], 2), o["width"] * o["scale"]


check("a chart is 16:9", fmt(r["desk"]) == (1.78, 2400))
check("a chart from a phone is 4:5, 1080 wide", fmt(r["phone"]) == (0.8, 1080))
check("the map is 16:9 everywhere", fmt(r["map"]) == (1.78, 2800))
# Plotly writes a broken SVG for a font name with a number as its own word.
check("no font name with a number reaches the picture",
      all("Source Serif" not in json.dumps(r[k]["sent"]) for k in ("desk", "phone", "map")))
check("the chart on the page keeps its own font", r["desk"]["untouched"])
check("a chart is saved", r["desk"]["log"] == ["saved b.png"])
check("a computer downloads", r["windows"]["log"] == ["download a.csv"])
check("an iPhone opens the share sheet", r["iphone"]["log"] == ["share a.csv text/csv"])
check("a dismissed share sheet does nothing more", r["dismissed"]["log"] == ["share a.csv text/csv"])
check("a refused share sheet falls back to the download", r["late"]["log"][-1] == "download a.csv")
check("an iPhone that cannot share files downloads", r["old"]["log"] == ["download a.csv"])
print()
print("FAILED: " + ", ".join(fails) if fails else "all good")
sys.exit(1 if fails else 0)
