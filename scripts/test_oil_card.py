#!/usr/bin/env python3
"""The oil groups and the comparison card (scripts/oil_card.py, #548)."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import oil_card  # noqa: E402
import region_card as rc  # noqa: E402
import snapshot_builder as sb  # noqa: E402

checks = []


def check(ok, msg):
    checks.append((bool(ok), msg))


params = sb.load_params(ROOT / "params.csv")
g = sb.resolve_groups(params, sb.load_weights(ROOT / "weights.csv"))
check(not set(g["oil_exporters"]) & set(g["oil_importers"]), "no country is on both sides")
check(set(g["oil_exporters"]) | set(g["oil_importers"]) == set(g["world"]), "every country is on one side")
check(set(g["oil_exporters"]) - set(g["oil_exporters_ex_usa"]) == {"USA"}, "the smaller group leaves out the USA only")

html = (ROOT / "index.html").read_text(encoding="utf-8")
js = re.search(r"oil_exporters: rows => \[(.*?)\]", html, re.S).group(1)
check(re.findall(r"'([^']+)'", js) == sb.GROUPS_STATIC["oil_exporters"], "index.html has the same exporters")
check("BUILDER_GROUPS.world(rows).filter(c => !out.has(c))" in html, "index.html: importers are everyone else")


def member(name, weight, share, first=0, n=40):
    rows = []
    for i in range(first, n):
        rows.append({"period": f"{2021 + i // 12}-{i % 12 + 1:02d}", "time_interval": "monthly",
                     "BEV": str(share), "TOTAL": "100"})
    return {"country": name, "weight": weight, "rows": rows}


t = "2024-04"
late = member("Late", 1.0, 90, first=25)
big = member("Big", 99.0, 10)
months = oil_card.line_months([{"contrib": [big, late]}], t)
full = oil_card._full([big, late], t, months)
check([m["country"] for m in full] == ["Big"], "a small late member does not bend the line")
heavy = member("Heavy", 50.0, 90, first=10)
short = oil_card.line_months([{"contrib": [big, heavy]}], t)
check(short < months and len(oil_card._full([big, heavy], t, short)) == 2, "a large late member shortens it instead")

groups = oil_card.load()
check(len({x["t"] for x in groups}) == 1 and len({len(x["line"]) for x in groups}) == 1,
      "all four lines cover the same months")
check(all(abs(x["line"][-1][1] - x["share"]) < 0.5 for x in groups), "each line ends at the number printed beside it")
by = {x["label"]: x for x in groups}
check("China" not in [m["country"] for m in by["Importers without China"]["contrib"]], "China is left out where the label says so")
card = oil_card.build("../../assets/theme.css")
check(all(x["label"] in card for x in groups) and card.count("<polyline") == 4, "the card names and draws all four")

bad = [m for ok, m in checks if not ok]
for m in bad:
    print("FAIL:", m)
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
sys.exit(1 if bad else 0)
