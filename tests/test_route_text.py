"""Apply the same independent text requirements to planning and final review."""
from copy import deepcopy
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import route
import wire_text


def inputs(tee=False):
    assets = SKILL / "assets/selftest"
    job = json.loads((assets / ("text-path-tee.json" if tee else "text-path.json")).read_bytes())
    spec = json.loads((assets / "text-path-boxes.json").read_bytes(), parse_int=D, parse_float=D)
    return job, spec


class TextPathTests(unittest.TestCase):
    def test_plans_and_original_data(self):
        for tee in (False, True):
            job, spec = inputs(tee)
            saved = deepcopy((job, spec))
            result = route.plan_with_text(job, spec, tee=tee)
            self.assertEqual(saved, (job, spec))
            self.assertEqual(result, route.plan_with_text(job, spec, tee=tee))
            self.assertEqual(result["unit"], "10mil")
            summary = result["text_clearance"]
            self.assertEqual(summary["pairs"], 18 if tee else 10)
            self.assertEqual(summary["closest"]["gap"], "2.500000")
            if tee:
                self.assertEqual(result["wires"][2]["points"], [[60, 60], [60, 58], [66, 58], [66, 46]])
            else:
                self.assertTrue(all(x["actual"] >= 4 for x in result["leads"]))

    def test_grid_edge_interior_and_round_corners(self):
        job, spec = inputs()
        spec["boxes"] = [dict(id="tiny", box=list(map(D, ("50.9", "39.9", "51.1", "40.1"))))]
        spec.update(stroke=D("0.1"), minimum=D(0))
        self.assertIsNone(route.plan_with_text(job, spec))
        spec["boxes"][0]["box"] = list(map(D, (55, 44, 56, 45)))
        spec.update(stroke=D(2), minimum=D(4))
        with localcontext() as ctx:
            ctx.prec = 4
            self.assertTrue(wire_text.edge_filter(job, spec)((50, 40), (52, 40)))
            spec["minimum"] = D("4.0000000000000000000000000001")
            self.assertFalse(wire_text.edge_filter(job, spec)((50, 40), (52, 40)))

    def test_touch_rejected_when_required_whitespace_is_zero(self):
        job, spec = inputs()
        spec["boxes"] = [dict(id="touch", box=list(map(D, (51, 41, 52, 42))))]
        spec.update(stroke=D(2), minimum=D(0))
        self.assertIsNone(route.plan_with_text(job, spec))

    def test_invalid_unit_axis_and_window_budget(self):
        job, spec = inputs()
        for change in (dict(unit="mil"), dict(y_axis="down"), dict(grid=0)):
            with self.assertRaises(ValueError):
                route.plan_with_text(dict(job, **change), spec)
        self.assertIsNotNone(route.plan_with_text(dict(job, unit="10mil"), spec))
        job["bounds"] = [0, 0, 398, 398]
        spec["boxes"] = [dict(id=str(i), box=spec["boxes"][0]["box"]) for i in range(100)]
        with self.assertRaisesRegex(ValueError, "组合"):
            route.plan_with_text(job, spec)

    def test_full_polyline_review_rejects_bad_search_result(self):
        job, spec = inputs()
        with patch.object(wire_text, "edge_filter", return_value=lambda a, b: True):
            with self.assertRaisesRegex(ValueError, "折线复核"):
                route.plan_with_text(job, spec)

    def test_cached_edges_agree_with_independent_review(self):
        rng = random.Random(61)
        job, spec = inputs(True)
        for width, minimum in [("1", "2.5"), ("0.6", "0"), ("1.2", "2.36")]:
            spec.update(stroke=D(width), minimum=D(minimum))
            clear = wire_text.edge_filter(job, spec)
            for _ in range(120):
                x, y = rng.randrange(48, 72), rng.randrange(32, 61)
                dx, dy = rng.choice([(2, 0), (0, 2)])
                a, b = (x, y), (x+dx, y+dy)
                wire = dict(id="W", net="N", points=[list(map(D, p)) for p in (a, b)])
                report = wire_text.inspect(dict(wires=[wire], y_axis="up"), spec)
                self.assertEqual(clear(a, b), report["text_ok"])

    def test_blocked_cli_no_output_or_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, _ = inputs()
            root = Path(tmp)
            paths = [root / f for f in ("job.json", "text.json", "result.json")]
            inp, boxes, output = paths
            inp.write_bytes(json.dumps(job).encode())
            spec = dict(unit="10mil", y_axis="up", stroke=1, minimum=0,
                        boxes=[dict(id="blocked", box=[50, 39, 51, 41])])
            boxes.write_bytes(json.dumps(spec).encode())
            cmd = [sys.executable, "-B", "-S", SKILL / "scripts/route.py", "--text-boxes", boxes, inp, output]
            p = subprocess.run(cmd, capture_output=True, timeout=15)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertFalse(output.exists())
            boxes.write_bytes((SKILL / "assets/selftest/text-path-boxes.json").read_bytes())
            output.write_bytes(b"keep")
            self.assertEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 2)
            self.assertEqual(output.read_bytes(), b"keep")
