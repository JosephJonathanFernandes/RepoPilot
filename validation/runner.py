"""Runs the deterministic pipeline against synthetic repositories and evaluates it."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository
from repopilot.workspaces import detect_workspaces
from validation.models import ValidationReport
from validation.report import generate_report

LARGE_REPO_PY_FILE_LIMIT = 200


def _analyze(repo_path: Path) -> dict[str, Any]:
    inventory = scan_repository(str(repo_path))
    facts = extract_facts(inventory)
    workspaces = detect_workspaces(inventory)
    entrypoints = detect_entrypoints(inventory, facts)
    run_instructions = detect_run_instructions(inventory, facts, entrypoints)
    architecture = detect_architecture(
        inventory, facts, entrypoints, run_instructions, workspaces=workspaces
    )
    return {
        "inventory": inventory,
        "facts": facts,
        "workspaces": workspaces,
        "entrypoints": entrypoints,
        "run_instructions": run_instructions,
        "architecture": architecture,
    }


def _to_dict(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    if isinstance(value, list):
        return [_to_dict(item) for item in value]
    return value


def _check_required(
    repo_name: str,
    category: str,
    required: list[str],
    actual: set[str],
    report: ValidationReport,
) -> str:
    expected = set(required)
    missing = expected - actual
    if missing:
        report.false_negatives.append(f"[{repo_name}] Missed {category}: {sorted(missing)}")
    found = len(expected & actual)
    return f"{found}/{len(expected)}" if expected else "N/A"


def run_validation() -> ValidationReport:
    base_dir = Path(__file__).parent.resolve()
    repos_dir = base_dir / "repositories"
    expected_dir = base_dir / "expected"
    results_dir = base_dir / "results"

    if not repos_dir.exists():
        print("Run `python -m validation.setup_repos` first.")
        return ValidationReport(repositories_evaluated=0)

    report = ValidationReport(repositories_evaluated=0)

    for repo_path in sorted(p for p in repos_dir.iterdir() if p.is_dir()):
        repo_name = repo_path.name
        expected_path = expected_dir / f"{repo_name}.json"
        if not expected_path.exists():
            continue

        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        report.repositories_evaluated += 1

        result1 = _analyze(repo_path)
        result2 = _analyze(repo_path)

        # 1. Determinism test across the entire pipeline.
        snapshot1 = {key: _to_dict(value) for key, value in result1.items()}
        snapshot2 = {key: _to_dict(value) for key, value in result2.items()}
        if snapshot1 != snapshot2:
            report.findings.append(f"[{repo_name}] NON-DETERMINISTIC output detected.")

        inventory = result1["inventory"]
        facts = result1["facts"]
        workspaces = result1["workspaces"]
        entrypoints = result1["entrypoints"]
        run_instructions = result1["run_instructions"]
        architecture = result1["architecture"]

        # Scanner results.
        report.scanner_results[repo_name] = {
            "Files": len(inventory.files),
            "Directories": len(inventory.directories),
            "Source Files": len(inventory.source_files),
        }

        # Facts evaluation.
        report.facts_results[repo_name] = {}
        if "languages" in expected:
            report.facts_results[repo_name]["Languages Recall"] = _check_required(
                repo_name,
                "languages",
                expected["languages"].get("required", []),
                set(facts.languages),
                report,
            )
        if "frameworks" in expected:
            report.facts_results[repo_name]["Frameworks Recall"] = _check_required(
                repo_name,
                "frameworks",
                expected["frameworks"].get("required", []),
                set(facts.frameworks),
                report,
            )
        if "manifests" in expected:
            report.facts_results[repo_name]["Manifests Recall"] = _check_required(
                repo_name,
                "manifests",
                expected["manifests"].get("required", []),
                set(facts.manifests),
                report,
            )
        if "package_managers" in expected:
            report.facts_results[repo_name]["Package Managers Recall"] = _check_required(
                repo_name,
                "package_managers",
                expected["package_managers"].get("required", []),
                set(facts.package_managers),
                report,
            )
        if "important_files" in expected:
            report.facts_results[repo_name]["Important Files Recall"] = _check_required(
                repo_name,
                "important_files",
                expected["important_files"].get("required", []),
                set(inventory.important_files),
                report,
            )

        # Entry points evaluation.
        report.entrypoints_results[repo_name] = {}
        if "entry_points" in expected:
            required = set(expected["entry_points"].get("required", []))
            actual = {ep.path for ep in entrypoints}
            missed = required - actual
            extra = actual - required
            if missed:
                report.false_negatives.append(
                    f"[{repo_name}] Missed entry points: {sorted(missed)}"
                )
            if extra:
                report.false_positives.append(f"[{repo_name}] False entry points: {sorted(extra)}")
            report.entrypoints_results[repo_name]["Entry Points Recall"] = (
                f"{len(required - missed)}/{len(required)}" if required else "N/A"
            )

            for entry in entrypoints:
                is_correct = entry.path in required
                if is_correct and entry.confidence == "HIGH":
                    report.confidence_audit.high_correct += 1
                elif is_correct:
                    report.confidence_audit.medium_correct += 1
                elif entry.confidence == "HIGH":
                    report.confidence_audit.high_incorrect += 1
                else:
                    report.confidence_audit.medium_incorrect += 1

        # Workspace evaluation.
        report.workspaces_results[repo_name] = {}
        if "workspaces" in expected:
            required_workspaces = expected["workspaces"].get("required", [])
            actual_workspaces = {
                package.path for workspace in workspaces for package in workspace.packages
            }
            report.workspaces_results[repo_name]["Workspaces Recall"] = _check_required(
                repo_name,
                "workspaces",
                required_workspaces,
                actual_workspaces,
                report,
            )
            report.workspaces_results[repo_name]["Packages"] = sorted(actual_workspaces)

        # Run instructions evaluation.
        report.run_instructions_results[repo_name] = {}
        if "run_instructions" in expected:
            required_commands = expected["run_instructions"].get("required", [])
            actual_commands = {
                instruction.command
                for category in ("install", "build", "run", "test")
                for instruction in getattr(run_instructions, category)
            }
            report.run_instructions_results[repo_name]["Run Instructions Recall"] = _check_required(
                repo_name,
                "run instructions",
                required_commands,
                actual_commands,
                report,
            )
            report.run_instructions_results[repo_name]["Commands Found"] = sorted(actual_commands)

        # Architecture evaluation.
        report.architecture_results[repo_name] = {}
        if "architecture_patterns" in expected:
            required_patterns = set(expected["architecture_patterns"].get("required", []))
            actual_patterns = {pattern.name for pattern in architecture.patterns}
            missed_patterns = required_patterns - actual_patterns
            if missed_patterns:
                report.false_negatives.append(
                    f"[{repo_name}] Missed architecture patterns: {sorted(missed_patterns)}"
                )
            report.architecture_results[repo_name]["Patterns Recall"] = (
                f"{len(required_patterns - missed_patterns)}/{len(required_patterns)}"
                if required_patterns
                else "N/A"
            )

            for pattern in architecture.patterns:
                if pattern.name in required_patterns:
                    if pattern.confidence == "HIGH":
                        report.confidence_audit.high_correct += 1
                    else:
                        report.confidence_audit.medium_correct += 1
                else:
                    report.false_positives.append(
                        f"[{repo_name}] False architecture pattern: {pattern.name}"
                    )
                    if pattern.confidence == "HIGH":
                        report.confidence_audit.high_incorrect += 1
                    else:
                        report.confidence_audit.medium_incorrect += 1

        # Large repo specific checks.
        if repo_name == "large_repo":
            if inventory.file_statistics.get(".py", 0) > LARGE_REPO_PY_FILE_LIMIT:
                report.findings.append(
                    f"[{repo_name}] Scanner failed to ignore node_modules properly."
                )
            else:
                report.findings.append(
                    f"[{repo_name}] Scanner successfully ignored large directories."
                )
            if any(
                "node_modules" in file.path or file.path.startswith(".venv")
                for file in inventory.files
            ):
                report.findings.append(
                    f"[{repo_name}] Ignored directory contents leaked into inventory."
                )

    generate_report(report, results_dir)
    print(f"Validation complete. Report saved to {results_dir / 'latest.md'}")
    return report


if __name__ == "__main__":
    result = run_validation()
    if result.repositories_evaluated and not result.passed:
        raise SystemExit(1)
