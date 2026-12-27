#!/usr/bin/env python3
"""Generate public, reader-facing country "source pages" for the gallery.

Each `docs/architecture/NN-source-*.md` may carry a YAML front-matter block
(the structured content model from proposal doc 31). This script reads that
front-matter plus live facts from `params.csv` and the per-country data CSV,
fills a single theme-aware HTML template, and writes one page per country to
`sources/<slug>.html` — plus a `sources/index.html` directory page.

Explainer pages: any other `docs/architecture/*.md` whose front-matter sets
`explainer: true` (e.g. 61-tag-system.md → `sources/tags.html`, "How the tags
work"; 65-fleet-model.md → `sources/fleet.html`, "How the Fleet tab is
calculated") is rendered with the same flow / decision-tree (BPMN-style)
renderer from its `processing:` block, plus optional `sections:` and live
widgets (`boxplots: true` mounts assets/tag_boxplots.js on top of
assets/fit_core.js + assets/tag_system.js; `figures: fleet` mounts
assets/fleet_figures.js, and a section's `figure:` names the chart drawn
under it). `flow_heading` / `flow_position: top` title and place the flow. They are not countries, so
they never appear in sources.json or the directory.

The pages are served straight from the repo by GitHub Pages, so the generated
HTML is committed. Re-run this whenever a source doc's front-matter or the
underlying CSV changes:

    python3 scripts/build_source_pages.py

Design notes:
- Front-matter is the single source of truth for definitions/caveats; latest
  period and TTM BEV share are read at build time (never hand-maintained).
- A doc with no front-matter is skipped, so this can roll out country by
  country without touching the ~18 docs that don't have a block yet.
"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
from pathlib import Path

import yaml

import flyer
import market_structure
import model_card as mc
import oil_card
import page_head
import region_card
import scope_words
import snippet_card
import social_card

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs" / "architecture"
PARAMS = REPO / "params.csv"
STUBS = DOCS / "country_source_stubs.yaml"
CANDIDATES = DOCS / "candidate_sources.yaml"
OUT_DIR = REPO / "sources"
GH_BLOB = "https://github.com/LeRaffl/LeRaffl-Gallery/blob/master"

# Every entry (doc front-matter or stub) must carry these before it can
# become a page — the --check mode enforces it in CI.
REQUIRED_FIELDS = ("country", "slug", "source_name", "variants", "method")

# Checked-but-not-built countries (candidate_sources.yaml) need these instead:
# they have no data file, no variants and no acquisition method.
CANDIDATE_REQUIRED = ("country", "slug", "verdict", "checked", "summary",
                      "findings", "doc")

# A candidate's verdict replaces the method chip on its page and card.
VERDICT_LABELS = {
    "viable": "Viable",
    "deferred": "Deferred",
    "lead": "Lead",
    "shelved": "Shelved",
    "no-source": "No source",
}
VERDICT_DESC = {
    "viable": "a usable source exists and was verified — not built yet",
    "deferred": "the data model is confirmed, but the build is waiting on an open problem",
    "lead": "a promising source, not yet verified in detail",
    "shelved": "a source exists, but fails the gallery's bar (completeness, access or price)",
    "no-source": "no published series with a fuel split was found",
}

# How the data is acquired — the page's headline label (replaces the old
# live/planned status). One of these five buckets per country.
METHOD_LABELS = {
    "api": "API",
    "scrape": "Scrape",
    "pdf": "PDF",
    "file": "File",
    "manual": "Manual",
}
METHOD_DESC = {
    "api": "pulled from a structured API / query endpoint",
    "scrape": "scraped from a web portal or dashboard",
    "pdf": "parsed from a published PDF",
    "file": "downloaded as a data file (XLSX / Parquet / ODS / zip)",
    "manual": "entered by hand from the published source",
}


# --------------------------------------------------------------------------
# Reading inputs
# --------------------------------------------------------------------------

def read_front_matter(path: Path) -> dict | None:
    """Return the parsed YAML front-matter of a markdown file, or None."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    block = text[3:end]
    try:
        data = yaml.safe_load(block)
    except yaml.YAMLError as exc:  # malformed block — surface, don't guess
        print(f"  ! {path.name}: front-matter parse error: {exc}", file=sys.stderr)
        return None
    return data if isinstance(data, dict) else None


def load_params() -> dict[tuple[str, str], dict]:
    """Map (country, variant) -> param row (for data_per + ttm_bev_share)."""
    out: dict[tuple[str, str], dict] = {}
    if not PARAMS.exists():
        return out
    with PARAMS.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[(row["country"], row["variant"])] = row
    return out


def latest_csv_row(data_file: str) -> dict | None:
    """Return the last data row of a per-country CSV (by file order)."""
    if not data_file:
        return None
    path = REPO / data_file
    if not path.is_file():
        return None
    last = None
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("period"):
                last = row
    return last


# --------------------------------------------------------------------------
# Reading the per-variant CSVs
#
# Everything below is derived from the committed CSVs at build time, never
# hand-maintained: coverage spans, cadence, and which fuel columns a source
# actually populates. That way the page cannot drift from the data it
# describes — if the pipeline changes what it writes, the page changes with it.
# --------------------------------------------------------------------------

# Canonical fuel columns in display order. Not every country writes all of
# them; the matrix below reports exactly which ones carry values.
FUEL_COLUMNS = [
    "BEV", "PHEV", "EREV", "HEV",
    "PETROL", "DIESEL", "FLEXFUEL", "ICE", "OTHERS",
]

CADENCE_ORDER = {"monthly": 0, "quarterly": 1, "annual": 2, "yearly": 2}
# A monthly row partly estimated from a year or quarter (docs/architecture/03) is a month
# for cadence purposes; the coverage caption names it separately.
ESTIMATED_CADENCES = {"monthly_est": "monthly"}


def variant_file(fm: dict, variant: str) -> str | None:
    """Repo-relative CSV path for a variant, by the repo-wide naming rule.

    `Whole` lives in the country's base file; every other variant is the same
    path with `_<Variant>` before the extension (data/Canada_Pickups.csv,
    data/Thailand_3-Wheelers.csv, …). Explicit `variant_files` entries in the
    front-matter win, for anything that ever breaks the convention.
    """
    explicit = (fm.get("variant_files") or {}).get(variant)
    if explicit:
        return explicit
    base = fm.get("data_file")
    if not base or not base.endswith(".csv"):
        return None
    if variant == "Whole":
        return base
    return f"{base[:-4]}_{variant}.csv"


def read_variant_facts(path: str | None) -> dict | None:
    """Coverage, cadence and populated-column facts for one variant CSV."""
    if not path:
        return None
    fp = REPO / path
    if not fp.is_file():
        return None

    periods: list[str] = []
    cadences: set[str] = set()
    estimated: list[str] = []
    filled: dict[str, int] = {c: 0 for c in FUEL_COLUMNS}
    nonzero: dict[str, int] = {c: 0 for c in FUEL_COLUMNS}
    present: set[str] = set()

    with fp.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        present = {c for c in (reader.fieldnames or []) if c in FUEL_COLUMNS}
        for row in reader:
            period = (row.get("period") or "").strip()
            if not period:
                continue
            periods.append(period)
            label = (row.get("time_interval") or "").strip().lower()
            if label in ESTIMATED_CADENCES:
                estimated.append(period)
                label = ESTIMATED_CADENCES[label]
            cadences.add(label)
            for col in present:
                raw = (row.get(col) or "").strip()
                if raw == "":
                    continue
                filled[col] += 1
                try:
                    if float(raw) != 0:
                        nonzero[col] += 1
                except ValueError:
                    pass

    if not periods:
        return None

    periods.sort()
    labelled = sorted((c for c in cadences if c),
                      key=lambda c: CADENCE_ORDER.get(c, 9))
    observed, uniform = observed_cadence(periods)
    return {
        "path": path,
        "periods": periods,
        "first": periods[0],
        "last": periods[-1],
        "rows": len(periods),
        # What the periods actually do, and what the rows claim. These
        # disagree in a few CSVs (blocks of consecutive months carrying
        # time_interval=quarterly), so the page reports the observed spacing
        # and says when the label contradicts it, rather than repeating a
        # label the data does not support.
        "cadence": [observed] if observed else labelled,
        "labelled": labelled,
        # True when the rows claim a cadence the spacing does not support.
        "cadence_mismatch": bool(
            observed and uniform and set(labelled) - {observed}),
        "present": present,
        # Periods labelled monthly_est (months partly estimated).
        "estimated": sorted(estimated),
        "filled": filled,
        "nonzero": nonzero,
    }


def observed_cadence(periods: list[str]) -> tuple[str | None, bool]:
    """(cadence, uniform) inferred from how the period labels are spaced.

    `uniform` is True when nearly every step matches the dominant one — i.e.
    the series really is one cadence throughout, so any *other* time_interval
    label on its rows is a mislabel rather than a genuine cadence change.
    """
    xs = sorted({year_of(p) for p in periods})
    if len(xs) < 2:
        return None, False
    gaps = [round((b - a) * 12) for a, b in zip(xs, xs[1:])]
    dominant = max(set(gaps), key=gaps.count)
    uniform = gaps.count(dominant) / len(gaps) >= 0.9
    return {1: "monthly", 3: "quarterly", 12: "yearly"}.get(dominant), uniform


def month_runs(periods: list[str]) -> str:
    """'2022-09 … 2022-10, 2023-08 … 2024-08' for a sorted list of YYYY-MM."""
    def idx(p: str) -> int:
        return int(p[:4]) * 12 + int(p[5:7]) - 1
    runs: list[list[str]] = []
    for p in periods:
        if runs and idx(p) == idx(runs[-1][-1]) + 1:
            runs[-1].append(p)
        else:
            runs.append([p])
    return ", ".join(r[0] if len(r) == 1 else f"{r[0]} … {r[-1]}" for r in runs)


def collect_variant_facts(fm: dict) -> list[tuple[str, dict | None]]:
    """(variant, facts) in declared order; facts is None when there is no CSV.

    A declared variant with no file under `data/` is not an error — a few
    series (all of India) are still rendered
    from the maintainer's local pipeline and were never committed. Carrying
    the `None` through means the page can say that out loud instead of
    quietly showing one fewer row than the variant count promises.
    """
    return [(v, read_variant_facts(variant_file(fm, v)))
            for v in (fm.get("variants") or [])]


def year_of(period: str) -> float:
    """Fractional year for a period label (YYYY, YYYY-MM), for the timeline."""
    try:
        year = int(period[:4])
    except (ValueError, TypeError):
        return 0.0
    if len(period) >= 7 and period[4] == "-":
        try:
            return year + (int(period[5:7]) - 1) / 12.0
        except ValueError:
            return float(year)
    return float(year)


def contiguous_runs(periods: list[str], cadence: list[str]) -> list[tuple[float, float]]:
    """Group sorted periods into runs, splitting where the series has a gap.

    A "gap" is a jump larger than ~2 expected steps, so a normal monthly or
    quarterly rhythm stays one run while a real hole in the history (or a
    cadence seam like Canada's yearly→quarterly switch) shows as a break.
    """
    if not periods:
        return []
    step = 1.0 if (cadence and cadence[0] in ("annual", "yearly")) else (
        0.25 if (cadence and cadence[0] == "quarterly") else 1 / 12.0)
    tol = step * 2.5

    xs = [year_of(p) for p in periods]
    runs: list[tuple[float, float]] = []
    start = prev = xs[0]
    for x in xs[1:]:
        if x - prev > tol:
            runs.append((start, prev + step))
            start = x
        prev = x
    runs.append((start, prev + step))
    return runs


# --------------------------------------------------------------------------
# Small rendering helpers
# --------------------------------------------------------------------------

def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def pct(value) -> str:
    """Format a 0..1 share as a percentage, or "—" if it isn't one.

    A share outside [0, 1] cannot be real, so it is suppressed rather than
    published. This is not hypothetical: `params.csv` currently carries
    `ttm_bev_share = 2019` for both Nepal variants — a stray year in the
    share column — which would otherwise render as "201900.0%".
    """
    try:
        share = float(value)
    except (TypeError, ValueError):
        return "—"
    if not 0.0 <= share <= 1.0:
        return "—"
    return f"{share * 100:.1f}%"


def method_chip(method: str) -> str:
    label = METHOD_LABELS.get(method, method or "—")
    title = METHOD_DESC.get(method, "")
    return (f'<span class="chip chip--{esc(method)}" title="{esc(title)}">'
            f'{esc(label)}</span>')


def gh_link(path: str) -> str:
    if not path:
        return "—"
    return f'<a href="{GH_BLOB}/{esc(path)}"><code>{esc(path)}</code></a>'


# --------------------------------------------------------------------------
# Page building
# --------------------------------------------------------------------------

# The part of the flow every country shares: what happens once a month is in
# the CSV (render-country.yml → R/render_country.R, R/fit.R, R/bands.R).
RENDER_STEP = (
    "Each new or changed month re-renders the country. Shares are read from the "
    "CSV as <em>column ÷ TOTAL</em> and grouped into three curves. A generalized "
    "Weibull S-curve is fitted to the BEV and the ICE share, and the charts, the "
    "fitted parameters, the twelve-month totals and the uncertainty bands are "
    "rewritten.")

# The column → curve mapping of R/plots.R / R/render_country.R, as a decision
# tree (same renderer as a country's `decision:` steps).
RENDER_TREE = {
    "ask": "Which curve does a CSV column count towards?",
    "branches": [
        {"when": "BEV", "then": "BEV"},
        {"when": "PHEV or EREV (plug-in hybrids, range extenders)", "then": {
            "ask": "Does the source split plug-ins from other hybrids?",
            "branches": [
                {"when": "yes", "then": "PHEV"},
                {"when": "no — one combined hybrid figure (parked in HEV)",
                 "then": "ICE", "note": "the PHEV curve is left out, never drawn at zero"},
            ]}},
        {"when": "HEV or MHEV (full and mild hybrids — no plug)", "then": "ICE"},
        {"when": "petrol, diesel, gas, flex-fuel, others", "then": "ICE"},
    ],
}


# Outcomes of a processing rule that are fuel columns, not powertrain classes:
# rendered as an ICE badge carrying the column name.
ICE_COLUMNS = {"PETROL", "DIESEL", "OTHERS", "GAS", "CNG", "LPG", "FLEXFUEL", "ETHANOL"}


def processing_outcome(value) -> str:
    v = str(value or "").strip()
    if v.upper() in CLASS_ORDER:
        return cls_badge(v)
    if v.upper() in ICE_COLUMNS:
        return f'<span class="cls cls--ice">{esc(v.upper())}</span>'
    return esc(v)


# Leaves of a decision tree that name a variant (pill) or "no variant".
VARIANT_LEAVES = {"Whole", "Private", "Industry", "Used", "Resale", "Vans", "HDV",
                  "Buses", "2-Wheelers", "3-Wheelers", "4-Wheelers", "Pickups",
                  "Rental", "NonRental", "Wholesale"}
NO_VARIANT = {"in no variant", "no variant", "not counted", "dropped"}


def decision_leaf(value) -> str:
    v = str(value if value is not None else "").strip()
    # "Whole + Private" (counted in both) or "PETROL / DIESEL" (as recorded):
    # each part as its own pill or badge.
    for sep in (" + ", " / "):
        parts = v.split(sep)
        if len(parts) > 1 and all(p in VARIANT_LEAVES or p.upper() in CLASS_ORDER
                                  or p.upper() in ICE_COLUMNS for p in parts):
            return f'<span class="dt-sep">{sep.strip()}</span>'.join(map(decision_leaf, parts))
    if v.upper() in CLASS_ORDER or v.upper() in ICE_COLUMNS:
        return processing_outcome(v)
    if v in VARIANT_LEAVES:
        return f'<span class="dt-var">{esc(v)}</span>'
    if v.lower() in NO_VARIANT:
        return f'<span class="dt-none">{esc(v)}</span>'
    return f'<span class="dt-res">{esc(v)}</span>'


def build_decision(node: dict) -> str:
    """An if/then tree in the style of a process model (BPMN/ADONIS): a
    gateway asks one question, each branch is labelled with its answer and
    ends in a result (a class badge, a variant, a sentence) or in the next
    question. Front-matter `decision:` on a `processing:` step:

        ask: Register fuel code?
        branches:
        - when: E — electric
          then: BEV
        - when: C / F — petrol or diesel + electric
          then:
            ask: Hybrid code?
            branches: [...]
          note: optional small print under the branch
    """
    if not isinstance(node, dict):
        return decision_leaf(node)
    items = []
    for b in node.get("branches") or []:
        if not isinstance(b, dict):
            continue
        then = b.get("then")
        note = (f'<div class="dt-note">{esc(b["note"])}</div>' if b.get("note") else "")
        when = f'<span class="dt-when">{esc(b.get("when", ""))}</span>'
        if isinstance(then, dict):
            items.append(f'<li>{when}{note}{build_decision(then)}</li>')
        else:
            items.append(f'<li><div class="dt-leaf">{when}<span class="dt-arrow" '
                         f'aria-hidden="true">→</span>{decision_leaf(then)}</div>{note}</li>')
    return (f'<div class="dt"><div class="dt-q"><span class="dt-gw" aria-hidden="true">'
            f'</span>{esc(node.get("ask", ""))}</div><ul class="dt-br">{"".join(items)}</ul></div>')


def build_processing_step(step: dict) -> str:
    """One country-specific processing stage of the flow (front-matter
    `processing:` — title, text, optional `rules` as [condition, outcome]
    pairs applied top to bottom; see 31-proposal-country-source-pages.md)."""
    parts = []
    text = step.get("text") or []
    for p in ([text] if isinstance(text, str) else text):
        parts.append(f"<p>{esc(p)}</p>")
    rules = step.get("rules") or []
    if rules:
        rows = "".join(
            f'<tr><td class="num">{i}</td><td>{esc(r[0])}</td>'
            f'<td>{processing_outcome(r[1] if len(r) > 1 else "")}</td></tr>'
            for i, r in enumerate(rules, 1) if isinstance(r, (list, tuple)) and r)
        head = step.get("rules_head") or ["When", "Then"]
        parts.append('<div class="scroll"><table class="steps"><tr><th>#</th>'
                     f'<th>{esc(head[0])}</th><th>{esc(head[1])}</th></tr>{rows}</table></div>')
    if isinstance(step.get("decision"), dict):
        parts.append(build_decision(step["decision"]))
    note = step.get("note")
    if note:
        parts.append(f'<p class="dim">{esc(note)}</p>')
    return "".join(parts)


