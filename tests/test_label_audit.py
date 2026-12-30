"""Net spelling hints must not change logical grouping or pad counts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import check


def audit(*names):
    members = {name: [("X1", str(i))] for i, name in enumerate(names)}
    return check.label_audit(members, lambda key: dict(ref=key[0], pin=key[1]))


class LabelTests(unittest.TestCase):
    def test_audit_keeps_each_electrical_group(self):
        src = SKILL / "assets/selftest/label-sch.json"
        plain = check.endpoint_review(src, False)
        result = check.endpoint_review(src, False, audit_labels=True)
        self.assertEqual(result["named_nets"], 4)
        self.assertEqual(len(result.pop("label_flags")), 2)
        self.assertEqual(len(result.pop("label_groups")), 2)
        self.assertTrue(result.pop("review_needed"))
        self.assertFalse(plain.pop("review_needed"))
        self.assertEqual(plain, result)

    def test_explicit_transforms_only(self):
        safe = audit("GND", "gnd", "AGND", "DGND", "电源", "时钟", "IO_01",
                     "IO_1", "IO-1", "I/O", "IO", "D+", "D-", "CAN_H", "CAN H")
        self.assertEqual(safe, dict(label_flags=[], label_groups=[]))
        for alt, base, kind in [("A\u200bB", "AB", "control_or_format"),
                                ("A\u00a0B", "A B", "special_space"),
                                ("Ａ_B", "a_b", "fullwidth"), ("D−", "D-", "dash"),
                                ("D\u2011", "D-", "dash"), ("A\u3000B", "A B", "special_space")]:
            with self.subTest(alt=alt):
                report = audit(alt, base)
                self.assertEqual(len(report["label_groups"]), 1)
                self.assertEqual(report["label_flags"][0]["changes"][0]["kind"], kind)

    def test_lone_flag_and_blank_key(self):
        result = audit("供电\ufeff", "$N\u2060", "\u200b", "\u200c", "V+")
        self.assertEqual(len(result["label_flags"]), 4)
        self.assertFalse(result["label_groups"])
        self.assertEqual(result["label_flags"][-1]["changes"][0]["position"], 3)

    def test_escaped_diagnostics_do_not_conflate_literal_text(self):
        values = audit("A\u202eB", "AB", "A\\u202eB")
        names = values["label_groups"][0]["spellings"]
        self.assertEqual(len(names), 2)
        self.assertEqual(values["label_flags"][0]["escaped"], ascii("A\u202eB"))
        self.assertNotIn("\u202e", str(values))

    def test_pad_counts_and_other_modes(self):
        result = check.endpoint_review(SKILL / "assets/selftest/label-pads.json", True,
                                       audit_labels=True, device_peers=True, two_pin=True)
        self.assertEqual((result["logical_pins"], result["physical_pads"]), (8, 9))
        self.assertEqual(result["single_device_nets"], [])
        self.assertEqual(result["same_net_pairs"], [])
        self.assertEqual(len(result["label_groups"]), 2)

    def test_detail_limits(self):
        values = audit("A", *("A" + "\u200b"*i for i in range(1, 14)))
        brief = check.brief(values, 1)
        self.assertEqual(brief["label_flags_count"], 13)
        group = brief["label_groups_sample"][0]
        self.assertEqual(group["spellings_count"], 14)
        self.assertEqual(len(group["spellings"]), 8)
        self.assertEqual(len(values["label_groups"][0]["spellings"]), 14)
        self.assertNotIn("label_flags_sample", check.brief(values, 0))

    def test_complete_report_safe_and_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            out = Path(tmp) / "detail.json"
            pins = {str(i): {"net": "P\u202eW\u200bR"} for i in range(2)}
            data = dict(components={"U": dict(props={"Designator": "U1"}, pinInfoMap=pins)})
            path.write_bytes(json.dumps(data).encode())
            cmd = [sys.executable, "-B", "-S", str(SKILL / "scripts/check.py"), "endpoints",
                   str(path), "--label-audit", "--limit", "0", "--report", str(out)]
            p = subprocess.run(cmd, capture_output=True, timeout=15)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(json.loads(p.stdout)["label_flags_count"], 1)
            before = out.read_bytes()
            self.assertTrue(before.isascii())
            self.assertEqual(len(json.loads(before)["label_flags"][0]["changes"]), 2)
            self.assertEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 2)
            self.assertEqual(out.read_bytes(), before)
