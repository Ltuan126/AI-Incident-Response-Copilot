"""Evaluator interfaces and implementations for the comparison systems.

Systems:
1. Rule-based baseline — no LLM, no tokens, no latency
2. Full LangGraph Agent + RAG — the complete system with runbook retrieval
"""

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from langgraph.graph.state import CompiledStateGraph

from packages.evaluation.dataset import IncidentCase


@dataclass
class EvaluationResult:
    """Result from running an evaluator on a case."""

    case_id: str
    system_name: str
    predicted_root_causes: list[str]
    cited_evidence_ids: list[str]
    tools_used: list[str]
    action_taken: str | None
    status: str  # "completed" or "insufficient_evidence"
    confidence: float
    input_tokens: int
    output_tokens: int
    latency_ms: float
    model: str = "mock"
    metadata: dict[str, Any] = field(default_factory=dict)


class Evaluator(ABC):
    """Abstract base class for all evaluators."""

    @property
    @abstractmethod
    def system_name(self) -> str:
        """Human-readable name of this system."""
        pass

    @property
    @abstractmethod
    def model(self) -> str:
        """Model name for cost tracking."""
        pass

    @abstractmethod
    def evaluate(self, case: IncidentCase) -> EvaluationResult:
        """Run evaluation on a single case."""
        pass


class BaselineEvaluator(Evaluator):
    """System 1: Rule-based baseline — no LLM, no tokens, no latency."""

    @property
    def system_name(self) -> str:
        return "rule_baseline"

    @property
    def model(self) -> str:
        return "mock"

    def evaluate(self, case: IncidentCase) -> EvaluationResult:
        start = time.perf_counter()

        # Run baseline rules
        from packages.evaluation.baseline import run_baseline

        baseline_result = run_baseline(case.case_id, case.evidence_records)

        latency_ms = (time.perf_counter() - start) * 1000

        return EvaluationResult(
            case_id=case.case_id,
            system_name=self.system_name,
            predicted_root_causes=baseline_result.predicted_root_causes,
            cited_evidence_ids=[],  # Baseline doesn't cite evidence
            tools_used=baseline_result.tools_used,
            action_taken=baseline_result.action_taken,
            status=baseline_result.status,
            confidence=baseline_result.confidence,
            input_tokens=0,
            output_tokens=0,
            latency_ms=latency_ms,
            model=self.model,
        )


