"""
§5 Single LLM interface — all model calls go through here.
Deterministic scorers import nothing from this module.

Backed by Claude (Anthropic SDK). Structured JSON output is enforced
via output_config json_schema; temperature = 0 (locked per §4).
The SDK auto-retries 429/5xx with exponential backoff.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Protocol

import anthropic

from app.config import ANTHROPIC_API_KEY, LLM_MODEL, LLM_TEMPERATURE

logger = logging.getLogger(__name__)

MAX_TOKENS = 2048

# Fixed schema for per-parameter scoring calls
SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer"},
        "justification": {"type": "string"},
    },
    "required": ["score", "justification"],
    "additionalProperties": False,
}

JUSTIFICATION_STYLE = (
    "Keep the justification concise — at most 25 words, plain language a "
    "non-expert candidate understands."
)


class LLMClientProtocol(Protocol):
    """Protocol so deterministic tests never need a real client."""

    def score(self, prompt: str) -> dict[str, Any]:
        """Return {score: int, justification: str} from the model."""
        ...

    def generate(self, prompt: str, schema: dict | None = None) -> dict[str, Any]:
        """Generic structured JSON generation (e.g. top_improvements, JD skill extraction)."""
        ...


class ClaudeLLMClient:
    """Production LLM client backed by Claude via the Anthropic SDK."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        key = api_key or ANTHROPIC_API_KEY
        if not key:
            raise ValueError(
                "ANTHROPIC_API_KEY not set. Provide it via env or constructor."
            )
        self._client = anthropic.Anthropic(api_key=key, max_retries=4)
        self._model_name = model or LLM_MODEL

    @property
    def model_name(self) -> str:
        return self._model_name

    def score(self, prompt: str) -> dict[str, Any]:
        """
        Send a scoring prompt and expect back {score: int, justification: str}.
        Structured output enforced via json_schema.
        """
        full_prompt = (
            "You are a resume scoring engine. Score on a 0-10 integer scale.\n"
            f"{JUSTIFICATION_STYLE}\n\n"
            f"{prompt}"
        )
        return self._call(full_prompt, schema=SCORE_SCHEMA)

    def generate(self, prompt: str, schema: dict | None = None) -> dict[str, Any]:
        """
        Generic structured generation — used for JD skill extraction,
        top_improvements, skill-evidence checks, etc.
        """
        full_prompt = (
            "Respond ONLY with valid JSON. No markdown, no code fences, no extra text.\n\n"
            f"{prompt}"
        )
        return self._call(full_prompt, schema=schema)

    def _call(self, prompt: str, schema: dict | None = None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        if schema is not None:
            kwargs["output_config"] = {
                "format": {"type": "json_schema", "schema": schema}
            }

        response = self._client.messages.create(
            model=self._model_name,
            max_tokens=MAX_TOKENS,
            temperature=LLM_TEMPERATURE,
            messages=[{"role": "user", "content": prompt}],
            **kwargs,
        )

        text = next((b.text for b in response.content if b.type == "text"), "")
        return self._parse_json(text)

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        """Parse JSON from model response, stripping any wrapping."""
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM JSON response: {text[:500]}")
            raise ValueError(f"LLM returned invalid JSON: {e}") from e


class MockLLMClient:
    """
    Test double — returns deterministic stub responses.
    Deterministic scorers never touch this; hybrid/LLM scorers use it in tests.
    """

    def __init__(self, score: int = 5, justification: str = "Mock justification."):
        self._score = score
        self._justification = justification
        self.model_name = "mock-model"

    def score(self, prompt: str) -> dict[str, Any]:
        return {"score": self._score, "justification": self._justification}

    def generate(self, prompt: str, schema: dict | None = None) -> dict[str, Any]:
        return {
            "improvements": [
                {
                    "param_id": "mock_param",
                    "title": "Mock improvement",
                    "why": "Mock reason",
                    "fix": "Mock fix",
                }
            ]
        }
