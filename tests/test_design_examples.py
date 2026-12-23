"""Numerical checks for the synthetic ten-layer and buck design tutorials."""
from pathlib import Path
import json
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
CALC = ROOT / "jlceda-design" / "scripts" / "calc.py"


def estimate(*args):
    proc = subprocess.run([sys.executable, "-B", str(CALC), *args],
                          cwd=ROOT, capture_output=True, encoding="utf-8",
                          check=True, timeout=15)
    return json.loads(proc.stdout)


class DesignExamples(unittest.TestCase):
    def test_escape_process_change(self):
        for size, capacity in (("0.1", 1), ("0.075", 2)):
            v = estimate("escape", "--pitch", "0.8", "--land", "0.4", "--width", size,
                         "--clearance", size, "--gap", size)
            self.assertEqual(v["traces"], capacity)

    def test_path_changes(self):
        orig = estimate("delay", "--a", "12,6", "--a", "30,6.2", "--fixed-a", "10",
                        "--b", "42,6", "--fixed-b", "13")
        self.assertEqual([orig[k] for k in ("a_ps", "b_ps", "skew_ps")], [268, 265, 3])
        for fixed, expected in (("13", 0), ("16", 3)):
            v = estimate("delay", "--a", "12.5,6", "--a", "30,6.2", "--fixed-a", "10",
                         "--b", "12,6", "--b", "30,6.2", "--fixed-b", fixed)
            self.assertEqual(v["a_ps"], 271)
            self.assertEqual(v["skew_ps"], expected)

    def test_power_copper_and_necks(self):
        cases = [
            (["50,1,35"], 171.01, 0.513),
            (["50,2,35"], 85.51, 0.257),
            (["45,2,35", "5,1,35"], 94.06, 0.282),
            (["45,2.5,35", "5,1,35"], 78.67, 0.236),
        ]
        for supply, mv, loss in cases:
            args = ["copper", "--amps", "3", "--temp-c", "60"]
            for section in supply + supply[::-1]:
                args += ["--section", section]
            v = estimate(*args)
            self.assertAlmostEqual(v["mV"], mv, delta=0.005)
            self.assertAlmostEqual(v["W"], loss, delta=0.0005)
            if len(supply) > 1:
                self.assertEqual(v["bottleneck_sections"], [2, 3])


if __name__ == "__main__":
    unittest.main()
