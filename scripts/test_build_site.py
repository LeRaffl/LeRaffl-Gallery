#!/usr/bin/env python3
"""Tests for scripts/build_site.py (what goes on the published site).

    python3 scripts/test_build_site.py
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as bs  # noqa: E402


def item(country, period, date, typ="share"):
    slug = country.lower()
    name = f"{slug}_{date.replace('-', '')}.png"
    return {"country": country, "type": typ, "period": period, "date": date,
            "filename": name, "url": f"images/{period}/{name}"}


IMAGES = [
    item("Chile", "2026-11", "2026-12-25"),    # newest, just rendered
    item("Chile", "2026-10", "2026-11-20"),    # replaced within the grace period
    item("Chile", "2026-09", "2026-10-20"),    # archived
    item("Spain", "2026-11", "2026-12-01"),    # newest
    item("Spain", "2026-10", "2026-11-01"),    # archived
    item("Spain", "2026-05", "2026-07-09"),    # old, but an article shows it
    item("Italy", "2026-10", "2026-11-02"),    # same month rendered twice …
    item("Italy", "2026-10", "2026-11-30"),    # … the later render counts
]
CURRENT = {"images/2026-11/chile_20261225.png", "images/2026-10/chile_20261120.png",
           "images/2026-11/spain_20261201.png", "images/2026-10/italy_20261130.png",
           "images/2026-05/spain_20260709.png"}


def make_repo(tmp, images=IMAGES):
    repo = Path(tmp) / "repo"
    for i in images:
        p = repo / i["url"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"PNG " + i["url"].encode())
    files = {
        "index.html": "<html></html>",
        "manifest.json": json.dumps({"updated": "2026-12-25", "images": images}),
        "data/Chile.csv": "period\n",
        "articles/spain.html": '<img src="../images/2026-05/spain_20260709.png">',
        ".github/workflows/x.yml": "name: x",
    }
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)

    def run(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org",
                        "-c", "commit.gpgsign=false", *a],
                       cwd=repo, check=True, capture_output=True)
    run("init", "-q")
    run("add", "-A")
    run("commit", "-qm", "x")
    return repo, run


def published(out):
    return {str(p.relative_to(out)) for p in (out / "images").rglob("*.png")}


def test_only_current_charts_are_published():
    with tempfile.TemporaryDirectory() as tmp:
        repo, _ = make_repo(tmp)
        info = bs.build(repo, Path(tmp) / "site")
        assert published(Path(tmp) / "site") == CURRENT
        assert info["charts_published"] == 5 and info["charts_archived"] == 3, info


def test_every_chart_stays_in_the_manifest():
    with tempfile.TemporaryDirectory() as tmp:
        repo, _ = make_repo(tmp)
        out = Path(tmp) / "site"
        bs.build(repo, out)
        got = json.loads((out / "manifest.json").read_text())["images"]
        assert [i["filename"] for i in got] == [i["filename"] for i in IMAGES]
        for before, after in zip(IMAGES, got):
            if before["url"] in CURRENT:
                assert after == before
            else:
                assert after["url"] == bs.RAW_BASE + before["url"] and after["archived"] is True
        # The repo's own manifest is never changed.
        assert json.loads((repo / "manifest.json").read_text())["images"] == IMAGES


def test_other_files_go_along_but_no_dotfiles():
    with tempfile.TemporaryDirectory() as tmp:
        repo, _ = make_repo(tmp)
        out = Path(tmp) / "site"
        bs.build(repo, out)
        assert (out / "data/Chile.csv").is_file() and (out / "index.html").is_file()
        assert not (out / ".github").exists() and not (out / ".git").exists()


def test_sparse_checkout_fetches_only_what_it_needs():
    with tempfile.TemporaryDirectory() as tmp:
        repo, run = make_repo(tmp)
        run("sparse-checkout", "set", "--no-cone", "/*", "!/images/")
        assert not (repo / "images").exists()
        bs.build(repo, Path(tmp) / "site")
        assert published(Path(tmp) / "site") == CURRENT


def test_manifest_entry_without_a_file_stops_the_build():
    with tempfile.TemporaryDirectory() as tmp:
        repo, run = make_repo(tmp)
        run("rm", "-q", IMAGES[2]["url"])
        run("commit", "-qm", "gone")
        try:
            bs.build(repo, Path(tmp) / "site")
        except SystemExit as e:
            assert "not in the repo" in str(e)
        else:
            raise AssertionError("a chart that is in no place must stop the build")


def test_size_limit():
    bs.check_size(400)
    try:
        bs.check_size(bs.LIMIT_MB + 1)
    except SystemExit as e:
        assert "1 GB" in str(e)
    else:
        raise AssertionError("too large a site must fail")


def test_real_repo_publishes_what_the_gallery_shows_first():
    """index.html latestByKey(): per country + type the first item with the
    highest period. Each of those has to be on the site itself."""
    manifest, keep, other = bs.plan(ROOT)
    first = {}
    for i in manifest["images"]:
        k = (i["country"], i["type"])
        if k not in first or i["period"] > first[k]["period"]:
            first[k] = i
    lost = [i["url"] for i in first.values() if i["url"] not in keep]
    assert not lost, lost[:5]
    assert len(keep) < len(manifest["images"])
    for rel in ("index.html", "404.html", "params.csv", "sources/shares.json"):
        assert rel in other, rel


def test_old_chart_links_are_sent_to_the_repository():
    html = (ROOT / "404.html").read_text(encoding="utf-8")
    assert bs.RAW_BASE in html
    pattern = re.search(r"var m = /(.+)/\.exec", html).group(1).replace(r"\/", "/")
    for i in bs.plan(ROOT)[0]["images"]:
        assert re.match(pattern, "/LeRaffl-Gallery/" + i["url"]), i["url"]


def test_bot_workflows_ask_for_the_deploy():
    """Bot commits start no workflow: without the dispatch a render would wait
    for the hourly run, which GitHub often delays by hours."""
    wf = ROOT / ".github" / "workflows"
    assert (wf / "deploy-site.yml").is_file()
    for name in ("build-source-pages.yml", "build-series.yml", "snapshot-builder.yml"):
        text = (wf / name).read_text(encoding="utf-8")
        assert "gh workflow run deploy-site.yml --ref master" in text, name
        assert re.search(r"^\s+actions: write", text, re.M), f"{name}: actions: write"


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", name, repr(e)[:300])
    sys.exit(1 if failed else 0)
