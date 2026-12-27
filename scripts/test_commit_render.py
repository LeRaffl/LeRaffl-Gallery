#!/usr/bin/env python3
"""Offline tests for scripts/commit_render.py: the row merge, and whole runs
against a local bare repository with several renders pushing at once.

    python3 scripts/test_commit_render.py
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import commit_render as cr  # noqa: E402

SCRIPT = ROOT / "scripts" / "commit_render.py"
HEADER = "country,variant,weight,data_per,model_date"
COUNTRIES = ["Austria", "Belgium", "Canada", "Denmark", "Estonia", "France"]


def rows(text):
    return {b",".join(l.split(b",", 2)[:2]): l for l in text.encode().split(b"\n") if l}


def merged(base, ours, theirs):
    return b"\n".join(cr.merge_rows(rows(base), rows(ours), rows(theirs)).values()).decode()


def test_neighbouring_rows_from_both_sides_are_kept():
    assert merged("A,Whole,1\nB,Whole,1\nC,Whole,1", "A,Whole,2\nB,Whole,1\nC,Whole,1",
                  "A,Whole,1\nB,Whole,2\nC,Whole,1") == "A,Whole,2\nB,Whole,2\nC,Whole,1"


def test_variants_of_one_country_are_separate_rows():
    assert merged("A,Whole,1\nA,Vans,1", "A,Whole,2\nA,Vans,1",
                  "A,Whole,1\nA,Vans,2") == "A,Whole,2\nA,Vans,2"


def test_new_and_removed_rows():
    # both add a row; ours also removed C
    assert merged("A,W,1\nC,W,1", "A,W,1\nX,W,1", "A,W,1\nB,W,1\nC,W,1") == \
        "A,W,1\nB,W,1\nX,W,1"
    assert merged("A,W,1\nB,W,1", "A,W,2\nB,W,1", "A,W,1") == "A,W,2"


def test_same_change_on_both_sides_is_fine_a_different_one_is_not():
    assert merged("A,W,1", "A,W,2", "A,W,2") == "A,W,2"
    for ours, theirs in (("A,W,2", "A,W,3"), ("A,W,2", ""), ("", "A,W,2")):
        try:
            merged("A,W,1", ours, theirs)
        except ValueError as e:
            assert "A,W" in str(e)
        else:
            raise AssertionError((ours, theirs))


def test_real_files_have_unique_keys_and_survive_the_merge_byte_for_byte():
    for name in cr.ROW_KEYED:
        r = cr.read_rows(str(ROOT / name))
        assert len(r) > 100
        out = b"".join(l + b"\n" for l in cr.merge_rows(r, r, r).values())
        assert out == (ROOT / name).read_bytes(), name


# --- whole runs ------------------------------------------------------------
def sh(cwd, *cmd):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    return subprocess.run(cmd, cwd=cwd, env=env, check=True, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout


@contextlib.contextmanager
def remote():
    """A bare repo with one commit; yields (remote url, function to clone it)."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        sh(d, "git", "init", "-q", "--bare", "-b", "master", "remote.git")
        sh(d, "git", "init", "-q", "-b", "master", "seed")
        for name in cr.ROW_KEYED:
            (d / "seed" / name).write_text(
                "\n".join([HEADER] + [f"{c},Whole,1,2026-10,x" for c in COUNTRIES]) + "\n")
        (d / "seed" / "manifest.json").write_text("{}\n")
        sh(d / "seed", "git", "add", ".")
        sh(d / "seed", "git", "commit", "-q", "-m", "seed")
        url = (d / "remote.git").as_uri()
        sh(d / "seed", "git", "push", "-q", url, "master")

        def clone(name):                       # shallow, like actions/checkout
            sh(d, "git", "clone", "-q", "--depth", "1", url, name)
            return d / name
        yield d / "remote.git", clone


def render(clone, country, value="2"):
    """What R/render_country.R leaves behind, in small."""
    for name in cr.ROW_KEYED:
        p = clone / name
        p.write_text(p.read_text().replace(f"{country},Whole,1,", f"{country},Whole,{value},"))
    (clone / "images").mkdir(exist_ok=True)
    (clone / "images" / f"{country}.png").write_bytes(value.encode())


