#!/usr/bin/env python3
"""Chart count stays on Charts; tab headers share one quieter layout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "sync helper": "function syncChartStats",
    "hidden unless gallery": "el.hidden = (id !== 'gallery')",
    "activate calls sync": "if (typeof syncChartStats === 'function') syncChartStats();",
    "pager calls sync": "stats.innerHTML=`<span class=\"badge\">${bevTr(`Showing ${shown} of ${total} charts`, `${shown} von ${total} Diagrammen`)}</span>`;\n  if (typeof syncChartStats === 'function') syncChartStats();",
    "stats hidden rule": "#stats[hidden]{display:none !important}",
    "calmer tablecard": ".tablecard{\n  border:0;",
    "no zebra": ".tablecard tbody tr:nth-child(even){\n  background:transparent;",
    "quieter heading clusters": "h2 .fb-ctx-cluster{\n  margin-left:8px;\n  opacity:.4;",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
print("ok  tab layout cleanup")