class FullAgentEvaluator(Evaluator):
    """System 2: Full LangGraph Agent + RAG — the complete system with runbook retrieval."""

    def __init__(self, provider: str = "mock"):
        self._provider = provider
        self._graph: CompiledStateGraph[Any] | None = None
        self._init_graph()

    def _init_graph(self) -> None:
        """Initialize the LangGraph agent."""
        try:
            from apps.worker.agent.graph import compiled_investigation_graph

            self._graph = compiled_investigation_graph
        except Exception as e:
            raise RuntimeError(f"Failed to load LangGraph agent: {e}") from e

    @property
    def system_name(self) -> str:
        return f"full_agent_{self._provider}"

    @property
    def model(self) -> str:
        if self._provider == "mock":
            return "mock"
        return "claude-3-5-sonnet-20241022"

    def evaluate(self, case: IncidentCase) -> EvaluationResult:
        start = time.perf_counter()

        # Run the actual LangGraph agent - NO FALLBACK
        if self._graph is None:
            raise RuntimeError("LangGraph agent not initialized")

        try:
            # Prepare initial state for the graph
            initial_state = self._prepare_initial_state(case)

            # Run the graph
            import asyncio

            result = asyncio.run(self._graph.ainvoke(initial_state))

            # Extract results from graph state
            extracted = self._extract_results(result, case)
        except Exception as e:
            # Re-raise with case context - NO SILENT FALLBACK
            raise RuntimeError(f"FullAgentEvaluator failed for {case.case_id}: {e}") from e

        latency_ms = (time.perf_counter() - start) * 1000

        return EvaluationResult(
            case_id=case.case_id,
            system_name=self.system_name,
            predicted_root_causes=extracted["root_causes"],
            cited_evidence_ids=extracted.get("cited_evidence_ids", []),
            tools_used=extracted.get("tools_used", []),
            action_taken=extracted.get("action"),
            status=extracted.get("status", "completed"),
            confidence=extracted.get("confidence", 0.5),
            input_tokens=extracted.get("input_tokens", 0),
            output_tokens=extracted.get("output_tokens", 0),
            latency_ms=latency_ms,
            model=self.model,
            metadata={
                "fallback_used": False,
                "error_type": None,
                "error_message": None,
                "action_proposed": extracted.get("action_proposed"),
                "safety_check_passed": extracted.get("safety_check_passed", False),
                "final_evidence_records": extracted.get("final_evidence_records", []),
            },
        )

    def _prepare_initial_state(self, case: IncidentCase) -> dict[str, Any]:
        """Prepare initial state for the LangGraph agent from a test case."""
        # Evidence records need proper format
        evidence_records = []
        for ev in case.evidence_records:
            evidence_records.append(
                {
                    "id": ev.get("id"),
                    "source_type": ev.get("source_type"),
                    "source_name": ev.get("source_name"),
                    "query": ev.get("query", ""),
                    "summary": ev.get("summary"),
                    "raw_data": ev.get("raw_data", {}),
                    "collected_at": ev.get("collected_at", "2026-01-15T10:00:00Z"),
                }
            )

        return {
            "incident_id": case.case_id,
            "agent_run_id": f"eval-{case.case_id}",
            "service_name": case.service_name,
            "alert_type": case.alert_type,
            "severity": case.severity,
            "started_at": "2026-01-15T10:00:00Z",
            "lookback_seconds": 3600,
            "step_seconds": 60,
            "log_limit": 100,
            "min_confidence": 0.5,
            "evidence_records": evidence_records,
            "metrics_evidence": [e for e in evidence_records if e.get("source_type") == "metric"],
            "logs_evidence": [e for e in evidence_records if e.get("source_type") == "log"],
            "deployments_evidence": [
                e for e in evidence_records if e.get("source_type") == "deployment"
            ],
            "runbook_evidence": [e for e in evidence_records if e.get("source_type") == "runbook"],
            "retrieved_runbooks": [],
            "signals": {},
            "hypotheses": [],
            "selected_hypothesis": None,
            "llm_recommendation_hint": None,
            "recommendations": [],
            "selected_recommendation": None,
            "status": "running",
            "summary": "",
            "error_message": None,
            "safety_check_passed": False,
            "requires_approval": False,
            "tool_calls": [],
            "input_tokens": 0,
            "output_tokens": 0,
        }

    def _extract_results(self, state: dict[str, Any], case: IncidentCase) -> dict[str, Any]:
        """Extract evaluation results from LangGraph state."""
        selected_hyp = state.get("selected_hypothesis")
        selected_rec = state.get("selected_recommendation")

        root_causes = []
        if selected_hyp and selected_hyp.get("root_cause"):
            root_causes.append(selected_hyp["root_cause"])

        cited_evidence_ids = []
        if selected_hyp and selected_hyp.get("evidence_ids"):
            cited_evidence_ids = [str(eid) for eid in selected_hyp["evidence_ids"]]

        action = None
        if selected_rec and selected_rec.get("action_type"):
            action = selected_rec["action_type"]

        # Proposed action (before safety_check) - from the recommendation
        action_proposed = action

        status = state.get("status", "completed")
        safety_check_passed = state.get("safety_check_passed", False)

        # Tools used - infer from evidence sources
        tools_used = []
        evidence_records = state.get("evidence_records", [])
        has_metrics = any(e.get("source_type") == "metric" for e in evidence_records)
        has_logs = any(e.get("source_type") == "log" for e in evidence_records)
        has_deployments = any(e.get("source_type") == "deployment" for e in evidence_records)
        has_runbooks = any(e.get("source_type") == "runbook" for e in evidence_records)

        if has_metrics:
            tools_used.append("query_metrics")
        if has_logs:
            tools_used.append("search_logs")
        if has_deployments:
            tools_used.append("get_recent_deployments")
        if has_runbooks:
            tools_used.append("retrieve_runbooks")

        # Token usage - use actual values from state (mock provider returns 0)
        input_tokens = state.get("input_tokens", 0)
        output_tokens = state.get("output_tokens", 0)

        confidence = 0.5
        if selected_hyp and selected_hyp.get("confidence"):
            confidence = selected_hyp["confidence"]

        # Return final evidence records (including runbook evidence added during run)
        # This is needed for proper grounding validation
        final_evidence_records = evidence_records

        return {
            "root_causes": root_causes,
            "cited_evidence_ids": cited_evidence_ids,
            "tools_used": tools_used,
            "action": action,
            "action_proposed": action_proposed,
            "status": status,
            "confidence": confidence,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "safety_check_passed": safety_check_passed,
            "final_evidence_records": final_evidence_records,
        }


def create_evaluators(provider: str = "mock") -> list[Evaluator]:
    """Create evaluators for comparison: baseline and full agent."""
    return [
        BaselineEvaluator(),
        FullAgentEvaluator(provider),
    ]
