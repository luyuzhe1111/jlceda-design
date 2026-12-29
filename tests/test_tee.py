"""Check T junctions as physical segments and against the independent wire checker."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import route
from vendor import check_wires


def job():
    return json.loads((SKILL / "assets/selftest/tee.json").read_bytes())


class TeeTests(unittest.TestCase):
    def test_real_split_no_unsplit_contact(self):
        request = job()
        saved = copy.deepcopy(request)
        value = route.plan_tee(request)
        self.assertEqual(value, route.plan_tee(request))
        self.assertEqual(request, saved)
        first, second, tail = [w["points"] for w in value["wires"]]
        self.assertEqual(first[-1], second[0])
        self.assertEqual(first[-1], tail[-1])
        self.assertEqual(tail[-1], [56, 46])
        self.assertNotIn("source_line", value)
        self.assertEqual(value["source_lines"], [[v for xy in w["points"] for v in xy]
                                                 for w in value["wires"]])
        # Deliberately remove the split; visual coincidence alone must fail.
        value["wires"][0]["points"] = first[:-1] + second[1:]
        value["wires"].pop(1)
        result = check_wires.analyze(json.loads(json.dumps(value), parse_int=Decimal))
        self.assertIn("UNSPLIT_T", [e["code"] for e in result["errors"]])

    def test_horizontal_vertical_mirrors_and_all_pin_exits(self):
        for swap in (True, False):
            for sign in (1, -1):
                for y_axis in ("up", "down"):
                    req = job()
                    req.update(bounds=[-8, -8, 8, 8], y_axis=y_axis, avoid=[])
                    def orient(x, y):
                        return (sign*y, x) if swap else (x, sign*y)
                    def side(x, y):
                        dx, dy = orient(x, y)
                        if dx:
                            return "right" if dx > 0 else "left"
                        return "top" if (dy > 0) == (y_axis == "up") else "bottom"
                    for pin, (x, y, dx, dy) in zip(req["pins"],
                                                     [(-6, 0, 1, 0), (6, 0, -1, 0), (2, 6, 0, -1)]):
                        a, b = orient(x, y)
                        pin.update(x=a, y=b, side=side(dx, dy))
                    value = route.plan_tee(req)
                    self.assertEqual(value["junction"], list(orient(2, 0)))
                    self.assertEqual((value["length"], value["bends"]), (18, 0))

    def test_third_pin_is_reserved_and_ids_stay_unique(self):
        req = job()
        req["avoid"] = [dict(id="branch", box=[46, 30, 46, 30])]
        req["pins"][2].update(x=60, y=40, side="bottom", id="trunk-1")
        result = route.plan_tee(req)
        self.assertGreater(result["trunk_length"], 20)
        self.assertNotEqual(result["junction"], [60, 40])
        self.assertFalse({"branch", "trunk-1"} & {w["id"] for w in result["wires"]})

    def test_no_contact_on_corner_or_pin(self):
        req = job()
        req.update(avoid=[], bounds=[50, 40, 54, 44])
        req["pins"][1].update(x=52, y=42, side="bottom")
        req["pins"][2].update(x=54, y=40, side="left")
        self.assertIsNone(route.plan_tee(req))
        req["pins"][1].update(x=54, y=40, side="left")
        req["pins"][2].update(x=50, y=42, side="bottom")
        self.assertIsNone(route.plan_tee(req))

    def test_closed_edges_and_blocked_inputs(self):
        req = job()
        req.update(margin=0, avoid=[dict(id="thin", box=[60, 59, 60, 59])])
        self.assertIsNone(route.plan_tee(req))
        req["avoid"][0]["box"] = [51, 40, 51, 40]
        self.assertIsNone(route.plan_tee(req))
        req["avoid"][0]["box"] = [61, 59, 61, 59]
        self.assertIsNotNone(route.plan_tee(req))
        req["margin"] = 1
        self.assertIsNone(route.plan_tee(req))

    def test_incompatible_modes_and_bad_third_pin(self):
        with self.assertRaises(ValueError):
            route.plan(job())
        for delta in (dict(net="GND"), dict(x=59), dict(x=50, y=40),
                      dict(id="R1.2"), dict(side="unknown")):
            req = job()
            req["pins"][2].update(delta)
            with self.assertRaises(ValueError):
                route.plan_tee(req)

    def test_cli_preserves_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "input.json", Path(tmp) / "output.json"
            def run(expected):
                p = subprocess.run([sys.executable, "-B", "-S", SKILL / "scripts/route.py",
                                    "--tee", src, out], cwd=tmp, capture_output=True, timeout=15)
                self.assertEqual(p.returncode, expected, (p.stdout, p.stderr))
            req = job()
            req["pins"][2]["side"] = "top"
            src.write_bytes(json.dumps(req).encode())
            run(1)
            self.assertFalse(out.exists())
            src.write_bytes(json.dumps(job()).encode())
            run(0)
            before = out.read_bytes()
            run(2)
            self.assertEqual(out.read_bytes(), before)
