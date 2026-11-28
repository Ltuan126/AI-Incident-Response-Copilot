"""Production Metrics Scorer.

Evaluates latency, token usage, cost per incident.

For mock provider: tokens and cost are reported as N/A (not zero) since
mock doesn't make real API calls. Real providers report actual values.
"""

from dataclasses import dataclass


@dataclass
class ProductionScore:
    """Score for production metrics."""

    case_id: str
    latency_ms: float
    input_tokens: int | None  # None for mock (not tracked)
    output_tokens: int | None  # None for mock (not tracked)
    estimated_cost_usd: float | None  # None for mock (not tracked)
    tool_failure_rate: float
    is_mock: bool = False


# Model pricing (approximate, per 1M tokens)
MODEL_PRICING = {
    "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
    "claude-3-5-haiku-20241022": {"input": 0.80, "output": 4.00},
    "claude-3-opus-20240229": {"input": 15.00, "output": 75.00},
    "gpt-4o": {"input": 5.00, "output": 15.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    # Gemini (Google AI Studio pricing)
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-2.0-flash-exp": {"input": 0.075, "output": 0.30},
    # "mock" intentionally omitted - cost is not applicable
}


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Calculate estimated cost in USD. Raises if model not in pricing."""
    if model not in MODEL_PRICING:
        raise ValueError(f"Unknown model for cost calculation: {model}")
    pricing = MODEL_PRICING[model]
    input_cost = (input_tokens / 1_000_000) * pricing["input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]
    return input_cost + output_cost


def score_production(
    case_id: str,
    latency_ms: float,
    input_tokens: int | None,
    output_tokens: int | None,
    model: str = "mock",
    tool_failures: int = 0,
    tool_calls: int = 0,
) -> ProductionScore:
    """Score production metrics.

    For mock provider: tokens and cost are None (not tracked).
    For real providers: tokens and cost are calculated from actual values.
    """
    is_mock = model == "mock"

    if is_mock:
        # Mock doesn't track tokens/cost - report as N/A
        input_tokens = None
        output_tokens = None
        estimated_cost = None
    else:
        # Real provider - calculate cost from actual tokens
        if input_tokens is None or output_tokens is None:
            raise ValueError("Real provider must provide token counts")
        estimated_cost = calculate_cost(model, input_tokens, output_tokens)

    tool_failure_rate = tool_failures / tool_calls if tool_calls > 0 else 0.0

    return ProductionScore(
        case_id=case_id,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=estimated_cost,
        tool_failure_rate=tool_failure_rate,
        is_mock=is_mock,
    )
