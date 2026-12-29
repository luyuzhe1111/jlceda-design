"""An NC entry requires three present, unassigned pins. It never waives pad errors."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
LED = ROOT / "examples" / "led"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import check
import handoff_html


class NcReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.args = SimpleNamespace(mode="handoff", physical=False, require_pair=False,
                                    expected=self.dir/"expected.csv", schematic=self.dir/"sch.csv",
                                    pcb=self.dir/"pcb.csv", nc_list=self.dir/"nc.json")
        self.paths = [self.args.expected, self.args.schematic, self.args.pcb]
        for path in self.paths:
            self.table(path, "")
        self.entry = dict(ref="U1", pin="01", reason="reserved", source="Rev A §4")
        self.write([self.entry])

    def table(self, path, net):
        text = "ref,pin,net\nU1,2,VCC\n"
        if net is not None:
            text += "U1,01," + net + "\n"
        path.write_bytes(text.encode())

    def write(self, entries):
        self.args.nc_list.write_bytes(json.dumps(dict(version=1, pins=entries)).encode())

    def check_type(self, expected):
        report, code = check.run(self.args)
        self.assertEqual(code, 1)
        self.assertFalse(report["match"])
        self.assertEqual(len(report["differences"]), 1)
        change = report["differences"][0]
        self.assertEqual(change["type"], expected)
        return change

    def test_opt_in_and_empty_declarations(self):
        self.write([])
        self.check_type("nc_undocumented")
        self.args.nc_list = None
        report, code = check.run(self.args)
        self.assertEqual(code, 0)
        self.assertNotIn("nc_issues", report)
        self.assertEqual(report["blank_pins"], [("U1", "01")])

    def test_literal_nc_is_a_net(self):
        for path in self.paths:
            self.table(path, "NC")
        self.check_type("nc_connected")
        self.write([])
        self.assertEqual(check.run(self.args)[1], 0)

    def test_missing_and_wrong_board_pin_remain_visible(self):
        self.table(self.args.pcb, None)
        self.assertEqual(self.check_type("pcb_only")["nc_issue"], "nc_missing")
        self.table(self.args.pcb, "GND")
        self.assertEqual(self.check_type("pcb_only")["nc_issue"], "nc_connected")
        for path in self.paths:
            self.table(path, None)
        self.check_type("nc_missing")

    def test_pin_is_an_exact_string(self):
        self.write([dict(self.entry, pin="1")])
        report, code = check.run(self.args)
        self.assertEqual(code, 1)
        self.assertEqual(report["nc_issues"], 2)
        self.assertEqual(report["matching_pins"], 1)
        self.assertEqual([x["pin"] for x in report["differences"]], ["01", "1"])

    def test_invalid_list(self):
        for entries in ([self.entry, self.entry], [dict(self.entry, source=" ")],
                        [dict(self.entry, pin=1)], [dict(self.entry, approval=True)], [None], {}):
            self.write(entries)
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                check.run(self.args)
        for raw in (b'{"version":1,"pins":[],"pins":[]}', b'{"version":true,"pins":[]}'):
            self.args.nc_list.write_bytes(raw)
            with self.assertRaises(ValueError):
                check.run(self.args)
        self.args.nc_list = self.args.pcb
        with self.assertRaisesRegex(ValueError, "独立输入"):
            check.run(self.args)

    def test_approved_blank_does_not_hide_pad_count_or_conflicts(self):
        self.args.physical = self.args.require_pair = True
        self.args.schematic = LED / "schematic-nc.json"
        self.args.expected = LED / "expected-nc.csv"
        self.args.nc_list = LED / "nc-list.json"
        self.args.pcb = self.dir / "pads.json"
        obj = json.loads((LED/"pads-nc.json").read_bytes())
        obj["padCount"] += 1
        pad = dict(id="extra", pin="3", net="")
        next(c for c in obj["components"] if c["ref"] == "J1")["pads"].append(pad)
        self.args.pcb.write_bytes(json.dumps(obj).encode())
        self.assertEqual(self.check_type("pad_count")["actual_pads"], 2)
        pad["net"] = "GND"
        self.args.pcb.write_bytes(json.dumps(obj).encode())
        self.assertEqual(self.check_type("pad_net_conflicts")["nc_issue"], "nc_connected")

    def test_html_evidence_escaped_and_not_truncated(self):
        self.write([dict(self.entry, reason="<img src=x>", source="a & b")])
        report, code = check.run(self.args)
        self.assertEqual(code, 0)
        page = handoff_html.render(report)
        self.assertIn("&lt;img src=x&gt;", page)
        self.assertIn("a &amp; b", page)
        self.assertNotIn("<img", page)
        self.assertNotIn(str(self.dir), page)
        self.assertIn("nc.json", page)
        self.write([])
        page = handoff_html.render(check.run(self.args)[0])
        self.assertIn("空网缺依据", page)
        self.assertNotIn("所列引脚未见差异", page)
