"""'Ask the database' page: natural-language questions answered from the database via Gemini."""
from __future__ import annotations

from flask import Blueprint, render_template, request

from xfactor.nlq import gemini_client
from xfactor.nlq.service import LlmError, ask

bp = Blueprint("ask", __name__)

EXAMPLES = (
    "Which mentor has won the most series?",
    "What songs did One Direction perform in the live shows?",
    "Which series had the highest average viewers, and who won it?",
    "Which former contestants had the most UK number one singles?",
    "Which song was performed most often across all series?",
)


@bp.route("/ask", methods=["GET", "POST"])
def ask_page():
    answer, error = None, None
    configured = gemini_client.is_configured()
    question = request.form.get("question", "") if request.method == "POST" else request.args.get("q", "")
    if request.method == "POST" and configured:
        try:
            answer = ask(question, gemini_client.GeminiClient())
        except LlmError as exc:
            error = str(exc)
    return render_template("ask.html", answer=answer, error=error, question=question,
                           examples=EXAMPLES, configured=configured)
