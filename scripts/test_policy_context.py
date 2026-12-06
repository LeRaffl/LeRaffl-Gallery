#!/usr/bin/env python3
"""Policy context slot: cited official sources only; empty means unknown."""
from pathlib import Path
import json, sys

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
P = json.loads((ROOT / "sources/policy-context.json").read_text(encoding="utf-8"))
fails = []

def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

check("policy-context.json exists", True)
check("every country has incentives, source, url, as_of", all(
    rec.get("incentives") and rec.get("source") and rec.get("url") and rec.get("as_of")
    for rec in P["countries"].values()
))
check("every url is https", all(rec["url"].startswith("https://") for rec in P["countries"].values()))
check("no IEA figures in the file", "iea.org" not in json.dumps(P).lower() and "IEA" not in json.dumps(P["countries"]))
check("no invented charging numbers", all(not rec.get("charging") for rec in P["countries"].values()))
check("Shares renders a Policy disclosure", "function policyHtml" in H and "Incentives: unknown." in H and "Charging: unknown." in H)
check("loads sources/policy-context.json from location.href", "sources/policy-context.json" in H)
check("empty means unknown copy is on the tab", "Empty means unknown" in H)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  policy context", len(P["countries"]), "countries")
