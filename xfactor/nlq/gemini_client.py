"""LlmClient backed by the Google Gemini API. The only module that knows about the provider."""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx2
from google import genai
from google.genai import errors, types

from xfactor.nlq.schema_prompt import schema_description
from xfactor.nlq.service import ANSWER_SYSTEM, ROWS_FOR_ANSWER, SQL_SCHEMA, SQL_SYSTEM, LlmError

DEFAULT_MODEL = "gemini-3.5-flash-lite"
TIMEOUT_MS = 25_000  # two calls per question must fit in Vercel's 60 s limit
log = logging.getLogger(__name__)


def api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def is_configured() -> bool:
    return bool(api_key())


class GeminiClient:
    def __init__(self, client: genai.Client | None = None) -> None:
        if client is None and not is_configured():
            raise LlmError("GEMINI_API_KEY is not set. Add it to .env and restart the app.")
        self.client = client or genai.Client(
            api_key=api_key(), http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        self.model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL

    def write_sql(self, question: str) -> dict[str, str]:
        raw = self._generate(SQL_SYSTEM + schema_description(), question, types.ThinkingLevel.MEDIUM,
                             response_mime_type="application/json", response_json_schema=SQL_SCHEMA)
        try:
            plan = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LlmError("The language model returned an unreadable reply. Try again.") from exc
        if not isinstance(plan, dict) or not all(isinstance(plan.get(k), str) for k in ("sql", "explanation")):
            raise LlmError("The language model returned an unexpected reply. Try again.")
        return plan

    def write_answer(self, question: str, sql: str, columns: list[str], rows: list[list[Any]]) -> str:
        payload = json.dumps({"columns": columns, "rows": rows[:ROWS_FOR_ANSWER],
                              "total_rows": len(rows)}, default=str)
        content = f"Question: {question}\n\nSQL that was run:\n{sql}\n\nResults (JSON):\n{payload}"
        return self._generate(ANSWER_SYSTEM, content, types.ThinkingLevel.LOW).strip()

    def _generate(self, system: str, content: str, level: types.ThinkingLevel, **extra: Any) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system, max_output_tokens=16000,
            thinking_config=types.ThinkingConfig(thinking_level=level), **extra)
        try:
            response = self.client.models.generate_content(model=self.model, contents=content, config=config)
        except errors.APIError as exc:
            log.warning("Gemini API error %s %s: %s", exc.code, exc.status, exc.message)
            raise LlmError(_friendly(exc)) from exc
        except httpx2.HTTPError as exc:
            log.warning("Could not reach the Gemini API: %s", type(exc).__name__)
            raise LlmError("Could not reach the language model. Check the connection and try again.") from exc
        finish = response.candidates[0].finish_reason if response.candidates else None
        if not response.text or (finish and finish.name != "STOP"):
            log.warning("Gemini gave no usable reply (finish reason: %s)", finish.name if finish else None)
            raise LlmError("The language model did not finish an answer. Try rephrasing the question.")
        return response.text


def _friendly(exc: errors.APIError) -> str:
    """Explain an API failure without exposing raw API text to visitors."""
    message = (exc.message or "").lower()
    if exc.code == 401 or (exc.code == 400 and "api key" in message):
        return "The Gemini API key was not accepted. Check GEMINI_API_KEY and restart the app."
    if exc.code == 403:
        return "The Gemini API key does not have permission for this request."
    if exc.code == 404:
        return "The configured Gemini model is not available to this API key."
    if exc.code == 429:
        return "The Gemini usage limit was reached. Wait a minute; if it continues, today's quota may be used up."
    if exc.code and exc.code >= 500:
        return "The language model is temporarily unavailable. Try again in a minute."
    return f"Language model error ({exc.code}). See the server log for details."
