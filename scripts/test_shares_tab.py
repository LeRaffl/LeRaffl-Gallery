#!/usr/bin/env python3
"""The Shares ranking tab is wired into the gallery page."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# data-i18n attributes (German UI, #543) are not part of what these checks pin.
html = re.sub(r'\s+data-i18n(?:-[a-z]+)?="[^"]*"', "", (ROOT / "index.html").read_text(encoding="utf-8"))

checks = {
    "tab markup": 'id="tab-shares"',
    "sub-nav": 'href="#shares" class="tablink">Shares</a>',
    "family map": "shares:'standings'",
    "primary rankings link": 'href="#shares" class="tablink nav-primary-link" data-nav="standings"',
    "loads shares.json": "sources/shares.json",
    "fetch bypasses base href": "new URL('sources/shares.json', location.href)",
    "observed default": 'data-mode="obs" class="on"',
    "modelled mode": 'data-mode="modelled"',
    "month labels not decimal": "monthLabel",
    "laggard date": "earlier full window",
    "modelled is an extrapolation": "Extrapolation of the fitted curve",
    "not a forecast": "not a forecast",
    "variant filter": 'id="variantShares"',
    "new cars default in comment": "defaults to New Cars",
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
