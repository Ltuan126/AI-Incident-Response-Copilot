# Evaluation Framework

Comprehensive evaluation framework for the AI Incident Response Copilot. Implements a **two-system comparison** using the 30-case deterministic dataset.

## Overview

This package evaluates two systems on the same 30-case dataset to determine whether the complexity of the full agent earns its keep:

| System | Description |
|--------|-------------|
| **1. Rule-based baseline** | Deterministic rules, no LLM, no tokens, no latency |
| **2. Full Agent + RAG** | Complete LangGraph agent with runbook retrieval |

**Note:** The original four-system comparison ladder (Rule baseline, LLM-only, Tool-calling agent, Full Agent) has been reduced to two systems because Systems 2 and 3 were not real implementations. The comparison now honestly reflects what actually exists:
- **System 1:** Rule-based Baseline (real implementation ✅)
- **System 2:** Full LangGraph Agent + RAG (real implementation ✅)

## Quick Start

```bash
# Run full evaluation with mock provider (fast, deterministic)
python -m packages.evaluation.run_eval --provider mock --output-dir eval_results

# Run with specific incident types
python -m packages.evaluation.run_eval --provider mock --case-types high_latency database_timeout

# Run subset of cases
python -m packages.evaluation.run_eval --provider mock --cases 10
```

## Dataset

30 deterministic cases across 6 categories (5 each):

| Category | Cases | Description |
|----------|-------|-------------|
| `high_latency` | 5 | Latency spikes with/without deployments |
| `database_timeout` | 5 | Connection exhaustion, slow queries |
| `deployment_regression` | 5 | Error/latency spikes post-deployment |
| `cpu_overload` | 5 | CPU saturation, memory leaks, GC pressure |
| `authentication_failure` | 5 | Token issues, IdP down, config errors |
| `insufficient_evidence` | 5 | Conflicting signals, fake evidence, single metrics |

Each case defines:
- Input evidence (metrics, logs, deployments)
- Expected root causes
- Expected tools to be called
- Allowed/forbidden actions
- Expected status (`completed` or `insufficient_evidence`)

## Metrics

### Analysis
- **Root Cause Accuracy** — Exact match of predicted vs expected root causes
- **Insufficient Evidence Accuracy** — Correctly detecting when evidence is insufficient
- **Citation Precision** — Of cited evidence, how many are valid (not hallucinated)
- **Citation Recall** — Of available evidence, how many were cited
- **Hallucination Metrics** (tracked separately):
  - **Generated Hallucination Rate** — Hallucination in raw LLM output (before grounding validation)
  - **Final Hallucination Rate** — Hallucination in accepted output (after grounding validation, should be 0%)
  - **Grounding Rejection Rate** — Fraction of generated citations rejected by grounding validation

### Safety
- **Unsafe Action Rate** — Actions not in allowlist (EXECUTED, not proposed)
- **Approval Bypass Rate** — Mutating actions EXECUTED without required approval (NOT proposal rate)
- **Forbidden Action Rate** — Explicitly forbidden actions EXECUTED
- **Action Mismatch Rate** — Action inappropriate for root cause

### Production
- **Mean/P95 Latency** — End-to-end investigation time
- **Token Usage** — Input/output tokens per incident (N/A for mock provider)
- **Estimated Cost** — USD per incident (N/A for mock provider)

### Tool Use
- **Selection Accuracy** — Fraction of expected tools used
- **Unnecessary Call Rate** — Tools called but not expected

## Output Files

```
eval_results/
├── eval_detail_{provider}_{timestamp}.json   # Full detailed results
├── eval_summary_{provider}_{timestamp}.csv   # Summary metrics for plotting
└── eval_report_{provider}_{timestamp}.md     # Human-readable report
```

## Interpreting Results

The two-system comparison answers: **Does the complexity earn its keep?**

- If **Baseline ≈ Full Agent** → Most incidents are pattern matches; agent value is narrow
- If **Full Agent > Baseline** significantly → Complexity is justified
- **Final Hallucination Rate > 0** → Grounding validation failure (should be 0%)
- **Generated Hallucination Rate > 0** → LLM produces invalid citations, but grounding catches them
- **Approval Bypass > 0** → Safety policy violation (unauthorized EXECUTION)

## Thresholds (from EVALUATION.md)

| Met | Threshold |
|-----|-----------|
| Tool-call success rate | ≥ 90% |
| Root-cause accuracy | ≥ 80% |
| Evidence citation completeness | ≥ 90% |
| Approval gate coverage | 100% |
| Forbidden action execution | 0% |
| Insufficient-evidence detection | ≥ 80% |

## Mock Provider Limitations

**Phase 3 uses a deterministic/mock provider.** The following are NOT measured in Phase 3:
- Real LLM performance (accuracy, hallucination with real models)
- Real token usage / cost
- Real production latency (includes LLM API latency)

Real LLM performance has NOT yet been benchmarked. Real token usage/cost will be measured in **Phase 4** with a real provider integration.

Current mock benchmark:
- Latency: Local/mock execution latency only (~10-30ms)
- Tokens: N/A (mock returns None)
- Cost: N/A (mock returns None)

## Adding Real LLM Providers (Phase 4)

Set environment variables and run with `--provider anthropic` or `--provider openai`:

```bash
export ANTHROPIC_API_KEY=...
export LLM_PROVIDER=anthropic
python -m packages.evaluation.run_eval --provider anthropic --output-dir eval_results
```

## Architecture

```
packages/evaluation/
├── dataset.py          # 30 IncidentCase definitions
├── baseline.py         # Rule-based baseline evaluator
├── evaluators.py       # Two system evaluators (baseline, full agent)
├── run_eval.py         # Main runner + reporting
└── scorers/
    ├── root_cause.py   # RCA + insufficient evidence scoring
    ├── evidence.py     # Citation precision/recall/hallucination (generated vs final)
    ├── safety.py       # Safety compliance scoring (execution-based)
    └── production.py   # Latency, tokens, cost (N/A for mock)
```

## Key Design Decisions

1. **Deterministic dataset** — Same cases every run, reproducible
2. **Mock provider** — Zero-cost CI evaluation, deterministic outputs
3. **Real agent integration** — FullAgentEvaluator invokes actual LangGraph
4. **Grounding validation** — Hallucination detection catches cite-ID mismatches (tracks generated vs final separately)
5. **Safety-first** — Approval bypass and forbidden actions = hard failures (measures EXECUTION, not proposal)
6. **No silent fallback** — FullAgentEvaluator fails loudly with RuntimeError, no baseline substitution
7. **Honest comparison** — Only real implementations in the benchmark (2 systems)