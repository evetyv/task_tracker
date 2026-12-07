#!/usr/bin/env python3
"""Установка пользовательской части трекера (без pip)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import urllib.request

SERVER_URL = "http://192.168.1.236:8000"

INSTALL_DIR = Path.home() / ".task_tracker"
SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
SRC_DIR = Path(__file__).resolve().parent

CONFIG_PATH = INSTALL_DIR / "config.json"


def install_packages() -> None:
    """Копирует fastrep (vendor) и скрипты из репозитория в ~/.task_tracker."""
    print("=== Копирование fastrep и скриптов ===")

    if not (SRC_DIR / "vendor" / "fastrep").exists():
        sys.exit("В репозитории нет папки vendor/fastrep — проверьте, что клонировали репозиторий целиком.")

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)

    for item in ("vendor", "task_tracker.py", "run_ui.py"):
        src = SRC_DIR / item
        dst = INSTALL_DIR / item
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)

    print(f"Файлы скопированы в {INSTALL_DIR}.")


def make_launcher() -> None:
    """Создаёт команду fastrep-ui без установки пакета."""
    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    launcher = bin_dir / "fastrep-ui"
    launcher.write_text(
        f"#!/bin/sh\nexec python3 {INSTALL_DIR / 'run_ui.py'}\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)

    if str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print()
        print("Внимание: команда fastrep-ui создана в ~/.local/bin,")
        print("но этой папки нет в PATH. Выполните:")
        print('  echo "export PATH=$HOME/.local/bin:$PATH" >> ~/.bashrc')
        print("  source ~/.bashrc")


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
    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    python = sys.executable
    script = INSTALL_DIR / "task_tracker.py"
    service = (SRC_DIR / "task_tracker.service").read_text(encoding="utf-8")
    service = service.replace("__PYTHON__", python).replace("__SCRIPT__", str(script))
    (SYSTEMD_DIR / "task_tracker.service").write_text(service, encoding="utf-8")
    shutil.copy(SRC_DIR / "task_tracker.timer", SYSTEMD_DIR / "task_tracker.timer")

    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(
            ["systemctl", "--user", "enable", "--now", "task_tracker.timer"],
            check=True)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"ВНИМАНИЕ: не удалось включить таймер ({e}).")
        print("Проверьте вручную: systemctl --user status task_tracker.timer")


def main() -> None:
    install_packages()
    make_launcher()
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


if __name__ == "__main__":
    main()
