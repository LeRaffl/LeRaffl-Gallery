#!/usr/bin/env python3
"""Shares Export offers flyer-style 1080×1350 country and standings PNG cards."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

check("Country card export button", 'id="exportSharesCountryPng"' in H)
check("Standings card export button", 'id="exportSharesStandingsPng"' in H)
check("Export lives on the Shares tab", H.find("id=\"tab-shares\"") < H.find("id=\"exportSharesCountryPng\"") < H.find("id=\"tab-thresholds\""))
check("canvas is 1080×1350", "W: 1080, H: 1350" in H or "W:1080, H:1350" in H)
check("flyer paper #fdfdfc", "paper: '#fdfdfc'" in H)
check("flyer BEV green #3d9a68", "#3d9a68" in H and "SHARES_CARD" in H)
check("big percent #2c7a50", "big: '#2c7a50'" in H)
check("Source Serif 4 on the card", 'Source Serif 4' in H and "renderSharesCountryCard" in H)
check("Public Sans on the card", "Public Sans" in H and "renderSharesStandingsCard" in H)
check("client-side PNG via toDataURL", "toDataURL('image/png')" in H and "downloadSharesCard" in H)
check("QR encoder reused for the brief", "QR.encode" in H and "drawCardQr" in H)
check("flags resolve against location.href", "sharesCardFlagUrl" in H and "location.href" in H)
check("standings card is top 10 plus home", "i < 10" in H and "isHome" in H)
check("cards sort by BEV share, not the table's current sort", "function rankedRows()" in H)
check("modelled cards say not a forecast", "Extrapolation, not a forecast" in H)
check("paper stays paper in every theme (no theme tokens)", "SHARES_CARD" in H and "var(--bg)" not in H[H.find("SHARES_CARD"):H.find("window.__bevRenderSharesCountryCard")])
check("render helpers are exposed for tests", "__bevRenderSharesCountryCard" in H and "__bevRenderSharesStandingsCard" in H)
legacy = ROOT / "index_legacy.html"
if legacy.exists():
    check("index_legacy.html is untouched", "exportSharesCountryPng" not in legacy.read_text(encoding="utf-8"))


if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  standings flyer export")
