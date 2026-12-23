"""CLI envelope and argument tests. No EDA process or user session required."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "jlceda-design" / "scripts" / "eda.py"
SPEC = importlib.util.spec_from_file_location("eda", SCRIPT)
eda = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(eda)


def response(value, ok=True, status=0):
    raw = json.dumps(dict(ok=ok, value=value), ensure_ascii=False).encode()
    return subprocess.CompletedProcess([], status, b"\r\n" + raw, b"")


class EdaTests(unittest.TestCase):
    def stack_case(self, count=8, expected=8, report=None, mutate=None):
        args = SimpleNamespace(kind="stack", session="s", project="p", document="d",
                               expect=expected, report=report)
        rows = []
        for n in range(count):
            rows.append(dict(kind="copper", layerName=f"L{n+1}", thickness=35))
            if n < count - 1:
                rows.extend([dict(kind="dielectric", thickness=55),
                             dict(kind="dielectric", thickness=45)])
        for i, row in enumerate(rows):
            row["zIndex"] = i
        physical = dict(unit="um", totalThickness=35 * count + (count - 1) * 100, layers=rows)
        if mutate:
            mutate(physical)
        with patch.object(eda.subprocess, "run", side_effect=[
                response(dict(values=[dict(name="PCB", value=3)])),
                response(dict(kind="stack", project="p", document="d", stackup=physical))]) as run:
            result = eda.stack("tool", args)
            command = run.call_args.args[0]
            self.assertEqual(json.loads(command[command.index("--args") + 1])["docType"], 3)
            return result

    def test_stackup_aggregates_dielectrics_in_native_units(self):
        for n in (6, 8, 10):
            data, status = self.stack_case(n, n)
            self.assertEqual(status, 0)
            self.assertEqual(data["unit"], "um")
            self.assertEqual(data["copperCount"], n)
            self.assertEqual(data["dielectricBetweenCopper"], [100] * (n - 1))
            self.assertEqual(data["copperNameThickness"][-1], [f"L{n}", 35])
        self.assertNotIn("countMatch", self.stack_case(expected=None)[0])
        self.assertEqual(self.stack_case(expected=10)[1], 1)

    def test_stackup_rejects_incomplete_and_invalid_values(self):
        for mutate in (lambda s: s.update(unit=""), lambda s: s.update(layers=[]),
                       lambda s: s.update(totalThickness=True),
                       lambda s: s["layers"][1].update(zIndex=0),
                       lambda s: s["layers"][1].update(thickness=-1),
                       lambda s: s["layers"][1].update(kind="other"),
                       lambda s: s["layers"][2].update(kind="unknown"),
                       lambda s: s["layers"].__delitem__(slice(1, 3))):
            with self.assertRaises(ValueError):
                self.stack_case(mutate=mutate)

    def test_stackup_protects_existing_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stack.json"
            self.assertEqual(self.stack_case(report=path, expected=6)[1], 1)
            raw = path.read_bytes()
            self.assertEqual(len(json.loads(raw)["stackup"]["layers"]), 22)
            with self.assertRaises(FileExistsError):
                self.stack_case(report=path)
            self.assertEqual(raw, path.read_bytes())

    def test_reject_unusable_responses(self):
        for bad in (response({}, ok=False), response(None), response({}, status=1),
                    subprocess.CompletedProcess([], 0, b"", b"")):
            with patch.object(eda.subprocess, "run", return_value=bad):
                with self.assertRaises(ValueError):
                    eda.query("tool", "doctor")

    def test_lookup(self):
        doc = dict(title="测试", remarks="detail", example="large",
                   params=[dict(name="net", type="string", required=False)],
                   returns=dict(type="boolean"))
        with patch.object(eda.subprocess, "run", return_value=response(doc)) as run:
            compact = eda.compact(eda.api("tool", "Example.query"))
            self.assertEqual(run.call_args.args[0], ["tool", "doc", "api",
                                                    "--class-name", "Example",
                                                    "--method-name", "query"])
            self.assertEqual(compact["params"], ["net?:string"])
            self.assertTrue(compact["hasRemarks"])
            self.assertNotIn("example", compact)
            self.assertNotIn("remarks", compact)
            with self.assertRaises(ValueError):
                eda.api("tool", "Example.x.y")
            self.assertEqual(run.call_count, 1)

    def test_probe_checks_identity_and_result(self):
        doc = response(dict(values=[dict(name="PCB", value=3)]))
        args = SimpleNamespace(kind="pcb", session="s", project="p", document="d")
        data = dict(kind="pcb", project="p", document="d", strictDrc=True, ratlines=0)
        for change, expected in [({}, 0), ({"strictDrc": False}, 1), ({"ratlines": 2}, 1),
                                 ({"strictDrc": 1}, None), ({"document": "other"}, None),
                                 ({"ratlines": None}, None), ({"ratlines": -1}, None)]:
            with self.subTest(change=change), patch.object(
                    eda.subprocess, "run", side_effect=[doc, response({**data, **change})]) as run:
                if expected is None:
                    with self.assertRaises(ValueError):
                        eda.probe("tool", args)
                else:
                    self.assertEqual(eda.probe("tool", args)[1], expected)
                command = run.call_args.args[0]
                self.assertEqual(command[1:4], ["invoke", "--session", "s"])
                self.assertEqual(json.loads(command[command.index("--args") + 1])["docType"], 3)
                self.assertTrue(Path(command[command.index("--code-file") + 1]).is_file())


if __name__ == "__main__":
    unittest.main()
