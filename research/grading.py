"""Grading helpers for benchmark outputs vs. ground truth."""

from __future__ import annotations

from typing import Any

UNKNOWN_SENTINEL = "unknown"


def is_unknown(expected: Any) -> bool:
    """Return True when ground truth is marked unknown (excluded from denominator)."""
    if isinstance(expected, str):
        return expected.strip().lower() == UNKNOWN_SENTINEL
    if isinstance(expected, dict):
        answer = expected.get("answer")
        return isinstance(answer, str) and answer.strip().lower() == UNKNOWN_SENTINEL
    return False


def classify_outcome(actual: Any, expected: Any, is_correct: bool) -> str:
    """Classify a prediction against ground truth, separating abstentions from errors.

    - ``UNKNOWN``: ground truth is ``"unknown"``; excluded from accuracy denominators.
    - ``CORRECT``: prediction matches known ground truth.
    - ``ABSTAINED``: RepoPilot returned ``None`` when ground truth is known non-null.
    - ``UNVERIFIABLE``: RepoPilot made a claim when ground truth is ``None``.
    - ``CONTRADICTED``: RepoPilot made a claim that disagrees with known ground truth.
    """
    if is_unknown(expected):
        return "UNKNOWN"
    if is_correct:
        return "CORRECT"
    if actual is None:
        return "ABSTAINED"
    if expected is None:
        return "UNVERIFIABLE"
    return "CONTRADICTED"


def normalize_command(command: str | None) -> str | None:
    if not command:
        return None
    normalized = command.strip().lower()
    normalized = normalized.replace("./.", ".")
    normalized = normalized.replace(" /", " ")
    return normalized


def normalize_framework(framework: str | None) -> str | None:
    if not framework:
        return None
    return framework.strip().lower()


def match_architecture(actual: str | None, expected: str | None) -> bool:
    if actual == expected:
        return True
    if actual and expected:
        return actual.lower() in expected.lower() or expected.lower() in actual.lower()
    return False


def grade_entry_point(
    actual_entry_point: str | None,
    actual_evidence: str | None,
    expected_entry_point: str | None,
    expected_evidence: str | None,
) -> bool:
    """Return True when the predicted entry point matches the expected one."""
    del actual_evidence, expected_evidence
    if not actual_entry_point and not expected_entry_point:
        return True
    if not actual_entry_point or not expected_entry_point:
        return False
    return actual_entry_point.strip("/").lower() == expected_entry_point.strip("/").lower()


def grade_run_command(
    actual_command: str | None,
    actual_source: str | None,
    expected_command: str | None,
) -> bool:
    del actual_source
    if not actual_command and not expected_command:
        return True
    return normalize_command(actual_command) == normalize_command(expected_command)


def grade_framework(actual_framework: str | None, expected_framework: str | None) -> bool:
    if not actual_framework and not expected_framework:
        return True
    return normalize_framework(actual_framework) == normalize_framework(expected_framework)
