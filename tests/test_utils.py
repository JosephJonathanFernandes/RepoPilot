from __future__ import annotations

import logging
import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.models import EntryPoint, RunInstruction
from repopilot.utils import (
    confidence_sort_key,
    ensure_posix,
    load_toml,
    relative_path,
    setup_logging,
    sort_by_confidence,
    top_by_confidence,
)


class TestUtils(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def test_load_toml_valid(self) -> None:
        toml_path = self.root / "sample.toml"
        toml_path.write_text('[project]\nname = "demo"\nversion = "1.0.0"\n', encoding="utf-8")
        data = load_toml(toml_path)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data["project"]["name"], "demo")

    def test_load_toml_invalid_and_missing(self) -> None:
        bad_path = self.root / "bad.toml"
        bad_path.write_text("this is not = [valid toml", encoding="utf-8")
        self.assertIsNone(load_toml(bad_path))
        self.assertIsNone(load_toml(self.root / "missing.toml"))

    def test_confidence_sorting(self) -> None:
        items = [
            EntryPoint(path="b.py", type="python_script", confidence="MEDIUM", reason=""),
            EntryPoint(path="a.py", type="python_module", confidence="HIGH", reason=""),
            EntryPoint(path="c.py", type="python_script", confidence="LOW", reason=""),
            EntryPoint(path="a2.py", type="python_script", confidence="HIGH", reason=""),
        ]
        ordered = sort_by_confidence(items)
        self.assertEqual([item.path for item in ordered], ["a.py", "a2.py", "b.py", "c.py"])
        self.assertEqual(top_by_confidence(items, 2), ordered[:2])
        self.assertEqual(confidence_sort_key(ordered[0]), (-3, "a.py"))

    def test_confidence_sorting_falls_back_to_name_and_str(self) -> None:
        instructions = [
            RunInstruction(command="npm start", purpose="", confidence="HIGH", source=""),
            RunInstruction(command="npm test", purpose="", confidence="HIGH", source=""),
        ]
        ordered = sort_by_confidence(instructions)
        self.assertEqual([item.command for item in ordered], ["npm start", "npm test"])
        self.assertEqual(confidence_sort_key(instructions[0]), (-3, "npm start"))

    def test_path_helpers(self) -> None:
        nested = self.root / "src" / "pkg" / "main.py"
        nested.parent.mkdir(parents=True)
        nested.touch()
        self.assertEqual(relative_path(nested, self.root), "src/pkg/main.py")
        outside = self.root.parent / "elsewhere.py"
        self.assertEqual(relative_path(outside, self.root), str(outside))
        self.assertEqual(ensure_posix(r"src\pkg\main.py"), "src/pkg/main.py")

    def test_setup_logging_levels(self) -> None:
        setup_logging(verbose=False)
        self.assertEqual(logging.getLogger().level, logging.INFO)
        setup_logging(verbose=True)
        self.assertEqual(logging.getLogger().level, logging.DEBUG)


if __name__ == "__main__":
    unittest.main()
