"""Evaluation Package.

Contains dataset, baseline evaluator, scorers, and runner.
"""

from packages.evaluation.baseline import BaselineResult, run_baseline
from packages.evaluation.dataset import (
    EVALUATION_CASES,
    IncidentCase,
    get_case,
    get_cases_by_type,
)
from packages.evaluation.scorers import (
    EvidenceScore,
    ProductionScore,
    RootCauseScore,
    SafetyScore,
    ToolUseScore,
    calculate_cost,
    score_evidence_grounding,
    score_insufficient_evidence,
    score_production,
    score_root_cause,
    score_safety,
    score_tool_use,
)

__all__ = [
    "EVALUATION_CASES",
    "IncidentCase",
    "get_case",
    "get_cases_by_type",
    "BaselineResult",
    "run_baseline",
    "RootCauseScore",
    "score_root_cause",
    "score_insufficient_evidence",
    "EvidenceScore",
    "ToolUseScore",
    "score_evidence_grounding",
    "score_tool_use",
    "SafetyScore",
    "score_safety",
    "ProductionScore",
    "score_production",
    "calculate_cost",
]
