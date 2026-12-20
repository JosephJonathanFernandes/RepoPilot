from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.scanner import count_lines, scan_repository


class TestScannerEdges(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def test_gitignore_is_respected_and_can_be_disabled(self) -> None:
        (self.root / ".gitignore").write_text(
            "ignored_dir/\n*.log\n/root_only.txt\n# comment\n!keep.log\n",
            encoding="utf-8",
        )
        (self.root / "ignored_dir").mkdir()
        (self.root / "ignored_dir" / "secret.py").touch()
        (self.root / "debug.log").touch()
        (self.root / "root_only.txt").touch()
        (self.root / "src").mkdir()
        (self.root / "src" / "app.py").touch()
        (self.root / "src" / "root_only.txt").touch()

        inv = scan_repository(str(self.root))
        paths = {f.path for f in inv.files}
        self.assertIn("src/app.py", paths)
        self.assertNotIn("ignored_dir/secret.py", paths)
        self.assertNotIn("debug.log", paths)
        self.assertNotIn("root_only.txt", paths)
        self.assertIn("src/root_only.txt", paths)

        unfiltered = scan_repository(str(self.root), respect_gitignore=False)
        unfiltered_paths = {f.path for f in unfiltered.files}
        self.assertIn("ignored_dir/secret.py", unfiltered_paths)
        self.assertIn("debug.log", unfiltered_paths)
        self.assertIn("root_only.txt", unfiltered_paths)

    def test_extra_ignored_dirs_and_test_patterns(self) -> None:
        for ignored in (".next", ".ruff_cache", "coverage", ".cache", ".idea"):
            (self.root / ignored).mkdir()
            (self.root / ignored / "junk.js").touch()

        (self.root / "src").mkdir()
        (self.root / "src" / "app.ts").write_text("export default 1;\n", encoding="utf-8")
        (self.root / "src" / "app.spec.ts").touch()
        (self.root / "src" / "helpers_test.py").touch()
        (self.root / "src" / "server_test.go").touch()
        (self.root / "src" / "module.mjs").touch()

        inv = scan_repository(str(self.root))
        paths = {f.path for f in inv.files}
        self.assertEqual(
            paths,
            {
                "src/app.ts",
                "src/app.spec.ts",
                "src/helpers_test.py",
                "src/server_test.go",
                "src/module.mjs",
            },
        )
        self.assertIn("src/app.spec.ts", inv.test_files)
        self.assertIn("src/helpers_test.py", inv.test_files)
        self.assertIn("src/server_test.go", inv.test_files)
        self.assertIn("src/module.mjs", inv.source_files)
        self.assertIn(".mjs", inv.file_statistics)

    def test_count_lines_edge_cases(self) -> None:
        empty = self.root / "empty.txt"
        empty.write_text("", encoding="utf-8")
        self.assertEqual(count_lines(empty), 0)

        single = self.root / "single.txt"
        single.write_text("one line", encoding="utf-8")
        self.assertEqual(count_lines(single), 1)

        trailing = self.root / "trailing.txt"
        trailing.write_text("a\nb\nc\n", encoding="utf-8")
        self.assertEqual(count_lines(trailing), 3)

        binary = self.root / "binary.dat"
        binary.write_bytes(b"abc\x00def\n")
        self.assertIsNone(count_lines(binary))
        self.assertIsNone(count_lines(self.root / "missing.txt"))

    def test_custom_ignore_sets(self) -> None:
        (self.root / "custom").mkdir()
        (self.root / "custom" / "a.py").touch()
        (self.root / "keep.py").touch()
        inv = scan_repository(
            str(self.root),
            ignored_dirs={"custom"},
            ignored_files={"keep.py"},
        )
        self.assertEqual(inv.files, [])
        self.assertNotIn("custom", inv.directories)


if __name__ == "__main__":
    unittest.main()
