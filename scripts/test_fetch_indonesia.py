#!/usr/bin/env python3
"""Regression tests for scripts/fetch_indonesia.py (no network).

Run:  python scripts/test_fetch_indonesia.py

Also covers Jan-Okt 2026 layout drift (origin-text overflow into the
January band, parenthetical negatives, EV as a BEV synonym, and the
rightward shift of PU/TRUCK category labels) without committing the
copyrighted source PDF.

Focus: the 0-vs-empty writer defect (#438). `fuels.get(f, 0)` used to
default every FUEL_KEY to 0 regardless of whether the PDF's fuel table ever
listed that category for the section/variant, so "no BEV row this month"
and "no fuel-type table at all" were both written as BEV=0 — indistinguishable
from a genuine reported zero. These tests pin:
  * a PDF with no FUEL column anywhere aborts before any CSV write
    (validate()'s existing "nothing to parse" exit);
  * a variant whose fuel table never lists a given category (e.g. no HEV
    model row anywhere in the PDF) writes that cell empty, not 0;
  * a category that *is* listed, with 0 units some months and >0 in others,
    writes a real "0" for the zero months (a reported zero stays a zero);
  * OTHERS is always written as a number (0 included) since it is our own
    catch-all bucket, not a category the PDF can omit.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_indonesia as fi  # noqa: E402


def months_dict(*month_fuel_pairs):
    """{month: {fuel: units}} from (month, fuel, units) triples."""
    out = defaultdict(lambda: defaultdict(int))
    for mi, fuel, v in month_fuel_pairs:
        out[mi][fuel] += v
    return out


def test_no_fuel_table_aborts_before_any_write():
    """validate() must reject a PDF whose sheets never carry a FUEL column
    before build_series/upsert_csv ever run — the proposed fix's item 1."""
    parsed = fi.ParsedPdf()
    parsed.coverage = (2, 2026)
    parsed.sections_without_fuel_column = 7   # every sheet title matched, none had FUEL
    # parsed.sections stays empty: no section ever got a fuel column
    try:
        fi.validate(parsed)
    except SystemExit as e:
        assert "no BEV/PHEV/HEV/petrol/diesel split" in str(e)
        assert "nothing to parse" in str(e)
    else:
        raise AssertionError("a PDF with no FUEL column anywhere must abort")


def test_partial_section_missing_fuel_column_also_aborts():
    """If some sections parsed a fuel column and others did not, the
    mixed-edition case must still fail loudly rather than silently write 0s
    for the sections that lack a column (defense in depth beyond the
    all-sections check above)."""
    parsed = fi.ParsedPdf()
    parsed.coverage = (1, 2026)
    parsed.sections_without_fuel_column = 1
    # SEDAN parsed fine; 4X2/4X4/BUS/PU_TRUCK/DOUBLE_CABIN/LCGC never
    # entered parsed.sections because process_region bailed early for them.
    parsed.sections["SEDAN"][1]["PETROL"] = 100
    parsed.printed["SEDAN"] = [100] + [0] * 11
    try:
        fi.validate(parsed)
    except SystemExit:
        pass
    else:
        raise AssertionError("missing sections must abort, not default to 0")


def _make_parsed_with_categories():
    """A minimal ParsedPdf: 2 covered months, Whole built from SEDAN alone.
    SEDAN's fuel table lists PETROL and BEV (BEV is 0 in month 1, >0 in
    month 2) but never lists HEV/PHEV/DIESEL — those never had a model row."""
    parsed = fi.ParsedPdf()
    parsed.coverage = (2, 2026)
    parsed.sections["SEDAN"] = months_dict((1, "PETROL", 500), (2, "PETROL", 400),
                                            (2, "BEV", 10))
    # BEV had a model row in both months (0 units in month 1), so it is
    # "present" even though month 1's contribution rounds to nothing above.
    parsed.fuel_categories["SEDAN"] = {"PETROL", "BEV"}
    for k in ("4X2", "4X4", "LCGC", "BUS", "PU_TRUCK", "DOUBLE_CABIN"):
        parsed.sections[k] = defaultdict(lambda: defaultdict(int))
        parsed.fuel_categories[k] = set()
    return parsed


