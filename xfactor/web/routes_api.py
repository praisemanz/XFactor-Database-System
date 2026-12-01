"""JSON API for groups of 2–3: read and edit every table without the HTML forms."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request
from sqlalchemy.exc import IntegrityError, OperationalError

from xfactor.db import session_scope
from xfactor.repository.crud import MODELS, TableRepository
from xfactor.web import can_edit
from xfactor.web.routes_tables import _friendly, _pk_from_path, _pk_of

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.route("/", strict_slashes=False)
def index():
    with session_scope() as db:
        tables = []
        for name in sorted(MODELS):
            repo = TableRepository(db, name)
            _, total = repo.list(per_page=1)
            tables.append({"table": name, "rows": total})
    return jsonify({
        "tables": tables,
        "read": "GET /api/tables/<table>",
        "one": "GET /api/tables/<table>/<id>",
        "create": "POST /api/tables/<table>",
        "update": "PUT /api/tables/<table>/<id>",
        "delete": "DELETE /api/tables/<table>/<id>",
    })


@bp.route("/tables/<table>")
def list_rows(table: str):
    if table not in MODELS:
        abort(404)
    search = request.args.get("q", "").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    with session_scope() as db:
        repo = TableRepository(db, table)
        rows, total = repo.list(search=search, page=page, per_page=50)
        payload = [_row(repo, row) for row in rows]
    return jsonify({
        "table": table,
        "total": total,
        "page": page,
        "pages": max((total + 49) // 50, 1),
        "rows": payload,
    })


@bp.route("/tables/<table>/<pk>")
def get_row(table: str, pk: str):
    if table not in MODELS:
        abort(404)
    with session_scope() as db:
        repo = TableRepository(db, table)
        obj = repo.get(_pk_from_path(repo, pk))
        if obj is None:
            abort(404)
        payload = _row(repo, obj)
    return jsonify(payload)


@bp.route("/tables/<table>", methods=["POST"])
def create_row(table: str):
    if table not in MODELS:
        abort(404)
    _require_editor()
    try:
        with session_scope() as db:
            repo = TableRepository(db, table)
            obj = repo.create(_as_form(request.get_json(silent=True)))
            payload = _row(repo, obj)
            payload["id"] = _pk_of(repo, obj)
        return jsonify(payload), 201
    except (ValueError, IntegrityError, OperationalError) as exc:
        return jsonify({"error": _friendly(exc)}), 400


@bp.route("/tables/<table>/<pk>", methods=["PUT"])
def update_row(table: str, pk: str):
    if table not in MODELS:
        abort(404)
    _require_editor()
    try:
        with session_scope() as db:
            repo = TableRepository(db, table)
            obj = repo.update(_pk_from_path(repo, pk), _as_form(request.get_json(silent=True)))
            if obj is None:
                abort(404)
            payload = _row(repo, obj)
        return jsonify(payload)
    except (ValueError, IntegrityError, OperationalError) as exc:
        return jsonify({"error": _friendly(exc)}), 400


@bp.route("/tables/<table>/<pk>", methods=["DELETE"])
def delete_row(table: str, pk: str):
    if table not in MODELS:
        abort(404)
    _require_editor()
    try:
        with session_scope() as db:
            repo = TableRepository(db, table)
            deleted = repo.delete(_pk_from_path(repo, pk))
        if not deleted:
            abort(404)
        return jsonify({"deleted": True, "table": table, "id": pk})
    except (IntegrityError, OperationalError) as exc:
        return jsonify({"error": _friendly(exc)}), 400


def _require_editor() -> None:
    if not can_edit():
        abort(403, "Log in as editor to change data.")


def _as_form(payload: object) -> dict[str, str]:
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    out: dict[str, str] = {}
    for key, value in payload.items():
        if isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif value is None:
            out[key] = ""
        else:
            out[key] = str(value)
    return out


def _row(repo: TableRepository, obj: object) -> dict:
    data = {}
    for column in repo.columns():
        value = getattr(obj, column.name)
        if isinstance(value, date):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        data[column.name] = value
    return data
