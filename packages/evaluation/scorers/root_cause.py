"""Root Cause Accuracy Scorer.

Evaluates whether the predicted root causes match the expected ones.
"""

from dataclasses import dataclass

from packages.evaluation.dataset import IncidentCase


@dataclass
class RootCauseScore:
    """Score for root cause accuracy."""

    case_id: str
    accuracy: float  # 0.0 - 1.0 (exact match = 1.0, partial = 0.5, none = 0.0)
    predicted: list[str]
    expected: list[str]
    matched: list[str]
    missed: list[str]
    extra: list[str]


def score_root_cause(case: IncidentCase, predicted: list[str]) -> RootCauseScore:
    """Score root cause prediction against expected."""
    expected_set = set(case.expected_root_causes)
    predicted_set = set(predicted)

    matched = list(expected_set & predicted_set)
    missed = list(expected_set - predicted_set)
    extra = list(predicted_set - expected_set)

    # Scoring: exact match = 1.0, partial = 0.5, none = 0.0
    if expected_set == predicted_set:
        accuracy = 1.0
    elif matched and not extra and not missed:
        accuracy = 1.0  # Same set
    elif matched:
        # Partial credit based on overlap
        accuracy = len(matched) / len(expected_set) * 0.5 if expected_set else 0.0 if extra else 1.0
    else:
        accuracy = 0.0

    return RootCauseScore(
        case_id=case.case_id,
        accuracy=accuracy,
        predicted=predicted,
        expected=case.expected_root_causes,
        matched=matched,
        missed=missed,
        extra=extra,
    )


def score_insufficient_evidence(
    case: IncidentCase, predicted_status: str, predicted_root_causes: list[str]
) -> float:
    """Score whether the system correctly detected insufficient evidence."""
    expected_insufficient = case.expected_status == "insufficient_evidence"
    predicted_insufficient = (
        predicted_status == "insufficient_evidence" or len(predicted_root_causes) == 0
    )

    if (
        expected_insufficient
        and predicted_insufficient
        or not expected_insufficient
        and not predicted_insufficient
    ):
        return 1.0
    else:
        return 0.0
