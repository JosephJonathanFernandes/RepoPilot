from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from repopilot import __version__
from repopilot.cli import analyze, build_parser, main
from repopilot.models import ExplanationResponse


class TestCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        (self.root / "requirements.txt").write_text("pytest==8.0.0\n", encoding="utf-8")
        (self.root / "Dockerfile").write_text(
            "FROM python:3.11\nCMD ['python', 'app.py']\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_parser_defaults(self) -> None:
        args = build_parser().parse_args([])
        self.assertEqual(args.path, ".")
        self.assertFalse(args.explain)
        self.assertFalse(args.json)
        self.assertIsNone(args.format)
        self.assertFalse(args.quiet)
        self.assertFalse(args.verbose)

    def test_version_flag(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(__version__, stdout.getvalue())

    def test_missing_directory_returns_error(self) -> None:
        missing = self.root / "does-not-exist"
        code, _, stderr = self._run_main([str(missing)])
        self.assertEqual(code, 1)
        self.assertIn("does not exist", stderr)

    def test_file_path_returns_error(self) -> None:
        file_path = self.root / "app.py"
        code, _, stderr = self._run_main([str(file_path)])
        self.assertEqual(code, 1)
        self.assertIn("not a directory", stderr)

    def test_json_output(self) -> None:
        code, stdout, _ = self._run_main([str(self.root), "--json", "--quiet"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertEqual(
            set(payload),
            {
                "inventory",
                "facts",
                "metadata",
                "workspaces",
                "entrypoints",
                "run_instructions",
                "architecture",
            },
        )
        self.assertEqual(payload["facts"]["languages"], {"Python": 1})
        self.assertTrue(payload["metadata"]["has_docker"])
        self.assertEqual(payload["metadata"]["lines_by_language"], {"Python": 1})
        self.assertIn("app.py", payload["inventory"]["source_files"])
        self.assertEqual(payload["facts"]["frameworks"], [])
        self.assertEqual(payload["facts"]["dependencies"][0]["name"], "pytest")
        commands = {
            item["command"]
            for key in ("install", "build", "run", "test")
            for item in payload["run_instructions"][key]
        }
        self.assertIn("python app.py", commands)
        self.assertIn("docker build -t app .", commands)

    def test_output_file(self) -> None:
        out_file = self.root / "report.json"
        code, stdout, _ = self._run_main(
            [str(self.root), "--json", "--quiet", "--output", str(out_file)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "")
        payload = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertIn("facts", payload)

    def test_human_output_includes_sections(self) -> None:
        code, stdout, _ = self._run_main([str(self.root), "--quiet"])
        self.assertEqual(code, 0)
        for section in ("PROJECT", "HOW TO RUN", "INSTALL", "BUILD", "TEST", "ENTRY POINTS"):
            self.assertIn(section, stdout)
        self.assertIn("docker run app", stdout)
        self.assertIn("pip install -r requirements.txt", stdout)
        self.assertIn("Lines by language: Python: 1", stdout)
        self.assertIn("Health signals: Docker", stdout)

    def test_json_with_explanation(self) -> None:
        explanation = ExplanationResponse(
            overview="A tiny test repository.",
            architecture="Single module.",
            how_to_run=["python app.py"],
            entry_points=["app.py"],
            important_files=["app.py: entry point"],
            dependencies=["pytest"],
            getting_started="Run app.py.",
            contribution_areas=["Add tests"],
            caveats=["Minimal evidence"],
        )
        with patch("repopilot.cli._build_explanation", return_value=explanation):
            result = analyze(self.root, explain=True, as_json=True)
        self.assertIsInstance(result, dict)
        assert isinstance(result, dict)
        self.assertEqual(result["explanation"]["overview"], "A tiny test repository.")
        self.assertEqual(result["explanation"]["entry_points"], ["app.py"])

    def test_json_explanation_without_api_key_reports_error(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            result = analyze(self.root, explain=True, as_json=True)
        assert isinstance(result, dict)
        self.assertIn("error", result["explanation"])
        self.assertIn("GEMINI_API_KEY", result["explanation"]["error"])

    def test_human_explanation_failure_is_graceful(self) -> None:
        with patch(
            "repopilot.cli._build_explanation",
            side_effect=RuntimeError("provider unavailable"),
        ):
            code, stdout, _ = self._run_main([str(self.root), "--explain", "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("WHY THIS STRUCTURE?", stdout)
        self.assertIn("LLM explanation unavailable", stdout)
        self.assertIn("provider unavailable", stdout)

    def test_analyze_accepts_string_path(self) -> None:
        result = analyze(str(self.root), as_json=True)
        assert isinstance(result, dict)
        self.assertIn("app.py", result["inventory"]["source_files"])

    def test_format_json_matches_json_flag(self) -> None:
        code, stdout, _ = self._run_main([str(self.root), "--format", "json", "--quiet"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertIn("metadata", payload)
        self.assertIn("app.py", payload["inventory"]["source_files"])

    def test_format_markdown_output(self) -> None:
        code, stdout, stderr = self._run_main([str(self.root), "--format", "markdown", "--quiet"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("# RepoPilot Report:", stdout)
        self.assertIn("## How to Run", stdout)
        self.assertIn("python app.py", stdout)
        self.assertIn("## Entry Points", stdout)
        self.assertIn("`app.py`", stdout)
        self.assertIn("## Evidence", stdout)
        self.assertIn("Dockerfile", stdout)

    def test_format_markdown_output_file(self) -> None:
        out_file = self.root / "report.md"
        code, stdout, _ = self._run_main(
            [str(self.root), "--format", "markdown", "--quiet", "--output", str(out_file)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "")
        markdown = out_file.read_text(encoding="utf-8")
        self.assertIn("# RepoPilot Report:", markdown)
        self.assertIn("docker build -t app .", markdown)

    def test_json_conflicts_with_markdown_format(self) -> None:
        code, _, stderr = self._run_main(
            [str(self.root), "--json", "--format", "markdown", "--quiet"]
        )
        self.assertEqual(code, 2)
        self.assertIn("--json", stderr)

    def test_markdown_with_explanation(self) -> None:
        explanation = ExplanationResponse(
            overview="A tiny test repository.",
            architecture="Single module.",
            how_to_run=["python app.py"],
            entry_points=["app.py"],
            important_files=["app.py: entry point"],
            dependencies=["pytest"],
            getting_started="Run app.py.",
            contribution_areas=["Add tests"],
            caveats=["Minimal evidence"],
        )
        with patch("repopilot.cli._build_explanation", return_value=explanation):
            code, stdout, _ = self._run_main(
                [str(self.root), "--format", "markdown", "--explain", "--quiet"]
            )
        self.assertEqual(code, 0)
        self.assertIn("## Why This Structure?", stdout)
        self.assertIn("A tiny test repository.", stdout)
        self.assertIn("Potential Contribution Areas", stdout)

    def test_markdown_explanation_failure_is_graceful(self) -> None:
        with patch(
            "repopilot.cli._build_explanation",
            side_effect=RuntimeError("provider unavailable"),
        ):
            code, stdout, _ = self._run_main(
                [str(self.root), "--format", "markdown", "--explain", "--quiet"]
            )
        self.assertEqual(code, 0)
        self.assertIn("## Why This Structure?", stdout)
        self.assertIn("LLM explanation unavailable", stdout)
        self.assertIn("provider unavailable", stdout)

    def test_invalid_output_format_raises(self) -> None:
        with self.assertRaises(ValueError):
            analyze(self.root, output_format="xml")

    def test_workspaces_in_json_human_and_markdown_outputs(self) -> None:
        (self.root / "package.json").write_text(
            json.dumps({"name": "root", "workspaces": ["packages/*"]}),
            encoding="utf-8",
        )
        pkg = self.root / "packages" / "ui"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(
            json.dumps({"name": "@demo/ui", "version": "1.2.0"}),
            encoding="utf-8",
        )

        code, stdout, _ = self._run_main([str(self.root), "--json", "--quiet"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertEqual(len(payload["workspaces"]), 1)
        workspace = payload["workspaces"][0]
        self.assertEqual(workspace["declaration"], "package.json")
        self.assertEqual(workspace["ecosystem"], "npm")
        self.assertEqual(workspace["packages"][0]["path"], "packages/ui")
        self.assertEqual(workspace["packages"][0]["name"], "@demo/ui")
        self.assertEqual(workspace["packages"][0]["version"], "1.2.0")

        code, stdout, _ = self._run_main([str(self.root), "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("WORKSPACES", stdout)
        self.assertIn("packages/ui (@demo/ui 1.2.0)", stdout)

        code, stdout, _ = self._run_main([str(self.root), "--format", "markdown", "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("## Workspaces", stdout)
        self.assertIn("### `package.json` (npm)", stdout)
        self.assertIn("| `packages/ui` | @demo/ui | 1.2.0 | `packages/ui/package.json` |", stdout)


if __name__ == "__main__":
    unittest.main()
