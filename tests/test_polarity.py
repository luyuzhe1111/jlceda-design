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


class SeriesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.paths = [Path(temp.name) / n for n in ("pair.csv", "sch.json", "pcb.json", "series.csv")]
        self.plan = (DATA / "pair.csv").read_text(encoding="utf8")
        self.parts = (DATA / "series.csv").read_text(encoding="utf8")
        self.sch = json.loads((DATA / "series-sch.json").read_bytes())
        self.pcb = json.loads((DATA / "series-ok.json").read_bytes())
        self.c7 = self.sch["components"]["C7"]["pinInfoMap"]
        self.pads = self.pcb["components"][1]["pads"]

    def compare(self):
        for path, value in zip(self.paths, (self.plan, json.dumps(self.sch), json.dumps(self.pcb), self.parts)):
            path.write_bytes(value.encode())
        return polarity.compare(*self.paths)

    def test_preserves_eight_endpoints_and_explicit_orientation(self):
        row, = self.compare()["pair_checks"]
        self.assertFalse(row["issues"])
        self.assertIn("Rev A", row["series_source"])
        self.assertEqual([(p["role"], p["pin"]) for p in row["endpoints"] if p["ref"] == "C8"],
                         [("n_in", "2"), ("n_out", "1")])
        self.assertEqual(row["pcb_segments"], dict(before="straight", after="straight", shared_nets=[]))

    def test_both_snapshots_cross_at_input(self):
        self.c7["1"]["net"], self.pads[0]["net"] = "TX_N", "TX_N"
        self.sch["components"]["C8"]["pinInfoMap"]["2"]["net"] = "TX_P"
        self.pcb["components"][2]["pads"][0]["net"] = "TX_P"
        row, = self.compare()["differences"]
        self.assertEqual(row["issues"], ["schematic_crossed", "pcb_crossed"])
        self.assertEqual(row["pcb_segments"]["before"], "crossed")
        self.assertEqual(row["pcb_segments"]["after"], "straight")

    def test_double_crossing_is_not_a_pass(self):
        self.pcb = json.loads((DATA / "series-double.json").read_bytes())
        row, = self.compare()["differences"]
        self.assertEqual(row["pcb"], "double_crossed")
        self.assertEqual(row["pcb_segments"], dict(before="crossed", after="crossed", shared_nets=[]))

    def test_shared_net_even_when_both_segments_straight(self):
        self.c7["2"]["net"] = self.sch["components"]["U2"]["pinInfoMap"]["12"]["net"] = "TX_P"
        row, = self.compare()["differences"]
        self.assertEqual(row["schematic"], "shared_net")
        self.assertEqual(row["schematic_segments"], dict(before="straight", after="straight", shared_nets=["TX_P"]))

    def test_blank_and_missing_are_not_classified_as_crossings(self):
        del self.c7["1"]
        self.pads[1]["net"] = ""
        row, = self.compare()["differences"]
        self.assertIn("p_part_pin_count", row["issues"])
        self.assertEqual(row["schematic_segments"]["before"], "missing")
        self.assertEqual(row["pcb_segments"]["after"], "blank")
        self.assertEqual((row["schematic"], row["pcb"]), ("unresolved", "unresolved"))

    def test_part_with_extra_unused_pin(self):
        self.c7["3"] = dict(net="")
        row, = self.compare()["differences"]
        self.assertEqual(row["issues"], ["p_part_pin_count"])

    def test_multiple_pads_and_additional_contact(self):
        self.pads.append(dict(self.pads[1], id="extra"))
        self.pcb["padCount"] += 1
        self.sch["components"]["U1"]["pinInfoMap"]["13"] = dict(net="RX_P")
        row, = self.compare()["differences"]
        self.assertEqual(row["pcb_segments"]["after"], "multiple_pads")
        self.assertEqual(row["schematic_extra"], {"RX_P": 1})
        self.assertEqual(row["pcb_extra"], {})

    def test_mixed_direct_and_coupled_pairs(self):
        self.plan += "D1,U1,09,10,U2,13,14,Demo direct\n"
        for i, ref, numbers in [(0, "U1", ["09", "10"]), (3, "U2", ["13", "14"])]:
            for num, net in zip(numbers, ["D1_P", "D1_N"]):
                self.sch["components"][ref]["pinInfoMap"][num] = dict(net=net)
                self.pcb["components"][i]["pads"].append(dict(id=ref+"-"+num, pin=num, net=net))
                self.pcb["padCount"] += 1
        r = self.compare()
        self.assertEqual((r["pairs"], r["series_pairs"], r["matching_pairs"]), (2, 1, 2))
        self.assertNotIn("series_source", r["pair_checks"][1])

    def test_bad_part_map(self):
        header, entry = self.parts.splitlines()
        for bad in (entry.replace("D0", "D9"), entry.replace("C7", "C8"), entry.replace("C7", "U2"),
                    entry.replace("1,2", "1,1"), entry+"\n"+entry, entry.rsplit(",", 1)[0]+",", ""):
            self.parts = header + "\n" + bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.compare()

    def test_cli_exclusive_output_and_full_evidence(self):
        self.compare()
        target = self.paths[0].parent / "full.json"
        cmd = [sys.executable, "-B", SKILL / "scripts/check.py", "polarity", *self.paths[:3],
               "--series", self.paths[3], "--report", target, "--limit", "0"]
        proc = subprocess.run(cmd, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0)
        report = json.loads(target.read_bytes())
        self.assertEqual(len(report["inputs"]), 4)
        self.assertEqual(len(report["pair_checks"][0]["endpoints"]), 8)
        self.assertEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 2)
