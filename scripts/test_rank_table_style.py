#!/usr/bin/env python3
"""Ranking tables share typography, flags, wrapping and compact variants."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "shared month label": "function rankMonthLabel",
    "shared flag helper": "function rankFlagHtml",
    "shared country cell": "function rankCountryCell",
    "shared table class": 'class="tablecard__table rank-table"',
    "secondary column class": "rank-col-secondary",
    "mobile disclosure": "rank-row-more",
    "shares uses shared table": '#sharesMount table',
    "thresholds uses flags": "rankCountryCell(r.country",
    "durations uses flags": "rankCountryCell(r.country",
    "thresholds month-year dates": "text: rankMonthLabel(dstr)",
    "no decimal-year fallback in thresholds": "return { text: '—', val: null };",
    "data per labelled": "rankMonthLabel(r.data_per)",
    "compact variant helper": "function compactVariantLabel",
    "new used resold prefixes": "resale:'Resold'",
    "non-breaking space helper": "function rankNbsp",
    # Site style is "62.4%" with no space (test_percent_spacing.py); the
    # earlier NBSP form was reverted in the stack review fix.
    "percent has no space": "n.toFixed(1) + '%'",
    "country names nowrap": "white-space:nowrap",
    "mobile keeps tags on a wrap line": "grid-column:1 / -1",
    "mobile does not hide 20/50/80": "#tab-thresholds .rank-col-point{display:none !important}",
    "time interval is a table": "function renderSpeedTable",
    "speed table flags": "rankCountryCell(d.country",
    "speed month-year": "fmtYearMonth(d.yStart)",
}
failed = [name for name, needle in checks.items() if needle not in html]
# 20/50/80 must remain visible on a narrow screen (the old hide rule is gone).
if "mobile does not hide 20/50/80" in failed:
    failed.remove("mobile does not hide 20/50/80")
elif "#tab-thresholds .rank-col-point{display:none !important}" in html:
    failed.append("mobile still hides 20/50/80")
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
fmt_block = html.split("function fmt(res){")[1].split("const f20")[0]
assert "toFixed(2)" not in fmt_block, "threshold fmt still prints a decimal year"
print("ok  ranking table shared style")
