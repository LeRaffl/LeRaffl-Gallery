#!/usr/bin/env python3
"""Every file of this repository that the hand-written pages link to must exist.

    python scripts/test_page_assets.py

Covers relative href/src and absolute links to the gallery itself (og:image,
canonical), which nothing else notices when they break: a missing preview image
only shows up when somebody shares the page. sources/ is generated and is
covered by the tests of its generators.
"""
import html
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://leraffl.github.io/LeRaffl-Gallery/"
PAGES = [ROOT / "index.html", ROOT / "schedule.html",
         *sorted((ROOT / "articles").glob("*.html"))]


def missing_targets(page: Path) -> list[str]:
    markup = re.sub(r"(<script\b[^>]*>).*?</script>", r"\1",
                    page.read_text(encoding="utf-8"), flags=re.S)
    missing = set()
    for attr, url in re.findall(r'\b(href|src|content)="([^"]+)"', markup):
        url = html.unescape(url)
        if url.startswith(SITE):
            base, rel = ROOT, url[len(SITE):]
        elif attr != "content" and not re.match(r"[a-z][a-z0-9+.-]*:|//|#", url, re.I):
            base, rel = page.parent, url
        else:
            continue
        target = base / unquote(re.split(r"[?#]", rel, maxsplit=1)[0])
        if not (target.is_file() or (target / "index.html").is_file()):
            missing.add(url)
    return sorted(missing)


def main() -> int:
    failed = 0
    for page in PAGES:
        missing = missing_targets(page)
        failed += bool(missing)
        print(f"{'FAIL' if missing else 'ok  '} {page.relative_to(ROOT)}"
              + (f": missing {', '.join(missing)}" if missing else ""))
    print(f"{len(PAGES)} pages checked, {failed} with missing files")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
