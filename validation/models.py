"""Data models for the validation framework."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ValidationResult:
    repository: str
    passed: bool
    findings: list[str] = field(default_factory=list)
    false_positives: list[str] = field(default_factory=list)
    false_negatives: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class ConfidenceAudit:
    high_correct: int = 0
    high_incorrect: int = 0
    medium_correct: int = 0
    medium_incorrect: int = 0


@dataclass
class ValidationReport:
    repositories_evaluated: int
    scanner_results: dict[str, Any] = field(default_factory=dict)
    facts_results: dict[str, Any] = field(default_factory=dict)
    entrypoints_results: dict[str, Any] = field(default_factory=dict)
    workspaces_results: dict[str, Any] = field(default_factory=dict)
    run_instructions_results: dict[str, Any] = field(default_factory=dict)
    architecture_results: dict[str, Any] = field(default_factory=dict)
    false_positives: list[str] = field(default_factory=list)
    false_negatives: list[str] = field(default_factory=list)
    confidence_audit: ConfidenceAudit = field(default_factory=ConfidenceAudit)
    findings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.false_positives and not self.false_negatives
