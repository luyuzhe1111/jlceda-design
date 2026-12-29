"""Read-only width comparison uses the same explicit project limits as widen."""
from decimal import Decimal
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "native"
sys.path.insert(0, str(ROOT / "jlceda-design" / "scripts"))
import native


class WidthTests(unittest.TestCase):
    def setUp(self):
        self.data = (DATA / "widths.epcb2").read_bytes()
        self.req = native.decoder.decode((DATA / "change.json").read_text(encoding="utf8"))
        self.spec = native.decoder.decode((DATA / "budget.json").read_text(encoding="utf8"))
        self.args = SimpleNamespace(alternatives_mil=["14", "11", "12.5"], min_clearance_mil="6",
                                    min_via_clearance_mil="7")

    def options(self):
        return native.width_options(self.data, self.req, self.args, self.spec)

    def test_sorted_discrete_only(self):
        report = self.options()
        self.assertEqual(report["passing_mil"], ["12.5", "14"])
        self.assertEqual(report["status"], "alternatives_only")
        self.assertEqual([r["width_mil"] for r in report["options"]], ["11", "12.5", "14", "16"])
        self.assertEqual(self.req["to_mil"], 16)
        self.assertEqual(self.args.alternatives_mil, ["14", "11", "12.5"])

    def test_unrounded_boundary_and_multiple_failures(self):
        self.args.alternatives_mil = ["14", "14.00000001"]
        a, b = self.options()["options"][:2]
        self.assertEqual(a["failed"], [])
        self.assertEqual(b["nearest"]["via_clearance"]["after_mil"], 7)
        self.assertEqual(b["failed"], ["via_clearance"])
        self.spec["max_drop_mv"] = Decimal("40")
        self.args.min_clearance_mil = "90"
        report = self.options()
        self.assertEqual(report["status"], "none_pass")
        self.assertEqual(report["passing_mil"], [])
        self.assertEqual(report["options"][-1]["failed"], ["dc_budget", "clearance", "via_clearance"])

    def test_bad_options_and_missing_checks(self):
        for options in ([], ["true"], ["13", "13.0"], ["16"], ["10"], ["17"], ["NaN"],
                        ["1e10000"], [str(11 + i/10) for i in range(16)]):
            self.args.alternatives_mil = options
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.options()
        self.args.alternatives_mil = ["13"]
        self.args.min_clearance_mil = self.args.min_via_clearance_mil = None
        with self.assertRaisesRegex(ValueError, "至少指定"):
            self.options()

    def test_missing_or_unresolved_neighbor(self):
        src = self.data
        self.data = (DATA / "series-wide.epcb2").read_bytes()
        with self.assertRaisesRegex(ValueError, "via_clearance"):
            self.options()
        self.data = src.replace(b'"NORMAL"', b'"BLIND"')
        with self.assertRaisesRegex(ValueError, "via_clearance"):
            self.options()
        self.data = src
        self.args.min_smd_clearance_mil = "6"
        with self.assertRaisesRegex(ValueError, "smd_clearance"):
            self.options()

    def test_locked_target_and_wrong_document(self):
        with patch.dict(self.spec, document="wrong"), self.assertRaises(ValueError):
            self.options()
        self.data = self.data.replace(b'"locked":false', b'"locked":true')
        with self.assertRaises(ValueError):
            self.options()

    @patch.object(native, "check", return_value=dict(ok=True, warnings=0))
    def test_read_only_exit_codes(self, check):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.args
            args.mode = "width-options"
            args.source, args.dc_budget, args.request = [Path(tmp) / f for f in
                                                        ("widths.epcb2", "budget.json", "change.json")]
            for path in (args.source, args.request, args.dc_budget):
                path.write_bytes((DATA/path.name).read_bytes())
            saved = {p: p.read_bytes() for p in Path(tmp).iterdir()}
            for limit, status, code in [("7", "alternatives_only", 1), ("9", "none_pass", 1),
                                        ("6", "target_passes", 0)]:
                args.min_via_clearance_mil = limit
                report, actual = native.run(args, "cli")
                self.assertEqual(actual, code)
                self.assertEqual(report["comparison"]["status"], status)
                self.assertNotIn("candidate", report)
                self.assertEqual({p: p.read_bytes() for p in Path(tmp).iterdir()}, saved)

            def change_budget(*args_):
                args.dc_budget.write_bytes(b"{}")
                return {"status": "target_passes"}

            with patch.object(native, "width_options", side_effect=change_budget), self.assertRaises(ValueError):
                native.run(args, "cli")
