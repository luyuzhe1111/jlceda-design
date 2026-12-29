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
