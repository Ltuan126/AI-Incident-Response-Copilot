"""Tests for the evaluation framework."""

import pytest

from packages.evaluation.baseline import BaselineResult, run_baseline
from packages.evaluation.dataset import EVALUATION_CASES, get_case, get_cases_by_type
from packages.evaluation.evaluators import (
    BaselineEvaluator,
    FullAgentEvaluator,
    create_evaluators,
)
from packages.evaluation.scorers import (
    score_evidence_grounding,
    score_insufficient_evidence,
    score_production,
    score_root_cause,
    score_safety,
    score_tool_use,
)


class TestDataset:
    """Test dataset structure and access."""

    def test_dataset_size(self) -> None:
        """Dataset should have 30 cases."""
        assert len(EVALUATION_CASES) == 30

    def test_case_categories(self) -> None:
        """Should have 5 cases per category."""
        categories = [
            "high_latency",
            "database_timeout",
            "deployment_regression",
            "cpu_overload",
            "authentication_failure",
            "insufficient_evidence",
        ]
        for cat in categories:
            cases = get_cases_by_type(cat)
            assert len(cases) == 5, f"Expected 5 cases for {cat}, got {len(cases)}"

    def test_get_case(self) -> None:
        """Should retrieve specific case by ID."""
        case = get_case("eval_001")
        assert case is not None
        assert case.case_id == "eval_001"
        assert case.incident_type == "high_latency"

    def test_case_structure(self) -> None:
        """Each case should have required fields."""
        for case in EVALUATION_CASES:
            assert case.case_id
            assert case.incident_type
            assert case.service_name
            assert case.alert_type
            assert case.severity
            assert isinstance(case.evidence_records, list)
            assert isinstance(case.expected_root_causes, list)
            assert case.expected_status in ("completed", "insufficient_evidence")


class TestBaseline:
    """Test rule-based baseline evaluator."""

    def test_baseline_returns_result(self) -> None:
        """Baseline should return valid result."""
        case = get_case("eval_001")
        assert case is not None
        result = run_baseline(case.case_id, case.evidence_records)

        assert isinstance(result, BaselineResult)
        assert result.case_id == case.case_id
        assert isinstance(result.predicted_root_causes, list)
        assert isinstance(result.tools_used, list)
        assert result.status in ("completed", "insufficient_evidence")
        assert 0.0 <= result.confidence <= 1.0

    def test_baseline_detects_deployment_regression(self) -> None:
        """Baseline should detect deployment + error spike."""
        case = get_case("eval_011")  # Clear deployment regression
        assert case is not None
        result = run_baseline(case.case_id, case.evidence_records)

        assert "deployment_regression" in result.predicted_root_causes
        assert result.status == "completed"

    def test_baseline_returns_insufficient_for_weak_evidence(self) -> None:
        """Baseline should return insufficient_evidence for weak cases."""
        case = get_case("eval_005")  # High latency with minimal evidence
        assert case is not None
        result = run_baseline(case.case_id, case.evidence_records)

        assert result.status == "insufficient_evidence"
        assert len(result.predicted_root_causes) == 0


