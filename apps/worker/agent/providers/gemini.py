"""GeminiProvider — Google Gemini-backed LLM provider.

Free tier (Gemini 1.5 Flash):
- 15 RPM (requests per minute)
- 1M tokens per day
- 1500 RPM for paid tier

Switch via environment variable:
    LLM_PROVIDER=gemini
    GEMINI_API_KEY=...  (from https://aistudio.google.com)
    LLM_MODEL=gemini-1.5-flash  # or gemini-1.5-pro, gemini-2.0-flash-exp

Architecture invariant: identical to other providers —
    LLM only proposes; backend deterministic checks enforce correctness.

Requires:  pip install google-generativeai
"""

from __future__ import annotations

import json
from typing import Any

import google.generativeai as genai

from apps.api.app.core.logging import get_logger
from apps.worker.agent.providers.base import LLMProvider, LLMResponse

logger = get_logger(__name__)

_ALLOWED_ACTIONS = frozenset(
    {"simulated_restart", "simulated_rollback", "simulated_scale", "create_incident_note"}
)

_SYSTEM_PROMPT = """\
You are an evidence-grounded Incident Response Copilot. Reason over the provided \
telemetry, logs, and deployment events to identify root causes.

## Rules
1. NEVER fabricate conclusions without data. If evidence is ambiguous or absent, \
set root_cause and hypothesis_summary to null and confidence to 0.0.
2. Every hypothesis MUST cite only evidence IDs present in the provided list.
3. action_type MUST be one of: simulated_restart, simulated_rollback, \
simulated_scale, create_incident_note — or null.
4. All mutating actions require human approval. Do not suggest bypassing it.

## Output Format
Respond ONLY with a single valid JSON object:
{
  "reasoning": "<chain: evidence → signals → hypothesis → recommendation>",
  "root_cause": "<string or null>",
  "hypothesis_summary": "<string or null>",
  "confidence": <float 0.0-1.0>,
  "cited_evidence_ids": ["<uuid>", ...],
  "action_type": "<string or null>",
  "action_parameters": {},
  "action_rationale": "<string or null>"
}
"""


def _build_user_message(
    incident_id: str,
    service_name: str,
    alert_type: str,
    severity: str,
    evidence_records: list[dict[str, Any]],
    retrieved_runbooks: list[dict[str, Any]],
    signals: dict[str, Any],
    min_confidence: float,
) -> str:
    evidence_text = json.dumps(
        [
            {
                "id": e.get("id"),
                "source_type": e.get("source_type"),
                "summary": e.get("summary", ""),
                "raw_data": e.get("raw_data", {}),
            }
            for e in evidence_records
        ],
        indent=2,
    )
    runbooks_text = json.dumps(
        [
            {
                "title": rb.get("title"),
                "symptoms": rb.get("symptoms", []),
                "likely_causes": rb.get("likely_causes", []),
                "recommended_actions": rb.get("recommended_actions", []),
            }
            for rb in retrieved_runbooks
        ],
        indent=2,
    )
    return f"""\
## Incident Context
- incident_id: {incident_id}
- service: {service_name}
- alert_type: {alert_type}
- severity: {severity}
- min_confidence_required: {min_confidence}

## Collected Evidence
{evidence_text}

## Correlated Signals
{json.dumps(signals, indent=2)}

## Retrieved Runbooks
{runbooks_text}

Analyse the evidence and respond with the JSON object described in the system prompt.
"""


class GeminiProvider(LLMProvider):
    """Sends structured prompts to Gemini models and parses JSON hypothesis output."""

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        genai.configure(api_key=api_key)  # type: ignore[attr-defined]
        self._model = genai.GenerativeModel(model)  # type: ignore[attr-defined]
        self._model_name = model
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "gemini"

    async def generate_hypothesis(
        self,
        *,
        incident_id: str,
        service_name: str,
        alert_type: str,
        severity: str,
        evidence_records: list[dict[str, Any]],
        retrieved_runbooks: list[dict[str, Any]],
        signals: dict[str, Any],
        min_confidence: float,
        prompt_version: str,
    ) -> LLMResponse:

        user_message = _build_user_message(
            incident_id=incident_id,
            service_name=service_name,
            alert_type=alert_type,
            severity=severity,
            evidence_records=evidence_records,
            retrieved_runbooks=retrieved_runbooks,
            signals=signals,
            min_confidence=min_confidence,
        )

        try:
            # Combine system prompt and user message for Gemini
            full_prompt = f"{_SYSTEM_PROMPT}\n\n{user_message}"

            response = await self._model.generate_content_async(
                full_prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.0,
                    max_output_tokens=2048,
                    response_mime_type="application/json",
                ),
                request_options={"timeout": self._timeout},
            )
        except Exception as exc:
            logger.error("gemini_api_error", error=str(exc))
            raise

        raw_text: str = response.text or ""

        # Extract token usage from response metadata
        input_tokens: int = 0
        output_tokens: int = 0
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            input_tokens = response.usage_metadata.prompt_token_count or 0
            output_tokens = response.usage_metadata.candidates_token_count or 0

        # Strip markdown fences if Gemini wrapped the JSON
        stripped = raw_text.strip()
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            stripped = "\n".join(line for line in lines if not line.startswith("```")).strip()

        try:
            parsed: dict[str, Any] = json.loads(stripped)
        except json.JSONDecodeError:
            logger.warning("gemini_json_parse_failed", raw=raw_text[:500])
            # Return empty response; backend grounding check will reject it
            return LLMResponse(
                reasoning=raw_text,
                root_cause=None,
                hypothesis_summary=None,
                confidence=0.0,
                cited_evidence_ids=[],
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                is_mock=False,
            )

        return LLMResponse(
            reasoning=parsed.get("reasoning", ""),
            root_cause=parsed.get("root_cause"),
            hypothesis_summary=parsed.get("hypothesis_summary"),
            confidence=float(parsed.get("confidence", 0.0)),
            cited_evidence_ids=parsed.get("cited_evidence_ids", []),
            action_type=parsed.get("action_type"),
            action_parameters=parsed.get("action_parameters", {}),
            action_rationale=parsed.get("action_rationale"),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            is_mock=False,
        )
