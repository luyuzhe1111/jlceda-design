"""Native T-route preview, readback evidence, and deliberately broken teaching cases."""
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "examples/native"
SKILL = ROOT / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import native
import route
import wire_groups


class NativeTeeTests(unittest.TestCase):
    def setUp(self):
        self.page = (FIX / "tee-neighbor.esch2").read_bytes()
        self.order = json.loads((FIX / "tee-order.json").read_bytes())
        self.job = self.order["route"]

    def test_readback_retains_source_and_third_tip(self):
        self.assertEqual(self.job, json.loads((SKILL / "assets/selftest/tee.json").read_bytes()))
        self.assertEqual(route.plan_tee(self.job)["junction"], [56, 46])
        candidate, detail = native.reroute_plan(self.page, self.order, tee=True)
        self.assertEqual(candidate, native.reroute_plan(self.page, self.order, tee=True, avoid_lines=True)[0])
        self.assertEqual(detail["tee"]["at"], [64, 46])
        self.assertEqual(detail["tee"]["third"]["at"], [60, 60])
        self.assertEqual(detail["tee"]["fileLines"], [11, 12, 17])
        self.assertEqual(detail["tee"]["degree"], 3)
        for index, line in enumerate(self.page.splitlines()):
            if index != 4:
                self.assertEqual(candidate.splitlines()[index], line)
        self.assertEqual(detail["line_avoidance"]["paths"][2],
                         [[60, 60], [60, 56], [64, 56], [64, 46]])

    def test_branch_and_trunk_both_avoid_existing_wires(self):
        straight = (FIX / "straight.esch2").read_bytes()
        _, top = native.reroute_plan(straight, self.order, tee=True)
        self.assertEqual(top["tee"]["at"], [56, 46])
        self.assertEqual(top["tee"]["fileLines"], [8, 9, 14])
        blocked = self.page.replace(b'"startX":56,"startY":51,"endX":56,"endY":55',
                                    b'"startX":60,"startY":59,"endX":60,"endY":61')
        with self.assertRaisesRegex(ValueError, "无可行路径"):
            native.reroute_plan(blocked, self.order, tee=True)
        self.job["bounds"][1] = 34
        shorter = (FIX / "neighbor.esch2").read_bytes()
        _, high = native.reroute_plan(shorter, self.order, tee=True)
        self.assertEqual(high["tee"]["at"], [60, 56])
        self.assertEqual(high["tee"]["trunk_length"], 52)
        closed = shorter.replace(b'"startX":60,"startY":45,"endX":60,"endY":50',
                                 b'"startX":57,"startY":44,"endX":57,"endY":64')
        with self.assertRaisesRegex(ValueError, "无可行路径"):
            native.reroute_plan(closed, self.order, tee=True)

    def test_flat_trunk_still_splits(self):
        self.job["avoid"] = []
        candidate, info = native.reroute_plan((FIX / "straight.esch2").read_bytes(), self.order, tee=True)
        self.assertEqual((info["tee"]["at"], info["segments"], info["added"]), ([60, 40], 3, 2))
        self.assertEqual(info["bends"], 0)
        self.assertEqual(wire_groups.inspect(native.records(candidate))["status"], "connected")

    def test_missing_opt_in_and_conflicting_inputs(self):
        with self.assertRaises(ValueError):
            native.reroute_plan(self.page, self.order)
        for change in [dict(net="GND"), dict(y=40), dict(id="D1.2"), dict(x=61)]:
            job = json.loads(json.dumps(self.job))
            job["pins"][2].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                native.reroute_plan(self.page, dict(self.order, route=job), tee=True)
        locked = self.page.replace(b'"zIndex":1', b'"zIndex":1,"locked":true', 1)
        with self.assertRaisesRegex(ValueError, "锁定"):
            native.reroute_plan(locked, self.order, tee=True)

    def test_rejects_substituted_plan_and_missing_or_forked_tip(self):
        draft = route.plan_tee(self.job)
        with patch.object(route, "plan_tee", return_value=draft), self.assertRaisesRegex(ValueError, "距离不足"):
            native.reroute_plan(self.page, self.order, tee=True)
        for point in [[61, 60], [60, 61], [56, 46]]:
            draft["wires"][2]["points"][0] = point
            with self.subTest(point=point), patch.object(route, "plan_tee", return_value=draft), \
                    self.assertRaisesRegex(ValueError, "T 接"):
                native.reroute_plan((FIX / "straight.esch2").read_bytes(), self.order, tee=True)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_wrong_tip_hidden_by_connected_group_and_existing_output(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "copy.esch2"
            args = SimpleNamespace(mode="reroute-wire", tee=True, source=FIX / "tee-neighbor.esch2",
                                   request=FIX / "tee-order.json", candidate=out)
            self.assertEqual(native.run(args, "cli")[1], 0)
            with self.assertRaises(FileExistsError):
                native.run(args, "cli")
            shifted = out.read_bytes().replace(b'"startY":60,', b'"startY":61,', 1)
            out.write_bytes(shifted)
            args.mode = "audit-route"
            report, code = native.run(args, "cli")
            self.assertEqual((code, report["exact"], report["candidate_groups"]["status"]),
                             (1, False, "connected"))
            self.assertEqual(report["unexpected"][0]["fields"], ["startY"])
            self.assertEqual(out.read_bytes(), shifted)