def test_missing_category_written_empty_present_category_written_zero():
    parsed = _make_parsed_with_categories()
    series = fi.build_series(parsed)
    variant, months, categories = series[""]
    assert variant == "Whole"
    assert categories == {"PETROL", "BEV"}

    with TemporaryDirectory() as d:
        path = Path(d) / "Indonesia.csv"
        changes = fi.upsert_csv(path, variant, months, categories, 2026, "GAIKINDO",
                                 "Wholesales Jan-Feb 2026", force=False)
        assert [p for p, _ in changes] == ["2026-01", "2026-02"]
        import csv
        with open(path, newline="") as f:
            rows = {r["period"]: r for r in csv.DictReader(f)}
        jan, feb = rows["2026-01"], rows["2026-02"]
        # PETROL was in the table every month -> real numbers, including the
        # reported zero for BEV in January.
        assert jan["PETROL"] == "500" and jan["BEV"] == "0"
        assert feb["PETROL"] == "400" and feb["BEV"] == "10"
        # HEV/PHEV/DIESEL never appeared in SEDAN's fuel table -> empty, not "0"
        for f in ("HEV", "PHEV", "DIESEL"):
            assert jan[f] == "" and feb[f] == "", (f, jan[f], feb[f])
        # OTHERS is our own catch-all: always a number even with no row at all
        assert jan["OTHERS"] == "0" and feb["OTHERS"] == "0"
        assert jan["TOTAL"] == "500" and feb["TOTAL"] == "410"


def test_empty_to_zero_transition_is_an_update_not_noop():
    """A later PDF edition that finally lists a previously-missing category
    (empty -> a real number, possibly 0) must register as a change, so a
    --force or natural revision run actually rewrites the cell."""
    with TemporaryDirectory() as d:
        path = Path(d) / "Indonesia.csv"
        header = ",".join(fi.CSV_COLUMNS) + "\n"
        old_row = "2026-01,monthly,Whole,GAIKINDO,0,0,,500,0,0,500,Wholesales Jan 2026\n"
        path.write_text(header + old_row, encoding="utf-8")
        months = months_dict((1, "PETROL", 500), (1, "HEV", 3))
        changes = fi.upsert_csv(path, "Whole", months, {"PETROL", "HEV"}, 2026,
                                 "GAIKINDO", "Wholesales Jan 2026", force=False)
        assert changes == [("2026-01", "updated")]


def test_parse_cell_ignores_origin_overflow():
    """'South Korea' can sit inside the January band on the 2-page layout."""
    assert fi.parse_cell(["Korea", "2"]) == 2
    assert fi.parse_cell(["Korea", "-"]) == 0
    assert fi.parse_cell(["Korea"]) == 0
    # split numbers still reassemble
    assert fi.parse_cell(["3", "80"]) == 380
    assert fi.parse_cell(["1", ".044"]) == 1044
    assert fi.parse_cell(["-"]) == 0
    assert fi.parse_cell([]) == 0


def test_parse_cell_parenthetical_negative():
    """GAIKINDO writes returns/adjustments as '( 1)' or '(1)'."""
    assert fi.parse_cell(["(", "1)"]) == -1
    assert fi.parse_cell(["(", "1", ")"]) == -1
    assert fi.parse_cell(["(12)"]) == -12
    assert fi.parse_cell(["-1"]) == -1           # single-list layout
    # cell_or_zero must not treat -1 as missing
    assert fi.cell_or_zero(-1) == -1
    assert fi.cell_or_zero(None) == 0
    assert fi.cell_or_zero(0) == 0


def test_ev_fuel_token_maps_to_bev():
    """Mazda 6e (and similar) print EV in the FUEL column, not BEV."""
    assert fi.FUEL_COLUMN["EV"] == "BEV"
    assert fi.FUEL_COLUMN["BEV"] == "BEV"


def _row(top, *pairs):
    """pairs: (text, x0) — enough for pu_label_x_max / pu_segment_label."""
    words = [{"text": t, "x0": x, "x1": x + 4, "top": top} for t, x in pairs]
    return {"top": top, "words": words, "text": " ".join(t for t, _ in pairs)}


def test_pu_label_x_max_reads_brand_header():
    """Cutoff follows the BRAND header so both layouts share one rule."""
    # Jan-Okt 2026 two-page positions (measured)
    new_layout = [_row(10, ("CATEGORY", 209.1), ("BRAND", 250.6), ("MODEL/TYPE", 291.2))]
    assert fi.pu_label_x_max(new_layout) == 250.6
    # Pre-Okt 3-page layout as documented: labels at x0 < 190, so BRAND
    # starts at or right of 190. A typical gap: CATEGORY then BRAND at 200.
    old_layout = [_row(10, ("CATEGORY", 160.0), ("BRAND", 200.0), ("MODEL/TYPE", 240.0))]
    assert fi.pu_label_x_max(old_layout) == 200.0
    assert fi.pu_label_x_max([]) == fi.PU_LABEL_X_MAX == 240


