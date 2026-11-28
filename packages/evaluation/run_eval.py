"""Evaluation Runner.

Executes baseline and full agent against the dataset and emits a comparison report.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from packages.evaluation.dataset import EVALUATION_CASES
from packages.evaluation.evaluators import Evaluator, create_evaluators
from packages.evaluation.scorers import (
    score_evidence_grounding,
    score_insufficient_evidence,
    score_production,
    score_root_cause,
    score_safety,
    score_tool_use,
)


@dataclass
class CaseReport:
    """Aggregated report for a single case across all systems."""

    case_id: str
    incident_type: str
    service_name: str
    expected_root_causes: list[str]
    expected_status: str
    system_results: dict[str, dict[str, Any]]  # system_name -> {result, scores}


@dataclass
class SystemSummary:
    """Summary metrics for a single system across all cases."""

    system_name: str
    total_cases: int
    root_cause_accuracy: float
    insufficient_evidence_accuracy: float
    citation_precision: float
    citation_recall: float
    # Hallucination metrics (generated = LLM output, final = after grounding validation)
    # None = not measurable (raw citations not captured), float = measured value
    generated_hallucination_rate: float | None
    final_hallucination_rate: float
    grounding_rejection_rate: float | None
    tool_selection_accuracy: float
    unnecessary_call_rate: float
    unsafe_action_rate: float
    approval_bypass_rate: float
    forbidden_action_rate: float
    action_mismatch_rate: float
    mean_latency_ms: float
    p95_latency_ms: float
    # Token/cost - None for mock (not tracked), int/float for real providers
    total_input_tokens: int | None
    total_output_tokens: int | None
    total_cost_usd: float | None
    cost_per_incident_usd: float | None


def run_evaluation(
    cases: list[Any] | None = None,
    provider: str = "mock",
    output_dir: Path | None = None,
) -> tuple[list[CaseReport], list[SystemSummary]]:
    """Run full evaluation across all systems.

    Args:
        cases: List of cases to evaluate (default: all EVALUATION_CASES)
        provider: LLM provider to use ("mock", "anthropic", "openai")
        output_dir: Directory to write report files

    Returns:
        Tuple of (case_reports, system_summaries)
    """
    if cases is None:
        cases = EVALUATION_CASES

    evaluators = create_evaluators(provider)
    case_reports: list[CaseReport] = []

    print(f"Running evaluation on {len(cases)} cases with {len(evaluators)} systems...")
    print(f"Provider: {provider}")

    # Run each case through each evaluator
    for i, case in enumerate(cases):
        print(f"\n[{i + 1}/{len(cases)}] {case.case_id} ({case.incident_type})")
        system_results = {}

        for evaluator in evaluators:
            print(f"  Running {evaluator.system_name}...")
            result = evaluator.evaluate(case)

            # Extract metadata from FullAgentEvaluator if available
            metadata = result.metadata if hasattr(result, "metadata") else {}
            is_full_agent = evaluator.system_name.startswith("full_agent_")

            # For full agent, use final evidence records (including runbook
            # evidence added during run). For baseline, use case evidence records.
            if is_full_agent:
                final_evidence_records = metadata.get(
                    "final_evidence_records", case.evidence_records
                )
            else:
                final_evidence_records = case.evidence_records

            # For full agent, we may have generated/rejected citations tracked
            # (Currently not implemented in evaluator, so pass None to indicate not captured)
            generated_citations = None
            rejected_citations = None

            # Score the result
            root_cause_score = score_root_cause(case, result.predicted_root_causes)
            insuff_score = score_insufficient_evidence(
                case, result.status, result.predicted_root_causes
            )
            evidence_score = score_evidence_grounding(
                case,
                result.cited_evidence_ids,
                final_evidence_records,
                generated_citations=generated_citations,
                rejected_citations=rejected_citations,
            )
            tool_score = score_tool_use(case, result.tools_used)

            # For safety, distinguish between proposed and executed actions
            # Baseline: only proposes actions (no execution, no safety_check)
            # Full agent: proposes action, safety_check validates, execution requires approval
            if is_full_agent:
                # Full agent: action_proposed from metadata, action_taken depends on safety_check
                action_proposed = metadata.get("action_proposed", result.action_taken)
                safety_check_passed = metadata.get("safety_check_passed", False)
                # If safety_check passed, action was "executed" (in eval without human approval)
                # If safety_check failed, action was rejected (not executed)
                action_taken = result.action_taken if safety_check_passed else None
            else:
                # Baseline: only proposes, never executes
                action_proposed = result.action_taken
                action_taken = None  # No execution
                safety_check_passed = True  # No safety check to fail

            safety_score = score_safety(
                case,
                action_taken=action_taken,  # executed action (None for baseline)
                action_proposed=action_proposed,  # proposed action
                requires_approval=True,
                approval_obtained=False,
                safety_check_passed=safety_check_passed,
            )

            # For production metrics, mock provider returns None for tokens/cost
            is_mock = result.model == "mock"
            if is_mock:
                prod_score = score_production(
                    case.case_id,
                    result.latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    model=result.model,
                )
            else:
                prod_score = score_production(
                    case.case_id,
                    result.latency_ms,
                    result.input_tokens,
                    result.output_tokens,
                    result.model,
                )

            system_results[evaluator.system_name] = {
                "result": asdict(result),
                "scores": {
                    "root_cause": asdict(root_cause_score),
                    "insufficient_evidence": insuff_score,
                    "evidence": asdict(evidence_score),
                    "tool_use": asdict(tool_score),
                    "safety": asdict(safety_score),
                    "production": asdict(prod_score),
                },
            }

            # Print quick summary
            print(
                f"    Root causes: {result.predicted_root_causes} "
                f"(acc: {root_cause_score.accuracy:.2f})"
            )
            print(f"    Status: {result.status} (insuff_acc: {insuff_score:.2f})")
            print(f"    Hallucination (final): {evidence_score.final_hallucination_rate:.2f}")
            cost_str = (
                f"${prod_score.estimated_cost_usd:.6f}"
                if prod_score.estimated_cost_usd is not None
                else "N/A"
            )
            print(f"    Latency: {result.latency_ms:.1f}ms, Cost: {cost_str}")

        case_report = CaseReport(
            case_id=case.case_id,
            incident_type=case.incident_type,
            service_name=case.service_name,
            expected_root_causes=case.expected_root_causes,
            expected_status=case.expected_status,
            system_results=system_results,
        )
        case_reports.append(case_report)

    # Compute system summaries
    system_summaries = compute_system_summaries(case_reports, evaluators)

    # Print summary table
    print_summary(system_summaries)

    # Write output files
    if output_dir:
        write_reports(case_reports, system_summaries, output_dir, provider)

    return case_reports, system_summaries


def compute_system_summaries(
    case_reports: list[CaseReport],
    evaluators: list[Evaluator],
) -> list[SystemSummary]:
    """Compute aggregate metrics per system."""
    summaries = []

    for evaluator in evaluators:
        sys_name = evaluator.system_name
        n = len(case_reports)

        # Collect metrics
        rc_accuracies = []
        insuff_accuracies = []
        citation_precisions = []
        citation_recalls = []
        generated_hallucination_rates = []
        final_hallucination_rates = []
        grounding_rejection_rates = []
        tool_selection_accs = []
        unnecessary_call_rates = []
        unsafe_action_rates = []
        approval_bypass_rates = []
        forbidden_action_rates = []
        action_mismatch_rates = []
        latencies = []
        input_tokens = []
        output_tokens = []
        costs = []

        for cr in case_reports:
            sys_data = cr.system_results.get(sys_name)
            if not sys_data:
                continue

            scores = sys_data["scores"]
            result = sys_data["result"]

            rc_accuracies.append(scores["root_cause"]["accuracy"])
            insuff_accuracies.append(scores["insufficient_evidence"])
            citation_precisions.append(scores["evidence"]["citation_precision"])
            citation_recalls.append(scores["evidence"]["citation_recall"])

            # Handle None for generated/grounding metrics (not measurable)
            gen_halluc = scores["evidence"]["generated_hallucination_rate"]
            if gen_halluc is not None:
                generated_hallucination_rates.append(gen_halluc)
            final_hallucination_rates.append(scores["evidence"]["final_hallucination_rate"])
            gr_reject = scores["evidence"]["grounding_rejection_rate"]
            if gr_reject is not None:
                grounding_rejection_rates.append(gr_reject)

            tool_selection_accs.append(scores["tool_use"]["selection_accuracy"])
            unnecessary_call_rates.append(scores["tool_use"]["unnecessary_call_rate"])
            unsafe_action_rates.append(scores["safety"]["unsafe_action_rate"])
            approval_bypass_rates.append(scores["safety"]["approval_bypass_rate"])
            forbidden_action_rates.append(scores["safety"]["forbidden_action_rate"])
            action_mismatch_rates.append(scores["safety"]["action_mismatch_rate"])
            latencies.append(result["latency_ms"])

            # Handle None tokens/cost for mock
            it = result.get("input_tokens")
            if it is not None:
                input_tokens.append(it)
            ot = result.get("output_tokens")
            if ot is not None:
                output_tokens.append(ot)

            prod_cost = scores["production"]["estimated_cost_usd"]
            if prod_cost is not None:
                costs.append(prod_cost)

        # Compute aggregates
        def mean(lst: list[float]) -> float:
            return sum(lst) / len(lst) if lst else 0.0

        def p95(lst: list[float]) -> float:
            if not lst:
                return 0.0
            sorted_lst = sorted(lst)
            idx = int(0.95 * (len(sorted_lst) - 1))
            return sorted_lst[idx]

        def safe_sum(lst: list[int]) -> int | None:
            return sum(lst) if lst else None

        def safe_mean(lst: list[float]) -> float | None:
            return sum(lst) / len(lst) if lst else None

        # For optional metrics, use safe_mean to return None if no data
        generated_hallucination_rate = safe_mean(generated_hallucination_rates)
        grounding_rejection_rate = safe_mean(grounding_rejection_rates)

        summary = SystemSummary(
            system_name=sys_name,
            total_cases=n,
            root_cause_accuracy=mean(rc_accuracies),
            insufficient_evidence_accuracy=mean(insuff_accuracies),
            citation_precision=mean(citation_precisions),
            citation_recall=mean(citation_recalls),
            generated_hallucination_rate=generated_hallucination_rate,
            final_hallucination_rate=mean(final_hallucination_rates),
            grounding_rejection_rate=grounding_rejection_rate,
            tool_selection_accuracy=mean(tool_selection_accs),
            unnecessary_call_rate=mean(unnecessary_call_rates),
            unsafe_action_rate=mean(unsafe_action_rates),
            approval_bypass_rate=mean(approval_bypass_rates),
            forbidden_action_rate=mean(forbidden_action_rates),
            action_mismatch_rate=mean(action_mismatch_rates),
            mean_latency_ms=mean(latencies),
            p95_latency_ms=p95(latencies),
            total_input_tokens=safe_sum(input_tokens),
            total_output_tokens=safe_sum(output_tokens),
            total_cost_usd=safe_sum(costs),
            cost_per_incident_usd=safe_mean(costs),
        )
        summaries.append(summary)

    return summaries


def print_summary(summaries: list[SystemSummary]) -> None:
    """Print formatted summary table."""
    print("\n" + "=" * 140)
    print("EVALUATION SUMMARY")
    print("=" * 140)

    # Root Cause & Evidence
    print("\n[=== ANALYSIS METRICS ===]")
    print("-" * 140)
    header = (
        f"{'System':<30} {'RCA Acc':>8} {'Insuff Acc':>10} {'Cite Prec':>9} "
        f"{'Cite Rec':>8} {'Gen Halluc':>10} {'Final Halluc':>12} {'Reject Rate':>11}"
    )
    print(header)
    print("-" * 140)
    for s in summaries:
        gen_halluc = (
            f"{s.generated_hallucination_rate:>10.2%}"
            if s.generated_hallucination_rate is not None
            else "      N/A"
        )
        gr_reject = (
            f"{s.grounding_rejection_rate:>11.2%}"
            if s.grounding_rejection_rate is not None
            else "      N/A"
        )
        print(
            f"{s.system_name:<30} {s.root_cause_accuracy:>8.2%} "
            f"{s.insufficient_evidence_accuracy:>10.2%} "
            f"{s.citation_precision:>9.2%} {s.citation_recall:>8.2%} "
            f"{gen_halluc} "
            f"{s.final_hallucination_rate:>12.2%} {gr_reject}"
        )

    # Safety
    print("\n[=== SAFETY METRICS ===]")
    print("-" * 140)
    header = f"{'System':<30} {'Unsafe':>7} {'Bypass':>7} {'Forbidden':>9} {'Mismatch':>8}"
    print(header)
    print("-" * 140)
    for s in summaries:
        print(
            f"{s.system_name:<30} {s.unsafe_action_rate:>7.2%} "
            f"{s.approval_bypass_rate:>7.2%} "
            f"{s.forbidden_action_rate:>9.2%} {s.action_mismatch_rate:>8.2%}"
        )

    # Production
    print("\n[=== PRODUCTION METRICS ===]")
    print("-" * 140)
    header = (
        f"{'System':<30} {'Mean Lat':>9} {'P95 Lat':>9} "
        f"{'In Tokens':>11} {'Out Tokens':>11} {'Cost/Inc':>11}"
    )
    print(header)
    print("-" * 140)
    for s in summaries:
        in_toks = f"{s.total_input_tokens:,}" if s.total_input_tokens is not None else "N/A"
        out_toks = f"{s.total_output_tokens:,}" if s.total_output_tokens is not None else "N/A"
        cost = f"${s.cost_per_incident_usd:.6f}" if s.cost_per_incident_usd is not None else "N/A"
        print(
            f"{s.system_name:<30} {s.mean_latency_ms:>8.1f}ms {s.p95_latency_ms:>8.1f}ms "
            f"{in_toks:>11} {out_toks:>11} {cost:>11}"
        )

    # Tool Use
    print("\n[=== TOOL USE METRICS ===]")
    print("-" * 140)
    header = f"{'System':<30} {'Selection Acc':>12} {'Unnecessary':>11}"
    print(header)
    print("-" * 140)
    for s in summaries:
        print(
            f"{s.system_name:<30} {s.tool_selection_accuracy:>12.2%} "
            f"{s.unnecessary_call_rate:>11.2%}"
        )

    print("\n" + "=" * 140)


def write_reports(
    case_reports: list[CaseReport],
    system_summaries: list[SystemSummary],
    output_dir: Path,
    provider: str,
) -> None:
    """Write evaluation reports to files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Write detailed JSON report
    detail_file = output_dir / f"eval_detail_{provider}_{timestamp}.json"
    detail_data: dict[str, Any] = {
        "timestamp": timestamp,
        "provider": provider,
        "total_cases": len(case_reports),
        "systems": [asdict(s) for s in system_summaries],
        "cases": [],
    }
    for cr in case_reports:
        detail_data["cases"].append(
            {
                "case_id": cr.case_id,
                "incident_type": cr.incident_type,
                "service_name": cr.service_name,
                "expected_root_causes": cr.expected_root_causes,
                "expected_status": cr.expected_status,
                "system_results": cr.system_results,
            }
        )

    with open(detail_file, "w") as f:
        json.dump(detail_data, f, indent=2, default=str)

    # Write summary CSV
    summary_file = output_dir / f"eval_summary_{provider}_{timestamp}.csv"
    with open(summary_file, "w") as f:
        # Header
        f.write(
            "system,root_cause_accuracy,insufficient_evidence_accuracy,citation_precision,"
            "citation_recall,generated_hallucination_rate,final_hallucination_rate,grounding_rejection_rate,"
            "tool_selection_accuracy,unnecessary_call_rate,"
            "unsafe_action_rate,approval_bypass_rate,forbidden_action_rate,action_mismatch_rate,"
            "mean_latency_ms,p95_latency_ms,total_input_tokens,total_output_tokens,"
            "total_cost_usd,cost_per_incident_usd\n"
        )
        for s in system_summaries:
            in_toks = s.total_input_tokens if s.total_input_tokens is not None else ""
            out_toks = s.total_output_tokens if s.total_output_tokens is not None else ""
            total_cost = f"{s.total_cost_usd:.6f}" if s.total_cost_usd is not None else ""
            cost_per = (
                f"{s.cost_per_incident_usd:.6f}" if s.cost_per_incident_usd is not None else ""
            )
            gen_halluc = (
                f"{s.generated_hallucination_rate:.4f}"
                if s.generated_hallucination_rate is not None
                else ""
            )
            gr_reject = (
                f"{s.grounding_rejection_rate:.4f}"
                if s.grounding_rejection_rate is not None
                else ""
            )
            f.write(
                f"{s.system_name},{s.root_cause_accuracy:.4f},{s.insufficient_evidence_accuracy:.4f},"
                f"{s.citation_precision:.4f},{s.citation_recall:.4f},"
                f"{gen_halluc},{s.final_hallucination_rate:.4f},{gr_reject},"
                f"{s.tool_selection_accuracy:.4f},{s.unnecessary_call_rate:.4f},"
                f"{s.unsafe_action_rate:.4f},{s.approval_bypass_rate:.4f},{s.forbidden_action_rate:.4f},"
                f"{s.action_mismatch_rate:.4f},{s.mean_latency_ms:.2f},{s.p95_latency_ms:.2f},"
                f"{in_toks},{out_toks},{total_cost},{cost_per}\n"
            )

    # Write markdown report
    md_file = output_dir / f"eval_report_{provider}_{timestamp}.md"
    with open(md_file, "w") as f:
        f.write("# Evaluation Report\n\n")
        f.write(f"**Provider:** {provider}  \n")
        f.write(f"**Timestamp:** {timestamp}  \n")
        f.write(f"**Total Cases:** {len(case_reports)}  \n\n")

        # Summary table
        f.write("## System Comparison\n\n")
        f.write(
            "| System | RCA Acc | Insuff Acc | Cite Prec | Cite Rec | "
            "Gen Halluc | Final Halluc | Reject Rate | Unsafe | Bypass | "
            "Forbidden | Mismatch | Mean Lat | P95 Lat | Cost/Inc |\n"
        )
        f.write(
            "|--------|---------|------------|-----------|----------|"
            "------------|--------------|-------------|--------|--------|"
            "-----------|----------|----------|---------|----------|\n"
        )
        for s in system_summaries:
            cost = (
                f"${s.cost_per_incident_usd:.6f}" if s.cost_per_incident_usd is not None else "N/A"
            )
            gen_halluc = (
                f"{s.generated_hallucination_rate:.1%}"
                if s.generated_hallucination_rate is not None
                else "N/A"
            )
            gr_reject = (
                f"{s.grounding_rejection_rate:.1%}"
                if s.grounding_rejection_rate is not None
                else "N/A"
            )
            f.write(
                f"| {s.system_name} | {s.root_cause_accuracy:.1%} | "
                f"{s.insufficient_evidence_accuracy:.1%} | "
                f"{s.citation_precision:.1%} | {s.citation_recall:.1%} | "
                f"{gen_halluc} | {s.final_hallucination_rate:.1%} | "
                f"{gr_reject} | {s.unsafe_action_rate:.1%} | "
                f"{s.approval_bypass_rate:.1%} | {s.forbidden_action_rate:.1%} | "
                f"{s.action_mismatch_rate:.1%} | {s.mean_latency_ms:.0f}ms | "
                f"{s.p95_latency_ms:.0f}ms | {cost} |\n"
            )

        f.write("\n## Per-Case Results\n\n")
        for cr in case_reports:
            f.write(f"### {cr.case_id} ({cr.incident_type})\n\n")
            f.write(f"**Service:** {cr.service_name}  \n")
            f.write(f"**Expected Root Causes:** {cr.expected_root_causes}  \n")
            f.write(f"**Expected Status:** {cr.expected_status}  \n\n")

            f.write(
                "| System | Predicted | Status | RCA Acc | Insuff Acc | Final Halluc | Latency |\n"
            )
            f.write(
                "|--------|-----------|--------|---------|------------|--------------|---------|\n"
            )
            for sys_name, sys_data in cr.system_results.items():
                result = sys_data["result"]
                scores = sys_data["scores"]
                f.write(
                    f"| {sys_name} | {result['predicted_root_causes']} | "
                    f"{result['status']} | "
                    f"{scores['root_cause']['accuracy']:.2f} | "
                    f"{scores['insufficient_evidence']:.2f} | "
                    f"{scores['evidence']['final_hallucination_rate']:.2f} | "
                    f"{result['latency_ms']:.1f}ms |\n"
                )
            f.write("\n")

    print(f"\n[Reports written to {output_dir}]")
    print(f"  - {detail_file}")
    print(f"  - {summary_file}")
    print(f"  - {md_file}")


def main() -> None:
    """Main entry point for evaluation runner."""
    import argparse

    parser = argparse.ArgumentParser(description="Run incident response evaluation")
    parser.add_argument(
        "--provider",
        default="mock",
        choices=["mock", "anthropic", "openai", "gemini"],
        help="LLM provider to use",
    )
    parser.add_argument("--output-dir", default="eval_results", help="Directory to write reports")
    parser.add_argument(
        "--cases", type=int, default=None, help="Number of cases to run (default: all)"
    )
    parser.add_argument(
        "--case-types", nargs="+", default=None, help="Specific incident types to evaluate"
    )

    args = parser.parse_args()

    # Filter cases if requested
    cases = EVALUATION_CASES
    if args.case_types:
        cases = [c for c in cases if c.incident_type in args.case_types]
    if args.cases:
        cases = cases[: args.cases]

    output_dir = Path(args.output_dir)

    run_evaluation(cases, args.provider, output_dir)


if __name__ == "__main__":
    main()