def build_flow(fm: dict) -> str:
    """A simple top-to-bottom origin → gallery pipeline, per country.

    Nodes with no content are dropped, so a stub entry that only knows its
    origin and source still renders a coherent (shorter) diagram.
    """
    src_name = esc(fm.get("source_name", "Source"))
    src_url = fm.get("source_url", "")
    src_html = f'<a href="{esc(src_url)}">{src_name}</a>' if src_url else src_name

    fetcher_html = ""
    if fm.get("fetcher"):
        fetcher_html = gh_link(fm["fetcher"]) + (
            f' · {gh_link(fm["workflow"])}' if fm.get("workflow") else "")

    stages = [
        ("Origin", esc(fm["underlying"]) if fm.get("underlying") else ""),
        ("Source / API", src_html if fm.get("source_name") else ""),
        ("Fetcher", fetcher_html),
        *[(str(s.get("title", "")), build_processing_step(s))
          for s in (fm.get("processing") or []) if isinstance(s, dict)],
        ("Store", gh_link(fm["data_file"]) if fm.get("data_file") else ""),
        ("Render", f"<p>{RENDER_STEP}</p>{build_decision(RENDER_TREE)}"
                   if fm.get("data_file") else ""),
        ("Gallery", '<a href="../">BEV Trajectories gallery</a>'),
    ]
    stages = [(t, s) for t, s in stages if s]

    nodes = []
    for i, (title, sub) in enumerate(stages):
        if i:
            nodes.append('<div class="flow-arrow" aria-hidden="true">▼</div>')
        nodes.append(
            f'<div class="flow-node"><div class="flow-title">{esc(title)}</div>'
            f'<div class="flow-sub">{sub}</div></div>')
    return '<div class="flow">' + "".join(nodes) + "</div>"


def build_coverage(variant_facts: list[tuple[str, dict | None]]) -> str:
    """Timeline of what history we actually hold, one row per variant.

    Single-hue segmented bars on a shared year axis: the segments are the
    contiguous runs, so a gap in the history reads as a gap in the bar. This
    is the one thing about a source that prose consistently fails to convey —
    "2014-01 onward" hides a hole, a bar does not.
    """
    variant_facts = [(v, f) for v, f in variant_facts if f]
    if not variant_facts:
        return ""

    lo = min(year_of(f["first"]) for _, f in variant_facts)
    hi = max(year_of(f["last"]) for _, f in variant_facts) + 1
    if hi - lo < 1:
        hi = lo + 1

    label_w, right_pad, row_h, bar_h = 118, 58, 26, 12
    plot_w = 470
    height = len(variant_facts) * row_h + 30
    width = label_w + plot_w + right_pad

    def x_of(year: float) -> float:
        return label_w + (year - lo) / (hi - lo) * plot_w

    # Year gridlines at a readable density (never more than ~10 labels).
    span = hi - lo
    step = 1
    for candidate in (1, 2, 5, 10, 20):
        if span / candidate <= 10:
            step = candidate
            break
    first_tick = int(lo) + ((-int(lo)) % step)

    parts = [
        f'<svg class="cov" viewBox="0 0 {width} {height}" width="100%" '
        f'height="{height}" role="img" '
        f'aria-label="History held per variant, by year">']

    for tick in range(first_tick, int(hi) + 1, step):
        x = x_of(tick)
        parts.append(
            f'<line class="cov-grid" x1="{x:.1f}" y1="6" x2="{x:.1f}" '
            f'y2="{len(variant_facts) * row_h + 8}"/>')
        parts.append(
            f'<text class="cov-tick" x="{x:.1f}" '
            f'y="{len(variant_facts) * row_h + 24}" '
            f'text-anchor="middle">{tick}</text>')

    for i, (variant, facts) in enumerate(variant_facts):
        y = 10 + i * row_h
        parts.append(
            f'<text class="cov-label" x="0" y="{y + bar_h - 2}">{esc(variant)}</text>')
        for a, b in contiguous_runs(facts["periods"], facts["cadence"]):
            xa, xb = x_of(a), x_of(min(b, hi))
            parts.append(
                f'<rect class="cov-bar" x="{xa:.1f}" y="{y}" '
                f'width="{max(xb - xa, 1.5):.1f}" height="{bar_h}" rx="3">'
                f'<title>{esc(variant)}: {esc(facts["first"])} → '
                f'{esc(facts["last"])}</title></rect>')
        cadence = "/".join(facts["cadence"]) or "—"
        parts.append(
            f'<text class="cov-meta" x="{label_w + plot_w + 6}" '
            f'y="{y + bar_h - 2}">{esc(cadence)}</text>')

    parts.append("</svg>")

    notes = ", ".join(
        f"{esc(v)} {esc(f['first'])}–{esc(f['last'])} ({f['rows']} rows)"
        for v, f in variant_facts)

    # Where a CSV also carries other time_interval labels, say so in the
    # caption rather than beside the bar, where it would overflow.
    mixed = {c for _, f in variant_facts
             for c in f["labelled"] if c not in f["cadence"]}
    if mixed:
        notes += (". Some rows additionally carry a <code>time_interval</code> of "
                  + "/".join(f"<code>{esc(c)}</code>" for c in sorted(mixed))
                  + "; the cadence shown is the spacing the periods actually have")
    est = [(v, f["estimated"]) for v, f in variant_facts if f and f.get("estimated")]
    if est:
        notes += ". " + "; ".join(
            f"{esc(v)}: {len(ps)} month{'s' if len(ps) != 1 else ''} "
            f"({esc(month_runs(ps))}) carry <code>monthly_est</code> — monthly "
            f"figures partly estimated from a year or a quarter, drawn as hollow points in the charts"
            for v, ps in est)

    return (
        '<section><h2>History we hold</h2>'
        '<p class="fig-lead">Every bar is the span actually present in our '
        'stored CSV — breaks in a bar are real gaps in the series, not '
        'rendering. Cadence is shown on the right.</p>'
        f'{"".join(parts)}'
        f'<p class="fig-note">{notes}.</p></section>')


# Glyphs for the fuel-column matrix. Labelled, never colour-alone.
_CELL_FULL = ('<span class="cell cell--yes" title="{t}">'
              '<span aria-hidden="true">●</span><span class="sr">reported</span></span>')
_CELL_ZERO = ('<span class="cell cell--zero" title="{t}">'
              '<span aria-hidden="true">◐</span><span class="sr">always zero</span></span>')
_CELL_NONE = ('<span class="cell cell--no" title="{t}">'
              '<span aria-hidden="true">·</span><span class="sr">not reported</span></span>')


