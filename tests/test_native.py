"""Read-only unit tests. See verify.py for actual JLCEDA Pro integration."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.source = self.dir / "in.epcb2"
        self.data = (DATA / "base.epcb2").read_bytes()
        self.source.write_bytes(self.data)
        self.args = SimpleNamespace(source=self.source, request=DATA / "change.json",
                                    mode="widen", candidate=self.dir / "out.epcb2")
        self.req = json.loads(self.args.request.read_text(encoding="utf-8"))

    def test_cli_nested_result_and_invalid_envelope(self):
        val = dict(ok=False, input=dict(records=7), summary=dict(error=1, warning=0, info=0),
                   problems=[dict(severity="error", fileLine=5, code="LINE_GROUP_DANGLING")])
        with patch.object(native, "query", return_value=val) as q:
            report, code = native.run(self.args, "cli")
            self.assertEqual(code, 1)
            q.assert_called_once_with("cli", "format", "validate", "--file", str(self.source.resolve()))
            self.assertEqual(report["baseline"]["problems"][0]["fileLine"], 5)
            self.assertFalse(self.args.candidate.exists())
            val["ok"] = True
            with self.assertRaises(ValueError):
                native.run(self.args, "cli")

    def test_strict_identity_width_and_lock(self):
        for delta in (dict(net="GND"), dict(layer=2), dict(layer=True), dict(from_mil=9),
                      dict(to_mil=1), dict(document="other"), dict(id="unknown"),
                      dict(id="b000000000000003", net="GND", from_mil=18, to_mil=20)):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                native.plan(self.data, {**self.req, **delta})

    def test_preserves_bytes_including_embedded_text(self):
        raw = self.data.replace(b'"width":10', b'"note":"a||b","other":{"width":3},"width" : 10.000')
        changed = native.plan(raw, self.req)
        self.assertEqual(changed, raw.replace(b' : 10.000', b' : 16'))

    def test_duplicate_and_log_records_rejected(self):
        for data in (self.data + self.data, self.data.replace(b'"width":10', b'"width":9,"width":10'),
                     self.data.replace(b'"NET"', b'"EDIT_HEAD"'), self.data.replace(b"\n", b"\r\n")):
            with self.assertRaises(ValueError):
                native.plan(data, self.req)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_extra_edit_to_locked_gnd(self, check):
        self.args.mode = "audit"
        self.args.candidate = DATA / "drift.epcb2"
        r, status = native.run(self.args, "cli")
        self.assertEqual(status, 1)
        self.assertEqual(r["unexpected_count"], 1)
        issue, = r["unexpected"]
        self.assertEqual((issue["locked"], issue["net"], issue["expected_mil"], issue["actual_mil"]),
                         (True, "GND", "18", "12"))
        self.assertEqual(self.source.read_bytes(), self.data)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_widen_readback_audit_and_no_overwrite(self, check):
        self.assertEqual(native.run(self.args, "cli")[1], 0)
        self.assertEqual(self.args.candidate.read_bytes(), (DATA / "expected.epcb2").read_bytes())
        with self.assertRaises(FileExistsError):
            native.run(self.args, "cli")
        self.args.mode = "audit"
        self.assertEqual(native.run(self.args, "cli")[1], 0)
        self.args.candidate.write_bytes(self.data)
        self.assertEqual(native.run(self.args, "cli")[1], 1)
        self.assertEqual(self.source.read_bytes(), self.data)

    def test_segment_geometry(self):
        from fractions import Fraction
        for a, b, c, d, expected in [
                ((0, 0), (8, 0), (4, -3), (4, 3), 0),
                ((0, 0), (8, 0), (8, 0), (8, 5), 0),
                ((0, 0), (8, 0), (2, 0), (5, 0), 0),
                ((0, 0), (8, 0), (11, 4), (15, 4), 25),
                ((0, 0), (8, 8), (4, 5), (4, 8), Fraction(1, 2)),
                ((0, 0), (0, 0), (1, 1), (1, 1), 2)]:
            with self.subTest(points=(a, b, c, d)):
                self.assertEqual(native.squared_distance(a, b, c, d), expected)
                self.assertEqual(native.squared_distance(d, c, b, a), expected)

    def wire_input(self):
        self.args.mode = "repair-wire"
        self.args.source = self.dir / "page.esch2"
        self.args.candidate = self.dir / "fixed.esch2"
        self.args.request = self.dir / "repair.json"
        self.args.request.write_bytes((DATA / "repair.json").read_bytes())
        raw = (DATA / "gap.esch2").read_bytes()
        self.args.source.write_bytes(raw)
        return raw, json.loads(self.args.request.read_bytes())

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_wire_copy_exclusive_and_audit_extra_change(self, check):
        raw, _ = self.wire_input()
        result, status = native.run(self.args, "cli")
        self.assertEqual(status, 0)
        self.assertEqual(result["repair"]["field"], "endX")
        self.assertEqual(result["candidate_groups"]["status"], "connected")
        good = (DATA / "base.esch2").read_bytes()
        self.assertEqual(self.args.candidate.read_bytes(), good)
        with self.assertRaises(FileExistsError):
            native.run(self.args, "cli")
        self.args.mode = "audit-wire"
        self.assertEqual(native.run(self.args, "cli")[1], 0)
        extra = good.replace(b'"endX":220', b'"endX":221')
        self.args.candidate.write_bytes(extra)
        r, code = native.run(self.args, "cli")
        self.assertEqual((code, r["candidate_groups"]["status"]), (1, "connected"))
        self.assertEqual(r["unexpected"][0]["fileLine"], 7)
        self.assertEqual(self.args.candidate.read_bytes(), extra)
        self.args.candidate.write_bytes(raw)
        r, code = native.run(self.args, "cli")
        self.assertEqual((code, r["candidate_groups"]["status"]), (1, "review"))
        self.assertEqual(r["repair"]["planned"]["status"], "connected")
        self.assertEqual(self.args.source.read_bytes(), raw)

    def test_wire_wrong_identity_direction_and_coordinate(self):
        raw, req = self.wire_input()
        for delta in [dict(document="missing"), dict(group=req["mate"]), dict(mate=req["id"]),
                      dict(mate="a000000000000005"), {"from": [138, 100]}, dict(endpoint="start"),
                      dict(to=[139, 100]), dict(to=[138, 100]), dict(to=[140, 101]),
                      dict(to=[141, 100]), dict(to=[True, 100]), dict(to=[140]), dict(excess=1)]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                native.repair_plan(raw, {**req, **delta})

    def test_wire_refuses_bus_locked_or_combined(self):
        raw, req = self.wire_input()
        for old, new in [(b'"WIRE"', b'"BUS"'), (b'"zIndex":1', b'"zIndex":1,"locked":true'),
                         (b'"zIndex":1', b'"zIndex":1,"groupId":"c"'),
                         (b'"endX":139', b'"endX":139,"locked":true'),
                         (b'"startY":100,"endX":140', b'"locked":true,"startY":100,"endX":140')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                native.repair_plan(raw.replace(old, new), req)

    def test_wire_blocks_crossings_touches_and_backtracking(self):
        raw, req = self.wire_input()
        rows = raw.splitlines(keepends=True)
        for x in (b"139", b"139.5", b"140"):
            crossing = (rows[5].replace(b'000004"', b'000009"')
                        .replace(b'X":140', b'X":'+x).replace(b'"startY":100', b'"startY":80'))
            with self.subTest(x=x), self.assertRaisesRegex(ValueError, "第 8 行"):
                native.repair_plan(raw+crossing, req)
        overlap = raw.replace(b'"endX":140,"endY":160', b'"endX":138,"endY":100')
        with self.assertRaisesRegex(ValueError, "重叠"):
            native.repair_plan(overlap, req)

    def test_wire_vertical_start_y_down_and_precision(self):
        _, req = self.wire_input()
        rows = (DATA / "base.esch2").read_bytes().splitlines(keepends=True)
        rows[5] = (rows[5].replace(b'"startY":100', b'"startY":-100,"note":{"startY":42}')
                   .replace(b'"endY":160', b'"endY":-160').replace(b'"up"', b'"down"'))
        good = b"".join(rows)
        raw = good.replace(b'"startY":-100', b'"startY":-101')
        req.update(id=req["mate"], mate=req["id"], endpoint="start", to=[140, 100])
        req["from"] = [140, 101]
        result, report = native.repair_plan(raw, req)
        self.assertEqual((result, report["planned_native_value"]), (good, "-100"))

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_wire_no_output_if_lock_or_other_issue_remains(self, check):
        raw, _ = self.wire_input()
        for bad in [raw.replace(b'"zIndex":1', b'"zIndex":1,"locked":true'),
                    raw.replace(b'"startY":160', b'"startY":161')]:
            self.args.source.write_bytes(bad)
            with self.assertRaises(ValueError):
                native.run(self.args, "cli")
            self.assertFalse(self.args.candidate.exists())

    def test_wire_request_change_while_verifying(self):
        self.wire_input()
        def modified_order(exe, path):
            if path.name == "preview.esch2":
                self.args.request.write_text("{}", encoding="utf-8")
            return dict(ok=True, warnings=0)
        with patch.object(native, "check", side_effect=modified_order), self.assertRaisesRegex(ValueError, "修订单"):
            native.run(self.args, "cli")
        self.assertFalse(self.args.candidate.exists())

    def test_clearance_threshold_and_old_violation(self):
        raw = (DATA / "tight.epcb2").read_bytes()
        for minimum, count, new in [("5", 0, 0), ("5.00000000000000001", 1, 1),
                                    ("8", 1, 1), ("8.01", 1, 0)]:
            result = native.clearance(raw, self.req, minimum)
            self.assertEqual((result["violations"], result["newly_below"]), (count, new))
            self.assertEqual(result["closest"]["before_mil"], 8)
            self.assertEqual(result["closest"]["after_mil"], 5)

    def test_clearance_scope_and_incomplete_data(self):
        top, last = self.data.splitlines(keepends=True)[:-1], self.data.splitlines(keepends=True)[-1]
        for line in [last.replace(b'"layerId":1', b'"layerId":2'),
                     last.replace(b'"GND"', b'"VCC_3V3"')]:
            r = native.clearance(b"".join(top)+line, self.req, "6")
            self.assertEqual(r["status"], "no_comparison")
        for value in ("-1", "0", "true", "NaN", "1e999999", '"6"'):
            with self.assertRaises(ValueError):
                native.clearance(self.data, self.req, value)
        with self.assertRaises(ValueError):
            native.clearance(b"".join(top)+last.replace(b'"up"', b'"down"'), self.req, "6")

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_clearance_blocks_widen_and_flags_exact_audit(self, check):
        self.args.min_clearance_mil = "6"
        tight = (DATA / "tight.epcb2").read_bytes()
        self.source.write_bytes(tight)
        result, status = native.run(self.args, "cli")
        self.assertEqual(status, 1)
        self.assertTrue(result["exact"])
        self.assertEqual(result["clearance"]["closest"]["net"], "GND")
        self.assertFalse(self.args.candidate.exists())
        self.assertEqual(self.source.read_bytes(), tight)
        self.args.candidate.write_bytes(native.plan(tight, self.req))
        self.args.mode = "audit"
        result, status = native.run(self.args, "cli")
        self.assertEqual((status, result["clearance"]["status"]), (1, "below_minimum"))
        self.assertEqual(self.args.candidate.read_bytes(), native.plan(tight, self.req))

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_no_unearned_pass_and_valid_preview(self, check):
        self.args.min_clearance_mil = "6"
        self.source.write_bytes(self.data.replace(b'"GND"', b'"VCC_3V3"'))
        self.assertEqual(native.run(self.args, "cli")[1], 1)
        self.assertFalse(self.args.candidate.exists())
        self.source.write_bytes(self.data)
        result, status = native.run(self.args, "cli")
        self.assertEqual((status, result["clearance"]["closest"]["after_mil"]), (0, 83))
        self.assertEqual(self.args.candidate.read_bytes(), (DATA / "expected.epcb2").read_bytes())

    def test_via_annulus_uses_outer_diameter_and_layer_pair(self):
        raw = (DATA / "vias.epcb2").read_bytes()
        for threshold, failures in (("6", 0), ("6.00001", 1), ("7", 1)):
            r = native.clearance(raw, self.req, threshold, vias=True)
            self.assertEqual((r["compared"], r["off_layer"], r["unresolved_count"]), (1, 1, 0))
            self.assertEqual((r["violations"], r["newly_below"]), (failures, failures))
            near = r["closest"]
            self.assertEqual((near["fileLine"], near["diameter_mil"]), (8, "20"))
            self.assertEqual((near["before_mil"], near["after_mil"]), (9, 6))

    def test_via_endpoint_and_same_net(self):
        raw = (DATA / "vias.epcb2").read_bytes()
        raw = raw.replace(b'"centerX":300,"centerY":224', b'"centerX":515,"centerY":220')
        r = native.clearance(raw, self.req, "7", vias=True)
        self.assertEqual(r["closest"]["after_mil"], 7)
        self.assertEqual(r["status"], "within_limit")
        r = native.clearance(raw.replace(b'"GND"', b'"VCC_3V3"'), self.req, "7", vias=True)
        self.assertEqual(r["status"], "no_comparison")

    def test_blind_pair_stops_at_correct_outer_layer(self):
        raw = (DATA / "vias.epcb2").read_bytes().replace(b'"endLayerId":16', b'"endLayerId":2')
        top = native.clearance(raw, self.req, "6", vias=True)
        self.assertEqual(top["off_layer"], 1)
        bottom = native.clearance(raw.replace(b'"layerId":1', b'"layerId":2'),
                                  {**self.req, "layer": 2}, "6", vias=True)
        self.assertEqual((bottom["compared"], bottom["off_layer"], bottom["violations"]), (2, 0, 1))
        self.assertEqual(bottom["closest"]["layers"], [15, 2])
        self.assertEqual(bottom["closest"]["after_mil"], -8)

    def test_ambiguous_or_invalid_via_layer_is_not_assumed_safe(self):
        raw = (DATA / "vias.epcb2").read_bytes()
        for old, new in [(b'"ruleName":"L2_L3"', b'"ruleName":"unknown"'),
                         (b'"viaType":"BLIND"', b'"viaType":"SUTURE"'),
                         (b'"staLayerId":15', b'"staLayerId":3'),
                         (b'"staLayerId":15', b'"staLayerId":16'),
                         (b'"content":[', b'"content":[{"name":"L2_L3","staLayerId":1,"endLayerId":15},')]:
            with self.subTest(new=new):
                r = native.clearance(raw.replace(old, new), self.req, "6", vias=True)
                self.assertEqual((r["status"], r["unresolved_count"]), ("unresolved_layer", 1))
                self.assertEqual(r["unresolved"][0]["fileLine"], 10)

    def test_bad_via_geometry_is_rejected(self):
        raw = (DATA / "vias.epcb2").read_bytes()
        for old, new in [(b'"holeDiameter":10', b'"holeDiameter":20'),
                         (b'"centerX":300', b'"centerX":false'),
                         (b'"bottomSolderExpansion":null,"yAxisDirection":"up"',
                          b'"bottomSolderExpansion":null,"yAxisDirection":"down"')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                native.clearance(raw.replace(old, new), self.req, "6", vias=True)

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_independent_thresholds_block_writes_and_recheck_audit(self, check):
        raw = (DATA / "vias.epcb2").read_bytes()
        self.args.min_clearance_mil = "6"
        for data, minimum, status in [
                (raw, "7", "below_minimum"),
                (raw.replace(b'"ruleName":"L2_L3"', b'"ruleName":"?"'), "6", "unresolved_layer"),
                (self.data, "6", "no_comparison")]:
            self.source.write_bytes(data)
            self.args.min_via_clearance_mil = minimum
            r, code = native.run(self.args, "cli")
            self.assertEqual((code, r["via_clearance"]["status"]), (1, status))
            self.assertEqual(r["clearance"]["status"], "within_limit")
            self.assertFalse(self.args.candidate.exists())
            self.assertEqual(self.source.read_bytes(), data)
        self.source.write_bytes(raw)
        self.assertEqual(native.run(self.args, "cli")[1], 0)
        self.args.mode = "audit"
        self.args.min_via_clearance_mil = "7"
        report, code = native.run(self.args, "cli")
        self.assertEqual((report["exact"], code, report["via_clearance"]["violations"]), (True, 1, 1))
        self.assertEqual(self.args.candidate.read_bytes(), native.plan(raw, self.req))

    def test_failed_preview_never_written(self):
        with patch.object(native, "check", side_effect=[dict(ok=True, warnings=0),
                                                       dict(ok=True, warnings=1)]):
            self.assertEqual(native.run(self.args, "cli")[1], 1)
        self.assertFalse(self.args.candidate.exists())

    def test_source_changed_mid_run(self):
        def modify(exe, path):
            self.source.write_bytes(b"changed")
            return dict(ok=True, warnings=0)
        with patch.object(native, "check", side_effect=modify), self.assertRaises(ValueError):
            native.run(self.args, "cli")
        self.assertFalse(self.args.candidate.exists())
