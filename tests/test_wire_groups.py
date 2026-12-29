"""Exercise the read-only group check independently of the desktop CLI."""
from decimal import Decimal
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native
import wire_groups


class WireGroupTests(unittest.TestCase):
    def setUp(self):
        self.good = (DATA / "base.esch2").read_bytes()
        self.gap = (DATA / "gap.esch2").read_bytes()

    def inspect(self, data):
        return wire_groups.inspect(native.records(data))

    def test_gap_and_original(self):
        self.assertEqual(self.inspect(self.good)["status"], "connected")
        issue, = self.inspect(self.gap)["issues"]
        self.assertEqual((issue["groupLine"], issue["components"]), (4, 2))
        a, b = issue["sample"]
        self.assertEqual((a["fileLine"], a["end"]), (5, ["139", "100"]))
        self.assertEqual((b["fileLine"], b["start"]), (6, ["140", "100"]))

    def test_reordered_lines_and_reversed_branch(self):
        rows = self.good.splitlines(keepends=True)
        branch = (rows[4].replace(b'000003"', b'000099"')
                  .replace(b'"startX":100', b'"startX":200'))
        data = b"".join(rows[:3] + [branch, rows[6], rows[4], rows[3], rows[5]])
        r = self.inspect(data)
        self.assertEqual((r["segments"], r["issues_count"]), (4, 0))

    def test_no_implicit_tee_or_crossing(self):
        for third in [((1, 0), (1, 2)), ((1, -2), (1, 2))]:
            issue, = wire_groups.inspect_group([(1, (0, 0), (2, 0)), (2, *third)])
            self.assertEqual(issue["code"], "DISCONNECTED_ENDPOINTS")

    def test_zero_length_and_reversed_duplicate(self):
        a, b = (0, 0), (1, 1)
        issues = list(wire_groups.inspect_group([(1, a, b), (2, b, a), (3, a, a)]))
        self.assertEqual([x["code"] for x in issues], ["DUPLICATE_SEGMENT", "ZERO_LENGTH"])
        self.assertEqual(issues[0]["originalLine"], 1)

    def test_separate_pages_can_reuse_ids_and_bus_does_not_join_wire(self):
        bus = self.gap.replace(b'"WIRE"', b'"BUS"').replace(b"abcdef0123456789", b"abcdef012345678a")
        r = self.inspect(self.good + bus)
        self.assertEqual((r["pages"], r["groups"], r["issues_count"]), (2, 2, 1))
        self.assertEqual(r["issues"][0]["kind"], "BUS")
        rows = self.gap.splitlines(keepends=True)
        data = b"".join(rows[:5] + [row.replace(b'000001"', b'000008"') for row in rows[3:4]+rows[5:]])
        self.assertEqual(self.inspect(data)["status"], "connected")

    def test_normalize_axis_exactly_without_rounding(self):
        rows = self.good.splitlines(keepends=True)
        rows[4] = rows[4].replace(b',"yAxisDirection":"up"', b'').replace(b'Y":100', b'Y":-100')
        self.assertEqual(self.inspect(b"".join(rows))["status"], "connected")
        rows[4] = rows[4].replace(b'"endY":-100', b'"endY":-100.00000000000000000000000000001')
        self.assertEqual(self.inspect(b"".join(rows))["status"], "review")
        for v in (True, "1", Decimal("NaN")):
            with self.assertRaises(ValueError):
                wire_groups.endpoints(dict(startX=v, startY=1, endX=2, endY=3))

    def test_empty_or_orphan_is_never_a_pass(self):
        rows = self.good.splitlines(keepends=True)
        self.assertEqual(self.inspect(b"".join(rows[:3]))["status"], "no_groups")
        self.assertEqual(self.inspect(b"".join(rows[:4]))["issues"][0]["code"], "EMPTY_GROUP")
        with self.assertRaises(ValueError):
            self.inspect((DATA / "orphan.esch2").read_bytes())

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_read_only_mode_and_cli_failure(self, check):
        args = SimpleNamespace(mode="wire-groups", source=DATA / "gap.esch2")
        r, code = native.run(args, "cli")
        self.assertEqual((code, r["wire_groups"]["status"]), (1, "review"))
        self.assertEqual(args.source.read_bytes(), self.gap)
        check.return_value = dict(ok=True, warnings=1)
        r, code = native.run(args, "cli")
        self.assertEqual(code, 1)
        self.assertNotIn("wire_groups", r)

    def test_long_wire_iterative_walk_and_bounded_sample(self):
        chain = [(i, (i, 1), (i+1, 1)) for i in range(2500)]
        self.assertEqual(list(wire_groups.inspect_group(chain)), [])
        issue, = wire_groups.inspect_group(chain[::2])
        self.assertEqual((issue["components"], len(issue["sample"])), (1250, 4))
