#!/usr/bin/env python3
"""Build the monthly Gallery release note. Does not publish a release.

The note keeps the Release: lines of pull requests merged in the stand month,
grouped by the PR's Release-section: line, plus a short data-status summary and
a link to every merged pull request. See AGENTS.md, Conventions.
"""
from __future__ import annotations

import argparse
import csv
import json
import calendar
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Fixed order of the note. A PR picks one with a `Release-section:` line.
SECTIONS = ["Highlights", "Added", "Changed", "Data"]
OTHER = "Other"
MAX_NAMED = 8


def stand_month(today: date, explicit: str = "") -> str:
    if explicit:
        return explicit
    return f"{today.year}-{today.month:02d}"


def next_month(month: str) -> str:
    year, mon = (int(p) for p in month.split("-"))
    if mon == 12:
        return f"{year + 1}-01"
    return f"{year}-{mon + 1:02d}"


def release_lines(bodies: list[str]) -> list[str]:
    out = []
    for body in bodies:
        for line in (body or "").splitlines():
            if line.startswith("Release:"):
                text = line.split(":", 1)[1].strip()
                if text:
                    out.append(text)
    return out


# Older PRs may still say "Data fetching"; that is Data.
SECTION_ALIASES = {"data fetching": "Data", "data-fetching": "Data"}


def section_of(body: str) -> str:
    """The first valid `Release-section:` value of a PR body, else ''."""
    by_key = {name.casefold(): name for name in SECTIONS}
    by_key.update(SECTION_ALIASES)
    for line in (body or "").splitlines():
        if line.startswith("Release-section:"):
            value = " ".join(line.split(":", 1)[1].split()).casefold()
            if value in by_key:
                return by_key[value]
    return ""


def _key(text: str) -> str:
    return " ".join(text.casefold().split())


def release_items(prs: list[dict]) -> list[dict]:
    """One item per distinct Release: sentence: text, section, PR numbers.

    The same sentence in several PRs is listed once and cites all of them.
    """
    items: list[dict] = []
    seen: dict[str, dict] = {}
    for pr in prs:
        body = pr.get("body") or ""
        section = section_of(body)
        for text in release_lines([body]):
            item = seen.get(_key(text))
            if item is None:
                item = {"text": text, "section": section, "prs": []}
                seen[_key(text)] = item
                items.append(item)
            elif not item["section"]:
                item["section"] = section
            number = pr.get("number")
            if number and number not in item["prs"]:
                item["prs"].append(number)
                item["prs"].sort()
    return items


def latest_periods(data_dir: Path) -> dict[str, str]:
    found = {}
    for path in sorted(data_dir.glob("*.csv")):
        if "_" in path.stem:
            continue
        latest = ""
        with path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                period = (row.get("period") or "").strip()
                if period > latest:
                    latest = period
        if latest:
            found[path.stem] = latest
    return found


def data_half(latest: dict[str, str]) -> str:
    if not latest:
        return "No country series found."
    lead = max(latest.values())
    at_lead = sorted(name for name, period in latest.items() if period == lead)
    behind = sorted(
        ((name, period) for name, period in latest.items() if period != lead),
        key=lambda item: item[1],
    )
    named = ", ".join(at_lead[:MAX_NAMED])
    if len(at_lead) > MAX_NAMED:
        named += f", and {len(at_lead) - MAX_NAMED} more"
    lines = [f"{len(at_lead)} series through {lead}: {named}."]
    if behind:
        shown = ", ".join(f"{name} {period}" for name, period in behind[:8])
        more = len(behind) - 8
        tail = f", and {more} more" if more > 0 else ""
        lines.append(f"Still earlier: {shown}{tail}.")
    else:
        lines.append("No series is behind that month.")
    return " ".join(lines)


def _bullet(item: dict) -> str:
    refs = ", ".join(f"#{n}" for n in sorted(item["prs"]))
    return f"- {item['text']} ({refs})" if refs else f"- {item['text']}"


def prs_link(repo: str, month: str) -> str:
    year, mon = (int(p) for p in month.split("-"))
    last = calendar.monthrange(year, mon)[1]
    return (
        f"https://github.com/{repo}/pulls?q=is%3Apr+is%3Amerged"
        f"+merged%3A{month}-01..{month}-{last:02d}"
    )


def render_note(month: str, items: list[dict], data: str, link: str = "") -> str:
    parts = [f"## v{month}", ""]
    if not items:
        parts.append("No reading changes were marked this month.")
        parts.append("")
    elif not any(i["section"] for i in items):
        # No PR names a section: one flat list, as before categories existed.
        parts.extend(_bullet(i) for i in items)
        parts.append("")
    else:
        for name in [*SECTIONS, OTHER]:
            group = [
                i for i in items
                if (i["section"] or OTHER) == name
            ]
            if group:
                parts.append(f"### {name}")
                parts.extend(_bullet(i) for i in group)
                parts.append("")
    parts.extend(["### Data status", "", data, ""])
    if link:
        parts.extend([f"[All merged pull requests of the month]({link})", ""])
    return "\n".join(parts)


def citation(tag: str, released: str) -> str:
    # Two licences (scripts/test_citation_line.py pins both): MIT for the
    # code, CC BY 4.0 for charts, fits, footnotes and methodology text.
    return f"""cff-version: 1.2.0
message: >-
  Cite this release, not the moving branch. Cite the original source for a
  number, and the Gallery for a fit or a chart. The code is under the MIT
  License (LICENSE); charts, fitted parameters, footnotes and methodology
  text are under CC BY 4.0 (LICENSE-CONTENT). Registration figures in data/
  are not covered by either licence; they remain under the terms of their
  original sources.
title: BEV Trajectory Gallery
version: {tag}
date-released: {released}
url: https://github.com/LeRaffl/LeRaffl-Gallery/releases/tag/{tag}
repository-code: https://github.com/LeRaffl/LeRaffl-Gallery
authors:
  - family-names: Wellmann
    given-names: Raphael
    alias: "@LeRaffl"
license:
  - MIT
  - CC-BY-4.0
keywords:
  - battery-electric vehicles
  - market share
  - S-curve
  - trailing twelve months
"""


def _gh_prs(repo: str, month: str) -> list[dict]:
    end = next_month(month)
    search = f"merged:>={month}-01 merged:<{end}-01"
    raw = subprocess.check_output(
        [
            "gh", "pr", "list", "-R", repo, "--state", "merged",
            "--limit", "200", "--search", search,
            "--json", "number,title,body,mergedAt",
        ],
        text=True,
    )
    return json.loads(raw)


def build(month: str, data_dir: Path, prs: list[dict], repo: str = "LeRaffl/LeRaffl-Gallery") -> str:
    ordered = sorted(prs, key=lambda pr: pr.get("number") or 0, reverse=True)
    return render_note(
        month,
        release_items(ordered),
        data_half(latest_periods(data_dir)),
        prs_link(repo, month),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default="")
    ap.add_argument("--write", default="")
    ap.add_argument("--citation-out", default="")
    ap.add_argument("--released", default="")
    ap.add_argument("--repo", default="LeRaffl/LeRaffl-Gallery")
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    args = ap.parse_args(argv)
    month = stand_month(date.today(), args.month)
    prs = _gh_prs(args.repo, month)
    note = build(month, Path(args.data_dir), prs, args.repo)
    if args.write:
        Path(args.write).write_text(note, encoding="utf-8")
    else:
        sys.stdout.write(note)
    if args.citation_out:
        tag = f"v{month}"
        released = args.released or date.today().isoformat()
        Path(args.citation_out).write_text(citation(tag, released), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