def test_pu_segment_label_new_layout_coordinates():
    """Jan-Okt 2026: label starts ~197 (past the old 190 cutoff); MERCEDES
    sits slightly left of the BRAND header and must not enter the label."""
    rows = [
        _row(10, ("CATEGORY", 209.1), ("BRAND", 250.6)),
        _row(20, ("PICK", 196.6), ("UP", 200.4), ("GVW", 219.2),
             ("<", 223.2), ("5", 224.7), ("Ton", 225.9),
             ("DAIHATSU", 249.4)),
        _row(30, ("TRUCK", 197.1), ("GVW", 218.4), ("5", 222.5),
             ("-", 223.7), ("10", 224.7), ("Ton", 226.6),
             ("MERCEDES", 245.6)),
    ]
    xmax = fi.pu_label_x_max(rows)
    pick = fi.pu_segment_label(rows, 15, 25, xmax)
    truck = fi.pu_segment_label(rows, 25, 35, xmax)
    assert pick == "PICK UP GVW < 5 Ton"
    assert truck == "TRUCK GVW 5 - 10 Ton"
    assert "DAIHATSU" not in pick and "MERCEDES" not in truck
    # the old hardcoded 190 cutoff would have missed both labels
    assert fi.pu_segment_label(rows, 15, 25, 190) == ""


def test_pu_segment_label_old_layout_coordinates():
    """3-page layout as the previous cutoff assumed: label words at
    x0 < 190, brand column from x=200. A cutoff of 240 would have
    swallowed the brand; the header-derived edge plus the token filter
    must not."""
    rows = [
        _row(10, ("CATEGORY", 160.0), ("BRAND", 200.0)),
        _row(20, ("PICK", 150.0), ("UP", 158.0), ("GVW", 170.0),
             ("<", 178.0), ("5", 182.0), ("Ton", 186.0),
             ("DAIHATSU", 205.0)),
        _row(30, ("TRUCK", 152.0), ("GVW", 168.0), ("5", 176.0),
             ("-", 180.0), ("10", 184.0), ("Ton", 188.0),
             ("HINO", 205.0)),
        # a brand that starts *left* of a naive 240 fallback
        _row(40, ("GVW", 168.0), (">", 176.0), ("24", 180.0),
             ("Ton", 186.0), ("TOYOTA", 202.0)),
    ]
    xmax = fi.pu_label_x_max(rows)
    assert xmax == 200.0
    assert fi.pu_segment_label(rows, 15, 25, xmax) == "PICK UP GVW < 5 Ton"
    assert fi.pu_segment_label(rows, 25, 35, xmax) == "TRUCK GVW 5 - 10 Ton"
    assert fi.pu_segment_label(rows, 35, 45, xmax) == "GVW > 24 Ton"
    # 240 would still be safe here only because of the token filter
    assert "TOYOTA" not in fi.pu_segment_label(rows, 35, 45, 240)
    assert "DAIHATSU" not in fi.pu_segment_label(rows, 15, 25, 240)


def test_looks_like_title_keeps_titles_drops_data_rows():
    # Diagnostic filter for "no sheet titles found": titles/headers in,
    # figure rows out (so the log never carries the PDF's numbers).
    assert fi.looks_like_title("SEDAN TYPE SALES `JAN-NOV 2026")
    assert fi.looks_like_title("Wholesales 2026")
    assert fi.looks_like_title("MODEL CC FUEL PS/HP SEATER SPEED DOOR WHEELS JAN FEB MAR")
    assert not fi.looks_like_title("AVANZA 1.5 G CVT 1496 G 106 7 5 4 4X2 1 234 1 456 1 789 2 001 1 876")
    assert not fi.looks_like_title("ROW WITHOUT ANY KEYWORD")
    # A bus row with few sales passes the digit cap, so the printed text is
    # always masked: the shape stays readable, no figure reaches the log.
    assert fi.looks_like_title("HINO BUS 5 2 1")
    assert fi.mask_figures("HINO BUS 5 2 1") == "HINO BUS # # #"
    assert fi.mask_figures("SEDAN TYPE SALES `JAN-NOV 2026") == "SEDAN TYPE SALES `JAN-NOV #"
    assert fi.mask_figures("4X2 TYPE SALES") == "#X# TYPE SALES"