def build_column_matrix(variant_facts: list[tuple[str, dict | None]]) -> str:
    """Which fuel columns each variant actually carries values for.

    The single most misread thing about this dataset: a blank column does not
    mean "no such cars", it means "this source does not split them out"
    (Finland's full hybrids sit inside Petrol; Thailand reports one aggregate
    ICE). Showing filled / always-zero / absent per column makes that legible
    without reading the caveats.
    """
    variant_facts = [(v, f) for v, f in variant_facts if f]
    if not variant_facts:
        return ""

    # Columns the CSV schema *offers*, not just the ones with values — a
    # column that exists and stays empty (Finland's HEV) is precisely what a
    # reader needs to see, so it must not be optimised away.
    cols = [c for c in FUEL_COLUMNS
            if any(c in f["present"] for _, f in variant_facts)]
    if not cols:
        return ""

    head = "".join(f"<th>{esc(c)}</th>" for c in cols)
    body = []
    for variant, facts in variant_facts:
        cells = []
        for col in cols:
            if col not in facts["present"] or not facts["filled"][col]:
                cells.append(_CELL_NONE.format(
                    t=f"{col}: no values in {facts['path']}"))
            elif not facts["nonzero"][col]:
                cells.append(_CELL_ZERO.format(
                    t=f"{col}: present but zero in every row"))
            else:
                share = facts["filled"][col] / facts["rows"] * 100
                cells.append(_CELL_FULL.format(
                    t=f"{col}: values in {facts['filled'][col]} of "
                      f"{facts['rows']} rows ({share:.0f}%)"))
        body.append(f"<tr><th>{esc(variant)}</th>"
                    + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")

    return (
        '<section><h2>Which fuel columns this source fills</h2>'
        '<p class="fig-lead">A blank column almost never means "no such cars" — '
        'it means this source does not split them out, and those vehicles are '
        'counted inside another column. Check the caveats for where they land.</p>'
        f'<div class="scroll"><table class="matrix"><tr><th></th>{head}</tr>'
        f'{"".join(body)}</table></div>'
        '<p class="fig-note">'
        '<span class="cell cell--yes" aria-hidden="true">●</span> reported &nbsp; '
        '<span class="cell cell--zero" aria-hidden="true">◐</span> column exists '
        'but is zero in every row &nbsp; '
        '<span class="cell cell--no" aria-hidden="true">·</span> not reported by '
        'this source. Hover a cell for the row count.</p></section>')


def build_variants_table(fm: dict, variant_facts: list[tuple[str, dict | None]],
                         params: dict | None = None, weights: dict | None = None) -> str:
    """One row per variant: what it counts, what we hold, and the raw CSV."""
    if not variant_facts:
        return ""
    notes = fm.get("variant_notes") or {}
    rows = []
    for variant, facts in variant_facts:
        if facts is None:
            held = ('<span class="dim">not in this repo</span>')
            raw = ('<span class="dim">rendered from the maintainer\'s local '
                   'pipeline; the series was never committed here</span>')
        else:
            held = (f'{esc(facts["first"])} – {esc(facts["last"])}<br>'
                    f'<span class="dim">{facts["rows"]} rows</span>')
            raw = gh_link(facts["path"])
        rows.append(
            f'<tr><th>{esc(variant)}</th>'
            f'<td>{esc(notes.get(variant, "—"))}</td>'
            f'<td class="nowrap">{held}</td>'
            + "".join(f'<td class="num">{esc(v)}</td>' for v in mc.variant_figures(
                variant_file(fm, variant), variant))
            + f'<td>{raw}</td></tr>')
    return (
        '<section><h2>Variants</h2>'
        '<p class="fig-lead">Each variant is its own series with its own CSV. '
        'Not every variant is charted in the gallery — the CSV is the '
        'authoritative record either way. BEV share and volume cover the '
        'last twelve months of each series.</p>'
        '<div class="scroll"><table class="vars">'
        '<tr><th>Variant</th><th>What it counts</th><th>Held</th>'
        '<th class="num">BEV share</th><th class="num">Registrations</th>'
        '<th>Raw data</th></tr>'
        f'{"".join(rows)}</table></div></section>')


def build_definitions(fm: dict) -> str:
    rows = []

    def row(label, value_html):
        rows.append(f"<tr><th>{esc(label)}</th><td>{value_html}</td></tr>")

    method = fm.get("method")
    if method:
        row("Acquisition",
            f'{esc(METHOD_LABELS.get(method, method))} — {esc(METHOD_DESC.get(method, ""))}')

    col_map = fm.get("column_map") or {}
    if col_map:
        pairs = "".join(
            f'<div class="map-pair"><code>{esc(k)}</code>'
            f'<span class="map-arrow">→</span><code>{esc(v)}</code></div>'
            for k, v in col_map.items())
        row("Column mapping", f'<div class="map">{pairs}</div>')

    if fm.get("scope_note"):
        row("Vehicle scope", esc(fm["scope_note"]))

    # HEV handling. `hev_note` overrides the boolean-derived text for the
    # cases where neither "split" nor "folds into combustion" is accurate
    # (e.g. a single combined hybrid bucket parked in the HEV column). A
    # stub with neither field simply omits the row rather than guessing.
    hev_row = "HEV (full hybrids)" if mc.hev_full(fm) else "HEV (hybrids without a plug)"
    if fm.get("hev_note"):
        row(hev_row, esc(fm["hev_note"]))
    elif "hev_split" in fm:
        row(hev_row,
            "split into its own column" if fm.get("hev_split")
            else "not split by the source — folds into the combustion totals")

    if fm.get("fcev"):
        row("FCEV", esc(fm["fcev"]))
    if fm.get("backfill") and fm["backfill"] != "none":
        row("Backfill", esc(fm["backfill"]))
    if fm.get("auth"):
        row("Auth", esc(fm["auth"]))

    return '<table class="defs">' + "".join(rows) + "</table>"


def build_caveats(fm: dict) -> str:
    caveats = list(fm.get("caveats") or [])
    # The footnote printed under the country's charts belongs on the card too.
    note = mc.footnote(fm.get("country", ""))
    if note and note not in caveats:
        caveats.append(f"Printed under the charts: {note}")
    if not caveats:
        return ""
    items = "".join(f"<li>{esc(c)}</li>" for c in caveats)
    return f'<section><h2>Caveats</h2><ul class="caveats">{items}</ul></section>'


def build_notes(fm: dict) -> str:
    """Optional free prose ('How it works') for the expanded national entries."""
    notes = fm.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    if not notes:
        return ""
    paras = "".join(f"<p>{esc(p)}</p>" for p in notes)
    return f'<section><h2>How it works</h2>{paras}</section>'


# --------------------------------------------------------------------------
# Reconciliation: how the charted figure relates to other published figures
# --------------------------------------------------------------------------
#
# Front-matter (optional, docs/architecture/31 "Reconciliation"):
#
#   reconciliation_heading: "Why other figures differ"     # optional
#   reconciliation:                  # one table, or a list of tables
#   - title: "From the media headline to the charted total — September 2026"
#     lead: "One sentence above the table."                 # optional
#     head: [Step, Units]                                   # optional
#     rows:
#     - ["Published national total (VnEconomy)", "62,590"]
#     - ["+ VinFast deliveries", "23,624"]
#     - ["= Whole (passenger cars ≈ M1)", "51,013"]       # "=" → result row, bold
#     - {cells: ["Police registrations 2025", "624,300"], url: https://…, note: "…"}
#     note: "Text under the table."                         # optional
#   checks_file: market/<slug>_checks.json                  # optional, generated
#
# A row is a list of cells or a dict {cells, url, note, strong}. Every row of a
# table has as many cells as `head` (default two). A first cell starting with
# "=" marks a result line (bold), like `strong: true`. Cells that look like
# numbers ("62,590", "−9,807", "+5.3 %") are right-aligned. `url` links the
# first cell, `note` is a small line under it.
#
# `checks_file` is a JSON file a fetcher writes with its cross-checks against
# independent figures (schema in docs/architecture/03 §3.16b); the page renders
# it as a table so a gap to another published figure can be explained from the
# page itself. A missing file renders nothing (it appears with the first run).

RECON_DEFAULT_HEAD = ["Step", "Units"]
CHECK_STATUS = {
    # status -> (symbol, label, css class)
    "pass": ("✓", "within tolerance", "ok"),
    "warn": ("⚠", "outside tolerance — see note", "warn"),
    "fail": ("✗", "failed — month not written", "bad"),
    "info": ("ℹ", "information only", "info"),
    "missing": ("…", "reference figure missing", "miss"),
}
_NUMERIC = re.compile(r"^[\s+\-−±=≈~]*[\d.,]+(\s?%|\s?pp)?(\s*·\s*[\d.,]+(\s?%)?)*\s*[✓✗]?$")


def _recon_tables(fm: dict) -> list:
    rec = fm.get("reconciliation")
    if not rec:
        return []
    return rec if isinstance(rec, list) else [rec]


def _recon_row(row) -> dict:
    if isinstance(row, dict):
        return {"cells": list(row.get("cells") or []), "url": row.get("url"),
                "note": row.get("note"), "strong": bool(row.get("strong"))}
    return {"cells": list(row) if isinstance(row, (list, tuple)) else [row],
            "url": None, "note": None, "strong": False}


def validate_reconciliation(fm: dict, where: str) -> list[str]:
    """--check problems for `reconciliation:` / `checks_file:` (shape only)."""
    problems = []
    rec = fm.get("reconciliation")
    if rec is not None and not isinstance(rec, (list, dict)):
        return [f"{where}: reconciliation must be a table or a list of tables"]
    for i, table in enumerate(_recon_tables(fm)):
        tag = f"{where}: reconciliation[{i}]"
        if not isinstance(table, dict):
            problems.append(f"{tag} is not a mapping")
            continue
        if not table.get("title"):
            problems.append(f"{tag} has no title")
        head = table.get("head") or RECON_DEFAULT_HEAD
        rows = table.get("rows") or []
        if not rows:
            problems.append(f"{tag} has no rows")
        for j, raw in enumerate(rows):
            if not isinstance(raw, (list, tuple, dict)):
                problems.append(f"{tag} row {j + 1} is neither a list nor a mapping")
                continue
            cells = _recon_row(raw)["cells"]
            if len(cells) != len(head):
                problems.append(f"{tag} row {j + 1} has {len(cells)} cells, "
                                f"head has {len(head)}")
    cf = fm.get("checks_file")
    if cf and not str(cf).endswith(".json"):
        problems.append(f"{where}: checks_file must be a .json path")
    return problems


def _cell(value, first: bool, url=None, note=None) -> str:
    text = esc(value)
    if first and url:
        text = f'<a href="{esc(url)}">{text}</a>'
    if first and note:
        text += f'<div class="dim rnote">{esc(note)}</div>'
    numeric = not first and bool(_NUMERIC.match(str(value)))
    return f'<td class="num">{text}</td>' if numeric else f"<td>{text}</td>"


def build_reconciliation_table(table: dict) -> str:
    head = table.get("head") or RECON_DEFAULT_HEAD
    out = [f'<h3>{esc(table.get("title") or "Reconciliation")}</h3>']
    if table.get("lead"):
        out.append(f'<p class="fig-lead">{esc(table["lead"])}</p>')
    num_cls = ' class="num"'
    ths = "".join(f'<th{num_cls if k else ""}>{esc(h)}</th>'
                  for k, h in enumerate(head))
    trs = []
    for raw in table.get("rows") or []:
        row = _recon_row(raw)
        cells = row["cells"]
        strong = row["strong"] or str(cells[0] if cells else "").lstrip().startswith("=")
        tds = "".join(_cell(c, k == 0, row["url"], row["note"]) for k, c in enumerate(cells))
        cls = ' class="strong"' if strong else ""
        trs.append(f"<tr{cls}>{tds}</tr>")
    out.append(f'<div class="scroll"><table class="recon"><tr>{ths}</tr>'
               f'{"".join(trs)}</table></div>')
    if table.get("note"):
        out.append(f'<p class="fig-note">{esc(table["note"])}</p>')
    return "".join(out)


def _fmt_num(v) -> str:
    if v is None or v == "":
        return "—"
    if isinstance(v, bool):
        return esc(v)
    if isinstance(v, int):
        return f"{v:,}".replace("-", "−")
    if isinstance(v, float):
        return f"{v:,.1f}".replace("-", "−")
    return esc(v)


def load_checks(fm: dict) -> dict | None:
    rel = fm.get("checks_file")
    path = REPO / rel if rel else None
    if not path or not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return doc if isinstance(doc, dict) and doc.get("checks") else None


def build_checks_table(doc: dict) -> str:
    """market/<slug>_checks.json → one row per check, newest first as written."""
    rows = []
    for c in doc.get("checks") or []:
        sym, label, css = CHECK_STATUS.get(c.get("status"), ("·", c.get("status") or "", "info"))
        gap = c.get("gap")
        gap_txt = _fmt_num(gap)
        if c.get("gap_pct") is not None:
            g = float(c["gap_pct"])
            g_txt = f"{g:+.2f}" if 0 < abs(g) < 0.1 else f"{g:+.1f}"
            gap_txt += f' <span class="dim">({g_txt}%)</span>'.replace("-", "−")
        what = esc(c.get("check", ""))
        if c.get("url"):
            what = f'<a href="{esc(c["url"])}">{what}</a>'
        if c.get("source"):
            what += f'<div class="dim rnote">{esc(c["source"])}</div>'
        note = esc(c.get("note") or "")
        note_html = f'<div class="dim rnote">{note}</div>' if note else ""
        rows.append(
            f'<tr><td class="nowrap">{esc(c.get("period", ""))}</td><td>{what}</td>'
            f'<td class="num">{_fmt_num(c.get("ours"))}</td>'
            f'<td class="num">{_fmt_num(c.get("theirs"))}</td>'
            f'<td class="num">{gap_txt}</td>'
            f'<td>{esc(c.get("tolerance") or "")}</td>'
            f'<td class="chk chk--{css}" title="{esc(label)}">{sym} {esc(label)}'
            f'{note_html}</td></tr>')
    as_of = doc.get("as_of")
    lead = ("Every month is compared with independent published figures before it "
            "is written. Ours = the figure this page charts, built the same way "
            "as the comparison; theirs = the published figure."
            + (f" Checked through <code>{esc(as_of)}</code>." if as_of else ""))
    return (f'<h3>{esc(doc.get("title") or "Checks against other published figures")}</h3>'
            f'<p class="fig-lead">{lead}</p>'
            '<div class="scroll"><table class="recon checks"><tr><th>Period</th>'
            '<th>Compared with</th><th class="num">Ours</th><th class="num">Theirs</th>'
            '<th class="num">Gap</th><th>Tolerance</th><th>Result</th></tr>'
            f'{"".join(rows)}</table></div>')


def build_reconciliation(fm: dict) -> str:
    """'Why other figures differ': bridge tables from the front-matter plus the
    fetcher's check table. Empty when the page has neither."""
    parts = [build_reconciliation_table(t) for t in _recon_tables(fm) if isinstance(t, dict)]
    checks = load_checks(fm)
    if checks:
        parts.append(build_checks_table(checks))
    if not parts:
        return ""
    heading = esc(fm.get("reconciliation_heading") or "Why other figures differ")
    return f'<section class="recon-sec"><h2>{heading}</h2>{"".join(parts)}</section>'


# One shared explainer for every ACEA-fed country, injected by the generator
# so the ~18 ACEA pages don't repeat the same paragraph in the registry.
ACEA_GROUP_NOTE = (
    '<section><h2>About the ACEA figures</h2>'
    "<p>This country's monthly total comes from ACEA's Europe-wide "
    "<em>new-car-registrations</em> press release — one PDF covering the EU, "
    "EFTA and the UK, parsed into per-country rows. It is an <strong>industry-"
    "association aggregate</strong>, not a direct national-registry feed: it "
    "counts registrations reported through ACEA, is published with a lag "
    "(usually the third to fourth week of the following month), and carries only "
    "the fuel split ACEA itself reports. Where a national registry is the richer "
    "source of record (e.g. Norway's OFV), we still ingest the "
    "ACEA figure here for consistency across the cluster.</p></section>")


def build_group_note(fm: dict) -> str:
    return ACEA_GROUP_NOTE if fm.get("source_group") == "acea" else ""


# Facts that are true of every ACEA-fed country because they are properties of
# the press release itself, not of the country. Defaulted here rather than
# copy-pasted into 18 registry entries — an entry can still override any of
# them, and country-specific caveats are appended to (not replaced by) these.
ACEA_GROUP_DEFAULTS = {
    "scope_note": ("New passenger cars only. ACEA publishes a single figure per "
                   "country per month — there is no van, truck or bus variant, "
                   "and no private/company split."),
    "hev_split": True,
    "hev_note": ("ACEA's hybrid figure, which includes full and mild hybrids (its own "
                 "footnote). Plug-in hybrids are separate."),
    "fcev": "not broken out — folded into ACEA's OTHERS column.",
}

ACEA_GROUP_CAVEATS = [
    "An industry-association aggregate, not a national-registry feed — see the "
    "note above for what that means for completeness and timing.",
    "The six fuel columns are the ones ACEA itself prints (battery electric, "
    "plug-in hybrid, hybrid electric, others, petrol, diesel). OTHERS is a "
    "reported column, not a residual we compute, and it is where LPG, CNG and "
    "hydrogen end up.",
    "Each release also restates the same month a year earlier, so a prior-year "
    "figure can be corrected retroactively.",
]


def apply_group_defaults(fm: dict) -> dict:
    """Fill in the facts that follow from the source group, not the country."""
    if fm.get("source_group") != "acea":
        return fm
    fm = dict(fm)
    for key, value in ACEA_GROUP_DEFAULTS.items():
        fm.setdefault(key, value)
    fm["caveats"] = ACEA_GROUP_CAVEATS + list(fm.get("caveats") or [])
    return fm


URL_RE = re.compile(r"https?://[^\s|,]+")


def build_sources_section(fm: dict, last_row: dict | None) -> str:
    """Everything a reader needs to go and check the numbers themselves.

    Three tiers, in decreasing directness:
      1. the exact document the newest stored row came from, lifted straight
         out of that row's `notes` (so it is never stale),
      2. curated deep links from `source_links` — the publication page, the
         dataset, the PDF, whatever a human can actually open,
      3. the headline `source_url`.

    Machine-only endpoints (APIs, login-walled portals, relays) deliberately
    stay out of here — they live in the developer doc linked at the foot of
    the page, because they are not something a reader can click and verify.
    """
    src_url = fm.get("source_url", "")
    if src_url:
        lead = "<p>Go and check the numbers yourself:</p>"
        primary = (f'<a class="source-btn" href="{esc(src_url)}">'
                   f'{esc(fm.get("source_name", "source"))} ↗</a>')
    else:
        # No link means no independent check is possible. That is worth
        # saying out loud rather than rendering a button that does nothing.
        lead = ('<p><strong>We cannot point you at a document for this '
                'country.</strong> The figures are attributed to the source '
                'below, but the exact published page has not been confirmed, '
                'so this is the one country whose numbers you cannot verify '
                'from here.</p>')
        primary = (f'<span class="source-btn source-btn--dead">'
                   f'{esc(fm.get("source_name", "—"))}</span>')

    extra = []
    for link in (fm.get("source_links") or []):
        if not isinstance(link, dict) or not link.get("url"):
            continue
        note = f' <span class="dim">— {esc(link["note"])}</span>' if link.get("note") else ""
        extra.append(
            f'<li><a href="{esc(link["url"])}">{esc(link.get("label", link["url"]))}</a>'
            f'{note}</li>')

    # The per-row `notes` column carries the exact upstream document for many
    # countries (the ACEA press release, the DGT zip, the CPCA article …).
    # Surfacing it makes "where did June's number come from" a one-click answer.
    live = ""
    if last_row:
        found = URL_RE.search(last_row.get("notes") or "")
        if found:
            url = found.group(0)
            live = (
                f'<p class="live-src">Newest stored month '
                f'(<code>{esc(last_row.get("period", ""))}</code>) was read from '
                f'<a href="{esc(url)}">this exact document ↗</a>.</p>')

    extra_html = f'<ul class="srclist">{"".join(extra)}</ul>' if extra else ""
    unauth = ('<p class="dim">Access to the machine endpoint behind this page '
              'needs credentials — the developer doc at the foot of the page '
              'has the details.</p>' if fm.get("auth") and fm["auth"] != "none"
             else "")

    return (
        '<h2>Raw source</h2>'
        f'{lead}'
        f'<p>{primary}</p>{extra_html}{live}{unauth}')


# --------------------------------------------------------------------------
# Optional data-derived sections: market breakdown + powertrain classification
# --------------------------------------------------------------------------
#
# Two generic, opt-in blocks for countries whose fuel split is DERIVED rather
# than reported (first user: Argentina, doc 39). Both are driven by files the
# country's fetcher writes; a front-matter key switches each section on:
#
#   market_breakdown: market/<slug>_top.json   (Argentina: classification/…)
#   market_breakdown_extra: [{path, id, heading, note,
#                             class_names, class_labels}]
#                                               optional further sections (a second
#                                               slice with its own top file, e.g. Used);
#                                               class_names/_labels override the two
#                                               keys below for that section only
#   market_class_names:  {HEV: Hybrid}          optional short-name override
#   market_class_labels: {HEV: "…"}             optional long-label override
#   market_heading: "…"                         optional: replaces "Who sells the
#                                               electrified cars" (a top file with
#                                               only the ALL class — every powertrain,
#                                               for a source without a brand × fuel
#                                               table — is not about electrified cars).
#                                               Any heading loses its word "electrified"
#                                               once the file ranks PETROL / DIESEL
#       written by the fetcher via scripts/market_top.py — Spain, Malaysia, …
#       {"variant", "as_of", "window": {"from","to","months"},
#        "total_registrations", "unit",
#        "classes": {"BEV": {"units","share_of_market",
#                            "brands": [{"brand","units","share_of_class"}],
#                            "models": [{"brand","model","units","share_of_class"}]},
#                    "PHEV": {...}, ..., "PETROL": {...}, "DIESEL": {...}}}
#       rendered as leaderboard grids (rank × one column per class, Share /
#       Units toggle, header = the column's base, last row = unranked rest)
#   market_designation_note: "…"                optional: replaces the sentence
#                                               saying designations are raw source strings
#   market_powertrain_note: "…"                 optional: replaces the "powertrain as
#                                               recorded / classified" sentence
#   market_window_note: "…"                     optional: replaces the "fewer than
#                                               twelve months" note (a source whose
#                                               headline is year-to-date by design)
#   market_total_word: "…"                      optional: the word before
#                                               "registrations in total" (default
#                                               "new", "used-import" for Used) —
#                                               Georgia's register counts new and
#                                               imported used together
#   market_unit: sales | imports                optional: what the units are
#                                               (default "registrations") —
#                                               Ecuador's invoices are sales,
#                                               Paraguay's customs declarations
#                                               imports (#283)
#
#   classification:
#     rules:   classification/<slug>_rules.csv    (order,id,class,brand,pattern,
#                                                   kind,reason,evidence,
#                                                   example_brand,example_model)
#     mapping: classification/<slug>_models.csv   (brand,model,scope,class,rule,
#                                                   units_total,units_last_12m,
#                                                   first_seen,last_seen)
#     intro:   [paragraph, …]                     plain-language method
#     scopes:  [Whole, …]                         optional: only mapping rows
#                                                 of these scopes are shown and
#                                                 counted (data-only scopes such
#                                                 as Argentina's Pickups stay in
#                                                 the downloadable CSV only)
#     default: {id, class, text, leftover}        optional: the "no rule matched"
#                                                 row (default: default-ice / ICE);
#                                                 a classifier that only splits one
#                                                 class (Ecuador: hybrids → PHEV /
#                                                 EREV / HEV) names its own default.
#                                                 The designations listed and counted
#                                                 as "decided" are those whose class
#                                                 differs from the default's.
#     labels:  {seen, decided, heading, token,    optional stat / column wording
#               specific, recent}
#   A mapping may also be per year (brand,model,scope,year,class,rule,units —
#   Ecuador): rows are summed per (brand, model, scope); "recent" is then the
#   newest year in the file and first/last seen are years.
#
# Neither file is hand-edited except the rules CSV (the classifier's source of
# truth). Missing files degrade to a short "not generated yet" note, never an
# error, so a page can declare the keys before the first fetch runs.

CLASS_ORDER = ["BEV", "PHEV", "EREV", "HEV", "MHEV", "ICE"]
CLASS_LABEL = {
    "BEV": "Battery-electric", "PHEV": "Plug-in hybrid",
    "EREV": "Range-extended EV (a plug-in; counted with PHEV in the curves)",
    "HEV": "Hybrid without a plug (counted as ICE in the curves)",
    "MHEV": "Mild hybrid (counted as ICE)", "ICE": "Combustion only",
    "PETROL": "Petrol", "DIESEL": "Diesel", "OTHERS": "Other or unclassified",
    "ALL": "Every powertrain (the source has no brand × fuel table)",
}
GH_RAW = "https://raw.githubusercontent.com/LeRaffl/LeRaffl-Gallery/master"


def _read_csv(rel: str | None) -> list[dict] | None:
    if not rel:
        return None
    path = REPO / rel
    if not path.is_file():
        return None
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def cls_badge(cls: str) -> str:
    c = (cls or "").upper()
    return f'<span class="cls cls--{esc(c.lower())}">{esc(c)}</span>'


def _num(v) -> str:
    try:
        return f"{int(float(v)):,}"
    except (TypeError, ValueError):
        return "—"


def _share(v) -> str:
    try:
        return f"{100 * float(v):.1f}%"
    except (TypeError, ValueError):
        return "—"


MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]


def _month_label(period: str) -> str:
    try:
        y, m = period.split("-")
        return f"{MONTH_NAMES[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return period


def _vals(share, units) -> str:
    """Both values of a grid cell; the section's Share / Units toggle shows one."""
    return f'<span class="v-s">{_share(share)}</span><span class="v-u">{_num(units)}</span>'


def _grid(classes: dict, order: list, key: str, names: dict, caption: str,
          unit: str = "registrations") -> str:
    """Leaderboard grid: rank rows × one column per class. Every value is there
    twice — share of the class (`.v-s`) and units (`.v-u`) — and the section's
    Share / Units toggle shows one. The header carries each column's base (its
    share of the market, or its units) and the last row the unranked rest, so
    a column visibly adds up to its header."""
    lists = {c: classes[c].get(key) or [] for c in order}
    rows = max(len(v) for v in lists.values())
    head = "".join(
        f'<th class="nm"><span class="cls cls--{c.lower()}">{esc(names[c])}</span></th>'
        f'<th class="num">{_vals(classes[c].get("share_of_market"), classes[c].get("units"))}</th>'
        for c in order)
    body = []
    for i in range(rows):
        cells = []
        for c in order:
            r = lists[c][i] if i < len(lists[c]) else None
            if not r:
                cells.append('<td class="nm"></td><td></td>')
                continue
            brand, model = _display_name(r["brand"]), _display_name(r.get("model", ""))
            # A model cell is always two lines — model, then its brand small —
            # so every row has the same height; overlong names end in "…"
            # and the title attribute carries the full name.
            tag = '<span class="cls cls--erev tag">EREV</span>' if r.get("erev") else ""
            name = (f'<span class="ln">{esc(model)}</span>'
                    f'<span class="ln br"><span class="bn">{esc(brand)}</span>{tag}</span>'
                    if key == "models" else f'<span class="ln">{esc(brand)}</span>')
            full = f"{brand} {model}" if key == "models" else brand
            cells.append(f'<td class="nm" title="{esc(full)}">{name}</td>'
                         f'<td class="num">{_vals(r.get("share_of_class"), r.get("units"))}</td>')
        body.append(f'<tr><td class="num">{i + 1}</td>{"".join(cells)}</tr>')
    rest = []
    for c in order:
        units = classes[c].get("units") or 0
        left = units - sum(r.get("units") or 0 for r in lists[c])
        rest.append(f'<td class="nm">rest</td><td class="num">{_vals(left / units, left)}</td>'
                    if left > 0 and units else '<td class="nm"></td><td></td>')
    caption = (f'{esc(caption)} — <span class="v-s">% of each powertrain; header: the '
               f'powertrain\'s % of all {esc(unit)}</span><span class="v-u">{esc(unit)}; '
               'header: the powertrain\'s total</span>')
    # Fixed layout, same column widths in every grid of the section: each
    # powertrain gets an equal share, so the brand and model grids line up.
    few = " grid--few" if len(order) <= 2 else ""
    cols = '<col class="c-rank">' + '<col><col class="c-val">' * len(order)
    return (f'<p class="grid-cap">{caption}</p>'
            f'<div class="scroll" style="--n:{len(order)}"><table class="grid grid--{key}{few}">'
            f'<colgroup>{cols}</colgroup>'
            f'<tr><th class="num">#</th>{head}</tr>{"".join(body)}'
            f'<tr class="rest"><td></td>{"".join(rest)}</tr></table></div>')


