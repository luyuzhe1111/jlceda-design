import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "jlceda-design" / "scripts" / "calc.py"


class TestCalc(unittest.TestCase):
    def run_cli(self, *args, fail=False):
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), *args],
                                capture_output=True, encoding="utf-8", timeout=10)
        if fail:
            self.assertEqual(result.returncode, 2, result)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_i2c_asymmetric_shunts(self):
        args = ["i2c", "--signal", "SDA", "--vmax-v", "3.6", "--vol-v", "0.4",
                "--sink-ma", "3", "--cap-pf", "100", "--rise-ns", "300"]
        r = self.run_cli(*args, "--pullup", "3000,10", "--pullup", "6000,5")
        self.assertAlmostEqual(r["low_ohm"], 2700*5700/8400)
        self.assertAlmostEqual(r["high_ohm"], 3300*6300/9600)
        self.assertAlmostEqual(r["rise_ns"], 0.08472978603872*r["high_ohm"])
        self.assertAlmostEqual(r["sink_at_vol_ma"], 3200/r["low_ohm"])
        self.assertEqual(r["status"], "positive_margins")

    def test_i2c_boundary_and_empty_window(self):
        for cap, issues in [("100", ["sink_boundary"]), ("500", ["no_window", "sink_boundary", "rise"])]:
            result = subprocess.run([sys.executable, "-I", str(SCRIPT), "i2c", "--signal", "SCL",
                                     "--vmax-v", "3.4", "--vol-v", "0.4", "--sink-ma", "3",
                                     "--cap-pf", cap, "--rise-ns", "300", "--pullup", "1000,0"],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["issues"], issues)

    def test_i2c_invalid_input(self):
        base = ["i2c", "--signal", "SCL", "--vmax-v", "3.6", "--vol-v", "0.4",
                "--sink-ma", "3", "--cap-pf", "100", "--rise-ns", "300"]
        self.run_cli(*base, fail=True)
        for bad in ("2200,100", "0,1", "2000,-1", "NaN,5", "2k,5"):
            self.run_cli(*base, "--pullup", bad, fail=True)
        self.run_cli(*base, "--pullup", "2200,5", "--vol-v", "3.6", fail=True)

    def test_alias_interior_turns_and_multiple_periods(self):
        for source, expected in [("95,106", ["0", "6"]), ("147,154", ["46", "50"]),
                                 ("101,401", ["0", "50"]), ("49.99,49.99", ["49.99", "49.99"]),
                                 ("1,2", ["1", "2"])]:
            result = subprocess.run([sys.executable, "-I", str(SCRIPT), "alias-band",
                                     "--sample-hz", "100", "--source-hz", source,
                                     "--band-hz", "0,50", "--harmonics", "1"],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 1, result.stderr)
            row, = json.loads(result.stdout)["rows"]
            self.assertEqual(row["observed_hz"], expected)
            self.assertEqual(row["includes_nyquist"], expected[1] == "50")
            self.assertEqual(row["includes_dc"], expected[0] == "0")

    def test_alias_exact_fractional_boundary(self):
        args = ["alias-band", "--sample-hz", "100", "--band-hz", "0,1", "--harmonics", "1"]
        v = self.run_cli(*args, "--source-hz", "101.00000000000000000001,102")
        self.assertEqual(v["rows"][0]["observed_hz"], ["1.00000000000000000001", "2"])
        self.assertIsNone(v["rows"][0]["overlap_hz"])
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), *args, "--source-hz", "101,102"],
                           capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout)["rows"][0]["overlap_hz"], ["1", "1"])

    def test_alias_invalid_windows(self):
        for rate, source, band, orders in [("0", "1,2", "0,1", "1"), ("10", "2,1", "0,1", "1"),
                                            ("10", "1,2", "0,6", "1"), ("10", "1,2", "4,1", "1"),
                                            ("10", "1,2", "1,2", "65"), ("10", "1,2", "1,2", "0")]:
            self.run_cli("alias-band", "--sample-hz", rate, "--source-hz", source,
                         "--band-hz", band, "--harmonics", orders, fail=True)

    def adc_args(self, step="1", cycles="1"):
        return ["adc-settle", "--bits", "12", "--series-ohm", "0", "--switch-ohm", "1000",
                "--sample-pf", "10", "--clock-mhz", "1", "--cycles", cycles,
                "--step-fs", step, "--budget-lsb", "0.5"]

    def test_adc_parallel_source_and_time_units(self):
        r = self.run_cli(*self.adc_args(), "--divider-ohm", "3000,6000")
        equivalent = self.run_cli(*self.adc_args(), "--source-ohm", "2000")
        self.assertEqual(r, equivalent)
        self.assertAlmostEqual(r["required_us"], 0.2703274004183787)
        self.assertAlmostEqual(r["selected"]["margin_us"], 1-r["required_us"])

    def test_adc_zero_and_tiny_residual(self):
        r = self.run_cli(*self.adc_args(step="0"), "--source-ohm", "0")
        self.assertEqual((r["required_us"], r["selected"]["residual_lsb"]), (0, 0))
        r = self.run_cli(*self.adc_args(cycles="2"), "--source-ohm", "0")
        self.assertIsNone(r["selected"]["residual_lsb"])
        self.assertEqual(r["selected"]["residual_below_lsb"], 1e-75)

    def test_adc_alternatives_do_not_mask_failure(self):
        for options, passing in [(["1", "0.01", "1", "0.02"], 1), (["0.02"], None)]:
            proc = subprocess.run([sys.executable, "-I", str(SCRIPT), *self.adc_args(cycles="0.01"),
                                   "--source-ohm", "0", "--alternatives", *options],
                                  timeout=10, capture_output=True)
            self.assertEqual(proc.returncode, 1)
            r = json.loads(proc.stdout)
            self.assertEqual(r["shortest_passing_cycles"], passing)
            self.assertFalse(r["selected"]["meets_budget"])
            self.assertAlmostEqual(r["selected"]["residual_lsb"], 1506.834190998)
            self.assertEqual([x["cycles"] for x in r["options"]], sorted({0.01, *map(float, options)}))

    def test_adc_invalid_conditions(self):
        self.run_cli(*self.adc_args(), fail=True)
        self.run_cli(*self.adc_args(), "--divider-ohm", "0,10", fail=True)
        for extra in [("--divider-ohm", "1,2"), ("--bits", "33"), ("--step-fs", "1.01"),
                      ("--sample-pf", "0"), ("--clock-mhz", "0"), ("--budget-lsb", "4096"),
                      ("--alternatives", "0"), ("--series-ohm", "-1"), ("--switch-ohm", "0")]:
            self.run_cli(*self.adc_args(), "--source-ohm", "1", *extra, fail=True)

    def test_copper_series(self):
        data = self.run_cli("copper", "--amps", "2", "--temp-c", "20",
                            "--section", "50,2,50", "--section", "25,1,50",
                            "--section", "50,2,25")
        self.assertAlmostEqual(data["mOhm"], 34.482)
        self.assertAlmostEqual(data["mV"], 68.964)
        self.assertAlmostEqual(data["W"], 0.137928)
        self.assertEqual(data["min_area_mm2"], 0.05)
        self.assertEqual(data["bottleneck_sections"], [2, 3])

    def test_temperature_and_open_load(self):
        for temp in (-55, -20, 100, 200):
            with self.subTest(temp=temp):
                r = self.run_cli("copper", "--amps", "0", "--temp-c", str(temp), "--section", "35,1,35")
                self.assertAlmostEqual(r["mOhm"], 17.241 * (1 + (temp - 20) * 0.00393))
                self.assertEqual((r["mV"], r["W"]), (0, 0))

    def test_escape_boundaries(self):
        # 0.4 mm land, two 0.1 mm keepouts, 0.1 mm traces and gaps.
        for pitch, count in (("0.4", 0), ("0.6999", 0), ("0.7", 1),
                             ("0.899999999999999999999", 1), ("0.9", 2), ("1.1", 3)):
            with self.subTest(pitch=pitch):
                r = self.run_cli("escape", "--pitch", pitch, "--land", "0.4",
                                 "--width", ".1", "--clearance", ".1", "--gap", ".1")
                self.assertEqual(r["traces"], count)
        r = self.run_cli("escape", "--pitch", "1", "--land", "0.4",
                         "--width", ".2", "--clearance", "0", "--gap", "0")
        self.assertEqual(r["traces"], 3)

    def test_delay(self):
        r = self.run_cli("delay", "--a", "10,6", "--a", "5,7", "--fixed-a", "5",
                         "--b", "5,5", "--b", "10,7", "--fixed-b", "12.5")
        self.assertEqual((r["a_ps"], r["b_ps"], r["skew_ps"]), (100, 107.5, 7.5))
        r = self.run_cli("delay", "--a", "3,0.1", "--b", "1,0.3")
        self.assertEqual(r["skew_ps"], 0)

    def test_invalid(self):
        for text in ("copper --amps -1 --temp-c 20 --section 1,1,35",
                     "copper --amps 1 --temp-c -56 --section 1,1,35",
                     "copper --amps 1 --temp-c 201 --section 1,1,35",
                     "copper --amps 1 --temp-c NaN --section 1,1,35",
                     "copper --amps 1 --temp-c 20 --section 1,1,0",
                     "copper --amps 1 --temp-c 20 --section 1,1",
                     "delay --a 1,6 --b 2,Inf",
                     "delay --a 1,6 --b 2,6 --fixed-a -1",
                     "delay --a 1,0 --b 2,6",
                     "delay --a 1,7 --b 2,7 --fixed-b 1e10000",
                     "escape --pitch 1 --land .4 --width 0 --clearance .1 --gap .1",
                     "escape --pitch 1 --land .4 --width .1 --clearance .1 --gap -1"):
            with self.subTest(text=text):
                self.run_cli(*text.split(), fail=True)


if __name__ == "__main__":
    unittest.main()
