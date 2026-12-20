from __future__ import annotations

import unittest

from repopilot.models import (
    Architecture,
    ArchitecturePattern,
    Component,
    Dependency,
    EntryPoint,
    ExplanationResponse,
    ProjectMetadata,
    RepositoryFacts,
    RepositoryInventory,
    RunInstruction,
    RunInstructions,
    Workspace,
    WorkspacePackage,
)
from repopilot.report import format_explanation_markdown, format_markdown_report


def _inventory() -> RepositoryInventory:
    return RepositoryInventory(
        root="demo_repo",
        files=[],
        directories=[],
        file_statistics={".py": 2},
        important_files=["pyproject.toml"],
        source_files=["src/demo/__init__.py", "src/demo/cli.py"],
        test_files=[],
        config_files=["pyproject.toml"],
    )


def _facts() -> RepositoryFacts:
    return RepositoryFacts(
        languages={"Python": 2},
        manifests=["pyproject.toml"],
        package_managers=["pip"],
        frameworks=["Click"],
        dependencies=[
            Dependency(name="click", version=">=8"),
            Dependency(name="click", version=">=8"),
            Dependency(name="pytest", version=""),
        ],
    )


class TestMarkdownReport(unittest.TestCase):
    def test_full_report(self) -> None:
        metadata = ProjectMetadata(
            name="demo",
            version="1.2.3",
            description="Demo package | with pipe",
            license="MIT",
            homepage="https://demo.example.com",
            repository_url="https://github.com/acme/demo",
            license_files=["LICENSE"],
            ci_files=[".github/workflows/ci.yml"],
            has_tests=True,
            has_docker=True,
            lines_by_language={"Python": 1234},
        )
        entrypoints = [
            EntryPoint(
                path="src/demo/__init__.py",
                type="library_entry",
                confidence="MEDIUM",
                reason="Python package entry point for 'demo'",
            ),
            EntryPoint(
                path="src/demo/cli.py",
                type="python_script",
                confidence="HIGH",
                reason="Contains __main__ | guard",
            ),
        ]
        run_instructions = RunInstructions(
            install=[
                RunInstruction(
                    command="pip install .",
                    purpose="Install",
                    confidence="HIGH",
                    source="pyproject.toml",
                )
            ],
            build=[],
            run=[
                RunInstruction(
                    command="python -m demo",
                    purpose="Run",
                    confidence="MEDIUM",
                    source="Detected Python entry point: src/demo/__init__.py",
                ),
                RunInstruction(
                    command="demo --help",
                    purpose="Run CLI",
                    confidence="HIGH",
                    source="pyproject.toml scripts -> demo",
                ),
            ],
            test=[
                RunInstruction(
                    command="pytest",
                    purpose="Test",
                    confidence="HIGH",
                    source="pyproject.toml",
                )
            ],
        )
        architecture = Architecture(
            directories=[],
            components=[
                Component(
                    path="src/demo/",
                    category="source",
                    confidence="HIGH",
                    evidence="Python source root",
                )
            ],
            relations=[],
            patterns=[
                ArchitecturePattern(
                    name="CLI_SCRIPT", confidence="HIGH", evidence=["Has CLI entry point"]
                )
            ],
        )

        report = format_markdown_report(
            _inventory(),
            _facts(),
            entrypoints,
            run_instructions,
            architecture,
            metadata=metadata,
        )

        self.assertTrue(report.startswith("# RepoPilot Report: demo\n"))
        self.assertIn("**Python** · **CLI_SCRIPT application**", report)
        self.assertIn("- **Name:** demo", report)
        self.assertIn("- **Version:** 1.2.3", report)
        self.assertIn("- **Description:** Demo package \\| with pipe", report)
        self.assertIn("- **License:** MIT", report)
        self.assertIn("- **Homepage:** https://demo.example.com", report)
        self.assertIn("- **Repository:** https://github.com/acme/demo", report)
        self.assertIn("- **Languages:** Python (2 files, 1,234 lines)", report)
        self.assertIn("- **Health signals:** tests, CI (1 workflow files), Docker", report)

        self.assertIn("## How to Run\n\n```bash\ndemo --help\n```", report)
        self.assertIn("Other detected commands:", report)
        self.assertIn("`python -m demo` — MEDIUM", report)
        self.assertIn("## Install\n\n```bash\npip install .\n```", report)
        self.assertIn("## Test\n\n```bash\npytest\n```", report)
        self.assertNotIn("## Build", report)

        self.assertIn("| Confidence | Path | Type | Existence | Reason |", report)
        self.assertIn(
            "| HIGH | `src/demo/cli.py` | python_script | OBSERVED | Contains __main__ \\| guard |",
            report,
        )
        self.assertIn(
            "| MEDIUM | `src/demo/__init__.py` | library_entry | OBSERVED | "
            "Python package entry point for 'demo' |",
            report,
        )
        table = report.split("## Entry Points", 1)[1].split("## Architecture", 1)[0]
        self.assertLess(table.index("src/demo/cli.py"), table.index("src/demo/__init__.py"))
        self.assertIn("- **CLI_SCRIPT** (HIGH) — Has CLI entry point", report)
        self.assertIn("| `src/demo/` | source | HIGH | Python source root |", report)
        self.assertIn("`click`, `pytest`", report)
        self.assertNotIn("`click`, `click`", report)
        self.assertIn("## Evidence", report)
        for item in ("pyproject.toml", "src/demo/__init__.py", "src/demo/cli.py", "src/demo/"):
            self.assertIn(f"- `{item}`", report)

    def test_empty_report_defaults(self) -> None:
        report = format_markdown_report(
            _inventory(),
            RepositoryFacts(
                languages={},
                manifests=[],
                package_managers=[],
                frameworks=[],
                dependencies=[],
            ),
            [],
            RunInstructions(install=[], build=[], run=[], test=[]),
            Architecture(directories=[], components=[], relations=[], patterns=[]),
        )

        self.assertTrue(report.startswith("# RepoPilot Report: demo_repo\n"))
        self.assertIn("**Unknown language** · **application**", report)
        self.assertIn("## How to Run\n\nNo reliable run instruction detected.", report)
        self.assertNotIn("## Install", report)
        self.assertNotIn("## Build", report)
        self.assertNotIn("## Test", report)
        self.assertIn("## Entry Points\n\nNo entry points detected.", report)
        self.assertIn("Unknown architecture", report)
        self.assertIn("No specialized components detected.", report)
        self.assertIn("No external dependencies detected.", report)
        self.assertIn("## Evidence\n\nNone", report)

    def test_workspaces_section(self) -> None:
        workspaces = [
            Workspace(
                declaration="package.json",
                ecosystem="npm",
                patterns=["packages/*"],
                packages=[
                    WorkspacePackage(
                        path="packages/ui",
                        name="@demo/ui",
                        ecosystem="npm",
                        manifest="packages/ui/package.json",
                        version="1.2.3",
                    ),
                    WorkspacePackage(
                        path="packages/empty",
                        name="demo | pipe",
                        ecosystem="npm",
                        manifest="packages/empty/package.json",
                    ),
                ],
            ),
            Workspace(
                declaration="pnpm-workspace.yaml",
                ecosystem="pnpm",
                patterns=["missing/*"],
                packages=[],
            ),
        ]

        report = format_markdown_report(
            _inventory(),
            _facts(),
            [],
            RunInstructions(install=[], build=[], run=[], test=[]),
            Architecture(directories=[], components=[], relations=[], patterns=[]),
            workspaces=workspaces,
        )

        section = report.split("## Workspaces", 1)[1].split("## Architecture", 1)[0]
        self.assertIn("### `package.json` (npm)", section)
        self.assertIn("| `packages/ui` | @demo/ui | 1.2.3 | `packages/ui/package.json` |", section)
        self.assertIn(
            "| `packages/empty` | demo \\| pipe |  | `packages/empty/package.json` |", section
        )
        self.assertIn("### `pnpm-workspace.yaml` (pnpm)", section)
        self.assertIn("No workspace packages matched the declared patterns.", section)

    def test_explanation_markdown(self) -> None:
        explanation = ExplanationResponse(
            overview="Overview text.",
            architecture="Architecture text.",
            how_to_run=["python app.py", "pip install ."],
            entry_points=["app.py: main module"],
            important_files=["pyproject.toml: manifest"],
            dependencies=["fastapi"],
            getting_started="Getting started text.",
            contribution_areas=["Add more tests"],
            caveats=["Limited evidence"],
        )

        markdown = format_explanation_markdown(explanation)

        self.assertTrue(markdown.startswith("## Why This Structure?\n\nOverview text.\n"))
        self.assertIn("### Architecture\n\nArchitecture text.", markdown)
        self.assertIn("### Getting Started\n\nGetting started text.", markdown)
        self.assertIn("### How to Run\n\n- python app.py\n- pip install .", markdown)
        self.assertIn("### Entry Points\n\n- app.py: main module", markdown)
        self.assertIn("### Important Files\n\n- pyproject.toml: manifest", markdown)
        self.assertIn("### Dependencies\n\n- fastapi", markdown)
        self.assertIn("### Potential Contribution Areas\n\n- Add more tests", markdown)
        self.assertIn("### Caveats\n\n- Limited evidence", markdown)

    def test_empty_explanation_markdown(self) -> None:
        explanation = ExplanationResponse(
            overview="",
            architecture="",
            how_to_run=[],
            entry_points=[],
            important_files=[],
            dependencies=[],
            getting_started="",
            contribution_areas=[],
            caveats=[],
        )
        self.assertEqual(format_explanation_markdown(explanation), "## Why This Structure?\n")


if __name__ == "__main__":
    unittest.main()