# ---------------------------------------------- single-list layout (Jan-Nov 2026)
# All figures below are made up; only the column positions follow the source.

MONTH_X = [563.0 + 8.7 * i for i in range(12)]


def _line(top, *cells):
    """Row from (text, centre-x) cells; words are 1 pt per character wide."""
    words = [{"text": t, "x0": x - len(t) / 2, "x1": x + len(t) / 2, "top": top}
             for t, x in cells]
    words.sort(key=lambda w: w["x0"])
    return {"top": top, "words": words, "text": " ".join(w["text"] for w in words)}


def _months(vals):
    return [(str(v), x) for v, x in zip(vals, MONTH_X)]


def _header(top=40.0):
    return [_line(top - 1.5, ("NO", 141), ("CATEGORY", 161), ("BRAND", 218)),
            _line(top, ("FUEL", 303), *zip(fi.MONTH_NAMES, MONTH_X))]


# number, label, model rows [(fuel, [Jan, Feb])], section total printed after it
FLAT_BLOCKS = [
    ("1 SEDAN TYPE CC", [("G", [5, 6]), ("BEV", [1, "-1"])], "SEDAN TYPE"),
    ("2 4X2 TYPE CC", [("G", [70, 80]), ("HEV", [7, 8]), ("PHEV", [0, 0])], "4X2 TYPE"),
    ("3 4X4 TYPE CC", [("D", [9, 9])], "4X4 TYPE"),
    ("4 BUS GVW 5 - 10 Ton", [("D", [3, 2])], "BUS"),
    ("5 PICK UP GVW < 5 Ton", [("G", [20, 21])], "PICK UP"),
    ("6 TRUCK GVW 5 - 10 Ton", [("D", [30, 31])], None),
    ("7 TRUCK GVW > 24 Ton", [("GAS", [0, 4])], "TRUCK"),
    ("8 DOUBLE CABIN 4X2 / 4X4", [("D", [11, 12])], "DOUBLE CABIN 4X2 / 4X4"),
    ("9 AFFORDABLE ENERGY SAVING CARS 4X2", [("G", [40, 41])],
     "AFFORDABLE ENERGY SAVING CARS 4X2"),
]


def _flat_pages(blocks=FLAT_BLOCKS, break_in=2, year=2026):
    """Two pages; the page break falls inside block number `break_in`."""
    pages, rows, top = [], [_line(30.0, ("Wholesales", 145), (str(year), 160))], 44.0
    rows += _header()
    sums = {"PASSENGER CAR": [0, 0], "COMMERCIAL VEHICLE": [0, 0]}
    sec = [0, 0]

    def add(*cells):
        nonlocal top
        rows.append(_line(top, *cells))
        top += 3.3

    def label_cells(text):
        # number and label sit left of the BRAND column, one after the other
        out, x = [], 140.0
        for word in text.split():
            out.append((word, x + len(word) / 2))
            x += len(word) + 0.6
        return out

    for bi, (label, models, section) in enumerate(blocks, 1):
        tot = [0, 0]
        for ri, (fuel, vals) in enumerate(models):
            if bi == break_in and ri == 1:
                pages.append(rows)
                rows, top = _header(), 44.0
            head = label_cells(label) if ri == 0 else []
            add(*head, ("X1", 240), (fuel, 303), *_months(vals),
                ("0.48%", 663.5), ("1,234", 699))
            tot = [a + int(b) for a, b in zip(tot, vals)]
        add(("TOTAL", 162), *_months(tot))
        add(("100%", 663.5), ("5%", 681), ("99", 700))
        add(("CUMULATIVE", 162), *_months([tot[0], sum(tot)]))
        sec = [a + b for a, b in zip(sec, tot)]
        if section:
            add(("TOTAL", 150), *[(w, 158 + 8 * i) for i, w in enumerate(section.split())],
                *_months(sec))
            car = re.match("SEDAN|4X|AFFORD", section)
            name = "PASSENGER CAR" if car else "COMMERCIAL VEHICLE"
            sums[name] = [a + b for a, b in zip(sums[name], sec)]
            sec = [0, 0]
    dom = [a + b for a, b in zip(*sums.values())]
    add(("Grand", 150), ("Total", 160), *_months(dom))
    for name, vals in [*sums.items(), ("DOMESTIC", dom)]:
        head = [(w, 150 + 12 * i) for i, w in enumerate(name.split() + ["SALES"])]
        add(*head, ("TOTAL", 200), *_months(vals))
        add(*head, ("CUMULATIVE", 200), *_months([vals[0], sum(vals)]))
    pages.append(rows)
    return pages


