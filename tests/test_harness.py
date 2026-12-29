"""Independent board readbacks, expected wire map and observed continuity."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
DATA = SKILL / "assets/selftest"
sys.path.insert(0, str(SKILL / "scripts"))
import harness


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        names = "harness.json harness-ok.csv main-sch.json main-pads.json panel-sch.json panel-pads.json"
        self.paths = [self.work / n for n in names.split()]
        for p in self.paths:
            p.write_bytes((DATA / p.name).read_bytes())
        self.plan = json.loads(self.paths[0].read_bytes())
        self.pcb = json.loads(self.paths[5].read_bytes())
        self.pads = self.pcb["components"][0]["pads"]

    def compare(self):
        self.paths[0].write_bytes(json.dumps(self.plan).encode())
        self.paths[5].write_bytes(json.dumps(self.pcb).encode())
        return harness.compare(*self.paths)

    def observe(self, data):
        self.paths[1].write_bytes(("a_pin,b_pin\n" + data).encode())

    def cli(self, *args):
        p = subprocess.run([sys.executable, "-B", SKILL / "scripts/check.py", "harness", *self.paths, *args],
                           capture_output=True, timeout=20)
        return p.returncode, json.loads(p.stdout)

    def test_distinct_local_names_and_contact_numbers(self):
        r = self.compare()
        self.assertEqual(r["matching_cores"], 4)
        c = r["core_checks"][1]
        self.assertEqual((c["a_schematic"], c["b_schematic"]), ("MCU_TX", "PANEL_RX"))
        self.assertEqual((c["observed_a"], c["observed_b"]), (["02"], ["03"]))
        self.observe("01,04\n2,03\n03,02\n04,01")
        self.assertEqual(self.compare()["missing_pairs"], 1)

    def test_plan_not_one_to_one(self):
        row, other = self.plan["cores"][:2]
        for key in ("a_pin", "b_pin", "id"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.plan["cores"][0] = dict(row, **{key: other[key]})
                self.compare()

    def test_blank_net_or_non_string(self):
        for net in ("", "  ", None, 1):
            self.plan["cores"][0]["a_net"] = net
            with self.assertRaises(ValueError):
                self.compare()

    def test_two_distinct_boards_required(self):
        self.plan["a"]["pcb"] = self.plan["b"]["pcb"]
        with self.assertRaisesRegex(ValueError, "不同的板卡"):
            self.compare()

    def test_swapped_boards_and_wrong_schematic(self):
        for order in ((0, 1, 4, 5, 2, 3), (0, 1, 4, 3, 2, 5)):
            with self.assertRaises(ValueError):
                harness.compare(*(self.paths[i] for i in order))

    def test_strict_readback(self):
        s = json.loads(self.paths[2].read_bytes())
        del s["jlcedaDesign"]
        self.paths[2].write_bytes(json.dumps(s).encode())
        with self.assertRaisesRegex(ValueError, "关联信息"):
            self.compare()

    def test_duplicate_and_empty_measurements(self):
        for rows in ("01,04\n01,04", "", "01,"):
            self.observe(rows)
            with self.assertRaises(ValueError):
                self.compare()

    def test_missing_record_is_not_an_open_circuit_diagnosis(self):
        self.observe("02,03\n03,02\n04,01")
        self.assertEqual(self.compare()["differences"][0]["issues"], ["pair_not_recorded"])

    def test_extra_link_affects_both_cores_even_when_all_expected_pairs_present(self):
        self.observe("01,04\n02,03\n03,02\n04,01\n01,03")
        r = self.compare()
        self.assertEqual((r["missing_pairs"], r["unexpected_pairs"], r["cable_affected_cores"]), (0, 1, 2))
        self.assertEqual([c["issues"] for c in r["core_checks"][:2]], [["unexpected_peer"]] * 2)

    def test_unrelated_extra_measurement_cannot_pass(self):
        self.observe("01,04\n02,03\n03,02\n04,01\nx,y")
        code, r = self.cli()
        self.assertEqual((code, r["match"], r["matching_cores"], r["unexpected_pairs"]), (1, False, 4, 1))

    def test_mechanical_contact_is_not_silently_excluded(self):
        self.pads.append(dict(id="tab", pin="MP", net=""))
        self.pcb["padCount"] += 1
        self.assertEqual(self.compare()["differences"], [dict(type="unlisted_contact", ref="J2", side="b", pin="MP")])

    def test_same_number_multiple_pads_with_one_empty_net(self):
        self.pads.append(dict(self.pads[1], id="extra", net=""))
        self.pcb["padCount"] += 1
        r = self.compare()
        self.assertEqual(r["board_endpoint_errors"], 1)
        self.assertEqual(r["differences"][0]["issues"], ["b_pad_count", "b_pad_net"])

    def test_missing_pin_and_missing_pad(self):
        sch = json.loads(self.paths[4].read_bytes())
        del sch["components"]["J2"]["pinInfoMap"]["01"]
        self.paths[4].write_bytes(json.dumps(sch).encode())
        self.pads.pop(0)
        self.pcb["padCount"] -= 1
        self.assertEqual(self.compare()["differences"][0]["issues"], ["b_missing_pin", "b_pad_count"])

    def test_shared_board_error_still_detected(self):
        self.plan["cores"][1]["a_net"] = "MCU_RX"
        r = self.compare()
        self.assertEqual(r["differences"][0]["issues"], ["a_pin_net", "a_pad_net"])
        self.assertEqual(r["board_endpoint_errors"], 1)

    def test_report_is_complete_and_exclusive(self):
        self.paths[1].write_bytes((DATA / "harness-cross.csv").read_bytes())
        target = self.work / "result.json"
        code, r = self.cli("--report", target, "--limit", "0")
        self.assertEqual((code, r["differences_count"]), (1, 4))
        self.assertNotIn("differences_sample", r)
        self.assertNotIn("core_checks", r)
        saved = target.read_bytes()
        full = json.loads(saved)
        self.assertEqual(len(full["core_checks"]), 4)
        self.assertEqual(full["core_checks"][1]["observed_b"], ["02"])
        self.assertEqual(full["pcb_b"], "panel-board")
        self.assertEqual(self.cli("--report", target)[0], 2)
        self.assertEqual(target.read_bytes(), saved)

    def with_mounts(self):
        self.plan = json.loads((DATA / "harness-mounts.json").read_bytes())
        self.pcb = json.loads((DATA / "mounts-pads.json").read_bytes())
        self.pads = self.pcb["components"][0]["pads"]
        self.paths[4].write_bytes((DATA / "mounts-sch.json").read_bytes())
        return self.plan["mounts"]

    def test_only_declared_footprint_contact_can_omit_symbol_pin(self):
        shell, tab = self.with_mounts()
        r = self.compare()
        self.assertEqual(r["differences"], [])
        self.assertEqual([m["actual_count"] for m in r["mount_checks"]], [2, 1])
        self.assertIsNone(r["mount_checks"][1]["actual_pin_net"])
        shell["schematic"], tab["schematic"] = False, True
        self.assertEqual([m["issues"] for m in self.compare()["differences"]],
                         [["unexpected_pin"], ["missing_pin"]])

    def test_empty_net_requires_a_physical_pad(self):
        self.with_mounts()
        self.pads.pop()
        self.pcb["padCount"] -= 1
        self.assertEqual(self.compare()["differences"][0]["issues"], ["pad_count"])

    def test_shield_errors_and_mount_errors_are_independent_of_core_count(self):
        shell, tab = self.with_mounts()
        shell["net"] = "GND"
        self.pads[-1]["net"] = "CHASSIS"
        r = self.compare()
        self.assertEqual([m["issues"] for m in r["differences"]], [["pin_net", "pad_net"], ["pad_net"]])
        self.assertEqual((r["matching_cores"], r["board_endpoint_errors"], r["mount_errors"]), (4, 0, 2))

    def test_undeclared_extra_pad_and_duplicate_count(self):
        self.with_mounts()
        self.pads.extend([dict(self.pads[-2], id="third"), dict(id="new", pin="FIX", net="")])
        self.pcb["padCount"] += 2
        r = self.compare()
        self.assertEqual((r["unlisted_contacts"], r["mount_errors"]), (1, 1))
        self.assertEqual(r["differences"][0]["issues"], ["pad_count"])

    def test_same_label_on_different_sides_allowed_but_not_implicitly_covered(self):
        mounts = self.with_mounts()
        mounts.append(dict(mounts[0], side="a"))
        issue, = self.compare()["differences"]
        self.assertEqual((issue["side"], issue["ref"], issue["issues"]), ("a", "J1", ["missing_pin", "pad_count"]))

    def test_mounts_never_satisfy_or_hide_continuity_records(self):
        self.with_mounts()
        self.observe("01,04\n02,03\n03,02\n04,01\nextra,SH")
        r = self.compare()
        self.assertEqual(r["mount_errors"], 0)
        self.assertEqual(r["differences"], [dict(type="unexpected_pair", a_pin="extra", b_pin="SH")])

    def test_reject_invalid_or_overlapping_mounts(self):
        shell, tab = self.with_mounts()
        for field, bad in (("role", "nc"), ("pin", "02"), ("pin", "MP"), ("source", " "), ("net", None),
                           ("side", "B"), ("count", 0), ("count", True), ("schematic", 0), ("skip", True)):
            self.plan["mounts"] = [dict(shell, **{field: bad}), tab]
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                self.compare()
        for invalid in ([], None, [None], {}):
            self.plan["mounts"] = invalid
            with self.assertRaises(ValueError):
                self.compare()

    def test_full_mount_report_and_bounded_summary(self):
        self.with_mounts()
        self.pads[-2]["net"] = "GND"
        self.compare()
        target = self.work / "mount-report.json"
        code, r = self.cli("--report", target, "--limit", "0")
        self.assertEqual((code, r["mount_errors"]), (1, 1))
        self.assertNotIn("differences_sample", r)
        self.assertNotIn("mount_checks", r)
        full = json.loads(target.read_bytes())
        self.assertEqual(full["mount_checks"][0]["pads"], self.pads[-3:-1])
        self.assertEqual(full["differences"][0]["wrong_pads"], [self.pads[-2]])

    def test_duplicate_input(self):
        self.paths[5] = self.paths[3]
        self.assertEqual(self.cli()[0], 2)


if __name__ == "__main__":
    unittest.main()
