#!/usr/bin/env python3
"""Commit a render's outputs and get them onto the branch, whatever else lands
there in the meantime. Used by .github/workflows/render-country.yml; stdlib and
git only, because it runs inside the R render image.

    python3 scripts/commit_render.py --message "chore: render Malta (Whole)" \\
        --branch master images params.csv series_meta.csv weights.csv posts bands

Several countries render at the same time and all push to one branch. A single
pull followed by a single push lost whole renders in two ways:

  * another run pushed between the pull and the push ("cannot lock ref",
    "fetch first"). Here a rejected push is fetched, rebased and pushed again.
  * two runs changed neighbouring rows of params.csv / weights.csv /
    series_meta.csv, which git's line merge calls a conflict although the rows
    belong to different countries. Here those files are merged by row, keyed on
    country and variant, through a git merge driver set up for this clone only.

The same row changed differently on both sides, or any other conflicting file,
is a real conflict: the run fails and nothing is pushed.
"""
from __future__ import annotations

import argparse
import os
import random
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROW_KEYED = ("params.csv", "weights.csv", "series_meta.csv")
ATTEMPTS = 10
AUTHOR = "github-actions"
EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


# --- three-way merge of a CSV keyed on its first two columns ---------------
def read_rows(path: str) -> dict[bytes, bytes]:
    """{country,variant: whole line}, in file order. Lines stay untouched bytes:
    R/upsert.R writes both key columns bare, so splitting on "," is exact."""
    rows: dict[bytes, bytes] = {}
    for line in Path(path).read_bytes().splitlines():
        if not line:
            continue
        key = b",".join(line.split(b",", 2)[:2])
        if key in rows:
            raise ValueError(f"duplicate row {key.decode('utf-8', 'replace')!r}")
        rows[key] = line
    return rows


def merge_rows(base: dict[bytes, bytes], ours: dict[bytes, bytes],
               theirs: dict[bytes, bytes]) -> dict[bytes, bytes]:
    """`ours` plus everything `theirs` changed since `base`. ValueError when both
    sides changed the same row differently."""
    out = dict(ours)
    previous = None
    for key in list(theirs) + [k for k in base if k not in theirs]:
        o, a, b = base.get(key), ours.get(key), theirs.get(key)
        if b != o and a != b:                 # they changed it, we lack that
            if a != o:
                raise ValueError(f"both sides changed {key.decode('utf-8', 'replace')!r}")
            if b is None:
                del out[key]
            elif key in out:
                out[key] = b
            else:                             # new row: keep it next to its neighbour
                items = list(out.items())
                at = next((i + 1 for i, (k, _) in enumerate(items) if k == previous),
                          len(items))
                out = dict(items[:at] + [(key, b)] + items[at:])
        if key in out:
            previous = key
    return out


def merge_driver(base: str, ours: str, theirs: str) -> int:
    """git merge driver: writes the result to `ours`; non-zero = conflict."""
    try:
        merged = merge_rows(read_rows(base), read_rows(ours), read_rows(theirs))
    except ValueError as e:
        print(f"row merge: {e}", file=sys.stderr)
        return 1
    Path(ours).write_bytes(b"".join(line + b"\n" for line in merged.values()))
    return 0


# --- commit and push -------------------------------------------------------
def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if check and r.returncode:
        sys.exit(f"::error::git {args[0]} failed\n{r.stdout}")
    return r


def install_merge_driver() -> None:
    """For this clone only (.git/config and .git/info/attributes)."""
    script = shlex.quote(str(Path(__file__).resolve()))
    git("config", "merge.csvrows.name", "CSV rows keyed on country,variant")
    git("config", "merge.csvrows.driver",
        f"{shlex.quote(sys.executable)} {script} --merge-driver %O %A %B")
    attributes = Path(git("rev-parse", "--git-path", "info/attributes").stdout.strip())
    attributes.parent.mkdir(parents=True, exist_ok=True)
    have = attributes.read_text(encoding="utf-8") if attributes.exists() else ""
    if "merge=csvrows" not in have:
        attributes.write_text(
            have + "".join(f"/{f} merge=csvrows\n" for f in ROW_KEYED), encoding="utf-8")


def commit_and_push(message: str, branch: str, paths: list[str],
                    attempts: int = ATTEMPTS, pause: float = 2.0) -> int:
    os.environ.update(GIT_AUTHOR_NAME=AUTHOR, GIT_AUTHOR_EMAIL=EMAIL,
                      GIT_COMMITTER_NAME=AUTHOR, GIT_COMMITTER_EMAIL=EMAIL)
    git("add", "--", *[p for p in paths if Path(p).exists()])
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        print("Nothing to commit.")
        return 0
    git("commit", "-q", "-m", message)
    install_merge_driver()

    remote = f"refs/remotes/origin/{branch}"
    out = ""
    for attempt in range(1, attempts + 1):
        fetched = git("fetch", "-q", "--no-tags", "origin",
                      f"+refs/heads/{branch}:{remote}", check=False)
        if fetched.returncode == 0:
            rebased = git("rebase", "--autostash", remote, check=False)
            if rebased.returncode:
                files = git("diff", "--name-only", "--diff-filter=U").stdout.split("\n")
                git("rebase", "--abort", check=False)
                print(rebased.stdout)
                print("::error::the render conflicts with a commit that landed on "
                      f"{branch} meanwhile ({', '.join(f for f in files if f) or 'see above'}). "
                      "Nothing was pushed; run the render again.")
                return 1
            pushed = git("push", "origin", f"HEAD:refs/heads/{branch}", check=False)
            if pushed.returncode == 0:
                print(f"Pushed {git('rev-parse', '--short', 'HEAD').stdout.strip()} to "
                      f"{branch} (attempt {attempt}).")
                return 0
            out = pushed.stdout
        else:
            out = fetched.stdout
        print(f"attempt {attempt}/{attempts} did not get through:\n{out.strip()}")
        if attempt < attempts:                # random, so parallel renders spread out
            time.sleep(random.uniform(0.5, 1.0) * pause * min(attempt, 5))
    print(f"::error::could not push to {branch} after {attempts} attempts")
    return 1


def main() -> int:
    if sys.argv[1:2] == ["--merge-driver"]:
        return merge_driver(*sys.argv[2:5])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--message", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("paths", nargs="+")
    a = ap.parse_args()
    return commit_and_push(a.message, a.branch, a.paths)


if __name__ == "__main__":
    sys.exit(main())
