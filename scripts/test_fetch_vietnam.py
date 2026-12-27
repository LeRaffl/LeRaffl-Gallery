#!/usr/bin/env python3
"""Regression tests for scripts/fetch_vietnam.py (no network).

Run:  python scripts/test_fetch_vietnam.py

Vietnam is stitched from three publishers (VAMA member sales, VinFast's
monthly release, TC Group's Hyundai release), and every one of them fails
quietly: a reworded sentence, a mis-uploaded detail sheet, a cumulative
figure read as a monthly one. These cases pin the parsers on real samples
(the September 2026 VAMA PDFs in scripts/fixtures/vietnam/, snippets of the
VinFast and TC pages), the powertrain split of VAMA's hybrid block, the YTD
derivation for a missing detail sheet, the VinFast revision rule and the
column composition (September 2026 = 51,013).

The PDF cases need pdftotext (poppler-utils) and pdfplumber; they are
skipped with a note when either is missing.
"""
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_vietnam as fv  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "vietnam"
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def eq(got, want, msg):
    check(got == want, f"{msg}: got {got!r}, want {want!r}")


def have_pdf_tools() -> bool:
    if importlib.util.find_spec("pdfplumber") is None:
        return False
    return shutil.which("pdftotext") is not None


# ── helpers ────────────────────────────────────────────────────────────────
def test_months():
    eq(fv.month_of("Deember"), 12, "VAMA's 'Deember' typo")
    eq(fv.month_of("Sept"), 9, "abbreviation")
    eq(fv.prev_period("2026-01"), "2025-12", "prev across the year")
    eq(fv.next_period("2025-12"), "2026-01", "next across the year")
    import datetime as dt
    eq(fv.default_target(dt.date(2026, 10, 3)), "2026-09", "default target = previous month")
    eq(fv.num("23.624"), 23624, "Vietnamese thousands dot")
    eq(fv.num("23,624"), 23624, "English thousands comma")


# ── VAMA ───────────────────────────────────────────────────────────────────
LISTING = """
<ul class="document-list">
<li class="item"><h3 class="item__title"><b><a href="/Data/upload/files/2026/BCBH/Cover%20Letter%20Sales%20report%20-%20September%202026%20(ENG).pdf">Sales report September 2026</a></b></h3></li>
<li class="item"><h3 class="item__title"><a href="/Data/upload/files/2026/BCBH/VAMA%20sales%20report%20September%202026%20-%20%20BMW-Mini.pdf">* VAMA sales report September 2026 - BMW-Mini.pdf</a></h3></li>
<li class="item"><h3 class="item__title"><a href="/Data/upload/files/2026/BCBH/VAMA%20sales%20report%20September%202026%20-%20%20Detail.pdf">* VAMA sales report September 2026 - Detail.pdf</a></h3></li>
<li class="item"><h3 class="item__title"><b><a href="/Data/upload/files/2024/T12/Cover.pdf">Sales report Deember 2024</a></b></h3></li>
</ul>"""


def test_vama_listing():
    got = fv.vama_listing(LISTING)
    eq(sorted(got), ["2024-12", "2026-09"], "listing periods")
    check(got["2026-09"]["cover"].endswith("September%202026%20(ENG).pdf"), "cover link")
    check(got["2026-09"]["detail"].endswith("Detail.pdf"), "detail link (not BMW-Mini)")
    check("detail" not in got["2024-12"], "no detail attachment → none")


def test_vama_listing_survives_a_new_title():
    # 2026-11: "Sales report - November 2026", which the parser once skipped
    # and reported as "not published yet" for weeks.
    d = "/Data/upload/files/2026/BCBH/"
    cover = d + "Edit/Cover%20Letter%20Sales%20report%20-%20November%202026%20(ENG).pdf"
    att = d + "Edit/VAMA%20sales%20report%20November%202026%20-%20%20Detail.pdf"

    def page(title):
        return (f'<a href="{cover}">{title}</a><a href="{cover}">Download</a>'
                f'<a href="{att}">* VAMA sales report November 2026 - Detail.pdf</a><a href="{att}">Download</a>')
    for title in ("Sales report - November 2026", "Sales report November, 2026", "Báo cáo bán hàng tháng 11"):
        got = fv.vama_listing(page(title) + LISTING)
        eq(sorted(got), ["2024-12", "2026-09", "2026-11"], f"{title}: periods")
        check(got["2026-11"]["cover"].endswith("November%202026%20(ENG).pdf"), f"{title}: cover")
        check(got["2026-11"]["detail"].endswith("November%202026%20-%20%20Detail.pdf"), f"{title}: detail")
        check("September" in got["2026-09"]["detail"], "the older month keeps its own sheet")


def test_overdue():
    import datetime as dt
    check(not fv.overdue("2026-11", dt.date(2026, 12, 17)), "the 17th is not overdue")
    check(fv.overdue("2026-11", dt.date(2026, 12, 18)), "the 18th is")
    check(not fv.overdue("2026-12", dt.date(2026, 12, 28)), "a running month never is")


