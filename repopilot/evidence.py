"""Evidence pack — assembles deterministic findings into a token-efficient
representation for LLM explanations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from repopilot.metadata import extract_project_metadata
from repopilot.models import (
    Architecture,
    EntryPoint,
    ProjectMetadata,
    RepositoryEvidence,
    RepositoryFacts,
    RepositoryInventory,
    RunInstructions,
    Workspace,
)

MAX_EVIDENCE_DEPENDENCIES = 50
MAX_EVIDENCE_SOURCE_FILES = 100


def create_evidence_pack(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_instructions: RunInstructions,
    architecture: Architecture,
    *,
    metadata: ProjectMetadata | None = None,
    workspaces: list[Workspace] | None = None,
) -> RepositoryEvidence:
    repo_name = Path(inventory.root).name
    if metadata is None:
        metadata = extract_project_metadata(inventory)
    return RepositoryEvidence(
        repository_name=repo_name,
        inventory=inventory,
        facts=facts,
        entrypoints=entrypoints,
        run_instructions=run_instructions,
        architecture=architecture,
        metadata=metadata,
        workspaces=list(workspaces or []),
    )


def _append_commands(md: list[str], heading: str, instructions: list[dict[str, Any]]) -> None:
    md.append(heading)
    if not instructions:
        md.append("None")
    for instruction in instructions:
        md.append(
            f"- `{instruction.get('command')}` (Source: {instruction.get('source')}, "
            f"Confidence: {instruction.get('confidence')})"
        )


def format_evidence_markdown(pack: dict[str, Any]) -> str:
    """Format the Evidence Pack dictionary into a token-efficient Markdown string for LLMs."""
    md: list[str] = []

    # 1. Facts
    facts = pack.get("facts", {})
    md.append("## Manifests Found")
    md.append(", ".join(facts.get("manifests", [])) or "None")

    md.append("\n## Package Managers")
    md.append(", ".join(facts.get("package_managers", [])) or "None")

    md.append("\n## Frameworks & Dependencies")
    md.append(", ".join(facts.get("frameworks", [])) or "None")

    metadata = pack.get("metadata") or {}
    if isinstance(metadata, dict) and any(
        metadata.get(key)
        for key in ("name", "version", "description", "license", "homepage", "repository_url")
    ):
        md.append("\n## Project Metadata")
        for key, label in (
            ("name", "Name"),
            ("version", "Version"),
            ("description", "Description"),
            ("license", "License"),
            ("homepage", "Homepage"),
            ("repository_url", "Repository"),
        ):
            if metadata.get(key):
                md.append(f"- **{label}:** {metadata[key]}")

    deps = [d.get("name") for d in facts.get("dependencies", []) if d.get("name")]
    if len(deps) > MAX_EVIDENCE_DEPENDENCIES:
        md.append(f"\n*Dependencies (truncated {len(deps)} total):*")
        md.append(", ".join(deps[:MAX_EVIDENCE_DEPENDENCIES]) + " ...")
    else:
        md.append(f"\n*Dependencies:* {', '.join(deps) or 'None'}")

    # 2. Entry Points
    workspaces = pack.get("workspaces") or []
    if workspaces:
        md.append("\n## Workspaces Detected by Deterministic Layer")
        for workspace in workspaces:
            md.append(f"- **{workspace.get('declaration')}** ({workspace.get('ecosystem')})")
            packages = workspace.get("packages") or []
            if not packages:
                md.append("  - No packages matched declared patterns")
            for package in packages:
                version = package.get("version")
                suffix = f" {version}" if version else ""
                md.append(
                    f"  - `{package.get('path')}` — {package.get('name')}{suffix} "
                    f"({package.get('manifest')})"
                )

    md.append("\n## Entry Points Detected by Deterministic Layer")
    eps = pack.get("entrypoints", [])
    if not eps:
        md.append("None")
    else:
        for ep in eps:
            md.append(
                f"- **{ep.get('path')}** (Type: {ep.get('type')}, "
                f"Confidence: {ep.get('confidence')})"
            )
            md.append(f"  Reason: {ep.get('reason')}")

    # 3. Run Instructions
    md.append("\n## Run Instructions Detected by Deterministic Layer")
    ri = pack.get("run_instructions", {})
    _append_commands(md, "### Install Commands", ri.get("install", []))
    _append_commands(md, "### Build Commands", ri.get("build", []))
    _append_commands(md, "### Run Commands", ri.get("run", []))
    _append_commands(md, "### Test Commands", ri.get("test", []))

    # 4. Architecture
    md.append("\n## Architecture Detected by Deterministic Layer")
    arch = pack.get("architecture", {})
    patterns = arch.get("patterns", [])
    if not patterns:
        md.append("None (AMBIGUOUS)")
    else:
        for pattern in patterns:
            md.append(f"- **{pattern.get('name')}** (Confidence: {pattern.get('confidence')})")
            md.append(f"  Evidence: {', '.join(pattern.get('evidence', []))}")

    components = arch.get("components", [])
    if components:
        md.append("\n## Key Components")
        for component in components[:15]:
            md.append(
                f"- `{component.get('path')}` ({component.get('category')}, "
                f"{component.get('confidence')})"
            )

    # 5. Inventory summary
    md.append("\n## Inventory Summary")
    inv = pack.get("inventory", {})
    source_files = inv.get("source_files", [])
    if len(source_files) > MAX_EVIDENCE_SOURCE_FILES:
        md.append(f"- Total source files: {len(source_files)}")
        md.append("- Top directories containing source code:")
        dirs: dict[str, int] = {}
        for source_file in source_files:
            if "/" in source_file:
                directory = "/".join(source_file.split("/")[:-1])
                dirs[directory] = dirs.get(directory, 0) + 1
            else:
                dirs["root"] = dirs.get("root", 0) + 1
        sorted_dirs = sorted(dirs.items(), key=lambda item: (-item[1], item[0]))[:10]
        for directory, count in sorted_dirs:
            md.append(f"  - `{directory}` ({count} files)")
    else:
        md.append("- Source files:\n  - " + "\n  - ".join(source_files))

    return "\n".join(md)
