"""Classify trace joins using exact endpoints, independently of storage direction."""
from decimal import Decimal
from itertools import product
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples/native"
sys.path.insert(0, str(ROOT / "jlceda-design/scripts"))
import native
import trace_bends


def line(a, b, **overrides):
    body = dict(startX=a[0], startY=a[1], endX=b[0], endY=b[1],
                layerId=1, netName="A", width=10, locked=False)
    return {**body, **overrides}


def review(*lines, contacts=False):
    rows = {("doc", None): (0, dict(type="DOCHEAD"), dict(docType="PCB"))}
    for i, body in enumerate(lines, 1):
        rows["doc", str(i)] = (i, dict(type="LINE"), body)
    return trace_bends.inspect(rows, native.geometry_number, contacts)


class ContactTests(unittest.TestCase):
    def test_direction_and_order(self):
        for a, b, kind in [((0, 1), (1, -2), "CROSSING"), ((1, 1), (1, 3), "UNSPLIT_T"),
                           ((3, 3), (1, 1), "OVERLAP"), ((2, 2), (3, 0), "SHARED_END")]:
            for left, right, order in product([1, -1], repeat=3):
                u = line(*[(0, 0), (2, 2)][::left])
                v = line(*[a, b][::right], netName="a")
                other = review(*[u, v][::order], contacts=True)["contacts"]
                hit, = other["samples"]["different_net"]
                self.assertEqual(hit["code"], kind)
                if kind == "CROSSING":
                    self.assertEqual(hit["at"], ["1/4", "1/4"])
                if kind == "OVERLAP":
                    self.assertEqual(hit["span"], [["1", "1"], ["2", "2"]])
                same = review(u, dict(v, netName="A"), contacts=True)["contacts"]
                self.assertEqual(same["review_count"], int(kind != "SHARED_END"))

    def test_separate_layers_and_boards(self):
        a = line((0, 0), (3, 0))
        b = line((1, -1), (1, 2), layerId=2)
        self.assertEqual(review(a, b, contacts=True)["contacts"]["status"], "no_pairs")
        data = (DATA / "eased.epcb2").read_bytes()
        rows = dict(native.records(data+data.replace(b"bbbcdef012345678", b"bbbcdef012345679")))
        c = trace_bends.inspect(rows, native.geometry_number, True)["contacts"]
        self.assertEqual((c["status"], c["pairs"]), ("clear", 36))

    def test_unknowns_and_sample_limit(self):
        blank = line((0, 0), (1, 2), netName="")
        c = review(*([blank]*6), contacts=True)["contacts"]
        self.assertEqual(c["counts"]["unknown_net"], {"OVERLAP": 15})
        self.assertEqual(len(c["samples"]["unknown_net"]), 10)
        with self.assertRaises(ValueError):
            review(dict(blank, width=0), contacts=True)
        with self.assertRaises(ValueError):
            trace_bends.scan_contacts({("board", 2): [((0, 0), (1, 1), {})]*3}, limit=0)

    def test_near_miss_no_false_contact_and_default_stable(self):
        a = line((0, 0), (3, 0))
        b = line((1, Decimal("1e-40")), (1, 1), netName="GND")
        self.assertEqual(review(a, b, contacts=True)["contacts"]["status"], "clear")
        self.assertNotIn("contacts", review(a, b))

    def test_contacts_cannot_override_no_angles_or_flagged_turn(self):
        for name, state in [("base", "no_pairs"), ("bends", "review")]:
            args = SimpleNamespace(source=DATA / (name+".epcb2"), mode="bends", contacts=True)
            with patch.object(native, "check", return_value=dict(ok=True, warnings=0)):
                report, code = native.run(args, "cli")
                self.assertEqual((report["bends"]["status"], code), (state, 1))


