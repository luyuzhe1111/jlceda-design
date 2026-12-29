"""Distinguish geometry from connectivity in the optional native contact scan."""
from decimal import Decimal
from itertools import product
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native
import wire_contacts


class ContactTests(unittest.TestCase):
    def setUp(self):
        self.data = (DATA / "touch.esch2").read_bytes()
        self.rows = dict(native.records(self.data))
        self.doc = "abcdef0123456789"
        self.vertical = self.rows[self.doc, "b000000000000003"][2]

    def inspect(self):
        return wire_contacts.inspect(self.rows)

    def test_reversing_or_swapping_does_not_change_event(self):
        cases = [
            ((0, 0), (2, 1), (1, -1), (1, 3), dict(code="CROSSING", at=["1", "1/2"])),
            ((2, 6), (6, 2), (3, 5), (7, 1), dict(code="OVERLAP", span=[["3", "5"], ["6", "2"]])),
            ((2, 0), (2, 3), (2, 3), (2, 5), dict(code="SHARED_END", at=["2", "3"])),
            ((2, 0), (2, 3), (2, 3), (5, 3), dict(code="SHARED_END", at=["2", "3"])),
            ((1, 0), (2, 0), (3, 0), (6, 0), None),
            ((1, 0), (2, 0), (1, 1), (2, 1), None),
            ((0, 0), (4, 4), (2, 2), (2, 6), dict(code="UNSPLIT_T", at=["2", "2"])),
        ]
        for a, b, c, d, expected in cases:
            for left, right in product(((a, b), (b, a)), ((c, d), (d, c))):
                self.assertEqual(wire_contacts.contact(*left, *right), expected)
                self.assertEqual(wire_contacts.contact(*right, *left), expected)

    def test_axis_and_exact_gap(self):
        self.vertical.update(yAxisDirection="down", startY=-30, endY=-40)
        self.assertEqual(self.inspect()["review"][0]["at"], ["60", "40"])
        self.vertical["endY"] = Decimal("-39.999999999999999999999999999999")
        self.assertEqual(self.inspect()["review_count"], 0)
        self.vertical["endY"] = Decimal("-4e-101")
        with self.assertRaises(ValueError):
            self.inspect()

    def test_group_identity_over_labels(self):
        self.vertical.update(startX=50, endX=50)
        self.rows[self.doc, "b000000000000006"][2]["value"] = "LED_A"
        self.assertEqual(self.inspect()["review"][0]["code"], "SHARED_END")
        self.vertical["lineGroup"] = "a000000000000001"
        self.assertEqual(self.inspect()["review_count"], 0)
        self.vertical.update(startX=55, startY=40)
        self.assertEqual(self.inspect()["review"][0]["code"], "OVERLAP")

    def test_ambiguous_net_is_not_guessed(self):
        self.rows[self.doc, "extra"] = (10, {"type": "ATTR"},
                                       dict(key="NET", parentId="a000000000000001", value="GND"))
        del self.rows[self.doc, "b000000000000006"]
        self.assertEqual([r["net"] for r in self.inspect()["review"][0]["lines"]], [None, None])

    def test_same_ids_on_different_pages(self):
        data = self.data + self.data.replace(self.doc.encode(), b"0123456789abcdef")
        self.rows = dict(native.records(data))
        hits = self.inspect()
        self.assertEqual(hits["review_count"], 2)
        self.assertEqual(len({r["document"] for r in hits["review"]}), 2)

    def test_bus_and_degenerate(self):
        self.rows[self.doc, "b000000000000001"][1]["type"] = "BUS"
        self.assertEqual(self.inspect()["skipped_bus"], 1)
        self.assertEqual(self.inspect()["review_count"], 0)
        self.rows[self.doc, "a000000000000003"][2]["endX"] = 50
        self.assertEqual(self.inspect()["skipped_zero"], 1)
        self.assertEqual(self.inspect()["status"], "no_wires")

    def test_summary_is_bounded(self):
        for x in range(51, 60):
            self.rows[self.doc, str(x)] = (x, {"type": "LINE"}, dict(self.vertical, startX=x, endX=x))
        self.rows[self.doc, "extra"] = (64, {"type": "LINE"}, dict(self.vertical, startX=61, endX=61))
        self.assertEqual(self.inspect()["review_count"], 11)
        self.assertEqual(len(self.inspect()["review"]), 10)
