"""Offline checks for links and installed skill resources."""
import re
from pathlib import Path
import unittest
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "jlceda-design"


class DocumentationTests(unittest.TestCase):
    def test_local_links(self):
        for doc in ROOT.rglob("*.md"):
            content = doc.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", content):
                parsed = urlsplit(link)
                if parsed.scheme in ("http", "https") or not parsed.path:
                    continue
                with self.subTest(doc=doc.name, link=link):
                    target = (doc.parent / unquote(parsed.path)).resolve()
                    self.assertTrue(target.is_relative_to(ROOT))
                    self.assertTrue(target.exists())
                    if doc == SKILL / "SKILL.md" or doc.parent == SKILL / "references":
                        self.assertTrue(target.is_relative_to(SKILL))

    def test_independent_skill_tree(self):
        for name in ("SKILL.md", "agents/openai.yaml", "SOURCES.md",
                     "assets/pcb-rules.md", "assets/review.md",
                     "scripts/eda.py", "scripts/probe.js", "scripts/pad_snapshot.py", "scripts/schematic_snapshot.py", "scripts/handoff_html.py", "scripts/check.py",
                     "scripts/route.py", "scripts/preview.py", "scripts/wire_groups.py", "scripts/wire_contacts.py", "scripts/native.py", "scripts/dc_path.py", "scripts/bounds.py", "scripts/calc.py", "scripts/fpga.py", "scripts/mux.py",
                     "scripts/design_fields.py", "scripts/vendor/LICENSE",
                     "scripts/vendor/check_wires.py", "scripts/vendor/check_exports.py"):
            with self.subTest(name=name):
                self.assertTrue((SKILL / name).is_file())

    def test_topic_and_example_index(self):
        home = (ROOT / "README.md").read_text(encoding="utf-8")
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for topic in (SKILL / "references").glob("*.md"):
            self.assertIn(f"](references/{topic.name})", entry)
            self.assertIn(f"](jlceda-design/references/{topic.name})", home)
        for example in (ROOT / "examples").glob("*/README.md"):
            self.assertIn(f"]({example.relative_to(ROOT).as_posix()})", home)

    def test_markdown_table_rows(self):
        for doc in ROOT.rglob("*.md"):
            width = None
            for i, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
                if not line.startswith("|"):
                    width = None
                    continue
                with self.subTest(doc=doc, line=i):
                    self.assertEqual(line.count("`") % 2, 0)
                    count = line.replace("\\|", "").count("|")
                    if width is None:
                        width = count
                    self.assertEqual(count, width)


if __name__ == "__main__":
    unittest.main()
