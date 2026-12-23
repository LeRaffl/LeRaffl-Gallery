#!/usr/bin/env python3
"""An empty ttm_bev_share is unknown on the site, never 0 % (#421).

params.csv leaves the field empty when a series has no full 12-month window.
normNumber('') is 0, so a group average or a top-N list that read the field
directly would count such a country as 0 % electric.

Run:  python3 scripts/test_ttm_empty.py
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    direct = [n for n, line in enumerate(html.splitlines(), 1)
              if re.search(r"normNumber\(\s*r\.ttm_bev_share\s*\)", line) and "=== '' ? NaN" not in line]
    if direct:
        print(f"FAIL: read ttm_bev_share through ttmBevShare(), lines {direct}")
        return 1
    func = re.search(r"function ttmBevShare\(r\)\{.*?\n\}", html, re.S)
    if not func:
        print("FAIL: ttmBevShare() not found in index.html")
        return 1
    if not shutil.which("node"):
        print("ok   no direct reads (node missing, helper not run)")
        return 0
    js = ("const {normNumber} = require('./assets/fit_core.js');\n" + func.group(0) + """
const bad = [['', NaN], [undefined, NaN], ['  ', NaN], ['0', 0], ['0.36', 0.36]]
  .filter(([raw, want]) => !Object.is(ttmBevShare({ttm_bev_share: raw}), want));
if (bad.length) { console.log('FAIL:', JSON.stringify(bad)); process.exit(1); }
""")
    run = subprocess.run(["node", "-e", js], cwd=ROOT, capture_output=True, text=True)
    if run.returncode:
        print(run.stdout + run.stderr)
        return 1
    print("ok   an empty 12-month share is unknown, a reported 0 stays 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
