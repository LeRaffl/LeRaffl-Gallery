#!/usr/bin/env python3
"""Small copies of the flags for the lists on the site.

    python3 scripts/build_flag_thumbs.py            # write what is missing or changed
    python3 scripts/build_flag_thumbs.py --check    # fail if a small flag is missing

A flag in a table is 18 pixels wide, but assets/flags/*.png are up to 370 kB
each because the chart renderer prints them large. The home page alone loaded
3.1 MB of them. assets/flags/small/<slug>.webp are at most 96 pixels wide and
about 1 kB; the charts and the exported cards keep using the originals.

Needs Pillow to write, nothing to --check. Run it when a flag is added or
replaced (docs/architecture/42-adding-a-country.md, Phase 5).
"""
from __future__ import annotations

import sys
from pathlib import Path

FLAGS = Path(__file__).resolve().parent.parent / "assets" / "flags"
SMALL = FLAGS / "small"
BOX = (96, 72)


def missing() -> list[str]:
    return [p.stem for p in sorted(FLAGS.glob("*.png")) if not (SMALL / f"{p.stem}.webp").is_file()]


def orphans() -> list[Path]:
    return [p for p in sorted(SMALL.glob("*.webp")) if not (FLAGS / f"{p.stem}.png").is_file()]


def build() -> None:
    from io import BytesIO

    from PIL import Image

    SMALL.mkdir(exist_ok=True)
    changed = 0
    for src in sorted(FLAGS.glob("*.png")):
        img = Image.open(src).convert("RGBA")
        img.thumbnail(BOX, Image.LANCZOS)
        buf = BytesIO()
        img.save(buf, "WEBP", quality=86, method=6)
        out = SMALL / f"{src.stem}.webp"
        if not out.is_file() or out.read_bytes() != buf.getvalue():
            out.write_bytes(buf.getvalue())
            changed += 1
    for p in orphans():
        p.unlink()
    total = sum(p.stat().st_size for p in SMALL.glob("*.webp"))
    print(f"{changed} small flags written, {total // 1000} kB in all")


def main() -> int:
    if "--check" not in sys.argv[1:]:
        build()
        return 0
    bad = missing() + [p.name for p in orphans()]
    if bad:
        print("small flags out of step, run scripts/build_flag_thumbs.py:", ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
