"""Read-only REST API для аналитики серверной базы трекера задач.

Все запросы — только SELECT (соединение открывается в режиме mode=ro).
Авторизация — API-токен из переменной окружения ANALYTICS_API_TOKEN.
"""

import hmac
import os
import sqlite3
from datetime import datetime

from flask import Blueprint, jsonify, request

from server_db import DB_PATH

analytics_bp = Blueprint("analytics", __name__)


def get_ro_connection():
    """Соединение с базой только для чтения."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.row_factory = sqlite3.Row
    return conn


def check_token() -> bool:
    """Проверяет токен из заголовка Authorization: Bearer <token> или X-API-Token."""
    expected = os.environ.get("ANALYTICS_API_TOKEN", "")
    if not expected:
        return False
    auth = request.headers.get("Authorization", "")
    token = auth[7:].strip() if auth.startswith("Bearer ") else ""
    token = token or request.headers.get("X-API-Token", "")
    return hmac.compare_digest(token, expected)


def deny():
    return jsonify(error="unauthorized"), 401


def date_filter():
    """Разбирает ?from=YYYY-MM-DD&to=YYYY-MM-DD.

    Возвращает (where, params, err): готовую часть SQL, список параметров
    и ответ с ошибкой (или None, если ошибок нет).
    """
    d_from = request.args.get("from", "")
    d_to = request.args.get("to", "")
    for raw, name in ((d_from, "from"), (d_to, "to")):
        if raw:
            try:
                datetime.strptime(raw, "%Y-%m-%d")
            except ValueError:
                return None, None, (
                    jsonify(error=f"Неверный формат {name}, нужен YYYY-MM-DD"),
                    400,
                )
    clauses, params = [], []
    if d_from:
        clauses.append("date >= ?")
        params.append(d_from)
    if d_to:
        clauses.append("date <= ?")
        params.append(d_to)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params, None


def query(sql, params=()):
    """Выполняет SELECT, возвращает строки списком словарей."""
    conn = get_ro_connection()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


@analytics_bp.route("/api/analytics/summary")
def summary():
    if not check_token():
        return deny()
    where, params, err = date_filter()
    if err:
        return err
    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    extra_today = (" AND " + where[7:]) if where else ""
    conn = get_ro_connection()
    try:
        return jsonify(
            users=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            total_entries=conn.execute(
                "SELECT COUNT(*) FROM entries" + where, params
            ).fetchone()[0],
            entries_today=conn.execute(
                "SELECT COUNT(*) FROM entries WHERE date = ?" + extra_today,
                [today] + params,
            ).fetchone()[0],
            entries_month=conn.execute(
                "SELECT COUNT(*) FROM entries WHERE substr(date, 1, 7) = ?"
                + extra_today,
                [month] + params,
            ).fetchone()[0],
        )
    finally:
        conn.close()


@analytics_bp.route("/api/analytics/users")
def by_users():
    if not check_token():
        return deny()
    where, params, err = date_filter()
    if err:
        return err
    return jsonify(query(
        "SELECT user_name, COUNT(*) AS entries FROM entries"
        + where + " GROUP BY user_name ORDER BY entries DESC",
        params,
    ))


@analytics_bp.route("/api/analytics/projects")
def by_projects():
    if not check_token():
        return deny()
    where, params, err = date_filter()
    if err:
        return err
    return jsonify(query(
        "SELECT project, COUNT(*) AS entries FROM entries"
        + where + " GROUP BY project ORDER BY entries DESC",
        params,
    ))


@analytics_bp.route("/api/analytics/activity")
def activity():
    if not check_token():
        return deny()
    where, params, err = date_filter()
    if err:
        return err
    return jsonify(
        by_day=query(
            "SELECT date, COUNT(*) AS entries FROM entries"
            + where + " GROUP BY date ORDER BY date",
            params,
        ),
        by_month=query(
            "SELECT substr(date, 1, 7) AS month, COUNT(*) AS entries FROM entries"
            + where + " GROUP BY substr(date, 1, 7) ORDER BY month",
            params,
        ),
    )


@analytics_bp.route("/api/analytics/top-users")
def top_users():
    if not check_token():
        return deny()
    where, params, err = date_filter()
    if err:
        return err
    try:
        limit = min(max(int(request.args.get("limit", "10")), 1), 50)
    except ValueError:
        limit = 10
    return jsonify(query(
        "SELECT user_name, COUNT(*) AS entries FROM entries"
        + where + " GROUP BY user_name ORDER BY entries DESC LIMIT ?",
        params + [limit],
    ))
