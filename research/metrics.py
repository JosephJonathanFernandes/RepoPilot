"""Metric helpers for the research benchmark."""

from __future__ import annotations

from typing import Any


def calculate_accuracy(actual: Any, expected: Any) -> bool:
    """Calculate strict accuracy (None matches None)."""
    if not expected:
        return actual is None
    if not actual:
        return False
    return bool(actual == expected)


def calculate_escr_ucr(
    claims: list[dict[str, Any]], expected_evidence: list[dict[str, Any]]
) -> tuple[float, float]:
    """Calculate Evidence-Supported Claim Rate and Unsupported Claim Rate."""
    del expected_evidence
    if not claims:
        return 0.0, 0.0

    supported = sum(1 for claim in claims if claim.get("supported", False))
    unsupported = len(claims) - supported
    total = supported + unsupported
    return supported / total, unsupported / total


def calculate_abstention_rate(answers: list[Any], total_questions: int) -> float:
    if not total_questions:
        return 0.0
    abstained = sum(1 for answer in answers if answer is None)
    return abstained / total_questions
