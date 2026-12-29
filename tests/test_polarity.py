"""Check direct differential polarity and retain the underlying four endpoint records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
DATA = SKILL / "assets/selftest"
sys.path.insert(0, str(SKILL / "scripts"))
import polarity


class PolarityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = [Path(tmp.name) / name for name in ("pair.csv", "sch.json", "pads.json")]
        self.csv = (DATA / "pair.csv").read_text(encoding="utf8")
        self.sch = json.loads((DATA / "pair-sch.json").read_bytes())
        self.board = json.loads((DATA / "pair-pads.json").read_bytes())
        self.rx = self.sch["components"]["U2"]["pinInfoMap"]
        self.pads = self.board["components"][1]["pads"]

    def compare(self):
        for p, s in zip(self.paths, [self.csv, json.dumps(self.sch), json.dumps(self.board)]):
            p.write_bytes(s.encode())
        return polarity.compare(*self.paths)

    def test_roles_are_declared_not_guessed_from_suffix(self):
        for obj in self.sch["components"].values():
            for pin in obj["pinInfoMap"].values():
                pin["net"] = {"D0_P": "$1", "D0_N": "$2"}[pin["net"]]
        for obj in self.board["components"]:
            for pad in obj["pads"]:
                pad["net"] = {"D0_P": "$1", "D0_N": "$2"}[pad["net"]]
        row, = self.compare()["pair_checks"]
        self.assertEqual(row["issues"], [])
        self.assertEqual(row["endpoints"][0]["pin"], "07")

    def test_crossed_in_schematic_only(self):
        self.rx["12"]["net"], self.rx["11"]["net"] = "D0_N", "D0_P"
        row, = self.compare()["differences"]
        self.assertEqual(row["issues"], ["schematic_crossed", "snapshot_difference"])

    def test_distinct_splits_and_missing_contacts(self):
        self.rx["12"]["net"] = "other"
        self.pads.pop()
        self.board["padCount"] -= 1
        row, = self.compare()["differences"]
        self.assertEqual((row["schematic"], row["pcb"]), ("split", "missing"))
        del self.rx["12"]
        self.assertEqual(self.compare()["differences"][0]["schematic"], "missing")

    def test_blank_and_merged(self):
        self.rx["12"]["net"] = ""
        self.pads[0]["net"] = "D0_N"
        row, = self.compare()["differences"]
        self.assertEqual((row["schematic"], row["pcb"]), ("blank", "merged"))

    def test_both_straight_but_snapshot_labels_changed(self):
        for obj in self.board["components"]:
            obj["pads"][0]["net"] = "TX"
        row, = self.compare()["differences"]
        self.assertEqual(row["issues"], ["snapshot_difference"])

    def test_extra_contacts_on_each_side(self):
        self.rx["14"] = dict(net="D0_P")
        self.pads.append(dict(id="extra", pin="14", net="D0_N"))
        self.board["padCount"] += 1
        row, = self.compare()["differences"]
        self.assertEqual(row["schematic_extra"], {"D0_P": 1})
        self.assertEqual(row["pcb_extra"], {"D0_N": 1})

    def test_multiple_pads_not_mistaken_for_external_pin(self):
        self.pads.append(dict(self.pads[0], id="extra"))
        self.board["padCount"] += 1
        row, = self.compare()["differences"]
        self.assertEqual(row["pcb"], "multiple_pads")
        self.assertEqual(row["pcb_extra"], {})
        self.assertEqual(row["endpoints"][2]["pad_count"], 2)

    def test_cross_lane_net_sharing(self):
        self.csv += "D1,U1,09,10,U2,13,14,Test\n"
        for i, keys in enumerate([("09", "10"), ("13", "14")]):
            obj = self.board["components"][i]
            for k, net in zip(keys, ("D0_P", "D1_N")):
                obj["pads"].append(dict(id=k, pin=k, net=net))
                self.board["padCount"] += 1
                self.sch["components"][obj["ref"]]["pinInfoMap"][k] = dict(net=net)
        rows = self.compare()["differences"]
        self.assertEqual([r["pcb_extra"] for r in rows], [{"D0_P": 2}, {"D0_P": 2}])

    def test_duplicate_lane_or_reused_terminal_or_missing_source(self):
        base = self.csv
        for extra in ("D0,U1,09,10,U2,13,14,Test", "D2,U1,07,10,U2,13,14,Test",
                      "D3,U1,09,09,U2,13,14,Test", "D4,U1,09,10,U2,13,14,"):
            self.csv = base + extra
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.compare()

    def test_wrong_board_rejected(self):
        self.board["document"] = "other"
        with self.assertRaises(ValueError):
            self.compare()

    def test_report_retains_good_pads_without_overwriting(self):
        self.compare()
        target = self.paths[0].parent / "report.json"
        cmd = [sys.executable, "-B", SKILL / "scripts/check.py", "polarity", *self.paths,
               "--limit", "0", "--report", target]
        proc = subprocess.run(cmd, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("pair_checks", json.loads(proc.stdout))
        report = target.read_bytes()
        self.assertEqual(json.loads(report)["pair_checks"][0]["endpoints"][2]["pads"], self.pads[:1])
        self.assertEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 2)
        self.assertEqual(target.read_bytes(), report)
