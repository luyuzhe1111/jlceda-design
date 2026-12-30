"""Deterministic point-to-point schematic planning on synthetic pages."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LED = ROOT / "examples" / "led"
SCRIPTS = ROOT / "jlceda-design" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import route


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.job = json.loads((LED / "route.json").read_bytes())

    def test_deterministic_plan_and_source_coordinates(self):
        draft = route.plan(self.job)
        self.assertEqual(draft, route.plan(self.job))
        points = draft["wires"][0]["points"]
        self.assertEqual(points[0], [50, 40])
        self.assertEqual(points[-1], [70, 40])
        self.assertEqual(draft["source_line"], [x for pair in points for x in pair])
        self.assertEqual((draft["length"], draft["bends"]), (32, 4))
        self.assertEqual(len(points), 6)
        for a, b in zip(points, points[1:]):
            self.assertNotEqual(a, b)
            self.assertTrue(a[0] == b[0] or a[1] == b[1])
            for obj in self.job["avoid"]:
                x1, y1, x2, y2 = obj["box"]
                self.assertTrue(max(a[0], b[0]) < x1-1 or min(a[0], b[0]) > x2+1
                                or max(a[1], b[1]) < y1-1 or min(a[1], b[1]) > y2+1)

    def test_clear_path_and_blocked_window(self):
        self.job["avoid"] = []
        direct = route.plan(self.job)
        self.assertEqual((direct["source_line"], direct["bends"]), ([50, 40, 70, 40], 0))
        self.assertIsNone(route.plan(json.loads((LED / "blocked.json").read_bytes())))

    def test_segment_cannot_jump_over_thin_obstacle_or_touch_margin(self):
        self.job.update(bounds=[50, 40, 70, 40], margin=0, grid=10,
                        avoid=[dict(id="thin", box=[55, 40, 55, 40])])
        self.assertIsNone(route.plan(self.job))
        self.job["avoid"][0]["box"] = [55, 41, 55, 41]
        self.assertIsNotNone(route.plan(self.job))
        self.job["margin"] = 1
        self.assertIsNone(route.plan(self.job))

    def test_outward_direction_and_y_axis(self):
        self.job.update(bounds=[50, 40, 50, 50], avoid=[])
        self.job["pins"][0]["side"] = "top"
        self.job["pins"][1].update(side="bottom", x=50, y=50)
        self.assertEqual(route.plan(self.job)["source_line"], [50, 40, 50, 50])
        self.job["y_axis"] = "down"
        self.assertIsNone(route.plan(self.job))
        self.job["pins"][0]["side"] = "bottom"
        self.job["pins"][1]["side"] = "top"
        self.assertEqual(route.plan(self.job)["source_line"], [50, 40, 50, 50])

    def test_fewer_turns_win_equal_distance(self):
        self.job.update(avoid=[])
        self.job["pins"][1].update(side="bottom", y=48)
        draft = route.plan(self.job)
        self.assertEqual((draft["length"], draft["bends"]), (28, 1))
        self.assertEqual(draft["source_line"], [50, 40, 70, 40, 70, 48])

    def test_no_silent_snap_side_guess_or_net_change(self):
        for delta in [dict(x=69), dict(x=True), dict(x=70.1), dict(x=50), dict(x=88),
                      dict(side="unknown"), dict(net="GND"), dict(net=" LED_A"),
                      dict(id="R1.2"), dict(id="reserved"), dict(other=1)]:
            job = copy.deepcopy(self.job)
            job["pins"][1].update(delta)
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                route.plan(job)

    def test_invalid_limits_and_shape(self):
        for delta in [dict(bounds=[0, 0, 1000, 1000]), dict(bounds=[10, 10, 5, 5]),
                      dict(bounds=[2**54, 1, 2**54+10, 2]), dict(avoid=None), dict(margin=-1),
                      dict(grid=0), dict(grid=True), dict(y_axis="auto"), dict(extra=1)]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                route.plan({**self.job, **delta})

    def test_cli_refuses_overwrite_duplicate_keys_and_no_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "draft.json"
            source = Path(tmp) / "job.json"

            def run(code):
                args = [sys.executable, "-B", str(SCRIPTS / "route.py"), str(source), str(out)]
                p = subprocess.run(args, capture_output=True, timeout=10)
                self.assertEqual(p.returncode, code, p.stderr)
                return json.loads(p.stdout)["status"]

            source.write_bytes((LED / "blocked.json").read_bytes())
            self.assertEqual(run(1), "no_path")
            self.assertFalse(out.exists())
            source.write_text('{"grid":1,"grid":2}', encoding="utf-8")
            self.assertEqual(run(2), "error")
            source.write_bytes((LED / "route.json").read_bytes())
            self.assertEqual(run(0), "planned")
            initial = out.read_bytes()
            self.assertEqual(run(2), "error")
            self.assertEqual(initial, out.read_bytes())

    def test_asymmetric_straight_exit(self):
        before = route.plan(self.job)
        self.assertNotIn("leads", before)
        self.job["pins"][1]["lead"] = 4
        saved = copy.deepcopy(self.job)
        draft = route.plan(self.job)
        self.assertEqual(self.job, saved)
        self.assertEqual(draft["leads"], [dict(id="R1.2", minimum=2, actual=4),
                                          dict(id="D1.2", minimum=4, actual=4)])
        self.assertEqual(draft["source_line"][-4:], [66, 40, 70, 40])

    def test_validation_and_lead_outside_window(self):
        for bad in (False, 0, -2, 3, 4.0, "4", None):
            self.job["pins"][0]["lead"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                route.plan(self.job)
        self.job["pins"][0]["lead"] = 10**50
        self.assertIsNone(route.plan(self.job))

    def test_full_edge_checks_protect_lead_even_between_nodes(self):
        self.job.update(avoid=[dict(id="dot", box=[53, 40, 53, 40])], margin=0)
        self.assertIsNotNone(route.plan(self.job))
        self.job["pins"][0]["lead"] = 4
        self.assertIsNone(route.plan(self.job))
        self.job["avoid"] = []
        self.assertIsNone(route.plan(self.job, edge_clear=lambda a, b: a != (52, 40) or b != (54, 40)))

    def test_facing_leads_may_share_one_straight_segment(self):
        self.job["avoid"] = []
        for p in self.job["pins"]:
            p["lead"] = 20
        self.assertEqual([x["actual"] for x in route.plan(self.job)["leads"]], [20, 20])
        for i in (0, 1):
            req = copy.deepcopy(self.job)
            req["pins"][i]["lead"] = 22
            self.assertIsNone(route.plan(req))

    def test_vertical_leads_respect_axis_and_endpoint_order(self):
        self.job.update(avoid=[], y_axis="down")
        self.job["pins"][0].update(side="top", lead=6)
        self.job["pins"][1].update(side="top", lead=4)
        for i in range(2):
            draft = route.plan(self.job)
            self.assertEqual([e["actual"] for e in draft["leads"]], [6, 6])
            self.assertEqual(draft["wires"][0]["points"][1][1], 34)
            self.job["pins"].reverse()

    def test_branch_junction_cannot_split_a_protected_exit(self):
        self.job.update(avoid=[], bounds=[46, 30, 74, 60])
        self.job["pins"][0]["lead"] = 8
        self.job["pins"].append(dict(id="TP1", net="LED_A", x=54, y=50, side="bottom", lead=4))
        draft = route.plan_tee(self.job)
        self.assertGreaterEqual(draft["junction"][0], 58)
        self.assertEqual(draft["junction"][1], 40)
        self.assertGreaterEqual(draft["leads"][2]["actual"], 4)
        self.job["pins"][1]["lead"] = 14
        self.assertIsNone(route.plan_tee(self.job))

    def test_branch_can_join_at_exact_boundary(self):
        self.job["avoid"] = []
        self.job["pins"][0]["lead"] = self.job["pins"][1]["lead"] = 10
        self.job["pins"].append(dict(id="TP1", net="LED_A", x=60, y=50, side="bottom", lead=10))
        draft = route.plan_tee(self.job)
        self.assertEqual(draft["junction"], [60, 40])
        self.assertEqual([e["actual"] for e in draft["leads"]], [10, 10, 10])

    def test_branch_reservation_can_move_trunk(self):
        self.job["avoid"] = []
        self.job["pins"].append(dict(id="TP1", net="LED_A", x=60, y=48, side="bottom", lead=12))
        draft = route.plan_tee(self.job)
        self.assertEqual(draft["junction"], [60, 36])
        self.assertEqual(draft["leads"][2]["actual"], 12)
