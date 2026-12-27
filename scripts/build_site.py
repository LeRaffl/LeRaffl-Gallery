#!/usr/bin/env python3
"""Assemble the published site: everything in the repo, but only current charts.

    python3 scripts/build_site.py --out _site        # build
    python3 scripts/build_site.py --plan             # only say what would go in

GitHub Pages allows a published site of at most 1 GB. The repo's images/ alone
is far beyond that and grows by 200-350 MB a month, because every render is
kept. So the site gets the *current* charts, and every older one is served from
the repository itself (raw.githubusercontent.com). Nothing is deleted, and
nothing leaves the gallery:

  * The published manifest.json still lists every chart. For an archived one
    its `url` points at the repository copy and `archived` is true. The
    manifest.json in the repo is not touched; only the site's copy differs.
  * 404.html sends a visitor who opens an old chart link on the site to the
    same file in the repository.

What counts as current:
  * the newest render of every chart (country + type), the one the gallery
    shows under "latest only",
  * every chart a published page embeds (sources/, articles/, index.html),
  * the render before the newest one while that is at most GRACE_DAYS old, so a
    tab or a cached page from just before a deploy keeps its images.

Runs in deploy-site.yml on a checkout without images/ (sparse, blob:none); the
charts it needs are fetched from git in one request. Stdlib only.
Docs: docs/architecture/02-components.md § 2.8.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

RAW_BASE = "https://raw.githubusercontent.com/LeRaffl/LeRaffl-Gallery/master/"
GRACE_DAYS = 2
# Pages refuses more than 1 GB; stop well before, and speak up earlier still.
LIMIT_MB = 950
WARN_MB = 700

CHART_RE = re.compile(r"images/\d{4}-\d{2}/[^\"'()<>\s\\]+?\.(?:png|webp)")
# Pages that embed charts. Generated or hand-written, all served as they are.
PAGE_GLOBS = ("index.html", "sources/*.html", "sources/*.json",
              "sources/flyer/*.html", "articles/*.html")


def git(*args: str, root: Path, stdin: str | None = None) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, input=stdin,
                          capture_output=True, text=True).stdout


def tracked_files(root: Path) -> list[str]:
    # The index also lists files a sparse checkout left out.
    return [p for p in git("ls-files", "-z", root=root).split("\0") if p]


def referenced_charts(root: Path) -> set[str]:
    """Charts that a published page links or embeds."""
    out: set[str] = set()
    for pattern in PAGE_GLOBS:
        for page in root.glob(pattern):
            out.update(CHART_RE.findall(page.read_text(encoding="utf-8")))
    return out


def current_charts(images: list[dict]) -> set[str]:
    """Newest render per chart, plus the previous one shortly after a render."""
    charts: dict[tuple[str, str], list[dict]] = {}
    for item in images:
        charts.setdefault((item["country"], item["type"]), []).append(item)
    dates = [i["date"] for i in images if i.get("date")]
    newest_day = dt.date.fromisoformat(max(dates)) if dates else None

    keep: set[str] = set()
    for renders in charts.values():
        renders.sort(key=lambda i: (i.get("period") or "", i.get("date") or ""),
                     reverse=True)
        keep.add(renders[0]["url"])
        day = renders[0].get("date")
        if len(renders) > 1 and day and newest_day and \
                (newest_day - dt.date.fromisoformat(day)).days <= GRACE_DAYS:
            keep.add(renders[1]["url"])
    return keep


def site_manifest(manifest: dict, published: set[str]) -> dict:
    """The site's manifest: archived charts point at the repository copy."""
    images = []
    for item in manifest["images"]:
        if item["url"] not in published:
            item = {**item, "url": RAW_BASE + quote(item["url"]), "archived": True}
        images.append(item)
    return {**manifest, "images": images}


def plan(root: Path) -> tuple[dict, set[str], list[str]]:
    """(manifest, charts to publish, other files to publish)."""
    tracked = tracked_files(root)
    known = set(tracked)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))

    missing = [i["url"] for i in manifest["images"] if i["url"] not in known]
    if missing:
        raise SystemExit(f"manifest.json lists {len(missing)} chart(s) that are not "
                         f"in the repo, e.g. {missing[0]}")
    published = current_charts(manifest["images"])
    referenced = referenced_charts(root)
    for url in sorted(referenced - known):
        print(f"::warning::a page links a chart that is not in the repo: {url}")
    published |= referenced & known

    other = [p for p in tracked
             if not p.startswith("images/")
             and not any(part.startswith(".") for part in Path(p).parts)]
    return manifest, published, other


def fetch_charts(root: Path, charts: set[str]) -> None:
    """Check out the charts a sparse checkout left out."""
    absent = sorted(c for c in charts if not (root / c).is_file())
    if absent:
        # In a blob:none clone `git checkout <paths>` downloads one file per
        # request (minutes for ~1,000 charts). Ask for all of them at once.
        if git("config", "--default", "", "remote.origin.promisor", root=root).strip() == "true":
            tree = git("ls-tree", "-r", "-z", "HEAD", "images/", root=root)
            oids = {path: meta.split()[2] for meta, path in
                    (e.split("\t", 1) for e in tree.split("\0") if e)}
            # The same call git makes itself when it fetches missing blobs.
            git("-c", "fetch.negotiationAlgorithm=noop", "fetch", "origin", "--no-tags",
                "--no-write-fetch-head", "--recurse-submodules=no",
                "--filter=blob:none", "--stdin", root=root,
                stdin="\n".join(sorted({oids[c] for c in absent})) + "\n")
        git("--literal-pathspecs", "checkout", "HEAD", "--ignore-skip-worktree-bits",
            "--pathspec-from-file=-", "--pathspec-file-nul", root=root,
            stdin="\0".join(absent))


def build(root: Path, out: Path) -> dict:
    manifest, published, other = plan(root)
    if out.exists():
        raise SystemExit(f"{out} already exists; remove it first")
    fetch_charts(root, published)

    size = 0
    for rel in [*other, *sorted(published)]:
        src, dest = root / rel, out / rel
        if src.is_symlink() or not src.is_file():
            raise SystemExit(f"tracked file is missing from the checkout: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        size += dest.stat().st_size

    site = site_manifest(manifest, published)
    (out / "manifest.json").write_text(
        json.dumps(site, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    info = {
        "commit": git("rev-parse", "HEAD", root=root).strip(),
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "charts_published": len(published),
        "charts_archived": sum(1 for i in site["images"] if i.get("archived")),
        "size_mb": round(size / 1e6),
    }
    (out / "site-build.json").write_text(json.dumps(info, indent=1) + "\n",
                                         encoding="utf-8")
    return info


def check_size(size_mb: float) -> None:
    if size_mb > LIMIT_MB:
        raise SystemExit(f"::error::the site would be {size_mb} MB; GitHub Pages "
                         f"allows 1 GB (own limit: {LIMIT_MB} MB)")
    if size_mb > WARN_MB:
        print(f"::warning::the site is {size_mb} MB of the 1 GB GitHub Pages allows")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="folder to build the site in")
    mode.add_argument("--plan", action="store_true", help="count only, build nothing")
    args = ap.parse_args(argv)

    if args.plan:
        manifest, published, other = plan(args.root)
        print(f"{len(published)} of {len(manifest['images'])} charts on the site, the "
              f"rest from the repository; {len(other)} other files")
        return 0
    info = build(args.root, args.out)
    print(json.dumps(info, indent=1))
    check_size(info["size_mb"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
