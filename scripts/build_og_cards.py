#!/usr/bin/env python3
"""Preview images: what a link to the gallery shows on X, Bluesky, WhatsApp, …

    python3 scripts/build_og_cards.py           # write assets/og-image.png and assets/og/<slug>.png

One card per country page and brief: flag, name, the battery-electric share of
the last twelve months and its path so far. One for the home page: a few
markets side by side. Observed figures only (sources/shares.json, the feed of
the Shares table), never the fitted curve, so a card is right as long as it
stands in someone's timeline.

Files are rewritten only when the picture changes. Needs Pillow; runs in
build-source-pages.yml after build_shares.py and build_source_pages.py.
Docs: docs/architecture/02-components.md § 2.20.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import scope_words

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "assets" / "og"
HOME = REPO / "assets" / "og-image.png"
FONTS = REPO / "assets" / "fonts" / "og"

W, H, PAD = 1200, 630, 76
PAPER, INK, MUTED, LINE = "#fdfdfc", "#1a1a18", "#5c5a53", "#e4e2dd"
GREEN, GREEN_DARK, WASH = "#3d9a68", "#2c7a50", "#e7f1eb"
HOME_MARKETS = ("Norway", "China", "UK", "Germany", "USA")
MONTHS = ("January February March April May June July August September "
          "October November December").split()
SCALE = 2      # drawn double, then reduced: clean edges on lines and curves


def load_whole() -> dict[str, dict]:
    """country -> its Shares row for all new cars, with at least a year of windows."""
    feed = json.loads((REPO / "sources" / "shares.json").read_text(encoding="utf-8"))
    return {c["country"]: c for c in feed["countries"]
            if c.get("variant") == "Whole" and len(c.get("obs") or []) >= 2}


def pct(share: float) -> str:
    """0.309 -> 30.9%, the way the Shares table writes it."""
    value = 100 * share
    if value >= 99.95:
        return "100%"
    return "0%" if value < 0.05 else f"{value:.1f}%"


def month_name(period: str) -> str:
    year, month = period.split("-")[:2]
    return f"{MONTHS[int(month) - 1]} {year}"


def nice_top(highest: float) -> float:
    """Upper end of the scale, so that a small share still shows its rise."""
    return next(t for t in (0.05, 0.10, 0.25, 0.50, 1.0) if highest <= t * 0.96 or t == 1.0)


class Card:
    def __init__(self) -> None:
        from PIL import Image, ImageDraw
        self.img = Image.new("RGB", (W * SCALE, H * SCALE), PAPER)
        self.d = ImageDraw.Draw(self.img)

    def font(self, face: str, size: int):
        from PIL import ImageFont
        return ImageFont.truetype(str(FONTS / f"{face}.ttf"), size * SCALE,
                                  layout_engine=ImageFont.Layout.BASIC)

    def text(self, x, y, text, face, size, fill=INK, anchor="ls") -> float:
        """Baseline at y; returns the width."""
        f = self.font(face, size)
        self.d.text((x * SCALE, y * SCALE), text, font=f, fill=fill, anchor=anchor)
        return f.getlength(text) / SCALE

    def fit(self, text, face, size, width) -> int:
        while size > 20 and self.font(face, size).getlength(text) / SCALE > width:
            size -= 2
        return size

    def line(self, points, fill, width) -> None:
        pts = [(x * SCALE, y * SCALE) for x, y in points]
        self.d.line(pts, fill=fill, width=round(width * SCALE), joint="curve")

    def dot(self, x, y, r, fill) -> None:
        self.d.ellipse([(x - r) * SCALE, (y - r) * SCALE, (x + r) * SCALE, (y + r) * SCALE], fill=fill)

    def flag(self, name, x, y, width) -> tuple[float, float]:
        """Top left at (x, y), hairline around it; returns width and height."""
        from PIL import Image
        src = REPO / "assets" / "flags" / (name or "")
        if not name or not src.is_file():
            return 0, 0
        flag = Image.open(src).convert("RGBA")
        height = width * flag.height / flag.width
        if height > width * 0.8:          # Nepal, Switzerland
            width, height = width * (width * 0.7 / height), width * 0.7
        flag = flag.resize((round(width * SCALE), round(height * SCALE)), Image.LANCZOS)
        self.img.paste(flag, (round(x * SCALE), round(y * SCALE)), flag)
        if flag.getextrema()[3][0] == 255:
            self.d.rectangle([x * SCALE, y * SCALE, (x + width) * SCALE, (y + height) * SCALE],
                             outline="#d9d7d0", width=SCALE)
        return width, height

    def brand(self) -> None:
        """The wordmark of the site's header, bottom left."""
        x, y, s = PAD, H - PAD - 26, 34
        self.d.rounded_rectangle([x * SCALE, y * SCALE, (x + s) * SCALE, (y + s) * SCALE],
                                 radius=8 * SCALE, fill=INK)
        curve = [(6.5, 23.5), (9.6, 22.6), (11.6, 19.4), (14.5, 13.3), (18.0, 9.6), (21.6, 7.7), (26, 7)]
        self.line([(x + a * s / 32, y + b * s / 32) for a, b in curve], PAPER, 2.3)
        self.text(x + s + 14, y + 25, "BEV Trajectories", "SourceSerif4-SemiBold", 25)
        self.text(W - PAD, y + 25, "leraffl.github.io", "PublicSans-Regular", 20, MUTED, "rs")

    def png(self) -> bytes:
        from PIL import Image
        img = self.img.resize((W, H), Image.LANCZOS).quantize(128, dither=Image.Dither.NONE)
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return buf.getvalue()


