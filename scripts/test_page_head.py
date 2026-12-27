#!/usr/bin/env python3
"""Link previews, sitemap and small flags (page_head.py, build_og_cards.py,
build_flag_thumbs.py).

    python3 scripts/test_page_head.py
"""
import io
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_flag_thumbs as thumbs
import build_og_cards as og
import page_head as ph

REPO = Path(__file__).resolve().parent.parent
PAGE = ('<!doctype html><head><title>Norway — x · BEV Trajectories</title>\n'
        '<meta name="description" content="About &quot;Norway&quot;">\n'
        '<link rel="stylesheet" href="t.css"></head>')


def test_country_page_gets_its_card():
    cards = {"norway": ("Norway", "2026-11")}
    page = ph.with_meta(PAGE, "sources/flyer/norway.html", cards)
    assert 'assets/og/norway.png?v=2026-11"' in page
    assert f'rel="canonical" href="{ph.BASE}sources/flyer/norway.html"' in page
    assert 'og:title" content="Norway — x"' in page and page.count("og:title") == 1
    assert ph.with_meta(page, "sources/flyer/norway.html", cards) == page, "must not add twice"


def test_other_pages_get_the_home_card():
    assert ph.HOME_IMAGE + '"' in ph.with_meta(PAGE, "sources/tags.html", {"norway": ("Norway", "2026-11")})


def test_alt_text_uses_the_countrys_scope():
    assert "newly registered cars" in ph.meta("sources/albania.html", {"albania": ("Albania", "2026-11")})
    assert "new vehicles" in ph.meta("sources/usa.html", {"usa": ("USA", "2026-11")})


def test_sitemap_lists_pages_but_no_stubs_or_post_kits():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        for rel, text in {"articles/a.html": PAGE, "sources/norway.html": PAGE,
                          "sources/index.html": '<meta name="robots" content="noindex">',
                          "sources/flyer/norway.html": PAGE,
                          "sources/flyer/norway_social.html": PAGE}.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text, encoding="utf-8")
        assert ph.finish(repo / "sources") == 2
        urls = re.findall(r"<loc>(.*?)</loc>", (repo / "sitemap.xml").read_text(encoding="utf-8"))
        assert urls == [ph.BASE, ph.BASE + "articles/a.html", ph.BASE + "sources/norway.html",
                        ph.BASE + "sources/flyer/norway.html"]
        assert (repo / "sources/flyer/norway_social.html").read_text(encoding="utf-8") == PAGE


def test_figures_on_the_cards():
    assert [og.pct(x) for x in (0.3094, 0.0004, 0.9996, 0.9789, 0)] == ["30.9%", "0%", "100%", "97.9%", "0%"]
    assert og.month_name("2026-11") == "November 2026"
    assert [og.nice_top(x) for x in (0.005, 0.0846, 0.13, 0.49, 0.98, 1.0)] == [0.05, 0.1, 0.25, 1.0, 1.0, 1.0]


def test_every_country_with_a_share_has_flag_and_slug():
    slugs = json.loads((REPO / "sources" / "sources.json").read_text(encoding="utf-8"))
    for country, row in og.load_whole().items():
        assert country in slugs, country
        assert (REPO / "assets" / "flags" / row["flag"]).is_file(), country
    assert set(og.HOME_MARKETS) <= set(og.load_whole())


def test_card_is_a_1200x630_png():
    try:
        from PIL import Image
    except ImportError:
        print("     (Pillow not installed, drawing not tested)")
        return
    data = og.country_card(og.load_whole()["Albania"])
    assert Image.open(io.BytesIO(data)).size == (1200, 630) and len(data) < 300_000


def test_home_page_names_its_card():
    page = (REPO / "index.html").read_text(encoding="utf-8")
    assert ph.BASE + ph.HOME_IMAGE in page and (REPO / ph.HOME_IMAGE).is_file()


def test_small_flags_are_complete():
    assert not thumbs.missing(), thumbs.missing()
    assert not thumbs.orphans(), thumbs.orphans()
    assert max(p.stat().st_size for p in thumbs.SMALL.glob("*.webp")) < 8000


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, e)
    sys.exit(1 if failed else 0)
