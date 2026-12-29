"""Command-line interface for RepoPilot."""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from repopilot import __version__
from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.evidence import create_evidence_pack
from repopilot.facts import extract_facts
from repopilot.llm import GeminiProvider, generate_explanation
from repopilot.metadata import extract_project_metadata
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
from repopilot.report import format_explanation_markdown, format_markdown_report
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository
from repopilot.utils import CONFIDENCE_ORDER, setup_logging
from repopilot.workspaces import detect_workspaces

logger = logging.getLogger("repopilot")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repopilot",
        description="RepoPilot — deterministic repository intelligence engine.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Path to the repository (default: current directory)",
    )
    parser.add_argument("--version", action="version", version=f"RepoPilot {__version__}")
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Generate an LLM-powered explanation (requires GEMINI_API_KEY)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results in JSON format (alias for --format json)",
    )
    parser.add_argument(
        "--format",
        choices=("human", "json", "markdown"),
        default=None,
        help="Output format: human (default), json, or markdown",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="Write output to a file instead of stdout",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress informational log messages",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug-level logging",
    )
    return parser


def _build_explanation(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_instructions: RunInstructions,
    architecture: Architecture,
    *,
    workspaces: list[Workspace] | None = None,
) -> ExplanationResponse:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    metadata = extract_project_metadata(inventory)
    evidence_pack = create_evidence_pack(
        inventory,
        facts,
        entrypoints,
        run_instructions,
        architecture,
        metadata=metadata,
        workspaces=workspaces,
    )
    provider = GeminiProvider(api_key=api_key)
    return generate_explanation(evidence_pack, provider)


def _sorted_instructions(instructions: list[RunInstruction]) -> list[RunInstruction]:
    # Stable sort preserves discovery priority (README before manifests) within a confidence tier.
    return sorted(
        instructions,
        key=lambda item: -CONFIDENCE_ORDER.get(item.confidence, 0),
    )


def analyze(
    path: str | Path,
    explain: bool = False,
    as_json: bool = False,
    output_format: str | None = None,
) -> dict[str, Any] | str:
    """Run the full deterministic pipeline and return a serializable result."""
    try:
        inventory = scan_repository(str(path))
    except Exception as exc:
        logger.error("Error scanning repository: %s", exc)
        raise

    fmt = output_format or ("json" if as_json else "human")
    if fmt not in ("human", "json", "markdown"):
        raise ValueError(f"Unsupported output format: {fmt}")

    facts = extract_facts(inventory)
    metadata = extract_project_metadata(inventory)
    workspaces = detect_workspaces(inventory)
    entrypoints = detect_entrypoints(inventory, facts, metadata=metadata)
    run_instructions = detect_run_instructions(inventory, facts, entrypoints)
    architecture = detect_architecture(
        inventory, facts, entrypoints, run_instructions, workspaces=workspaces
    )

    if fmt == "json":
        payload: dict[str, Any] = {
            "inventory": dataclasses.asdict(inventory),
            "facts": dataclasses.asdict(facts),
            "metadata": dataclasses.asdict(metadata),
            "workspaces": [dataclasses.asdict(workspace) for workspace in workspaces],
            "entrypoints": [dataclasses.asdict(e) for e in entrypoints],
            "run_instructions": dataclasses.asdict(run_instructions),
            "architecture": dataclasses.asdict(architecture),
        }
        if explain:
            try:
                explanation = _build_explanation(
                    inventory,
                    facts,
                    entrypoints,
                    run_instructions,
                    architecture,
                    workspaces=workspaces,
                )
                payload["explanation"] = dataclasses.asdict(explanation)
            except Exception as exc:  # noqa: BLE001
                payload["explanation"] = {"error": str(exc)}
        return payload

    if fmt == "markdown":
        report = format_markdown_report(
            inventory,
            facts,
            entrypoints,
            run_instructions,
            architecture,
            metadata=metadata,
            workspaces=workspaces,
        )
        if explain:
            try:
                explanation = _build_explanation(
                    inventory,
                    facts,
                    entrypoints,
                    run_instructions,
                    architecture,
                    workspaces=workspaces,
                )
            except Exception as exc:  # noqa: BLE001
                error = "\n".join(f"> {line}" if line else ">" for line in str(exc).split("\n"))
                report += f"\n## Why This Structure?\n\nLLM explanation unavailable:\n\n{error}\n"
            else:
                report += "\n" + format_explanation_markdown(explanation)
        return report

    return _format_human(
        inventory,
        facts,
        entrypoints,
        run_instructions,
        architecture,
        explain=explain,
        metadata=metadata,
        workspaces=workspaces,
    )


