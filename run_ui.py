#!/usr/bin/env python3
"""Запуск интерфейса fastrep из vendor."""
import sys
from pathlib import Path

# добавляем vendor к пути поиска модулей
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from importlib.metadata import distribution

# находим точку входа fastrep автоматически — по метаданным пакета
try:
    dist = distribution("fastrep")
except Exception:
    sys.exit(
        "fastrep не найден в vendor. Проверьте, что папка vendor на месте "
        "и лежит рядом с run_ui.py."
    )

commands = [ep for ep in dist.entry_points if ep.group == "console_scripts"]
ui = [ep for ep in commands if "ui" in ep.name.lower()]

if not ui:
    names = ", ".join(ep.name for ep in commands) or "(нет команд)"
    sys.exit(f"Не нашёл команду с 'ui' в имени. Доступные команды: {names}")

sys.exit(ui[0].load()())
