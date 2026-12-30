"""Verify via layer membership, exact copper distances and sweep completeness."""
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import native
import via_spacing


def fixture():
    return dict(native.records((SKILL / "assets/selftest/via-limit.epcb2").read_bytes()))


def row(rows, line):
    return next(body for index, _, body in rows.values() if index+1 == line)


def scan(rows, minimum=9, **options):
    return via_spacing.inspect(rows, native.geometry_number, native.squared_distance,
                               native.blind_pairs, Fraction(minimum), **options)


class ViaSpacingTests(unittest.TestCase):
    def test_edges_use_outer_diameter_and_exact_input(self):
        rows = fixture()
        via = row(rows, 8)
        for y, kind in [(212, "overlap"), (215, "touching"), (Decimal("223.9999999999999999999"),
                        "below_minimum"), (224, "at_minimum")]:
            via.update(centerY=y, holeDiameter=2)
            report = scan(rows)
            self.assertEqual(report["counts"][kind], 1)
            self.assertEqual(report["pairs"], 1)
            self.assertEqual(report["below"], int(y < 224))
        via.update(centerY=Decimal("224.0000000000000000001"))
        self.assertFalse(sum(scan(rows)["counts"].values()))

    def test_round_end_and_closed_x_interval(self):
        rows = fixture()
        for x in (76, 524):
            row(rows, 8).update(centerX=x, centerY=200)
            self.assertEqual(scan(rows)["counts"]["at_minimum"], 1)
        row(rows, 8).update(centerX=85, centerY=220)
        self.assertEqual(scan(rows, 10)["counts"]["at_minimum"], 1)

    def test_outer_blind_inner_and_unresolved(self):
        rows = fixture()
        pair = row(rows, 9)["ruleContext"]["blinds"]["content"][0]
        self.assertEqual(scan(rows)["inner_only_vias"], 1)
        pair["staLayerId"] = 2
        self.assertEqual(scan(rows)["below"], 0)
        row(rows, 5)["layerId"] = 2
        self.assertEqual(scan(rows)["counts"]["overlap"], 1)
        row(rows, 9)["ruleContext"]["blinds"]["content"].append(pair.copy())
        self.assertEqual(scan(rows)["status"], "unresolved_via")
        self.assertEqual(scan(rows)["unresolved"][0]["fileLine"], 10)

    def test_unknown_vias_and_net_names(self):
        rows = fixture()
        row(rows, 8).update(netName="")
        self.assertEqual(scan(rows)["status"], "unknown_net")
        row(rows, 8).update(netName="GND", unusedInnerLayers=[1])
        self.assertEqual(scan(rows)["status"], "unresolved_via")
        row(rows, 8).update(unusedInnerLayers=[], viaType="SPECIAL")
        self.assertEqual(scan(rows)["unresolved_count"], 1)
        row(rows, 8).update(viaType="NORMAL")
        row(rows, 5)["netName"] = "GND"
        self.assertEqual(scan(rows)["status"], "no_comparison")

    def test_board_scope_and_both_layers(self):
        rows = fixture()
        row(rows, 7).update(netName="B", layerId=2, startY=224, endY=224)
        info = scan(rows)
        self.assertEqual(info["pairs"], 2)
        self.assertEqual(info["samples"]["overlap"][0]["layer"], 2)
        rows[("empty", None)] = (22, dict(type="DOCHEAD"), dict(docType="PCB"))
        row(rows, 7)["netName"] = "GND"
        self.assertEqual(scan(rows)["boards_without_pairs"], ["empty"])
        self.assertEqual(scan(rows)["status"], "no_comparison")

    def test_bad_metadata_and_cost_cap(self):
        for change in [dict(viaDiameter=10), dict(holeDiameter=-1), dict(locked=1),
                       dict(yAxisDirection="down"), dict(netName=" GND"), dict(centerX=False)]:
            rows = fixture()
            row(rows, 8).update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                scan(rows)
        with self.assertRaises(ValueError):
            scan(fixture(), limit=0)
        with self.assertRaises(ValueError):
            scan(fixture(), minimum=0)

    def test_sweep_matches_brute_force(self):
        rng = random.Random(846)
        for _ in range(15):
            rows = {("x", None): (0, dict(type="DOCHEAD"), dict(docType="PCB"))}
            lines, vias = [], []
            for i in range(16):
                a = (rng.randrange(80), rng.randrange(80))
                b = (rng.randrange(80), a[1]+rng.randrange(1, 30))
                w, net = rng.randrange(1, 22), str(i%3)
                lines.append((a, b, w, net))
                body = dict(startX=a[0], startY=a[1], endX=b[0], endY=b[1], netName=net,
                            layerId=i%2+1, width=w, locked=False)
                rows["x", "line"+str(i)] = (i+1, dict(type="LINE"), body)
                c = (rng.randrange(100), rng.randrange(100))
                width = rng.randrange(5, 35)
                vias.append((c, width, net))
                via = dict(centerX=c[0], centerY=c[1], viaDiameter=width, holeDiameter=3,
                           netName=net, viaType="NORMAL", ruleName="", locked=False)
                rows["x", "via"+str(i)] = (i+17, dict(type="VIA"), via)
            brute = sum(4*native.squared_distance(a, b, c, c) < (w+d+18)**2
                        for a, b, w, net in lines for c, d, other in vias if net != other)
            report = scan(rows)
            self.assertEqual(report["below"], brute)
            self.assertTrue(all(len(hits) <= 10 for hits in report["samples"].values()))
