"""Selected interface checks compare exact membership independently of spelling."""
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import check


class LinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.spec = Path(tmp.name) / "groups.csv"
        self.actual = Path(tmp.name) / "pins.csv"
        self.spec.write_text("ref,pin,group\nJ,01,p\nU,1,p\nJ,02,n\nU,2,n\n", encoding="utf8")

    def review(self, rows, physical=False):
        self.actual.write_text("ref,pin,net\n" + rows, encoding="utf8")
        return check.check_links(self.spec, self.actual, physical)

    def test_exact_membership_ignores_spelling_and_independent_nets(self):
        result = self.review("J,01,sig\nU,1,sig\nJ,02,SIG\nU,2,SIG\nR,1,n\nR,2,\n")
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["outside_pins"], 2)
        self.assertEqual(result["matched_groups"], [
            dict(group="n", net="SIG", pins=2), dict(group="p", net="sig", pins=2)])

    def test_unlisted_peer_prevents_match_only_on_selected_net(self):
        r = self.review("J,01,A\nU,1,A\nJ,02,B\nU,2,B\nX,1,A\nX,2,C\n")
        self.assertEqual(r["differences"], [dict(type="unlisted", ref="X", pin="1", net="A", group=None)])
        self.assertEqual(r["matched_groups"], [dict(group="n", net="B", pins=2)])
        self.assertEqual((r["outside_pins"], r["unlisted_pins"]), (1, 1))

    def test_no_implicit_connection_for_missing_or_blank(self):
        r = self.review("J,1,A\nU,1,\nJ,02,\nQ,1,B\n")
        self.assertEqual(r["comparable_pins"], 0)
        self.assertEqual(r["matched_groups"], [])
        self.assertEqual((r["missing_pins"], r["blank_pins"], r["outside_pins"]), (2, 2, 2))
        self.assertEqual([p["net"] for p in r["differences"]], [None, "", "", None])
        self.assertEqual((r["lost_pairs"], r["gained_pairs"]), (0, 0))

    def test_split_merge_pair_counts_against_exhaustive_small_oracle(self):
        pins = ["J,01,", "U,1,", "J,02,", "U,2,"]
        for nets in itertools.product("ABC", repeat=4):
            r = self.review("".join(f"{p}{n}\n" for p, n in zip(pins, nets)))
            lost, gained = 0, 0
            for i, j in itertools.combinations(range(4), 2):
                before, after = i//2 == j//2, nets[i] == nets[j]
                lost += before and not after
                gained += after and not before
            self.assertEqual((r["lost_pairs"], r["gained_pairs"]), (lost, gained))
            self.assertEqual(bool(r["differences"]), bool(lost or gained))

    def test_shared_pad_numbers_and_net_conflict(self):
        rows = "J,01,A\nJ,01,A\nU,1,B\nJ,02,B\nU,2,B\n"
        r = self.review(rows, True)
        self.assertEqual(r["differences"][0]["witness"][0]["pads"], 2)
        self.assertEqual((r["lost_pairs"], r["gained_pairs"]), (1, 2))
        self.assertEqual(r["differences"][1]["type"], "merge")
        with self.assertRaises(ValueError):
            self.review(rows + "J,01,C\n", True)

    def test_invalid_group_definitions_are_not_silently_accepted(self):
        for data in ["ref,pin,net\nJ,1,A\nU,2,A\n", "ref,pin,group\nJ,1,A\n",
                     "ref,pin,group\nJ,1,A\nJ,1,B\n", "ref,pin,group\nJ,1,\nJ,2,\n"]:
            self.spec.write_text(data, encoding="utf8")
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.review("J,1,A\nU,2,A\n")

    def test_cli_summary_full_report_and_no_overwrite(self):
        assets = SKILL / "assets/selftest"
        out = self.spec.with_suffix(".json")
        cmd = [sys.executable, "-B", "-S", SKILL / "scripts/check.py", "links", assets / "spi-links.csv",
               assets / "spi-pads.json", "--physical", "--limit", "0", "--report", out]
        first = subprocess.run(cmd, capture_output=True, timeout=15)
        self.assertEqual(first.returncode, 1)
        summary = json.loads(first.stdout)
        self.assertEqual(summary["merged_nets"], 3)
        self.assertNotIn("differences_sample", summary)
        saved = out.read_bytes()
        self.assertEqual(len(json.loads(saved)["differences"]), 6)
        self.assertEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 2)
        self.assertEqual(saved, out.read_bytes())

    def render(self, rows, physical=False):
        import handoff_html
        report = self.review(rows, physical)
        report["inputs"] = [str(self.spec), str(self.actual)]
        return handoff_html.render_links(report)

    def test_links_page_all_members_but_no_outside_pins(self):
        html = self.render("J,01,A\nJ,01,A\nU,1,B\nJ,02,B\nU,2,A\nT,7,A\nQ,9,UNKNOWN\n", True)
        self.assertEqual(html.count('data-type="split merge unlisted"'), 2)
        self.assertEqual(html.count('data-type="unlisted"'), 1)
        self.assertIn("× 2 盘", html)
        self.assertIn("也接到 <code>n</code>", html)
        for label in ("T.7", "J.01", "U.1", "J.02", "U.2"):
            self.assertEqual(html.count(f"<code>{label}</code>"), 1)
        self.assertNotIn("UNKNOWN", html)
        self.assertNotIn(str(self.actual.parent), html)

    def test_links_page_missing_blank_and_spelling(self):
        html = self.render("J,01,clk\nU,1,clk\nJ,02,\n")
        self.assertIn('data-type="ok"', html)
        self.assertIn('data-type="blank missing"', html)
        self.assertIn("<em>缺行</em>", html)
        self.assertIn("<em>空网</em>", html)
        self.assertIn("<code>U.2</code>", html)
        self.assertNotIn("× 1 盘", html)

    def test_escaped_group_pin_and_net_and_pinned_script(self):
        from base64 import b64encode
        from hashlib import sha256
        import re
        self.spec.write_text("ref,pin,group\nX,01,<img>\nU,2,<img>\n", encoding="utf8")
        html = self.render("X,01,A&B\nU,2,</script>\nZ,<svg>,A&B\n")
        self.assertNotIn("<img>", html)
        self.assertIn("&lt;img&gt;", html)
        self.assertIn("Z.&lt;svg&gt;", html)
        self.assertIn("A&amp;B", html)
        self.assertEqual(html.count("</script>"), 1)
        script, = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
        digest = b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-"+digest+"'", html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("https://", html)

    def test_link_html_and_json_outputs_are_exclusive(self):
        data = SKILL / "assets/selftest"
        html = self.spec.with_suffix(".html")
        detail = self.spec.with_suffix(".json")
        cmd = [sys.executable, "-S", "-B", SKILL / "scripts/check.py", "links",
               data / "spi-links.csv", data / "spi-pads.json", "--physical", "--limit", "0",
               "--html", html, "--report"]
        self.assertEqual(subprocess.run(cmd+[html], capture_output=True, timeout=20).returncode, 2)
        self.assertFalse(html.exists())
        proc = subprocess.run(cmd+[detail], capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("link_members", json.loads(proc.stdout))
        self.assertEqual(len(json.loads(detail.read_bytes())["link_members"]), 6)
        before = html.read_bytes()
        self.assertEqual(before.count(b"<article "), 3)
        self.assertEqual(subprocess.run(cmd[:-1], capture_output=True, timeout=20).returncode, 2)
        self.assertEqual(before, html.read_bytes())
