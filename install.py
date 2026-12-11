#!/usr/bin/env python3
"""Установка пользовательской части трекера ."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import urllib.request

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")

SERVER_URL = "https://192.168.1.236:8443"

INSTALL_DIR = Path.home() / ".task_tracker"
SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
SRC_DIR = Path(__file__).resolve().parent

CONFIG_PATH = INSTALL_DIR / "config.json"


def install_packages() -> None:
    """Копирует fastrep (vendor) и скрипты из репозитория в ~/.task_tracker."""
    print("=== Копирование скриптов ===")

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
    # Windows 
    if IS_WINDOWS:
        old_bat = INSTALL_DIR / "fastrep-ui.bat"
        if old_bat.exists():
            old_bat.unlink()

        pythonw = Path(sys.executable).with_name("pythonw.exe")
        # на всякий случай: если pythonw не нашёлся, остаёмся на python.exe
        ui_python = pythonw if pythonw.is_file() else sys.executable

        launcher = INSTALL_DIR / "ttracker-ui.bat"
        launcher.write_text(
            f'@echo off\r\nstart "" "{ui_python}" "{INSTALL_DIR / "run_ui.py"}"\r\n',
            encoding="ascii",
        )
        create_shortcut()
        return

    # Linux
    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    launcher = bin_dir / "ttracker-ui"          
    launcher.write_text(
        f"#!/bin/sh\nexec python3 {INSTALL_DIR / 'run_ui.py'}\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)

    # удаляем лаунчер со старым именем от прошлых установок
    old_launcher = bin_dir / "fastrep-ui"
    if old_launcher.exists():
        old_launcher.unlink()

    if str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print()
        print("Внимание: команда ttracker-ui создана в ~/.local/bin,")
        print("но этой папки нет в PATH. Выполните:")
        print('  echo "export PATH=$HOME/.local/bin:$PATH" >> ~/.bashrc')
        print("  source ~/.bashrc")

def create_shortcut() -> None:
    """Ярлык «Трекер задач» на рабочем столе (только Windows)."""
    ps_script = (
        "$d = [Environment]::GetFolderPath('Desktop'); "
        "$s = (New-Object -ComObject WScript.Shell)"
        f".CreateShortcut(\"$d\\Трекер задач.lnk\"); "
        f"$s.TargetPath = '{INSTALL_DIR / 'ttracker-ui.bat'}'; "
        f"$s.WorkingDirectory = '{INSTALL_DIR}'; "
        f"$s.IconLocation = '{Path(sys.executable).with_name('pythonw.exe')}'; "
        "$s.Save()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True, capture_output=True,
        )
        print(f"Ярлык «Трекер задач» создан на рабочем столе.")
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"ВНИМАНИЕ: ярлык создать не удалось ({e}).")
        print(f"Интерфейс запускается вручную: {INSTALL_DIR / 'ttracker-ui.bat'}")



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
    python = sys.executable
    script = INSTALL_DIR / "task_tracker.py"
    cmd_tr = f'"{python}" "{script}"'

    def create_scheduled_task(task_name: str, day: str, time: str) -> bool:
        """Создаёт еженедельную задачу в Планировщике Windows."""
        cmd = [
            "schtasks", "/create",
            "/tn", task_name,
            "/tr", cmd_tr,
            "/sc", "weekly",
            "/d", day,
            "/st", time,
            "/f",
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            print(f"Задача '{task_name}' создана в Планировщике Windows ({day} {time}).")
        except subprocess.CalledProcessError as e:
            print(f"ВНИМАНИЕ: не удалось создать задачу '{task_name}' ({e}).")
            print("Вывод schtasks:", e.stdout, e.stderr)
            return False

        verify = subprocess.run(
            ["schtasks", "/query", "/tn", task_name, "/v", "/fo", "list"],
            capture_output=True, text=True,
        )
        if str(script) in verify.stdout and str(python) in verify.stdout:
            print(f"Проверка пути задачи '{task_name}': OK.")
            return True
        print(f"ВНИМАНИЕ: в задаче '{task_name}' записан искажённый путь, перезапустите установку.")
        return False

    if IS_WINDOWS:
        ok1 = create_scheduled_task("TaskTrackerSync", "WED", "09:00")
        ok2 = create_scheduled_task("TaskTrackerSyncRetry", "TUE", "15:30")
        if not (ok1 and ok2):
            print("ВНИМАНИЕ: часть задач не создана.")
        return

    # Linux: systemd user timer
    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    service = (SRC_DIR / "task_tracker.service").read_text(encoding="utf-8")
    service = service.replace("__PYTHON__", python).replace("__SCRIPT__", str(script))
    (SYSTEMD_DIR / "task_tracker.service").write_text(service, encoding="utf-8")
    shutil.copy(SRC_DIR / "task_tracker.timer", SYSTEMD_DIR / "task_tracker.timer")

    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(
            ["systemctl", "--user", "enable", "--now", "task_tracker.timer"],
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"ВНИМАНИЕ: не удалось включить таймер ({e}).")
        print("Проверьте вручную: systemctl --user status task_tracker.timer")



def main() -> None:
    install_packages()
    make_launcher()
    registration()
    services()
    print("\nУстановка завершена.")
    print("Записи отправляются на сервер во вторник в 15:30 и по средам в 9:00")

    if IS_LINUX:
        print("Открыть трекер можно:")
        print("Из терминала командой")
        print("  ttracker-ui")
        print()
        print("Сейчас отправка задач на сервер работает, если вы вошли в систему.")
        print("Чтобы отправка срабатывала автоматически (в том числе после перезагрузки),")
        print("включите linger — достаточно выполнить одну команду:")
        print("  sudo loginctl enable-linger $USER")

    if IS_WINDOWS:
        print("Открыть трекер можно:")
        print("Нажав на ярлык «Трекер задач» на рабочем столе.")
        print()
        print("Сейчас отправка задач на сервер работает, если вы вошли в систему.")
        print("Если нужно, чтобы синхронизация шла без входа, откройте ")
        print("Планировщик задач → TaskTrackerSync → «Свойства» → ")
        print("→ «Выполнять вне зависимости от регистрации пользователя» (потребуются права администратора).")



if __name__ == "__main__":
    main()
