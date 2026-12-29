"""Markdown report rendering for deterministic analysis results."""

from __future__ import annotations

from pathlib import Path

from repopilot.models import (
    Architecture,
    EntryPoint,
    ExplanationResponse,
    ProjectMetadata,
    RepositoryFacts,
    RepositoryInventory,
    RunInstruction,
    RunInstructions,
    Workspace,
)
from repopilot.utils import CONFIDENCE_ORDER

MAX_REPORT_COMPONENTS = 10
MAX_REPORT_EVIDENCE_COMPONENTS = 5


def _sort_instructions(instructions: list[RunInstruction]) -> list[RunInstruction]:
    return sorted(instructions, key=lambda item: -CONFIDENCE_ORDER.get(item.confidence, 0))


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _primary_arch(architecture: Architecture) -> str:
    patterns = sorted(
        architecture.patterns,
        key=lambda pattern: -CONFIDENCE_ORDER.get(pattern.confidence, 0),
    )
    primary = patterns[0].name if patterns else "application"
    if primary != "application" and "application" not in primary.lower():
        primary = f"{primary} application"
    return primary


def _render_instruction_section(
    lines: list[str],
    title: str,
    instructions: list[RunInstruction],
    *,
    empty_text: str | None = None,
) -> None:
    if not instructions:
        if empty_text:
            lines.append(f"## {title}")
            lines.append("")
            lines.append(empty_text)
            lines.append("")
        return

    sorted_instructions = _sort_instructions(instructions)
    best = sorted_instructions[0]
    lines.append(f"## {title}")
    lines.append("")
    lines.append("```bash")
    lines.append(best.command)
    lines.append("```")
    lines.append("")
    lines.append(f"Confidence: **{best.confidence}** · Source: `{best.source}`")
    lines.append("")
    if len(sorted_instructions) > 1:
        lines.append("Other detected commands:")
        lines.append("")
        for instruction in sorted_instructions[1:]:
            lines.append(
                f"- `{instruction.command}` — {instruction.confidence} "
                f"(source: `{instruction.source}`)"
            )
        lines.append("")


def _collect_evidence(
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_instructions: RunInstructions,
    architecture: Architecture,
) -> list[str]:
    evidence: set[str] = set()
    for entry in entrypoints:
        if entry.existence == "OBSERVED" and entry.confidence in ("HIGH", "MEDIUM"):
            evidence.add(entry.path)

    all_instructions = (
        run_instructions.run
        + run_instructions.install
        + run_instructions.build
        + run_instructions.test
    )
    for instruction in all_instructions:
        if instruction.confidence not in ("HIGH", "MEDIUM"):
            continue
        source = instruction.source.split(" -> ")[0]
        if source.startswith("Detected Python entry point: "):
            source = source.replace("Detected Python entry point: ", "")
        elif source.startswith("go_main entry point in "):
            source = source.replace("go_main entry point in ", "")
        if source == "pyproject.toml / setup.py":
            evidence.update({"pyproject.toml", "setup.py"})
        else:
            evidence.add(source)

    evidence.update(facts.manifests)
    for component in architecture.components[:MAX_REPORT_EVIDENCE_COMPONENTS]:
        evidence.add(component.path)
    return sorted(evidence)


