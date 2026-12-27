#!/usr/bin/env python3
"""The observed group line in Builder and Compare, run in Node on made-up rows.

    python scripts/test_group_line.py

Pins four rules: a month is drawn once 10% of the group's weight has reported
it, it counts as settled from 80%, a lone quarterly figure counts in each of its
three months, and a row without a BEV count is unknown, never 0%.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

H = (Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")


def grab(start, end="\n  }\n"):
    i = H.index(start)
    return H[i:H.index(end, i) + len(end)]


consts = "\n".join(re.search(rf"^\s*const {n} = [\d.]+;", H, re.M)[0] for n in ("BAND_MIN_COVERAGE", "GROUP_MIN_COVERAGE"))
js = consts + """
const row = (period, BEV, TOTAL, time_interval = 'monthly') => ({ period, BEV, TOTAL, time_interval });
const CSV = {
  // Quarterly, stamped with the middle month: 30 of 300 is 10 of 100 a month.
  // Before that a yearly row with the total only, as ACEA's for 2022.
  Q: [row('2025-07', '', 1200, 'yearly'), row('2026-02', 30, 300, 'quarterly'), row('2026-05', 60, 300, 'quarterly')],
  M: ['01','02','03','04','05','06','07'].map(m => row('2026-' + m, 50, 100)),
  Tiny: [...['01','02','03','04','05','06','07'].map(m => row('2026-' + m, 1, 1)), row('2026-08', 1, 1)],
  // Labelled quarterly but one row a month: nothing to spread.
  Dense: ['01','02','03'].map((m, i) => row('2026-' + m, 10 * (i + 1), 100, 'quarterly'))
};
const WEIGHTS = { 'Q|vans': 70, 'M|vans': 25, 'Tiny|vans': 5, 'Dense|vans': 70 };
const fetchObsCsv = async c => CSV[c];
const normNumber = v => v === '' || v == null ? null : +v;
const periodToDateStr = p => p + '-01';
""" + grab("  function obsCounts(") + grab("  async function obsMonthlySteps(") + """
(async () => {
  const f = async (...a) => { const o = await obsMonthlySteps(...a, 'BEV'); return { ...o, ys: o.ys.map(y => +y.toFixed(1)) }; };
  console.log(JSON.stringify({ group: await f(['Q', 'M', 'Tiny'], ['vans']), dense: await f(['Dense', 'M'], 'vans'), one: await f(['Q'], 'vans') }));
})();
"""
r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
fails = []


def check(name, got, want):
    print(("ok   " if got == want else "FAIL ") + name + ("" if got == want else f": {got} != {want}"))
    if got != want:
        fails.append(name)


g = r["group"]
check("months: drawn from 10% of the weight, a 5% early reporter is not the group",
      g["labels"], [f"2026-0{m}" for m in range(1, 8)])
check("settled up to the last month with 80% of the weight", g["labels"][g["solid"]], "2026-06")
check("covered share of the early month", round(g["cov"][-1], 2), 0.3)
check("a lone quarterly figure counts in all three months: no jump inside a quarter",
      (len(set(g["ys"][:3])), len(set(g["ys"][3:6]))), (1, 1))
check("its size stays a third of the quarter", g["ys"][0], round(100 * (10 + 50 + 1) / 201, 1))
check("monthly rows labelled quarterly stay as they are", r["dense"]["ys"][:3], [30.0, 35.0, 40.0])
check("a row without a BEV count is left out, for a group and for one country",
      [p for p in g["labels"] + r["one"]["labels"] if p < "2026"], [])
check("a single country keeps its reported periods", (r["one"]["labels"], r["one"]["solid"]), (["2026-02", "2026-05"], 1))
sys.exit(1 if fails else 0)
