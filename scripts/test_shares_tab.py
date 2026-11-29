#!/usr/bin/env python3
"""The Shares ranking tab is wired into the gallery page."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")

checks = {
    "tab markup": 'id="tab-shares"',
    "sub-nav": 'href="#shares" class="tablink">Shares</a>',
    "family map": "shares:'rankings'",
    "primary rankings link": 'href="#shares" class="tablink nav-primary-link" data-nav="rankings"',
    "loads shares.json": "sources/shares.json",
    "fetch bypasses base href": "new URL('sources/shares.json', location.href)",
    "observed default": 'data-mode="obs" class="on"',
    "projection mode": 'data-mode="proj"',
    "month labels not decimal": "monthLabel",
    "laggard date": "earlier full window",
    "projection labelled": "not a count",
    "sortable headers": 'th.sortable',
    "aria-pressed on segments": "aria-pressed",
    "reduced motion hides play": "prefers-reduced-motion",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))
# Must not mention a leftover draft phrase.
assert "index_legacy.html" not in html.split("SHARES TAB")[1][:2000] if "SHARES TAB" in html else True
print("ok  shares tab wiring")