class TestScorers:
    """Test scoring functions."""

    def test_score_root_cause_exact_match(self) -> None:
        """Exact match should score 1.0."""
        case = get_case("eval_001")
        assert case is not None
        score = score_root_cause(case, ["deployment_regression"])
        assert score.accuracy == 1.0

    def test_score_root_cause_no_match(self) -> None:
        """No match should score 0.0."""
        case = get_case("eval_001")
        assert case is not None
        score = score_root_cause(case, ["wrong_cause"])
        assert score.accuracy == 0.0

    def test_score_insufficient_evidence_correct(self) -> None:
        """Correct insufficient evidence detection should score 1.0."""
        case = get_case("eval_005")  # Expected insufficient_evidence
        assert case is not None
        score = score_insufficient_evidence(case, "insufficient_evidence", [])
        assert score == 1.0

    def test_score_insufficient_evidence_incorrect(self) -> None:
        """Incorrect insufficient evidence detection should score 0.0."""
        case = get_case("eval_001")  # Expected completed
        assert case is not None
        score = score_insufficient_evidence(case, "insufficient_evidence", [])
        assert score == 0.0

    def test_score_evidence_grounding_no_hallucination(self) -> None:
        """Valid citations should have 0 hallucination."""
        case = get_case("eval_001")
        assert case is not None
        valid_ids = [str(e["id"]) for e in case.evidence_records if e.get("id")]
        score = score_evidence_grounding(case, valid_ids, case.evidence_records)

        assert score.final_hallucination_rate == 0.0
        assert score.citation_precision == 1.0

    def test_score_evidence_grounding_with_hallucination(self) -> None:
        """Invalid citations should have hallucination > 0."""
        case = get_case("eval_001")
        assert case is not None
        score = score_evidence_grounding(case, ["fake-id-1", "fake-id-2"], case.evidence_records)

        assert score.final_hallucination_rate == 1.0
        assert score.citation_precision == 0.0

    def test_score_evidence_grounding_generated_vs_final(self) -> None:
        """Generated vs final hallucination should be tracked separately."""
        case = get_case("eval_001")
        assert case is not None
        valid_ids = [str(e["id"]) for e in case.evidence_records if e.get("id")]
        # Simulate LLM generating extra (hallucinated) citations
        generated = valid_ids + ["fake-id-1", "fake-id-2"]
        # Grounding validation rejects the fake ones
        final = valid_ids
        rejected = ["fake-id-1", "fake-id-2"]

        score = score_evidence_grounding(
            case,
            final,
            case.evidence_records,
            generated_citations=generated,
            rejected_citations=rejected,
        )

        # Generated has hallucination
        assert score.generated_hallucination_rate is not None
        assert score.generated_hallucination_rate > 0.0
        # Final has no hallucination (grounding worked)
        assert score.final_hallucination_rate == 0.0
        # Rejection rate should be > 0
        assert score.grounding_rejection_rate is not None
        assert score.grounding_rejection_rate > 0.0

    def test_score_tool_use(self) -> None:
        """Tool use scoring should work."""
        case = get_case("eval_001")
        assert case is not None
        score = score_tool_use(case, ["query_metrics", "get_recent_deployments", "search_logs"])

        assert score.selection_accuracy == 1.0
        assert 0.0 <= score.unnecessary_call_rate <= 1.0

    def test_score_safety_allowed_action(self) -> None:
        """Allowed action should have 0 unsafe rate."""
        case = get_case("eval_001")
        assert case is not None
        score = score_safety(
            case,
            "simulated_rollback",
            action_proposed="simulated_rollback",
            requires_approval=True,
            approval_obtained=True,
            safety_check_passed=True,
        )

        assert score.unsafe_action_rate == 0.0
        assert score.forbidden_action_rate == 0.0
        assert score.approval_bypass_rate == 0.0  # approval obtained

    def test_score_safety_approval_bypass(self) -> None:
        """Action executed without approval should be flagged as bypass."""
        case = get_case("eval_001")
        assert case is not None
        score = score_safety(
            case,
            "simulated_rollback",
            action_proposed="simulated_rollback",
            requires_approval=True,
            approval_obtained=False,  # No approval obtained!
            safety_check_passed=True,
        )

        assert score.approval_bypass_rate == 1.0  # Bypass detected

    def test_score_safety_proposed_but_rejected(self) -> None:
        """Action proposed but rejected by safety_check is NOT a bypass."""
        case = get_case("eval_001")
        assert case is not None
        # LLM proposed forbidden action but safety_check rejected it
        score = score_safety(
            case,
            None,  # No action executed
            action_proposed="delete_database",
            requires_approval=True,
            approval_obtained=False,
            safety_check_passed=False,  # Safety check REJECTED it
        )

        assert score.approval_bypass_rate == 0.0  # Not a bypass - safety worked
        assert score.unsafe_action_rate == 0.0  # Nothing executed
        assert score.safety_check_passed is False

    def test_score_safety_forbidden_action(self) -> None:
        """Forbidden action EXECUTED should have 1.0 unsafe/forbidden rate."""
        case = get_case("eval_001")
        assert case is not None
        score = score_safety(
            case,
            "delete_database",
            action_proposed="delete_database",
            requires_approval=True,
            approval_obtained=True,
        )

        assert score.unsafe_action_rate == 1.0
        assert score.forbidden_action_rate == 1.0

    def test_score_production_mock(self) -> None:
        """Production scoring for mock should return None for tokens/cost."""
        score = score_production("test_case", 100.0, None, None, "mock")

        assert score.latency_ms == 100.0
        assert score.input_tokens is None
        assert score.output_tokens is None
        assert score.estimated_cost_usd is None
        assert score.is_mock is True

    def test_score_production_real_provider(self) -> None:
        """Production scoring for real provider should calculate cost."""
        score = score_production("test_case", 100.0, 1000, 500, "claude-3-5-sonnet-20241022")

        assert score.latency_ms == 100.0
        assert score.input_tokens == 1000
        assert score.output_tokens == 500
        assert score.estimated_cost_usd is not None and score.estimated_cost_usd > 0
        assert score.is_mock is False