def _render_instruction_section(
    lines: list[str], title: str, instructions: list[RunInstruction]
) -> None:
    if not instructions:
        return
    sorted_instructions = _sorted_instructions(instructions)
    best = sorted_instructions[0]
    lines.append(title)
    lines.append(f"  {best.command}")
    lines.append(f"  Confidence: {best.confidence}")
    lines.append("")


def _format_explanation(explanation: ExplanationResponse) -> list[str]:
    blocks: list[str] = []
    if explanation.overview:
        blocks.append(explanation.overview)
    if explanation.architecture:
        blocks.append(f"Architecture:\n{explanation.architecture}")
    if explanation.getting_started:
        blocks.append(f"Getting Started:\n{explanation.getting_started}")

    def add_list(title: str, items: list[str]) -> None:
        if items:
            blocks.append(title + ":\n" + "\n".join(f"- {item}" for item in items))

    add_list("How to Run", explanation.how_to_run)
    add_list("Entry Points", explanation.entry_points)
    add_list("Important Files", explanation.important_files)
    add_list("Dependencies", explanation.dependencies)
    add_list("Potential Contribution Areas", explanation.contribution_areas)
    add_list("Caveats", explanation.caveats)

    if not blocks:
        return ["  No explanation generated."]

    combined_text = "\n\n".join(blocks)
    return ["  " + line if line else "" for line in combined_text.split("\n")]


