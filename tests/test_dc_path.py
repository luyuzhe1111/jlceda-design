"""Series-copper estimates. verify.py exercises the real CLI on both boards."""
from decimal import Decimal as D
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native
import dc_path


class DcTests(unittest.TestCase):
    def setUp(self):
        self.req = json.loads((DATA/"change.json").read_bytes())
        self.spec = json.loads((DATA/"budget.json").read_bytes())
        self.data = (DATA/"series.epcb2").read_bytes()
        self.rows = dict(native.records(self.data))
        self.doc = self.req["document"]
        self.tail = self.rows[self.doc, "b000000000000008"][2]

    def assess(self):
        return dc_path.assess(self.rows, self.req, self.spec, native.squared_distance)

    def extra(self, **kwargs):
        body = dict(self.tail, **kwargs)
        self.rows[self.doc, "extra"] = (8, {"type": "LINE"}, body)
        return body

    def test_series_and_unrounded_limit(self):
        result = self.assess()
        self.assertEqual(result["before_mv"], 64.6041616)
        self.assertEqual(result["after_mv"], 56.0536108)
        self.assertEqual(result["legs"]["return"]["length_mm"], 15.24)
        self.assertEqual(result["largest_drop"]["segments"][0]["fileLine"], 8)
        self.spec["max_drop_mv"] = D("56.0536108")
        self.assertEqual(self.assess()["status"], "within_limit")
        self.spec["max_drop_mv"] -= D("1e-16")
        self.assertEqual(self.assess()["status"], "over_budget")

    def test_reversed_and_diagonal(self):
        self.rows = dict(reversed(list(self.rows.items())))
        self.tail.update(startY=350)
        self.spec["supply"].update(start=[700, 350], end=[100, 200])
        self.assertEqual(self.assess()["legs"]["supply"]["length_mm"], 16.51)

    def test_different_cross_sections_and_target_on_return(self):
        self.spec["supply"], self.spec["return"] = self.spec["return"], self.spec["supply"]
        self.spec["supply"]["finished_um"] = 7
        self.assertEqual(self.assess()["smallest_area"]["segments"][0]["net"], "GND")

    def test_unknown_and_bad_scalars(self):
        for field, value in [("document", "wrong"), ("max_drop_mv", 0), ("amps", True),
                             ("temp_c", 201), ("amps", D("1e-17")), ("amps", "1"), ("extra", 5)]:
            with self.subTest(field=field), patch.dict(self.spec, {field: value}), self.assertRaises(ValueError):
                self.assess()
        for delta in (dict(layer=True), dict(end=[500, 200]), dict(finished_um=-1), dict(start=[100])):
            with patch.dict(self.spec["supply"], delta), self.assertRaises(ValueError):
                self.assess()
        self.req["id"] = "outside"
        with self.assertRaises(ValueError):
            self.assess()

    def test_invalid_lines(self):
        for delta in (dict(layerId=2), dict(endX=501), dict(startX=500), dict(width=0),
                      dict(yAxisDirection="down"), dict(locked=None)):
            with patch.dict(self.tail, delta), self.assertRaises(ValueError):
                self.assess()
        self.tail.update(startX=400)
        self.spec["supply"]["end"] = [400, 200]
        with self.assertRaisesRegex(ValueError, "折返"):
            self.assess()

    def test_branches_loops_and_unsupported_copper(self):
        for x in (500, 300, 700):
            self.extra(startX=x, endX=x, endY=250)
            with self.assertRaises(ValueError):
                self.assess()
        self.extra(startX=100)
        with self.assertRaises(ValueError):
            self.assess()
        for kind in ("VIA", "ARC", "POUR", "PAD"):
            self.rows[self.doc, "extra"] = (8, {"type": kind}, {"netName": "GND"})
            with self.assertRaisesRegex(ValueError, kind):
                self.assess()

    def test_widening_creates_contact_at_equality(self):
        self.tail.update(startX=500, startY=210)
        self.extra(startX=500, startY=210, endX=100, endY=210, width=4)
        self.spec["supply"]["end"] = [100, 210]
        self.req["to_mil"] = 15
        self.assess()
        self.req["to_mil"] = 16
        with self.assertRaisesRegex(ValueError, "非相邻"):
            self.assess()

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_guard_and_audit(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            src, out, budget = (Path(tmp)/n for n in ("in.epcb2", "out.epcb2", "budget.json"))
            src.write_bytes(self.data)
            args = SimpleNamespace(mode="widen", source=src, candidate=out, dc_budget=budget,
                                   request=DATA/"change.json", min_clearance_mil="6")
            budget.write_text(json.dumps(self.spec), encoding="utf8")
            self.assertEqual(native.run(args, "cli")[1], 1)
            self.assertFalse(out.exists())
            self.spec["max_drop_mv"] = 60
            budget.write_text(json.dumps(self.spec), encoding="utf8")
            args.min_clearance_mil = "84"
            self.assertEqual(native.run(args, "cli")[1], 1)
            self.assertFalse(out.exists())
            args.min_clearance_mil = "6"
            self.assertEqual(native.run(args, "cli")[1], 0)
            expected = native.plan(self.data, self.req)
            args.mode = "audit"
            self.assertEqual(native.run(args, "cli")[1], 0)
            args.dc_budget = DATA/"budget.json"
            self.assertEqual(native.run(args, "cli")[1], 1)
            self.assertEqual(out.read_bytes(), expected)
            self.assertEqual(src.read_bytes(), self.data)
