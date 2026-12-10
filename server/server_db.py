"""Слой базы данных сервера трекера задач.

База — SQLite-файл в data/server.db. При первом запуске создаётся схема.
Все записи клиентов хранятся в таблице entries с уникальным индексом
на (user_name, local_id).
"""

import os
import sqlite3

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "server.db"
)


def get_connection():
    """Соединение с базой"""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Создаёт схему, если базы ещё нет."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                name         TEXT PRIMARY KEY,
                registered_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_name   TEXT NOT NULL,
                local_id    INTEGER NOT NULL,
                project     TEXT NOT NULL,
                description TEXT NOT NULL,
                date        TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                FOREIGN KEY (user_name) REFERENCES users (name),
                UNIQUE (user_name, local_id)
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_entries_date
            ON entries (date)
            """
        )
        columns = [
            row["name"] for row in conn.execute("PRAGMA table_info(entries)").fetchall()
        ]
        if "status" not in columns:
            conn.execute(
                "ALTER TABLE entries "
                "ADD COLUMN status TEXT NOT NULL DEFAULT ''"
            )



def user_exists(name):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE name = ?", (name,)
        ).fetchone()
        return row is not None


def register_user(name):
    """Регистрирует пользователя, если он ещё не зарегистрирован."""
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO users (name, registered_at)
                VALUES (?, datetime('now'))
                ON CONFLICT (name) DO NOTHING
                """,
                (name, ), 
            )
    finally:
        conn.close()


def upsert_entries(user_name, records):
    """Вставляет (или обновляет) пачку записей одного пользователя.

    Каждая запись — словарь с ключами local_id, project, description,
    date, updated_at. Возвращает количество записей.
    """
    conn = get_connection()
    try:
        with conn:
            conn.executemany(
                """
                INSERT INTO entries
                    (user_name, local_id, project, description,
                    date, updated_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (user_name, local_id) DO UPDATE SET
                    project     = excluded.project,
                    description = excluded.description,
                    date        = excluded.date,
                    updated_at  = excluded.updated_at,
                    status      = excluded.status
                """,
                [
                    (
                        user_name,
                        r["local_id"],
                        r["project"],
                        r["description"],
                        r["date"],
                        r["updated_at"],
                        r.get("status"),#, ""),
                    )
                    for r in records
                ],
            )
            return len(records)
    finally:
        conn.close()


def entries_for_week(week_start, week_end):
    """Все записи за период [week_start, week_end] включительно."""
    conn = get_connection()
    try:
        with conn:
            return conn.execute(
                """
                SELECT user_name, local_id, project, description, date, status
                FROM entries
                WHERE date >= ? AND date <= ?
                ORDER BY user_name, date
                """,
                (week_start, week_end),
            ).fetchall()
    finally:
        conn.close()
