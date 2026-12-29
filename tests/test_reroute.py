"""Local schematic re-routing with a named WIRE and hidden NET attribute."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native


class RerouteTests(unittest.TestCase):
    def setUp(self):
        self.data = (FIX / "straight.esch2").read_bytes()
        self.order = json.loads((FIX / "reroute.json").read_bytes())

    def test_only_target_and_new_segments_are_changed(self):
        expected, report = native.reroute_plan(self.data, self.order)
        self.assertEqual(native.reroute_plan(self.data, self.order)[0], expected)
        self.assertEqual(self.order["route"], json.loads((ROOT / "examples/led/route.json").read_bytes()))
        self.assertEqual(report["endpoints"], ((50, 40), (70, 40)))
        self.assertEqual(report["added"], 4)
        before, after = self.data.splitlines(), expected.splitlines()
        self.assertEqual(after[:4], before[:4])
        self.assertEqual(after[4], before[4].replace(b'"endX":70', b'"endX":54'))
        self.assertEqual(after[5], before[5])
        rows = dict(native.records(expected))
        self.assertEqual([h["ticket"] for _, h, _ in rows.values()], list(range(1, 11)))
        lines = [b for _, h, b in rows.values() if h["type"] == "LINE"]
        self.assertEqual({b["lineGroup"] for b in lines}, {self.order["group"]})
        points = [(50, 40), (54, 40), (54, 46), (68, 46), (68, 40), (70, 40)]
        self.assertEqual([native.wire_groups.endpoints(b) for b in lines], list(zip(points, points[1:])))

    def test_reject_ambiguous_or_protected_targets(self):
        for old, new in [(b'"WIRE"', b'"BUS"'), (b'"zIndex":1', b'"zIndex":1,"groupId":"combo"'),
                         (b'"zIndex":1', b'"zIndex":1,"locked":true'),
                         (b'"startX":50', b'"startX":50,"locked":true'),
                         (b'"endY":40', b'"endY":41'), (b'"up"', b'"down"'),
                         (b'"valueVisible":false', b'"valueVisible":true'),
                         (b'"LED_A"', b'"GND"'), (b'"NET"', b'"OTHER"'),
                         (b'"ticket":5', b'"ticket":5,"external":0')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                native.reroute_plan(self.data.replace(old, new, 1), self.order)
        with self.assertRaises(ValueError):
            native.reroute_plan(self.data.rsplit(b"\n", 2)[0]+b"\n", self.order)

    def test_no_path_or_unchanged_path(self):
        self.order["route"] = json.loads((ROOT / "examples/led/blocked.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "无可行路径"):
            native.reroute_plan(self.data, self.order)
        self.order["route"]["avoid"] = []
        with self.assertRaisesRegex(ValueError, "未改变"):
            native.reroute_plan(self.data, self.order)

    def neighbor(self, y, same_group=False):
        line = self.data.splitlines()[4]
        group = "a000000000000002"
        def record(kind, ticket, item, body):
            h = dict(type=kind, ticket=ticket, id=item)
            return (json.dumps(h)+"||"+json.dumps(body)+"|\n").encode()
        body = json.loads(line.split(b"||")[1][:-1])
        body.update(startX=58, endX=62, startY=y, endY=y, yAxisDirection="down")
        extra = b""
        if not same_group:
            extra = record("WIRE", 7, group, dict(zIndex=3))
            body["lineGroup"] = group
        return self.data+extra+record("LINE", 8, "a000000000000007", body)

    def test_implicit_branch_and_nearby_lines(self):
        for y, reason in [(-40, "原线接触"), (-46, "距离不足"), (-47, "距离不足")]:
            with self.subTest(y=y), self.assertRaisesRegex(ValueError, reason):
                native.reroute_plan(self.neighbor(y), self.order)
        with self.assertRaisesRegex(ValueError, "多段"):
            native.reroute_plan(self.neighbor(-49, True), self.order)
        base = self.neighbor(-48)
        candidate, info = native.reroute_plan(base, self.order)
        self.assertEqual(info["neighbors"], 1)
        self.assertEqual(base.splitlines()[6:8], candidate.splitlines()[6:8])

    def test_search_uses_normalized_coordinates_and_strict_margin(self):
        for y, length in [(-46, 36), (-47, 36), (-47.01, 32)]:
            data = self.neighbor(y)
            copy, report = native.reroute_plan(data, self.order, avoid_lines=True)
            self.assertEqual(report["length"], length, y)
            proof = report["line_avoidance"]
            self.assertEqual(proof["considered"], 1)
            self.assertEqual(proof["closest"]["fileLine"], 8)
            self.assertGreater(proof["closest"]["distance"], 1)
            self.assertEqual(copy.splitlines()[5:8], data.splitlines()[5:8])

    def test_subgrid_line_intersects_edge_but_misses_grid_nodes(self):
        data = self.neighbor(-43.5).replace(b'"startX": 58', b'"startX": 59').replace(
            b'"endX": 62', b'"endX": 59.5').replace(b'"endY": -43.5', b'"endY": -50')
        self.order["route"]["margin"] = 0
        copy, info = native.reroute_plan(data, self.order, avoid_lines=True)
        self.assertLess(min(y for x, y in info["line_avoidance"]["points"]), 40)
        self.assertEqual(copy.splitlines()[7], data.splitlines()[7])

    def test_closed_corridor_and_original_contact(self):
        data = (FIX / "neighbor.esch2").read_bytes()
        self.order["route"]["bounds"][1] = 34
        with self.assertRaisesRegex(ValueError, "无可行路径"):
            native.reroute_plan(data, self.order, avoid_lines=True)
        with self.assertRaisesRegex(ValueError, "原线接触"):
            native.reroute_plan(self.neighbor(-40), self.order, avoid_lines=True)

    def test_far_neighbor_does_not_change_result(self):
        data = self.neighbor(-52)
        expected, _ = native.reroute_plan(data, self.order)
        result, report = native.reroute_plan(data, self.order, avoid_lines=True)
        self.assertEqual(expected, result)
        self.assertEqual(report["line_avoidance"]["considered"], 0)
        self.assertIsNone(report["line_avoidance"]["closest"])

    def test_final_validation_catches_bad_planner_output(self):
        import route
        first = route.plan(self.order["route"])
        with patch.object(route, "plan", return_value=first), self.assertRaisesRegex(ValueError, "距离不足"):
            native.reroute_plan(self.neighbor(-46), self.order, avoid_lines=True)

    def test_native_style_and_new_id_collision(self):
        original = self.data.replace(b'"strokeWidth":null', b'"strokeWidth":0.1250')
        data, _ = native.reroute_plan(original, self.order)
        self.assertEqual(data.count(b'"strokeWidth":0.1250'), 5)
        new_id = json.loads(data.splitlines()[-1].split(b"||")[0])["id"]
        with self.assertRaisesRegex(ValueError, "编号冲突"):
            native.reroute_plan(original.replace(b"a000000000000006", new_id.encode()), self.order)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_existing_output_is_protected_and_audit_is_read_only(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "copy.esch2"
            args = SimpleNamespace(mode="reroute-wire", source=FIX / "straight.esch2",
                                   request=FIX / "reroute.json", candidate=out)
            report, code = native.run(args, "test")
            self.assertEqual(code, 0)
            self.assertTrue(report["exact"])
            with self.assertRaises(FileExistsError):
                native.run(args, "test")
            changed = out.read_bytes().replace(b'"LED_A"', b'"GND"')
            out.write_bytes(changed)
            args.mode = "audit-route"
            report, code = native.run(args, "test")
            self.assertEqual(code, 1)
            self.assertEqual(report["unexpected"][0]["actual_net"], "GND")
            self.assertEqual(out.read_bytes(), changed)