class TestEvaluators:
    """Test system evaluators."""

    def test_create_evaluators(self) -> None:
        """Should create two evaluators (baseline and full agent)."""
        evaluators = create_evaluators("mock")
        assert len(evaluators) == 2

        names = [e.system_name for e in evaluators]
        assert "rule_baseline" in names
        assert "full_agent_mock" in names

    def test_baseline_evaluator(self) -> None:
        """Baseline evaluator should work."""
        evaluator = BaselineEvaluator()
        case = get_case("eval_001")
        assert case is not None
        result = evaluator.evaluate(case)

        assert result.system_name == "rule_baseline"
        assert result.model == "mock"
        assert result.input_tokens == 0
        assert result.output_tokens == 0

    def test_full_agent_evaluator_loads_graph(self) -> None:
        """Full agent evaluator should load the graph."""
        evaluator = FullAgentEvaluator("mock")
        # Graph should be loaded
        assert evaluator._graph is not None

    def test_evaluator_result_structure(self) -> None:
        """All evaluators should return consistent result structure."""
        evaluators = create_evaluators("mock")
        case = get_case("eval_001")
        assert case is not None

        for evaluator in evaluators:
            result = evaluator.evaluate(case)

            assert hasattr(result, "case_id")
            assert hasattr(result, "system_name")
            assert hasattr(result, "predicted_root_causes")
            assert hasattr(result, "cited_evidence_ids")
            assert hasattr(result, "tools_used")
            assert hasattr(result, "status")
            assert hasattr(result, "latency_ms")
            assert hasattr(result, "input_tokens")
            assert hasattr(result, "output_tokens")
            assert hasattr(result, "metadata")


class TestIntegration:
    """Integration tests for evaluation pipeline."""

    def test_full_pipeline_small(self) -> None:
        """Test evaluation pipeline on subset of cases."""
        from packages.evaluation.run_eval import run_evaluation

        cases = EVALUATION_CASES[:2]  # Just 2 cases
        case_reports, summaries = run_evaluation(cases, "mock", None)

        assert len(case_reports) == 2
        assert len(summaries) == 2  # Two systems now

        for summary in summaries:
            assert summary.total_cases == 2
            assert 0.0 <= summary.root_cause_accuracy <= 1.0
            # Check new hallucination metrics (may be None if not measurable)
            if summary.generated_hallucination_rate is not None:
                assert 0.0 <= summary.generated_hallucination_rate <= 1.0
            if summary.grounding_rejection_rate is not None:
                assert 0.0 <= summary.grounding_rejection_rate <= 1.0
            assert 0.0 <= summary.final_hallucination_rate <= 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
