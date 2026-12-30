"""Readability checks are independent of electrical endpoint checks."""
from copy import deepcopy
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import wire_text
from vendor import check_wires


def fixture(name):
    return json.loads((SKILL / "assets/selftest" / name).read_bytes(), parse_int=D, parse_float=D)


class WireTextTests(unittest.TestCase):
    def setUp(self):
        self.plan = fixture("text-direct.json")
        self.spec = fixture("text-boxes.json")

    def inspect(self):
        check_wires.analyze(self.plan)
        return wire_text.inspect(self.plan, self.spec)

    def test_geometry_and_text_results_are_independent(self):
        saved = deepcopy((self.plan, self.spec))
        self.assertTrue(check_wires.analyze(self.plan)["geometry_ok"])
        issue, = self.inspect()["text_issues"]
        self.assertEqual(issue["code"], "TEXT_OVERLAP")
        self.assertEqual(issue["points"], [["57", "40"], ["57", "40"]])
        self.assertEqual(saved, (self.plan, self.spec))

    def test_round_end_and_reversed_segments(self):
        self.spec["boxes"][0]["box"] = list(map(D, (73, 44, 80, 50)))
        self.spec.update(stroke=D(2), minimum=D(4))
        for _ in range(2):
            report = self.inspect()
            self.assertTrue(report["text_ok"])
            self.assertEqual(report["text_at_minimum"], 1)
            self.assertEqual(report["closest_text"][0]["points"], [["70", "40"], ["73", "44"]])
            self.plan["wires"][0]["points"].reverse()
        self.spec.update(stroke=D(10), minimum=D(0))
        self.assertEqual(self.inspect()["text_issues"][0]["code"], "TEXT_TOUCH")

    def test_precision_and_multiple_boxes(self):
        with localcontext() as ctx:
            ctx.prec = 7
            self.spec["boxes"] = [dict(id=str(i), box=[D(55), D(y), D(60), D(45)])
                                  for i, y in enumerate(["43", "42.9999999999999999999999999999", "40.5"])]
            report = self.inspect()
            self.assertEqual([issue["code"] for issue in report["text_issues"]], ["TEXT_GAP", "TEXT_TOUCH"])
            self.assertEqual(report["text_at_minimum"], 1)
            self.assertEqual(report["closest_text"][0]["text"], "2")
            self.assertEqual(report["text_issues"][0]["gap"], "2.500000")
            self.assertEqual(ctx.prec, 7)

    def test_vertical_and_split_wire_identification(self):
        self.plan["wires"][0]["points"] = [list(map(D, xy)) for xy in
                                           [(50, 40), (60, 40), (60, 55), (70, 55), (70, 40)]]
        self.spec["boxes"][0]["box"] = list(map(D, (59, 45, 62, 49)))
        issue, = self.inspect()["text_issues"]
        self.assertEqual((issue["segment"], issue["net"], issue["text"]), (2, "LED_A", "LED_NOTE"))
        self.assertEqual(issue["points"], [["60", "45"], ["60", "45"]])

    def test_unmeasured_segments_cannot_pass(self):
        for end in ([D(50), D(40)], [D(70), D(42)]):
            self.plan["wires"][0]["points"][1] = end
            report = self.inspect()
            self.assertFalse(report["text_ok"])
            self.assertEqual((report["text_skipped_segments"], report["text_pairs"]), (1, 0))
            self.assertEqual(report["closest_text"], [])

    def test_invalid_spec_and_coordinate_frame(self):
        for change in [dict(unit="mm"), dict(y_axis="down"), dict(stroke=D(0)), dict(minimum=D(-1)),
                       dict(boxes=[]), dict(boxes=self.spec["boxes"]*2), dict(stroke=True),
                       dict(stroke=D("NaN")), dict(stroke=D("1e300")), dict(extra=1),
                       dict(boxes=[dict(id="A", box=[D(1)]*4)])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                wire_text.inspect(self.plan, dict(self.spec, **change))
        del self.plan["y_axis"]
        with self.assertRaises(ValueError):
            self.inspect()

    def test_report_and_input_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = SKILL / "assets/selftest/text-direct.json"
            spec = src.with_name("text-boxes.json")
            saved = [p.read_bytes() for p in (src, spec)]
            dest = Path(tmp) / "report.json"
            command = [sys.executable, "-B", "-S", SKILL / "scripts/check.py", "wires",
                       src, "--text-boxes", spec, "--limit", "0", "--report", dest]
            proc = subprocess.run(command, capture_output=True, timeout=15)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertNotIn("text_issues_sample", json.loads(proc.stdout))
            report = dest.read_bytes()
            self.assertEqual(json.loads(report)["text_issues"][0]["code"], "TEXT_OVERLAP")
            self.assertEqual(subprocess.run(command, capture_output=True, timeout=15).returncode, 2)
            self.assertEqual(dest.read_bytes(), report)
            self.assertEqual(saved, [p.read_bytes() for p in (src, spec)])
