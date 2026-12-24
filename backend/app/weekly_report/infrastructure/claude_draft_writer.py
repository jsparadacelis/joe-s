"""Claude behind the `DraftWriter` port (RGB-42). The only module that imports the SDK.

It returns a complete answer or a typed failure. The detail of a failure keeps the type, the
status and the request id, never the message of the provider nor anything of the request.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import anthropic

from backend.app.weekly_report.domain.packet import Section
from backend.app.weekly_report.domain.ports import WriterFailure, WriterReply

MAX_TOKENS = 16000
EFFORT = "medium"
TIMEOUT_SECONDS = 90.0
MAX_RETRIES = 1
# A request declined by a safety classifier is served by the model Anthropic recommends.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
_FAILED_STOPS = frozenset({"refusal", "max_tokens", "schema_enforcement_failed"})

_ITEMS = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"project_code": {"type": "string"}, "text": {"type": "string"}},
        "required": ["project_code", "text"],
        "additionalProperties": False,
    },
}
_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}, **{s.value: _ITEMS for s in Section}},
    "required": ["summary", *(section.value for section in Section)],
    "additionalProperties": False,
}


class ClaudeDraftWriter:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        http_client: Any | None = None,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        self._model = model
        self._client = anthropic.Anthropic(
            api_key=api_key,
            timeout=TIMEOUT_SECONDS,
            max_retries=max_retries,
            http_client=http_client,
        )

    @property
    def model(self) -> str:
        return self._model

    def write(self, instructions: str, payload: Mapping[str, Any]) -> WriterReply:
        try:
            message = self._client.beta.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                thinking={"type": "adaptive"},
                output_config={
                    "effort": EFFORT,
                    "format": {"type": "json_schema", "schema": _SCHEMA},
                },
                betas=[FALLBACK_BETA],
                fallbacks="default",
                system=instructions,
                messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            )
        except anthropic.APITimeoutError as error:
            raise WriterFailure("timeout", _detail(error)) from None
        except anthropic.APIConnectionError as error:
            raise WriterFailure("connection", _detail(error)) from None
        except anthropic.RateLimitError as error:
            raise WriterFailure("rate_limited", _detail(error)) from None
        except anthropic.APIStatusError as error:
            reason = "provider_error" if error.status_code >= 500 else "request_rejected"
            raise WriterFailure(reason, _detail(error)) from None
        except anthropic.AnthropicError as error:
            raise WriterFailure("provider_error", _detail(error)) from None

        # The JSON is in the last text block; a refusal may have none.
        text = next((b.text for b in reversed(message.content) if b.type == "text"), "")
        reply = WriterReply(
            text=text,
            model=message.model,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )
        stop = message.stop_reason
        if stop in _FAILED_STOPS:
            raise WriterFailure(stop, f"message {message.id}", reply)
        if stop != "end_turn" or not text:
            raise WriterFailure("unexpected_stop", f"stop_reason {stop}, {message.id}", reply)
        return reply


def _detail(error: Exception) -> str:
    parts = [type(error).__name__]
    if isinstance(error, anthropic.APIStatusError):
        parts += [str(error.status_code), str(error.request_id or "")]
    return " ".join(part for part in parts if part)
