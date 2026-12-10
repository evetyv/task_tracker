#!/usr/bin/env python3
"""Синхронизация локальной базы fastrep с сервером трекера задач."""
import json
import sqlite3
import sys
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

TABLE_NAME = "logs"

CFG_PATH = Path.home() / ".task_tracker" / "config.json"
LOG_PATH = Path.home() / ".task_tracker" / "sync.log"


def read_config() -> dict:
    """Читает конфиг, берет оттуда имя пользователя, путь к локальной бд, адрес сервера."""
    if not CFG_PATH.exists():
        print("Конфиг не найден.")
        sys.exit(1)
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def get_unsynced_records(db_path: Path) -> list[dict]:
    """Возвращает записи, которые ещё не отправлялись на сервер."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"SELECT id AS local_id, project, description, date, "
        f"created_at AS updated_at, status "
        f"FROM {TABLE_NAME} WHERE synced = 0 ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_synced(db_path: Path, ids: list[int]) -> None:
    """Помечает записи как успешно отправленные."""
    if not ids:
        return
    conn = sqlite3.connect(db_path)
    conn.execute(
        f"UPDATE {TABLE_NAME} SET synced = 1 WHERE id IN ({','.join('?' * len(ids))})",
        ids,
    )
    conn.commit()
    conn.close()


def send_records(server_url: str, user_name: str, records: list[dict]) -> dict | None:
    """Отправляет записи на сервер, возвращает ответ сервера."""
    payload = json.dumps(
        {"user_name": user_name, "records": records},
        ensure_ascii=False,
    ).encode("utf-8")

    req = urllib.request.Request(
        server_url.rstrip("/") + "/sync",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            answer = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"Сервер отклонил запрос ({e.code}): {body}")
        return None
    except Exception as e:
        print(f"Ошибка отправки: {e}")
        return None

    if "accepted" not in answer:
        print(f"Неожиданный ответ сервера: {answer}")
        return None
    return answer


def main() -> None:
    cfg = read_config()
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log = LOG_PATH.open("a", encoding="utf-8")
    ts = lambda: f"{datetime.now():%Y-%m-%d %H:%M:%S}"

    try:
        db_path = Path(cfg["db_path"])
        if not db_path.exists():
            log.write(f"{ts()} | БД fastrep не найдена\n")
            return

        records = get_unsynced_records(db_path)
        log.write(f"{ts()} | несинхронизированных записей: {len(records)}\n")
        if not records:
            return

        answer = send_records(cfg["server_url"], cfg["user_name"], records)
        if answer is None:
            log.write(f"{ts()} | ошибка отправки, записи остались несинхронизированными\n")
            return

        accepted = answer.get("accepted", 0)
        if accepted == len(records):
            ids = [r["local_id"] for r in records]
            mark_synced(db_path, ids)
            log.write(f"{ts()} | отправлено: {accepted}, помечены id: {ids}\n")
        else:
            log.write(f"{ts()} | принято {accepted} из {len(records)}, ничего не помечено: {answer}\n")

    finally:
        log.close()


if __name__ == "__main__":
    main()