# Column order of the grids: electrified first, then combustion.
MARKET_ORDER = ("BEV", "PHEV", "EREV", "HEV", "MHEV", "PETROL", "DIESEL", "ICE", "OTHERS", "ALL")


def _market_view(classes: dict, names: dict, labels: dict,
                 unit: str = "registrations") -> str:
    """One view (the headline window or one month): a brand grid and, when the
    source has models, a designation grid, one column per ranked class."""
    # PHEV and EREV ranked together (market_top's incl_erev) replace the two
    # columns: range extenders are plug-ins, the curves count them so too, and
    # an EREV model carries a small tag instead of a column of its own.
    merged = bool((classes.get("PHEV") or {}).get("incl_erev"))
    if merged:
        classes = {**{c: v for c, v in classes.items() if c != "EREV"},
                   "PHEV": classes["PHEV"]["incl_erev"]}
    order = [c for c in MARKET_ORDER if classes.get(c)]
    if not order:
        return ""
    # Spell out the classes whose meaning a reader could get wrong (hybrids
    # are counted as ICE in the curves, EREV with PHEV), and every class a
    # country relabels (Finland's petrol includes its full hybrids).
    notes = [f'{esc(names[c])} = {esc(labels[c][0].lower() + labels[c][1:])}'
             for c in order if c in ("EREV", "HEV", "MHEV", "ALL")
             or labels[c] != CLASS_LABEL.get(c)]
    out = _grid(classes, order, "brands", names, "Top brands", unit)
    if any(classes[c].get("models") for c in order):
        out += _grid(classes, order, "models", names, "Top designations", unit)
    if merged:
        notes.insert(0, f'{esc(names["PHEV"])} = plug-in hybrids including range extenders '
                        f'({cls_badge("EREV")} on the model)')
    if notes:
        out += f'<p class="dim">{" · ".join(notes)}.</p>'
    return out


MARKET_TOGGLE = ('<span class="mkt-toggle" role="group" aria-label="Values" hidden>'
                 '<button type="button" value="s" aria-pressed="true">Share</button>'
                 '<button type="button" value="u" aria-pressed="false">Units</button></span>')


def _market_js(sec: str, sel: str | None) -> str:
    """Month picker (when there is one) + the Share / Units toggle."""
    return ("<script>\n(function(){\n"
            f"  var root=document.getElementById('{sec}'), sel={'document.getElementById(%r)' % sel if sel else 'null'};\n"
            "  var views=root.querySelectorAll('.mkt-view'), tg=root.querySelector('.mkt-toggle');\n"
            "  function show(){ views.forEach(function(v){ "
            "v.hidden=!!sel&&v.getAttribute('data-view')!==sel.value; }); }\n"
            "  tg.hidden=false;\n"
            "  tg.addEventListener('click',function(e){ var b=e.target.closest('button'); if(!b) return;\n"
            "    root.classList.toggle('units', b.value==='u');\n"
            "    tg.querySelectorAll('button').forEach(function(x){ "
            "x.setAttribute('aria-pressed', x===b?'true':'false'); }); });\n"
            "  if(sel) sel.addEventListener('change',show); show();\n"
            "})();\n</script>")


def build_market_breakdown(fm: dict) -> str:
    """The "Who sells the electrified cars" section for `market_breakdown`,
    followed by one more section per `market_breakdown_extra` entry
    ({path, id, heading, note}) — e.g. the Netherlands' imported used cars,
    a second slice of the same source with its own top file."""
    if not fm.get("market_breakdown"):
        return ""
    out = _market_section(fm, fm["market_breakdown"], "market",
                          fm.get("market_heading") or "Who sells the electrified cars", "")
    for extra in fm.get("market_breakdown_extra") or []:
        out += _market_section(fm, extra["path"], extra["id"],
                               extra.get("heading", "Who sells the electrified cars"),
                               extra.get("note", ""),
                               extra.get("class_names"), extra.get("class_labels"))
    return out


def _market_section(fm: dict, rel: str, sec: str, heading: str, note: str,
                    class_names: dict | None = None,
                    class_labels: dict | None = None) -> str:
    path = REPO / rel
    if not path.is_file():
        return (f'<section id="{esc(sec)}"><h2>{esc(heading)}</h2>'
                '<p class="dim">Not generated yet — appears after the next fetch.</p></section>')
    top = json.loads(path.read_text(encoding="utf-8"))
    unit = fm.get("market_unit") or "registrations"
    win = top.get("window") or {}
    classes = top.get("classes") or {}
    # A file that ranks petrol / diesel is no longer about the electrified cars
    # alone: "Who sells the new electrified cars" → "Who sells the new cars".
    # (ICE, ranked by a source with no petrol / diesel split — Vietnam — counts.)
    if any(c in m.get("classes", {}) for m in [top] + (top.get("months") or [])
           for c in ("PETROL", "DIESEL", "ICE")):
        heading = heading.replace("electrified ", "")
    total = top.get("total_registrations")
    n_months = win.get("months", 12)
    months = top.get("months") or []
    brand_only = not any((v.get("models") for v in classes.values()))
    span = (f'last {esc(n_months)} months' if n_months != 1 else 'one month')
    gaps = ''
    if win.get("missing"):
        gaps = (' (no data for ' + ", ".join(esc(_month_label(m)) for m in win["missing"])
                + ')')
    lead = (f'<p class="fig-lead">{esc(top.get("variant", "Whole"))} · {span} '
            f'({esc(win.get("from", ""))} → {esc(win.get("to", ""))}){gaps} · '
            f'{_num(total)} '
            + esc(fm.get("market_total_word")
                  or ("used-import" if top.get("variant") == "Used" else "new"))
            + f' {esc(unit)} in total. '
            f'Units are {esc(unit)}; '
            + esc(fm.get("market_designation_note")
                  or ('the source publishes brands only, no models.' if brand_only else
                      'a "designation" is the model string exactly as the source '
                      'records it (where that includes the trim, trims are separate '
                      'designations).'))
            + ' '
            + esc(fm.get("market_powertrain_note")
                  or ('Powertrain as classified below.' if fm.get("classification")
                      else "Powertrain as recorded by the source's own fuel field."))
            + '</p>')
    if note:
        lead += f'<p class="dim">{esc(note)}</p>'
    if fm.get("market_window_note"):
        lead += f'<p class="dim">{esc(fm["market_window_note"])}</p>'
    elif n_months < 12:
        lead += ('<p class="dim">The source does not reach back a full twelve months '
                 'yet, so the headline view sums the months that exist; it grows to '
                 'a trailing twelve months as new months arrive.</p>')
    # Optional per-country relabelling (front-matter `market_class_names` /
    # `market_class_labels`), for a source whose class is broader than the
    # gallery's name for its column — e.g. Ukraine's register has ONE combined
    # hybrid value (plug-in + full + mild) that lives in the HEV column, so its
    # page must say "Hybrid", not "Full hybrid". A `market_breakdown_extra`
    # entry can override them for its own section only (Lithuania: Whole has
    # a real PHEV/HEV split, Used one combined hybrid class).
    names = ({c: c for c in CLASS_LABEL} | (fm.get("market_class_names") or {})
             | (class_names or {}))
    labels = CLASS_LABEL | (fm.get("market_class_labels") or {}) | (class_labels or {})
    if mc.hev_full(fm) and labels["HEV"] == CLASS_LABEL["HEV"]:
        labels["HEV"] = "Full hybrid (no plug; counted as ICE in the curves)"
    head = (f'Last {n_months} months' if n_months != 1 else 'Latest month')
    views = [f'<div class="mkt-view" data-view="ttm">'
             + _market_view(classes, names, labels, unit) + '</div>']
    if not months:
        return (f'<section id="{esc(sec)}"><h2>{esc(heading)}</h2>'
                + lead + f'<p class="mkt-pick">{MARKET_TOGGLE}</p>'
                + "".join(views) + _market_js(sec, None) + '</section>')
    # Single months (newest first) behind a picker; the no-JS page shows the
    # headline view only (every month is `hidden` until the script runs).
    opts = [f'<option value="ttm">{esc(head)} ({esc(win.get("from", ""))} → '
            f'{esc(win.get("to", ""))})</option>']
    for m in months:
        per = m.get("period", "")
        opts.append(f'<option value="{esc(per)}">{esc(_month_label(per))}</option>')
        views.append(f'<div class="mkt-view" data-view="{esc(per)}" hidden>'
                     f'<p class="dim">{esc(_month_label(per))} · '
                     f'{_num(m.get("total_registrations"))} new {esc(unit)}. '
                     'Single-month lists are shorter: top 10 brands and top 10 '
                     'designations per powertrain.</p>'
                     + _market_view(m.get("classes") or {}, names, labels, unit) + '</div>')
    pick = f"mkt-pick-{sec}"
    picker = (f'<p class="mkt-pick"><label for="{esc(pick)}">Show: </label>'
              f'<select id="{esc(pick)}">{"".join(opts)}</select>{MARKET_TOGGLE}</p>')
    return (f'<section id="{esc(sec)}"><h2>{esc(heading)}</h2>'
            + lead + picker + "".join(views) + _market_js(sec, pick) + '</section>')


FILTER_JS = """<script>
document.querySelectorAll('input[data-filter]').forEach(function(inp){
  var tbl=document.getElementById(inp.getAttribute('data-filter'));
  var out=document.getElementById(inp.getAttribute('data-count'));
  function run(){
    var q=inp.value.trim().toUpperCase(), n=0;
    tbl.querySelectorAll('tr[data-row]').forEach(function(tr){
      var hit=!q||tr.textContent.toUpperCase().indexOf(q)>=0;
      tr.style.display=hit?'':'none'; if(hit)n++;
    });
    if(out)out.textContent=n;
  }
  inp.addEventListener('input',run); run();
});
</script>"""


def _sum_yearly_mapping(rows: list[dict]) -> list[dict]:
    """A per-year mapping (…,year,class,rule,units) → one row per designation
    in the Argentina shape; 'units_last_12m' is the newest year in the file."""
    newest = max(r["year"] for r in rows)
    out: dict = {}
    for r in rows:
        k = (r["brand"], r["model"], r.get("scope", ""))
        o = out.setdefault(k, {"brand": k[0], "model": k[1], "scope": k[2],
                               "class": r["class"], "rule": r["rule"], "units_total": 0,
                               "units_last_12m": 0, "first_seen": r["year"],
                               "last_seen": r["year"]})
        n = int(float(r.get("units") or 0))
        o["units_total"] += n
        if r["year"] == newest:
            o["units_last_12m"] += n
        o["first_seen"] = min(o["first_seen"], r["year"])
        o["last_seen"] = max(o["last_seen"], r["year"])
    return list(out.values())


def build_classification(fm: dict) -> str:
    spec = fm.get("classification")
    if not isinstance(spec, dict):
        return ""
    rules = _read_csv(spec.get("rules")) or []
    mapping = _read_csv(spec.get("mapping"))
    scopes = spec.get("scopes")
    if mapping is not None and scopes:
        mapping = [r for r in mapping if r.get("scope") in scopes]
    if mapping and "year" in mapping[0] and "units_total" not in mapping[0]:
        mapping = _sum_yearly_mapping(mapping)
    dflt = {"id": "default-ice", "class": "ICE",
            "text": "No rule matched: the designation carries no electrification marker and no "
                    "model-specific rule applies, so it is counted as a combustion car.",
            "leftover": None}
    dflt.update(spec.get("default") or {})
    labels = {"seen": "designations seen", "decided": "classified electrified",
              "token": "of electrified registrations say so in the designation (EV, PHEV, HEV …)",
              "specific": "decided by a brand- or model-specific rule",
              "recent": "Last 12 m"}
    labels.update(spec.get("labels") or {})
    intro = spec.get("intro") or []
    if isinstance(intro, str):
        intro = [intro]
    parts = ['<section id="classification"><h2>How each registration gets its powertrain</h2>']
    parts += [f"<p>{esc(p)}</p>" for p in intro]

    decided = {}
    if mapping:
        for r in mapping:
            decided.setdefault(r.get("rule", ""), [0, 0])
            decided[r["rule"]][0] += 1
            decided[r["rule"]][1] += int(float(r.get("units_total") or 0))
        electrified = [r for r in mapping if r.get("class") != dflt["class"]]
        kind_of = {r["id"]: r.get("kind", "") for r in rules}
        el_units = sum(int(float(r.get("units_total") or 0)) for r in electrified)
        by_token = sum(int(float(r.get("units_total") or 0)) for r in electrified
                       if kind_of.get(r.get("rule")) == "token")
        parts.append(
            '<div class="stats">'
            f'<div class="stat"><div class="n">{len(mapping):,}</div><div class="l">{esc(labels["seen"])}</div></div>'
            f'<div class="stat"><div class="n">{len(electrified):,}</div><div class="l">{esc(labels["decided"])}</div></div>'
            f'<div class="stat"><div class="n">{len(rules)}</div><div class="l">rules</div></div>'
            f'<div class="stat"><div class="n">{_share(by_token / el_units if el_units else None)}</div>'
            '<div class="l">' + esc(labels["token"]) + '</div></div>'
            f'<div class="stat"><div class="n">{_share((el_units - by_token) / el_units if el_units else None)}</div>'
            '<div class="l">' + esc(labels["specific"]) + '</div></div>'
            '</div>')

    # 1. The rule table, in evaluation order.
    if rules:
        rows = []
        for r in rules:
            n_des, n_units = decided.get(r["id"], [0, 0])
            brand = (f'<code>{esc(r["brand"])}</code>' if r.get("brand")
                     else '<span class="dim">any brand</span>')
            ex = (f'{esc(r["example_brand"])} · <code>{esc(r["example_model"])}</code>'
                  if r.get("example_model") else '<span class="dim">none registered yet (anticipatory)</span>')
            rows.append(
                f'<tr id="rule-{esc(r["id"])}"><td class="num">{esc(r["order"])}</td>'
                f'<td>{cls_badge(r["class"])}<div class="rid"><code>{esc(r["id"])}</code></div>'
                f'<div class="dim">{esc(r.get("kind", ""))}</div></td>'
                f'<td>{brand}<div class="pat"><code>{esc(r["pattern"])}</code></div></td>'
                f'<td>{esc(r["reason"])}<div class="dim ev">Evidence: {esc(r.get("evidence", ""))}</div>'
                f'<div class="ev">Example: {ex}</div></td>'
                f'<td class="num">{n_units:,}<div class="dim">{n_des} desig.</div></td></tr>')
        default = decided.get(dflt["id"], [0, 0])
        rows.append(
            f'<tr id="rule-{esc(dflt["id"])}"><td class="num">—</td><td>{cls_badge(dflt["class"])}'
            f'<div class="rid"><code>{esc(dflt["id"])}</code></div></td>'
            '<td><span class="dim">anything left</span></td>'
            f'<td>{esc(dflt["text"])}</td>'
            f'<td class="num">{default[1]:,}<div class="dim">{default[0]} desig.</div></td></tr>')
        parts.append(
            '<h3>The rules, in the order they are applied</h3>'
            '<p class="fig-lead">Each designation is tested against the rules from top to '
            'bottom; the <strong>first</strong> rule whose brand and pattern both match '
            'decides the class. Patterns are regular expressions on the upper-cased, '
            'accent-free designation. The last column counts the registrations (since the '
            'start of the series) each rule decides.</p>'
            '<div class="scroll"><table class="rules"><tr><th>#</th><th>Class · rule</th>'
            '<th>Applies to · pattern</th><th>Why</th><th class="num">Decides</th></tr>'
            + "".join(rows) + '</table></div>')

    # 2. Every electrified designation, searchable.
    if mapping is None:
        parts.append('<p class="dim">The model mapping has not been generated yet — it '
                     'appears after the next fetch.</p>')
    else:
        el = sorted((r for r in mapping if r.get("class") != dflt["class"]),
                    key=lambda r: (CLASS_ORDER.index(r["class"]) if r["class"] in CLASS_ORDER else 9,
                                   -int(float(r.get("units_total") or 0))))
        trs = "".join(
            f'<tr data-row><td>{cls_badge(r["class"])}</td><td>{esc(r["brand"])}</td>'
            f'<td><code>{esc(r["model"])}</code></td><td>{esc(r.get("scope", ""))}</td>'
            f'<td><a href="#rule-{esc(r["rule"])}"><code>{esc(r["rule"])}</code></a></td>'
            f'<td class="num">{_num(r.get("units_total"))}</td>'
            f'<td class="num">{_num(r.get("units_last_12m"))}</td>'
            f'<td class="nowrap">{esc(r.get("first_seen", ""))} → {esc(r.get("last_seen", ""))}</td></tr>'
            for r in el)
        parts.append(
            f'<h3>Every designation {esc(labels.get("heading", labels["decided"].replace("classified ", "classified as ")))} ({len(el):,})</h3>'
            '<p class="fig-lead">The complete mapping, generated on every fetch. Click a '
            'rule to see why. Type to filter (brand, designation, class or rule).</p>'
            '<p><input type="search" class="filter" placeholder="Filter, e.g. BYD, PHEV, SHARK …" '
            'data-filter="map-el" data-count="map-el-n" aria-label="Filter the mapping"> '
            '<span class="dim"><span id="map-el-n"></span> shown</span></p>'
            '<div class="scroll tall"><table class="mapping" id="map-el"><tr><th>Class</th>'
            '<th>Brand</th><th>Designation</th><th>Scope</th><th>Rule</th><th class="num">Units</th>'
            '<th class="num">' + esc(labels["recent"]) + '</th><th>Registered</th></tr>' + trs + '</table></div>')

        # 3. The ICE side of brands that also sell electrified cars.
        el_brands = {r["brand"] for r in el}
        ice = sorted((r for r in mapping if r.get("class") == dflt["class"]
                      and r["brand"] in el_brands and int(float(r.get("units_last_12m") or 0)) > 0),
                     key=lambda r: -int(float(r.get("units_last_12m") or 0)))[:40]
        if ice and dflt["class"] != "ICE":
            trs = "".join(
                f'<tr><td>{esc(r["brand"])}</td><td><code>{esc(r["model"])}</code></td>'
                f'<td>{esc(r.get("scope", ""))}</td><td class="num">{_num(r.get("units_last_12m"))}</td>'
                f'<td class="nowrap">{esc(r.get("first_seen", ""))}</td></tr>' for r in ice)
            parts.append(
                f'<details><summary>What was left as {esc(CLASS_LABEL.get(dflt["class"], dflt["class"]).split(" (")[0].lower())}: '
                f'the 40 largest such designations of the same brands ({esc(labels["recent"].lower())})</summary>'
                f'<p class="fig-lead">{esc(dflt.get("leftover") or "")}</p>'
                '<div class="scroll"><table class="mapping"><tr><th>Brand</th><th>Designation</th>'
                f'<th>Scope</th><th>Units ({esc(labels["recent"].lower())})</th><th>First seen</th></tr>' + trs
                + '</table></div></details>')
        elif ice:
            trs = "".join(
                f'<tr><td>{esc(r["brand"])}</td><td><code>{esc(r["model"])}</code></td>'
                f'<td>{esc(r.get("scope", ""))}</td><td class="num">{_num(r.get("units_last_12m"))}</td>'
                f'<td class="nowrap">{esc(r.get("first_seen", ""))}</td></tr>' for r in ice)
            parts.append(
                '<details><summary>What was left as combustion: the 40 largest ICE designations '
                'of brands that also sell electrified cars (last 12 months)</summary>'
                '<p class="fig-lead">This is where an electrified car hiding behind a '
                'designation without any marker would show up. Every one of these was '
                'checked when the rules were written; the fetcher re-lists them on '
                'every run.</p>'
                '<div class="scroll"><table class="mapping"><tr><th>Brand</th><th>Designation</th>'
                '<th>Scope</th><th>Units 12 m</th><th>First seen</th></tr>' + trs
                + '</table></div></details>')

    links = []
    for key, label in (("rules", "Rule table (CSV — the classifier's source of truth)"),
                       ("mapping", "Full mapping of every designation incl. combustion (CSV)")):
        if spec.get(key):
            links.append(f'<li><a href="{GH_RAW}/{esc(spec[key])}">{esc(label)}</a> · '
                         f'<a href="{GH_BLOB}/{esc(spec[key])}">view on GitHub</a></li>')
    if links:
        parts.append('<h3>Download &amp; report</h3><ul class="srclist">' + "".join(links)
                     + '<li>Spotted a misclassified model? '
                       '<a href="https://github.com/LeRaffl/LeRaffl-Gallery/issues/new">Open an issue</a> '
                       'with the designation and a spec-sheet link.</li></ul>')
    parts.append("</section>")
    parts.append(FILTER_JS)
    return "".join(parts)


