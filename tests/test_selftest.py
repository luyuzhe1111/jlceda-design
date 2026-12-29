"""Exercise the unpacked skill with no repository, desktop tools or working directory assumptions."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "jlceda-design"
sys.path.insert(0, str(SKILL/"scripts"))
import selftest


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "离线 自检"
        self.folder = self.work / "jlceda-design"
        shutil.copytree(SKILL, self.folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    def run_sample(self, *flags, code=0):
        prog = self.folder / "scripts/selftest.py"
        # Leave PATH empty. No CLI or packages from the host project may be required.
        proc = subprocess.run([sys.executable, "-S", "-O", prog, *flags], cwd=self.work,
                              env=dict(os.environ, PATH="", PYTHONPATH=""), capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, code, (proc.stdout, proc.stderr))
        self.assertEqual(proc.stderr, b"")
        return proc.stdout.decode("utf8")

    def test_isolated_no_side_effects(self):
        def inventory():
            return {p: p.read_bytes() for p in self.work.rglob("*") if p.is_file()}
        files = inventory()
        self.assertIn("PASS 3/3", self.run_sample())
        result = json.loads(self.run_sample("--json"))
        self.assertEqual(result["package"]["files"], len(selftest.resources()))
        self.assertEqual(result["scope"], "offline_samples_only")
        self.assertEqual(result["handoff"]["type"], "shared_deviation")
        self.assertEqual(files, inventory())

    def test_samples_match_public_fixtures(self):
        for name in selftest.SAMPLES:
            category = "led" if name.endswith(".csv") else "native"
            self.assertEqual((selftest.DATA / name).read_bytes(),
                             (ROOT/"examples"/category/name).read_bytes(), name)

    def test_bundled_uart_report_without_repository(self):
        data = self.folder / "assets/selftest"
        output = self.work / "uart.html"
        proc = subprocess.run([sys.executable, "-S", "-B", self.folder / "scripts/check.py", "handoff",
                               *(data / name for name in selftest.UART), "--physical", "--require-pair",
                               "--html", output], cwd=self.work, env=dict(os.environ, PATH="", PYTHONPATH=""),
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 1, (proc.stdout, proc.stderr))
        self.assertEqual(json.loads(proc.stdout)["swap_candidates_count"], 1)
        self.assertIn("J2.2　MCU_TX → MCU_RX", output.read_text(encoding="utf8"))

    def test_missing_module_reported_before_import(self):
        (self.folder/"scripts/dc_path.py").unlink()
        result = json.loads(self.run_sample("--json", code=1))
        self.assertEqual(result["stage"], "package")
        self.assertIn("scripts/dc_path.py", result["error"])
        self.assertNotIn(str(self.work), result["error"])

    def test_wrong_entry_and_bad_syntax(self):
        entry = self.folder/"SKILL.md"
        old = entry.read_bytes()
        entry.write_bytes(old.replace(b"name: jlceda-design", b"name: other"))
        self.assertIn("SKILL.md", self.run_sample(code=1))
        entry.write_bytes(old)
        (self.folder/"scripts/preview.py").write_bytes(b"def bad(:")
        self.assertIn("preview.py", self.run_sample(code=1))

    def test_unexpected_results_fail_even_under_optimization(self):
        for file, old, new, stage in [
            ("neighbor.esch2", b'"startY":45', b'"startY":40', "schematic"),
            ("wrong.csv", b"D1,2,GND", b"D1,2,LED_A", "handoff"),
            ("budget.json", b'"max_drop_mv": 50', b'"max_drop_mv": 40', "pcb"),
        ]:
            with self.subTest(stage=stage):
                path = self.folder/"assets/selftest"/file
                data = path.read_bytes()
                path.write_bytes(data.replace(old, new))
                report = json.loads(self.run_sample("--json", code=1))
                self.assertEqual(report["stage"], stage)
                self.assertEqual(report["status"], "failed")
                path.write_bytes(data)
