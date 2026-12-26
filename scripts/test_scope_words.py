#!/usr/bin/env python3
"""Country briefs, cards and pages name what they count (#342)."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_source_pages as bsp  # noqa: E402
import scope_words as sw  # noqa: E402

fails = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


R = (ROOT / "R/render_country.R").read_text(encoding="utf-8")
for const, ours in (("FIRST_REG_SOURCES", sw.FIRST_REG), ("ALL_VEHICLE_SOURCES", sw.ALL_VEHICLES)):
    block = re.search(const + r"\s*<-\s*c\((.*?)\)", R, re.S).group(1)
    check(f"{const} is the same in R", set(re.findall(r'"([^"]+)"', block)) == set(ours))

head = "About 1 in 8 new cars is battery electric."
check("used imports: newly registered cars",
      sw.apply(head, "Albania") == "About 1 in 8 newly registered cars is battery electric.")
check("used imports and every class",
      sw.apply(head, "Georgia") == "About 1 in 8 newly registered vehicles is battery electric.")
check("every class: new vehicles", sw.apply(head, "USA") == "About 1 in 8 new vehicles is battery electric.")
check("one car", sw.apply("Almost every new car is battery electric", "USA")
      == "Almost every new vehicle is battery electric")
check("everyone else unchanged", sw.apply(head, "Germany") == head)
check("a caveat is not touched", sw.apply("not new-car sales; new cars from Japan", "Albania")
      == "not new-car sales; new cars from Japan")

params = bsp.load_params()
entries = {fm["country"]: fm for fm, _ in bsp.collect_entries()[0]}
for country in ("Albania", "Georgia", "USA"):
    fm = entries.get(country)
    if fm is None:
        check(f"{country}: entry found", False)
        continue
    pages = {"brief": bsp.build_flyer_page(fm, params, []), "card": bsp.build_social_page(fm, params, [])}
    pages["summary"] = str(bsp.flyer_summary(fm, params))
    for name, html in pages.items():
        check(f"{country} {name}: no 'new cars' headline", not any(p in html for p in sw._CARS))
        if country in sw.FIRST_REG:
            check(f"{country} {name}: no 'new registrations'", not any(p in html for p in sw._REGISTRATIONS))

# Segment briefs: the variant's vehicle replaces the car.
check("segment: buses", sw.apply_variant(head, "Buses") == "About 1 in 8 new buses is battery electric.")
check("segment: one truck", sw.apply_variant("Almost every new car is battery electric", "HDV")
      == "Almost every new truck is battery electric")
check("segment: all-vehicle source still names the vehicle",
      sw.apply_variant(head, "Buses", "Chile") == "About 1 in 8 new buses is battery electric.")
check("segment: after the all-vehicle swap",
      sw.apply_variant(sw.apply(head, "Chile"), "Buses", "Chile") == "About 1 in 8 new buses is battery electric.")
check("segment: after the first-registration swap",
      sw.apply_variant(sw.apply(head, "Georgia"), "Vans", "Georgia")
      == "About 1 in 8 newly registered vans is battery electric.")
check("segment: first registrations kept",
      sw.apply_variant(head, "Vans", "Georgia") == "About 1 in 8 newly registered vans is battery electric.")
check("segment: buyer subsets get none", not sw.segment_variant("Private") and not sw.segment_variant("Whole"))

sys.exit(1 if fails else 0)