# The poster is this country's own row of the combustion-shift, not the
# cross-country chart. Last 12 monthly months against the 12 before, from
# the committed Whole CSV. An empty cell is unknown, so the poster is
# omitted rather than drawn as zero.
_SHIFT_ROWS = (
    ("bev", "Battery electric", "b1", "dB"),
    ("phev", "Plug-in hybrid", "p1", "dP"),
    ("hev", "Full hybrid", "h1", "dH"),
    ("ice", "Combustion", "i1", "dI"),
)


def _num_cell(raw) -> float | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _col_sum(rows: list[dict], name: str) -> float | None:
    total = 0.0
    for row in rows:
        value = _num_cell(row.get(name))
        if value is None:
            return None
        total += value
    return total


def _optional_sum(rows: list[dict], name: str) -> float | None:
    """0 when the column is absent or unused. None when it is partly empty."""
    if not rows or name not in rows[0]:
        return 0.0
    if all(_num_cell(row.get(name)) is None for row in rows):
        return 0.0
    return _col_sum(rows, name)


def _window_shares(rows: list[dict]) -> dict | None:
    total = _col_sum(rows, "TOTAL")
    bev = _col_sum(rows, "BEV")
    phev = _col_sum(rows, "PHEV")
    hev = _col_sum(rows, "HEV")
    erev = _optional_sum(rows, "EREV")
    if total is None or bev is None or phev is None or hev is None or erev is None or not total:
        return None
    plug = phev + erev
    return {
        "BEV": 100 * bev / total,
        "PHEV": 100 * plug / total,
        "HEV": 100 * hev / total,
        "ICE": 100 * (total - bev - plug - hev) / total,
    }


def _pp(value: float) -> str:
    absolute = abs(value)
    nearest = round(absolute)
    if abs(absolute - nearest) < 0.05:
        return f"{nearest:.0f}"
    return f"{absolute:.1f}"


def _signed(value: float) -> str:
    if abs(value) < 0.05:
        return "0"
    return ("+" if value > 0 else "−") + _pp(value)


def _month_index(period: str) -> int:
    year, month = period.split("-")[:2]
    return int(year) * 12 + int(month)


def _whole_monthly(fm: dict) -> list[dict]:
    path = REPO / (fm.get("data_file") or "")
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("time_interval") != "monthly":
                continue
            if row.get("variant") not in ("", "Whole"):
                continue
            if row.get("period"):
                rows.append(row)
    return rows


def combustion_shift(fm: dict) -> dict | None:
    """12-month shift for Whole, or None when the CSV cannot support it."""
    rows = _whole_monthly(fm)
    if len(rows) < 24:
        return None
    tail = rows[-24:]
    indexes = [_month_index(row["period"]) for row in tail]
    if any(indexes[i + 1] - indexes[i] != 1 for i in range(23)):
        return None
    before = _window_shares(tail[:12])
    after = _window_shares(tail[12:])
    if not before or not after:
        return None
    return {
        "end": tail[-1]["period"],
        "hev_full": mc.hev_full(fm),
        "b1": after["BEV"], "p1": after["PHEV"], "h1": after["HEV"], "i1": after["ICE"],
        "dB": after["BEV"] - before["BEV"],
        "dP": after["PHEV"] - before["PHEV"],
        "dH": after["HEV"] - before["HEV"],
        "dI": after["ICE"] - before["ICE"],
    }


# Bottom to top. The picture is this country's mix over time, not a
# template of four bars. A month with an empty fuel cell is left out.
_MIX = (
    ("ICE", "#cfcabe"),
    ("HEV", "#e0c36a"),
    ("PHEV", "#6f9ed4"),
    ("BEV", "#3d9a68"),
)


def mix_series(fm: dict) -> list[dict] | None:
    """Trailing-twelve-month shares at every month that has a full window."""
    rows = _whole_monthly(fm)
    if len(rows) < 24:
        return None
    indexes = [_month_index(row["period"]) for row in rows]
    points = []
    for i in range(11, len(rows)):
        window = rows[i - 11:i + 1]
        widx = indexes[i - 11:i + 1]
        if any(widx[j + 1] - widx[j] != 1 for j in range(11)):
            continue
        shares = _window_shares(window)
        if not shares:
            continue
        points.append({"period": rows[i]["period"], **shares})
    if len(points) < 13:
        return None
    return points


def latest_proof(fm: dict) -> tuple[str, str, str] | None:
    """Newest month, the URL that proves it, and whether that URL is the document."""
    rows = _whole_monthly(fm)
    if not rows:
        return None
    period = rows[-1]["period"]
    found = URL_RE.search(rows[-1].get("notes") or "")
    if found:
        return period, found.group(0), "document"
    url = fm.get("source_url") or ""
    if not url:
        return None
    return period, url, "source"


def build_mix_svg(points: list[dict]) -> str:
    width, height = 720, 236
    left, right, top, bottom = 32, 8, 10, 26
    plot_w = width - left - right
    plot_h = height - top - bottom
    start = _month_index(points[0]["period"])
    end = _month_index(points[-1]["period"])
    span_m = max(1, end - start)

    def x_of(period: str) -> float:
        return left + plot_w * (_month_index(period) - start) / span_m

    def y_of(share: float) -> float:
        return top + plot_h * (1 - share / 100)

    paths = []
    for name, color in _MIX:
        below_names = [key for key, _ in _MIX]
        upper, lower = [], []
        for i, point in enumerate(points):
            below = sum(point[key] for key in below_names[:below_names.index(name)])
            upper.append((x_of(point["period"]), y_of(below + point[name])))
            lower.append((x_of(point["period"]), y_of(below)))
        commands = [f"M{upper[0][0]:.1f},{upper[0][1]:.1f}"]
        commands += [f"L{x:.1f},{y:.1f}" for x, y in upper[1:]]
        commands += [f"L{x:.1f},{y:.1f}" for x, y in reversed(lower)]
        commands.append("Z")
        paths.append(f'<path d="{" ".join(commands)}" fill="{color}"/>')

    years = []
    seen: set[str] = set()
    for i, point in enumerate(points):
        year = point["period"][:4]
        if year not in seen:
            seen.add(year)
            years.append((i, year))
    span = int(years[-1][1]) - int(years[0][1])
    step = 1 if span <= 10 else 2 if span <= 20 else 5
    kept = [pair for n, pair in enumerate(years) if n % step == 0]
    if years[-1] not in kept:
        kept.append(years[-1])

    guides = []
    for mark in (0, 50, 100):
        y = y_of(mark)
        guides.append(
            f'<text x="{left - 6}" y="{y + 3:.1f}" text-anchor="end">{mark}</text>'
        )
        if mark:
            guides.append(
                f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" class="mix-grid"/>'
            )
    labels = []
    last_x = -999.0
    for n, (i, year) in enumerate(kept):
        x = x_of(points[i]["period"])
        if labels and x - last_x < 64:
            continue
        anchor = "start" if not labels else "end" if n == len(kept) - 1 else "middle"
        labels.append(
            f'<text x="{x:.1f}" y="{height - 8}" text-anchor="{anchor}">{year}</text>'
        )
        last_x = x
    end = points[-1]
    label = (f"Trailing twelve months through {end['period']}. "
             f"Battery electric {end['BEV']:.1f}%.")
    return (
        f'<svg class="mix" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(label)}">'
        f'{"".join(paths)}{"".join(guides)}{"".join(labels)}</svg>'
    )


def _shift_line(shift: dict) -> str:
    lost = -shift["dI"]
    hybrid = "Full hybrids" if shift["hev_full"] else "Hybrids"
    if shift["i1"] < 1.5 and abs(lost) < 1.5:
        return "There is almost no pure combustion left."
    if lost < 0.5:
        if shift["dB"] <= -1:
            return "Battery electric lost share, and combustion did not shrink."
        return "Combustion barely moved."
    gains = (
        ("Battery electric", shift["dB"]),
        ("Plug-in hybrids", shift["dP"]),
        (hybrid, shift["dH"]),
    )
    name, gained = max(gains, key=lambda item: item[1])
    lost_s = _pp(lost)
    if gained <= 0.3:
        return (f"Combustion lost {lost_s} points. "
                "None of it showed up in an electric column.")
    gained_s = _pp(gained)
    if gained > lost + 0.8:
        return f"Combustion lost {lost_s} points. {name} gained {gained_s}."
    if gained >= lost * 0.75:
        return f"Combustion lost {lost_s} points. {name} took {gained_s} of them."
    if gained >= lost * 0.45:
        return f"Combustion lost {lost_s} points. Most of that went to {name.lower()}."
    return f"Combustion lost {lost_s} points, split across the electric columns."


def _shift_rows(shift: dict) -> str:
    hybrid = "Full hybrid" if shift["hev_full"] else "Hybrids"
    names = {"hev": hybrid}
    scale = max(abs(shift[key]) for key in ("dB", "dP", "dH", "dI")) or 1
    rows = []
    for css, label, level, delta in _SHIFT_ROWS:
        change = shift[delta]
        width = min(50, abs(change) / scale * 50)
        if change >= 0:
            style = f"left:50%;width:{width:.2f}%"
        else:
            style = f"right:50%;width:{width:.2f}%"
        kind = "gain" if change >= 0 else "loss"
        rows.append(
            f'<div class="shift-row"><span class="shift-name">{esc(names.get(css, label))}'
            f'<em>now {shift[level]:.1f}%</em></span>'
            f'<span class="shift-track"><i class="shift-zero"></i>'
            f'<i class="shift-bar {css} {kind}" style="{style}"></i></span>'
            f'<span class="shift-pp">{_signed(change)}</span></div>'
        )
    return "".join(rows)


def build_header(fm: dict, asof: str = "") -> str:
    """Flag, name and reference line, with the mix picture when the CSV carries it."""
    country = esc(fm.get("country", "Unknown"))
    flag = ""
    slug = fm.get("slug") or ""
    if slug and (REPO / "assets" / "flags" / f"{slug}.png").is_file():
        flag = f'<img class="flag" src="../assets/flags/{esc(slug)}.png" alt="">'
    top = f'<div class="poster-top">{flag}<div><h1>{country}</h1>{asof}</div></div>'
    shift = combustion_shift(fm)
    points = mix_series(fm)
    if not shift or not points:
        return f'<header class="poster poster--plain">{top}</header>'
    caption = (f"Last 12 months against the 12 before, through "
               f"{_month_label(shift['end'])}.")
    hybrid = "Full hybrid" if shift["hev_full"] else "Hybrids"
    names = {
        "BEV": "Battery electric",
        "PHEV": "Plug-in hybrid",
        "HEV": hybrid,
        "ICE": "Combustion",
    }
    legend = "".join(
        f'<span class="swatch {key.lower()}">{esc(names[key])}</span>'
        for key, _ in _MIX
    )
    proof = latest_proof(fm)
    proof_html = ""
    if proof:
        period, url, kind = proof
        if kind == "document":
            text = f"{_month_label(period)} document"
        else:
            text = (fm.get("source_name") or "source").split("—")[0].strip()
            if len(text) > 28:
                text = text[:27].rstrip() + "…"
        proof_html = f'<a class="mix-doc" href="{esc(url)}">{esc(text)} ↗</a>'
    return (
        f'<figure class="poster">{top}'
        f'<div class="mix-panel" data-theme="light">{build_mix_svg(points)}'
        f'<div class="mix-foot">{legend}{proof_html}</div></div>'
        f'<p class="mix-what">Share of new registrations, trailing twelve months, in percent.</p>'
        f'<figcaption>{esc(_shift_line(shift))} {esc(caption)}</figcaption></figure>'
    )


def build_flyer_page(fm: dict, params: dict, peers: list | None = None,
                     brand_mode: str = "logos", peer_years: list | None = None,
                     peer_years_80: list | None = None,
                     weak_curve: bool = False) -> str:
    """The one-page reader flyer, from the same figures as the source page."""
    fm = apply_group_defaults(fm)
    country = fm.get("country", "Unknown")
    whole = params.get((country, "Whole")) or {}
    rows = mc.whole_rows(fm.get("data_file"))
    bands = mc.load_bands(country)
    shift = mc.powertrain_shift(rows, mc.hev_full(fm))
    figures = mc.key_figures(rows, shift, whole,
                             mc.read_keyed("weights.csv").get((country, "Whole")))
    html = flyer.build_flyer(fm, rows, shift, figures, mc.model_state(whole, bands),
                             bands, "../../assets/theme.css", peers,
                             market=market_structure.load(fm, rows), brand_mode=brand_mode,
                             peer_years=peer_years, peer_years_80=peer_years_80,
                             weak_curve=weak_curve)
    return scope_words.apply(html, country)


def segment_fm(fm: dict, variant: str) -> dict:
    """The front-matter of a segment brief: the country's, pointed at one
    vehicle-class variant (sources/flyer/<slug>-<variant>.html)."""
    fm = apply_group_defaults(fm)
    out = dict(fm)
    one, many, label = scope_words.VARIANT_NOUNS[variant]
    out["variant"] = variant
    out["page_slug"] = fm.get("slug", "")
    out["slug"] = segment_slug(fm.get("slug", ""), variant)
    out["data_file"] = variant_file(fm, variant)
    out["kicker"] = f"Segment brief · {label}"
    # The country's scope note describes Whole; the variant's own note wins.
    out["scope_note"] = (fm.get("variant_notes") or {}).get(variant) or ""
    # Regions and reference markets are Whole figures: not comparable here.
    out["compare_highlights"] = []
    return out


def segment_slug(slug: str, variant: str) -> str:
    return f"{slug}-{mc.band_slug(variant).replace('_', '-')}"


def segment_variants(fm: dict) -> list[str]:
    """Vehicle-class variants of a country that hold a 12-month window."""
    out = []
    for v in fm.get("variants") or []:
        if not scope_words.segment_variant(v):
            continue
        rows = mc.series_rows(variant_file(fm, v), v)
        if mc.ttm_window(rows):
            out.append(v)
    return out


def segment_peers(entries, params: dict, variant: str, level: float | None = None):
    """(country, 12-month BEV share) or, with `level`, (country, fitted year)
    for every country holding this variant: the segment brief's comparison."""
    out = []
    for fm, _ in entries:
        fm = apply_group_defaults(fm)
        if variant not in (fm.get("variants") or []):
            continue
        country = fm.get("country", "")
        if level is None:
            window = mc.ttm_window(mc.series_rows(variant_file(fm, variant), variant))
            if window:
                out.append((country, window["share"]))
        else:
            state = mc.model_state(params.get((country, variant)),
                                   mc.load_bands(country, variant))
            year = flyer.year_at(state, level)
            if year is not None:
                out.append((country, year))
    return out