def test_flat_layout_parses_and_validates():
    parsed = fi.parse_pages(_flat_pages(), fi.ParsedPdf())
    assert parsed.coverage == (2, 2026)          # read from the DOMESTIC row
    fi.validate(parsed)                          # every checksum closes
    series = fi.build_series(parsed)
    _, whole, cats = series[""]
    # block 2 runs across the page break; "-1" is a negative
    assert dict(whole[1]) == {"PETROL": 115, "BEV": 1, "HEV": 7, "DIESEL": 9}
    assert whole[2]["BEV"] == -1 and whole[2]["HEV"] == 8
    # a listed PHEV row without units is a reported zero, not a missing category
    assert cats == {"PETROL", "BEV", "HEV", "PHEV", "DIESEL"}
    assert dict(series["_Pickups"][1][1]) == {"PETROL": 20, "DIESEL": 11}
    assert dict(series["_HDV"][1][2]) == {"DIESEL": 31, "OTHERS": 4}   # GAS truck
    assert dict(series["_Buses"][1][1]) == {"DIESEL": 3}


def _flat_errors(pages):
    parsed = fi.parse_pages(pages, fi.ParsedPdf())
    try:
        fi.validate(parsed)
    except SystemExit:
        return parsed.layout_errors
    raise AssertionError("must not validate")


def test_flat_layout_fails_loudly():
    # a model row that does not add up to its block's TOTAL
    pages = _flat_pages()
    row = next(r for r in pages[0] if any(w["text"] == "70" for w in r["words"]))
    next(w for w in row["words"] if w["text"] == "70")["text"] = "71"
    assert any("block 2" in e and "2026-01" in e for e in _flat_errors(pages))
    # a skipped block number and an unknown block label
    blocks = [b for b in FLAT_BLOCKS if not b[0].startswith("4 ")]
    assert any("block 5 follows block 3" in e for e in _flat_errors(_flat_pages(blocks)))
    blocks = [("1 COUPE TYPE CC", *FLAT_BLOCKS[0][1:]), *FLAT_BLOCKS[1:]]
    assert any("unknown block 1" in e for e in _flat_errors(_flat_pages(blocks)))
    # figures without a fuel cell
    pages = _flat_pages()
    row = next(r for r in pages[1] if any(w["text"] == "HEV" for w in r["words"]))
    row["words"] = [w for w in row["words"] if w["text"] != "HEV"]
    assert any("no fuel" in e for e in _flat_errors(pages))


def test_titled_sheets_still_take_the_old_path():
    title = _line(30.0, ("1.", 140), ("SEDAN", 150), ("TYPE", 160), ("SALES", 170),
                  ("`JAN-FEB", 185), ("2026", 200))
    rows = [title, *_header(), _line(50.0, ("X1", 240), ("G", 303), *_months([4, 5])),
            _line(54.0, ("SEDAN", 150), ("SALES", 160), ("TOTAL", 170), *_months([4, 5]))]
    parsed = fi.parse_pages([rows], fi.ParsedPdf())
    assert parsed.coverage == (2, 2026)
    assert parsed.sections["SEDAN"][2]["PETROL"] == 5
    assert parsed.printed["SEDAN"][:2] == [4, 5]
    assert not parsed.layout_errors


def test_title_coverage():
    assert fi.title_coverage("Wholesales Jan-Nov 2026 PDF 3.3 MB") == \
        (2026, 11, "Wholesales Jan-Nov 2026")
    assert fi.title_coverage("Wholesales Jan-Okt 2026")[1] == 10
    # the full year carries no month range (since 2019)
    assert fi.title_coverage("Wholesales 2026 PDF 3.4 MB") == (2026, 12, "Wholesales 2026")
    assert fi.title_coverage("Wholesales 2025") is None      # other source before 2026
    assert fi.title_coverage("Wholesales 4x2 - 2009") is None
    assert fi.title_coverage("Retail Sales Jan-Nov 2026") is None


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok  {t.__name__}")
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    main()
