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

    def page(self, status=1):
        path = self.work / "核对.html"
        cmd = [sys.executable, "-B", SKILL / "scripts/check.py", "pin-map", *self.files(),
               "--limit", "0", "--html", path]
        proc = subprocess.run(cmd, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, status, proc.stdout)
        summary = json.loads(proc.stdout)
        self.assertNotIn("differences_sample", summary)
        return summary, path.read_text(encoding="utf8")

    def test_map_report_includes_all_ids_and_multiple_flags(self):
        for i in range(5):
            self.pads.append(dict(self.pads[0], net="GND", id=f"extra-{i}"))
        self.pcb["padCount"] += 5
        r, html = self.page()
        self.assertEqual(r["pad_number_errors"], 1)
        self.assertIn('data-type="issue pad_count pad_net_conflict"', html)
        self.assertIn("extra-4", html)
        self.assertIn("6 / 1", html)
        self.assertNotIn(str(self.work), html)
        self.assertNotIn("https://", html)

    def test_one_bad_pin_affects_two_rows_but_counts_once(self):
        self.pins["D+"]["net"] = "GND"
        r, html = self.page()
        self.assertEqual((r["pin_errors"], r["pad_number_errors"]), (1, 0))
        self.assertEqual(html.count('data-type="issue pin_net"'), 2)
        self.assertEqual(html.count('data-type="ok"'), 2)

    def test_missing_extra_and_blank_rows(self):
        self.pins["D+"]["number"] = "ZZ"
        self.pins["D+"]["net"] = ""
        self.pads[1]["pin"] = "B06"
        _, html = self.page()
        self.assertEqual(html.count("<article "), 6)
        for text in ["J1.ZZ", "J1.B06", "缺行", "空网", "表外", "无对应盘", "无对应脚",
                     "issue missing_pin missing_pad", "issue extra_pin", "issue extra_pad"]:
            self.assertIn(text, html)

    def test_report_escapes_sources_and_pad_ids(self):
        self.plan = self.plan.replace("教学连接器触点表 Rev A", "<b>Rev A & B</b>")
        self.pads[0]["id"] = "<img src=x>"
        _, html = self.page(0)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img src=x&gt;", html)
        self.assertIn("&lt;b&gt;Rev A &amp; B&lt;/b&gt;", html)
        self.assertEqual(html.count("<script>"), 1)

    def test_no_overwrite_or_output_on_bad_pair(self):
        output = self.work / "existing.html"
        output.write_bytes(b"saved")
        cmd = [sys.executable, "-B", SKILL / "scripts/check.py", "pin-map"]
        def run(path):
            return subprocess.run([*cmd, *self.files(), "--html", path],
                                  capture_output=True, timeout=20).returncode
        self.assertEqual(run(output), 2)
        self.assertEqual(output.read_bytes(), b"saved")
        self.pcb["project"] = "another"
        self.assertEqual(run(self.work / "new.html"), 2)
        self.assertFalse((self.work / "new.html").exists())