def country_card(row: dict) -> bytes:
    c = Card()
    country, obs = row["country"], row["obs"]
    period, share = obs[-1][0], obs[-1][1]
    left = 500
    flag_w, flag_h = c.flag(row.get("flag"), PAD, PAD, 74)
    c.text(PAD + (flag_w + 20 if flag_w else 0), PAD + max(flag_h, 40) / 2 + 14, country,
           "SourceSerif4-SemiBold", c.fit(country, "SourceSerif4-SemiBold", 44, left - 94))
    c.text(PAD - 6, 318, pct(share), "SourceSerif4-SemiBold", 150, GREEN_DARK)
    what = scope_words.apply("share of new cars", country).replace("share of ", "of ")
    lines = [f"{what} are battery-electric"]
    if c.fit(lines[0], "PublicSans-SemiBold", 28, left) < 26:
        lines = [what, "are battery-electric"]
    for i, words in enumerate(lines):
        c.text(PAD, 372 + 36 * i, words, "PublicSans-SemiBold", 28)
    c.text(PAD, 374 + 36 * len(lines), f"12 months to {month_name(period)}", "PublicSans-Regular", 24, MUTED)

    # The path of the 12-month share, all windows there are.
    x0, x1, y0, y1 = 640, W - PAD - 74, 452, 104
    top = nice_top(max(o[1] for o in obs))
    index = [int(o[0][:4]) * 12 + int(o[0][5:7]) - 1 for o in obs]
    span = max(1, index[-1] - index[0])
    pts = [(x0 + (x1 - x0) * (i - index[0]) / span, y0 - (y0 - y1) * o[1] / top)
           for i, o in zip(index, obs)]
    for level in (0, top / 2, top):
        y = y0 - (y0 - y1) * level / top
        c.line([(x0, y), (x1, y)], INK if level == 0 else LINE, 1.5 if level == 0 else 1)
        c.text(W - PAD, y + 6, f"{100 * level:g}%", "PublicSans-Regular", 18, MUTED, "rs")
    c.d.polygon([(x * SCALE, y * SCALE) for x, y in [(x0, y0), *pts, (pts[-1][0], y0)]], fill=WASH)
    c.line([(x0, y0), (x1, y0)], INK, 1.5)
    c.line(pts, GREEN, 5)
    c.dot(*pts[-1], 9, PAPER)
    c.dot(*pts[-1], 7, GREEN_DARK)
    c.text(x0, y0 + 30, obs[0][0][:4], "PublicSans-Regular", 18, MUTED)
    c.text(x1, y0 + 30, period[:4], "PublicSans-Regular", 18, MUTED, "rs")
    c.brand()
    return c.png()


def home_card(rows: dict[str, dict]) -> bytes:
    c = Card()
    for i, words in enumerate(("How fast is each", "country replacing", "combustion cars?")):
        c.text(PAD, 150 + i * 66, words, "SourceSerif4-SemiBold", 58)
    c.text(PAD, 336, "Battery-electric share of new cars,", "PublicSans-Regular", 24, MUTED)
    c.text(PAD, 368, "last 12 months, from official figures", "PublicSans-Regular", 24, MUTED)
    picks = sorted((rows[m] for m in HOME_MARKETS if m in rows), key=lambda r: -r["obs"][-1][1])
    x0, x1, y = 660, W - PAD, 104
    for row in picks:
        share = row["obs"][-1][1]
        c.flag(row.get("flag"), x0, y + 1, 32)
        c.text(x0 + 46, y + 20, row["country"], "PublicSans-SemiBold", 24)
        c.text(x1, y + 20, pct(share), "PublicSans-SemiBold", 24, GREEN_DARK, "rs")
        for end, fill in ((1.0, "#efede8"), (share, GREEN)):
            c.d.rounded_rectangle([x0 * SCALE, (y + 36) * SCALE, (x0 + max(6, (x1 - x0) * end)) * SCALE,
                                   (y + 42) * SCALE], radius=3 * SCALE, fill=fill)
        y += 76
    c.brand()
    return c.png()


def write(path: Path, data: bytes) -> bool:
    if path.is_file() and path.read_bytes() == data:
        return False
    path.write_bytes(data)
    return True


def main() -> int:
    rows = load_whole()
    slugs = json.loads((REPO / "sources" / "sources.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    changed = int(write(HOME, home_card(rows)))
    drawn = 0
    for country, slug in sorted(slugs.items()):
        if country in rows:
            changed += write(OUT / f"{slug}.png", country_card(rows[country]))
            drawn += 1
    print(f"{drawn} country cards and the home card, {changed} changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