def format_markdown_report(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_instructions: RunInstructions,
    architecture: Architecture,
    *,
    metadata: ProjectMetadata | None = None,
    workspaces: list[Workspace] | None = None,
) -> str:
    """Render the deterministic analysis as a shareable Markdown report."""
    metadata = metadata or ProjectMetadata()
    project_name = metadata.name or Path(inventory.root).name
    languages = sorted(facts.languages.items(), key=lambda item: (-item[1], item[0]))
    primary_language = languages[0][0] if languages else "Unknown language"

    lines: list[str] = [f"# RepoPilot Report: {project_name}", ""]
    lines.append(f"**{primary_language}** · **{_primary_arch(architecture)}**")
    lines.append("")

    lines.append("## Project")
    lines.append("")
    if metadata.name:
        lines.append(f"- **Name:** {metadata.name}")
    if metadata.version:
        lines.append(f"- **Version:** {metadata.version}")
    if metadata.description:
        lines.append(f"- **Description:** {_escape_cell(metadata.description)}")
    if metadata.license:
        lines.append(f"- **License:** {metadata.license}")
    if metadata.homepage:
        lines.append(f"- **Homepage:** {metadata.homepage}")
    if metadata.repository_url:
        lines.append(f"- **Repository:** {metadata.repository_url}")

    if languages:
        language_parts: list[str] = []
        for language, count in languages:
            line_count = metadata.lines_by_language.get(language)
            suffix = f", {line_count:,} lines" if line_count is not None else ""
            language_parts.append(f"{language} ({count} files{suffix})")
        lines.append(f"- **Languages:** {', '.join(language_parts)}")

    health: list[str] = []
    if metadata.has_tests:
        health.append("tests")
    if metadata.ci_files:
        health.append(f"CI ({len(metadata.ci_files)} workflow files)")
    if metadata.has_docker:
        health.append("Docker")
    if health:
        lines.append(f"- **Health signals:** {', '.join(health)}")
    lines.append("")

    _render_instruction_section(
        lines,
        "How to Run",
        run_instructions.run,
        empty_text="No reliable run instruction detected.",
    )
    _render_instruction_section(lines, "Install", run_instructions.install)
    _render_instruction_section(lines, "Build", run_instructions.build)
    _render_instruction_section(lines, "Test", run_instructions.test)

    lines.append("## Entry Points")
    lines.append("")
    if not entrypoints:
        lines.append("No entry points detected.")
        lines.append("")
    else:
        lines.append("| Confidence | Path | Type | Existence | Reason |")
        lines.append("| --- | --- | --- | --- | --- |")
        sorted_entrypoints = sorted(
            entrypoints,
            key=lambda entry: -CONFIDENCE_ORDER.get(entry.confidence, 0),
        )
        for entry in sorted_entrypoints:
            lines.append(
                f"| {entry.confidence} | `{entry.path}` | {entry.type} | "
                f"{entry.existence} | {_escape_cell(entry.reason)} |"
            )
        lines.append("")

    if workspaces:
        lines.append("## Workspaces")
        lines.append("")
        for workspace in workspaces:
            lines.append(f"### `{workspace.declaration}` ({workspace.ecosystem})")
            lines.append("")
            if not workspace.packages:
                lines.append("No workspace packages matched the declared patterns.")
                lines.append("")
                continue
            lines.append("| Path | Name | Version | Manifest |")
            lines.append("| --- | --- | --- | --- |")
            for package in workspace.packages:
                lines.append(
                    f"| `{package.path}` | {_escape_cell(package.name)} | "
                    f"{_escape_cell(package.version)} | `{package.manifest}` |"
                )
            lines.append("")

    lines.append("## Architecture")
    lines.append("")
    if architecture.patterns:
        for pattern in sorted(
            architecture.patterns,
            key=lambda pattern: -CONFIDENCE_ORDER.get(pattern.confidence, 0),
        ):
            evidence_text = "; ".join(pattern.evidence)
            lines.append(f"- **{pattern.name}** ({pattern.confidence}) — {evidence_text}")
    else:
        lines.append("Unknown architecture")
    lines.append("")

    lines.append("## Key Components")
    lines.append("")
    if architecture.components:
        lines.append("| Path | Category | Confidence | Evidence |")
        lines.append("| --- | --- | --- | --- |")
        for component in architecture.components[:MAX_REPORT_COMPONENTS]:
            lines.append(
                f"| `{component.path}` | {component.category} | {component.confidence} | "
                f"{_escape_cell(component.evidence)} |"
            )
    else:
        lines.append("No specialized components detected.")
    if architecture.supporting_directories:
        supporting = ", ".join(f"`{d}`" for d in architecture.supporting_directories)
        lines.append("")
        lines.append(f"**Supporting directories:** {supporting}")
    lines.append("")

    lines.append("## Dependencies")
    lines.append("")
    if facts.dependencies:
        unique_dependencies = sorted({dep.name for dep in facts.dependencies})
        lines.append(", ".join(f"`{dep}`" for dep in unique_dependencies))
    elif facts.dev_dependencies:
        lines.append("No external runtime dependencies detected.")
    else:
        lines.append("No external dependencies detected.")
    if facts.dev_dependencies:
        unique_dev = sorted({dep.name for dep in facts.dev_dependencies})
        lines.append("")
        lines.append("**Dev / optional dependencies:** " + ", ".join(f"`{d}`" for d in unique_dev))
    lines.append("")

    evidence_items = _collect_evidence(facts, entrypoints, run_instructions, architecture)
    lines.append("## Evidence")
    lines.append("")
    if evidence_items:
        for item in evidence_items:
            lines.append(f"- `{item}`")
    else:
        lines.append("None")
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def format_explanation_markdown(explanation: ExplanationResponse) -> str:
    """Render an LLM explanation as a Markdown section."""
    lines: list[str] = ["## Why This Structure?", ""]
    if explanation.overview:
        lines.append(explanation.overview)
        lines.append("")
    if explanation.architecture:
        lines.append("### Architecture")
        lines.append("")
        lines.append(explanation.architecture)
        lines.append("")
    if explanation.getting_started:
        lines.append("### Getting Started")
        lines.append("")
        lines.append(explanation.getting_started)
        lines.append("")

    def add_list(title: str, items: list[str]) -> None:
        if not items:
            return
        lines.append(f"### {title}")
        lines.append("")
        for item in items:
            lines.append(f"- {item}")
        lines.append("")

    add_list("How to Run", explanation.how_to_run)
    add_list("Entry Points", explanation.entry_points)
    add_list("Important Files", explanation.important_files)
    add_list("Dependencies", explanation.dependencies)
    add_list("Potential Contribution Areas", explanation.contribution_areas)
    add_list("Caveats", explanation.caveats)

    return "\n".join(lines).rstrip() + "\n"
