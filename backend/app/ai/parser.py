"""Parse and validate raw model output into a StructuredIntent."""

import json

from pydantic import ValidationError

from app.ai.intent import StructuredIntent

MAX_RAW_CHARS = 20_000


class IntentParseError(Exception):
    """The model output is not a valid StructuredIntent."""


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    return stripped.strip()


def parse_intent(raw: str) -> StructuredIntent:
    if len(raw) > MAX_RAW_CHARS:
        raise IntentParseError("Model output too large")
    try:
        data = json.loads(_strip_code_fence(raw))
    except json.JSONDecodeError as exc:
        raise IntentParseError("Model output is not valid JSON") from exc
    if not isinstance(data, dict):
        raise IntentParseError("Model output must be a JSON object")
    try:
        return StructuredIntent.model_validate(data)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) or "root" for e in exc.errors()})
        raise IntentParseError(f"Model output failed validation: {', '.join(fields)}") from exc