def build_segment_page(fm: dict, variant: str, params: dict, peers: list | None = None,
                       peer_years: list | None = None,
                       peer_years_80: list | None = None,
                       qr_slug: str | None = None) -> str:
    """The one-page brief of one vehicle class, same layout as the country's.
    `qr_slug`: point the QR code at another brief (e.g. the live car brief)."""
    sfm = segment_fm(fm, variant)
    if qr_slug:
        sfm["qr_slug"] = qr_slug
    country = sfm.get("country", "Unknown")
    param = params.get((country, variant)) or {}
    rows = mc.series_rows(sfm["data_file"], variant)
    bands = mc.load_bands(country, variant)
    shift = mc.powertrain_shift(rows, mc.hev_full(sfm))
    figures = mc.key_figures(rows, shift, param,
                             mc.read_keyed("weights.csv").get((country, variant)))
    html = flyer.build_flyer(sfm, rows, shift, figures, mc.model_state(param, bands),
                             bands, "../../assets/theme.css", peers, market=None,
                             peer_years=peer_years, peer_years_80=peer_years_80)
    ring = [{"slug": fm.get("slug", ""), "label": "Cars"}] + [
        {"slug": segment_slug(fm.get("slug", ""), v), "label": scope_words.VARIANT_NOUNS[v][2]}
        for v in segment_variants(fm)]
    html = flyer.with_nav(html, flyer.segment_nav(ring, sfm["slug"]))
    return scope_words.apply_variant(html, variant, country)


def build_social_page(fm: dict, params: dict, peers: list | None = None,
                      weak_curve: bool = False) -> str:
    """The 1080x1350 social card, from the same figures as the brief."""
    fm = apply_group_defaults(fm)
    country = fm.get("country", "Unknown")
    whole = params.get((country, "Whole")) or {}
    rows = mc.whole_rows(fm.get("data_file"))
    bands = mc.load_bands(country)
    shift = mc.powertrain_shift(rows, mc.hev_full(fm))
    figures = mc.key_figures(rows, shift, whole,
                             mc.read_keyed("weights.csv").get((country, "Whole")))
    html = social_card.build_social(fm, rows, figures, mc.model_state(whole, bands),
                                    bands, market_structure.load(fm, rows), "logos",
                                    "../../assets/theme.css", "../../assets/brands",
                                    peers=peers or [], weak_curve=weak_curve)
    return scope_words.apply(html, country)


def snippet_context(fm: dict, params: dict, peers: list | None = None,
                    peer_years: list | None = None, peer_years_80: list | None = None,
                    brand_mode: str = "logos") -> dict:
    """Everything snippet_card needs for one country, from the same figures
    as the brief and the social card."""
    fm = apply_group_defaults(fm)
    country = fm.get("country", "Unknown")
    whole = params.get((country, "Whole")) or {}
    rows = mc.whole_rows(fm.get("data_file"))
    bands = mc.load_bands(country)
    shift = mc.powertrain_shift(rows, mc.hev_full(fm))
    figures = mc.key_figures(rows, shift, whole,
                             mc.read_keyed("weights.csv").get((country, "Whole")))
    highlights = fm.get("compare_highlights")
    if highlights is None:
        try:
            highlights = region_card.reference_points()
        except Exception:
            highlights = []
    return {"fm": fm, "country": country, "slug": fm.get("slug", ""), "rows": rows,
            "shift": shift, "figures": figures, "state": mc.model_state(whole, bands),
            "bands": bands, "market": market_structure.load(fm, rows),
            "peers": peers or [], "peer_years": peer_years, "peer_years_80": peer_years_80,
            "highlights": highlights, "brand_mode": brand_mode,
            "logo_href": "../../assets/brands"}


def flyer_summary(fm: dict, params: dict) -> dict:
    """One row of the brief directory."""
    fm = apply_group_defaults(fm)
    country = fm.get("country", "Unknown")
    whole = params.get((country, "Whole")) or {}
    rows = mc.whole_rows(fm.get("data_file"))
    shift = mc.powertrain_shift(rows, mc.hev_full(fm))
    figures = mc.key_figures(rows, shift, whole,
                             mc.read_keyed("weights.csv").get((country, "Whole")))
    ttm = figures.get("ttm") or {}
    return {"country": country, "slug": fm.get("slug", ""),
            "share": ttm.get("share"), "delta": ttm.get("delta"),
            "head": flyer.verdict(country, figures, shift)[0],
            "through": mc.period_label(rows[-1]["period"]) if rows else ""}


def briefs_map(entries, brief_items: list[dict]) -> dict:
    """country -> what the gallery's country panel shows (sources/briefs.json).

    The headline of the brief, its 12-month BEV share and change, the month
    the data runs through, and where the data comes from. Keyed by the same
    country name as sources.json, so the gallery looks both up the same way.
    """
    by_slug = {b["slug"]: b for b in brief_items}
    out = {}
    for fm, is_stub in entries:
        fm = apply_group_defaults(fm)
        b = by_slug.get(fm.get("slug"), {})
        share, delta = b.get("share"), b.get("delta")
        out[fm.get("country", "Unknown")] = {
            "slug": fm.get("slug", ""),
            "head": b.get("head", ""),
            "share": round(share, 1) if isinstance(share, (int, float)) else None,
            "delta": round(delta, 1) if isinstance(delta, (int, float)) else None,
            "through": b.get("through", ""),
            "source": fm.get("underlying") or fm.get("source_name") or "",
            "source_url": fm.get("source_url") or "",
            "data_file": fm.get("data_file") or "",
            "is_stub": bool(is_stub),
        }
    return out


def flyer_peers(entries, params: dict) -> list[tuple[str, float]]:
    """(country, 12-month BEV share in percent) for every country with a page.

    The same CSV window as each brief's own large number, so a country's
    place in the comparison matches the share printed above it.
    """
    out = []
    for fm, _ in entries:
        window = mc.ttm_window(mc.whole_rows(fm.get("data_file")))
        if window:
            out.append((fm["country"], window["share"]))
    return out


def flyer_peer_years(entries, params: dict, level: float = 0.5) -> list[tuple[str, float]]:
    """(country, year its fitted curve reaches `level`) for every brief that
    quotes one: the Gallery's Thresholds ranking, under the same
    quotable-fit rule as the brief's own "The curve reaches" block."""
    out = []
    for fm, _ in entries:
        fm = apply_group_defaults(fm)
        country = fm.get("country", "")
        state = mc.model_state(params.get((country, "Whole")), mc.load_bands(country))
        year = flyer.year_at(state, level)
        if year is not None:
            out.append((country, year))
    return out


def build_page(fm: dict, params: dict, is_stub: bool = False) -> str:
    fm = apply_group_defaults(fm)
    country = fm.get("country", "Unknown")
    whole = params.get((country, "Whole")) or {}
    latest_period = whole.get("data_per", "—")
    ttm = pct(whole.get("ttm_bev_share"))
    variants = fm.get("variants") or []

    last_row = latest_csv_row(fm.get("data_file", ""))
    csv_period = last_row.get("period") if last_row else latest_period
    csv_source = last_row.get("source") if last_row else fm.get("source_name", "")

    variant_facts = collect_variant_facts(fm)

    # With no CSV in the repo there is nothing "held" — the only period we
    # know is the one the fitted model carries. Label it as such instead of
    # claiming a store that doesn't exist (see India).
    has_store = last_row is not None
    period_label = "Latest period held" if has_store else "Latest period modelled"
    freshness = (f'Latest period in our store: <code>{esc(csv_period)}</code>.'
                 if has_store else
                 'No data file for this country in the repository — the period '
                 f'below is the one the fitted model carries: '
                 f'<code>{esc(csv_period)}</code>.')

    # A brief-entry banner only where the page really is thin — i.e. a stub
    # with no expanded prose. Once a stub gets `notes`, it reads as a full
    # page and the banner would be misleading.
    banner = ""
    if is_stub and not fm.get("notes") and fm.get("source_group") != "acea":
        banner = ('<div class="banner">Brief entry — a fuller write-up is still '
                  'to come. Use the source link to verify the figures.</div>')

    # Only full (documented) entries carry a developer pipeline doc to link.
    dev_note = (f'<p>Full pipeline notes (for developers): '
                f'{gh_link(fm["fragility_doc"])}</p>'
                if fm.get("fragility_doc") else "")

    # The stored data and the fitted model can be a step apart (a month
    # arrives before the next render). Say so rather than showing one number
    # and letting the reader assume it covers both.
    model_note = ""
    if has_store and latest_period and latest_period != "—" and latest_period != csv_period:
        model_note = (f'Curves in the gallery are fitted through '
                      f'<code>{esc(latest_period)}</code>.<br>')

    rows = mc.whole_rows(fm.get("data_file"))
    weights = mc.read_keyed("weights.csv")
    bands = mc.load_bands(country)
    state = mc.model_state(whole, bands)
    shift = mc.powertrain_shift(rows, mc.hev_full(fm))
    figures = mc.key_figures(rows, shift, whole, weights.get((country, "Whole")))
    chip = method_chip(fm.get("method", ""))
    header = build_header(fm, mc.reference_line(rows, state, chip))
    return TEMPLATE.format(
        theme_href=THEME_HREF,
        css=BASE_CSS,
        country=esc(country),
        method_chip=method_chip(fm.get("method", "")),
        header=header,
        slug=esc(fm.get("slug", "")),
        card_css=mc.CARD_CSS,
        card_js=mc.CARD_JS,
        glance=mc.build_glance(figures, state),
        shift=mc.build_shift(shift),
        latest=mc.build_latest_table(rows, mc.hev_full(fm)),
        model=mc.build_model(country, rows, state, bands, mc.latest_images(country)),
        cite=mc.build_cite(country, fm.get("slug", ""), rows, fm.get("source_name", "")),
        banner=banner,
        summary=esc(fm.get("summary", "")),
        sources=build_sources_section(fm, last_row),
        notes=build_notes(fm),
        reconciliation=build_reconciliation(fm),
        market=build_market_breakdown(fm),
        classification=build_classification(fm),
        flow=build_flow(fm),
        definitions=build_definitions(fm),
        variants_table=build_variants_table(fm, variant_facts, params, weights),
        coverage=build_coverage(variant_facts),
        matrix=build_column_matrix(variant_facts),
        group_note=build_group_note(fm),
        caveats=build_caveats(fm),
        csv_period=esc(csv_period),
        csv_source=esc(csv_source) or "—",
        cadence=esc(fm.get("cadence") or "—"),
        period_label=period_label,
        freshness=freshness,
        model_note=model_note,
        dev_note=dev_note,
    )


def _display_name(s: str) -> str:
    """Registry strings are upper-case ("TESLA MODEL Y"); cards read better in
    title case, but acronyms and codes stay as they are ("BYD", "ID.4", "EX30")."""
    def word(w: str) -> str:
        if len(w) <= 3 or any(ch.isdigit() or ch == "." for ch in w) or not w.isupper():
            return w
        return "-".join(p.capitalize() if len(p) > 3 else p for p in w.split("-"))
    return " ".join(word(w) for w in str(s).split())


def market_summary(fm: dict) -> str:
    """The best-selling BEV make (and model, where the source has models) of
    the page's headline window, for the directory card — read from the
    generated top file, so a card only ever shows a table that is on the page.
    Pooled rows such as JADA's "IMPORTS (ALL BRANDS)" are skipped."""
    rel = fm.get("market_breakdown")
    path = REPO / rel if rel else None
    if not path or not path.is_file():
        return ""
    try:
        top = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return ""
    bev = (top.get("classes") or {}).get("BEV") or {}
    brands = bev.get("brands") or []
    brand = next((b["brand"] for b in brands if "ALL BRANDS" not in b["brand"].upper()), None)
    if not brand:
        return ""
    pooled_first = "ALL BRANDS" in brands[0]["brand"].upper()
    out = ("Top BEV maker (imports pooled): " if pooled_first else "Top BEV: ") + _display_name(brand)
    model = next(iter(bev.get("models") or []), None)
    if model:
        name = model["model"] if model["brand"] == brand else f'{model["brand"]} {model["model"]}'
        out += " · model: " + _display_name(name)
    return out


def build_index(pages: list[dict], candidates: list[dict] = ()) -> str:
    cards = []
    for p in sorted(pages, key=lambda x: x["country"]):
        mkt = (f'<div class="dir-mkt"><span class="mkt-chip">{esc(p["market"])}</span></div>'
               if p.get("market") else "")
        cards.append(
            f'<a class="dir-card" href="{esc(p["slug"])}.html">'
            f'<div class="dir-top">{esc(p["country"])}{method_chip(p["method"])}</div>'
            f'<div class="dir-sub">{esc(p["summary"])}</div>'
            f'<div class="dir-meta">Latest {esc(p["latest_period"])}'
            f' · TTM BEV {esc(p["ttm"])}</div>{mkt}</a>')
    n_full = sum(1 for p in pages if not p.get("is_stub"))
    n_mkt = sum(1 for p in pages if p.get("market"))
    cand_cards = "".join(
        f'<a class="dir-card" href="{esc(c["slug"])}.html">'
        f'<div class="dir-top">{esc(c["country"])}{verdict_chip(c["verdict"])}</div>'
        f'<div class="dir-sub">{esc(c["summary"])}</div>'
        f'<div class="dir-meta">Checked {esc(c["checked"])}</div></a>'
        for c in sorted(candidates, key=lambda x: x["country"]))
    candidates_html = (CANDIDATE_INDEX_SECTION.format(
        n=len(candidates), cards=cand_cards) if candidates else "")
    return INDEX_TEMPLATE.format(
        theme_href=THEME_HREF_INDEX,
        css=BASE_CSS, cards="".join(cards), n=len(pages), n_full=n_full, n_mkt=n_mkt,
        candidates=candidates_html)


# --------------------------------------------------------------------------
# Templates
#
# The palette and the type stack are NOT defined here (#221). They come from
# assets/theme.css, which scripts/build_theme.py extracts from index.html's
# :root block — index.html is the single source of truth, so these pages cannot
# drift away from the gallery's design the way the old hand-maintained dark
# palette did. Everything below is page-specific layout only.
#
# Some rules still use the older token names (--panel, --border, --chip-bg,
# --ok-bg/--ok-tx, --warn-bg/--warn-tx, --accent2); theme.css aliases those onto
# the canonical tokens so this port did not have to touch every rule. Prefer the
# canonical names in anything new.
# --------------------------------------------------------------------------

THEME_HREF = "../assets/theme.css"       # sources/<slug>.html → repo root
THEME_HREF_INDEX = "../assets/theme.css"  # sources/index.html  → repo root

