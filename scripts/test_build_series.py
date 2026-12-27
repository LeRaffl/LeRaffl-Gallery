#!/usr/bin/env python3
"""Tier 2 of 35b: a coarse time_interval label is only a mislabel when no
coarse figure sits behind it. Offline, stdlib only, no data/ access."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_series as bs


def rows(periods, label, **cols):
    """One row per period; each column is a list, a callable of the index, or a
    scalar repeated on every row."""
    out = []
    for i, p in enumerate(periods):
        r = {"period": p, "variant": "Whole", "time_interval": label}
        for c, xs in cols.items():
            r[c] = str(xs(i) if callable(xs) else xs[i] if isinstance(xs, list) else xs)
        out.append(r)
    return out


def months(year, first=1, count=12):
    return [f"{year + (first - 1 + k) // 12}-{(first - 1 + k) % 12 + 1:02d}"
            for k in range(count)]


# Distinct, non-proportional numbers: nothing repeats and no two columns keep a
# ratio, so these rows can only be genuine monthly values.
def wobble(i, base=1000):
    return base + 37 * i * i + 11 * i


def wobble2(i, base=300):
    return base + 53 * i + (i * i * 7) % 29


class MislabelIsFlagged(unittest.TestCase):
    def test_quarterly_label_on_real_monthly_values(self):
        r = rows(months(2020), "quarterly", BEV=wobble, TOTAL=lambda i: wobble(i, 90000))
        self.assertEqual(bs.label_mismatches(r), {("quarterly", "monthly"): 12})

    def test_yearly_label_on_real_monthly_values(self):
        r = rows(months(2020), "yearly", BEV=wobble, PHEV=wobble2,
                 TOTAL=lambda i: wobble(i, 90000))
        self.assertEqual(bs.label_mismatches(r), {("yearly", "monthly"): 12})

    def test_japan_2020_01_shape(self):
        """Spread yearly figures to 2019-12, then one fully distinct row that
        still says quarterly: only that row is reported."""
        spread = rows(months(2019), "quarterly", BEV=1750, PHEV=1500,
                      TOTAL=lambda i: wobble(i, 190000))
        last = rows(["2020-01"], "quarterly", BEV=[880], PHEV=[1121], TOTAL=[192821])
        nxt = rows(months(2020, 2, 3), "monthly", BEV=[3109, 1412, 900],
                   PHEV=[1256, 1635, 700], TOTAL=[233155, 321865, 200000])
        self.assertEqual(bs.label_mismatches(spread + last + nxt),
                         {("quarterly", "monthly"): 1})

    def test_yearly_label_with_only_quarterly_blocks(self):
        """A quarter of repeats supports 'quarterly' but not 'yearly'."""
        r = rows(months(2020), "yearly", BEV=lambda i: 100 + 10 * (i // 3),
                 TOTAL=lambda i: wobble(i, 90000))
        self.assertEqual(bs.label_mismatches(r), {("yearly", "monthly"): 12})

    def test_repeat_broken_by_a_gap_in_the_file_is_not_a_block(self):
        r = (rows(["2020-01", "2020-02"], "quarterly", BEV=[50, 50], TOTAL=[1000, 1100])
             + rows(["2020-04"], "quarterly", BEV=[50], TOTAL=[1234]))
        self.assertEqual(bs.spread_granularity(r), [1, 1, 1])
        self.assertEqual(bs.label_mismatches(r).get(("quarterly", "monthly")), 1)


class SpreadIsSkipped(unittest.TestCase):
    def test_quarterly_blocks_in_every_column(self):
        r = rows(months(2018, 1, 12), "quarterly",
                 BEV=lambda i: 30 * (i // 3 + 1),
                 TOTAL=lambda i: 9000 + 700 * (i // 3))
        self.assertEqual(bs.spread_granularity(r), [3] * 12)
        self.assertEqual(sum(bs.label_mismatches(r).values()), 0)

    def test_yearly_block_in_one_column(self):
        r = rows(months(2016), "yearly", BEV=10, TOTAL=lambda i: wobble(i, 90000))
        self.assertEqual(bs.spread_granularity(r), [12] * 12)
        self.assertEqual(sum(bs.label_mismatches(r).values()), 0)

    def test_yearly_block_also_backs_a_quarterly_label(self):
        r = rows(months(2016), "quarterly", BEV=10, TOTAL=lambda i: wobble(i, 90000))
        self.assertEqual(sum(bs.label_mismatches(r).values()), 0)

    def test_column_mixed_monthly_total_with_yearly_bev(self):
        """Germany/Japan/Poland shape: TOTAL and PETROL are real monthly
        numbers, BEV and PHEV are a year divided by twelve."""
        r = rows(months(2012), "quarterly", BEV=2956 / 12, PHEV=21438 / 12,
                 TOTAL=lambda i: wobble(i, 230000), PETROL=lambda i: wobble2(i, 150000))
        self.assertEqual(bs.spread_granularity(r), [12] * 12)
        self.assertEqual(sum(bs.label_mismatches(r).values()), 0)

    def test_rounding_noise_does_not_break_a_block(self):
        """Romania 2019: 622.25 re-entered as 622 inside the same quarter."""
        r = rows(months(2019, 7, 3), "quarterly", HEV=[622, 622.25, 622],
                 TOTAL=[13464, 13463.67, 13464])
        self.assertEqual(bs.spread_granularity(r), [3, 3, 3])

    def test_fixed_ratio_over_a_year_italy_shape(self):
        """BEV and TOTAL are monthly, the hybrid split is one fixed share."""
        hyb = [wobble(i, 2000) for i in range(12)]
        r = rows(months(2015), "quarterly", BEV=wobble2, TOTAL=lambda i: wobble(i, 130000),
                 PHEV=lambda i: hyb[i] * 6.46 / 7.46, HEV=lambda i: hyb[i] * 1 / 7.46)
        self.assertEqual(bs.spread_granularity(r), [12] * 12)
        self.assertEqual(sum(bs.label_mismatches(r).values()), 0)


class SpreadDetectorStaysHonest(unittest.TestCase):
    def test_short_ratio_coincidence_is_not_a_split(self):
        """Two columns in 1:2 for five months is chance, not a yearly share."""
        r = rows(months(2020, 1, 5), "quarterly", BEV=[3, 5, 8, 13, 21],
                 PHEV=[6, 10, 16, 26, 42], TOTAL=[900, 1010, 977, 1203, 1100])
        self.assertEqual(bs.spread_granularity(r), [1] * 5)
        self.assertEqual(bs.label_mismatches(r), {("quarterly", "monthly"): 5})

    def test_zeros_are_never_a_block(self):
        r = rows(months(2020, 1, 6), "quarterly", BEV=0, TOTAL=lambda i: wobble(i, 5000))
        self.assertEqual(bs.spread_granularity(r), [1] * 6)

    def test_two_repeats_are_not_a_block(self):
        r = rows(months(2020, 1, 4), "quarterly", BEV=[5, 5, 7, 9], TOTAL=[900, 1010, 977, 1203])
        self.assertEqual(bs.spread_granularity(r), [1] * 4)

    def test_label_alone_is_never_evidence(self):
        """Same values, different label: the detector answers identically."""
        vals = dict(BEV=wobble, TOTAL=lambda i: wobble(i, 90000))
        a = rows(months(2020), "quarterly", **vals)
        b = rows(months(2020), "monthly", **vals)
        self.assertEqual(bs.spread_granularity(a), bs.spread_granularity(b))

    def test_other_mismatch_directions_are_unchanged(self):
        """A monthly label on quarterly spacing, and monthly_est, as before."""
        q = rows(["2020-01", "2020-04", "2020-07"], "monthly", BEV=[1, 2, 3], TOTAL=[10, 20, 30])
        self.assertEqual(bs.label_mismatches(q), {("monthly", "quarterly"): 3})
        e = rows(months(2020, 1, 6), "monthly_est", BEV=wobble, TOTAL=lambda i: wobble(i, 9000))
        self.assertEqual(sum(bs.label_mismatches(e).values()), 0)

    def test_empty_and_single_row_files(self):
        self.assertEqual(bs.spread_granularity([]), [])
        one = rows(["2020-01"], "quarterly", BEV=[5], TOTAL=[100])
        self.assertEqual(bs.spread_granularity(one), [1])
        self.assertEqual(sum(bs.label_mismatches(one).values()), 0)


class HeldBackRows(unittest.TestCase):
    """Rows of the CSV that used to leave a hole although the month is there."""

    def build(self, name, periods, label="monthly", **cols):
        return bs.build_country(name, rows(periods, label, **cols))

    def test_part_of_a_cycle_is_drawn_as_months_and_marked(self):
        # BEV is an average from March to December, the other columns are monthly.
        periods = months(2019) + months(2020)
        ice = [wobble(i) for i in range(24)]
        bev = [50 + i for i in range(14)] + [77.5] * 10
        s = self.build("Testland", periods, BEV=bev, ICE=ice,
                       TOTAL=[a + b for a, b in zip(bev, ice)])
        march = bs.midx("2020-03")
        self.assertIn(march, s["m"])
        k = s["m"].index(march)
        self.assertEqual(s["g"][k], 1)
        self.assertIn(k, s["avg"])
        self.assertEqual(s["dropped"], 0)

    def test_three_equal_counts_across_two_quarters_are_a_coincidence(self):
        periods = months(2024)
        phev = [21, 34, 41, 38, 27, 44, 45, 33.0, 33.0, 33.0, 44, 35]
        ice = [wobble(i, 500) for i in range(12)]
        s = self.build("Testland", periods, PHEV=phev, ICE=ice,
                       TOTAL=[a + b for a, b in zip(phev, ice)])
        self.assertEqual(len(s["m"]), 12)
        self.assertNotIn("avg", s)

    def test_a_quarter_closes_as_a_whole(self):
        # Quarterly averages beside a monthly TOTAL: February and March miss
        # their own TOTAL by 10 %, the quarter does not.
        periods = months(2018)
        petrol = [q for q in (1000.0, 1100.0, 1200.0, 1300.0) for _ in range(3)]
        total = [t for q in (1000, 1100, 1200, 1300) for t in (q, q * .9, q * 1.1)]
        s = self.build("Testland", periods, "quarterly", BEV=[1.0] * 12,
                       PETROL=[p - 1 for p in petrol], TOTAL=total)
        self.assertEqual(sum(s["g"]), 12)
        self.assertAlmostEqual(sum(s["t"]), sum(total))
        self.assertEqual(s["dropped"], 0)

    def test_one_hybrid_figure_still_leaves_a_combustion_remainder(self):
        # Germany 2012: PHEV empty, HEV holds both. Both empty: the remainder
        # would hold an unknown number of hybrids, so the row waits.
        periods = months(2019, count=24)
        cols = dict(BEV=[wobble2(i, 5) for i in range(24)],
                    PHEV=[None] * 12 + [wobble2(i, 90) for i in range(12)],
                    TOTAL=[wobble(i, 5000) for i in range(24)])
        hev = [wobble2(i) for i in range(24)]
        s = self.build("Testland", periods, HEV=hev, **cols)
        self.assertEqual(len(s["m"]), 24)
        s = self.build("Testland", periods, HEV=[None] * 12 + hev[12:], **cols)
        self.assertEqual(s["m"], [bs.midx(p) for p in periods[12:]])

    def test_a_closed_registry_is_a_zero(self):
        periods = months(2019) + [p for p in months(2020) if p != "2020-04"]
        ice = [wobble(i) for i in range(23)]
        for name, there in (("Peru", True), ("Testland", False)):
            s = self.build(name, periods, BEV=[3 + i for i in range(23)], ICE=ice,
                           TOTAL=[3 + i + x for i, x in enumerate(ice)])
            april = bs.midx("2020-04")
            self.assertEqual(april in s["m"], there)
            if there:
                self.assertEqual(s["t"][s["m"].index(april)], 0)


if __name__ == "__main__":
    unittest.main()
