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
