from __future__ import annotations

import shutil
import tempfile
import unittest
import warnings
from pathlib import Path

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository


class TestArchitectureAdvanced(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _arch(self):
        inventory = scan_repository(str(self.root))
        facts = extract_facts(inventory)
        eps = detect_entrypoints(inventory, facts)
        insts = detect_run_instructions(inventory, facts, eps)
        return detect_architecture(inventory, facts, eps, insts)

    def test_relative_python_import_resolves(self) -> None:
        (self.root / "app" / "services").mkdir(parents=True)
        (self.root / "app" / "main.py").write_text(
            "from .services.user import User\n", encoding="utf-8"
        )
        (self.root / "app" / "services" / "user.py").touch()

        arch = self._arch()
        self.assertTrue(
            any(
                relation.source == "app/main.py" and relation.target == "app/services/user.py"
                for relation in arch.relations
            )
        )

    def test_src_layout_absolute_import_resolves(self) -> None:
        pkg = self.root / "src" / "black"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("from black.cli import main\n", encoding="utf-8")
        (pkg / "cli.py").write_text("def main():\n    pass\n", encoding="utf-8")

        arch = self._arch()
        self.assertTrue(
            any(
                relation.source == "src/black/__init__.py" and relation.target == "src/black/cli.py"
                for relation in arch.relations
            )
        )

    def test_syntax_warnings_are_suppressed_and_broken_files_ignored(self) -> None:
        (self.root / "src").mkdir()
        (self.root / "src" / "bad_escape.py").write_text('pattern = "\\d+"\n', encoding="utf-8")
        (self.root / "src" / "broken.py").write_text("def broken(:\n", encoding="utf-8")

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            arch = self._arch()

        self.assertFalse(any(issubclass(warning.category, SyntaxWarning) for warning in caught))
        self.assertEqual(arch.relations, [])

    def test_spring_boot_is_backend_not_cli(self) -> None:
        (self.root / "pom.xml").write_text(
            """
<project>
  <dependencies>
    <dependency>
      <groupId>org.springframework.boot</groupId>
      <artifactId>spring-boot-starter-web</artifactId>
    </dependency>
  </dependencies>
</project>
""",
            encoding="utf-8",
        )
        java_dir = self.root / "src" / "main" / "java" / "demo"
        java_dir.mkdir(parents=True)
        (java_dir / "App.java").write_text(
            "public class App { public static void main(String[] args) {} }",
            encoding="utf-8",
        )

        arch = self._arch()
        names = {pattern.name for pattern in arch.patterns}
        self.assertIn("BACKEND_API", names)
        self.assertNotIn("CLI_SCRIPT", names)

    def test_gin_go_application_is_backend(self) -> None:
        (self.root / "go.mod").write_text(
            "module example.com/demo\n\nrequire github.com/gin-gonic/gin v1.9.1\n",
            encoding="utf-8",
        )
        (self.root / "main.go").write_text("package main\nfunc main() {}\n", encoding="utf-8")

        arch = self._arch()
        self.assertTrue(any(pattern.name == "BACKEND_API" for pattern in arch.patterns))

    def test_frontend_from_tsx_files_without_components_dir(self) -> None:
        (self.root / "package.json").write_text(
            '{"dependencies": {"react": "18.2.0"}}', encoding="utf-8"
        )
        (self.root / "src").mkdir()
        (self.root / "src" / "App.tsx").touch()

        arch = self._arch()
        self.assertTrue(any(pattern.name == "FRONTEND" for pattern in arch.patterns))

    def test_library_manifest_pattern(self) -> None:
        (self.root / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
        (self.root / "src" / "demo").mkdir(parents=True)
        (self.root / "src" / "demo" / "__init__.py").touch()

        arch = self._arch()
        self.assertTrue(any(pattern.name == "LIBRARY" for pattern in arch.patterns))

    def test_go_library_without_main_is_library(self) -> None:
        (self.root / "go.mod").write_text("module example.com/widget\n", encoding="utf-8")
        (self.root / "widget.go").write_text(
            "package widget\n\ntype Widget struct{}\n", encoding="utf-8"
        )

        arch = self._arch()
        self.assertTrue(any(pattern.name == "LIBRARY" for pattern in arch.patterns))
        self.assertFalse(any(pattern.name == "CLI_SCRIPT" for pattern in arch.patterns))

    def test_cmake_library_without_main_is_library(self) -> None:
        (self.root / "CMakeLists.txt").write_text(
            "project(Widget)\nadd_library(widget src/widget.cpp)\n", encoding="utf-8"
        )
        (self.root / "include").mkdir()
        (self.root / "include" / "widget.h").write_text("#pragma once\n", encoding="utf-8")
        (self.root / "src").mkdir()
        (self.root / "src" / "widget.cpp").write_text(
            '#include "widget.h"\nint value() { return 1; }\n', encoding="utf-8"
        )

        arch = self._arch()
        self.assertTrue(any(pattern.name == "LIBRARY" for pattern in arch.patterns))


if __name__ == "__main__":
    unittest.main()