def test_cover_fixture():
    f = fv.parse_cover(fv.pdf_text((FIX / "vama-cover-2026-09.pdf").read_bytes()))
    eq(f["period"], "2026-09", "cover period")
    eq((f["ti"], f["ti_pc"], f["ti_cv"], f["ti_spv"]), (35094, 24655, 9807, 632), "total industry split")
    eq((f["members_pc"], f["members_bev"], f["members_hybrid"]), (17440, 3, 2168), "member subtotals")


def test_cover_ti_typo():
    # 2024-11: the letter printed 40,200 while PC+CV+SPV = 44,200 → the sum wins.
    text = ("The November 2024 industry is at 44,200 units.\n"
            "Total industry was at 40,200 units, of which 34,000 units were Passenger Cars; 9,900 units\n"
            "were Commercial Vehicles and 300 units were Special-Purpose Vehicles.\n")
    f = fv.parse_cover(text)
    eq(f.get("ti"), 44200, "TI typo replaced by PC+CV+SPV")
    check("ti_note" in f, "TI typo leaves a note")


def test_cover_history_wording():
    # 2022-03: "28,491units" (no space); 2024-06: only the Vietnamese letter exists.
    f = fv.parse_cover("Total industry is at 36,962 units of which 28,491units were Passenger Cars; "
                       "7,794 units were Commercial Vehicles and 677 units were Special-Purpose Vehicles.")
    eq((f.get("ti"), f.get("ti_pc")), (36962, 28491), "2022-03 'units' without a space")
    f = fv.parse_cover("toàn thị trường đạt 26.575 xe, bao gồm xe 19.944 du lịch; 6.419 xe thương mại "
                       "và 212 xe chuyên dụng; Doanh số xe du lịch tăng 9%")
    eq((f.get("ti"), f.get("ti_pc"), f.get("ti_cv"), f.get("ti_spv")), (26575, 19944, 6419, 212),
       "2024-06 Vietnamese-only cover")


def test_detail_fixture():
    d = fv.parse_detail((FIX / "vama-detail-2026-09.pdf").read_bytes())
    eq(d["period"], "2026-09", "detail header period")
    u = fv.detail_units(d["rows"])
    eq(fv.exceptions(u), {"vama_mhev": 113, "vama_hev_in_pc": 116, "vama_bev_in_pc": 0},
       "Sep 2026 exceptions (XL7 Hybrid MHEV, Land Cruiser Hybrid in the PC block)")
    eq(u.get(("MHEV", "SUZUKI", "XL7 HYBRID")), 113, "XL7 Hybrid = MHEV")
    hy = sum(n for (c, _, m), n in u.items() if c in ("HEV", "MHEV") and "#pc" not in m)
    eq(hy, 2168, "hybrid block = cover subtotal")
    check(all(b != "THACO KIA" for (_, b, _) in u), "THACO KIA → KIA")


def test_classify():
    r = lambda model, cls, maker="TOYOTA": {"maker": maker, "model": model, "cls": cls}  # noqa: E731
    eq(fv.classify(r("XL7 HYBRID", "Hybrid", "SUZUKI")), "MHEV", "XL7 Hybrid")
    eq(fv.classify(r("ERTIGA HYBRID", "Hybrid", "SUZUKI")), "MHEV", "Ertiga Hybrid")
    eq(fv.classify(r("COROLLA CROSS HEV", "Hybrid")), "HEV", "Toyota HEV")
    eq(fv.classify(r("NEW SORENTO HEV/PHEV", "Hybrid", "THACO KIA")), "HEV", "Sorento HEV/PHEV pooled → HEV")
    eq(fv.classify(r("LANDCRUISER HYBRID", "SUV")), "HEV", "hybrid in the PC block")
    eq(fv.classify(r("VIOS", "Sedan")), "ICE", "plain PC")
    eq(fv.classify(r("HILUX", "Pick-up")), None, "commercial classes out of scope")
    eq(fv.brand_model({"maker": "THACO MAZDA", "model": "CX-5 (CKD)", "cls": "SUV"}), ("MAZDA", "CX-5"),
       "maker map + CKD tag stripped")


def test_derive_from_ytd():
    # VAMA uploaded January's sheet as May 2025 and February 2026: the month is
    # rebuilt as YTD[M+1] − month[M+1] − YTD[M−1].
    prev = {"rows": [{"maker": "SUZUKI", "model": "XL7 HYBRID", "cls": "Hybrid", "month": 50, "ytd": 400}]}
    nxt = {"rows": [{"maker": "SUZUKI", "model": "XL7 HYBRID", "cls": "Hybrid", "month": 70, "ytd": 600}]}
    eq(fv.derive_units_from_ytd(prev, nxt, "2025-05"), {("MHEV", "SUZUKI", "XL7 HYBRID"): 130}, "YTD derivation")
    eq(fv.derive_units_from_ytd(None, nxt, "2026-01"), {("MHEV", "SUZUKI", "XL7 HYBRID"): 530},
       "January: YTD of February − February")


