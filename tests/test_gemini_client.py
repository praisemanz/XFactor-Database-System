"""GeminiClient: request shape, parsing and error translation (only the remote API is faked)."""
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors

from xfactor.nlq.gemini_client import GeminiClient
from xfactor.nlq.service import LlmError


class FakeModels:
    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _client(outcome):
    models = FakeModels(outcome)
    return GeminiClient(client=SimpleNamespace(models=models)), models


def _reply(text, finish="STOP"):
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))])


def _api_error(code, message="internal detail", status="X"):
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": message, "status": status}})


def test_write_sql_sends_schema_and_parses_json():
    client, models = _client(_reply('{"sql": "SELECT 1", "explanation": "one"}'))
    assert client.write_sql("q?") == {"sql": "SELECT 1", "explanation": "one"}
    config = models.calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert "TABLE performance(" in config.system_instruction
    assert models.calls[0]["contents"] == "q?"


def test_write_answer_includes_rows():
    client, models = _client(_reply("  Leona Lewis.  "))
    assert client.write_answer("Who?", "SELECT x", ["winner"], [["Leona Lewis"]]) == "Leona Lewis."
    assert "Leona Lewis" in models.calls[0]["contents"]


@pytest.mark.parametrize("error, expected", [
    (_api_error(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT"), "API key"),
    (_api_error(401), "API key"),
    (_api_error(403), "permission"),
    (_api_error(404), "model"),
    (_api_error(429, "quota", "RESOURCE_EXHAUSTED"), "limit"),
    (_api_error(503), "temporarily"),
    (_api_error(400), "error (400)"),
    (httpx2.ConnectError("no network"), "reach"),
    (httpx2.ReadTimeout("slow"), "reach"),
])
def test_api_failures_become_friendly_errors(error, expected):
    client, _ = _client(error)
    with pytest.raises(LlmError) as caught:
        client.write_sql("q")
    assert expected in str(caught.value)
    assert "internal detail" not in str(caught.value)


@pytest.mark.parametrize("reply", [
    _reply("not json"), _reply("[]"), _reply('{"sql": 5, "explanation": "x"}'),
    _reply(None, "SAFETY"), _reply('{"sql": "SEL', "MAX_TOKENS"),
    SimpleNamespace(text=None, candidates=None),
])
def test_unusable_replies_become_friendly_errors(reply):
    client, _ = _client(reply)
    with pytest.raises(LlmError):
        client.write_sql("q")


def test_missing_key_is_a_friendly_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(LlmError, match="GEMINI_API_KEY"):
        GeminiClient()
