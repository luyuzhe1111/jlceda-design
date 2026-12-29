"""Controlled PCB cuts use exact distances. The CLI integration is in verify.py."""
from decimal import Decimal
from itertools import product
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples/native"
sys.path.insert(0, str(ROOT / "jlceda-design/scripts"))
import native
import pcb_corner
import trace_bends


class CornerTests(unittest.TestCase):
    def setUp(self):
        self.data = (DATA / "corner.epcb2").read_bytes()
        self.req = json.loads((DATA / "cut-30.json").read_bytes())

    def plan(self, data=None, **changes):
        return pcb_corner.plan(self.data if data is None else data, dict(self.req, **changes),
                               native.records, native.replace_number, native.geometry_number,
                               native.squared_distance, pad_geometry=native.smd_geometry)

    def change(self, line, **fields):
        rows = self.data.splitlines()
        head, body = rows[line-1].split(b"||")
        rows[line-1] = head + b"||" + json.dumps(dict(json.loads(body[:-1]), **fields)).encode() + b"|"
        return b"\n".join(rows) + b"\n"

    def test_via_limit_and_bytes(self):
        good, summary = self.plan()
        self.assertEqual(good, self.plan()[0])
        before, after = self.data.splitlines(), good.splitlines()
        self.assertEqual(after[:4]+after[6:9], before[:4]+before[6:])
        self.assertEqual(after[4], before[4].replace(b'"endX":300', b'"endX":270'))
        self.assertEqual(after[5], before[5].replace(b'"startY":200', b'"startY":230'))
        self.assertEqual(summary["closest"]["VIA"]["after_mil"], 20.355339)
        self.assertEqual(summary["shorter_mil"], 17.573593)
        rejected, info = self.plan(setback_mil=50)
        self.assertIsNone(rejected)
        self.assertEqual(info["failed_lines"], [9])
        self.assertEqual(info["closest"]["VIA"]["after_mil"], 6.213203)

    def test_four_orientations_either_storage_order_and_layer(self):
        for sx, sy, r1, r2, layer in product([-1, 1], [-1, 1], [0, 1], [0, 1], [1, 2]):
            rows = self.data.splitlines()[:6]
            for index, far, rev in [(4, (300+sx*200, 200), r1), (5, (300, 200+sy*200), r2)]:
                head, body = rows[index].split(b"||")
                a, b = (far, (300, 200)) if rev else ((300, 200), far)
                obj = dict(json.loads(body[:-1]), startX=a[0], startY=a[1], endX=b[0], endY=b[1], layerId=layer)
                rows[index] = head+b"||"+json.dumps(obj).encode()+b"|"
            candidate, info = self.plan(b"\n".join(rows)+b"\n", layer=layer)
            self.assertEqual(info["diagonal_mil"], [(300+sx*30, 200), (300, 200+sy*30)])
            check = trace_bends.inspect(dict(native.records(candidate)), native.geometry_number)
            self.assertEqual((check["inner_135"], check["pairs"]), (2, 2))

    def test_boundary_decision_precedes_rounding(self):
        self.assertIsNotNone(self.plan(line_gap_mil=90)[0])
        candidate, result = self.plan(line_gap_mil=Decimal("90.0000000000000001"))
        self.assertIsNone(candidate)
        self.assertEqual(result["failed_lines"], [8])
        self.assertIsNone(self.plan(via_gap_mil=Decimal("20.3553391"))[0])
        self.assertIsNotNone(self.plan(via_gap_mil=Decimal("20.3553390"))[0])

    def test_other_layer_and_changed_region(self):
        crossing = dict(startX=275, startY=215, endX=295, endY=215)
        self.assertIsNone(self.plan(self.change(8, **crossing))[0])
        self.assertIsNotNone(self.plan(self.change(8, **crossing, layerId=2))[0])
        for data in [self.change(8, netName="VCC_3V3", **crossing),
                     self.change(9, netName="VCC_3V3", centerX=300, centerY=200)]:
            with self.assertRaisesRegex(ValueError, "同网"):
                self.plan(data)

    def test_unsafe_inputs_do_not_create_a_plan(self):
        for data in [self.change(5, locked=True), self.change(6, groupId="g"),
                     self.change(4, differentialName="usb"), self.change(4, equalLengthGroupName="bus"),
                     self.change(6, width=11), self.change(5, endX=301),
                     self.change(9, viaType="BLIND"), self.change(6, yAxisDirection="down"),
                     self.change(5, extra=1), self.change(6, endX=401),
                     self.data.replace(b'"type":"VIA"', b'"type":"PAD"')]:
            with self.assertRaises(ValueError):
                self.plan(data)
        for delta in [dict(extra=0), dict(ids=self.req["ids"]*2), dict(layer=True), dict(width_mil=11),
                      dict(setback_mil=200), dict(setback_mil=0), dict(via_gap_mil=False), dict(line_gap_mil=0)]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.plan(**delta)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_block_output_protection_and_modified_candidate(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cut.epcb2"
            args = SimpleNamespace(mode="chamfer", source=DATA / "corner.epcb2",
                                   request=DATA / "cut-50.json", candidate=out)
            self.assertEqual(native.run(args, "cli")[1], 1)
            self.assertFalse(out.exists())
            args.request = DATA / "cut-30.json"
            self.assertEqual(native.run(args, "cli")[1], 0)
            with self.assertRaises(FileExistsError):
                native.run(args, "cli")
            drift = out.read_bytes().replace(b'"locked":true', b'"locked":false', 1)
            out.write_bytes(drift)
            args.mode = "audit-chamfer"
            report, status = native.run(args, "cli")
            self.assertEqual((status, report["unexpected"][0]["fileLine"]), (1, 8))
            self.assertEqual(out.read_bytes(), drift)


class PadTests(unittest.TestCase):
    change = CornerTests.change
    plan = CornerTests.plan

    def setUp(self):
        self.data = (DATA / "corner-pad.epcb2").read_bytes()
        self.req = json.loads((DATA / "cut-pad-30.json").read_bytes())

    def test_pad_before_and_after(self):
        candidate, report = self.plan()
        self.assertIsNone(candidate)
        self.assertEqual(report["failed_lines"], [10])
        entry = report["closest"]["PAD"]
        self.assertEqual((entry["num"], entry["before_mil"], entry["after_mil"]), ("1", 19, 7.727922))
        self.assertFalse(entry["contact"])
        board, report = self.plan(setback_mil=20)
        self.assertEqual(report["off_layer_pads"], 1)
        self.assertEqual(board.splitlines()[7:11], self.data.splitlines()[7:11])
        self.assertEqual(report["closest"]["PAD"]["after_mil"], 14.79899)
        self.assertIsNone(self.plan(self.change(11, layerId=1), setback_mil=20)[0])

    def test_pad_boundary_and_kept_trace(self):
        for limit, passes in [("7.72792205", True), ("7.72792207", False)]:
            self.assertEqual(self.plan(pad_gap_mil=Decimal(limit))[0] is not None, passes)
        keep = self.change(10, centerX=135, centerY=223)
        self.assertIsNotNone(self.plan(keep)[0])
        self.assertIsNone(self.plan(keep, pad_gap_mil=Decimal("8.00000001"))[0])

    def test_shapes_and_orientation(self):
        for shape in [dict(padType="RECT", width=20, height=20, radius=4),
                      dict(padType="ELLIPSE", width=20, height=20),
                      dict(padType="OVAL", width=20, height=10)]:
            self.assertIsNotNone(self.plan(self.change(10, defaultPad=shape))[0])
        rect = dict(padType="RECT", width=40, height=10, radius=0)
        for angle, ok in [(0, True), (90, False)]:
            board, _ = self.plan(self.change(10, centerX=150, centerY=228, defaultPad=rect, padAngle=angle))
            self.assertEqual(board is not None, ok)

    def test_contact_and_branch(self):
        candidate, report = self.plan(self.change(10, centerX=285, centerY=215))
        self.assertIsNone(candidate)
        pad = report["closest"]["PAD"]
        self.assertTrue(pad["contact"])
        self.assertEqual(pad["after_mil"], 0)
        for x, y in [(300, 200), (285, 215)]:
            with self.assertRaisesRegex(ValueError, "同网"):
                self.plan(self.change(10, netName="VCC_3V3", centerX=x, centerY=y))

    def test_unresolved_pad_and_missing_limit(self):
        for delta in [dict(layerId=12), dict(hole={}), dict(specialPad=[{}]), dict(padOffsetY=1),
                      dict(padAngle=45), dict(unusedInnerLayers=[1]), dict(defaultPad=dict(padType="POLYGON"))]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.plan(self.change(10, **delta), setback_mil=20)
        del self.req["pad_gap_mil"]
        with self.assertRaisesRegex(ValueError, "pad_gap_mil"):
            self.plan()

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_read_only_comparison_and_invalid_choices(self, check):
        args = SimpleNamespace(mode="chamfer-options", source=DATA / "corner-pad.epcb2",
                               request=DATA / "cut-pad-30.json", alternatives_mil=["29", "20"])
        with patch.object(native, "replace_number", side_effect=AssertionError):
            result, status = native.run(args, "cli")
            self.assertEqual((status, result["comparison"]["passing_mil"]), (1, [20, 29]))
            self.assertNotIn("created", result)
            args.request = DATA / "cut-pad-20.json"
            args.alternatives_mil = ["10"]
            self.assertEqual(native.run(args, "cli")[1], 0)
        for bad in [[], ["0"], ["20"], ["21"], ["-1"], ["2.5"], ["2", "02"], list(map(str, range(1, 17)))]:
            args.alternatives_mil = bad
            with self.assertRaises(ValueError):
                native.run(args, "cli")
        self.assertEqual(args.source.read_bytes(), self.data)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_readback_and_changed_pad(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "copy.epcb2"
            args = SimpleNamespace(mode="chamfer", source=DATA / "corner-pad.epcb2",
                                   request=DATA / "cut-pad-20.json", candidate=out)
            self.assertEqual(native.run(args, "cli")[1], 0)
            with self.assertRaises(FileExistsError):
                native.run(args, "cli")
            args.mode = "audit-chamfer"
            self.assertEqual(native.run(args, "cli")[1], 0)
            out.write_bytes(out.read_bytes().replace(b'"centerX":266', b'"centerX":267'))
            report, status = native.run(args, "cli")
            self.assertEqual((status, report["unexpected"][0]["fileLine"]), (1, 10))
