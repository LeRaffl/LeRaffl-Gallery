#!/usr/bin/env python3
"""Ranking tables share typography, flags and mobile column disclosure."""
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
    "mobile hides secondary": ".rank-col-secondary,",
    "mobile hides tags": "#sharesMount .col-tags,",
    "mobile hides threshold points": "rank-col-point",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
# Must not reintroduce a decimal-year display in the threshold formatter.
fmt_block = html.split("function fmt(res){")[1].split("const f20")[0]
assert "toFixed(2)" not in fmt_block, "threshold fmt still prints a decimal year"
print("ok  ranking table shared style")
