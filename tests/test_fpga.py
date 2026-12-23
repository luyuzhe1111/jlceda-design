"""Exercise the FPGA tutorial and isolated faults through the public CLI."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "fpga"
SCRIPT = ROOT / "jlceda-design" / "scripts" / "fpga.py"


class FpgaExample(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def invoke(self, status, *args, plan="plan", fitted="fitted", rails="rails",
               board="board", ref="U1"):
        inputs = [EXAMPLE / (p + ".csv") if isinstance(p, str) else p
                  for p in (plan, fitted, rails, board)]
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *inputs, "--ref", ref, *args],
            cwd=self.work, capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        data = json.loads(result.stdout)
        if status == 2:
            self.assertTrue(data["error"])
        else:
            self.assertEqual(data["match"], status == 0)
        return data

    def edit(self, name, key, value, **changes):
        """Change one fixture row, or remove it when no replacement is given."""
        with (EXAMPLE / (name + ".csv")).open(encoding="utf-8-sig", newline="") as src:
            rows = list(csv.DictReader(src))
        row, = [r for r in rows if r[key] == value]
        if changes:
            row.update(changes)
        else:
            rows.remove(row)
        path = self.work / (name + ".csv")
        with path.open("w", encoding="utf-8", newline="") as dst:
            writer = csv.DictWriter(dst, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_baseline_counts_only_this_fpga(self):
        result = self.invoke(0)
        for field, count in dict(planned_ports=5, fitted_ports=5, listed_banks=2,
                                 supply_pins=3, board_pins=10, other_board_pins=2,
                                 differences_count=0).items():
            self.assertEqual(result[field], count, field)
        self.assertEqual(result["sample"], [])

    def test_swapped_pair_and_report_protection(self):
        path = self.work / "full.json"
        result = self.invoke(1, "--limit", "1", "--report", path, fitted="changed")
        self.assertEqual(result["differences_count"], 2)
        original = path.read_bytes()
        differences = json.loads(original)["differences"]
        self.assertEqual(result["sample"], differences[:1])
        self.assertCountEqual(differences, [
            dict(code="PIN", item="rx_n", expected="B2", actual="B1", planned_net="LINK_N",
                 fitted_board_net="LINK_P", peer_count=1, peer_sample=["J1.1"]),
            dict(code="PIN", item="rx_p", expected="B1", actual="B2", planned_net="LINK_P",
                 fitted_board_net="LINK_N", peer_count=1, peer_sample=["J1.2"]),
        ])
        self.invoke(2, "--report", path)
        self.assertEqual(path.read_bytes(), original)

    def test_voltage_nets_and_missing_supply(self):
        cases = [
            ("plan", "A1", {"mv": "3300"}, "BANK_MV", "sys_clk@12", 3300, 1800),
            ("board", "B1", {"net": "LINK_N"}, "BOARD_NET", "rx_p@B1", "LINK_P", "LINK_N"),
            ("board", "C1", {}, "RAIL_NET", "C1", "VCC_IO18", None),
            ("board", "C2", {"net": "GND"}, "RAIL_NET", "C2", "VCC_IO18", "GND"),
        ]
        for file, pin, change, code, item, expected, actual in cases:
            with self.subTest(code=code, pin=pin):
                result = self.invoke(1, **{file: self.edit(file, "pin", pin, **change)})
                self.assertEqual(result["sample"], [
                    dict(code=code, item=item, expected=expected, actual=actual)
                ])
        missing = self.invoke(1, rails=self.edit("rails", "pin", "D1"))
        self.assertEqual([d["code"] for d in missing["sample"]], ["MISSING_RAIL"] * 2)

    def test_pin_reuse_and_supply_collision(self):
        for file in ("plan", "fitted"):
            for pin, suffix in (("D3", "_PIN_REUSED"), ("C1", "_SUPPLY_PIN")):
                with self.subTest(file=file, pin=pin):
                    changed = self.edit(file, "port", "led[1]", pin=pin)
                    result = self.invoke(1, **{file: changed})
                    self.assertIn((file.upper() + suffix, pin),
                                  [(d["code"], d["item"]) for d in result["sample"]])

    def test_missing_and_unplanned_ports(self):
        for file in ("plan", "fitted"):
            with self.subTest(file=file):
                result = self.invoke(1, **{file: self.edit(file, "port", "led[0]")})
                self.assertEqual(result["sample"], [
                    dict(code="PORT_SET", item="led[0]",
                         expected=file == "fitted", actual=file == "plan")
                ])

    def test_invalid_sources_do_not_produce_reports(self):
        output = self.work / "bad.json"
        cases = [
            {"fitted": "plan"}, {"ref": "U9"},
            {"rails": self.edit("rails", "pin", "C2", mv="3300")},
            {"plan": self.edit("plan", "pin", "A1", mv="1.8")},
            {"fitted": self.edit("fitted", "pin", "D3", standard="TBD")},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.invoke(2, "--report", output, **case)
                self.assertFalse(output.exists())

    def test_no_default_or_unassigned_standard(self):
        for label in ["-", "DEFAULT", "<Unassigned>", "DEMO_DIFF\u200b"]:
            with self.subTest(standard=label):
                self.invoke(2, plan=self.edit("plan", "pin", "B1", standard=label),
                            fitted=self.edit("fitted", "pin", "B1", standard=label))

    def test_unlisted_pins_and_full_peer_list(self):
        path = self.work / "pins.json"
        board = self.work / "board.csv"
        board.write_bytes((EXAMPLE / "board.csv").read_bytes() +
                          b"\nJ2,1,LINK_P\nJ3,1,LINK_P\nJ4,1,LINK_P\n")
        summary = self.invoke(1, "--limit", "0", "--report", path, fitted="changed",
                              rails=self.edit("rails", "pin", "C1"), board=board)
        report = json.loads(path.read_bytes())
        self.assertEqual(summary["other_board_pins"], 3)
        self.assertEqual(summary["other_board_pin_sample"], [])
        self.assertNotIn("fitted_net_peers", summary)
        self.assertIn(dict(pin="C1", net="VCC_IO18"), report["other_board_pin_details"])
        self.assertEqual(len(report["fitted_net_peers"]["LINK_P"]), 4)


if __name__ == "__main__":
    unittest.main()