BASE_CSS = """
.wrap{max-width:820px;margin:0 auto;padding:28px 18px 64px}
.back{display:inline-block;margin-bottom:18px;color:var(--muted);font-size:14px}
h1{font-size:28px;margin:0 0 6px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
h2{font-size:18px;margin:34px 0 12px;border-bottom:1px solid var(--border);padding-bottom:6px}
.lead{color:var(--muted);font-size:16px;margin:0 0 22px}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;
  font-weight:700;letter-spacing:.03em;background:var(--chip-bg);color:var(--accent);
  border:1px solid transparent}
/* Acquisition-method chips — tinted background reads on both themes; text is a
   mid-tone that stays legible over light and dark. */
.chip--api{background:rgba(56,139,222,.16);color:#3b8fdd;border-color:rgba(56,139,222,.4)}
.chip--scrape{background:rgba(139,92,246,.16);color:#9a7cf0;border-color:rgba(139,92,246,.4)}
.chip--pdf{background:rgba(224,122,63,.18);color:#e07a3f;border-color:rgba(224,122,63,.42)}
.chip--file{background:rgba(46,168,120,.16);color:#33b07c;border-color:rgba(46,168,120,.42)}
.chip--manual{background:rgba(180,140,40,.18);color:#c99a2e;border-color:rgba(180,140,40,.45)}
.chip--viable{background:rgba(46,168,120,.16);color:#33b07c;border-color:rgba(46,168,120,.42)}
.chip--deferred,.chip--lead{background:rgba(180,140,40,.18);color:#c99a2e;border-color:rgba(180,140,40,.45)}
.chip--shelved,.chip--no-source{background:transparent;color:var(--muted);border-color:var(--border)}
.dir-grid--cand .dir-card{background:transparent;border-style:dashed}
.banner{background:var(--chip-bg);border:1px solid var(--border);border-radius:10px;
  padding:12px 14px;margin:0 0 20px;font-size:14px;color:var(--muted)}
.stats{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 8px}
.stat{flex:1 1 140px;background:var(--panel);border:1px solid var(--border);
  border-radius:12px;padding:14px 16px}
.stat .n{font-size:22px;font-weight:700}
.stat .l{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.source-btn{display:inline-block;margin:6px 0 4px;padding:10px 16px;border-radius:10px;
  background:var(--panel);border:1px solid var(--border);font-weight:600}
.flow{display:flex;flex-direction:column;align-items:stretch;gap:2px;margin:8px 0}
.flow-node{background:var(--panel);border:1px solid var(--border);border-radius:10px;
  padding:10px 14px}
.flow-title{font-weight:700;font-size:13px;color:var(--accent)}
.flow-sub{font-size:14px;color:var(--text)}
.flow-sub p{margin:4px 0}
table.steps{width:100%;border-collapse:collapse;margin:6px 0 2px}
table.steps th,table.steps td{text-align:left;vertical-align:top;padding:5px 8px;
  border-bottom:1px solid var(--border);font-size:13px}
table.steps th{color:var(--muted);font-weight:600}
table.steps td.num{width:22px;color:var(--muted)}
/* Decision trees (build_decision): gateway question, labelled branches. */
.dt{margin:8px 0 4px}
.dt-q{display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:13.5px;
  border:1px solid var(--accent);border-radius:8px;padding:4px 10px;background:var(--chip-bg)}
.dt-gw{width:10px;height:10px;flex:none;border:2px solid var(--accent);transform:rotate(45deg)}
.dt-br{list-style:none;margin:2px 0 0 12px;padding:0}
.dt-br>li{position:relative;padding:5px 0 3px 22px}
.dt-br>li::before{content:"";position:absolute;left:0;top:0;bottom:0;border-left:2px solid var(--border)}
.dt-br>li:last-child::before{bottom:auto;height:17px}
.dt-br>li::after{content:"";position:absolute;left:0;top:17px;width:16px;border-top:2px solid var(--border)}
.dt-leaf{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}
.dt-when{font-size:13px;color:var(--text)}
.dt-arrow,.dt-sep{color:var(--muted)}
.dt-note{font-size:12px;color:var(--muted);margin-top:1px}
.dt-var{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:700;
  border:1.5px solid var(--accent);color:var(--accent)}
.dt-none{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;
  border:1.5px dashed var(--border);color:var(--muted)}
.dt-res{display:inline-block;padding:2px 9px;border-radius:6px;font-size:12.5px;
  background:var(--chip-bg);color:var(--text)}
.flow-arrow{text-align:center;color:var(--muted);font-size:14px;line-height:1}
table.defs{width:100%;border-collapse:collapse}
table.defs th,table.defs td{text-align:left;vertical-align:top;padding:9px 10px;
  border-bottom:1px solid var(--border);font-size:15px}
table.defs th{width:190px;color:var(--muted);font-weight:600}
.map{display:flex;flex-direction:column;gap:4px}
.map-pair{display:flex;align-items:center;gap:8px}
.map-arrow{color:var(--muted)}
.caveats{margin:0;padding-left:20px}
.caveats li{margin:6px 0}
.footer{margin-top:34px;padding-top:16px;border-top:1px solid var(--border);
  color:var(--muted);font-size:14px}
.dir-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
.dir-card{display:block;background:var(--panel);border:1px solid var(--border);
  border-radius:12px;padding:16px}
.dir-card:hover{border-color:var(--accent)}
.dir-top{display:flex;justify-content:space-between;align-items:center;gap:8px;
  font-weight:700;font-size:17px;color:var(--text);margin-bottom:6px}
.dir-sub{color:var(--muted);font-size:14px;min-height:40px}
.dir-meta{margin-top:8px;font-size:13px;color:var(--accent)}
.dir-mkt{margin-top:8px}
.mkt-chip{display:inline-block;padding:2px 9px;border-radius:10px;font-size:12px;
  font-weight:600;background:var(--ok-wash);color:var(--ok-tx);
  border:1px solid transparent}

/* --- shared bits for the data-derived sections ------------------------- */
.dim{color:var(--muted)}
.nowrap{white-space:nowrap}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);
  white-space:nowrap}
/* Wide content scrolls inside its own box; the page never scrolls sideways. */
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.fig-lead{color:var(--muted);font-size:14px;margin:0 0 12px}
.fig-note{color:var(--muted);font-size:13px;margin:10px 0 0}
.srclist{margin:6px 0 0;padding-left:20px;font-size:15px}
.srclist li{margin:4px 0}
.live-src{font-size:14px;margin:12px 0 0}
.source-btn--dead{color:var(--muted);font-weight:600}

/* Country poster — this country's own slice, above the file card. */
.poster{margin:2px 0 26px;padding:0 0 18px;border-bottom:1.5px solid var(--text)}
.poster-top{display:flex;align-items:center;gap:16px;margin:0 0 16px}
.flag{width:64px;height:44px;object-fit:cover;border-radius:3px;flex:none;
  box-shadow:0 0 0 1px var(--line)}
.poster h1{margin:0}
.poster figcaption{font-family:var(--font-display);font-size:18px;font-weight:500;
  line-height:1.35;color:var(--text);margin:14px 0 0;max-width:36em}
.mix-panel{background:var(--bg);color:var(--text);border-radius:2px;padding:6px 8px 8px}
.mix{display:block;width:100%;height:auto}
.mix text{fill:#55534c;font-size:11px;font-family:var(--font-ui),sans-serif}
.mix-grid{stroke:#e4e2dd;stroke-width:1}
.mix-foot{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;
  font-size:12px;color:#55534c;margin:2px 4px 0}
.swatch::before{content:"";display:inline-block;width:9px;height:9px;margin-right:5px;vertical-align:-1px}
.swatch.ice::before{background:#cfcabe}
.swatch.hev::before{background:#e0c36a}
.swatch.phev::before{background:#6f9ed4}
.swatch.bev::before{background:#3d9a68}
.mix-doc{margin-left:auto;font-weight:600}
.poster--plain{padding-bottom:14px}
.poster--plain .poster-top{margin:0}
.mix-what{font-size:12px;color:var(--muted);margin:4px 0 0}
h2.part{font-family:var(--font-ui),sans-serif;font-size:12px;letter-spacing:.08em;
  text-transform:uppercase;color:var(--muted);border-bottom:1.5px solid var(--text);
  margin:44px 0 14px}

/* Coverage timeline — one hue, no legend needed (a single series). */
.cov{display:block;margin:6px 0 0;max-width:100%}
.cov-bar{fill:var(--accent);opacity:.85}
.cov-grid{stroke:var(--border);stroke-width:1}
.cov-label{fill:var(--text);font-size:12px;font-weight:600}
.cov-tick,.cov-meta{fill:var(--muted);font-size:11px}

/* Fuel-column matrix — glyph + tooltip, never colour alone. */
table.vars,table.matrix{width:100%;border-collapse:collapse;font-size:14px}
table.vars th,table.vars td,table.matrix th,table.matrix td{
  text-align:left;vertical-align:top;padding:8px 10px;
  border-bottom:1px solid var(--border)}
table.vars th,table.matrix th{color:var(--muted);font-weight:600}
table.matrix td{text-align:center}
table.matrix th:first-child{white-space:nowrap}
.cell{font-size:15px;line-height:1}
/* The page is light-only now (index.html sets `color-scheme:light`), so the
   old prefers-color-scheme override for this cell is gone — --ok-tx already
   resolves to the light-theme green. */
.cell--yes{color:var(--ok-tx)}
.cell--zero{color:var(--muted)}
.cell--no{color:var(--muted);opacity:.55}

/* Market breakdown + powertrain classification (derived fuel splits). */
details{margin:10px 0;border:1px solid var(--border);border-radius:10px;
  padding:8px 12px;background:var(--panel)}
details>summary{cursor:pointer;font-weight:600;padding:4px 0}
table.grid{border-collapse:collapse;font-size:14px;width:100%;table-layout:fixed;
  min-width:calc(34px + var(--n) * 150px)}
table.grid col.c-rank{width:34px}
table.grid col.c-val{width:54px}
table.grid td.num,table.grid th.num{padding-left:2px;padding-right:7px}
table.grid .ln{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
table.grid .br{font-size:12px;color:var(--muted);display:flex;gap:4px;align-items:center}
table.grid .bn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.cls.tag{font-size:10px;padding:0 4px;flex:none}
table.grid th .cls{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  vertical-align:middle}
.grid-cap{font-size:13px;color:var(--muted);margin:14px 0 6px}
table.grid th,table.grid td{padding:6px 6px;border-bottom:1px solid var(--border);
  text-align:left;vertical-align:top}
table.grid th{background:var(--panel)}
table.grid th.num{color:var(--muted);font-weight:400}
table.grid .nm{border-left:1px solid var(--border);padding-left:8px;padding-right:4px}
table.grid--few{max-width:calc(34px + var(--n) * 260px)}
table.grid tr.rest td{color:var(--muted);font-size:13px;border-bottom:0}
.v-u{display:none}
.units .v-u{display:inline}.units .v-s{display:none}
.mkt-toggle{margin-left:12px;white-space:nowrap}
.mkt-toggle button{font:inherit;font-size:13px;padding:5px 10px;cursor:pointer;
  border:1px solid var(--border);background:var(--panel);color:var(--muted)}
.mkt-toggle button:first-child{border-radius:8px 0 0 8px}
.mkt-toggle button:last-child{border-radius:0 8px 8px 0;border-left:0}
.mkt-toggle button[aria-pressed="true"]{color:var(--text);font-weight:600;background:var(--chip-bg)}
.mkt-view .scroll{margin:0 0 12px}
/* A grid wider than the text column (six classes need ~930 px) breaks out of
   it, centred, as far as the window allows; on a phone it scrolls instead. */
.mkt-view .scroll{width:max(100%,min(calc(34px + var(--n) * 150px),calc(100vw - 32px)));
  position:relative;left:50%;transform:translateX(-50%)}
.mkt-pick select{padding:6px 8px;border:1px solid var(--border);border-radius:8px;
  font:inherit;background:var(--panel);color:var(--text)}
table.rules,table.mapping{width:100%;border-collapse:collapse;font-size:14px}
table.rules th,table.rules td,table.mapping th,table.mapping td{
  text-align:left;vertical-align:top;padding:7px 9px;border-bottom:1px solid var(--border)}
table.rules th,table.mapping th{color:var(--muted);font-weight:600;
  position:sticky;top:0;background:var(--panel)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.recon{width:100%;border-collapse:collapse;font-size:14px}
table.recon th,table.recon td{text-align:left;vertical-align:top;padding:7px 9px;
  border-bottom:1px solid var(--border)}
table.recon th{color:var(--muted);font-weight:600}
table.recon th.num,table.recon td.num{text-align:right}
table.recon tr.strong td{font-weight:700;border-top:2px solid var(--border)}
table.recon .rnote{font-size:12.5px;font-weight:400;margin-top:2px}
table.recon td.chk{white-space:nowrap}
.chk--ok{color:#2e7d32}.chk--warn{color:#b26a00}.chk--bad{color:#c62828}
.chk--miss{color:var(--muted)}
table.rules td:nth-child(2){min-width:140px}
table.rules td:nth-child(3){min-width:150px;max-width:190px}
table.rules td:nth-child(4){min-width:220px}
table.rules th,table.rules td{padding:7px 6px}
table.mapping td:nth-child(5) code{white-space:nowrap}
table.rules .rid code{word-break:normal;white-space:nowrap}
table.rules .pat code{word-break:break-all}
table.rules code,table.mapping code{font-size:12.5px;word-break:break-word}
.rid{margin-top:4px}.pat{margin-top:4px}.ev{font-size:13px;margin-top:4px}
.tall{max-height:560px;overflow-y:auto;border:1px solid var(--border);border-radius:10px}
input.filter{padding:8px 10px;border:1px solid var(--border);border-radius:8px;
  font:inherit;min-width:260px;background:var(--panel);color:var(--text)}
tr:target{outline:2px solid var(--accent);outline-offset:-2px}
/* Class badges always carry their text label — colour is only a second cue. */
.cls{display:inline-block;padding:1px 7px;border-radius:999px;font-size:12px;
  font-weight:700;border:1px solid var(--border);letter-spacing:.02em}
.cls--bev{background:rgba(0,190,90,.14);color:#0a7a3e}
.cls--phev{background:rgba(0,150,230,.14);color:#086aa6}
.cls--erev{background:rgba(25,90,200,.14);color:#1d4f9e}
.cls--hev{background:rgba(240,190,0,.20);color:#7a5b00}
.cls--mhev{background:rgba(180,150,30,.16);color:#6b5a14}
.cls--ice{background:rgba(110,60,20,.12);color:#6b3a14}
.cls--all{background:rgba(90,90,110,.14);color:#3d3d55}
.cls--petrol{background:rgba(200,90,20,.13);color:#9a4310}
.cls--diesel{background:rgba(60,60,60,.13);color:#454545}
/* Dark mode (assets/theme.css follows prefers-color-scheme): the badge inks
   above are dark-on-wash and vanish on a dark page, so lift them. */
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .cls--bev{color:#6fd39a}
  :root:not([data-theme="light"]) .cls--phev{color:#6cc0f0}
  :root:not([data-theme="light"]) .cls--erev{color:#8fb4ee}
  :root:not([data-theme="light"]) .cls--hev{color:#e8c95a}
  :root:not([data-theme="light"]) .cls--mhev{color:#d6c27a}
  :root:not([data-theme="light"]) .cls--ice{color:#d9a27a}
  :root:not([data-theme="light"]) .cls--all{color:#b4b4cc}
  :root:not([data-theme="light"]) .cls--petrol{color:#eba270}
  :root:not([data-theme="light"]) .cls--diesel{color:#bdbdbd}
}
"""

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{country} — model card and data source · BEV Trajectories</title>
<meta name="description" content="{summary}">
<link rel="stylesheet" href="{theme_href}">
<meta property="og:title" content="{country} — BEV model card">
<meta property="og:description" content="{summary}">
<style>{css}{card_css}</style>
</head>
<body>
<div class="wrap">
  <div class="cardbar"><a class="back" href="./">← All sources</a>
    <nav aria-label="Sections"></nav>
    <a class="flyer-link" href="flyer/{slug}.html">Country brief (one page, PDF)</a></div>
  {header}
  {banner}
  {glance}

  {shift}

  {latest}

  {model}

  <h2 class="part">Where the numbers come from</h2>
  <p class="lead">{summary}</p>

  {notes}

  {reconciliation}

  {market}

  {sources}

  <h2>How the data flows</h2>
  {flow}

  <h2>Definitions &amp; scope</h2>
  {definitions}

  {variants_table}

  {coverage}

  {matrix}

  {classification}

  {group_note}

  {caveats}

  <div class="footer">
    <p><strong>Freshness.</strong> {freshness}
       Update cadence: {cadence}.<br>
       {model_note}
       Row source string: <code>{csv_source}</code></p>
    {dev_note}
  </div>

  {cite}
</div>
{card_js}
</body>
</html>
"""

INDEX_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data sources — BEV Trajectories</title>
<meta name="description" content="Where each country's BEV registration data comes from.">
<link rel="stylesheet" href="{theme_href}">
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <a class="back" href="../">← Back to gallery</a>
  <h1>Data sources</h1>
  <p class="lead"><a href="../#sources"><strong>Live table with data freshness →</strong></a> official source link, latest month, last fetch and release window for every country.</p>
  <p class="lead"><a href="flyer/"><strong>Country briefs →</strong></a> one page per country
     on how far the shift to battery-electric cars has come, ready to save as PDF.</p>
  <p class="lead">Where each country's numbers come from, how they're acquired,
     what they count, and what to be careful about. {n} countries, each tagged by
     acquisition method — API, Scrape, PDF, File or Manual. {n_mkt} of them also
     show who sells the electrified cars (top brands, often models, per month
     and over the last twelve); their card names the best-selling
     battery-electric make and model.</p>
  <div class="dir-grid">{cards}</div>
  {candidates}
</div>
</body>
</html>
"""

CANDIDATE_INDEX_SECTION = """
  <h2>Checked, not on the gallery yet</h2>
  <p class="lead">{n} countries we looked into whose data is not (yet) in the
     gallery — the best source we found, what we found when we checked it, and
     what would have to change. These pages have no charts or numbers of their
     own.</p>
  <div class="dir-grid dir-grid--cand">{cards}</div>
"""

EXPLAINER_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · BEV Trajectories</title>
<meta name="description" content="{summary}">
<link rel="stylesheet" href="{theme_href}">
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <a class="back" href="../">← Gallery</a>
  <h1>{title}</h1>
  <p class="lead">{summary}</p>
  {flow_top}
  {sections}
  {flow_bottom}
  {boxplots}
  {figures}
  <div class="footer">
    <p>Specification (for developers): {doc}</p>
  </div>
</div>
</body>
</html>
"""

CANDIDATE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{country} — candidate source · BEV Trajectories</title>
<meta name="description" content="{summary}">
<link rel="stylesheet" href="{theme_href}">
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <a class="back" href="./">← All sources</a>
  <h1>{country} {chip}</h1>
  <div class="banner">Not on the gallery. We checked this country's sources but
    hold no data for it, so there is no chart and no BEV share here — this page
    records what we found. Verdict: {verdict_desc}.</div>
  <p class="lead">{summary}</p>

  <div class="stats">
    <div class="stat"><div class="n">{verdict_label}</div><div class="l">Verdict</div></div>
    <div class="stat"><div class="n">{checked}</div><div class="l">Last checked</div></div>
  </div>

  <section><h2>Best source found</h2>
  {source}
  <p class="fig-note">How it was checked: {how}.</p></section>

  {findings}

  {blockers}

  {would}

  {if_built}

  <div class="footer">
    <p>Full investigation notes (for developers): {doc}</p>
  </div>
</div>
</body>
</html>
"""


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

EXPLAINER_REQUIRED = ("slug", "title", "summary", "processing")


def collect_explainers() -> tuple[list[tuple[dict, str]], list[str]]:
    problems: list[str] = []
    out: list[tuple[dict, str]] = []
    for doc in sorted(DOCS.glob("*.md")):
        if "-source-" in doc.name:
            continue
        fm = read_front_matter(doc)
        if not fm or fm.get("explainer") is not True:
            continue
        missing = [f for f in EXPLAINER_REQUIRED if not fm.get(f)]
        if missing:
            problems.append(f"{doc.name}: missing {', '.join(missing)}")
            continue
        if not isinstance(fm["processing"], list):
            problems.append(f"{doc.name}: processing must be a list of steps")
            continue
        out.append((fm, doc.name))
    return out, problems


