"""Synthetic PCB component pad snapshots. Never invoke a live editor."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LED = ROOT / "examples" / "led"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import check
import eda
import pad_snapshot


class PadHandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "pads.json"
        self.data = json.loads((LED / "pads.json").read_bytes())

    def compare(self, name="expected-pads.csv"):
        self.out.write_text(json.dumps(self.data), encoding="utf8")
        return check.compare_handoff([LED / name, LED / "readback.enet", self.out], True)

    def test_logical_net_match_can_hide_a_missing_pad(self):
        self.assertEqual(self.compare()["matching_pins"], 6)
        self.data["components"][1]["pads"].pop()
        self.data["padCount"] -= 1
        report = self.compare()
        self.assertEqual((report["matching_logical_pins"], report["matching_pins"]), (6, 5))
        delta, = report["differences"]
        self.assertEqual((delta["ref"], delta["pin"], delta["type"]), ("J1", "2", "pad_count"))
        self.assertEqual((delta["expected_pads"], delta["actual_pads"]), (2, 1))

    def test_net_conflict_blank_and_extra_pad(self):
        self.data["components"][1]["pads"][-1]["net"] = ""
        report = self.compare("expected.csv")
        self.assertEqual(report["pad_count_mismatches"], 1)
        self.assertEqual(report["pad_net_conflicts"], 1)
        self.assertEqual(report["blank_pins"], [("J1", "2")])
        self.assertEqual(report["differences"][0]["pcb"], ["", "GND"])

    def test_both_pads_rewired_or_device_missing(self):
        for pad in self.data["components"][1]["pads"][1:]:
            pad["net"] = "VCC_3V3"
        self.assertEqual(self.compare()["pcb_only"], 1)
        del self.data["components"][1]
        self.data["padCount"] -= 3
        report = self.compare()
        self.assertEqual((report["pad_count_mismatches"], report["pcb_only"]), (2, 2))
        self.assertIsNone(report["differences"][0]["pcb"])

    def test_invalid_inventory_or_snapshot_version(self):
        for mutate in (lambda d: d.update(padCount=True), lambda d: d.update(padCount=8),
                       lambda d: d.update(version=True), lambda d: d.update(kind="stack"),
                       lambda d: d.update(document=""), lambda d: d.update(extra=True),
                       lambda d: d["components"][0].update(pads=[]),
                       lambda d: d["components"][0].update(ref="J1"),
                       lambda d: d["components"][0].update(id="demo-J1"),
                       lambda d: d["components"][0]["pads"][0].update(id="D1-pad-2"),
                       lambda d: d["components"][0]["pads"][0].update(pin=1),
                       lambda d: d["components"][0]["pads"][0].update(net=None)):
            value = deepcopy(self.data)
            mutate(value)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                pad_snapshot.group(value)

    def test_leading_zero_and_literal_network(self):
        self.data["components"][0]["pads"][0].update(pin="01", net="=demo")
        groups = pad_snapshot.group(self.data)
        self.assertEqual(groups["D1", "01"][0]["net"], "=demo")
        self.assertNotIn(("D1", "1"), groups)

    def test_export_conflict_immutable_and_roundtrip(self):
        args = SimpleNamespace(kind="pads", project="demo-led", document="demo-pcb",
                               report=self.out, session="s")
        self.data["components"][1]["pads"][-1]["net"] = "LED_A"
        with patch.object(eda, "api", return_value={"values": [dict(name="PCB", value=3)]}), \
             patch.object(eda, "query", return_value=self.data):
            summary, code = eda.pads("cli", args)
            self.assertEqual((code, summary["conflicting_pins"], summary["repeated_pins"]), (1, 1, 1))
            self.assertEqual(json.loads(self.out.read_bytes()), self.data)
            with self.assertRaises(FileExistsError):
                eda.pads("cli", args)
            args.report = self.out.with_name("other.json")
            args.document = "other"
            with self.assertRaises(ValueError):
                eda.pads("cli", args)
            self.assertFalse(args.report.exists())