# ── VinFast ────────────────────────────────────────────────────────────────
VG_VN = (  # vingroup.net, 10-10-2026 (excerpt)
    "Hà Nội, ngày 10/10/2026 - VinFast công bố đã bàn giao 23.624 ô tô điện các loại tại thị trường Việt Nam "
    "trong tháng 9/2026, đạt mức tăng trưởng 17% so với tháng 8. Lũy kế 9 tháng đầu năm, VinFast đã bán ra "
    "thị trường tổng cộng 177.697 xe, tương đương với mức trung bình gần 20.000 xe bán ra mỗi tháng. "
    "Trong số 23.624 xe VinFast bán ra thị trường trong tháng 9, có tới 6.474 chiếc VF 3, khẳng định mạnh mẽ "
    "vị thế “xe điện quốc dân”. Tính lũy kế từ đầu năm, đã có 42.272 xe VF 3 được bàn giao tới khách hàng. "
    "Xếp thứ hai trong danh sách xe bán chạy nhất của VinFast tháng 9 là mẫu MPV 7 chỗ Limo Green, "
    "với 5.027 xe bán ra. Lũy kế từ đầu năm, đã có 40.018 xe Limo Green đến tay khách hàng. "
    "Xếp tiếp theo trong danh sách là hai mẫu SUV đô thị VF 6 và VF 5/Herio Green, với doanh số tương ứng là "
    "3.083 xe và 2.472 xe bán ra trong tháng 9, nâng tổng số lũy kế từ đầu năm lên lần lượt là 19.026 xe VF 6 "
    "và 30.420 xe VF 5/Herio Green.")
SEC_EN = ("VinFast Auto Ltd. announced its preliminary domestic Vietnam deliveries of 13,914 electric vehicles "
          "(“EVs”) 1 in September 2025. Cumulatively, during the first nine months of 2025, the Company "
          "delivered a total of 103,884 EVs 1 to customers in Vietnam. Notably, 3,847 VF 5 vehicles 1 were "
          "delivered in September 2025. The VF 3 ranked second, with 2,682 vehicles 1 delivered. The Herio "
          "Green ranked third with 2,173 vehicles 1 delivered, followed by the VF 6 with 1,933 vehicles 1 and "
          "the VF 7 with 778 vehicles 1 . For the first nine months of 2025, the VF 3 and the VF 5 were "
          "VinFast’s two best-selling models with cumulative deliveries of 31,386 and 30,956 vehicles 1 , "
          "respectively. The Company also delivered 14,425 VF 6 vehicles 1 during the period.")
VG_OCT = (  # vingroup.net, 11-11-2026 (excerpt): a model YTD (13.297) follows the brand YTD
    "Ngày 11/11/2026, VinFast công bố đã bàn giao 22.896 ô tô điện các loại tại thị trường Việt Nam trong "
    "tháng 10/2026, đưa tổng lượng xe bán ra sau 10 tháng đầu năm lên 200.593 chiếc. "
    "Trong tháng 10, VF 3 là mẫu xe VinFast được khách hàng chọn mua nhiều nhất, với 3.960 xe bán ra, nâng "
    "tổng số xe VF 3 đã được bàn giao từ đầu năm lên 46.232 chiếc. "
    "Mẫu xe bán chạy thứ hai của VinFast trong tháng 10 là VF 6, với 3.716 xe được bàn giao cho khách hàng. "
    "Cộng dồn 10 tháng, VF 6 đạt 22.742 xe bán ra, là mẫu xe đứng đầu phân khúc B-SUV tại thị trường Việt Nam. "
    "Ở các vị trí tiếp theo lần lượt là VF MPV 7 với 1.319 xe bán ra trong tháng 10, lũy kế 10 tháng đạt "
    "13.297 xe; VF 7 với 929 xe bán ra trong tháng 10, lũy kế 10 tháng đạt 9.841 xe.")
ROUNDED = "VinFast đã bàn giao hơn 9.300 xe ô tô điện tới khách hàng trong tháng 9/2024."


def test_vinfast():
    v = fv.parse_vinfast(VG_VN)
    eq((v["units"], v["exact"], v["period"], v["ytd"]), (23624, True, "2026-09", 177697), "VN article")
    eq(v["models"], {"VF 3": 6474, "LIMO GREEN": 5027, "VF 6": 3083, "VF 5 / HERIO GREEN": 2472},
       "VN models, YTD clauses ignored")
    v = fv.parse_vinfast(SEC_EN)
    eq((v["units"], v["period"], v["ytd"]), (13914, "2025-09", 103884), "6-K text")
    eq(v["models"], {"VF 5 / HERIO GREEN": 6020, "VF 3": 2682, "VF 6": 1933, "VF 7": 778},
       "6-K models: Herio Green pooled with VF 5, footnote digits and cumulative figures ignored")
    v = fv.parse_vinfast(ROUNDED)
    eq((v["units"], v["exact"]), (9300, False), "'hơn' = rounded")
    v = fv.parse_vinfast(VG_OCT)
    eq((v["units"], v["period"], v["ytd"]), (22896, "2026-10", 200593),
       "brand YTD, not the VF MPV 7 model YTD (13,297)")
    eq(v["models"].get("VF 6"), 3716, "'Cộng dồn' clause is cumulative, not added to the month")
    eq(fv.vinfast_ytd("lũy kế 10 tháng đạt 13.297 xe", 22896, "2026-10"), None,
       "a YTD below the month it contains is unknown, not a number")


