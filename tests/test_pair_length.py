"""Differential length tests on native LINE records, no editor required."""
from decimal import Decimal as D
from pathlib import Path
import sys
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
DATA = SKILL / "assets/selftest"
sys.path.insert(0, str(SKILL / "scripts"))
import native
import pair_length


class LengthTests(unittest.TestCase):
    def setUp(self):
        self.spec = native.decoder.decode((DATA / "length.json").read_text(encoding="utf8"))
        self.rows = dict(native.records((DATA / "length.epcb2").read_bytes()))
        self.lines = [body for _, head, body in self.rows.values() if head["type"] == "LINE"]

    def inspect(self):
        return pair_length.inspect(self.rows, self.spec, native.squared_distance)

    def test_exact_diagonal_limit_despite_identical_display(self):
        self.spec["max_delta_mil"] = D("16.5685424949238019")
        self.assertEqual(self.inspect()["status"], "over_limit")
        self.spec["max_delta_mil"] = D("16.5685424949238020")
        self.assertEqual(self.inspect()["status"], "within_limit")

    def test_conjugate_sign_and_zero(self):
        for a, b, sign in [(0, 0, 0), (3, -2, 1), (-3, 2, -1), (-4, 3, 1), (4, -3, -1), (0, -1, -1)]:
            self.assertEqual(pair_length.sign(a, b), sign)

    def test_same_end_distance_is_not_same_path(self):
        r = self.inspect()
        self.assertEqual((r["p"]["axial_mil"], r["p"]["diagonal_projection_mil"]), ("360", "40"))
        self.assertAlmostEqual(r["p"]["length_mil"], 360 + 40 * 2**0.5)
        self.assertAlmostEqual(r["margin_mil"], -6.5685424949238)
        self.assertEqual(r["longer"], "p")
        self.spec["p"], self.spec["n"] = self.spec["n"], self.spec["p"]
        self.assertEqual(self.inspect()["longer"], "n")

    def test_reversed_path_order_and_locked_evidence(self):
        self.lines[-2]["locked"] = True
        p = self.spec["p"]
        p["start"], p["end"] = p["end"], p["start"]
        self.rows = dict(reversed(list(self.rows.items())))
        sample = self.inspect()["p"]["segment_sample"]
        self.assertEqual([x["fileLine"] for x in sample], [10, 9, 8, 7, 6])
        self.assertTrue(sample[0]["locked"])

    def test_zero_and_positive_boundary(self):
        self.rows = dict(native.records((DATA / "length-ok.epcb2").read_bytes()))
        self.spec["max_delta_mil"] = 0
        self.assertEqual(self.inspect()["status"], "at_limit")
        self.spec["max_delta_mil"] = 10
        self.spec["n"]["end"][0] = 510
        list(self.rows.values())[-1][2]["startX"] = 510
        self.assertEqual(self.inspect()["status"], "at_limit")

    def test_wrong_document_layer_limit_or_net(self):
        for k, value in [("document", "other"), ("layer", True), ("layer", 2),
                         ("max_delta_mil", -1), ("max_delta_mil", False), ("source", " ")]:
            orig = self.spec[k]
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.spec[k] = value
                self.inspect()
            self.spec[k] = orig
        self.spec["p"] = self.spec["n"]
        with self.assertRaisesRegex(ValueError, "不同网络"):
            self.inspect()

    def test_gap_and_branch_and_uncovered_island(self):
        self.lines[0]["endX"] -= 1
        with self.assertRaises(ValueError):
            self.inspect()
        self.lines[0]["endX"] += 1
        for y in (200, 280):
            extra = dict(self.lines[0], startX=200, startY=y, endX=200, endY=320)
            self.rows[self.spec["document"], "branch"] = (11, {"type": "LINE"}, extra)
            with self.assertRaises(ValueError):
                self.inspect()

    def test_via_or_arc_or_second_layer_rejected(self):
        for kind in ("VIA", "ARC", "PAD"):
            self.rows[self.spec["document"], "extra"] = (11, {"type": kind}, {"netName": "D0_P"})
            with self.assertRaisesRegex(ValueError, kind):
                self.inspect()
        del self.rows[self.spec["document"], "extra"]
        self.lines[2]["layerId"] = 2
        with self.assertRaisesRegex(ValueError, "跨层"):
            self.inspect()

    def test_unsupported_angle_rejected(self):
        self.lines[1]["endX"] = self.lines[2]["startX"] = 221
        with self.assertRaisesRegex(ValueError, "45"):
            self.inspect()

    def test_touching_copper_rejected(self):
        self.lines[-1]["startY"] = self.lines[-1]["endY"] = 194
        self.spec["n"]["start"][1] = self.spec["n"]["end"][1] = 194
        with self.assertRaisesRegex(ValueError, "铜接触"):
            self.inspect()

    def timed(self, board="length-ok.epcb2"):
        self.rows = dict(native.records((DATA / board).read_bytes()))
        self.spec = native.decoder.decode((DATA / "skew.json").read_text(encoding="utf8"))
        return self.spec["timing"]

    def test_without_timing_the_old_result_is_preserved(self):
        r = self.inspect()
        self.assertNotIn("timing", r)
        self.assertNotIn("length_status", r)

    def test_equal_lengths_shared_rate_cancels(self):
        timing = self.timed()
        timing["shared_ps_per_mm"] = [1, 100]
        r = self.inspect()
        self.assertEqual((r["length_status"], r["status"]), ("within_limit", "over_limit"))
        self.assertEqual(r["timing"]["p_minus_n_ps"], [-4, -2])
        self.assertEqual(r["timing"]["margin_ps"], -1)

    def test_positive_and_negative_length_delta(self):
        timing = self.timed("skew.epcb2")
        t = self.inspect()["timing"]
        self.assertEqual(t["worst_later"], "n")
        self.assertAlmostEqual(t["worst_skew_ps"], 2.779561159823913)
        self.spec["p"], self.spec["n"] = self.spec["n"], self.spec["p"]
        timing["p_fixed_ps"], timing["n_fixed_ps"] = timing["n_fixed_ps"], timing["p_fixed_ps"]
        reverse = self.inspect()["timing"]
        self.assertEqual(reverse["worst_later"], "p")
        self.assertEqual(reverse["p_minus_n_ps"], [-x for x in reversed(t["p_minus_n_ps"])])

    def test_compare_all_eight_corners(self):
        from itertools import product
        timing = self.timed("length.epcb2")
        r = self.inspect()
        corners = [r["delta_mil"]*0.0254*float(rate) + p - n
                   for rate, p, n in product(timing["shared_ps_per_mm"], timing["p_fixed_ps"], timing["n_fixed_ps"])]
        low, high = r["timing"]["p_minus_n_ps"]
        self.assertAlmostEqual(low, min(corners))
        self.assertAlmostEqual(high, max(corners))
        self.assertLess(low, 0)
        self.assertGreater(high, 0)
        self.assertEqual(r["timing"]["status"], "within_limit")
        self.assertEqual(r["status"], "over_limit")

    def test_exact_zero_and_tied_worst_corners(self):
        timing = self.timed()
        timing.update(p_fixed_ps=[1, 4], n_fixed_ps=[1, 4])
        r = self.inspect()
        self.assertEqual((r["timing"]["worst_later"], r["status"]), ("tie", "at_limit"))
        timing.update(p_fixed_ps=[1, 1], n_fixed_ps=[1, 1], max_skew_ps=0)
        r = self.inspect()
        self.assertEqual((r["timing"]["worst_later"], r["status"]), ("equal", "at_limit"))

    def test_skew_decision_is_not_rounded_to_display(self):
        timing = self.timed("skew.epcb2")
        timing["max_skew_ps"] = D("2.7795611598239127")
        lo = self.inspect()["timing"]
        timing["max_skew_ps"] = D("2.7795611598239128")
        hi = self.inspect()["timing"]
        self.assertEqual((lo["status"], hi["status"]), ("over_limit", "within_limit"))

    def test_missing_bounds_never_assume_zero(self):
        timing = self.timed()
        for key in list(timing):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.spec["timing"] = {k: v for k, v in timing.items() if k != key}
                self.inspect()
        for bad in (None, False, {}, dict(timing, extra=0)):
            with self.assertRaises(ValueError):
                self.spec["timing"] = bad
                self.inspect()

    def test_invalid_timing_ranges(self):
        timing = self.timed()
        for key, value in (("source", " "), ("max_skew_ps", -1), ("max_skew_ps", True),
                           ("p_fixed_ps", [1]), ("n_fixed_ps", [-1, 1]), ("n_fixed_ps", [4, 3]),
                           ("shared_ps_per_mm", [0, 1]), ("shared_ps_per_mm", ["5", "6"])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.spec["timing"] = dict(timing, **{key: value})
                self.inspect()
