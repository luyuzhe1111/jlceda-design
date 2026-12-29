"""Check edge clearance independently from the centerline contact report."""
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "jlceda-design/scripts"))
import native
import trace_spacing


def line(a, b, net="A", width=10, **options):
    body = dict(startX=a[0], startY=a[1], endX=b[0], endY=b[1],
                netName=net, width=width, layerId=1, locked=False)
    return {**body, **options}


def scan(*lines, minimum=6, **options):
    rows = {("doc", None): (0, dict(type="DOCHEAD"), dict(docType="PCB"))}
    for i, body in enumerate(lines, 1):
        rows["doc", str(i)] = (i, dict(type="LINE"), body)
    return trace_spacing.inspect(rows, native.geometry_number, native.squared_distance,
                                 Fraction(minimum), **options)


class SpacingTests(unittest.TestCase):
    def test_precision_before_rounding(self):
        a = line((0, 0), (30, 0))
        for sign, status in [(-1, "review"), (0, "within_limit"), (1, "within_limit")]:
            y = Decimal(16) + Decimal("1e-20")*sign
            info = scan(a, line((20, y), (5, y), "B"))
            self.assertEqual(info["status"], status)
            self.assertEqual(info["counts"]["at_minimum"], int(sign == 0))

    def test_diagonal_round_tips_and_crossing(self):
        a = line((-2, 0), (0, 0), width=4)
        b = line((6, 8), (13, 12), "B", 4)
        self.assertEqual(scan(a, b)["counts"]["at_minimum"], 1)
        self.assertEqual(scan(line((0, 0), (2, 2)), line((2, 0), (0, 2), "B"))
                         ["counts"]["overlap"], 1)
        self.assertEqual(scan(line((0, 0), (30, 40)), line((7, 26), (10, 30), "B"))
                         ["counts"]["touching"], 1)

    def test_wide_trace_after_far_thin_trace(self):
        lines = [line((0, 0), (1, 0)), line((40, 0), (41, 0), "B"),
                 line((60, 0), (61, 0), "B", 108)]
        self.assertEqual(scan(*lines)["counts"]["touching"], 1)

    def test_net_layer_and_document_scope(self):
        a = line((0, 0), (20, 0))
        self.assertEqual(scan(a, a, dict(a, layerId=2, netName="B"))["status"], "no_comparison")
        info = scan(a, dict(a, netName="a"), dict(a, netName="B", layerId=15))
        self.assertEqual((info["pairs"], info["other_layer_lines"]), (1, 1))
        data = (ROOT / "examples/native/spacing-ok.epcb2").read_bytes()
        rows = dict(native.records(data+data.replace(b"bbbcdef012345678", b"bbbcdef012345679")))
        info = trace_spacing.inspect(rows, native.geometry_number, native.squared_distance, Fraction(6))
        self.assertEqual((info["pairs"], info["below"], info["boards"]), (8, 0, 2))

    def test_unknown_nets_and_sample_limit(self):
        blank = line((0, 0), (1, 1), "")
        self.assertEqual(scan(blank, line((50, 0), (51, 0)))["status"], "unknown_net")
        report = scan(*([blank]*7))
        self.assertEqual((report["below"], report["unknown_at_or_below"]), (21, 21))
        self.assertEqual(len(report["samples"]["overlap"]), 10)

    def test_invalid_inputs_and_bound(self):
        a = line((0, 0), (1, 0), yAxisDirection="up")
        for change in [dict(width=0), dict(endX=0), dict(yAxisDirection="down"), dict(width=True)]:
            with self.assertRaises(ValueError):
                scan(a, dict(a, **change))
        with self.assertRaises(ValueError):
            scan(a, a, minimum=0)
        with self.assertRaises(ValueError):
            scan(a, a, limit=0)

    def test_pruning_agrees_with_all_pairs(self):
        rng = random.Random(159)
        for _ in range(20):
            lines = []
            for i in range(18):
                a = (rng.randrange(-60, 60), rng.randrange(-60, 60))
                b = (a[0]+rng.randrange(-12, 13), a[1]+rng.randrange(1, 10))
                lines.append((a, b, str(i%3), rng.randrange(1, 30)))
            below = sum(4*native.squared_distance(a, b, c, d) < (w+v+12)**2
                        for (a, b, net, w), (c, d, other, v) in combinations(lines, 2) if net != other)
            self.assertEqual(scan(*(line(*args) for args in lines))["below"], below)
