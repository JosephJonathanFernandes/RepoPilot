from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository


class TestRunInstructionsAdvanced(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _instructions(self):
        inventory = scan_repository(str(self.root))
        facts = extract_facts(inventory)
        eps = detect_entrypoints(inventory, facts)
        return detect_run_instructions(inventory, facts, eps)

    def _commands(self, items) -> list[str]:
        return [item.command for item in items]

    def test_readme_rst_and_setext_headings(self) -> None:
        (self.root / "README.rst").write_text(
            """
Usage
=====

.. code-block:: bash

    $ python -m demo
    git clone https://example.com/demo.git
    cd demo
    # a comment

Installation
------------

~~~bash
pip install -e .
~~~
""",
            encoding="utf-8",
        )

        ins = self._instructions()
        self.assertEqual(self._commands(ins.run), ["python -m demo"])
        self.assertEqual(self._commands(ins.install), ["pip install -e ."])
        self.assertEqual(ins.install[0].confidence, "HIGH")
        self.assertIn("README.rst", ins.install[0].source)

    def test_readme_fenced_block_without_heading_is_ignored(self) -> None:
        (self.root / "README.md").write_text(
            "# Demo\n\n```bash\npip install demo\n```\n", encoding="utf-8"
        )
        ins = self._instructions()
        self.assertEqual(self._commands(ins.install), [])

    def test_pyproject_console_script_emits_command_not_python_path(self) -> None:
        (self.root / "pyproject.toml").write_text(
            """
[project]
name = "demo"

[project.scripts]
mytool = "demo.cli:main"
""",
            encoding="utf-8",
        )
        pkg = self.root / "src" / "demo"
        pkg.mkdir(parents=True)
        (pkg / "cli.py").write_text("def main():\n    pass\n", encoding="utf-8")
        (pkg / "__init__.py").touch()

        ins = self._instructions()
        self.assertIn("mytool", self._commands(ins.run))
        self.assertNotIn("python src/demo/cli.py", self._commands(ins.run))
        self.assertIn("pip install .", self._commands(ins.install))

    def test_makefile_skips_phony_and_variables(self) -> None:
        (self.root / "Makefile").write_text(
            ".PHONY: test build\n"
            "CC = gcc\n"
            "test:\n"
            "\tpytest\n"
            "build: test\n"
            "\techo build\n"
            "serve:\n"
            "\tpython app.py\n",
            encoding="utf-8",
        )

        ins = self._instructions()
        self.assertIn("make test", self._commands(ins.test))
        self.assertIn("make build", self._commands(ins.build))
        self.assertIn("make serve", self._commands(ins.run))
        all_commands = self._commands(ins.install + ins.build + ins.run + ins.test)
        self.assertFalse(any(".PHONY" in command or "CC" in command for command in all_commands))

    def test_rust_default_binary(self) -> None:
        (self.root / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
        (self.root / "src").mkdir()
        (self.root / "src" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")

        ins = self._instructions()
        self.assertIn("cargo build", self._commands(ins.build))
        self.assertIn("cargo test", self._commands(ins.test))
        self.assertIn("cargo run", self._commands(ins.run))
        self.assertEqual(ins.run[0].confidence, "MEDIUM")

    def test_rust_named_binaries(self) -> None:
        (self.root / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
        bin_dir = self.root / "src" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "tool.rs").write_text("fn main() {}\n", encoding="utf-8")
        worker = bin_dir / "worker"
        worker.mkdir()
        (worker / "main.rs").write_text("fn main() {}\n", encoding="utf-8")

        ins = self._instructions()
        commands = self._commands(ins.run)
        self.assertIn("cargo run --bin tool", commands)
        self.assertIn("cargo run --bin worker", commands)
        self.assertNotIn("cargo run --bin main", commands)

    def test_go_nested_main_packages(self) -> None:
        (self.root / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
        (self.root / "app").mkdir()
        (self.root / "app" / "main.go").write_text(
            "package main\nfunc main() {}\n", encoding="utf-8"
        )
        nested = self.root / "cmd" / "tools" / "cli"
        nested.mkdir(parents=True)
        (nested / "main.go").write_text("package main\nfunc main() {}\n", encoding="utf-8")

        ins = self._instructions()
        commands = self._commands(ins.run)
        self.assertIn("go mod download", self._commands(ins.install))
        self.assertIn("go test ./...", self._commands(ins.test))
        self.assertIn("go run ./app", commands)
        self.assertIn("go run ./cmd/tools/cli", commands)

    def test_maven_wrapper_and_plain_mvn(self) -> None:
        (self.root / "pom.xml").write_text(
            "<project><dependencies><dependency>"
            "<groupId>org.springframework.boot</groupId>"
            "<artifactId>spring-boot-starter-web</artifactId>"
            "</dependency></dependencies></project>",
            encoding="utf-8",
        )
        ins = self._instructions()
        self.assertIn("mvn compile", self._commands(ins.build))
        self.assertIn("mvn test", self._commands(ins.test))
        self.assertIn("mvn spring-boot:run", self._commands(ins.run))

        (self.root / "mvnw").write_text("#!/bin/sh\n", encoding="utf-8")
        ins = self._instructions()
        self.assertIn("./mvnw compile", self._commands(ins.build))
        self.assertIn("./mvnw test", self._commands(ins.test))
        self.assertIn("./mvnw spring-boot:run", self._commands(ins.run))

    def test_python_unittest_fallback(self) -> None:
        (self.root / "requirements.txt").write_text("requests>=2.0\n", encoding="utf-8")
        ins = self._instructions()
        self.assertIn("python -m unittest discover", self._commands(ins.test))
        self.assertEqual(ins.test[0].confidence, "LOW")

    def test_package_json_ignores_unrelated_scripts(self) -> None:
        (self.root / "package.json").write_text(
            json.dumps(
                {
                    "scripts": {
                        "start": "node index.js",
                        "lint": "eslint .",
                        "format": "prettier --write .",
                        "build": "tsc",
                        "watch": "tsc -w",
                    }
                }
            ),
            encoding="utf-8",
        )
        ins = self._instructions()
        all_commands = self._commands(ins.install + ins.build + ins.run + ins.test)
        self.assertIn("npm start", all_commands)
        self.assertIn("npm run build", all_commands)
        self.assertFalse(any("lint" in command or "format" in command for command in all_commands))

    def test_readme_ignores_non_shell_fenced_blocks(self) -> None:
        (self.root / "README.md").write_text(
            "# Demo\n"
            "\n## Usage\n"
            "\n```cpp\n"
            "using json = nlohmann::json;\n"
            "int main() { return 0; }\n"
            "```\n"
            "\n```json\n"
            '{"run": "python app.py"}\n'
            "```\n"
            "\n```bash\n"
            "export BUILD_TLS=yes\n"
            "python app.py\n"
            "```\n"
            "\n## Installation\n"
            "\n```\n"
            "pip install .\n"
            "```\n",
            encoding="utf-8",
        )

        ins = self._instructions()

        self.assertEqual(self._commands(ins.run), ["python app.py"])
        self.assertEqual(self._commands(ins.install), ["pip install ."])
        all_commands = self._commands(ins.install + ins.build + ins.run + ins.test)
        self.assertFalse(any("using json" in command for command in all_commands))
        self.assertFalse(any("BUILD_TLS" in command for command in all_commands))

    def test_readme_prompt_transcript_ignores_command_output(self) -> None:
        (self.root / "README.rst").write_text(
            "Testing\n"
            "=======\n"
            "\n"
            ".. code-block:: console\n"
            "\n"
            "    $ pytest\n"
            "    ============================= test session starts =============================\n"
            "    platform linux -- Python 3.14.0\n"
            "    tests/test_api.py .                                                             [100%]\n"
            "    =\n"
            "    $\n"
            "    $ pytest tests/test_api.py::test_route\n",
            encoding="utf-8",
        )

        ins = self._instructions()

        self.assertEqual(
            self._commands(ins.test),
            ["pytest", "pytest tests/test_api.py::test_route"],
        )

    def test_readme_ignores_command_output_block_lines(self) -> None:
        (self.root / "README.md").write_text(
            "# Testing\n"
            "\n"
            "```\n"
            "===============================================================================\n"
            "json/tests/src/make_test_data_available.hpp:21:\n"
            "TEST CASE:  check test suite is downloaded\n"
            "values: REQUIRE( false )\n"
            "logged: Test data not found in 'json/cmake-build-debug/json_test_data'.\n"
            "Please execute target 'download_test_data' before running this test suite.\n"
            "See <https://github.com/nlohmann/json#execute-unit-tests> for more information.\n"
            "```\n"
            "\n"
            "```shell\n"
            "ctest --output-on-failure\n"
            "```\n",
            encoding="utf-8",
        )

        ins = self._instructions()

        self.assertEqual(self._commands(ins.test), ["ctest --output-on-failure"])

    def test_readme_keeps_commands_with_colons_and_quotes(self) -> None:
        (self.root / "README.md").write_text(
            "# Usage\n"
            "\n"
            "```bash\n"
            "docker run -p 8080:8080 myapp\n"
            'curl -H "Accept: application/json" https://example.com\n'
            "python -m pytest tests/test_api.py::test_route\n"
            "```\n",
            encoding="utf-8",
        )

        ins = self._instructions()

        self.assertEqual(
            self._commands(ins.run),
            [
                "docker run -p 8080:8080 myapp",
                'curl -H "Accept: application/json" https://example.com',
                "python -m pytest tests/test_api.py::test_route",
            ],
        )

    def test_readme_rst_ignores_non_shell_code_block(self) -> None:
        (self.root / "README.rst").write_text(
            "Usage\n"
            "=====\n"
            "\n"
            ".. code-block:: python\n"
            "\n"
            "    print('hello')\n"
            "\n"
            ".. code-block:: bash\n"
            "\n"
            "    python -m demo\n",
            encoding="utf-8",
        )

        ins = self._instructions()

        self.assertEqual(self._commands(ins.run), ["python -m demo"])

    def test_nested_crate_src_main_uses_crate_binary_name(self) -> None:
        (self.root / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["crates/*"]\n', encoding="utf-8"
        )
        crate = self.root / "crates" / "mdman" / "src"
        crate.mkdir(parents=True)
        (crate / "main.rs").write_text("fn main() {}\n", encoding="utf-8")

        ins = self._instructions()

        self.assertIn("cargo run --bin mdman", self._commands(ins.run))
        self.assertNotIn("cargo run --bin src", self._commands(ins.run))


if __name__ == "__main__":
    unittest.main()
