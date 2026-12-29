"""Reproduce published previews and test their limits without a desktop client."""
import json
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
SCRIPT = ROOT / "jlceda-design" / "scripts" / "preview.py"
sys.path.insert(0, str(SCRIPT.parent))
import preview


class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "detail.svg"
        self.change = json.loads((DATA / "change.json").read_bytes())
        self.vias = (DATA / "vias.epcb2").read_bytes()

    def run_tool(self, code, kind, source, request, *args):
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), kind, str(DATA / source),
                               str(DATA / request), str(self.out), *args],
                              cwd=self.out.parent, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)

    def test_reproduce_public_examples(self):
        for kind, source, order, options, text in [
                ("tee", "tee-neighbor.esch2", "tee-order.json", [], "邻线冲突 1 段"),
                ("chamfer", "corner-pad.epcb2", "cut-pad-30.json",
                 ["--alternatives-mil", "15", "20", "25", "29"], "第 10 行  ·  不足"),
                ("route", "neighbor.esch2", "reroute.json", [], "长度 36  ·  4 个折点"),
                ("smd", "pads.epcb2", "change.json", ["--minimum-mil", "8"], "净距 7 mil  ·  不足"),
                ("wire", "gap.esch2", "repair.json", [], "10 mil → 0 mil"),
                ("line", "tight.epcb2", "change.json", ["--minimum-mil", "6"], "净距 5 mil"),
                ("via", "vias.epcb2", "change.json", ["--minimum-mil", "7"], "净距 6 mil")]:
            with self.subTest(kind=kind):
                self.out = self.out.with_name(kind+".svg")
                self.run_tool(0, kind, source, order, *options)
                self.assertEqual(self.out.read_bytes(), (ROOT / "docs" / "images" /
                                 ("preview-"+kind+".svg")).read_bytes())
                svg = ET.parse(self.out)
                self.assertIn(text, "".join(svg.getroot().itertext()))
                self.assertFalse(any(tag.tag.endswith("script") or "href" in tag.attrib
                                     for tag in svg.iter()))

    def test_no_overwrite_or_implicit_threshold(self):
        self.run_tool(2, "via", "vias.epcb2", "change.json")
        self.run_tool(2, "line", "tight.epcb2", "change.json", "--minimum-mil", "0")
        self.run_tool(2, "wire", "gap.esch2", "repair.json", "--minimum-mil", "1")
        self.run_tool(2, "wire", "base.esch2", "repair.json")
        self.assertFalse(self.out.exists())
        self.out.write_bytes(b"keep")
        self.run_tool(2, "wire", "gap.esch2", "repair.json")
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_approval_not_inferred_from_svg(self):
        equal = preview.copper(self.vias, self.change, "6", True)
        self.assertIn("净距 6 mil  ·  达标", equal)
        self.assertIn("净距 6 mil  ·  不足", preview.copper(self.vias, self.change, "7", True))
        with self.assertRaises(ValueError):
            preview.copper(self.vias, self.change, "6.000000000001", True)

    def test_unknown_or_inapplicable_layers_fail_closed(self):
        with self.assertRaises(ValueError):
            preview.copper(self.vias.replace(b'"ruleName":"L2_L3"', b'"ruleName":"?"'),
                           self.change, "7", True)
        with self.assertRaises(ValueError):
            preview.copper((DATA / "base.epcb2").read_bytes(), self.change, "6", True)

    def test_private_fields_not_exported(self):
        marker = "<script>confidential</script>"
        data = self.vias.replace(b"VCC_3V3", marker.encode())
        result = preview.copper(data, {**self.change, "net": marker}, "7", True)
        ET.fromstring(result)
        for v in ("confidential", self.change["id"], self.change["document"], "GND"):
            self.assertNotIn(v, result)

    def test_route_view_has_no_input_labels(self):
        order = json.loads((DATA / "reroute.json").read_bytes())
        secret = "<script>hidden</script>"
        data = (DATA / "neighbor.esch2").read_bytes().replace(b"LED_A", secret.encode())
        for pin in order["route"]["pins"]:
            pin["net"] = secret
        view, summary = preview.route_view(data, order)
        ET.fromstring(view)
        for token in ("hidden", "R1.2", "GND", "reserved", order["id"], order["group"], order["document"]):
            self.assertNotIn(token, view)
        self.assertEqual(summary["visible_neighbors"], 1)
        self.assertEqual(summary["planned_length"], 36)
        self.assertEqual(summary["original_length"], 20)
        # Neighbor geometry must be identical after Y-axis normalization.
        flipped = data.replace(b'"startY":45', b'"startY":-45').replace(
            b'"endY":50', b'"endY":-50')
        lines = flipped.splitlines(keepends=True)
        lines[7] = lines[7].replace(b'"up"', b'"down"')
        self.assertEqual(preview.route_view(b"".join(lines), order), (view, summary))

    def test_clipping_both_ends_and_parallel_lines(self):
        box = (0, 0, 10, 10)
        for a, b, expected in [
                ((5, -10**12), (5, 10**12), [(5, 0), (5, 10)]),
                ((12, 12), (-3, -3), [(10, 10), (0, 0)]),
                ((-5, 5), (5, -5), [(0, 0), (0, 0)]),
                ((-1, 0), (-1, 2), None),
                ((2, 11), (11, 2), [(3, 10), (10, 3)]),
                ((1, 3), (1, 3), [(1, 3), (1, 3)])]:
            self.assertEqual(preview.clip_segment(a, b, box), expected)

    def test_route_rejects_wrong_inputs_and_existing_file(self):
        for page in ("cross.esch2", "base.esch2", "vias.epcb2"):
            self.run_tool(2, "route", page, "reroute.json", "--json")
        self.run_tool(2, "route", "neighbor.esch2", "reroute.json", "--minimum-mil", "5")
        self.assertFalse(self.out.exists())
        self.out.write_bytes(b"preserve")
        self.run_tool(2, "route", "neighbor.esch2", "reroute.json")
        self.assertEqual(self.out.read_bytes(), b"preserve")

    def test_route_uses_window_and_rejects_unreadable_scale(self):
        order = json.loads((DATA / "reroute.json").read_bytes())
        data = (DATA / "neighbor.esch2").read_bytes()
        outside = data.replace(b'"startY":45', b'"startY":51').replace(b'"endY":50', b'"endY":55')
        drawing, summary = preview.route_view(outside, order)
        self.assertEqual(summary["visible_neighbors"], 0)
        self.assertEqual(summary["planned_length"], 32)
        self.assertIn("窗内邻线 0 段", drawing)
        order["route"]["bounds"][2] = 500
        with self.assertRaisesRegex(ValueError, "栅格过密"):
            preview.route_view(data, order)

    def test_tee_matches_native_readback_without_publishing_labels(self):
        data = (DATA / "tee-neighbor.esch2").read_bytes()
        order = json.loads((DATA / "tee-order.json").read_bytes())
        _, plan = preview.native.reroute_plan(data, order, tee=True)
        svg, info = preview.tee_view(data, order)
        self.assertEqual(info["junction"], plan["tee"]["at"])
        self.assertEqual(info["third"], plan["tee"]["third"]["at"])
        self.assertEqual(info["closest"], plan["line_avoidance"]["closest"])
        self.assertEqual(info["conflict_lines"], [8])
        self.assertEqual(info["draft_junction"], [56, 46])
        self.assertEqual(svg.count(preview.RED), 3)
        secret = "<script>secret</script>"
        for pin in order["route"]["pins"]:
            pin["net"] = secret
        order["route"]["pins"][2]["id"] = secret
        order["route"]["avoid"][0]["id"] = secret + "2"
        changed = data.replace(b"LED_A", secret.encode())
        self.assertEqual(preview.tee_view(changed, order), (svg, info))
        for token in ("TP1", "GND", "LED_A", "reserved", "secret", order["document"], order["id"]):
            self.assertNotIn(token, svg)

    def test_tee_neighbor_axis_and_exact_margin(self):
        data = (DATA / "tee-neighbor.esch2").read_bytes()
        order = json.loads((DATA / "tee-order.json").read_bytes())
        rows = data.splitlines(keepends=True)
        rows[7] = rows[7].replace(b'"up"', b'"down"').replace(b'Y":5', b'Y":-5')
        self.assertEqual(preview.tee_view(b"".join(rows), order), preview.tee_view(data, order))
        for x, count in [(b"55", 1), (b"54.99999999999999999", 0)]:
            shifted = data.replace(b'X":56', b'X":'+x)
            _, info = preview.tee_view(shifted, order)
            self.assertEqual(info["draft_conflicts"], count)
            self.assertEqual(info["junction"], [64 if count else 56, 46])

    def test_tee_different_obstacles_and_flat_trunk(self):
        data = (DATA / "straight.esch2").read_bytes()
        order = json.loads((DATA / "tee-order.json").read_bytes())
        order["route"]["avoid"] = []
        svg, info = preview.tee_view(data, order)
        self.assertEqual(info["draft_junction"], info["junction"])
        self.assertEqual(info["junction"], [60, 40])
        self.assertEqual(info["segments"], 3)
        self.assertIsNone(info["closest"])
        self.assertNotIn(preview.RED, svg)
        order["route"]["bounds"][2] = 500
        with self.assertRaisesRegex(ValueError, "栅格过密"):
            preview.tee_view(data, order)

    def test_tee_invalid_order_closed_path_and_existing_output(self):
        data = (DATA / "tee-neighbor.esch2").read_bytes()
        blocked = self.out.with_suffix(".esch2")
        blocked.write_bytes(data.replace(b'"startX":56,"startY":51,"endX":56,"endY":55',
                                         b'"startX":60,"startY":59,"endX":60,"endY":61'))
        self.run_tool(2, "tee", blocked, "tee-order.json", "--json")
        self.run_tool(2, "tee", "tee-neighbor.esch2", "reroute.json")
        self.run_tool(2, "tee", "tee-neighbor.esch2", "tee-order.json", "--minimum-mil", "1")
        self.assertFalse(self.out.exists())
        self.out.write_bytes(b"keep")
        self.run_tool(2, "tee", "tee-neighbor.esch2", "tee-order.json", "--json")
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_chamfer_rounding_keeps_exact_decisions(self):
        data = (DATA / "corner-pad.epcb2").read_bytes()
        order = json.loads((DATA / "cut-pad-30.json").read_bytes())
        for limit, below in [("7.72792205", False), ("7.72792207", True)]:
            svg, summary = preview.chamfer_view(data, dict(order, pad_gap_mil=Decimal(limit)), ["29"])
            self.assertIn("7.728", svg)
            self.assertEqual("拦截" in svg, below)
            self.assertEqual(summary["options"][-1]["nearest"]["PAD"]["below"], below)
            self.assertEqual(summary["passing_mil"], [29] if below else [29, 30])

    def test_chamfer_no_source_labels_and_matches_shared_calculation(self):
        data = (DATA / "corner-pad.epcb2").read_bytes()
        order = json.loads((DATA / "cut-pad-30.json").read_bytes())
        choices = ["29", "15", "25", "20"]
        svg, report = preview.chamfer_view(data, order, choices)
        native_report = preview.native.chamfer_options(data, order, choices)
        self.assertEqual(report["passing_mil"], [15, 20, 25, 29])
        self.assertEqual(report["target_status"], native_report["status"])
        for row, full in zip(report["options"], native_report["options"]):
            self.assertEqual(row["setback_mil"], full["setback_mil"])
            for key, near in row["nearest"].items():
                self.assertEqual(near, {k: full["closest"][key][k] for k in near})
        private = data.replace(b"GND", b"<script>secret</script>").replace(b'"num":"1"', b'"num":"secret"')
        self.assertEqual(preview.chamfer_view(private, order, choices), (svg, report))
        for token in ("VCC_3V3", "secret", "GND", order["document"], *order["ids"]):
            self.assertNotIn(token, svg + json.dumps(report))

    def test_chamfer_contact_and_multiple_blockers(self):
        data = (DATA / "corner-pad.epcb2").read_bytes().replace(
            b'"centerX":266,"centerY":234', b'"centerX":285,"centerY":215')
        order = json.loads((DATA / "cut-pad-30.json").read_bytes())
        svg, report = preview.chamfer_view(data, dict(order, line_gap_mil=91), ["20"])
        self.assertEqual(report["passing_mil"], [])
        self.assertTrue(report["options"][-1]["nearest"]["PAD"]["contact"])
        self.assertEqual(report["options"][-1]["violations"], 2)
        self.assertIn("接触", svg)
        self.assertIn("第 8 行  ·  不足", svg)

    def test_chamfer_no_neighbor_and_full_set(self):
        data = (DATA / "corner.epcb2").read_bytes()
        order = json.loads((DATA / "cut-50.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "没有可比较"):
            preview.chamfer_view(b"".join(data.splitlines(keepends=True)[:6]), order, ["5"])
        svg, result = preview.chamfer_view(data, order, list(map(str, range(1, 16))))
        self.assertEqual(len(result["options"]), 16)
        self.assertIn("无比较对象", svg)
        root = ET.fromstring(svg)
        height = int(root.get("height"))
        for text in root.findall("{*}text"):
            self.assertLess(float(text.get("y")), height)

    def test_chamfer_requires_options_and_protects_outputs(self):
        args = ("chamfer", "corner-pad.epcb2", "cut-pad-30.json")
        for options in [[], ["--alternatives-mil", "20", "020"], ["--alternatives-mil", "30"],
                        ["--alternatives-mil", "20", "--minimum-mil", "1"]]:
            self.run_tool(2, *args, *options, "--json")
        self.run_tool(2, "via", "vias.epcb2", "change.json", "--minimum-mil", "7", "--alternatives-mil", "5")
        self.assertFalse(self.out.exists())
        self.out.write_bytes(b"keep")
        self.run_tool(2, *args, "--alternatives-mil", "20", "--json")
        self.assertEqual(self.out.read_bytes(), b"keep")

    def pad_input(self, **updates):
        lines = (DATA / "pads.epcb2").read_bytes().splitlines(keepends=True)
        head, raw = lines[10].split(b"||")
        pad = json.loads(raw[:-2])
        lines[10] = head+b"||"+json.dumps({**pad, **updates}).encode()+b"|\n"
        return b"".join(lines)

    def test_pad_boundary_and_failure_to_resolve(self):
        data = self.pad_input()
        svg, result = preview.smd_view(data, self.change, "7")
        self.assertFalse(result["below"])
        self.assertIn("净距 7 mil  ·  达标", svg)
        for raw, limit in [(data, "7.000000000001"), (self.pad_input(padAngle=45), "7"),
                           (self.pad_input(layerId=2), "7"), (self.pad_input(netName="VCC_3V3"), "7")]:
            with self.assertRaises(ValueError):
                preview.smd_view(raw, self.change, limit)
        self.run_tool(2, "smd", "pads.epcb2", "change.json")
        self.assertFalse(self.out.exists())

    def test_smd_rounded_capsules_and_contact(self):
        for shape, angle, expected in [
                (dict(padType="OVAL", width=30, height=10), 0, 17),
                (dict(padType="OVAL", width=30, height=10), 90, 7),
                (dict(padType="RECT", width=30, height=10, radius=2), -90, 7),
                (dict(padType="ELLIPSE", width=20, height=20), 17, 12)]:
            data = self.pad_input(defaultPad=shape, padAngle=angle, centerX=300, centerY=230)
            svg, result = preview.smd_view(data, self.change, "8")
            self.assertEqual(result["after_mil"], expected)
            self.assertIn("线段中部", svg)
            ET.fromstring(svg)
        for y in (200, 218):
            data = self.pad_input(centerX=310, centerY=y)
            svg, result = preview.smd_view(data, self.change, "8")
            self.assertTrue(result["contact"])
            self.assertEqual(result["after_mil"], 0)
            self.assertIn("铜面接触", svg)
            ET.fromstring(svg)

    def test_witness_reproduces_finite_segment_distance(self):
        from random import Random
        rng = Random(147)
        for _ in range(160):
            a, b = [(rng.randrange(-40, 41), rng.randrange(-40, 41)) for _ in range(2)]
            pad = dict(hole=None, specialPad=[], padAngle=rng.choice([0, 90]),
                       centerX=0, centerY=0, padOffsetX=0, padOffsetY=0,
                       defaultPad=dict(padType="RECT", width=20, height=10, radius=rng.choice([0, 3, 5])))
            p, q = preview.nearest_core_points(a, b, preview.native.smd_core(pad))
            self.assertEqual(sum((x-y)**2 for x, y in zip(p, q)), preview.native.smd_geometry(a, b, pad)[0])
            self.assertEqual(preview.native.squared_distance(a, b, p, p), 0)

    def test_vertical_wire_normalizes_y_direction(self):
        rows = (DATA / "base.esch2").read_bytes().splitlines(keepends=True)
        rows[5] = (rows[5].replace(b'"startY":100', b'"startY":-101')
                   .replace(b'"endY":160', b'"endY":-160').replace(b'"up"', b'"down"'))
        fix = json.loads((DATA / "repair.json").read_bytes())
        fix.update(id=fix["mate"], mate=fix["id"], endpoint="start", to=[140, 100])
        fix["from"] = [140, 101]
        result = preview.wire(b"".join(rows), fix)
        self.assertIn("起点坐标  ( 140, 101 )", result)
        self.assertIn("起点坐标  ( 140, 100 )", result)
        self.assertIn("10 mil → 0 mil", result)
