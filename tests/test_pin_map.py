"""Offline pin-to-pad checks with independent schematic and PCB identities."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
DATA = SKILL / "assets/selftest"
sys.path.insert(0, str(SKILL / "scripts"))
import pin_map


class PinMapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.plan = (DATA / "usb-map.csv").read_text(encoding="utf-8")
        self.sch = json.loads((DATA / "usb-map-sch.json").read_bytes())
        self.pcb = json.loads((DATA / "usb-fixed-pads.json").read_bytes())
        self.pads = self.pcb["components"][0]["pads"]
        self.pins = self.sch["components"]["J1"]["pinInfoMap"]

    def files(self):
        paths = [self.work / name for name in ("map.csv", "sch.json", "pcb.json")]
        for p, text in zip(paths, [self.plan, json.dumps(self.sch), json.dumps(self.pcb)]):
            p.write_bytes(text.encode("utf-8"))
        return paths

    def test_one_pin_to_two_numbers_and_same_number_to_two_pads(self):
        self.plan = self.plan.replace("A6,USB_DP,1", "A6,USB_DP,2")
        self.pads.append(dict(self.pads[0], id="second"))
        self.pcb["padCount"] += 1
        r = pin_map.compare(*self.files())
        self.assertEqual(r["differences"], [])
        self.assertEqual((r["actual_pins"], r["actual_pad_numbers"], r["actual_pads"]), (2, 4, 5))

    def test_same_number_conflict_and_count_both_reported(self):
        self.pads.append(dict(self.pads[0], id="second", net="GND"))
        self.pcb["padCount"] += 1
        issue, = pin_map.compare(*self.files())["differences"]
        self.assertEqual(issue["pad_issues"], ["pad_count", "pad_net_conflict"])
        self.assertEqual(issue["pin"], "D+")

    def test_schematic_once_per_pin_and_pcb_independent(self):
        self.pins["D+"]["net"] = "GND"
        self.pads[0]["net"] = "GND"
        result = pin_map.compare(*self.files())
        self.assertEqual([v["type"] for v in result["differences"]], ["pin_net", "pad_net"])
        self.assertEqual((result["pin_errors"], result["pad_number_errors"]), (1, 1))

    def test_extra_and_missing_preserve_leading_zero_and_case(self):
        self.pins["D+"]["number"] = "d+"
        self.pads[1]["pin"] = "0B6"
        result = pin_map.compare(*self.files())
        self.assertEqual({v["type"] for v in result["differences"]},
                         {"extra_pin", "missing_pin", "extra_pad", "missing_pad"})

    def test_blank_is_not_missing(self):
        self.plan = self.plan.replace("USB_DP", "")
        self.pins["D+"]["net"] = ""
        self.pads[0]["net"] = self.pads[1]["net"] = ""
        result = pin_map.compare(*self.files())
        self.assertEqual((result["expected_blank_pins"], result["differences"]), (1, []))
        del self.pins["D+"]
        issue, = pin_map.compare(*self.files())["differences"]
        self.assertEqual((issue["type"], issue["expected"], issue["schematic"]), ("missing_pin", "", None))

    def test_must_pair_project_and_document(self):
        self.pcb["document"] = "other"
        with self.assertRaises(ValueError):
            pin_map.compare(*self.files())
        self.pcb["document"] = self.sch["jlcedaDesign"]["pcb"]
        del self.sch["jlcedaDesign"]
        with self.assertRaises(ValueError):
            pin_map.compare(*self.files())

    def test_ambiguous_or_malformed_map(self):
        original = self.plan
        for before, after in [("B7", "A6"), ("B6,USB_DP", "B6,USB_DM"), (",1,", ",0,"),
                              (",1,", ",1.0,"), (",1,", ",-1,"), ("教学连接器触点表 Rev A", ""),
                              ("source", "src"), ("D+", "")]:
            self.plan = original.replace(before, after)
            with self.subTest(after=after), self.assertRaises(ValueError):
                pin_map.compare(*self.files())

    def test_summary_limit_and_complete_report_no_overwrite(self):
        self.pads[0]["net"] = "GND"
        output = self.work / "check.json"
        args = [sys.executable, "-B", SKILL / "scripts/check.py", "pin-map", *self.files(),
                "--limit", "0", "--report", output]
        proc = subprocess.run(args, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 1)
        summary = json.loads(proc.stdout)
        self.assertNotIn("differences_sample", summary)
        self.assertNotIn("mapped_pads", summary)
        first = output.read_bytes()
        self.assertEqual(len(json.loads(first)["mapped_pads"]), 4)
        self.assertEqual(subprocess.run(args, capture_output=True, timeout=20).returncode, 2)
        self.assertEqual(output.read_bytes(), first)
