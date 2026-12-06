#!/usr/bin/env python3
"""Wholesale and 4-Wheelers stay in the data, but are hidden from the UI."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "index.html").read_text(encoding="utf-8")
params = (ROOT / "params.csv").read_text(encoding="utf-8")

checks = {
    "variant denylist wholesale": "v === 'wholesale'",
    "variant denylist 4-wheelers": "v === '4-wheelers'",
    "series label 4-Wheelers": "(4-Wheelers?|Wholesale)",
    "shares rows skip hidden": "isHiddenLeftoverSeries(c.country, c.variant || variantOf(c))",
    "weight variants skip hidden": "isHiddenLeftoverVariant(v)",
}
failed = [name for name, needle in checks.items() if needle not in html]
if failed:
    raise SystemExit("missing: " + ", ".join(failed))

helper = html[html.find("function isHiddenLeftoverVariant"):html.find("function galleryRegionName")]
if "v === '2-wheelers'" in helper or "v === '3-wheelers'" in helper:
    raise SystemExit("2-Wheelers or 3-Wheelers were added to the variant denylist")

# Data stays: do not delete CSVs or param rows.
if "India,4-Wheelers," not in params:
    raise SystemExit("params.csv lost India 4-Wheelers — data must stay")
if "China,Wholesale," not in params:
    raise SystemExit("params.csv lost China Wholesale — data must stay")
if not (ROOT / "data/China_Wholesale.csv").is_file():
    raise SystemExit("data/China_Wholesale.csv is missing — do not delete backend files")
print("ok  hide wholesale and 4-wheelers from UI")
