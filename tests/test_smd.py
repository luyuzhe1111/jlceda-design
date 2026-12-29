"""Outer-layer copper to board-level SMD pad geometry, independent of editor state."""
from fractions import Fraction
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


class PadTests(unittest.TestCase):
    def setUp(self):
        self.raw = (DATA / "pads.epcb2").read_bytes()
        self.req = json.loads((DATA / "change.json").read_bytes())
        self.pad = json.loads(self.raw.splitlines()[10].split(b"||")[1][:-1])

    def result(self, threshold="8", **updates):
        lines = self.raw.splitlines(keepends=True)
        lines[10] = lines[10].split(b"||")[0]+b"||"+json.dumps({**self.pad, **updates}).encode()+b"|\n"
        return native.clearance(b"".join(lines), self.req, threshold, smd=True)

    def test_finite_end_corner_boundary_and_existing_violation(self):
        for limit, count, new in [("7", 0, 0), ("7.00000000000000001", 1, 1), ("10.1", 1, 0)]:
            r = self.result(limit)
            self.assertEqual((r["compared"], r["off_layer"]), (1, 1))
            self.assertEqual((r["violations"], r["newly_below"]), (count, new))
            self.assertEqual((r["closest"]["before_mil"], r["closest"]["after_mil"]), (10, 7))

    def test_rounded_corner_and_fully_contained_segment(self):
        self.pad["defaultPad"]["radius"] = 3
        self.assertEqual(native.smd_geometry((100, 200), (500, 200), self.pad), (15**2+12**2, 6))
        self.assertEqual(native.smd_geometry((520, 220), (523, 222), self.pad), (0, 6))
        self.assertEqual(native.smd_geometry((500, 200), (550, 250), self.pad), (0, 6))
        near = self.result(centerX=200, centerY=200)["closest"]
        self.assertTrue(near["contact"])
        self.assertEqual(near["after_mil"], 0)

    def test_oval_rotations_and_circle(self):
        oval = dict(padType="OVAL", width=30, height=10)
        for angle, gap in [(0, 17), (90, 7), (-90, 7), (360, 17)]:
            r = self.result(centerX=300, centerY=230, padAngle=angle, defaultPad=oval)
            self.assertEqual(r["closest"]["after_mil"], gap)
        disk = dict(padType="ELLIPSE", width=20, height=20)
        r = self.result(centerX=300, centerY=230, padAngle=13, defaultPad=disk)
        self.assertEqual(r["closest"]["after_mil"], 12)

    def test_oblique_segment_against_straight_edge(self):
        self.pad.update(centerX=0, centerY=0)
        self.assertEqual(native.smd_geometry((10, 15), (15, 10), self.pad), (Fraction(25, 2), 0))
        self.assertEqual(native.smd_geometry((-20, 15), (20, 15), self.pad), (25, 0))

    def test_no_comparison_is_not_a_pass(self):
        for changes in [dict(layerId=2), dict(layerId=12), dict(netName="VCC_3V3")]:
            self.assertEqual(self.result(**changes)["status"], "no_comparison")
        self.assertEqual(self.result(layerId=12)["multilayer_excluded"], 1)
        self.assertEqual(self.result(netName="")["compared"], 1)

    def test_unresolved_and_invalid(self):
        for changes in [dict(padAngle=45), dict(hole={}), dict(padOffsetY=1),
                        dict(specialPad=[{}]), dict(defaultPad=dict(padType="POLYGON")),
                        dict(defaultPad=dict(padType="ELLIPSE", width=6, height=4))]:
            r = self.result(**changes)
            self.assertEqual((r["status"], r["unresolved_count"]), ("unresolved_pad", 1))
            self.assertEqual(r["unresolved"][0]["fileLine"], 11)
        for changes in [dict(layerId=True), dict(layerId=47), dict(padAngle=False),
                        dict(defaultPad=dict(padType="RECT", width=20, height=15, radius=8))]:
            with self.assertRaises(ValueError):
                self.result(**changes)

    def test_board_coordinates_and_unexpanded_components(self):
        raw = self.raw+b'{"type":"COMPONENT","id":"demo","ticket":13}||{}|\n'
        r = native.clearance(raw, self.req, "6", smd=True)
        self.assertEqual(r["components_not_expanded"], 1)
        self.assertEqual(native.clearance(raw, self.req, "6", vias=True)["closest"]["after_mil"], 6)
        self.assertEqual(native.clearance(raw, self.req, "6")["closest"]["after_mil"], 83)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_stop_on_uncertain_shape_even_with_a_comparable_pad(self, check):
        raw = self.raw.replace(b'"layerId":2', b'"layerId":1')
        raw = raw.replace(b'"padType":"ELLIPSE","width":20', b'"padType":"ELLIPSE","width":22')
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "pcb.epcb2"
            source.write_bytes(raw)
            args = SimpleNamespace(mode="widen", source=source, request=DATA / "change.json",
                                   candidate=Path(tmp) / "new.epcb2", min_smd_clearance_mil="7")
            report, code = native.run(args, "test")
            r = report["smd_clearance"]
            self.assertEqual((code, r["status"], r["compared"]), (1, "unresolved_pad", 1))
            self.assertFalse(args.candidate.exists())
            self.assertEqual(source.read_bytes(), raw)