def _format_human(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_instructions: RunInstructions,
    architecture: Architecture,
    *,
    explain: bool = False,
    metadata: ProjectMetadata | None = None,
    workspaces: list[Workspace] | None = None,
) -> str:
    lines: list[str] = []

    lines.append("RepoPilot")
    lines.append("-" * 40)
    lines.append("")

    # --- Project ---
    languages = sorted(facts.languages.items(), key=lambda item: (-item[1], item[0]))
    primary_lang = languages[0][0] if languages else "Unknown language"

    patterns = sorted(
        architecture.patterns,
        key=lambda pattern: -CONFIDENCE_ORDER.get(pattern.confidence, 0),
    )
    primary_arch = patterns[0].name if patterns else "application"
    if primary_arch != "application" and "application" not in primary_arch.lower():
        primary_arch = f"{primary_arch} application"

    lines.append("PROJECT")
    lines.append(f"  {primary_lang} {primary_arch}")
    if metadata is not None:
        if metadata.name:
            lines.append(f"  Name: {metadata.name}")
        if metadata.version:
            lines.append(f"  Version: {metadata.version}")
        if metadata.description:
            description = " ".join(metadata.description.split())
            lines.append(f"  Description: {description}")
        if metadata.license:
            lines.append(f"  License: {metadata.license}")
        if metadata.homepage:
            lines.append(f"  Homepage: {metadata.homepage}")
        if metadata.repository_url:
            lines.append(f"  Repository: {metadata.repository_url}")
        if metadata.lines_by_language:
            line_parts = ", ".join(
                f"{language}: {count:,}" for language, count in metadata.lines_by_language.items()
            )
            lines.append(f"  Lines by language: {line_parts}")
        health_signals: list[str] = []
        if metadata.has_tests:
            health_signals.append("tests")
        if metadata.ci_files:
            health_signals.append(f"CI ({len(metadata.ci_files)} files)")
        if metadata.has_docker:
            health_signals.append("Docker")
        if health_signals:
            lines.append(f"  Health signals: {', '.join(health_signals)}")
    lines.append("")

    # --- How to run ---
    lines.append("HOW TO RUN")
    run_insts = _sorted_instructions(run_instructions.run)
    if run_insts:
        best_run = run_insts[0]
        lines.append(f"  {best_run.command}")
        lines.append(f"  Confidence: {best_run.confidence}")
    else:
        lines.append("  No reliable run instruction detected.")
    lines.append("")

    # --- Install ---
    _render_instruction_section(lines, "INSTALL", run_instructions.install)
    _render_instruction_section(lines, "BUILD", run_instructions.build)
    _render_instruction_section(lines, "TEST", run_instructions.test)

    # --- Entry points ---
    lines.append("ENTRY POINTS")
    valid_entrypoints = [
        ep for ep in entrypoints if getattr(ep, "existence", "OBSERVED") == "OBSERVED"
    ]
    if not valid_entrypoints:
        lines.append("  No observed entry points detected.")
    else:
        lines.append("")
        sorted_eps = sorted(
            valid_entrypoints,
            key=lambda ep: -CONFIDENCE_ORDER.get(ep.confidence, 0),
        )
        for ep in sorted_eps:
            lines.append(f"  {ep.confidence:<6} {ep.path}")
            lines.append(f"         {ep.reason}")
            lines.append("")

    # --- Workspaces ---
    if workspaces:
        lines.append("WORKSPACES")
        for workspace in workspaces:
            lines.append(f"  {workspace.declaration} ({workspace.ecosystem})")
            if not workspace.packages:
                lines.append("    No packages matched declared patterns.")
            for package in workspace.packages:
                version = f" {package.version}" if package.version else ""
                lines.append(f"    {package.path} ({package.name}{version})")
        lines.append("")

    # --- Architecture ---
    lines.append("ARCHITECTURE")
    if patterns:
        for pattern in patterns:
            lines.append(f"  {pattern.name} ({pattern.confidence})")
    else:
        lines.append("  Unknown architecture")
    lines.append("")

    # --- Key components ---
    lines.append("KEY COMPONENTS")
    if architecture.components:
        for component in architecture.components[:10]:
            lines.append(f"  {component.path}")
    else:
        lines.append("  No specialized components detected.")
    if architecture.supporting_directories:
        lines.append(f"  Supporting directories: {', '.join(architecture.supporting_directories)}")
    lines.append("")

    # --- Dependencies ---
    lines.append("DEPENDENCIES")
    if facts.dependencies:
        unique_deps = sorted({dep.name for dep in facts.dependencies})
        for dep in unique_deps:
            lines.append(f"  {dep}")
    elif facts.dev_dependencies:
        lines.append("  No external runtime dependencies detected.")
    else:
        lines.append("  No external dependencies detected.")
    if facts.dev_dependencies:
        unique_dev_deps = sorted({dep.name for dep in facts.dev_dependencies})
        lines.append(f"  Dev/optional: {', '.join(unique_dev_deps)}")
    lines.append("")

    # --- Evidence ---
    lines.append("EVIDENCE")
    evidence_set: set[str] = set()
    for ep in valid_entrypoints:
        if ep.confidence in ("HIGH", "MEDIUM"):
            evidence_set.add(ep.path)

    all_instructions = (
        run_instructions.run
        + run_instructions.install
        + run_instructions.build
        + run_instructions.test
    )
    for instruction in all_instructions:
        if instruction.confidence in ("HIGH", "MEDIUM"):
            src = instruction.source
            if " -> " in src:
                src = src.split(" -> ")[0]
            if src.startswith("Detected Python entry point: "):
                src = src.replace("Detected Python entry point: ", "")
            elif src.startswith("go_main entry point in "):
                src = src.replace("go_main entry point in ", "")
            evidence_set.add(src)

    for manifest in facts.manifests:
        evidence_set.add(manifest)

    for component in architecture.components[:5]:
        evidence_set.add(component.path)

    clean_evidence: set[str] = set()
    for item in evidence_set:
        if item == "pyproject.toml / setup.py":
            clean_evidence.add("pyproject.toml")
            clean_evidence.add("setup.py")
        else:
            clean_evidence.add(item)

    if clean_evidence:
        for item in sorted(clean_evidence):
            lines.append(f"  {item}")
    else:
        lines.append("  None")
    lines.append("")

    # --- LLM explanation ---
    if explain:
        lines.append("WHY THIS STRUCTURE?")
        lines.append("")
        try:
            explanation = _build_explanation(
                inventory,
                facts,
                entrypoints,
                run_instructions,
                architecture,
                workspaces=workspaces,
            )
        except Exception as exc:  # noqa: BLE001
            lines.append("  LLM explanation unavailable:")
            indented_error = "\n".join("  " + line if line else "" for line in str(exc).split("\n"))
            lines.append(indented_error)
        else:
            lines.extend(_format_explanation(explanation))
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.quiet:
        setup_logging(verbose=False)
        logger.setLevel(logging.ERROR)
    elif args.verbose:
        setup_logging(verbose=True)
        logger.setLevel(logging.DEBUG)
    else:
        setup_logging(verbose=False)
        logger.setLevel(logging.INFO)

    load_dotenv()  # Load GEMINI_API_KEY from .env if present

    if args.json and args.format not in (None, "json"):
        print("Error: --json cannot be combined with --format markdown/human.", file=sys.stderr)
        return 2
    if args.json:
        args.format = "json"

    target_path = Path(args.path)
    if not target_path.exists() or not target_path.is_dir():
        if not target_path.exists():
            message = f"Error: Directory '{args.path}' does not exist."
        else:
            message = f"Error: '{args.path}' is not a directory."
        print(message, file=sys.stderr)
        return 1

    try:
        result = analyze(
            target_path,
            explain=args.explain,
            as_json=args.json,
            output_format=args.format,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Error analyzing repository: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        if not isinstance(result, dict):
            print("Error producing JSON output.", file=sys.stderr)
            return 1
        output_text = json.dumps(result, indent=2)
    else:
        output_text = str(result)

    if args.output:
        try:
            Path(args.output).write_text(output_text, encoding="utf-8")
            logger.info("Output written to %s", args.output)
        except OSError as exc:
            print(f"Error writing output file: {exc}", file=sys.stderr)
            return 1
    else:
        print(output_text)

    return 0


if __name__ == "__main__":
    sys.exit(main())
