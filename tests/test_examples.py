"""Run the shipped LED tutorial against its actual fixtures."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
LED = ROOT / "examples" / "led"
SCRIPT = ROOT / "jlceda-design" / "scripts" / "check.py"


class LedExample(unittest.TestCase):
    def invoke(self, status, *args):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_wrong_pin_is_detected_despite_identical_counts(self):
        inputs = ("nets", "examples/led/expected.csv")
        normal = self.invoke(0, *inputs, "examples/led/readback.enet")
        fault = self.invoke(1, *inputs, "examples/led/wrong.csv")
        for result in (normal, fault):
            self.assertEqual((result["actual_pins"], result["actual_nets"]), (6, 3))
        self.assertEqual(normal["differences_count"], 0)
        self.assertEqual(fault["differences_count"], 1)
        self.assertEqual(fault["differences_sample"], [
            {"ref": "D1", "pin": "2", "expected": "LED_A", "actual": "GND"}
        ])
        self.assertEqual(fault["split_candidates_sample"], ["LED_A"])
        self.assertEqual(fault["merge_candidates_sample"], ["GND"])

    def test_handoff_detects_shared_error_despite_matching_exports(self):
        args = ("handoff", LED / "expected.csv")
        sch, pcb = LED / "readback.enet", LED / "pcb.csv"
        bad_sch, bad_pcb = LED / "wrong.csv", LED / "pcb-wrong.csv"
        self.assertTrue(self.invoke(0, "nets", bad_sch, bad_pcb)["match"])
        good = self.invoke(0, *args, sch, pcb)
        self.assertEqual((good["matching_pins"], good["differences_count"]), (6, 0))
        for a, b, kind in [(sch, bad_pcb, "pcb_only"), (bad_sch, pcb, "schematic_only"),
                           (bad_sch, bad_pcb, "shared_deviation")]:
            with self.subTest(kind=kind):
                result = self.invoke(1, *args, a, b)
                self.assertFalse(result["match"])
                self.assertEqual(result[kind], 1)
                self.assertEqual(result["matching_pins"], 5)
                diff, = result["differences_sample"]
                self.assertEqual((diff["ref"], diff["pin"], diff["type"]), ("D1", "2", kind))

    def test_geometry_uses_the_same_pin_map(self):
        result = self.invoke(0, "wires", "examples/led/plan.json")
        self.assertTrue(result["geometry_ok"])
        self.assertEqual((result["terminal_count"], result["orthogonal_segments"]), (6, 3))
        self.assertEqual(result["crossings_without_junction_count"], 0)
        self.assertEqual(result["separate_groups_by_net_count"], 0)
        with (LED / "expected.csv").open(encoding="utf-8-sig", newline="") as source:
            pins = {f"{p['ref']}.{p['pin']}": p["net"] for p in csv.DictReader(source)}
        plan = json.loads((LED / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual({p["id"]: p["net"] for p in plan["terminals"]}, pins)

    def test_assembly_belongs_to_the_same_circuit(self):
        result = self.invoke(0, "assembly", "examples/led/bom.csv", "examples/led/cpl.csv",
                             "--fitted", "examples/led/fitted.csv")
        self.assertTrue(result["match"])
        self.assertEqual(result["coordinate_unit"], "mm")
        for key in ("bom_refs", "placement_refs", "fitted_refs", "supplier_parts_compared"):
            self.assertEqual(result[key], 3, key)
        with (LED / "bom.csv").open(encoding="utf-8-sig", newline="") as source:
            bom = {p["Designator"]: p["Footprint"] for p in csv.DictReader(source)}
        netlist = json.loads((LED / "readback.enet").read_text(encoding="utf-8"))
        props = [x["props"] for x in netlist["components"].values()]
        self.assertEqual({p["Designator"]: p["Footprint"] for p in props}, bom)


if __name__ == "__main__":
    unittest.main()
