#!/usr/bin/env python3
"""Синхронизация локальной базы fastrep с сервером трекера задач."""
import json
import sqlite3
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
import urllib.error

TABLE_NAME = "logs"  

CFG_PATH = Path.home() / ".task_tracker" / "config.json"
MARK_PATH = Path.home() / ".task_tracker" / "last_sent_id"
LOG_PATH = Path.home() / ".task_tracker" / "sync.log"


def read_config() -> dict:
    """Читает конфиг, берет оттуда имя пользователя, путь к локальной бд, адрес сервера."""
    if not CFG_PATH.exists():
        print("Конфиг не найден.")
        sys.exit(1)
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def get_records(db_path: Path) -> tuple[list[dict], int]:
    """Возвращает новые записи, id последней отправленной записи"""
    mark = int(MARK_PATH.read_text()) if MARK_PATH.exists() else 0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"SELECT id AS local_id, project, description, date, "
        f"created_at AS updated_at "
        f"FROM {TABLE_NAME} WHERE id > ? ORDER BY id",
        (mark,),
    ).fetchall()

    conn.close()
    return [dict(r) for r in rows], mark


def send_records(server_url: str, user_name: str, records: list[dict]) -> dict | None:
    """Отправляет записи на сервер, возвращает ответ сервера."""
    payload = json.dumps(
        {"user_name": user_name, "records": records},
        ensure_ascii=False,
    ).encode("utf-8") #делаем json строку из словаря с записью из локальной бд

    req = urllib.request.Request(
        server_url.rstrip("/") + "/sync",
        data=payload,           #описание тела запроса
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            answer = json.loads(resp.read()) #отправка запроса и получение ответа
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


def update_last_check(new_id: int) -> None:
    """Пишет новый id последней отправленной записи в файл."""
    MARK_PATH.write_text(str(new_id))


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

        records, mark = get_records(db_path)
        log.write(f"{ts()} | получено записей: {len(records)}, id последней отправленной записи: {mark}\n")
        if not records:
            return

        answer = send_records(cfg["server_url"], cfg["user_name"], records)
        if answer is None:
            log.write(f"{ts()} | ошибка отправки, id последней отправленной записи не изменён ({mark})\n")
            return

        accepted = answer.get("accepted", 0)
        if accepted == len(records):
            update_last_check(max(r["local_id"] for r in records))
            log.write(f"{ts()} | отправлено: {accepted}, "
                      f"метка: {mark} -> {max(r['local_id'] for r in records)}\n")
        else:
            log.write(f"{ts()} | принято {accepted} из {len(records)}, метка не сдвинута: {answer}\n")

    finally:
        log.close()

if __name__ == "__main__":
    main()