def test_vingroup_links():
    h = ('<a href="/vi/tin-tuc-su-kien/bai-viet/9096/vinfast-ban-giao-23624-o-to-dien-tai-viet-nam-trong-thang-9">x</a>'
         '<a href="/vi/tin-tuc-su-kien/bai-viet/9001/vinhomes-mo-ban">y</a>')
    links = fv.vingroup_article_links(h)
    eq(len(links), 1, "only VinFast sales articles")


# ── TC Group (Hyundai) ─────────────────────────────────────────────────────
def tc_table(rows):
    cells = lambda r: "".join(f"<td><p>{c}</p></td>" for c in r)  # noqa: E731
    return ("<table><tr><td colspan='5'>KẾT QUẢ BÁN HÀNG XE Ô TÔ HYUNDAI THÁNG 9/2026</td></tr>"
            + "".join(f"<tr>{cells(r)}</tr>" for r in rows) + "</table>")


TC_ROWS = [["Mẫu xe", "CBU/CKD", "Tháng 8/2026", "Tháng 9/2026", "Cả năm 2026"],
           ["Hyundai Grand i10", "CKD", "91", "165", "1.637"],
           ["Hyundai Tucson", "607", "1.004", "6.716"],          # rowspan: no CKD cell
           ["Hyundai Stargazer", "CBU", "153", "200", "2.597"],
           ["XE THƯƠNG MẠI", "CKD/CBU", "995", "1.138", "10.687"],
           ["Mẫu khác", "", "3", "5", "40"],
           ["TỔNG", "", "2.928", "3.872", "35.000"]]


def test_tc():
    r = fv.parse_tc(tc_table(TC_ROWS), "2026-09")
    eq((r["total"], r["commercial"]), (3872, 1138), "TC total / commercial")
    eq(r["models"], {"GRAND I10": 165, "TUCSON": 1004, "STARGAZER": 200, "": 5}, "Hyundai models")
    eq(r["prev_models"]["TUCSON"], 607, "previous-month column kept for gaps")
    eq(fv.tc_article_links('<a href="https://thanhcong.vn/tin-tuc/tc-group-thong-bao-ket-qua-ban-hang-hyundai-thang-9-2026.html">'
                           '</a><a href="https://thanhcong.vn/tin-tuc/ban-hang-thang-9-2025.html"></a>', "2026-09"),
       ["https://thanhcong.vn/tin-tuc/tc-group-thong-bao-ket-qua-ban-hang-hyundai-thang-9-2026.html"], "TC link by month")



class _Resp:
    def __init__(self, text):
        self.text, self.content, self.status_code = text, text.encode("utf-8"), 200

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _Session:
    """URL -> page text; a missing URL behaves like a 404 (get() -> None)."""
    def __init__(self, pages):
        self.pages, self.seen = pages, []

    def get(self, url, timeout=None):
        self.seen.append(url)
        if url not in self.pages:
            r = _Resp("")
            r.status_code = 404
            return r
        return _Resp(self.pages[url])


