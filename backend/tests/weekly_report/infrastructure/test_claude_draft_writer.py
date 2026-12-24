"""The Claude adapter (RGB-42): the real SDK over a simulated transport. No network, no key."""

import json

import httpx2
import pytest
from anthropic import DefaultHttpxClient

from backend.app.weekly_report.domain.ports import WriterFailure
from backend.app.weekly_report.infrastructure.claude_draft_writer import (
    MAX_RETRIES,
    TIMEOUT_SECONDS,
    ClaudeDraftWriter,
)
from backend.app.weekly_report.infrastructure.unconfigured_draft_writer import (
    UnconfiguredDraftWriter,
)
from backend.tests.weekly_report.support import GOOD_ANSWER

FAKE_KEY = "fake-key-for-tests"
MODEL = "claude-opus-5-6"
PAYLOAD = {"projects": [{"code": "PRY-2026-001", "traffic_light": "no disponible"}]}


def message(**changes):
    return {
        "id": "msg_sample",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [
            {"type": "thinking", "thinking": "", "signature": "sample"},
            {"type": "text", "text": json.dumps(GOOD_ANSWER)},
        ],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 900, "output_tokens": 300},
        **changes,
    }


def a_writer(handler):
    seen = []

    def record(request):
        seen.append(request)
        return handler(request)

    client = DefaultHttpxClient(transport=httpx2.MockTransport(record))
    return ClaudeDraftWriter(FAKE_KEY, MODEL, http_client=client, max_retries=0), seen


def answering(status=200, body=None):
    return a_writer(lambda request: httpx2.Response(status, json=body or message()))


def failure_of(writer):
    with pytest.raises(WriterFailure) as raised:
        writer.write("Instructions", PAYLOAD)
    return raised.value


def test_the_request_is_the_agreed_one():
    writer, seen = answering()

    writer.write("Instructions", PAYLOAD)

    (request,) = seen
    body = json.loads(request.content)
    assert body["model"] == MODEL
    assert body["max_tokens"] == 16000
    assert body["thinking"] == {"type": "adaptive"}
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert body["system"] == "Instructions"
    assert "server-side-fallback-2026-07-01" in request.headers["anthropic-beta"]
    assert not {"temperature", "top_p", "top_k", "tools", "metadata"} & body.keys()
    (sent,) = body["messages"]
    assert sent["role"] == "user"
    assert json.loads(sent["content"]) == PAYLOAD
    assert "no disponible" in sent["content"]


def test_the_schema_closes_every_object_and_uses_only_supported_keywords():
    writer, seen = answering()
    writer.write("Instructions", PAYLOAD)
    schema = json.loads(seen[0].content)["output_config"]["format"]["schema"]

    assert set(schema["required"]) == set(schema["properties"]) == set(GOOD_ANSWER)
    assert schema["additionalProperties"] is False
    entry = schema["properties"]["at_risk"]["items"]
    assert entry["additionalProperties"] is False
    assert set(entry["required"]) == {"project_code", "text"}


def test_the_reply_keeps_the_model_that_really_answered():
    writer, _ = answering(body=message(model="claude-opus-4-8"))

    reply = writer.write("Instructions", PAYLOAD)

    assert json.loads(reply.text) == GOOD_ANSWER
    assert (reply.model, reply.input_tokens, reply.output_tokens) == ("claude-opus-4-8", 900, 300)
    assert writer.model == MODEL


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_incomplete_answer_is_a_failure_even_if_it_holds_text(stop):
    writer, _ = answering(body=message(stop_reason=stop))

    failure = failure_of(writer)

    assert failure.reason == stop
    assert failure.reply.output_tokens == 300


def test_an_empty_refusal_is_a_failure_too():
    writer, _ = answering(body=message(stop_reason="refusal", content=[]))

    assert failure_of(writer).reason == "refusal"


def test_any_other_stop_and_an_answer_without_text_are_failures():
    other, _ = answering(body=message(stop_reason="pause_turn"))
    empty, _ = answering(body=message(content=[]))

    assert failure_of(other).reason == "unexpected_stop"
    assert failure_of(empty).reason == "unexpected_stop"


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (400, "request_rejected"),
        (401, "request_rejected"),
        (403, "request_rejected"),
        (404, "request_rejected"),
        (429, "rate_limited"),
        (500, "provider_error"),
        (529, "provider_error"),
    ],
)
def test_api_errors_are_typed_and_leak_neither_the_message_nor_the_key(status, reason):
    error = {"type": "error", "error": {"type": "x", "message": f"SENTINEL {FAKE_KEY}"}}
    writer, _ = answering(status, error)

    failure = failure_of(writer)

    assert failure.reason == reason
    assert str(status) in failure.detail
    assert "SENTINEL" not in failure.detail and FAKE_KEY not in failure.detail


@pytest.mark.parametrize(
    ("error", "reason"),
    [(httpx2.ReadTimeout, "timeout"), (httpx2.ConnectError, "connection")],
)
def test_network_errors(error, reason):
    def fail(request):
        raise error("SENTINEL", request=request)

    writer, _ = a_writer(fail)

    failure = failure_of(writer)

    assert failure.reason == reason
    assert "SENTINEL" not in failure.detail


def test_the_wait_is_bounded_well_below_the_limit_of_a_dead_run():
    assert TIMEOUT_SECONDS * (MAX_RETRIES + 1) <= 240


def test_without_a_key_the_failure_is_explicit():
    writer = UnconfiguredDraftWriter(MODEL)

    assert failure_of(writer).reason == "not_configured"
    assert writer.model == MODEL
