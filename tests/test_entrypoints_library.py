from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.scanner import scan_repository


class TestEntryPointsLibrary(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _write(self, relative_path: str, content: str = "") -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def _eps(self):
        inventory = scan_repository(str(self.root))
        facts = extract_facts(inventory)
        return detect_entrypoints(inventory, facts)

    def test_python_src_layout_matches_project_name(self) -> None:
        self._write("pyproject.toml", '[project]\nname = "demo-lib"\nversion = "1.0.0"\n')
        self._write("src/demo_lib/__init__.py", "VALUE = 1\n")
        self._write("src/other/__init__.py", "OTHER = 1\n")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("src/demo_lib/__init__.py", by_path)
        self.assertEqual(by_path["src/demo_lib/__init__.py"].type, "library_entry")
        self.assertEqual(by_path["src/demo_lib/__init__.py"].confidence, "MEDIUM")
        self.assertNotIn("src/other/__init__.py", by_path)

    def test_python_root_layout_single_package_candidate(self) -> None:
        self._write("mypkg/__init__.py", "VALUE = 1\n")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("mypkg/__init__.py", by_path)
        self.assertEqual(by_path["mypkg/__init__.py"].type, "library_entry")

    def test_python_library_ignores_tests_examples_and_nested_packages(self) -> None:
        self._write("pyproject.toml", '[project]\nname = "demo"\n')
        self._write("src/demo/__init__.py", "VALUE = 1\n")
        self._write("tests/__init__.py", "")
        self._write("examples/foo/__init__.py", "")
        self._write("src/demo/_vendor/dep/__init__.py", "")
        self._write("src/demo/tests/__init__.py", "")

        eps = self._eps()
        library_eps = [ep.path for ep in eps if ep.type == "library_entry"]

        self.assertEqual(library_eps, ["src/demo/__init__.py"])

    def test_python_library_normalizes_hyphenated_project_name(self) -> None:
        self._write("pyproject.toml", '[project]\nname = "my-cool-pkg"\n')
        self._write("src/my_cool_pkg/__init__.py", "VALUE = 1\n")
        self._write("src/other/__init__.py", "")

        eps = self._eps()
        library_eps = [ep.path for ep in eps if ep.type == "library_entry"]

        self.assertEqual(library_eps, ["src/my_cool_pkg/__init__.py"])

    def test_python_library_requires_init_file(self) -> None:
        self._write("pyproject.toml", '[project]\nname = "demo"\n')
        self._write("src/demo/cli.py", "def main():\n    pass\n")

        eps = self._eps()
        self.assertEqual([ep for ep in eps if ep.type == "library_entry"], [])

    def test_rust_library_and_binary_targets(self) -> None:
        self._write("Cargo.toml", '[package]\nname = "demo"\nversion = "0.1.0"\n')
        self._write("src/lib.rs", "pub fn add(a: i32, b: i32) -> i32 { a + b }\n")
        self._write("src/main.rs", 'fn main() { println!("hi"); }\n')

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertEqual(by_path["src/lib.rs"].type, "library_entry")
        self.assertEqual(by_path["src/lib.rs"].confidence, "MEDIUM")
        self.assertEqual(by_path["src/main.rs"].type, "rust_main")
        self.assertEqual(by_path["src/main.rs"].confidence, "HIGH")

    def test_rust_custom_lib_path(self) -> None:
        self._write(
            "Cargo.toml",
            '[package]\nname = "demo"\nversion = "0.1.0"\n\n[lib]\npath = "crates/lib.rs"\n',
        )
        self._write("crates/lib.rs", "pub fn run() {}\n")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("crates/lib.rs", by_path)
        self.assertEqual(by_path["crates/lib.rs"].type, "library_entry")

    def test_rust_workspace_selects_matching_member_library(self) -> None:
        self._write("README.md", "# tokio\n\nAsync runtime.\n")
        self._write(
            "Cargo.toml",
            '[workspace]\nmembers = ["tokio", "tokio-util"]\nresolver = "2"\n',
        )
        self._write("tokio/Cargo.toml", '[package]\nname = "tokio"\nversion = "1.0.0"\n')
        self._write("tokio/src/lib.rs", "pub fn run() {}\n")
        self._write("tokio-util/Cargo.toml", '[package]\nname = "tokio-util"\n')
        self._write("tokio-util/src/lib.rs", "pub fn util() {}\n")

        eps = self._eps()
        library_eps = [ep for ep in eps if ep.type == "library_entry"]

        self.assertEqual([ep.path for ep in library_eps], ["tokio/src/lib.rs"])
        self.assertIn("workspace member 'tokio'", library_eps[0].reason)

    def test_rust_workspace_glob_single_member(self) -> None:
        self._write("Cargo.toml", '[workspace]\nmembers = ["crates/*"]\n')
        self._write("crates/alpha/Cargo.toml", '[package]\nname = "alpha"\n')
        self._write("crates/alpha/src/lib.rs", "pub fn alpha() {}\n")

        eps = self._eps()
        library_eps = [ep for ep in eps if ep.type == "library_entry"]

        self.assertEqual([ep.path for ep in library_eps], ["crates/alpha/src/lib.rs"])

    def test_rust_workspace_ambiguous_members_are_skipped(self) -> None:
        self._write("Cargo.toml", '[workspace]\nmembers = ["alpha", "beta"]\n')
        self._write("alpha/Cargo.toml", '[package]\nname = "alpha"\n')
        self._write("alpha/src/lib.rs", "pub fn alpha() {}\n")
        self._write("beta/Cargo.toml", '[package]\nname = "beta"\n')
        self._write("beta/src/lib.rs", "pub fn beta() {}\n")

        eps = self._eps()
        self.assertEqual([ep for ep in eps if ep.type == "library_entry"], [])

    def test_go_module_named_root_library_file(self) -> None:
        self._write("go.mod", "module github.com/gin-gonic/gin\n\ngo 1.22\n")
        self._write(
            "gin.go", "package gin\n\n// Engine is the framework instance.\ntype Engine struct{}\n"
        )

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("gin.go", by_path)
        self.assertEqual(by_path["gin.go"].type, "library_entry")
        self.assertEqual(by_path["gin.go"].confidence, "MEDIUM")
        self.assertIn("gin", by_path["gin.go"].reason)

    def test_go_module_major_version_matches_root_library_file(self) -> None:
        self._write("go.mod", "module github.com/acme/widget/v3\n\ngo 1.22\n")
        self._write("widget.go", "package widget\n\ntype Widget struct{}\n")

        eps = self._eps()
        library_eps = [ep.path for ep in eps if ep.type == "library_entry"]
        self.assertEqual(library_eps, ["widget.go"])

    def test_go_root_file_must_match_module_package(self) -> None:
        self._write("go.mod", "module github.com/acme/widget\n")
        self._write("widget.go", "package somethingelse\n")

        eps = self._eps()
        self.assertEqual([ep for ep in eps if ep.type == "library_entry"], [])

    def test_go_missing_root_file_is_not_guessed(self) -> None:
        self._write("go.mod", "module github.com/acme/widget\n")
        self._write("cmd/tool/main.go", "package main\n\nfunc main() {}\n")

        eps = self._eps()
        self.assertEqual([ep.path for ep in eps], ["cmd/tool/main.go"])
        self.assertEqual(eps[0].type, "go_main")

    def test_cpp_cmake_public_header(self) -> None:
        self._write("CMakeLists.txt", "project(Widget)\nadd_library(widget include/widget.h)\n")
        self._write("include/widget.h", "#pragma once\nvoid widget_init();\n")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("include/widget.h", by_path)
        self.assertEqual(by_path["include/widget.h"].type, "library_entry")
        self.assertEqual(by_path["include/widget.h"].confidence, "MEDIUM")

    def test_cpp_header_requires_cmake_manifest(self) -> None:
        self._write("README.md", "# Widget\n")
        self._write("include/widget.h", "#pragma once\n")

        eps = self._eps()
        self.assertEqual([ep for ep in eps if ep.type == "library_entry"], [])

    def test_package_json_exports_and_module_fields(self) -> None:
        self._write(
            "package.json",
            json.dumps(
                {
                    "name": "demo-pkg",
                    "module": "dist/index.mjs",
                    "exports": {
                        ".": {"import": "./src/index.mjs", "require": "./src/index.cjs"},
                        "./sub": "./src/sub.mjs",
                    },
                }
            ),
        )
        self._write("src/index.mjs", "export default 1;\n")
        self._write("dist/index.mjs", "export default 1;\n")

        eps = self._eps()
        by_path = {ep.path: ep for ep in eps}

        self.assertIn("dist/index.mjs", by_path)
        self.assertEqual(by_path["dist/index.mjs"].type, "package_entry")
        self.assertIn("src/index.mjs", by_path)
        self.assertEqual(by_path["src/index.mjs"].type, "package_entry")
        self.assertEqual(by_path["src/index.mjs"].existence, "OBSERVED")
        self.assertNotIn("src/sub.mjs", by_path)

    def test_comments_and_strings_do_not_create_native_entrypoints(self) -> None:
        self._write(
            "main.go",
            'package main\n// func main() {}\n/* func main() {} */\nvar s = "func main() {}"\n',
        )
        self._write(
            "lib.rs",
            '// fn main() {}\nconst S: &str = "fn main() {}";\n',
        )
        self._write(
            "Fake.cpp",
            "// int main() {}\n/* int main(int argc, char** argv) {} */\n"
            'const char* s = "int main()";\n',
        )
        self._write(
            "Fake.java",
            "// public static void main(String[] args) {}\n"
            'class Fake { String s = "public static void main("; }\n',
        )
        self._write(
            "Fake.cs",
            '// static void Main() {}\nclass Fake { string s = "static void Main("; }\n',
        )

        eps = self._eps()
        self.assertEqual(eps, [])

    def test_vendor_and_named_example_directories_are_ignored(self) -> None:
        self._write("vendor/lib/main.go", "package main\n\nfunc main() {}\n")
        self._write("examples-demo/main.py", "if __name__ == '__main__':\n    pass\n")
        self._write("src/app.test.ts", "console.log('test');\n")
        self._write("example_runner.cpp", "int main() { return 0; }\n")

        eps = self._eps()
        self.assertEqual(eps, [])


if __name__ == "__main__":
    unittest.main()
