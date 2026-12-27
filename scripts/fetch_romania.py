#!/usr/bin/env python3
"""
Fetch Romania's new-car registrations from APIA's monthly press release
(Asociația Producătorilor și Importatorilor de Automobile, apia.ro) and put
them on data/Romania.csv. APIA processes the register's data (DGPCI) and is
where ACEA's Romanian figures come from.

What APIA adds to ACEA
----------------------
* The month about two weeks earlier (around the 9th; ACEA: 22nd to 27th).
* The plug-in hybrids. ACEA prints a dash for them and counts them among the
  hybrids; APIA counts plug-in, full and mild hybrids separately. Their sum is
  ACEA's hybrid figure to within a few cars (2025-05 on).

Who writes what
---------------
  no ACEA figure yet   source "APIA": TOTAL, BEV, PHEV, HEV (full + mild) are
                       APIA's counts, DIESEL its one-decimal share x TOTAL. The
                       rest is petrol and LPG together (APIA's petrol share
                       includes LPG); PETROL / OTHERS split it like ACEA's
                       last three months. Flagged "provisional".
  ACEA has the month   source "ACEA / APIA": everything is ACEA's count, except
                       that PHEV is APIA's and HEV is ACEA's hybrids less PHEV

Whichever fetcher runs second does the merge: this script on rows ACEA wrote,
scripts/fetch_acea.py (split_plugins) on its own new rows through plugins().
APIA's TOTAL is about 1 % below ACEA's: it moves cars that the register books
as passenger cars but that serve as commercial vehicles, nearly all diesel.

From cumulative tables to months
--------------------------------
The release prints registrations since January, this year and last. A month is
the difference of two releases; January is the figure itself. So every release
is kept in data/raw/romania/apia.csv, one row per release, and all months are
derived from it. Two prints exist of every month: the release of that year and
the comparison column a year later. The later one is used (APIA corrects its
own figures), once both months of the difference are there.

What APIA gets wrong now and then, and what happens then:
* "Total" is not the sum of the brands above it (2026-09: the month's figure
  stands in the cumulative column). The brands' sum is used if it fits the
  printed change; otherwise the release is refused.
* A cumulative figure is corrected between two releases (2026-11: about 1,060
  cars moved from plug-in to full hybrid), so the difference is not the month.
  Told by the month's own share in the text; the month is then share x TOTAL.

Usage
-----
  python scripts/fetch_romania.py                  # last month, and any gap
  python scripts/fetch_romania.py --period 2026-10 # read one release again
  python scripts/fetch_romania.py --rebuild        # CSV from the store, offline
  python scripts/fetch_romania.py --from-dir DIR   # DIR/YYYY-MM.pdf, offline

Docs: docs/architecture/68-source-romania.md.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "Romania.csv"
STORE = ROOT / "data" / "raw" / "romania" / "apia.csv"
LIST_URL = "https://www.apia.ro/comunicate-de-presa/comunicate-de-presa-lunare-{year}"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"}
SOURCE, MERGED = "APIA", "ACEA / APIA"
FIRST = "2022-01"            # first month of the first release's comparison column
MONTHS = ("ianuarie februarie martie aprilie mai iunie iulie august septembrie "
          "octombrie noiembrie decembrie").split()
KINDS = ("bev", "phev", "fhev", "mhev")     # order of the tables in the release
FIELDS = ["release", "published", "total",
          *KINDS, *(f"{k}_prior" for k in KINDS),
          "phev_month", "phev_month_prior",
          *(f"share_{k}" for k in (*KINDS, "petrol", "diesel")), "url", "note"]


class ParseError(ValueError):
    """The release cannot be read safely; nothing is written from it."""


# ── reading a release ──────────────────────────────────────────────────────

def plain(s: str) -> str:
    """Without diacritics, dashes unified, one space: 'Mărci – ELECTRICE' ->
    'Marci - ELECTRICE'."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[ \t\u00a0]+", " ", s.replace("–", "-").replace("—", "-"))


def number(s: str) -> float:
    return float(s.replace("%", "").replace("+", "").replace(",", "."))


