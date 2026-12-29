"""One-export review counts logical pins, not physical copper features."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "jlceda-design/scripts"
DATA = SCRIPTS.parent / "assets/selftest"
sys.path.insert(0, str(SCRIPTS))
import check


class EndpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def review(self, rows, physical=False, **kwargs):
        path = self.dir / "pins.csv"
        path.write_text("ref,pin,net\n" + rows, encoding="utf8")
        return check.endpoint_review(path, physical, **kwargs)

    def test_two_pin_opt_in_even_with_other_devices_on_the_net(self):
        for name, physical in [("sch", False), ("pads", True)]:
            path = DATA / f"clock-{name}.json"
            base = check.endpoint_review(path, physical, device_peers=True)
            self.assertFalse(base["review_needed"])
            self.assertNotIn("same_net_pairs", base)
            r = check.endpoint_review(path, physical, device_peers=True, two_pin=True)
            self.assertEqual(r["single_device_nets"], [])
            item, = r["same_net_pairs"]
            self.assertEqual((item["ref"], item["net"], item["external_pins"]), ("R7", "SPI_CLK", 2))
            self.assertEqual(item.get("pad_counts"), [1, 1] if physical else None)
            fixed = check.endpoint_review(DATA / f"clock-fixed-{name}.json", physical, two_pin=True)
            self.assertFalse(fixed["review_needed"])
            self.assertEqual(fixed["same_net_pairs"], [])

    def test_count_all_distinct_pins_including_blanks(self):
        rows = "R1,1,X\nR1,2,X\nR1,3,\nR2,1,\nR2,2,\nR3,1,X\nR3,2,\n"
        r = self.review(rows, two_pin=True)
        self.assertEqual((r["two_pin_refs"], r["two_pin_comparable"]), (2, 0))
        self.assertEqual(r["same_net_pairs"], [])
        self.assertEqual(len(r["blank_pins"]), 4)

    def test_split_pads_do_not_create_extra_terminals(self):
        rows = "R1,02,N\nR1,01,N\nR1,01,N\nTP,1,N\nTP,1,N\n"
        r = self.review(rows, True, two_pin=True)
        self.assertEqual(r["two_pin_refs"], 1)
        self.assertEqual(r["same_net_pairs"], [dict(ref="R1", net="N", pins=["01", "02"],
                                                   external_pins=1, pad_counts=[2, 1])])
        with self.assertRaises(ValueError):
            self.review(rows+"R1,01,n\n", True, two_pin=True)

    def test_case_variants_are_distinct_and_anonymous_nets_are_exact(self):
        r = self.review("R1,1,CLK\nR1,2,clk\nX,1,$N1\nX,2,$N1\n", two_pin=True)
        self.assertEqual(r["two_pin_comparable"], 2)
        self.assertEqual(r["same_net_pairs"], [dict(ref="X", pins=["1", "2"], net="$N1", external_pins=0)])
        self.assertEqual(len(r["case_variants"]), 1)

    def test_pair_and_peer_flags_can_both_apply(self):
        r = self.review("J1,2,GND\nJ1,1,GND\n", two_pin=True, device_peers=True)
        self.assertEqual(r["single_device_nets"][0]["ref"], "J1")
        self.assertEqual(r["same_net_pairs"][0]["ref"], "J1")

    def test_two_pin_summary_limit_and_full_report(self):
        path = self.dir / "pins.csv"
        path.write_bytes(b"ref,pin,net\nR2,2,A\nR1,1,A\nR2,1,A\nR1,2,A\n")
        report = self.dir / "all.json"
        proc = subprocess.run([sys.executable, "-B", SCRIPTS / "check.py", "endpoints", path,
                               "--two-pin", "--limit", "1", "--report", report], capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 1)
        result = json.loads(proc.stdout)
        self.assertEqual(result["same_net_pairs_count"], 2)
        self.assertEqual([x["ref"] for x in result["same_net_pairs_sample"]], ["R1"])
        full = json.loads(report.read_bytes())
        self.assertEqual([x["ref"] for x in full["same_net_pairs"]], ["R1", "R2"])

    def test_peer_review_opt_in_and_corrected_export(self):
        for suffix, physical in [("sch", False), ("pads", True)]:
            path = DATA / f"usb-{suffix}.json"
            baseline = check.endpoint_review(path, physical)
            self.assertNotIn("single_device_nets", baseline)
            self.assertFalse(baseline["review_needed"])
            result = check.endpoint_review(path, physical, device_peers=True)
            self.assertTrue(result["review_needed"])
            row, = result["single_device_nets"]
            self.assertEqual((row["net"], row["ref"], row["pins"]), ("USB_DP", "J1", ["A6", "B6"]))
            self.assertEqual(row.get("pad_counts"), [1, 1] if physical else None)
            fixed = check.endpoint_review(DATA / f"usb-fixed-{suffix}.json", physical, device_peers=True)
            self.assertFalse(fixed["review_needed"])
            self.assertEqual(fixed["single_device_nets"], [])

    def test_physical_pad_multiplicity_is_not_a_second_pin(self):
        rows = "J1,01,VBUS\nJ1,01,VBUS\nJ1,02,DP\nJ1,02,DP\nJ1,2,DP\n"
        result = self.review(rows, True, device_peers=True)
        self.assertEqual(result["singletons"], [dict(net="VBUS", ref="J1", pin="01", pads=2)])
        self.assertEqual(result["single_device_nets"], [
            dict(net="DP", ref="J1", pin_count=2, pins=["02", "2"], pad_counts=[2, 1])])
        with self.assertRaises(ValueError):
            self.review(rows + "J1,2,DM\n", True, device_peers=True)

    def test_single_device_uses_exact_names_and_does_not_infer_peers(self):
        rows = ("J1,01,CLK\nJ1,2,CLK\nJ2,1,clk\nJ2,2,clk\nX,1,$N1\nX,2,$N1\n"
                "J1,3,GND\nJ10,1,GND\nJ1,4,\nJ1,5,\n")
        result = self.review(rows, device_peers=True)
        self.assertEqual([r["net"] for r in result["single_device_nets"]], ["$N1", "CLK", "clk"])
        self.assertEqual(len(result["case_variants"]), 1)
        self.assertEqual(len(result["blank_pins"]), 2)
        self.assertEqual(result, self.review("\n".join(reversed(rows.splitlines())), device_peers=True))

    def test_peer_summary_keeps_pad_counts_aligned_without_changing_report(self):
        rows = "".join(f"U1,{i:02},BUS\n" * i for i in range(1, 14))
        report = self.review(rows, True, device_peers=True)
        sample, = check.brief(report, 1)["single_device_nets_sample"]
        self.assertEqual(sample["pin_count"], 13)
        self.assertEqual(sample["pins"], [f"{i:02}" for i in range(1, 9)])
        self.assertEqual(sample["pad_counts"], list(range(1, 9)))
        self.assertEqual(len(report["single_device_nets"][0]["pins"]), 13)
        self.assertNotIn("single_device_nets_sample", check.brief(report, 0))

    def test_peer_report_is_complete_and_exclusive(self):
        output = self.dir / "peer.json"
        command = [sys.executable, "-B", "-S", SCRIPTS / "check.py", "endpoints",
                   DATA / "usb-pads.json", "--physical", "--device-peers", "--limit", "0", "--report", output]
        proc = subprocess.run(command, cwd=self.dir, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["single_device_nets_count"], 1)
        saved = output.read_bytes()
        self.assertEqual(json.loads(saved)["single_device_nets"][0]["pins"], ["A6", "B6"])
        self.assertEqual(subprocess.run(command, cwd=self.dir, capture_output=True, timeout=20).returncode, 2)
        self.assertEqual(saved, output.read_bytes())

    def test_missing_peer_and_blank_distinct(self):
        r = self.review("U1,01,CLK\nU1,1,\nD1,2,\n")
        self.assertEqual(r["singletons"], [dict(ref="U1", pin="01", net="CLK")])
        self.assertEqual(r["blank_pins"], [dict(ref="D1", pin="2"), dict(ref="U1", pin="1")])
        self.assertEqual(r["named_nets"], 1)
        self.assertTrue(self.review("U1,1,A\nU1,2,A\nU1,3,\n")["review_needed"])

    def test_distinct_spellings_never_merge_even_on_multidrop_nets(self):
        rows = "U1,1,SCL\nR1,1,SCL\nU1,2,scl\nR1,2,scl\nU2,1,Scl\nR2,2,Scl\n"
        result = self.review(rows)
        self.assertTrue(result["review_needed"])
        self.assertEqual(result["singletons"], [])
        group, = result["case_variants"]
        self.assertEqual([(n["net"], n["pins"]) for n in group], [("SCL", 2), ("Scl", 2), ("scl", 2)])
        self.assertEqual(result, self.review("\n".join(reversed(rows.splitlines()))))

    def test_automatic_labels_still_count_and_only_ascii_letters_fold(self):
        r = self.review("X,1,$N1\nX,2,$n1\nX,3,Å\nX,4,å\nX,5,复位_N\nX,6,复位_n\n")
        self.assertEqual(len(r["singletons"]), 6)
        group, = r["case_variants"]
        self.assertEqual([n["net"] for n in group], ["复位_N", "复位_n"])

    def test_repeated_pad_counts_and_conflicts(self):
        rows = "J1,02,VPP\nJ1,02,VPP\nU1,1,GND\nU1,2,GND\n"
        with self.assertRaises(ValueError):
            self.review(rows)
        report = self.review(rows, True)
        self.assertEqual(report["singletons"], [dict(net="VPP", ref="J1", pin="02", pads=2)])
        self.assertEqual((report["physical_pads"], report["logical_pins"]), (4, 3))
        with self.assertRaises(ValueError):
            self.review(rows + "J1,02,GND\n", True)
        with self.assertRaisesRegex(ValueError, "同号焊盘异网"):
            check.endpoint_review(ROOT / "examples/led/pads-mixed.json", True)

    def test_unsupported_or_empty_input(self):
        with self.assertRaises(ValueError):
            self.review("R1,1,\n")
        for name, physical in [("uart-sch.json", True), ("uart-pads.json", False)]:
            with self.assertRaises(ValueError):
                check.endpoint_review(DATA / name, physical)
        path = self.dir / "test.enet"
        for raw in ('{"components":{},"components":{}}', '{"components":null}', '[]'):
            path.write_text(raw, encoding="utf8")
            with self.assertRaises(ValueError):
                check.endpoint_review(path, False)

    def test_no_peer_inference_from_rule_names_or_empty_net_names(self):
        path = self.dir / "sch.enet"
        value = json.loads((DATA / "uart-sch.json").read_bytes())
        value["designRule"] = dict(netRule={"unused": {"net": "unused"}})
        path.write_text(json.dumps(value), encoding="utf8")
        result = check.endpoint_review(path, False)
        self.assertEqual(result["named_nets"], 3)
        # This intentionally swapped schematic has two pins per net. Only the independent spec reveals it.
        self.assertFalse(result["review_needed"])
        value["components"]["J2"]["pinInfoMap"]["2"]["net"] = ""
        path.write_text(json.dumps(value), encoding="utf8")
        r = check.endpoint_review(path, False)
        self.assertEqual(r["singletons"], [dict(net="MCU_RX", ref="U1", pin="6")])
        self.assertEqual(r["blank_pins"], [dict(ref="J2", pin="2")])

    def test_summary_and_complete_json_are_read_only(self):
        source = self.dir / "pads.json"
        old = (DATA / "uart-case.json").read_bytes()
        source.write_bytes(old)
        output = self.dir / "detail.json"
        cmd = [sys.executable, "-S", "-B", SCRIPTS / "check.py", "endpoints", source,
               "--physical", "--report", output, "--limit", "0"]
        def call():
            return subprocess.run(cmd, cwd=self.dir, capture_output=True, timeout=20,
                                  env=dict(os.environ, PATH="", PYTHONPATH=""))
        proc = call()
        self.assertEqual(proc.returncode, 1, proc.stdout)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["singletons_count"], 2)
        self.assertNotIn("singletons_sample", summary)
        saved = output.read_bytes()
        self.assertEqual(len(json.loads(saved)["singletons"]), 2)
        self.assertEqual(call().returncode, 2)
        self.assertEqual(output.read_bytes(), saved)
        self.assertEqual(source.read_bytes(), old)