def build_explainer_page(fm: dict, doc_name: str) -> str:
    steps = [s for s in fm.get("processing") or [] if isinstance(s, dict)]
    nodes = []
    for i, st in enumerate(steps):
        if i:
            nodes.append('<div class="flow-arrow" aria-hidden="true">▼</div>')
        nodes.append(f'<div class="flow-node"><div class="flow-title">{esc(st.get("title", ""))}</div>'
                     f'<div class="flow-sub">{build_processing_step(st)}</div></div>')
    sections = []
    for sec in fm.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        text = sec.get("text") or []
        paras = "".join(f"<p>{esc(t)}</p>" for t in ([text] if isinstance(text, str) else text))
        # Optional extras: a bullet list, and a live figure drawn by the
        # page's figure script into this mount point (see `figures:` below).
        items = sec.get("list") or []
        bullets = ("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in items) + "</ul>") if items else ""
        fig = (f'<div data-fleet-fig="{esc(sec["figure"])}"></div>' if sec.get("figure") else "")
        after = sec.get("after") or []
        tail = "".join(f"<p>{esc(t)}</p>" for t in ([after] if isinstance(after, str) else after))
        anchor = f' id="{esc(sec["id"])}"' if sec.get("id") else ""
        sections.append(f'<section{anchor}><h2>{esc(sec.get("heading", ""))}</h2>{paras}{bullets}{fig}{tail}</section>')
    box = ""
    if fm.get("boxplots"):
        box = ('<section><h2>Where the cut-offs sit today</h2>'
               '<p class="fig-note">Live from params.csv with the gallery\'s own tag code. '
               'Each dot is one market\'s reference curve (hover for its name); the box is the '
               'middle half, the braces mark the tag bands with their cut-off.</p>'
               '<div id="tagBoxplots"></div></section>'
               '<script src="../assets/fit_core.js"></script>'
               '<script src="../assets/tag_system.js"></script>'
               '<script src="../assets/tag_boxplots.js"></script>'
               '<script>TagBoxplots.mount(document.getElementById("tagBoxplots"),'
               '{params:"../params.csv"});</script>')
    # `figures: fleet` mounts assets/fleet_figures.js, which fills every
    # section's figure mount point from the live fleet/ data files.
    figures = ""
    if fm.get("figures") == "fleet":
        figures = ('<script src="../assets/fleet_figures.js"></script>'
                   '<script>FleetFigures.mount(document,{base:"../"});</script>')
    flow = (f'<section><h2>{esc(fm.get("flow_heading") or "How a tag is decided")}</h2>'
            '<div class="flow">' + "".join(nodes) + "</div></section>")
    top = fm.get("flow_position") == "top"
    return EXPLAINER_TEMPLATE.format(
        theme_href=THEME_HREF, css=BASE_CSS, title=esc(fm["title"]),
        summary=esc(fm["summary"]), flow_top=flow if top else "", flow_bottom="" if top else flow,
        sections="".join(sections), boxplots=box, figures=figures,
        doc=f'<a href="{GH_BLOB}/docs/architecture/{esc(doc_name)}"><code>docs/architecture/{esc(doc_name)}</code></a>')


def load_stubs() -> list[dict]:
    """Brief entries from the stub registry, if the file exists."""
    if not STUBS.exists():
        return []
    data = yaml.safe_load(STUBS.read_text(encoding="utf-8")) or {}
    stubs = data.get("stubs") or []
    return [s for s in stubs if isinstance(s, dict)]


def collect_entries() -> tuple[list[tuple[dict, bool]], list[str]]:
    """Gather (front-matter, is_stub) entries and any validation problems.

    Documented docs win over stubs on a slug clash, so a country can be
    promoted from the registry to a full doc without a manual cleanup step.
    """
    problems: list[str] = []
    entries: list[tuple[dict, bool]] = []
    seen: dict[str, str] = {}  # slug -> where it came from

    def check(fm: dict, where: str):
        missing = [f for f in REQUIRED_FIELDS if not fm.get(f)]
        if missing:
            problems.append(f"{where}: missing {', '.join(missing)}")
        problems.extend(validate_reconciliation(fm, where))

    for doc in sorted(DOCS.glob("*-source-*.md")):
        fm = read_front_matter(doc)
        if not fm or not fm.get("slug"):
            continue
        check(fm, doc.name)
        seen[fm["slug"]] = doc.name
        entries.append((fm, False))

    for stub in load_stubs():
        where = f"country_source_stubs.yaml:{stub.get('slug', '?')}"
        check(stub, where)
        slug = stub.get("slug")
        if slug in seen:
            problems.append(
                f"{where}: slug '{slug}' already documented in {seen[slug]} — "
                f"remove the stub")
            continue
        if slug:
            seen[slug] = where
        entries.append((stub, True))

    return entries, problems


def verdict_chip(verdict: str) -> str:
    label = VERDICT_LABELS.get(verdict, verdict or "—")
    title = VERDICT_DESC.get(verdict, "")
    return (f'<span class="chip chip--{esc(verdict)}" title="{esc(title)}">'
            f'{esc(label)}</span>')


def _bullets(items, heading: str) -> str:
    items = [items] if isinstance(items, str) else list(items or [])
    if not items:
        return ""
    lis = "".join(f"<li>{esc(i)}</li>" for i in items)
    return f'<section><h2>{esc(heading)}</h2><ul class="caveats">{lis}</ul></section>'


def build_candidate_page(fm: dict) -> str:
    """A page for a country we checked but have not built: no data, no curve —
    the source we found, what the check established, and what would have to
    change. Deliberately a different, smaller template so it can never be
    mistaken for a page about a series the gallery holds."""
    verdict = fm.get("verdict", "")
    doc = fm.get("doc", "")
    url = fm.get("source_url")
    name = esc(fm.get("source_name") or "—")
    source = (f'<a class="source-btn" href="{esc(url)}" rel="noopener">{name} ↗</a>'
              if url else f'<p><strong>{name}</strong></p>')
    would = fm.get("would_change")
    would_html = (f'<section><h2>What would change the verdict</h2><p>{esc(would)}</p></section>'
                  if would else "")
    probed = fm.get("probed")
    how = ("endpoints probed from GitHub's runners" if probed is True else
           "desk research only — no endpoint exercised yet" if probed is False else "—")
    return CANDIDATE_TEMPLATE.format(
        theme_href=THEME_HREF,
        css=BASE_CSS,
        country=esc(fm["country"]),
        chip=verdict_chip(verdict),
        verdict_desc=esc(VERDICT_DESC.get(verdict, "")),
        summary=esc(fm.get("summary", "")),
        checked=esc(fm.get("checked", "—")),
        verdict_label=esc(VERDICT_LABELS.get(verdict, verdict)),
        how=esc(how),
        source=source,
        findings=_bullets(fm.get("findings"), "What we found"),
        blockers=_bullets(fm.get("blockers"), "Why it is not on the gallery"),
        would=would_html,
        if_built=_bullets(fm.get("if_built"), "How it would map, if built"),
        doc=(f'<a href="{GH_BLOB}/{esc(doc)}">'
             f'<code>{esc(doc.split("#")[0])}</code></a>'),
    )


def load_candidates() -> list[dict]:
    """Checked-but-not-built countries, if the registry exists."""
    if not CANDIDATES.exists():
        return []
    data = yaml.safe_load(CANDIDATES.read_text(encoding="utf-8")) or {}
    return [c for c in (data.get("candidates") or []) if isinstance(c, dict)]


def collect_candidates(gallery_slugs: set[str]) -> tuple[list[dict], list[str]]:
    problems: list[str] = []
    out: list[dict] = []
    seen: set[str] = set()
    for c in load_candidates():
        where = f"candidate_sources.yaml:{c.get('slug', '?')}"
        missing = [f for f in CANDIDATE_REQUIRED if not c.get(f)]
        if missing:
            problems.append(f"{where}: missing {', '.join(missing)}")
        if c.get("verdict") and c["verdict"] not in VERDICT_LABELS:
            problems.append(f"{where}: unknown verdict '{c['verdict']}' "
                            f"(one of {', '.join(VERDICT_LABELS)})")
        slug = c.get("slug")
        if slug in gallery_slugs:
            problems.append(f"{where}: '{slug}' is on the gallery now — "
                            f"remove the candidate entry")
            continue
        if slug in seen:
            problems.append(f"{where}: duplicate slug")
            continue
        seen.add(slug)
        doc = (c.get("doc") or "").split("#")[0]
        if doc and not (REPO / doc).is_file():
            problems.append(f"{where}: doc '{doc}' does not exist")
        out.append(c)
    return out, problems


def flyer_nav(items: list[dict], kind: str) -> dict:
    """slug -> previous / next navigation for a set of briefs (flyer.nav_html).

    Steps through the brief directory's own order (flyer.index_order) and
    wraps around at the ends; the "pos / total" tells where you are."""
    order = flyer.index_order(items)
    n = len(order)
    if n < 2:
        return {}
    return {item["slug"]: flyer.nav_html(order[i - 1], order[(i + 1) % n], i + 1, n, kind)
            for i, item in enumerate(order)}


def build_regions(peers: list, peer_years: list | None = None,
                  peer_years_80: list | None = None) -> list[dict]:
    """Region briefs + social cards, one per group with a common window.

    Written beside the country briefs (sources/flyer/<slug>.html) so the QR
    on each sheet resolves to the sheet itself. A group without a common
    12-month window is skipped with a warning, never drawn half."""
    items = []
    for slug in region_card.REGION_LABELS:
        try:
            brief, social, info = region_card.build(
                slug, "../../assets/theme.css", peers=peers,
                peer_years=peer_years, peer_years_80=peer_years_80)
        except RuntimeError as exc:
            print(f"  ! region {slug}: {exc}", file=sys.stderr)
            continue
        (OUT_DIR / "flyer" / f"{slug}_social.html").write_text(social, encoding="utf-8")
        ttm = info["figures"].get("ttm") or {}
        latest = info["figures"].get("latest") or {}
        last = ([(latest.get("row") or {}).get("period") or info["t"], latest["share"]]
                if latest.get("share") is not None else None)
        items.append({"html": brief, "country": info["label"], "slug": slug,
                      "share": ttm.get("share"), "delta": ttm.get("delta"),
                      "last": last, "model": region_card.group_curve_members(slug),
                      "head": flyer.verdict(info["label"], info["figures"], info["shift"])[0],
                      "through": mc.period_label(info["t"])})
    try:
        (OUT_DIR / "flyer" / f"{oil_card.SLUG}_social.html").write_text(
            oil_card.build("../../assets/theme.css"), encoding="utf-8")
    except RuntimeError as exc:
        print(f"  ! oil trade card: {exc}", file=sys.stderr)
    # Written once every region brief exists: each one links its neighbours.
    nav = flyer_nav(items, "Region")
    for item in items:
        (OUT_DIR / "flyer" / f"{item['slug']}.html").write_text(
            flyer.with_nav(item.pop("html"), nav.get(item["slug"], "")), encoding="utf-8")
    return items


def redirect_stub(target: str, title: str) -> str:
    """A tiny page that forwards to the gallery's Sources tab (#sources)."""
    t = esc(target)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{esc(title)} · BEV Trajectories</title>\n"
            f"<meta http-equiv=\"refresh\" content=\"0; url={t}\">\n"
            f"<link rel=\"canonical\" href=\"{t}\">\n"
            "<meta name=\"robots\" content=\"noindex\">\n"
            f"<script>location.replace({json.dumps(target)});</script>\n"
            "</head>\n<body>\n"
            f"<p>This overview moved to the gallery: <a href=\"{t}\">Sources</a>.</p>\n"
            "</body>\n</html>\n")


def overview_payload(region_items: list[dict], candidates: list[dict]) -> dict:
    """sources/overview.json: region briefs and checked candidates for #sources."""
    regions = [{"country": r.get("country", ""), "slug": r.get("slug", ""),
                "share": None if r.get("share") is None else round(r["share"], 1),
                "delta": None if r.get("delta") is None else round(r["delta"], 1),
                "head": r.get("head", ""), "through": r.get("through", ""),
                # newest single month of the same member set as the 12-month figure
                "last": None if not r.get("last") else
                        [r["last"][0], round(r["last"][1], 1)],
                # [weight, v1, v2, t0] of every member fit behind the group
                # S-curve; the page evaluates it at schedule.today
                "model": [list(m) for m in (r.get("model") or [])]}
               for r in flyer.index_order(list(region_items))]
    cands = [{"country": c.get("country", ""), "slug": c.get("slug", ""),
              "verdict": c.get("verdict", ""),
              "verdict_label": VERDICT_LABELS.get(c.get("verdict", ""), c.get("verdict", "")),
              "summary": c.get("summary", ""), "checked": str(c.get("checked", ""))}
             for c in sorted(candidates, key=lambda x: x.get("country", ""))]
    return {"regions": regions, "candidates": cands}


def main() -> int:
    check_only = "--check" in sys.argv
    params = load_params()
    entries, problems = collect_entries()
    candidates, cand_problems = collect_candidates(
        {fm.get("slug") for fm, _ in entries})
    problems += cand_problems
    explainers, expl_problems = collect_explainers()
    problems += expl_problems
    taken = {fm.get("slug") for fm, _ in entries} | {c.get("slug") for c in candidates}
    problems += [f"{d}: explainer slug '{fm['slug']}' clashes with a country page"
                 for fm, d in explainers if fm["slug"] in taken | {"index"}]

    if problems:
        print("Front-matter / stub problems:", file=sys.stderr)
        for p in problems:
            print(f"  ! {p}", file=sys.stderr)
        return 1
    if not entries:
        print("No entries found (no front-matter, no stubs).", file=sys.stderr)
        return 1
    if check_only:
        print(f"OK — {len(entries)} valid entries, {len(candidates)} candidates, "
              f"{len(explainers)} explainer page(s).")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    built = []
    peers = flyer_peers(entries, params)
    peer_years = flyer_peer_years(entries, params)
    peer_years_80 = flyer_peer_years(entries, params, level=0.8)
    (OUT_DIR / "flyer").mkdir(exist_ok=True)
    flyer_html: dict[str, str] = {}
    for fm, is_stub in entries:
        page = scope_words.apply(build_page(fm, params, is_stub=is_stub), fm.get("country", ""))
        (OUT_DIR / f"{fm['slug']}.html").write_text(page, encoding="utf-8")
        # Held back until every brief exists, so each can link its neighbours.
        flyer_html[fm["slug"]] = build_flyer_page(fm, params, peers, peer_years=peer_years,
                                                  peer_years_80=peer_years_80)
        (OUT_DIR / "flyer" / f"{fm['slug']}_social.html").write_text(
            build_social_page(fm, params, peers), encoding="utf-8")
        whole = params.get((fm.get("country"), "Whole")) or {}
        # Same rule as the page itself: the directory card shows what we
        # actually hold, falling back to the model's period only if the CSV
        # is missing.
        last_row = latest_csv_row(fm.get("data_file", ""))
        built.append({
            "country": fm.get("country", "Unknown"),
            "slug": fm["slug"],
            "method": fm.get("method", ""),
            "summary": fm.get("summary", ""),
            "latest_period": (last_row or {}).get("period")
                             or whole.get("data_per", "—"),
            "ttm": pct(whole.get("ttm_bev_share")),
            "market": market_summary(fm),
            "is_stub": is_stub,
        })

    # Segment briefs: one per vehicle-class variant (buses, trucks, ...),
    # compared with the countries that hold the same variant.
    segment_cache: dict[str, tuple] = {}
    for fm, is_stub in entries:
        for variant in segment_variants(fm):
            if variant not in segment_cache:
                segment_cache[variant] = (
                    segment_peers(entries, params, variant),
                    segment_peers(entries, params, variant, 0.5),
                    segment_peers(entries, params, variant, 0.8))
            v_peers, v_years, v_years_80 = segment_cache[variant]
            (OUT_DIR / "flyer" / f"{segment_slug(fm['slug'], variant)}.html").write_text(
                build_segment_page(fm, variant, params, v_peers, v_years, v_years_80),
                encoding="utf-8")

    region_items = build_regions(peers, peer_years, peer_years_80)
    brief_items = [flyer_summary(fm, params) for fm, _ in entries]
    nav = flyer_nav(brief_items, "Country")
    for slug, html in flyer_html.items():
        (OUT_DIR / "flyer" / f"{slug}.html").write_text(
            flyer.with_nav(html, nav.get(slug, "")), encoding="utf-8")
    # The brief directory lives in the gallery's Sources tab now (#sources);
    # sources/flyer/index.html only forwards there, so old links keep working.
    (OUT_DIR / "flyer" / "index.html").write_text(
        redirect_stub("../../#sources", "Country briefs"), encoding="utf-8")
    # The gallery's country panel (index.html, #galCountryHub) reads this to
    # put each country's brief and source up front, without loading the pages.
    (OUT_DIR / "briefs.json").write_text(
        json.dumps(briefs_map(entries, brief_items), ensure_ascii=False,
                   indent=1, sort_keys=True),
        encoding="utf-8")

    for c in candidates:
        (OUT_DIR / f"{c['slug']}.html").write_text(build_candidate_page(c),
                                                   encoding="utf-8")

    for fm, doc_name in explainers:
        (OUT_DIR / f"{fm['slug']}.html").write_text(build_explainer_page(fm, doc_name),
                                                   encoding="utf-8")

    # sources/index.html forwards to the Sources tab, which shows every
    # country, the region briefs and the checked candidates in one place.
    (OUT_DIR / "index.html").write_text(
        redirect_stub("../#sources", "Data sources"), encoding="utf-8")
    # What the Sources tab needs that no other feed has: the region briefs
    # (same fields as the old brief directory) and the checked candidates.
    (OUT_DIR / "overview.json").write_text(
        json.dumps(overview_payload(region_items, candidates), ensure_ascii=False,
                   indent=1, sort_keys=True),
        encoding="utf-8")

    # Candidates are deliberately NOT in this map: the gallery has no card for
    # them, and a link from a card must always lead to data we hold.
    # A country → slug map the gallery loads to add "ⓘ Source" links to each
    # country card. Keyed by the country name so index.html can look it up
    # from a card's (variant-stripped) country label.
    slug_map = {b["country"]: b["slug"] for b in built}
    (OUT_DIR / "sources.json").write_text(
        json.dumps(slug_map, ensure_ascii=False, indent=0, sort_keys=True),
        encoding="utf-8")

    # Preview image and address in every page's head, and sitemap.xml.
    page_head.finish(OUT_DIR)

    n_full = sum(1 for b in built if not b["is_stub"])
    print(f"  ✓ {len(built)} pages ({n_full} full, {len(built) - n_full} stub) "
          f"+ {len(region_items)} region briefs "
          f"+ {len(built) + len(region_items)} social cards "
          f"+ {len(candidates)} candidate pages "
          f"+ redirect stubs + sources/overview.json + sources/sources.json + sources/briefs.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
