from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.scanner import scan_repository


class TestEntryPointsAdvanced(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _eps(self):
        inventory = scan_repository(str(self.root))
        facts = extract_facts(inventory)
        return detect_entrypoints(inventory, facts)

    def test_pyproject_console_script_resolves_src_layout_and_fallback(self) -> None:
        (self.root / "pyproject.toml").write_text(
            """
[project.scripts]
myapp = "myapp.cli:main"
other = "myapp.missing:main"
""",
            encoding="utf-8",
        )
        pkg = self.root / "src" / "myapp"
        pkg.mkdir(parents=True)
        (pkg / "cli.py").write_text("def main():\n    pass\n", encoding="utf-8")
        (pkg / "__init__.py").touch()

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}
        self.assertEqual(by_path["src/myapp/cli.py"].confidence, "HIGH")
        self.assertIn("myapp.cli:main", by_path["src/myapp/cli.py"].reason)
        self.assertEqual(by_path["src/myapp/__init__.py"].confidence, "HIGH")
        self.assertIn("myapp.missing:main", by_path["src/myapp/__init__.py"].reason)
        self.assertNotIn("pyproject.toml", by_path)

    def test_python_main_guard_ignores_strings_and_comments(self) -> None:
        (self.root / "main.py").write_text(
            "# if __name__ == '__main__':\ntext = \"if __name__ == '__main__':\"\nprint(text)\n",
            encoding="utf-8",
        )
        eps = self._eps()
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].path, "main.py")
        self.assertEqual(eps[0].confidence, "MEDIUM")
        self.assertEqual(eps[0].type, "python_script")

    def test_python_main_guard_reversed_and_syntax_error_fallback(self) -> None:
        (self.root / "run.py").write_text(
            "if '__main__' == __name__:\n    print('ok')\n", encoding="utf-8"
        )
        (self.root / "broken.py").write_text(
            "if __name__ == '__main__':\n    print('unterminated\n", encoding="utf-8"
        )

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}
        self.assertEqual(by_path["run.py"].confidence, "HIGH")
        self.assertEqual(by_path["run.py"].type, "python_module")
        self.assertEqual(by_path["broken.py"].confidence, "HIGH")

    def test_python_duplicate_path_prefers_high_confidence(self) -> None:
        (self.root / "main.py").write_text(
            "if __name__ == '__main__':\n    pass\n", encoding="utf-8"
        )
        eps = self._eps()
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].path, "main.py")
        self.assertEqual(eps[0].confidence, "HIGH")
        self.assertEqual(eps[0].type, "python_module")

    def test_conventional_js_ts_entries_include_modern_extensions(self) -> None:
        (self.root / "src").mkdir()
        for name in ("main.ts", "index.mjs", "index.cjs"):
            (self.root / "src" / name).touch()
        (self.root / "tests").mkdir()
        (self.root / "tests" / "index.js").touch()
        (self.root / "examples").mkdir()
        (self.root / "examples" / "main.js").touch()

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}
        self.assertEqual(by_path["src/main.ts"].type, "typescript_entry")
        self.assertEqual(by_path["src/main.ts"].confidence, "MEDIUM")
        self.assertEqual(by_path["src/index.mjs"].type, "javascript_entry")
        self.assertEqual(by_path["src/index.cjs"].type, "javascript_entry")
        self.assertNotIn("tests/index.js", by_path)
        self.assertNotIn("examples/main.js", by_path)

    def test_package_json_built_entry_resolves_source_file(self) -> None:
        (self.root / "package.json").write_text(
            json.dumps({"main": "dist/index.js", "bin": {"tool": "./dist/cli.js"}}),
            encoding="utf-8",
        )
        (self.root / "src").mkdir()
        (self.root / "src" / "index.ts").touch()
        (self.root / "src" / "cli.ts").touch()

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}
        self.assertEqual(by_path["dist/index.js"].existence, "REFERENCED")
        self.assertEqual(by_path["dist/index.js"].confidence, "HIGH")
        self.assertEqual(by_path["dist/cli.js"].existence, "REFERENCED")
        self.assertEqual(by_path["src/index.ts"].existence, "OBSERVED")
        self.assertEqual(by_path["src/index.ts"].type, "source_entry")
        self.assertIn("dist/index.js", by_path["src/index.ts"].reason)
        self.assertEqual(by_path["src/cli.ts"].type, "source_entry")

    def test_rust_binary_entrypoints(self) -> None:
        (self.root / "src").mkdir()
        (self.root / "src" / "main.rs").write_text(
            'fn main() { println!("hi"); }\n', encoding="utf-8"
        )
        bin_dir = self.root / "src" / "bin"
        bin_dir.mkdir()
        (bin_dir / "tool.rs").write_text("fn main() {}\n", encoding="utf-8")
        worker = bin_dir / "worker"
        worker.mkdir()
        (worker / "main.rs").write_text("fn main() {}\n", encoding="utf-8")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}
        for path in ("src/main.rs", "src/bin/tool.rs", "src/bin/worker/main.rs"):
            self.assertEqual(by_path[path].type, "rust_main")
            self.assertEqual(by_path[path].confidence, "HIGH")

    def test_go_entry_requires_package_main_and_func_main(self) -> None:
        (self.root / "main.go").write_text("func main() {}\n", encoding="utf-8")
        (self.root / "only_pkg.go").write_text("package main\n", encoding="utf-8")
        (self.root / "valid.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")

        eps = self._eps()
        self.assertEqual([ep.path for ep in eps], ["valid.go"])
        self.assertEqual(eps[0].type, "go_main")

    def test_rust_build_script_and_auxiliary_directories_are_ignored(self) -> None:
        (self.root / "build.rs").write_text("fn main() {}\n", encoding="utf-8")
        (self.root / "native" / "build.rs").parent.mkdir(parents=True)
        (self.root / "native" / "build.rs").write_text("fn main() {}\n", encoding="utf-8")
        for directory in (
            "examples/demo",
            "samples/one",
            "benches/bench",
            "fixtures/case",
            "fuzz/targets",
            "stress-test/case",
            "cmake",
            "tools/harness",
            "scripts/generate",
        ):
            path = self.root / directory
            path.mkdir(parents=True, exist_ok=True)
            (path / "main.rs").write_text("fn main() {}\n", encoding="utf-8")

        eps = self._eps()

        self.assertEqual(eps, [])

    def test_root_main_go_outranks_nested_helper_entries(self) -> None:
        (self.root / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
        (self.root / "aaa").mkdir()
        (self.root / "aaa" / "helper.go").write_text(
            "package main\n\nfunc main() {}\n", encoding="utf-8"
        )

        eps = self._eps()

        self.assertEqual(eps[0].path, "main.go")
        self.assertEqual([ep.path for ep in eps], ["main.go", "aaa/helper.go"])

    def test_setup_py_is_not_an_application_entry_point(self) -> None:
        (self.root / "setup.py").write_text(
            "if __name__ == '__main__':\n    print('package setup')\n", encoding="utf-8"
        )
        pkg = self.root / "src" / "demo"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text(
            "if __name__ == '__main__':\n    print('package main')\n", encoding="utf-8"
        )

        eps = self._eps()

        self.assertEqual([ep.path for ep in eps], ["src/demo/__init__.py"])

    def test_java_sources_below_samples_package_are_detected(self) -> None:
        source = (
            self.root
            / "src"
            / "main"
            / "java"
            / "org"
            / "springframework"
            / "samples"
            / "petclinic"
            / "PetClinicApplication.java"
        )
        source.parent.mkdir(parents=True)
        source.write_text(
            "public class PetClinicApplication {\n"
            "    public static void main(String[] args) {}\n"
            "}\n",
            encoding="utf-8",
        )

        eps = self._eps()

        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].type, "java_main")
        self.assertEqual(
            eps[0].path,
            "src/main/java/org/springframework/samples/petclinic/PetClinicApplication.java",
        )

    def test_cargo_bin_targets_from_manifest(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[package]\n"
            'name = "workspace-root"\n'
            'version = "0.1.0"\n'
            "\n[[bin]]\n"
            'name = "runner"\n'
            'path = "tools/runner/main.rs"\n'
            "\n[[bin]]\n"
            'name = "server"\n',
            encoding="utf-8",
        )
        (self.root / "tools" / "runner").mkdir(parents=True)
        (self.root / "tools" / "runner" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
        (self.root / "src" / "bin" / "server").mkdir(parents=True)
        (self.root / "src" / "bin" / "server" / "main.rs").write_text(
            "fn main() {}\n", encoding="utf-8"
        )

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertEqual(by_path["tools/runner/main.rs"].confidence, "HIGH")
        self.assertIn("runner", by_path["tools/runner/main.rs"].reason)
        self.assertEqual(by_path["src/bin/server/main.rs"].confidence, "HIGH")
        self.assertIn("server", by_path["src/bin/server/main.rs"].reason)
        self.assertEqual(eps[0].path, "tools/runner/main.rs")


if __name__ == "__main__":
    unittest.main()
