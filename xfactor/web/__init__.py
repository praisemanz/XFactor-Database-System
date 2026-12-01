"""Flask GUI. Run locally with:  python -m xfactor.web"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, session
from sqlalchemy.exc import InterfaceError, OperationalError

from xfactor.db import DatabaseConfigError

PUBLIC_STATIC = Path(__file__).resolve().parents[2] / "public" / "static"

TABLE_LABELS = {
    "act": "Acts",
    "artist": "Artists",
    "category": "Categories",
    "episode": "Episodes",
    "hometown": "Hometowns",
    "live_show": "Live shows",
    "mentorship": "Mentorships",
    "mentorship_assistant": "Assistants",
    "music_release": "Releases",
    "performance": "Performances",
    "person": "People",
    "series": "Series",
    "series_act": "Finalists",
    "series_judge": "Judges",
    "series_presenter": "Presenters",
    "song": "Songs",
}


def create_app() -> Flask:
    # public/ is served by the CDN on Vercel; locally Flask serves the same files.
    app = Flask(__name__, static_folder=str(PUBLIC_STATIC), static_url_path="/static")
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(16)
    app.config["EDIT_PASSWORD"] = os.getenv("EDIT_PASSWORD")  # set when deployed publicly

    from xfactor.web.routes_api import bp as api_bp
    from xfactor.web.routes_ask import bp as ask_bp
    from xfactor.web.routes_reports import bp as reports_bp
    from xfactor.web.routes_tables import bp as tables_bp

    app.register_blueprint(reports_bp)
    app.register_blueprint(tables_bp)
    app.register_blueprint(ask_bp)
    app.register_blueprint(api_bp)
    app.jinja_env.globals["zip"] = zip

    @app.before_request
    def csrf_protect() -> None:
        if request.path.startswith("/api"):
            return
        if request.method == "POST":
            token = session.get("csrf_token")
            if not token or token != request.form.get("csrf_token"):
                abort(400, "Invalid or missing CSRF token. Reload the page and try again.")

    @app.errorhandler(DatabaseConfigError)
    @app.errorhandler(OperationalError)
    @app.errorhandler(InterfaceError)
    def database_unavailable(exc: Exception):
        app.logger.error("Database unavailable: %s", exc, exc_info=exc)  # details stay in the log
        message = "The database can't be reached right now. The site's log has the reason."
        if request.path.startswith("/api"):
            return jsonify({"error": message}), 503
        return render_template("message.html", message=message), 503

    @app.context_processor
    def inject_globals() -> dict:
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        from xfactor.repository.crud import MODELS
        return {
            "csrf_token": session["csrf_token"],
            "table_names": sorted(MODELS),
            "table_labels": TABLE_LABELS,
            "can_edit": can_edit(),
        }

    return app


def can_edit() -> bool:
    """Writes are open locally; when EDIT_PASSWORD is set (public deploy) a login is needed."""
    from flask import current_app
    return not current_app.config.get("EDIT_PASSWORD") or session.get("editor") is True
