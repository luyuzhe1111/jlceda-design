"""Exercise public resource allocation fixtures and rejection cases."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "jlceda-design" / "scripts" / "mux.py"
DATA = ROOT / "examples" / "rockchip"


class Mux(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def check(self, status, inventory, roles, *options):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), str(DATA / inventory),
                                 str(DATA / roles), *options], cwd=self.folder, capture_output=True,
                                timeout=10, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def roles(self, body):
        path = self.folder / "roles.csv"
        path.write_text("profile,resource,mode,consumer\n" + body, encoding="utf-8")
        return path

    def test_variants(self):
        overlap = self.check(1, "rk3566.csv", "three-ports.csv")
        self.assertEqual(overlap["sample"][0]["resource"], "MULTI2")
        self.assertEqual(overlap["sample"][0]["code"], "RESOURCE_BUSY")
        conflict = self.check(1, "rk3588.csv", "conflict.csv")
        self.assertEqual(conflict["conflict_count"], 1)
        self.assertEqual(conflict["sample"][0]["code"], "RESOURCE_BUSY")
        self.assertEqual(conflict["sample"][0]["resource"], "PIPE2")
        self.assertEqual(self.check(0, "rk3588.csv", "candidate.csv")["conflict_count"], 0)
        result = self.check(1, "rk3588s.csv", "candidate.csv")
        self.assertEqual(result["sample"][0]["code"], "UNKNOWN_RESOURCE")
        self.assertEqual(result["sample"][0]["resource"], "PIPE1")

    def test_mutually_exclusive_profiles(self):
        roles = self.roles("run,PIPE2,SATA,A\nalt,PIPE2,USB3_HOST,B\n")
        result = self.check(0, "rk3588.csv", roles)
        self.assertEqual(result["profiles"], 2)

    def test_mode_and_report_protection(self):
        roles = self.roles("run,PIPE0,USB3_HOST,J1\n")
        data = self.check(1, "rk3588.csv", roles, "--report", "review.json", "--limit", "0")
        self.assertEqual(data["sample"], [])
        path = self.folder / "review.json"
        original = path.read_bytes()
        self.assertEqual(json.loads(original)["conflicts"][0]["code"], "UNLISTED_MODE")
        self.check(2, "rk3588.csv", roles, "--report", "review.json")
        self.assertEqual(original, path.read_bytes())

    def test_invalid_inputs(self):
        for body in ["", "run,PIPE0,?,A\n", "run,PIPE2,SATA,A\n" * 2, "run,,SATA,A\n"]:
            with self.subTest(body=body):
                self.assertIn("error", self.check(2, "rk3588.csv", self.roles(body)))
        self.check(2, "rk3588.csv", "rk3588.csv")

    def test_hidden_profile_conflict(self):
        for profile in ["N/A", "UNASSIGNED", "run\u200b", "RUN"]:
            with self.subTest(profile=profile):
                roles = self.roles(f"run,PIPE2,SATA,A\n{profile},PIPE2,USB3_HOST,B\n")
                self.assertIn("error", self.check(2, "rk3588.csv", roles))


if __name__ == "__main__":
    unittest.main()
