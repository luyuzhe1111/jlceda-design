"""Exercise reciprocal labels without inferring pin roles from signal names."""
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "jlceda-design"
sys.path.insert(0, str(SKILL / "scripts"))
import check
import handoff_html


class SwapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = [Path(tmp.name) / (n + ".csv") for n in ("expected", "sch", "pcb")]

    def compare(self, a, b, c, nc=None):
        for path, nets in zip(self.paths, [a, b, c]):
            text = "ref,pin,net\n" + "".join(f"J1,{i:02},{n}\n" for i, n in enumerate(nets, 1)
                                             if n is not None)
            path.write_text(text, encoding="utf8")
        return check.compare_handoff(self.paths, declarations=nc)

    def test_each_side_and_literal_names(self):
        a, b = ("tx", "TX"), ("TX", "tx")
        for sch, pcb, kind in [(a, b, "pcb_only"), (b, a, "schematic_only"), (b, b, "shared_deviation")]:
            report = self.compare(a, sch, pcb)
            self.assertEqual(report[kind], 2)
            self.assertEqual(report["swap_candidates"], [
                dict(ref="J1", pins=["01", "02"], expected=list(a), observed=list(b), type=kind)])
            self.assertEqual(check.brief(report, 0)["swap_candidates_count"], 1)
            self.assertEqual(len(report["differences"]), 2)

    def test_all_five_pin_permutations(self):
        a = "ABCDE"
        for b in itertools.permutations(a):
            report = self.compare(a, a, b)
            pairs = report["swap_candidates"]
            cycles = report["cycle_candidates"]
            used = []
            for group in pairs + cycles:
                names = group["expected"]
                self.assertEqual(group["observed"], names[1:] + names[:1])
                self.assertEqual(group["observed"], [b[int(pin)-1] for pin in group["pins"]])
                self.assertEqual(names, [a[int(pin)-1] for pin in group["pins"]])
                self.assertEqual(group["pins"][0], min(group["pins"]))
                used.extend(names)
            self.assertTrue(all(len(g["pins"]) >= 3 for g in cycles))
            self.assertEqual(sorted(used), sorted(x for x, y in zip(a, b) if x != y))
            oracle = {(a[i], a[j]) for i, j in itertools.combinations(range(5), 2)
                      if b[i] == a[j] and b[j] == a[i]}
            self.assertEqual(sorted(tuple(p["expected"]) for p in pairs), sorted(oracle))

    def test_no_guess_on_ambiguous_incomplete_or_mixed_sides(self):
        for args in [("ABC", "BAC", "BAA"), ("ABA", "BAC", "BAC"), ("ABC", "BAA", "BAC"),
                     ("AB", "BB", "AA"), ("AB", "BA", "BC"), ("AB", "BA", [None, "A"]),
                     (["A", ""], ["", "A"], ["", "A"]), ("AB", "AB", "AB")]:
            with self.subTest(args=args):
                self.assertEqual(self.compare(*args)["swap_candidates"], [])
        report = self.compare("AB", "BA", "BA", {("J1", "02"): {}})
        self.assertEqual(report["swap_candidates"], [])
        self.assertEqual(report["nc_issues"], 1)

    def test_no_pair_across_devices(self):
        for path, (a, b) in zip(self.paths, ["AB", "BA", "BA"]):
            path.write_text(f"ref,pin,net\nD1,1,{a}\nD2,1,{b}\n", encoding="utf8")
        self.assertFalse(check.compare_handoff(self.paths)["swap_candidates"])

    def test_pad_count_or_net_conflict_blocks_pair(self):
        data = SKILL / "assets" / "selftest"
        paths = [data / "uart-expected.csv", data / "uart-sch.json", self.paths[-1].with_suffix(".json")]
        board = json.loads((data / "uart-pads.json").read_bytes())
        board["padCount"] += 1
        for net in ["MCU_RX", "GND"]:
            board["components"][0]["pads"] = board["components"][0]["pads"][:3] + [
                dict(id="extra", pin="2", net=net)]
            paths[-1].write_text(json.dumps(board), encoding="utf8")
            report = check.compare_handoff(paths, True, True)
            self.assertEqual(report["swap_candidates"], [])
            self.assertEqual(report["pad_count_mismatches"], 1)
            self.assertEqual(report["pad_net_conflicts"], int(net == "GND"))

    def test_html_escapes_pair_data(self):
        a = ["<img>", "A&B"]
        report = self.compare(a, a, a[::-1])
        page = handoff_html.render(dict(report, inputs=self.paths))
        self.assertIn("疑似两脚互换 · 1 组", page)
        self.assertIn("J1.01　&lt;img&gt; → A&amp;B", page)
        self.assertNotIn("<img>", page)

    def test_cycle_direction_and_deviation_side(self):
        a, b = "ABCDEF", "DACBEF"
        for sch, pcb, kind in [(a, b, "pcb_only"), (b, a, "schematic_only"), (b, b, "shared_deviation")]:
            report = self.compare(a, sch, pcb)
            self.assertEqual(report["cycle_candidates"], [
                dict(ref="J1", type=kind, pins=["01", "04", "02"],
                     expected=list("ADB"), observed=list("DBA"))])
            self.assertEqual(report[kind], len(report["differences"]))
            self.assertEqual(check.brief(report, 0)["cycle_candidates_count"], 1)
            self.assertNotIn("cycle_candidates_sample", check.brief(report, 0))

    def test_multiple_cycles_and_independent_open_chain(self):
        report = self.compare("ABCDEFGHI", "ABCDEFGHI", "BCAFDEIHZ")
        self.assertEqual([g["pins"] for g in report["cycle_candidates"]],
                         [["01", "02", "03"], ["04", "06", "05"]])
        self.assertEqual(len(report["differences"]), 8)

    def test_exclude_partial_duplicates_and_mixed_cycles(self):
        for args in [("ABC", "BCA", "BCC"), ("ABCA", "BCAD", "BCAD"), ("ABC", "ABC", "BCD"),
                     ("ABC", "BCA", ["B", "C", None]), ("ABC", "BCA", "CAB"),
                     ("ABC", "BCA", "BCA", {("J1", "01"): {}}), ("ABC", "BC", "BC"),
                     (["A", "B", ""], ["B", "", "A"], ["B", "", "A"])]:
            with self.subTest(args=args):
                self.assertFalse(self.compare(*args)["cycle_candidates"])

    def test_physical_conflicts_suppress_cycle(self):
        data = SKILL / "assets" / "selftest"
        paths = [data / "spi-expected.csv", data / "spi-sch.json", self.paths[-1].with_suffix(".json")]
        for extra in ["MOSI", "GND"]:
            board = json.loads((data / "spi-pads.json").read_bytes())
            board["components"][0]["pads"].append(dict(id="extra", pin="2", net=extra))
            board["padCount"] += 1
            paths[-1].write_text(json.dumps(board), encoding="utf8")
            report = check.compare_handoff(paths, True, True)
            self.assertFalse(report["cycle_candidates"])
            self.assertEqual(report["pad_count_mismatches"], 1)

    def test_summary_truncation_long_cycle(self):
        a = [f"N{x}" for x in range(1100)]
        report = self.compare(a, a, a[1:]+a[:1])
        sample = check.brief(report, 1)["cycle_candidates_sample"][0]
        self.assertEqual(sample["pin_count"], len(a))
        self.assertEqual(len(sample["pins"]), 8)
        self.assertEqual(sample["expected"], a[:8])
        self.assertEqual(len(report["cycle_candidates"][0]["pins"]), len(a))

    def test_html_escape_and_separate_groups(self):
        a = ["A&B", "<img>", "C", "D", "E"]
        report = self.compare(a, a, [a[1], a[2], a[0], a[4], a[3]])
        page = handoff_html.render(dict(report, inputs=self.paths))
        self.assertIn("疑似多脚轮换 · 1 组", page)
        self.assertIn("疑似两脚互换 · 1 组", page)
        self.assertIn("J1.01　A&amp;B → &lt;img&gt;", page)
        self.assertNotIn("<img>", page)
