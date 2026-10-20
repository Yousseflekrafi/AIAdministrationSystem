"""Provider-agnostic LLM interface.

AAP depends on this protocol, never on a concrete model API, so the local Ollama
provider can be replaced (another local runtime or a hosted API) without touching
the query pipeline. Providers only ever return text; parsing and validation of that
text is done by ``app.ai.parser`` and authorization by the permission engine.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(Exception):
    """The provider failed (unreachable, timeout, malformed response).

    ``cause`` says which, so operators get an actionable reason in the audit log:
    ``unreachable`` (server down / wrong URL), ``model_not_found`` (model not pulled),
    ``timeout`` (too slow, often the first answer while the model loads on CPU),
    ``bad_response`` (malformed or oversized reply).
    """

    def __init__(self, message: str, cause: str = "unreachable") -> None:
        super().__init__(message)
        self.cause = cause


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    latency_ms: float
    # Tokens billed by the provider (0 when it doesn't report them).
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProvider(Protocol):
    name: str

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResponse:
        """Generate a JSON document. ``json_schema`` constrains output when supported."""
        ...

    async def health(self) -> bool: ...
