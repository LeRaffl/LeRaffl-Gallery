#!/usr/bin/env python3
"""The Speed / Time Interval ranking is an HTML table on screen."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# data-i18n attributes (German UI, #543) are not part of what these checks pin.
html = re.sub(r'\s+data-i18n(?:-[a-z]+)?="[^"]*"', "", (ROOT / "index.html").read_text(encoding="utf-8"))

checks = {
    "tab exists": 'id="tab-speed"',
    "nav label": 'href="#speed" class="tablink">Time Interval</a>',
    "table renderer": "function renderSpeedTable",
    "chart kept for export": "function renderSpeedChart",
    "export uses chart": "const svg=renderSpeedChart(",
    "month-year helper": "function fmtYearMonth",
    "duration not decimal only": "function fmtDurationYears",
    "flags": "rankCountryCell(d.country",
    "shared class": 'class="tablecard__table rank-table"',
    "interval column": 'class="speed-interval"',
    "home highlight hook": "__bevMarkRankHome(mount)",
    "redraw hook": "window.__bevRedrawSpeed = redraw",
}
failed = [name for name, needle in checks.items() if needle not in html]
# On-screen dates must not be YYYY-MM in fmtYearMonth.
fmt = html.split("function fmtYearMonth(y){")[1].split("function fmtDurationYears")[0]
if "rankMonthLabel" not in fmt:
    failed.append("fmtYearMonth is not a month-year label")
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
print("ok  speed ranking table")
