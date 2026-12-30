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
