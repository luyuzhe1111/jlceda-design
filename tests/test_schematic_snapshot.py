"""Use synthetic schematic exports and PCB pad records only."""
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
import schematic_snapshot as schema
from handoff_html import render


class SchematicReadbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "local-sch.json"
        self.args = SimpleNamespace(kind="enet", session="s", project="demo-led", pcb="demo-pcb",
                                    document="demo-page", report=self.out)
        self.response = dict(kind="enet", project="demo-led", pcb="demo-pcb", document="demo-page",
                             schematic="demo-sch", netlist=(LED / "readback.enet").read_text(encoding="utf8"))

    def export(self):
        with patch.object(eda, "api", return_value={"values": [dict(name="SCHEMATIC_PAGE", value=1)]}), \
             patch.object(eda, "query", return_value=self.response) as query:
            result, code = eda.enet("cli", self.args)
            call = query.call_args.args
            params = json.loads(call[call.index("--args")+1])
            self.assertEqual((params["pcb"], params["docType"]), ("demo-pcb", 1))
            self.assertEqual(code, 0)
            return result

    def compare(self, path, strict=True):
        return check.compare_handoff([LED / "expected-pads.csv", path, LED / "pads.json"], True, strict)

    def test_minimal_export_roundtrip(self):
        summary = self.export()
        self.assertEqual((summary["designators"], summary["logical_pins"], summary["nets"]), (3, 6, 3))
        self.assertEqual(self.out.read_bytes(), (LED / "schematic.json").read_bytes())
        self.assertNotIn(b"Footprint", self.out.read_bytes())
        report = self.compare(self.out)
        self.assertEqual((report["pairing"], report["matching_pins"]), ("matched", 6))
        with self.assertRaises(FileExistsError):
            self.export()

    def test_wrong_envelope_and_project_id_do_not_write(self):
        original = self.response.copy()
        for field in ["project", "document", "kind", "pcb"]:
            self.response = dict(original, **{field: "unrelated"})
            with self.assertRaises(ValueError):
                self.export()
            self.assertFalse(self.out.exists())
        self.response = original
        self.response["netlist"] = json.dumps(dict(json.loads(original["netlist"]), projectId="foreign"))
        with self.assertRaisesRegex(ValueError, "工程 ID"):
            self.export()
        self.assertFalse(self.out.exists())

    def test_invalid_json_duplicate_keys_and_unsupported_shapes(self):
        for raw in ('{"components":{},"components":{}}', "{}", "[]", "not JSON", "",
                    '{"components":{"U":{"props":{"Designator":"U1"},"pins":[]}}}',
                    self.response["netlist"].replace('"number": "2"', '"number": "1"')):
            self.response["netlist"] = raw
            with self.assertRaises(ValueError):
                self.export()
            self.assertFalse(self.out.exists())

    def test_blank_net_numeric_key_and_leading_zero_remain_distinct(self):
        obj = dict(props=dict(Designator="X1", Value="unrelated"), pinInfoMap={
            "01": {"net": ""}, "k": {"number": 1, "net": "=literal"}})
        self.response["netlist"] = "\ufeff"+json.dumps({"components": {"a": obj}})
        result = self.export()
        self.assertEqual(result["blank_pins"], 1)
        self.assertEqual(schema.pins(json.loads(self.out.read_bytes())),
                         {("X1", "01"): "", ("X1", "1"): "=literal"})

    def test_mismatched_snapshot_is_always_rejected(self):
        data = json.loads((LED / "schematic.json").read_bytes())
        for key, value in (("project", "wrong"), ("pcb", "wrong"), ("version", True), ("schematic", "")):
            changed = dict(data, jlcedaDesign={**data["jlcedaDesign"], key: value})
            self.out.write_text(json.dumps(changed), encoding="utf8")
            for strict in (True, False):
                with self.assertRaises(ValueError):
                    self.compare(self.out, strict)

    def test_legacy_unverified_and_matched_page_without_uuids(self):
        with self.assertRaises(ValueError):
            self.compare(LED / "readback.enet")
        for file, pairing, text in [("readback.enet", "unverified", "未核实图板关联"),
                                    ("schematic.json", "matched", "标识一致")]:
            report = self.compare(LED / file, False)
            self.assertEqual(report["pairing"], pairing)
            page = render(dict(report, inputs=["a", "b", "c"]))
            self.assertIn(text, page)
            self.assertNotIn("demo-pcb", page)
