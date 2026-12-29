"""Offline report checks. No active editor or browser is required."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LED = ROOT / "examples" / "led"
SCRIPTS = ROOT / "jlceda-design" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import handoff_html


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.page = Path(tmp.name) / "report.html"

    def run_check(self, status, *args):
        proc = subprocess.run([sys.executable, "-B", SCRIPTS / "check.py", "handoff", *args],
                              cwd=ROOT, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, status, proc.stdout)
        return json.loads(proc.stdout)

    def test_one_sample_does_not_truncate_page(self):
        detail = self.page.with_suffix(".json")
        value = self.run_check(1, LED / "expected-pads.csv", LED / "wrong.csv", LED / "pads-mixed.json",
                               "--physical", "--limit", "1", "--html", self.page, "--report", detail)
        self.assertEqual(len(value["differences_sample"]), 1)
        text = self.page.read_text(encoding="utf-8")
        self.assertEqual(text.count("<article "), 3)
        self.assertEqual(len(json.loads(detail.read_bytes())["differences"]), 3)
        self.assertNotIn(str(LED), text)
        for item in ["图板共同偏差", "焊盘数不符", "同号异网", "R1-pad-3", "2 → 1", "1 → 2"]:
            self.assertIn(item, text)
        script, = re.findall(r"<script>(.*?)</script>", text, re.DOTALL)
        digest = b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-"+digest+"'", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("innerHTML", text)

    def test_literal_data_and_missing_versus_blank(self):
        unsafe = '</script><img src=x onerror=alert(1)>'
        report = dict(inputs=["x.csv", "sch.enet", unsafe+".csv"], union_pins=1, matching_pins=0,
                      blank_pins=[("J1", unsafe)], differences=[
                          dict(type="all_different", ref=unsafe, pin="01", expected=unsafe,
                               schematic=None, pcb="")])
        text = handoff_html.render(report)
        self.assertNotIn("<img", text)
        self.assertEqual(text.count("</script>"), 1)
        self.assertIn("&lt;img", text)
        self.assertIn("<em>空网</em>", text)
        self.assertIn("<em>缺行</em>", text)
        self.assertNotIn("焊盘记录", text)

    def test_clean_logical_case_and_immutable_output(self):
        inputs = [LED / "expected.csv", LED / "readback.enet", LED / "pcb.csv"]
        self.run_check(0, *inputs, "--html", self.page)
        before = self.page.read_bytes()
        self.assertIn("所列引脚未见差异", before.decode())
        self.run_check(2, *inputs, "--html", self.page)
        self.assertEqual(before, self.page.read_bytes())
        other = self.page.with_name("other.html")
        self.run_check(2, *inputs, "--html", other, "--report", other)
        self.assertFalse(other.exists())
        self.run_check(2, *inputs, "--html", other.with_suffix(".js"))
        self.assertFalse(other.with_suffix(".js").exists())

    def test_offline_cases_do_not_require_cli(self):
        import os
        proc = subprocess.run([sys.executable, "-B", ROOT / "verify.py", "--offline"],
                              env={**os.environ, "PATH": ""}, capture_output=True, timeout=90)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"A17.report PASS", proc.stdout)
        self.assertIn(b"SKIP native CLI", proc.stdout)
        self.assertNotIn(b"A1.bad", proc.stdout)
        for flag in ["--cli", "--extended"]:
            proc = subprocess.run([sys.executable, "-B", ROOT / "verify.py", "--offline", flag],
                                  capture_output=True, timeout=15)
            self.assertEqual(proc.returncode, 2)
