#!/usr/bin/env python3
"""Link previews and the sitemap for the generated pages.

build_source_pages.py calls finish(sources_dir) once all pages are written:

  * every page gets its own address (canonical, og:url) and a preview image:
    the card of its country (assets/og/<slug>.png, scripts/build_og_cards.py)
    or the home card where a page has no single country,
  * sitemap.xml lists the home page, the articles and these pages, so search
    engines find the country pages without having to run the gallery's script.

Redirect stubs (noindex) and the post kits (*_social.html) stay out of both.
No dates in the sitemap: a wrong lastmod is worse than none.
Docs: docs/architecture/02-components.md § 2.20.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import scope_words

BASE = "https://leraffl.github.io/LeRaffl-Gallery/"
HOME_IMAGE = "assets/og-image.png"
HOME_ALT = "Battery-electric share of new cars in five countries, last twelve months"


def card_versions(repo: Path) -> dict[str, tuple[str, str]]:
    """slug -> (country, newest period) for every country that has a card."""
    import build_og_cards
    feed = repo / "sources" / "shares.json"
    names = repo / "sources" / "sources.json"
    if not feed.is_file() or not names.is_file():
        return {}
    rows = build_og_cards.load_whole()
    return {slug: (country, rows[country]["obs"][-1][0])
            for country, slug in json.loads(names.read_text(encoding="utf-8")).items()
            if country in rows}


def meta(path: str, cards: dict[str, tuple[str, str]]) -> str:
    """The tags for the page at `path` (relative to the site's root)."""
    url = BASE + path
    card = cards.get(Path(path).stem) if path.startswith("sources/") else None
    if card:
        country, period = card
        # Platforms keep an image by its address, so a new month is a new address.
        image = f"{BASE}assets/og/{Path(path).stem}.png?v={period}"
        what = scope_words.apply("share of new cars", country)
        alt = f"{country}: battery-electric {what}, 12 months to {period}"
    else:
        image, alt = BASE + HOME_IMAGE, HOME_ALT
    return "\n".join((
        f'<link rel="canonical" href="{url}">',
        f'<meta property="og:url" content="{url}">',
        '<meta property="og:site_name" content="BEV Trajectories">',
        '<meta property="og:type" content="article">',
        f'<meta property="og:image" content="{html.escape(image)}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{html.escape(alt)}">',
        '<meta name="twitter:card" content="summary_large_image">')) + "\n"


def with_meta(page: str, path: str, cards: dict[str, tuple[str, str]]) -> str:
    if 'rel="canonical"' in page:
        return page
    extra = meta(path, cards)
    if 'property="og:title"' not in page:
        title = re.search(r"<title>(.*?)</title>", page, re.S)
        about = re.search(r'<meta name="description" content="(.*?)">', page, re.S)
        if title:
            extra = f'<meta property="og:title" content="{title[1].split(" · BEV")[0]}">\n' + extra
        if about:
            extra = f'<meta property="og:description" content="{about[1]}">\n' + extra
    return page.replace('<link rel="stylesheet"', extra + '<link rel="stylesheet"', 1)


def listed(page: Path) -> bool:
    return (not page.stem.endswith("_social")
            and 'content="noindex"' not in page.read_text(encoding="utf-8"))


def sitemap(repo: Path) -> str:
    pages = [p for pattern in ("articles/*.html", "sources/*.html", "sources/flyer/*.html")
             for p in sorted(repo.glob(pattern)) if listed(p)]
    urls = [BASE] + [BASE + p.relative_to(repo).as_posix() for p in pages]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
            + "</urlset>\n")


def finish(sources_dir: Path) -> int:
    """Complete the pages in sources/ and write sitemap.xml next to it."""
    repo = sources_dir.parent
    cards, done = card_versions(repo), 0
    for page in [*sorted(sources_dir.glob("*.html")), *sorted(sources_dir.glob("flyer/*.html"))]:
        if not listed(page):
            continue
        old = page.read_text(encoding="utf-8")
        new = with_meta(old, page.relative_to(repo).as_posix(), cards)
        if new != old:
            page.write_text(new, encoding="utf-8")
            done += 1
    (repo / "sitemap.xml").write_text(sitemap(repo), encoding="utf-8")
    return done