def _noargs(**kw):
    import argparse
    base = dict(tc_url="", vama_cover="", vama_detail="", vinfast_url="", period="",
                force=False, dry_run=True, rebuild=False, github_output=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_tc_feed_and_challenge():
    rel = "https://thanhcong.vn/tin-tuc/tc-group-thong-bao-doanh-so-ban-hang-xe-hyundai-thang-9-2026.html"
    feed = ('<rss><channel><item><title>x</title><link>' + rel + '</link></item>'
            '<item><link>https://thanhcong.vn/tin-tuc/skoda-thang-12.html</link></item></channel></rss>')
    eq(fv.tc_article_links(feed, "2026-09"), [rel], "TC link from the RSS feed")
    eq(fv.tc_article_links(feed, "2026-10"), [], "RSS: other month not matched")
    eq(fv.tc_article_links('<link>' + rel.replace("thang-9", "thang-1") + '</link>', "2026-10"), [],
       "thang-1 is not thang-10")
    check(fv.is_challenge("<html><title>One moment, please...</title>"), "challenge page recognised")
    check(not fv.is_challenge("<html><title>Tin tức</title>"), "normal page is no challenge")
    # feed first: one request finds and parses the release
    sess = _Session({fv.TC_FEED: feed, rel: tc_table(TC_ROWS)})
    v, ref = fv.find_tc(sess, "2026-09", _noargs())
    eq((v.get("total"), ref), (3872, rel), "find_tc via the feed")
    eq(sess.seen[0], fv.TC_FEED, "feed is read first")
    # every list page behind a bot check -> a note that says so
    notes = []
    sess = _Session({u: "<title>One moment, please...</title>" for u in fv.TC_LISTS})
    v, ref = fv.find_tc(sess, "2026-10", _noargs(), notes)
    eq((v, ref), ({}, ""), "nothing found behind the bot check")
    check(any(n.startswith("bot check on 5 page(s)") for n in notes), f"challenge note: {notes}")
    # lists readable but no release of the month -> no note (plain 'not found yet')
    notes = []
    fv.find_tc(_Session({u: feed for u in fv.TC_LISTS}), "2026-10", _noargs(), notes)
    eq(notes, [], "no note when the release is simply not out")


def test_backlog_periods():
    done = {"period": "2026-09", "vama_ti_pc": "1", "vama_members_pc": "1", "vama_members_hybrid": "1",
            "vinfast": "1", "tc_total": "1", "tc_commercial": "1"}
    comp = {"2026-09": done, "2026-10": {"period": "2026-10", "vama_ti_pc": "1", "vinfast": "1"}}
    eq(fv.backlog_periods(comp, "2026-11"), ["2026-10"], "incomplete M-1 of the target retried")
    eq(fv.backlog_periods(comp, "2026-12"), ["2026-10", "2026-11"], "two months back, oldest first")
    eq(fv.backlog_periods(comp, "2027-01"), ["2026-11", "2026-12"], "only BACKLOG_MONTHS back")
    eq(fv.backlog_periods({**comp, "2026-10": dict(done, period="2026-10")}, "2026-11"), [],
       "complete months are not retried")
    eq(fv.backlog_periods({}, "2021-02"), ["2021-01"], "never before FIRST_PERIOD")
    full = {**comp, "2026-10": dict(done, period="2026-10")}
    eq(fv.backlog_periods(full, "2026-11", stored={"2026-09"}), ["2026-10"],
       "a month completed by hand or by the next release still gets its models")
    eq(fv.backlog_periods(full, "2026-11", stored={"2026-09", "2026-10"}), [], "stored: nothing to do")


def test_previous_month_filled_from_the_next_release():
    """October 2026: thanhcong.vn answered the runner with a bot check for the
    whole window; November's table carries October next to November."""
    tc = fv.parse_tc(tc_table(TC_ROWS), "2026-09")
    eq((tc["prev_total"], tc["prev_commercial"]), (2928, 995), "previous-month column of the totals")
    prev = {"period": "2026-08", "vama_ti_pc": "1", "vama_members_pc": "1", "vama_members_hybrid": "1",
            "vinfast": "1", "tc_total": "", "tc_commercial": ""}
    check(fv.fill_previous_tc(prev, tc, "https://thanhcong.vn/sep.html"), "missing month filled")
    eq((prev["tc_total"], prev["tc_commercial"], prev["src_tc"]), ("2928", "995", "https://thanhcong.vn/sep.html"),
       "figures and where they came from")
    check(fv.complete(prev), "and the month is complete")
    check("TUCSON:607" in prev["hyundai_models"], "its models too")
    own = dict(prev, tc_total="3000", tc_commercial="900", hyundai_models="X:1")
    check(not fv.fill_previous_tc(own, tc, "u") and own["tc_total"] == "3000", "a stored figure is never replaced")
    check(not fv.fill_previous_tc(None, tc, "u"), "no month before")
    check(not fv.fill_previous_tc(dict(prev, tc_total="", hyundai_models=""), {"total": 5}, "u"),
          "a release without a table fills nothing")

# One fixed "today" clock for every backlog test in this group: the target
# is the previous month (checked for 12.12.2026 -> 2026-11).
real_dt = fv.dt

class _Clock(real_dt.datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 12, 6, 0)




def test_main_runs_backlog_then_target():
    calls = []
    assert fv.default_target(_Clock.utcnow().date()) == "2026-11"
    old = (fv.run_period, fv.dt, fv.read_components)
    fv.dt = type("dt", (), {"datetime": _Clock, "timedelta": real_dt.timedelta, "date": real_dt.date})
    done = {"vama_ti_pc": "1", "vama_members_pc": "1", "vama_members_hybrid": "1",
            "vinfast": "1", "tc_total": "1", "tc_commercial": "1"}
    fv.read_components = lambda path=None: {
        **{f"2026-{m:02d}": dict(done, period=f"2026-{m:02d}") for m in range(1, 10)},
        "2026-10": {"period": "2026-10", "vinfast": "1"}}
    def fake(args, period):
        calls.append((period, args.tc_url))
        return ["Whole"] if period == "2026-10" else []
    fv.run_period = fake
    try:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            rc = fv.main(["--tc-url", "https://example/nov.html", "--github-output", str(out)])
            outputs = out.read_text()
        rc2 = fv.main(["--period", "2026-09", "--dry-run"])
    finally:
        fv.run_period, fv.dt, fv.read_components = old
    eq(rc, 0, "main exit code")
    eq(calls[:2], [("2026-10", ""), ("2026-11", "https://example/nov.html")],
       "backlog first without hand URLs, then the target with them")
    check("changed=true" in outputs and '["Whole"]' in outputs, f"backlog change reported: {outputs!r}")
    eq((rc2, calls[2:]), (0, [("2026-09", "")]), "--period runs only that month")

# ── composition & revision ─────────────────────────────────────────────────
SEP26 = {"period": "2026-09", "vama_ti": "35094", "vama_ti_pc": "24655", "vama_ti_cv": "9807",
         "vama_ti_spv": "632", "vama_members_pc": "17440", "vama_members_hybrid": "2168",
         "vama_members_bev": "3", "vama_mhev": "113", "vama_hev_in_pc": "116", "vama_bev_in_pc": "0",
         "vama_detail": "ok", "vinfast": "23624", "vinfast_ytd": "177697", "vinfast_kind": "exact",
         "vinfast_models": "", "tc_total": "3872", "tc_commercial": "1138", "hyundai_models": "",
         "src_vama": "", "src_vinfast": "", "src_tc": "", "note": ""}


def test_compose():
    c = fv.compose(dict(SEP26))
    got = {k: float(c[k]) for k in ("BEV", "HEV", "MHEV", "ICE", "OTHERS", "TOTAL")}
    eq(got, {"BEV": 23627, "HEV": 2171, "MHEV": 113, "ICE": 20058, "OTHERS": 5044, "TOTAL": 51013},
       "Sep 2026 composition")
    check(fv.complete(SEP26), "complete row")
    check(not fv.complete(dict(SEP26, tc_total="")), "TC missing → incomplete")


def test_compose_history():
    # 2022-09: VinFast still sold ICE cars; its month is a yearly residual (estimate)
    # and there is no VAMA Hybrid block yet → HEV / MHEV empty, row labelled monthly_est.
    row = dict(SEP26, period="2022-09", vama_ti="33703", vama_ti_pc="25611", vama_members_pc="23000",
               vama_members_hybrid="", vama_members_bev="", vama_mhev="", vama_hev_in_pc="",
               vama_bev_in_pc="", vinfast="538", vinfast_ice="478", vinfast_kind="estimate",
               tc_total="8680", tc_commercial="1126", note="VinFast estimate")
    c = fv.compose(row)
    eq((c["time_interval"], c["HEV"], c["MHEV"]), ("monthly_est", "", ""), "estimate → monthly_est, hybrids inside ICE")
    eq((float(c["BEV"]), float(c["ICE"]), float(c["OTHERS"])), (60.0, 23000 + 7554 + 478, 2611.0),
       "VinFast ICE part booked to ICE")
    eq(float(c["TOTAL"]), 25611 + 538 + 7554, "TOTAL = TI PC + VinFast + Hyundai")
    check("HEV/MHEV inside ICE" in c["notes"] and "VinFast estimate" in c["notes"], f"notes: {c['notes']}")
    c = fv.compose(dict(row, period="2024-03", vinfast="3948.75", vinfast_ice="0",
                        vama_members_hybrid="645", vama_mhev="167", vama_hev_in_pc="0"))
    eq((c["BEV"], c["HEV"], c["MHEV"]), ("3948.75", "478.0", "167.0"), "period average keeps its decimals")
    eq(fv.compose(SEP26)["time_interval"], "monthly", "exact VinFast month stays monthly")


def test_bev_estimates():
    # Two months of an import pool, one local brand; a later month is carried.
    a = dict(SEP26, period="2026-08", vama_ti_pc="20000", vama_members_pc="17000",
             vama_members_hybrid="1000", vama_members_bev="0")          # pool 2,000
    b = dict(SEP26, period="2026-09", vama_ti_pc="24000", vama_members_pc="17000",
             vama_members_hybrid="1000", vama_members_bev="0")          # pool 6,000
    c = dict(b, period="2026-10")
    comp = {"2026-08": a, "2026-09": b, "2026-10": c}
    anchors = [
        {"pool": "import", "brand": "X", "from": "2026-08", "to": "2026-09", "bev_units": "800"},
        {"pool": "local", "brand": "W", "from": "2026-08", "to": "2026-09", "bev_units": "61"},
    ]
    est = fv.bev_estimates(comp, anchors)
    eq((est["2026-08"]["import"], est["2026-09"]["import"]), (200, 600), "import split in proportion to the pool")
    eq(est["2026-08"]["local"] + est["2026-09"]["local"], 61, "local split is exact")
    check(not est["2026-09"]["carried"] and est["2026-10"]["carried"], "month after the last anchor is carried")
    eq(est["2026-10"]["import"], round(800 * 6000 / 8000), "carried import = latest share of the pool")
    check("2026-07" not in est, "no estimate before the first anchor")
    base, row = fv.compose(dict(b)), fv.compose(dict(b), est["2026-09"])
    eq(float(row["BEV"]) - float(base["BEV"]), 600 + est["2026-09"]["local"], "BEV gains imported + local")
    eq(float(base["OTHERS"]) - float(row["OTHERS"]), 600, "imported part leaves OTHERS")
    eq(float(row["TOTAL"]) - float(base["TOTAL"]), est["2026-09"]["local"], "only the local part adds to TOTAL")
    eq(row["time_interval"], "monthly", "a component estimate keeps the row monthly")
    check(row["notes"].startswith(fv.EST_NOTE.format(n=600 + est["2026-09"]["local"])), f"notes flag: {row['notes']}")
    check("carried" in fv.compose(dict(c), est["2026-10"])["notes"], "carried month says so")
    try:
        fv.bev_estimates(comp, [{"pool": "import", "brand": "X", "from": "2026-08", "to": "2026-08",
                                 "bev_units": "2500"}])
        check(False, "an estimate above the import pool must fail")
    except ValueError:
        pass


def test_bev_estimates_file():
    rows = fv.load_estimates()
    check(rows, "data/raw/vietnam/bev_estimates.csv has anchors")
    for r in rows:
        check(r["pool"] in ("import", "local"), f"pool {r['pool']}")
        check(r["source_url"].startswith("https://"), f"source url {r['brand']} {r['from']}")
        check(int(r["low"]) <= int(r["bev_units"]) <= int(r["high"]) <= max(int(r["brand_units"]), int(r["high"])),
              f"low ≤ central ≤ high for {r['brand']} {r['from']}")
        check(int(r["bev_units"]) <= int(r["brand_units"]), f"BEV part ≤ brand total for {r['brand']} {r['from']}")
        check(r["from"] <= r["to"], f"window {r['brand']} {r['from']}")


def test_revision():
    comp = {"2026-07": dict(SEP26, period="2026-07", vinfast="21781", vinfast_ytd="137697"),
            "2026-06": dict(SEP26, period="2026-06", vinfast="17955", vinfast_ytd="115916"),
            "2026-08": dict(SEP26, period="2026-08", vinfast="20161", vinfast_ytd="154073")}
    msg = fv.apply_vinfast_revision(comp, "2026-08")
    check(msg and "17,996" in msg, f"July 2026 revised: {msg}")
    eq((comp["2026-07"]["vinfast"], comp["2026-07"]["vinfast_kind"]), ("17996", "revised"), "revised row")
    eq(fv.apply_vinfast_revision(comp, "2026-08"), None, "idempotent")
    comp["2026-01"] = dict(SEP26, period="2026-01", vinfast="16172", vinfast_ytd="16172")
    eq(fv.apply_vinfast_revision(comp, "2026-01"), None, "no revision across the year")
    comp = {"2024-08": dict(SEP26, period="2024-08", vinfast="3948.75", vinfast_ytd="", vinfast_kind="estimate"),
            "2024-09": dict(SEP26, period="2024-09", vinfast="9300", vinfast_ytd="40000")}
    eq(fv.apply_vinfast_revision(comp, "2024-09"), None, "an estimate is never 'revised' from a YTD")
    # Oct 2026 regression: a misread YTD must not turn September negative
    comp = {"2026-08": dict(SEP26, period="2026-08", vinfast="20161", vinfast_ytd="154073"),
            "2026-09": dict(SEP26, period="2026-09", vinfast="23624", vinfast_ytd="177697"),
            "2026-10": dict(SEP26, period="2026-10", vinfast="22896", vinfast_ytd="13297")}
    eq(fv.apply_vinfast_revision(comp, "2026-10"), None, "negative derivation refused")
    eq((comp["2026-09"]["vinfast"], comp["2026-09"]["vinfast_ytd"], comp["2026-09"]["vinfast_kind"]),
       ("23624", "177697", "exact"), "September left as stored")
    comp["2026-10"]["vinfast_ytd"] = "200593"
    eq(fv.apply_vinfast_revision(comp, "2026-10"), None, "correct YTD: nothing to revise")


def test_models_roundtrip():
    d = {"VF 3": 6474, "": 5}
    eq(fv.parse_models(fv.fmt_models(d)), d, "model list round trip")


def test_csv_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "Vietnam.csv"
        fv.write_csv({"2026-09": dict(SEP26)}, p)
        text = p.read_text()
        check("2026-09,monthly,Whole,VAMA + VinFast + TC Group,23627.0,,2171.0,113.0,20058.0,5044.0,51013.0,"
              in text, f"CSV row layout: {text!r}")
        eq(fv.write_csv({"2026-09": dict(SEP26)}, p), [], "unchanged rewrite reports nothing")


# ── reference checks (scripts/check_vietnam_reference.py) ─────────────────
def test_reference_checks():
    import datetime as dt
    import check_vietnam_reference as cr
    comp = {"2026-08": dict(SEP26, period="2026-08", vama_ti="29000", vinfast="17000", tc_total="2484"),
            "2026-09": dict(SEP26)}
    refs = [{"kind": "media_total", "period_from": "2026-09", "period_to": "2026-09", "figure": "62590",
             "rounded": "no", "url": "https://x", "note": ""},
            {"kind": "media_total", "period_from": "2026-08", "period_to": "2026-08", "figure": "48600",
             "rounded": "no", "url": "", "note": "first-reported VinFast"},
            {"kind": "csgt", "period_from": "2025-12-15", "period_to": "2026-09-14", "figure": "513679",
             "rounded": "no", "url": "https://y", "note": ""}]
    got = {c["period"]: c for c in cr.check_rows(comp, refs)}
    eq((got["2026-09"]["ours"], got["2026-09"]["status"]), (62590, "pass"), "media total = our inputs")
    eq(got["2026-08"]["status"], "warn", "gap beyond 0.1 % warns")
    eq(got["2025-12-15 → 2026-09-14"]["status"], "info", "CSGT is information only")
    eq(cr.all_vehicles(dict(SEP26, vinfast="3948.75")), 35094 + 3949 + 3872, "estimate rows sum as floats")
    lines, missing = cr.due_items(comp, refs[2:], dt.date(2026, 10, 24))
    eq([m["period"] for m in missing], ["2026-08", "2026-09"], "media totals due after the 20th")
    check(any("URL missing" in x for x in cr.due_items(comp, refs, dt.date(2026, 10, 24))[0]),
          "empty URL is due")
    check(any("CSGT H1 2026" in x for x in lines), "CSGT H1 due from July")


# ── fuel table: ICE and OTHERS (issue #367) ───────────────────────────────
def test_fuel_units():
    el = {("BEV", "VINFAST", "VF 3"): 100, ("BEV", "VINFAST", ""): 10,
          ("HEV", "TOYOTA", "COROLLA CROSS HYBRID"): 40}
    al = {("ALL", "VINFAST", "VF 3"): 100, ("ALL", "VINFAST", ""): 10,
          ("ALL", "TOYOTA", "COROLLA CROSS HYBRID"): 40, ("ALL", "TOYOTA", "VIOS"): 70,
          ("ALL", "HYUNDAI", "CRETA"): 25, ("ALL", "HYUNDAI", ""): 5,
          ("ALL", "", ""): 12, ("ALL", fv.OTHER_IMPORTS, ""): 33}
    got = fv.fuel_units(el, al)
    eq({k: v for k, v in got.items() if k[0] == "ICE"},
       {("ICE", "TOYOTA", "VIOS"): 70, ("ICE", "HYUNDAI", "CRETA"): 25,
        ("ICE", "HYUNDAI", ""): 5, ("ICE", "", ""): 12}, "ICE = every row the electrified ones do not take")
    eq({k: v for k, v in got.items() if k[0] == "OTHERS"}, {("OTHERS", fv.OTHER_IMPORTS, ""): 33},
       "OTHERS = the pooled non-member row, never split")
    eq(sum(got.values()), sum(al.values()), "nothing lost, nothing invented")
    # a month without VAMA detail sheet: the members' hybrid / BEV blocks sit in the electrified REST
    el2 = {("HEV", "", ""): 8, ("BEV", "", ""): 2}
    al2 = {("ALL", "", ""): 30}
    eq(fv.fuel_units(el2, al2).get(("ICE", "", "")), 20, "REST: members' passenger cars minus hybrid and BEV blocks")
    eq(fv.fuel_units({("BEV", "X", "Y"): 5}, {("ALL", "X", "Y"): 4}).get(("ICE", "X", "Y")), None,
       "a negative remainder is never booked")


def test_fuel_top_matches_csv():
    """The committed fuel table ties to data/Vietnam.csv: per month and in the
    trailing twelve months, BEV / HEV / MHEV / ICE / OTHERS = the CSV's columns,
    once the estimated non-VinFast BEV is taken out again (the fuel table is
    observed-only; doc 64 §2c): BEV − estimate, OTHERS + imported part,
    TOTAL − local part."""
    import csv
    import json
    rows = {r["period"]: dict(r) for r in csv.DictReader(open(fv.CSV_PATH, newline="", encoding="utf-8"))}
    est = fv.bev_estimates(fv.read_components())
    for p, r in rows.items():
        e = est.get(p)
        if e:
            r["BEV"] = str(float(r["BEV"]) - e["import"] - e["local"])
            r["OTHERS"] = str(float(r["OTHERS"]) + e["import"])
            r["TOTAL"] = str(float(r["TOTAL"]) - e["local"])
    top = json.loads((fv.market_top.MARKET_DIR / "vietnam_top.json").read_text(encoding="utf-8"))
    cols = ("BEV", "HEV", "MHEV", "ICE", "OTHERS")
    check({"ICE", "OTHERS"} <= set(top["classes"]), "ICE and OTHERS are ranked")
    for m in top["months"]:
        for c in cols:
            eq(float((m["classes"].get(c) or {}).get("units", 0)), float(rows[m["period"]][c] or 0),
               f"{m['period']} {c} = CSV")
    win = [m["period"] for m in top["months"]]
    for c in cols:
        eq(float(top["classes"][c]["units"]), sum(float(rows[p][c] or 0) for p in win), f"window {c} = CSV")
    eq(float(top["total_registrations"]), sum(float(rows[p]["TOTAL"]) for p in win), "window total = CSV")
    oth = top["classes"]["OTHERS"]
    eq([b["brand"] for b in oth["brands"]], [fv.OTHER_IMPORTS], "OTHERS is one pooled row")
    eq(oth["models"], [], "OTHERS has no model split")


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    pdf = have_pdf_tools()
    for t in tests:
        if t.__name__ in ("test_cover_fixture", "test_detail_fixture") and not pdf:
            print(f"skip {t.__name__}: pdftotext/pdfplumber missing")
            continue
        t()
    print(f"{len(tests)} groups, {len(FAILS)} failures")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
