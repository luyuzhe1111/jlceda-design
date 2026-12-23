"""Black-box checks using only synthetic designs and temporary exports."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).resolve().parents[1] / "jlceda-design" / "scripts" / "check.py"
PINS = "ref,pin,net\nU1,1,VDD\nU1,2,GND\nU1,3,\nR1,1,VDD\nR1,2,GND\n"
BOM = 'Designator,Quantity,Footprint,LCSC\n"R1,R2",2,0603,C100\n'
CPL = ("Designator,Footprint,LCSC,Mid X,Mid Y,Layer,Rotation\n"
       "R1,0603,C100,3mm,4mm,Top,0\nR2,0603,C100,8mm,4mm,Bottom,90\n")


class CheckCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, name, data, encoding="utf-8"):
        if not isinstance(data, str):
            data = json.dumps(data)
        (self.root / name).write_text(data, encoding=encoding)
        return name

    def check(self, expected_status, *args):
        child = subprocess.run(
            [sys.executable, "-B", str(CHECK), *args],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(child.returncode, expected_status, child.stderr or child.stdout)
        result = json.loads(child.stdout)
        if expected_status == 2:
            self.assertTrue(result.get("error"), result)
        return result

    def test_enet_vs_csv_including_blank_pin(self):
        doc = {"components": {
            "chip": {"props": {"Designator": "U1"}, "pinInfoMap": {
                "pwr": {"number": 1, "net": "VDD"},
                "gnd": {"number": "2", "net": "GND"},
                "3": {"net": ""},
            }},
            "resistor": {"props": {"Designator": "R1"}, "pinInfoMap": {
                "1": {"net": "VDD"}, "2": {"net": "GND"},
            }},
        }}
        result = self.check(0, "nets", self.put("intent.csv", PINS, "utf-8-sig"),
                            self.put("readback.enet", doc, "utf-16"))
        self.assertTrue(result["match"])
        self.assertEqual(result["actual_pins"], 5)
        self.assertEqual(result["actual_nets"], 2)
        self.assertEqual(result["blank_actual_pins_sample"], [["U1", "3"]])

    def test_wrong_nets_summary_and_full_report(self):
        wrong = PINS.replace("U1,1,VDD", "U1,1,GND").replace("U1,2,GND", "U1,2,VDD")
        args = ("nets", self.put("before.csv", PINS), self.put("after.csv", wrong))
        result = self.check(1, *args, "--limit", "1", "--report", "report.json")
        self.assertFalse(result["match"])
        self.assertEqual(result["differences_count"], 2)
        self.assertEqual(len(result["differences_sample"]), 1)
        self.assertEqual(result["merge_candidates_count"], 2)
        self.assertEqual(result["split_candidates_count"], 2)
        self.assertNotIn("inputs", result)
        report = json.loads((self.root / "report.json").read_text(encoding="utf-8"))
        self.assertEqual({(x["ref"], x["pin"], x["expected"], x["actual"])
                          for x in report["differences"]},
                         {("U1", "1", "VDD", "GND"), ("U1", "2", "GND", "VDD")})
        counts = self.check(1, *args, "--limit", "0")
        self.assertEqual(counts["differences_count"], 2)
        self.assertFalse(any(k.endswith("_sample") for k in counts))

    def test_refuse_reused_input_and_existing_report(self):
        a = self.put("a.csv", PINS)
        b = self.put("b.csv", PINS)
        self.check(2, "nets", a, a)
        for name in (a, self.put("existing.json", '{"keep":true}')):
            with self.subTest(name=name):
                original = (self.root / name).read_bytes()
                self.check(2, "nets", a, b, "--report", name)
                self.assertEqual((self.root / name).read_bytes(), original)

    def test_duplicate_pads_need_physical_mode_and_equal_counts(self):
        a = self.put("expected.csv", PINS + "U1,2,GND\n")
        b = self.put("pads.tsv", (PINS + "U1,2,GND\n").replace(",", "\t"))
        self.check(2, "nets", a, b)
        good = self.check(0, "nets", a, b, "--physical")
        self.assertEqual((good["actual_pins"], good["actual_pads"]), (5, 6))
        self.assertEqual(good["repeated_actual_sample"], [{"ref": "U1", "pin": "2", "count": 2}])
        bad = self.check(1, "nets", a, self.put("missing.csv", PINS), "--physical")
        diff, = bad["differences_sample"]
        self.assertEqual((diff["expected_pads"], diff["actual_pads"]), (2, 1))
        self.check(2, "nets", a, self.put("conflict.csv", PINS + "U1,2,VDD\n"), "--physical")

    def test_handoff_includes_missing_extra_blank_and_three_distinct_nets(self):
        sch = PINS.replace("U1,3,\n", "").replace("R1,1,VDD", "R1,1,A") + "J1,01,VDD\n"
        pcb = PINS.replace("R1,1,VDD", "R1,1,B") + "J1,1,VDD\n"
        args = ("handoff", self.put("intent.csv", PINS), self.put("sch.csv", sch),
                self.put("pcb.tsv", pcb.replace(",", "\t"), "utf-16"))
        result = self.check(1, *args, "--limit", "0", "--report", "full.json")
        self.assertNotIn("differences_sample", result)
        self.assertEqual((result["union_pins"], result["matching_pins"]), (7, 3))
        self.assertEqual((result["differences_count"], result["blank_pins_count"]), (4, 1))
        self.assertEqual((result["pcb_only"], result["schematic_only"],
                          result["shared_deviation"], result["all_different"]), (1, 2, 0, 1))
        full = json.loads((self.root / "full.json").read_text(encoding="utf-8"))
        changes = {(d["ref"], d["pin"]): d for d in full["differences"]}
        self.assertEqual(changes["U1", "3"], dict(ref="U1", pin="3", expected="",
                         schematic=None, pcb="", type="schematic_only"))
        self.assertEqual(changes["R1", "1"]["type"], "all_different")
        self.assertEqual(changes["J1", "01"]["type"], "schematic_only")
        self.assertEqual(changes["J1", "1"]["type"], "pcb_only")
        self.check(2, *args, "--report", "full.json")

    def test_handoff_shared_omission_and_blank_review(self):
        short = PINS.replace("R1,2,GND\n", "")
        result = self.check(1, "handoff", self.put("intent.csv", PINS),
                            self.put("sch.csv", short), self.put("pcb.csv", short))
        self.assertEqual(result["shared_deviation"], 1)
        self.assertEqual(result["blank_pins_sample"], [["U1", "3"]])
        self.assertEqual(result["differences_sample"], [
            dict(ref="R1", pin="2", expected="GND", schematic=None, pcb=None,
                 type="shared_deviation")
        ])

    def test_handoff_rejects_reused_file_and_duplicate_logical_pin(self):
        a, b = self.put("a.csv", PINS), self.put("b.csv", PINS)
        for inputs in ((a, b, b), (a, b, a), (a, a, b)):
            self.check(2, "handoff", *inputs)
        self.check(2, "handoff", a, b, self.put("dup.csv", PINS + "U1,2,GND\n"))

    def test_assembly_grouped_refs_and_mismatches(self):
        bom = self.put("bom.csv", BOM)
        cpl = self.put("cpl.csv", CPL)
        fitted = self.put("fitted.csv", "位号,数量,封装,立创编号\nR1,1,0603,C100\nR2,1,0603,C100\n")
        good = self.check(0, "assembly", bom, cpl, "--fitted", fitted)
        self.assertEqual(good["coordinate_unit"], "mm")
        self.assertEqual(good["supplier_parts_compared"], 2)
        self.assertEqual(good["fitted_refs"], 2)
        bad = self.put("bad.csv", CPL.replace("R1,0603,C100", "R1,0805,C200"))
        result = self.check(1, "assembly", bom, bad)
        self.assertEqual({d["type"] for d in result["differences_sample"]},
                         {"footprint", "supplier_part"})
        self.check(2, "assembly", bom, cpl, "--fitted", bom)

    def test_fitted_detects_part_missing_from_both_exports(self):
        args = ("assembly", self.put("bom.csv", BOM), self.put("cpl.csv", CPL))
        self.assertTrue(self.check(0, *args)["match"])
        fitted = self.put("fitted.csv", BOM + "C1,1,0402,C300\n")
        result = self.check(1, *args, "--fitted", fitted)
        diff, = result["differences_sample"]
        self.assertEqual((diff["type"], diff["ref"]), ("fitted_vs_bom", "C1"))

    def test_fitted_vs_cpl_when_bom_omits_part(self):
        bom = self.put("bom.csv", 'ref,qty,footprint\n"R1,R2",2,0603\n')
        cpl = self.put("cpl.csv", CPL)
        fitted = self.put("fitted.csv", BOM.replace("C100", "C200"))
        result = self.check(1, "assembly", bom, cpl, "--fitted", fitted)
        self.assertEqual(result["fitted_part_checked"], 2)
        self.assertEqual(result["differences_count"], 2)
        self.assertEqual(result["differences_sample"][0]["type"], "fitted_vs_placement")

    def test_manual_part_must_be_accounted_for(self):
        args = ("assembly", self.put("bom.csv", BOM + "J1,1,HDR,C888\n"),
                self.put("cpl.csv", CPL))
        self.check(1, *args)
        result = self.check(0, *args, "--bom-only", "J1=hand solder")
        self.assertEqual(result["exclusions_sample"][0]["ref"], "J1")
        self.check(2, *args, "--bom-only", "R1=stale")

    def test_units_and_coordinates(self):
        args = ("assembly", self.put("bom.csv", BOM))
        bare = self.put("bare.csv", CPL.replace("mm", ""))
        self.check(2, *args, bare)
        self.assertEqual(self.check(0, *args, bare, "--unit", "mil")["coordinate_unit"], "mil")
        self.check(2, *args, self.put("mixed.csv", CPL.replace("3mm", "3mil")))
        self.check(2, *args, self.put("conflict.csv", CPL), "--unit", "mil")
        self.check(2, *args, self.put("invalid.csv", CPL.replace("3mm", "NaNmm")))

    def test_bounds_examples_and_repairs(self):
        examples = CHECK.parents[2] / "examples" / "placement"
        sch = json.loads((examples / "sheet.json").read_text(encoding="utf-8"))
        result = self.check(1, "bounds", examples / "sheet.json")
        self.assertEqual(result["errors_sample"], [
            dict(code="COLLISION", objects=["U1", "OUT_LABEL"], touch=False,
                 box=["178", "94", "186", "108"]),
            dict(code="KEEPOUT", objects=["NOTE", "TITLE"], touch=False,
                 box=["200", "22", "245", "30"]),
        ])
        sch["items"][2]["box"] = [198, 94, 256, 108]
        sch["items"][3]["box"] = [90, 22, 175, 38]
        self.assertTrue(self.check(0, "bounds", self.put("sheet.json", sch))["geometry_ok"])
        pcb = json.loads((examples / "pcb.json").read_text(encoding="utf-8"))
        bad = self.check(1, "bounds", examples / "pcb.json", "--limit", "0", "--report", "out.json")
        self.assertNotIn("errors_sample", bad)
        full = json.loads((self.root / "out.json").read_text(encoding="utf-8"))
        self.assertEqual(full["errors"], [dict(code="KEEPOUT", objects=["R1", "H1_TOOL"],
                                                touch=False, box=["42", "23", "43", "25"])])
        pcb["items"][3]["box"] = [35, 23, 39, 25]
        self.assertTrue(self.check(0, "bounds", self.put("pcb.json", pcb))["geometry_ok"])
        self.check(2, "bounds", examples / "pcb.json", "--report", "out.json")

    def test_bounds_faces_touch_and_outside(self):
        plan = dict(kind="pcb", unit="mil", area=[-10, -10, 10, 10],
                    items=[dict(id="U1", side="both", box=[-10, -10, 0, 0]),
                           dict(id="J1", side="bottom", box=[0, 0, 10, 10])],
                    keepouts=[dict(id="TOP", side="top", box=[1, 1, 2, 2])])
        contact, = self.check(1, "bounds", self.put("touch.json", plan))["errors_sample"]
        self.assertTrue(contact["touch"])
        self.assertEqual(contact["objects"], ["U1", "J1"])
        plan["items"][1]["box"] = [0.01, 0, 10.01, 10]
        err, = self.check(1, "bounds", self.put("edge.json", plan))["errors_sample"]
        self.assertEqual((err["code"], err["objects"]), ("OUTSIDE", ["J1"]))

    def test_bounds_rejects_ambiguous_inputs(self):
        part = dict(id="U1", side="top", box=[1, 1, 2, 2])
        plan = dict(kind="pcb", unit="mm", area=[0, 0, 10, 10], items=[part], keepouts=[])
        for change in (dict(keepouts=[part]), dict(items=[]), dict(unit="inch"),
                       dict(items=[dict(part, side="front")]), dict(kind="sch"),
                       dict(items=[dict(id="U2", box=[1, 1, 2, 2])]),
                       dict(area=[0, 0, 0, 3]), dict(area=[0, 0, float("nan"), 3]),
                       dict(items=[dict(part, box=[True, 1, 2, 2])]), dict(gap=0.5)):
            with self.subTest(change=change):
                self.check(2, "bounds", self.put("bad.json", {**plan, **change}))

    def test_t_branch_requires_split(self):
        plan = {
            "terminals": [{"id": ref, "net": "OUT", "at": xy}
                          for ref, xy in [("U1.1", [0, 0]), ("R1.1", [20, 0]), ("C1.1", [10, 5])]],
            "wires": [{"id": "main", "net": "OUT", "points": [[0, 0], [10, 0], [20, 0]]},
                      {"id": "branch", "net": "OUT", "points": [[10, 0], [10, 5]]}],
        }
        good = self.check(0, "wires", self.put("split.json", plan))
        self.assertTrue(good["geometry_ok"])
        self.assertEqual(good["orthogonal_segments"], 3)
        self.assertEqual(good["separate_groups_by_net_count"], 0)
        del plan["wires"][0]["points"][1]
        bad = self.check(1, "wires", self.put("unsplit.json", plan))
        self.assertFalse(bad["geometry_ok"])
        self.assertIn("UNSPLIT_T", {e["code"] for e in bad["errors_sample"]})

    def test_crossing_is_visible_even_when_geometry_passes(self):
        plan = {"terminals": [], "wires": []}
        for net, path in [("A", [[-1, 0], [1, 0]]), ("B", [[0, -1], [0, 1]])]:
            plan["wires"].append({"id": net, "net": net, "points": path})
            for i, xy in enumerate(path):
                plan["terminals"].append({"id": f"{net}.{i}", "net": net, "at": xy})
        result = self.check(0, "wires", self.put("crossing.json", plan))
        crossing, = result["crossings_without_junction_sample"]
        self.assertEqual(crossing["at"], ["0", "0"])
        self.assertEqual(set(crossing["nets"]), {"A", "B"})


if __name__ == "__main__":
    unittest.main()
