"""Placement gap rules must keep contact checks and document units intact."""
from copy import deepcopy
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import random
import sys
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import bounds


def fixture(name="board"):
    return json.loads((SKILL / f"assets/selftest/gap-{name}.json").read_bytes(),
                      parse_float=D, parse_int=D)


class PlacementGapTests(unittest.TestCase):
    def test_unchanged_legacy_result_and_data(self):
        plan = fixture("sheet")
        saved = deepcopy(plan)
        self.assertEqual(bounds.analyze(plan), dict(kind="sch", unit="10mil", item_count=2,
                                                   keepout_count=1, geometry_ok=True, errors=[]))
        info = bounds.analyze(plan, item_gap="5")
        self.assertTrue(info["geometry_ok"])
        self.assertEqual(plan, saved)
        self.assertEqual(info["gaps"][0]["at_minimum"], 1)
        plan["items"].reverse()
        failure, = bounds.analyze(plan, item_gap="5.000001")["errors"]
        self.assertEqual(failure["points"], [["33", "34"], ["30", "30"]])

    def test_exact_before_display_rounding(self):
        plan = fixture("sheet")
        with localcontext() as ctx:
            ctx.prec = 6
            for delta, passed in [("32.9999999999999999999999999999999", False),
                                  ("33.0000000000000000000000000000001", True)]:
                plan["items"][1]["box"][0] = D(delta)
                info = bounds.analyze(plan, item_gap="5")
                self.assertEqual(info["geometry_ok"], passed)
                self.assertEqual(info["gaps"][0]["closest"]["gap"], "5.000000")
                self.assertEqual(info["gaps"][0]["at_minimum"], 0)
            self.assertEqual(ctx.prec, 6)

    def test_all_edges_and_outside(self):
        plan = fixture()
        plan["items"] = plan["items"][:1]
        plan["keepouts"] = []
        for side, box in [("xmin", [0, 5, 10, 20]), ("ymin", [5, 1, 10, 20]),
                          ("xmax", [5, 5, 39, 20]), ("ymax", [5, 5, 30, 24])]:
            plan["items"][0]["box"] = list(map(D, box))
            issue, = bounds.analyze(plan, edge_gap="2")["errors"]
            self.assertEqual((issue["boundary"], issue["code"]), (side, "EDGE_GAP"))
        plan["items"][0]["box"][0] = D(-1)
        result = bounds.analyze(plan, edge_gap="2")
        self.assertEqual([e["code"] for e in result["errors"]], ["OUTSIDE", "NO_COMPARISON"])
        self.assertIsNone(result["gaps"][0]["closest"])

    def test_side_scope_and_two_sided_keepouts(self):
        plan = fixture()
        result = bounds.analyze(plan, item_gap="2", keepout_gap="5")
        issue, = result["errors"]
        self.assertEqual((issue["objects"], issue["code"]), (["U1", "H1_TOOL"], "KEEPOUT_GAP"))
        self.assertEqual([r["compared"] for r in result["gaps"]], [1, 3])
        plan["keepouts"][0]["side"] = "bottom"
        report = bounds.analyze(plan, keepout_gap="5")
        self.assertTrue(report["geometry_ok"])
        self.assertEqual(report["gaps"][0]["closest"]["objects"], ["C1", "H1_TOOL"])
        plan["items"][2]["side"] = "both"
        collision, = bounds.analyze(plan, item_gap="1")["errors"]
        self.assertEqual(collision["code"], "COLLISION")

    def test_no_duplicate_contact_and_no_empty_pass(self):
        plan = fixture()
        plan["items"][0]["box"][2] = D(11)
        report = bounds.analyze(plan, item_gap="2")
        self.assertEqual(len(report["errors"]), 1)
        self.assertTrue(report["errors"][0]["touch"])
        self.assertEqual(report["gaps"][0]["below"], 1)
        plan["items"].pop(0)
        plan["keepouts"] = []
        report = bounds.analyze(plan, item_gap="1", keepout_gap="3")
        self.assertFalse(report["geometry_ok"])
        self.assertEqual([e["kind"] for e in report["errors"]], ["item", "keepout"])

    def test_unusable_numbers(self):
        for value in ["0", "-1", "0.0", "1e-3", "NaN", "Infinity", " 2", "2mm", "1"*111, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                bounds.analyze(fixture(), edge_gap=value)
        plan = fixture()
        plan["area"][2] = D("1e101")
        with self.assertRaises(ValueError):
            bounds.analyze(plan, item_gap="1")

    def test_distances_against_integer_lattice(self):
        rng = random.Random(4819)
        def rectangle():
            x, y = rng.randint(-10, 10), rng.randint(-10, 10)
            return [x, y, x+rng.randint(1, 4), y+rng.randint(1, 4)]

        def points(box):
            return [(x, y) for x in range(box[0], box[2]+1) for y in range(box[1], box[3]+1)]

        def dist2(a, b):
            return sum((x-y)**2 for x, y in zip(a, b))

        for _ in range(120):
            a, b = rectangle(), rectangle()
            p, q = bounds.nearest(a, b)
            self.assertIn(tuple(p), points(a))
            self.assertIn(tuple(q), points(b))
            self.assertEqual(dist2(p, q), min(dist2(x, y) for x in points(a) for y in points(b)))