def start(clone, country):
    return subprocess.Popen(
        [sys.executable, str(SCRIPT), "--message", f"chore: render {country} (Whole)",
         "--branch", "master", "images", *cr.ROW_KEYED, "posts"],
        cwd=clone, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def in_process(clone, message, **kw):
    """commit_and_push() in this process, so a test can hook cr.git."""
    cwd, env, buf = os.getcwd(), dict(os.environ), io.StringIO()
    os.chdir(clone)
    try:
        with contextlib.redirect_stdout(buf):
            code = cr.commit_and_push(message, "master", ["images", *cr.ROW_KEYED],
                                      pause=0.0, **kw)
    finally:
        os.chdir(cwd)
        os.environ.clear()
        os.environ.update(env)
    return code, buf.getvalue()


def test_parallel_renders_of_neighbouring_countries_all_land():
    with remote() as (bare, clone):
        clones = [(clone(c), c) for c in COUNTRIES]     # all from the same commit
        for path, country in clones:
            render(path, country)
        runs = [(start(path, country), country) for path, country in clones]
        for p, country in runs:
            out, _ = p.communicate(timeout=60)
            assert p.returncode == 0, f"{country}: {out}"
        expected = "\n".join([HEADER] + [f"{c},Whole,2,2026-10,x" for c in COUNTRIES]) + "\n"
        for name in cr.ROW_KEYED:
            assert sh(bare, "git", "show", f"master:{name}") == expected, name
        assert sh(bare, "git", "ls-tree", "--name-only", "master", "images/").split() == \
            [f"images/{c}.png" for c in COUNTRIES]
        log = sh(bare, "git", "log", "--format=%s|%an|%ae", "master").split("\n")
        assert len([l for l in log if l.startswith("chore: render")]) == len(COUNTRIES)
        assert f"chore: render France (Whole)|{cr.AUTHOR}|{cr.EMAIL}" in log


def test_a_push_that_loses_the_race_is_repeated():
    # Another commit lands after our fetch and before our push: the exact window
    # that dropped renders ("cannot lock ref" / "fetch first").
    with remote() as (bare, clone):
        ours, other = clone("ours"), clone("other")
        render(ours, "Austria")
        real, raced = cr.git, []

        def git(*args, **kw):
            if args[0] == "push" and not raced:
                raced.append(1)
                (other / "manifest.json").write_text('{"new": 1}\n')
                sh(other, "git", "commit", "-qam", "chore: update manifest (CI)")
                sh(other, "git", "push", "-q", "origin", "master")
            return real(*args, **kw)
        cr.git = git
        try:
            code, out = in_process(ours, "chore: render Austria (Whole)")
        finally:
            cr.git = real
        assert code == 0 and "attempt 1/" in out and "(attempt 2)" in out, out
        assert sh(bare, "git", "show", "master:manifest.json") == '{"new": 1}\n'
        assert "Austria,Whole,2," in sh(bare, "git", "show", "master:params.csv")


def test_the_same_row_rendered_twice_is_a_conflict_and_pushes_nothing():
    with remote() as (bare, clone):
        first, second = clone("first"), clone("second")
        render(first, "Belgium", "2")
        render(second, "Belgium", "3")
        assert in_process(first, "first")[0] == 0
        before = sh(bare, "git", "rev-parse", "master")
        code, out = in_process(second, "second")
        assert code == 1 and "::error::the render conflicts" in out and "params.csv" in out, out
        assert sh(bare, "git", "rev-parse", "master") == before


def test_nothing_to_commit_and_an_unreachable_remote():
    with remote() as (bare, clone):
        c = clone("c")
        before = sh(bare, "git", "rev-parse", "master")
        assert in_process(c, "x") == (0, "Nothing to commit.\n")
        render(c, "Canada")
        sh(c, "git", "remote", "set-url", "origin", (bare.parent / "gone.git").as_uri())
        code, out = in_process(c, "x", attempts=3)
        assert code == 1 and "could not push to master after 3 attempts" in out, out
        assert sh(bare, "git", "rev-parse", "master") == before


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} tests passed")
