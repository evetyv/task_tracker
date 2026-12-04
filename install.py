#!/usr/bin/env python3
"""Установка пользовательской части трекера"""
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
import site

SERVER_URL = "http://192.168.1.236:8000"

INSTALL_DIR = Path.home() / ".task_tracker"
SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
SRC_DIR = Path(__file__).parent

CONFIG_PATH = INSTALL_DIR / "config.json"
SCRIPT_DST = INSTALL_DIR / "task_tracker.py"

def install_packages() -> None:
    print("=== Установка зависимостей ===")
    result = subprocess.run(
        ["pip3", "install", "--user", "--quiet", "fastrep"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print("Не удалось установить зависимости:")
        print(result.stderr)
        sys.exit(1)

    # русифицированный шаблон поверх установленной версии
    dst = (Path(site.getusersitepackages()) / "fastrep"
        / "ui" / "templates" / "index.html")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC_DIR / "index.html", dst)
    print(f"Интерфейс русифицирован: {dst}")


def registration() -> None:
    user_name = input("Ваши фамилия и имя: ").strip()
    if not user_name:
        sys.exit("Имя не может быть пустым")

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)

    cfg = {
        "user_name": user_name,
        "db_path": str(Path.home() / ".fastrep" / "fastrep.db"),
        "server_url": SERVER_URL,
    }
    CONFIG_PATH.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    payload = json.dumps({"user_name": user_name}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
    SERVER_URL.rstrip("/") + "/register",
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)

    try:
        with urllib.request.urlopen(req, timeout=10):
            print("Имя зарегистрировано на сервере")
    except Exception as e:
        print(f"ВНИМАНИЕ: сервер недоступен ({e}). Конфиг сохранён, регистрация не прошла.")

def services() -> None:
    # функциональный скрипт кладём на машину
    shutil.copy(SRC_DIR / "task_tracker.py", SCRIPT_DST)

    # юнит-файлы с реальными путями
    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    python = sys.executable
    service = (SRC_DIR / "task_tracker.service").read_text(encoding="utf-8")
    service = service.replace("__PYTHON__", python).replace(
        "__SCRIPT__", str(SCRIPT_DST))
    (SYSTEMD_DIR / "task_tracker.service").write_text(service, encoding="utf-8")
    shutil.copy(SRC_DIR / "task_tracker.timer", SYSTEMD_DIR / "task_tracker.timer")

    # перечитать юниты и включить таймер
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(
        ["systemctl", "--user", "enable", "--now", "task_tracker.timer"],
        check=True)

def main() -> None:
    install_packages()
    registration()
    services()
    print()
    print("Установка завершена.")
    print("Ваши записи отправляются на сервер автоматически по средам в 9:00.")
    print("Открыть трекер можно из терминала командой:")
    print("  fastrep-ui")
    print()
    print("Сейчас отправка задач на сервер работает, если вы вошли в систему.")
    print("Чтобы он срабатывал автоматически (в том числе после перезагрузки),")
    print("включите linger — достаточно выполнить одну команду:")
    print("  sudo loginctl enable-linger $USER")
    print("(понадобится ввести пароль).")


    #exe = shutil.which("fastrep-ui") or str(Path.home() / ".local/bin/fastrep-ui")
    #if Path(exe).exists() or shutil.which("fastrep-ui"):
    #    subprocess.run([exe])


if __name__ == "__main__":
    main()