def pdf_text(data: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    if not HEAD.search(plain(text)) and shutil.which("pdftotext"):
        # pdfplumber loses the tables of three 2023 releases (April, August, October).
        text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=data, check=True,
                              capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
    return text


HEAD = re.compile(r"Top (?:5 )?Marci - (?:ELECTRICE|PLUG-IN HYBRID|FULL HYBRID|MILD HYBRID)", re.I)
PCT = r"[-+]?[\d.,]+ ?%"
TOTAL = re.compile(rf"\bTotal (\d+) (\d+) ({PCT})", re.I)
TOTAL_2023 = re.compile(rf"\bTOTAL (\d+) (\d+) {PCT} (\d+) (\d+) ({PCT})")
BRAND = re.compile(r"(?:[A-Z][A-Z\-. ]*[A-Z]|Alte [Mm]arci) (\d+) (?:\d+|-)(?: ?[-+]?[\d.,]+ ?%| -)?$")
SPLIT_MONTHS = 3             # months of ACEA behind the petrol / LPG split of a provisional row
BRANDS = 6                   # five brands and "Alte Mărci"


def checked_total(kind: str, block: str, m: re.Match) -> tuple[int, int, str]:
    """(this year, last year, note) of one table, with "Total" checked against
    the brand lines where the layout has them on lines of their own."""
    now, before, change = int(m.group(1)), int(m.group(2)), number(m.group(3))
    brands = [int(b.group(1)) for line in block[:m.start()].split("\n")
              if (b := BRAND.search(line.strip()))]
    if len(brands) != BRANDS or abs(sum(brands) - now) <= 5:
        return now, before, ""
    fits = [v for v in (now, sum(brands)) if abs((v / before - 1) * 100 - change) <= 1.0]
    if len(fits) != 1:
        raise ParseError(f"{kind}: Total {now}, brands add up to {sum(brands)}, printed change {change} %")
    return fits[0], before, (f"{kind}: Total printed as {now}, brands add up to {sum(brands)}"
                             if fits[0] != now else "")


def share(text: str, *patterns: str) -> str:
    for p in patterns:
        m = re.search(p, text, re.I | re.S)
        if m:
            return str(number(m.group(1)))
    return ""


def parse_release(text: str, period: str) -> dict:
    """One store row from the text of the release for `period`."""
    t = "\n".join(plain(line).strip() for line in text.split("\n"))
    flat = t.replace("\n", " ")
    year, month = int(period[:4]), int(period[5:])
    rec = {f: "" for f in FIELDS}
    rec["release"] = period

    m = re.search(rf"\b(\d{{1,2}}) ({'|'.join(MONTHS)}) (20\d\d)\b", flat[:600], re.I)
    if m:
        rec["published"] = f"{m.group(3)}-{MONTHS.index(m.group(2).lower()) + 1:02d}-{int(m.group(1)):02d}"
        ahead = (int(m.group(3)) - year) * 12 + int(rec["published"][5:7]) - month
        if ahead not in (1, 2):
            raise ParseError(f"release dated {rec['published']} is not the one for {period}")
    if not re.search(rf"\b{MONTHS[month - 1]}\b", flat[:4000], re.I):
        raise ParseError(f"{MONTHS[month - 1]} is not named in the release")

    m = re.search(r"volum (?:total )?de ([\d. ]+?) ?(?:de )?unit", flat, re.I)
    if not m:
        raise ParseError("no total ('un volum de N unități')")
    total = int(re.sub(r"\D", "", m.group(1)))
    rec["total"] = str(total)

    heads = list(HEAD.finditer(t))
    if not heads:
        raise ParseError("no table 'Top Mărci - ELECTRICE'")
    tail = t[heads[0].start():]
    wide = TOTAL_2023.findall(tail)
    notes = []
    if wide:                                     # 2023: month and year to date
        for kind, (_, _, now, before, _) in zip(KINDS, wide[:3]):
            rec[kind], rec[f"{kind}_prior"] = now, before
        rec["phev_month"], rec["phev_month_prior"] = wide[1][0], wide[1][1]
    else:
        found = list(TOTAL.finditer(tail))[:len(heads)]
        if len(found) < 3 or len(found) != len(heads):
            raise ParseError(f"{len(heads)} table headings, {len(found)} totals")
        start = 0
        for kind, m in zip(KINDS, found):
            now, before, note = checked_total(kind, tail[start:m.end()], _shift(m, start))
            start = m.end()
            rec[kind], rec[f"{kind}_prior"] = str(now), str(before)
            if note:
                notes.append(note)

    for kind, word in (("mhev", r"mild-hy?i?brid \(MHEV\)"), ("fhev", r"full-hy?i?brid \(FHEV\)"),
                       ("phev", r"plug-in hy?i?brid \(PHEV\)"), ("bev", r"pur electrice \(BEV\)")):
        rec[f"share_{kind}"] = share(flat, word + r".{0,90}?cota de piata de ([\d.,]+) ?%")
    if not rec["share_phev"]:
        rec["share_phev"] = share(flat, r"plug-in hy?i?brid detin o cota de piata de ([\d.,]+) ?%")
    m = re.search(r"motorizarile pe benzina\*?.{0,120}?pondere de ([\d.,]+) ?%.{0,140}?motorina"
                  r".{0,120}?pondere de ([\d.,]+) ?%", flat, re.I)
    if m:
        rec["share_petrol"], rec["share_diesel"] = (str(number(x)) for x in m.groups())
    rec["note"] = "; ".join(notes)
    validate(rec)
    return rec


class _shift:
    """A match seen from the start of a slice of the text."""

    def __init__(self, m: re.Match, by: int):
        self._m, self._by = m, by

    def group(self, i):
        return self._m.group(i)

    def start(self):
        return self._m.start() - self._by


def validate(rec: dict) -> None:
    total = int(rec["total"])
    if not 3000 <= total <= 60000:
        raise ParseError(f"TOTAL {total} is no month of Romania")
    known = [float(rec[f"share_{k}"]) for k in (*KINDS, "petrol", "diesel") if rec[f"share_{k}"]]
    if sum(known) > 100.6:
        raise ParseError(f"shares add up to {sum(known):.1f} %")
    if rec["phev_month"] and int(rec["phev_month"]) > int(rec["phev"]):
        raise ParseError("the month's plug-ins exceed the year's")


# ── the store and the months in it ─────────────────────────────────────────

def load_store(path: Path = STORE) -> dict[str, dict]:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {r["release"]: r for r in csv.DictReader(f)}


def save_store(store: dict[str, dict], path: Path = STORE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(store[k] for k in sorted(store))


def _before(period: str) -> str:
    return f"{period[:4]}-{int(period[5:]) - 1:02d}"


def _step(store: dict, release: str, field: str) -> int | None:
    """The month of `release` out of a cumulative column."""
    now = store.get(release, {}).get(field)
    if not now:
        return None
    if release.endswith("-01"):
        return int(now)
    before = store.get(_before(release), {}).get(field)
    return int(now) - int(before) if before else None


def month_counts(store: dict, period: str) -> dict:
    """APIA's figures of one month: {"TOTAL", "BEV", "PHEV", "FHEV", "MHEV",
    "how"}; a figure that cannot be derived is None."""
    rec = store.get(period, {})
    later = f"{int(period[:4]) + 1}{period[4:]}"
    out = {"TOTAL": int(rec["total"]) if rec.get("total") else None, "how": {}}
    for kind in KINDS:
        k = kind.upper()
        first = _step(store, period, kind)
        if kind == "phev" and rec.get("phev_month"):
            first = int(rec["phev_month"])
        printed = rec.get(f"share_{kind}")
        if first is not None and printed and out["TOTAL"]:
            # "17" stands for 16.5 to 17.5, "15.1" for 15.05 to 15.15.
            half = 0.05 if "." in printed.rstrip("0").rstrip(".") else 0.5
            if abs(first / out["TOTAL"] * 100 - float(printed)) > half + 0.3:
                out["how"][k] = (f"{float(printed):g} % of APIA's {out['TOTAL']} cars: its cumulative "
                                 "table was corrected in that release")
                first = round(float(printed) / 100 * out["TOTAL"])
        second = _step(store, later, f"{kind}_prior")
        if kind == "phev" and store.get(later, {}).get("phev_month_prior"):
            second = int(store[later]["phev_month_prior"])
        # The later print, unless a correction inside that column broke it.
        if second is not None and second >= 0 and (
                first is None or abs(second - first) <= max(30, 0.35 * first)):
            out[k] = second
            out["how"][k] = f"APIA's count as printed a year later (release {later})"
        else:
            out[k] = first
            out["how"].setdefault(k, f"APIA's count (release {period})")
    return out


def plugins(period: str, store: dict | None = None) -> tuple[int, str] | None:
    """(PHEV, where from) for scripts/fetch_acea.py; None if APIA has none."""
    c = month_counts(load_store() if store is None else store, period)
    return (c["PHEV"], c["how"]["PHEV"]) if c["PHEV"] and c["PHEV"] > 0 else None


# ── rows of data/Romania.csv ───────────────────────────────────────────────

def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def merge_note(hybrids: float, how: str) -> str:
    return f"PHEV: {how}; HEV = ACEA's hybrids ({hybrids:.0f}), which include plug-ins, less PHEV"


def acea_row(old: dict, counts: dict) -> dict | None:
    """ACEA's row with the plug-ins taken out of its hybrids."""
    both = _num(old.get("PHEV")) + _num(old.get("HEV"))
    phev = counts["PHEV"]
    if not phev or not 0 < phev < both:
        return None
    # What the note says beyond the split stays (ACEA's address, a derivation).
    rest = [s for s in (old.get("notes") or "").split("; ")
            if s and not s.startswith(("PHEV", "HEV = "))]
    note = merge_note(both, counts["how"]["PHEV"])
    return {**old, "source": MERGED, "PHEV": float(phev), "HEV": both - phev,
            "notes": "; ".join([note, *rest])}


def apia_row(period: str, rec: dict, counts: dict, header: list[str],
             before: list[dict]) -> dict | None:
    """A month ACEA has not published yet. `before`: the CSV's rows."""
    if None in (counts[k] for k in ("TOTAL", "BEV", "PHEV", "FHEV", "MHEV")):
        return None
    total = counts["TOTAL"]
    row = {h: "" for h in header}
    row.update(period=period, time_interval="monthly", variant="Whole", source=SOURCE,
               BEV=float(counts["BEV"]), PHEV=float(counts["PHEV"]),
               HEV=float(counts["FHEV"] + counts["MHEV"]), TOTAL=float(total))
    note = "provisional until ACEA's count: "
    rest = total - row["BEV"] - row["PHEV"] - row["HEV"]
    base = sorted((r for r in before if r["period"] < period and r["source"] in ("ACEA", MERGED)
                   and _num(r.get("PETROL")) > 0), key=lambda r: r["period"])[-SPLIT_MONTHS:]
    if rec.get("share_diesel") and base:
        row["DIESEL"] = float(round(float(rec["share_diesel"]) / 100 * total))
        rest -= row["DIESEL"]
        petrol, lpg = (sum(_num(r[k]) for r in base) for k in ("PETROL", "OTHERS"))
        row["PETROL"] = float(round(rest * petrol / (petrol + lpg)))
        row["OTHERS"] = rest - row["PETROL"]
        note += ("DIESEL is APIA's one-decimal share; it counts petrol and LPG together, "
                 f"split here like {base[0]['period']} to {base[-1]['period']}")
    else:
        note += "APIA's text gives no diesel share"
    if rest < 0:
        raise ParseError(f"{period}: the fuels exceed TOTAL by {-rest:.0f}")
    row["notes"] = f"{note}; {rec['url']}"
    return row


def _text(v) -> str:
    return "" if v is None else str(v)


def _same(old: dict, new: dict, header: list[str]) -> bool:
    for h in header:
        a, b = old.get(h, ""), new.get(h, "")
        if a == _text(b):
            continue
        try:
            if a == "" or b in ("", None) or abs(float(a) - float(b)) > 1e-6:
                return False
        except (TypeError, ValueError):
            return False
    return True


def update_csv(store: dict, path: Path = CSV_PATH, force: bool = False, dry_run: bool = False) -> list[str]:
    """Line-level upsert of every month APIA has. Returns the changed periods."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    header = next(csv.reader([lines[0]]))
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"

    def line_of(row: dict) -> str:
        buf = io.StringIO()
        csv.writer(buf, lineterminator=eol).writerow([_text(row.get(h, "")) for h in header])
        return buf.getvalue()

    rows = [dict(zip(header, r)) for r in csv.reader(lines[1:])]
    whole = [r for r in rows if r["variant"] == "Whole"]
    changed, seen, out = [], set(), [lines[0]]
    for line, old in zip(lines[1:], rows, strict=True):
        p = old["period"]
        if old["variant"] == "Whole":
            seen.add(p)
            if p >= FIRST:
                counts, new = month_counts(store, p), None
                if old["source"] in ("ACEA", MERGED):
                    new = acea_row(old, counts)
                elif old["source"] == SOURCE and p in store:
                    new = apia_row(p, store[p], counts, header, whole)
                elif not force and old["source"] != SOURCE:
                    print(f"  {p}: source {old['source']!r} is not ours, left alone")
                if new and not _same(old, new, header):
                    line = line_of(new)
                    changed.append(p)
        out.append(line)
    if not out[-1].endswith("\n"):
        out[-1] += eol
    newest = max(seen)
    for p in sorted(store):
        if p > newest and (row := apia_row(p, store[p], month_counts(store, p), header, whole)):
            out.append(line_of(row))
            changed.append(p)
    if changed and not dry_run:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("".join(out))
    return changed


def cross_check(store: dict, path: Path = CSV_PATH) -> list[str]:
    """APIA's three hybrid counts against ACEA's one, from 2025-05."""
    out = []
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["source"] != MERGED or r["period"] not in store:
                continue
            c = month_counts(store, r["period"])
            if None in (c["PHEV"], c["FHEV"], c["MHEV"]) or not store[r["period"]].get("share_mhev"):
                continue
            ours, theirs = c["PHEV"] + c["FHEV"] + c["MHEV"], _num(r["PHEV"]) + _num(r["HEV"])
            if abs(ours - theirs) > max(60, 0.015 * theirs):
                out.append(f"{r['period']}: APIA's hybrids {ours}, ACEA's {theirs:.0f}")
    return out


# ── the web site ───────────────────────────────────────────────────────────

def session():
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    s = requests.Session()
    s.headers.update(UA)
    # apia.ro resets a connection now and then; the next attempt works.
    s.mount("https://", HTTPAdapter(max_retries=Retry(
        total=6, connect=6, read=6, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))))
    return s


def release_links(page: str) -> dict[str, str]:
    """{YYYY-MM: address} from a yearly list of releases."""
    out = {}
    for href in re.findall(r'href="([^"]+\.pdf)\s*"', page, re.I):
        url = urllib.parse.unquote(html.unescape(href)).strip()
        name = plain(url.rsplit("/", 1)[1]).lower()
        m = re.search(rf"piata-auto-+({'|'.join(MONTHS)})-(20\d\d)", name)
        if m:
            period = f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}"
            out.setdefault(period, urllib.parse.quote(url, safe=":/,()"))
    return out


def last_month(today: dt.date) -> str:
    y, m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return f"{y}-{m:02d}"


def wanted(store: dict, target: str) -> list[str]:
    """The target and every release missing since the last stored one."""
    if not store:
        return [target]
    y, m = map(int, max(store).split("-"))
    out = []
    while (y, m) < tuple(map(int, target.split("-"))):
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
        out.append(f"{y}-{m:02d}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--period", help="read the release of one month (again)")
    ap.add_argument("--from-dir", type=Path, help="DIR/YYYY-MM.pdf instead of the web site")
    ap.add_argument("--rebuild", action="store_true", help="write the CSV from the store, no download")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT"))
    args = ap.parse_args()
    store = load_store()
    target = args.period or last_month(dt.date.today())
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", target):
        raise SystemExit(f"--period {target}: YYYY-MM expected")

    periods = [] if args.rebuild else [args.period] if args.period else wanted(store, target)
    failed = []
    if args.from_dir:
        files = {p.stem: p for p in sorted(args.from_dir.glob("20??-??.pdf"))}
        periods = [args.period] if args.period else list(files)
        get = lambda p: (files[p].read_bytes(), "")                                 # noqa: E731
    elif periods:
        web, links = session(), {}
        for year in sorted({p[:4] for p in periods}):
            r = web.get(LIST_URL.format(year=year), timeout=40)
            if r.status_code == 404:             # the page of a new year appears with its first release
                continue
            r.raise_for_status()
            links.update(release_links(r.text))
        missing = [p for p in periods if p not in links]
        if missing:
            print(f"Not published yet: {', '.join(missing)}")
        periods = [p for p in periods if p in links]

        def get(p):
            r = web.get(links[p], timeout=60)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ParseError(f"{links[p]} is not a PDF")
            return r.content, links[p]

    for p in periods:
        try:
            data, url = get(p)
            rec = parse_release(pdf_text(data), p)
        except ParseError as e:
            print(f"::error title=APIA {p} not read::{e}")
            failed.append(p)
            continue
        rec["url"] = url or store.get(p, {}).get("url", "")
        store[p] = rec
        c = month_counts(store, p)
        print(f"{p}: published {rec['published'] or '?'}, TOTAL {rec['total']}, "
              + ", ".join(f"{k} {c[k]}" for k in ("BEV", "PHEV", "FHEV", "MHEV"))
              + (f" ({rec['note']})" if rec["note"] else ""))
    changed = update_csv(store, dry_run=args.dry_run)
    if periods and not args.dry_run:
        save_store(store)
    print(f"data/Romania.csv: {len(changed)} rows changed {changed[-6:]}")
    for line in cross_check(store):
        print(f"::warning title=Romania hybrids::{line}")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n"
                    f"changed_variants={'[\"Whole\"]' if changed else '[]'}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
