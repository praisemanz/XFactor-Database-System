"""The Ask page with a stubbed model and a real database."""
import pytest

import xfactor.nlq.gemini_client as gemini_client
from xfactor.nlq.service import LlmError
from xfactor.web import create_app


@pytest.fixture()
def client(loaded_db):
    app = create_app()
    app.config.update(TESTING=True, EDIT_PASSWORD=None)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["csrf_token"] = "abc"
    return client


def test_shows_friendly_model_error(client, monkeypatch):
    class Failing:
        def write_sql(self, question):
            raise LlmError("The free limit was reached.")

    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(gemini_client, "GeminiClient", Failing)
    page = client.post("/ask", data={"csrf_token": "abc", "question": "hi"}).get_data(as_text=True)
    assert "The free limit was reached." in page


def test_asks_for_key_when_not_configured(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    page = client.get("/ask").get_data(as_text=True)
    assert "GEMINI_API_KEY" in page and "Claude" not in page
