"""Generates Markdown and JSON validation reports."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from validation.models import ValidationReport


class DataclassEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return dataclasses.asdict(obj)
        return super().default(obj)


def _append_section(md: list[str], title: str, results: dict[str, Any]) -> None:
    md.append(title)
    md.append("-" * len(title))
    for repository, data in results.items():
        md.append(f"**{repository}**:")
        for key, value in data.items():
            md.append(f"- {key}: {value}")
        md.append("")


def generate_report(report: ValidationReport, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "latest.json"
    json_path.write_text(json.dumps(report, cls=DataclassEncoder, indent=2), encoding="utf-8")

    status = "PASS" if report.passed else "FAIL"
    md = [
        "RepoPilot Validation Report",
        "===========================",
        "",
        f"Status: **{status}**",
        f"Repositories evaluated: {report.repositories_evaluated}",
        f"False positives: {len(report.false_positives)}",
        f"False negatives: {len(report.false_negatives)}",
        "",
    ]

    _append_section(md, "Scanner", report.scanner_results)
    _append_section(md, "Facts", report.facts_results)
    _append_section(md, "Entry Points", report.entrypoints_results)
    _append_section(md, "Workspaces", report.workspaces_results)
    _append_section(md, "Run Instructions", report.run_instructions_results)
    _append_section(md, "Architecture", report.architecture_results)

    md.extend(["False Positives", "---------------"])
    if report.false_positives:
        md.extend(f"- {item}" for item in report.false_positives)
    else:
        md.append("None detected.")
    md.append("")

    md.extend(["False Negatives", "---------------"])
    if report.false_negatives:
        md.extend(f"- {item}" for item in report.false_negatives)
    else:
        md.append("None detected.")
    md.append("")

    md.extend(
        [
            "Confidence Audit",
            "----------------",
            f"HIGH-confidence correct: {report.confidence_audit.high_correct}",
            f"HIGH-confidence incorrect: {report.confidence_audit.high_incorrect}",
            "",
            f"MEDIUM-confidence correct: {report.confidence_audit.medium_correct}",
            f"MEDIUM-confidence incorrect: {report.confidence_audit.medium_incorrect}",
            "",
        ]
    )

    md.extend(["Overall Findings", "----------------"])
    if report.findings:
        md.extend(f"- {finding}" for finding in report.findings)
    else:
        md.append("None.")

    md_path = output_dir / "latest.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")
