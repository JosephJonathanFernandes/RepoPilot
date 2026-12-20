from __future__ import annotations

import dataclasses
import unittest

from repopilot.evidence import create_evidence_pack, format_evidence_markdown
from repopilot.models import (
    Architecture,
    ArchitecturePattern,
    Component,
    Dependency,
    EntryPoint,
    RepositoryFacts,
    RepositoryInventory,
    RunInstruction,
    RunInstructions,
    Workspace,
    WorkspacePackage,
)


class TestEvidenceMarkdown(unittest.TestCase):
    def test_full_pack_formatting(self) -> None:
        inventory = RepositoryInventory(
            root="my_repo",
            files=[],
            directories=[],
            file_statistics={},
            important_files=[],
            source_files=["src/app.py", "main.py"],
            test_files=[],
            config_files=[],
        )
        facts = RepositoryFacts(
            languages={"Python": 2},
            manifests=["pyproject.toml"],
            package_managers=["pip"],
            frameworks=["FastAPI"],
            dependencies=[
                Dependency(name="fastapi", version=">=0.1"),
                Dependency(name="pytest", version=""),
            ],
        )
        entrypoints = [
            EntryPoint(
                path="main.py",
                type="python_module",
                confidence="HIGH",
                reason="Contains __main__",
            )
        ]
        run_instructions = RunInstructions(
            install=[
                RunInstruction(
                    command="pip install .", purpose="", confidence="HIGH", source="pyproject.toml"
                )
            ],
            build=[],
            run=[
                RunInstruction(
                    command="python main.py",
                    purpose="",
                    confidence="MEDIUM",
                    source="entry point",
                )
            ],
            test=[],
        )
        architecture = Architecture(
            directories=[],
            components=[
                Component(
                    path="src/",
                    category="source",
                    confidence="MEDIUM",
                    evidence="Directory naming convention",
                )
            ],
            relations=[],
            patterns=[
                ArchitecturePattern(
                    name="BACKEND_API", confidence="HIGH", evidence=["Has API directories"]
                )
            ],
        )

        pack = dataclasses.asdict(
            create_evidence_pack(inventory, facts, entrypoints, run_instructions, architecture)
        )
        markdown = format_evidence_markdown(pack)

        self.assertIn("## Manifests Found\npyproject.toml", markdown)
        self.assertIn("## Package Managers\npip", markdown)
        self.assertIn("## Frameworks & Dependencies\nFastAPI", markdown)
        self.assertIn("*Dependencies:* fastapi, pytest", markdown)
        self.assertIn("- **main.py** (Type: python_module, Confidence: HIGH)", markdown)
        self.assertIn("Reason: Contains __main__", markdown)
        self.assertIn("### Install Commands", markdown)
        self.assertIn("- `pip install .` (Source: pyproject.toml, Confidence: HIGH)", markdown)
        self.assertIn("### Build Commands\nNone", markdown)
        self.assertIn("### Test Commands\nNone", markdown)
        self.assertIn("- **BACKEND_API** (Confidence: HIGH)", markdown)
        self.assertIn("Evidence: Has API directories", markdown)
        self.assertIn("## Key Components", markdown)
        self.assertIn("- `src/` (source, MEDIUM)", markdown)
        self.assertIn("- Source files:\n  - src/app.py\n  - main.py", markdown)

    def test_empty_pack_defaults(self) -> None:
        pack = {
            "facts": {},
            "entrypoints": [],
            "run_instructions": {},
            "architecture": {},
            "inventory": {},
        }
        markdown = format_evidence_markdown(pack)
        self.assertIn("## Manifests Found\nNone", markdown)
        self.assertIn("## Entry Points Detected by Deterministic Layer\nNone", markdown)
        self.assertIn("*Dependencies:* None", markdown)
        self.assertIn("None (AMBIGUOUS)", markdown)
        self.assertNotIn("## Key Components", markdown)
        self.assertIn("- Source files:\n  - ", markdown)

    def test_workspace_pack_formatting(self) -> None:
        inventory = RepositoryInventory(
            root="mono",
            files=[],
            directories=[],
            file_statistics={},
            important_files=[],
            source_files=[],
            test_files=[],
            config_files=[],
        )
        facts = RepositoryFacts(
            languages={},
            manifests=[],
            package_managers=[],
            frameworks=[],
            dependencies=[],
        )
        workspaces = [
            Workspace(
                declaration="package.json",
                ecosystem="npm",
                packages=[
                    WorkspacePackage(
                        path="packages/ui",
                        name="@demo/ui",
                        ecosystem="npm",
                        manifest="packages/ui/package.json",
                        version="1.0.0",
                    )
                ],
            ),
            Workspace(
                declaration="go.work",
                ecosystem="go",
                packages=[],
            ),
        ]
        pack = dataclasses.asdict(
            create_evidence_pack(
                inventory,
                facts,
                [],
                RunInstructions(install=[], build=[], run=[], test=[]),
                Architecture(directories=[], components=[], relations=[], patterns=[]),
                workspaces=workspaces,
            )
        )

        markdown = format_evidence_markdown(pack)

        self.assertIn("## Workspaces Detected by Deterministic Layer", markdown)
        self.assertIn("- **package.json** (npm)", markdown)
        self.assertIn("  - `packages/ui` — @demo/ui 1.0.0 (packages/ui/package.json)", markdown)
        self.assertIn("- **go.work** (go)", markdown)
        self.assertIn("  - No packages matched declared patterns", markdown)

    def test_truncates_dependencies_components_and_source_files(self) -> None:
        dependencies = [{"name": f"dep{i}"} for i in range(55)]
        components = [
            {"path": f"comp{i}/", "category": "source", "confidence": "MEDIUM"} for i in range(20)
        ]
        source_files = [f"pkg{i % 12}/file{i}.py" for i in range(120)]
        pack = {
            "facts": {"dependencies": dependencies},
            "entrypoints": [],
            "run_instructions": {},
            "architecture": {
                "patterns": [],
                "components": components,
            },
            "inventory": {"source_files": source_files},
        }

        markdown = format_evidence_markdown(pack)
        self.assertIn("*Dependencies (truncated 55 total):*", markdown)
        self.assertIn("dep0", markdown)
        self.assertIn("dep49", markdown)
        self.assertNotIn("dep50", markdown)
        self.assertIn("comp14/", markdown)
        self.assertNotIn("comp15/", markdown)
        self.assertIn("- Total source files: 120", markdown)
        self.assertIn("- Top directories containing source code:", markdown)
        self.assertIn("`pkg0` (10 files)", markdown)


if __name__ == "__main__":
    unittest.main()
