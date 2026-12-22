import io
import json

import pytest

from vtb import run


def answer(monkeypatch, *chunks):
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
    monkeypatch.setattr(run, "open_stream", lambda *_: (io.BytesIO(body.encode()), 0.0))
    return run.ask("http://localhost", "none", {})


def chunk(finish=None, **delta):
    return {"choices": [{"delta": delta, "finish_reason": finish}]}


def test_joins_a_call_that_arrives_in_parts(monkeypatch):
    got = answer(
        monkeypatch,
        chunk(role="assistant", content=""),
        chunk(tool_calls=[{"index": 0, "function": {"name": "end_call", "arguments": '{"rea'}}]),
        chunk(tool_calls=[{"index": 0, "function": {"arguments": 'son": "done"}'}}]),
        chunk(finish="tool_calls"),
    )
    assert got["tool_calls"] == [{"name": "end_call", "arguments": '{"reason": "done"}'}]


def test_error_inside_the_stream_is_raised(monkeypatch):
    with pytest.raises(RuntimeError, match="context length exceeded"):
        answer(monkeypatch, {"error": {"message": "context length exceeded"}})


def test_answer_that_breaks_off_is_raised(monkeypatch):
    with pytest.raises(RuntimeError, match="no complete answer"):
        answer(monkeypatch, chunk(content="Your appoint"))
