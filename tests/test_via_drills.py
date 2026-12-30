"""Mechanical checks include coincident, anonymous and same-net holes."""
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import random
import sys
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import native
import via_drills


def via(x, y=0, drill=10, outer=20, net="GND", **extra):
    item = dict(viaType="NORMAL", netName=net, holeDiameter=drill, viaDiameter=outer,
                centerX=x, centerY=y, yAxisDirection="up", locked=True)
    return {**item, **extra}


def board(*holes, doc="pcb"):
    rows = {(doc, None): (0, dict(type="DOCHEAD"), dict(docType="PCB"))}
    for i, hole in enumerate(holes, 1):
        rows[doc, str(i)] = (i, dict(type="VIA"), hole)
    return rows


def check(rows, gap=8, ring=5, **options):
    return via_drills.inspect(rows, native.geometry_number, Fraction(gap), Fraction(ring), **options)


class ViaDrillTests(unittest.TestCase):
    def test_same_other_and_missing_nets_are_all_compared(self):
        for net, same in [("GND", True), ("VCC", False), ("", None)]:
            result = check(board(via(0), via(17, net=net)))
            hit, = result["samples"]["below_minimum"]
            self.assertIs(hit["same_net"], same)
            self.assertEqual(hit["signed_gap_mil"], 7)
            self.assertEqual(result["rings_below"], 0)

    def test_exact_before_rounding(self):
        result = check(board(via(0), via(Decimal("17.999999999999999999999999999999"),
                                         outer=Decimal("19.999999999999999999999999999999"))))
        self.assertEqual(result["pairs_below"], 1)
        self.assertEqual(result["rings_below"], 1)
        self.assertEqual(result["samples"]["below_minimum"][0]["signed_gap_mil"], 8)
        self.assertEqual(check(board(via(0), via(18)))["status"], "within_limit")

    def test_radii_and_diagonal(self):
        for x, y, kind in [(0, 0, "overlap"), (6, 8, "touching"), (9, 12, "at_minimum")]:
            result = check(board(via(0, drill=8), via(x, y, drill=12, outer=22)), gap=5)
            self.assertEqual(result["counts"][kind], 1)
            self.assertEqual(result["rings_at_minimum"], 1)
        result = check(board(via(0), via(50, outer=18)))
        self.assertEqual((result["pairs_below"], result["rings_below"], result["status"]),
                         (0, 1, "review"))

    def test_no_cross_document_pairs(self):
        rows = board(via(0), via(21))
        rows.update(board(via(0), doc="other"))
        report = check(rows)
        self.assertEqual(report["pairs"], 1)
        self.assertEqual(report["boards_without_pairs"], ["other"])
        self.assertEqual(report["status"], "no_comparison")
        self.assertEqual(check(board())["status"], "no_comparison")

    def test_non_normal_vias_stop_pass_even_with_enough_pairs(self):
        for mode in ("BLIND", "UNKNOWN"):
            result = check(board(via(0), via(40), via(0, viaType=mode)))
            self.assertEqual(result["status"], "unsupported_via")
            self.assertEqual(result["unsupported"][0]["fileLine"], 4)
            self.assertEqual(result["pairs"], 1)

    def test_invalid_inputs_and_limits(self):
        for bad in [via(0, drill=0), via(1, outer=10), via(True), via(0, net=" GND"),
                    via(0, yAxisDirection="down"), via(0, locked=1)]:
            with self.subTest(hole=bad), self.assertRaises(ValueError):
                check(board(via(0), bad))
        for options in [dict(ring=0), dict(gap=-1), dict(limit=0)]:
            with self.assertRaises(ValueError):
                check(board(via(0), via(18)), **options)
        with self.assertRaises(ValueError):
            check({})

    def test_sweep_matches_brute_force_with_wide_neighbors(self):
        rng = random.Random(60)
        for _ in range(24):
            data = [(rng.randrange(-80, 80), rng.randrange(-80, 80), rng.randrange(1, 80))
                    for _ in range(35)]
            result = check(board(*(via(x, y, d, d+6) for x, y, d in data)))
            expected = sum(4*((x-u)**2+(y-v)**2) < (d+e+16)**2
                           for (x, y, d), (u, v, e) in combinations(data, 2))
            self.assertEqual(result["pairs_below"], expected)
            self.assertEqual(result["rings_below"], len(data))
            self.assertEqual(len(result["ring_samples"]), 10)
            self.assertTrue(all(len(hits) <= 10 for hits in result["samples"].values()))
