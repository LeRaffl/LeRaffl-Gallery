"""What a country's figures count, in the words of its brief, card and page.

"About 1 in 8 new cars is battery electric" is wrong where the series holds
first registrations including used imports (Albania, Georgia), and "cars" is
wrong where it holds every vehicle class (USA, South Africa, ...). The
builders write the common wording; `apply` swaps it for these countries (#342).

Only the generators' own phrases are replaced, never prose from a source doc
or a footnote. The two lists mirror FIRST_REG_SOURCES and ALL_VEHICLE_SOURCES
in R/render_country.R (chart titles); test_scope_words.py pins that.
"""
from __future__ import annotations

FIRST_REG = ("Georgia", "Albania")
ALL_VEHICLES = ("USA", "Georgia", "South Africa", "South Korea", "Colombia", "Brazil", "Chile")

# Phrases with "new cars" / "new car", as flyer.py and social_card.py write them.
_CARS = ("new cars is battery electric", "new cars are battery electric",
         "new car is battery electric", "share of new cars")
# Phrases with "new registrations", as flyer.py and model_card.py write them.
_REGISTRATIONS = ("hare of new registrations", "hares are of new registrations",
                  "of all new registrations", ">new registrations<",
                  ": new registrations by powertrain")


def apply(text: str, country: str) -> str:
    first, every = country in FIRST_REG, country in ALL_VEHICLES
    if not (first or every):
        return text
    for phrase in _CARS:
        swap = phrase.replace("new", "newly registered", 1) if first else phrase
        text = text.replace(phrase, swap.replace(" car", " vehicle", 1) if every else swap)
    if first:
        for phrase in _REGISTRATIONS:
            text = text.replace(phrase, phrase.replace("new", "first"))
        text = text.replace(">New registrations<", ">First registrations<")
    return text


# --------------------------------------------------------------------------
# Segment briefs: a vehicle-class variant (buses, trucks, ...) of a country
# --------------------------------------------------------------------------

# Variant -> (singular, plural, sheet label). Only vehicle classes: their
# figures count a different vehicle, so "cars" becomes that vehicle. Buyer
# or channel subsets (Private, Industry, Used, Rental, ...) are still cars
# and need their own qualifier; they get no segment brief yet.
VARIANT_NOUNS = {
    "HDV": ("truck", "trucks", "Trucks (HDV)"),
    "Buses": ("bus", "buses", "Buses"),
    "Vans": ("van", "vans", "Vans"),
    "Pickups": ("pickup", "pickups", "Pickups"),
    "2-Wheelers": ("two-wheeler", "two-wheelers", "Two-wheelers"),
    "3-Wheelers": ("three-wheeler", "three-wheelers", "Three-wheelers"),
}


def segment_variant(variant: str | None) -> bool:
    """True when a variant is a vehicle class that gets a segment brief."""
    return variant in VARIANT_NOUNS


def apply_variant(text: str, variant: str, country: str = "") -> str:
    """The generators' car phrases, said of the variant's vehicle.

    Run instead of `apply` on a segment brief. First-registration sources
    (Albania, Georgia) keep their "newly registered" / "first" wording; the
    all-vehicle swap does not apply, the variant already names the vehicle.
    """
    one, many, _ = VARIANT_NOUNS[variant]
    first = country in FIRST_REG
    new = "newly registered" if first else "new"
    for phrase in _CARS:
        target = (phrase.replace("new", new, 1)
                  .replace(" cars", f" {many}").replace(" car ", f" {one} "))
        # flyer.verdict() may already have run `apply` (all-vehicle or
        # first-registration sources): catch its wording too.
        reg = phrase.replace("new", "newly registered", 1)
        for src in (phrase, reg, phrase.replace(" car", " vehicle", 1),
                    reg.replace(" car", " vehicle", 1)):
            text = text.replace(src, target)
    text = text.replace("battery-electric cars", f"battery-electric {many}")
    text = text.replace("countries in the Gallery.", f"countries in the Gallery with {one} figures.")
    if first:
        for phrase in _REGISTRATIONS:
            text = text.replace(phrase, phrase.replace("new", "first"))
        text = text.replace(">New registrations<", ">First registrations<")
    return text