class BendTests(unittest.TestCase):
    def test_direction_and_storage_order(self):
        for end, expected in [((0, 2), "right"), ((1, 1), "acute"), ((-4, 4), "inner_135"),
                              ((-3, 4), "other_obtuse"), ((-2, 0), "straight"), ((2, 0), "overlap")]:
            for left, right, order in product([1, -1], repeat=3):
                lines = [line(*[(0, 0), (3, 0)][::left]), line(*[(0, 0), end][::right])]
                report = review(*lines[::order])
                self.assertEqual((report["pairs"], report[expected]), (1, 1))
                self.assertEqual(report["status"] == "review", expected in ("acute", "right", "overlap"))

    def test_no_rounding_of_angles_or_joins(self):
        a = (Decimal("0.1"), 0)
        u = line(a, (1, 0))
        for dx, kind in [("0.100000000000000000000000000001", "acute"),
                         ("0.099999999999999999999999999999", "other_obtuse")]:
            self.assertEqual(review(u, line(a, (Decimal(dx), 1)))[kind], 1)
            self.assertEqual(review(u, line((Decimal(dx), 0), (0, 1)))["status"], "no_pairs")
        pair = review(u, line(a, (Decimal("0.10"), 1)))["issue_sample"][0]
        self.assertEqual(pair["at_mil"], ["1/10", "0"])

    def test_never_join_across_documents_layers_or_nets(self):
        a = line((0, 0), (2, 0))
        b = line((0, 0), (0, 2))
        result = review(a, dict(b, layerId=2), dict(b, netName="a"), dict(b, layerId=3),
                        dict(b, netName=""), line((1, 0), (1, 5)))
        self.assertEqual(result["pairs"], 0)
        self.assertEqual((result["other_layer_lines"], result["unnamed_lines"]), (1, 1))
        data = (DATA / "base.epcb2").read_bytes()
        other = data.replace(b"bbbcdef012345678", b"bbbcdef012345679")
        multi = trace_bends.inspect(dict(native.records(data+other)), native.geometry_number)
        self.assertEqual((multi["boards"], multi["pairs"]), (2, 0))

    def test_explicit_branches_separate_and_samples_bounded(self):
        branch = [line((0, 0), (i, 1)) for i in range(20)]
        corners = [line((i, 2), (i+dx, 2+dy)) for i in range(10, 50, 2)
                   for dx, dy in [(1, 0), (0, 1)]]
        result = review(*branch, *corners)
        self.assertEqual((result["right"], result["branches"]), (20, 1))
        self.assertEqual(len(result["issue_sample"]), 10)
        sample, = result["branch_sample"]
        self.assertEqual((sample["degree"], len(sample["segments"])), (20, 4))

    def test_invalid_geometry_or_frame_fails(self):
        base = line((0, 0), (1, 0), yAxisDirection="up")
        for change in [dict(locked=1), dict(width=0), dict(netName=" A"), dict(endX=0),
                       dict(startX=True), dict(layerId=True), dict(yAxisDirection="down")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(base, dict(base, **change))

    def test_sample_paths_keep_ends_and_branch(self):
        def shape(name):
            from collections import Counter
            rows = native.records((DATA / name).read_bytes())
            degree, fixed = Counter(), {}
            for (_, item), (_, head, b) in rows:
                if head["type"] == "LINE":
                    for t in ("start", "end"):
                        degree[b["layerId"], b["netName"], b[t+"X"], b[t+"Y"]] += 1
                    if b["locked"]:
                        fixed[item] = b
            return {k: n for k, n in degree.items() if n != 2}, fixed
        self.assertEqual(shape("bends.epcb2"), shape("eased.epcb2"))

    def test_warning_blocks_analysis_and_changed_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.epcb2"
            path.write_bytes((DATA / "bends.epcb2").read_bytes())
            args = SimpleNamespace(source=path, mode="bends")
            with patch.object(native, "check", return_value=dict(ok=True, warnings=1)):
                report, code = native.run(args, "cli")
                self.assertEqual(code, 1)
                self.assertNotIn("bends", report)
            with patch.object(native, "check", return_value=dict(ok=True, warnings=0)), \
                 patch.object(trace_bends, "inspect", side_effect=lambda *_: path.write_bytes(b"new")):
                with self.assertRaisesRegex(ValueError, "PCB 发生变化"):
                    native.run(args, "cli")
