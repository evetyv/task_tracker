"""Формирование недельного отчёта (Excel, 2 листа с группировкой по людям\по задачам)."""

import os
import smtplib
import ssl
from datetime import date, timedelta
from email.message import EmailMessage
import re

from apscheduler.schedulers.background import BackgroundScheduler
from openpyxl import Workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from dotenv import load_dotenv
load_dotenv()

import server_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SNAPSHOTS_DIR = os.path.join(BASE_DIR, "data", "snapshots")

FONT_NAME = "Times New Roman"
FONT_SIZE = 14
DEPARTMENT = "ИБиРП"          

_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def week_bounds(today=None):
    """Границы отчётной недели: прошедшая среда — прошедший вторник."""
    today = today or date.today()
    return today - timedelta(days=7), today - timedelta(days=1)

def _fmt_date(iso_date):
    """'2026-11-26' -> '26.11.2026'"""
    y, m, d = str(iso_date).split("-")
    return f"{d}.{m}.{y}"


def _cell(ws, row, col, value=None, *, bold=False, center=False, border=False):
    """Ячейка с общим стилем отчёта: Times New Roman 14, по центру по высоте."""
    c = ws.cell(row=row, column=col)
    if value is not None:
        c.value = value
    c.font = Font(name=FONT_NAME, size=FONT_SIZE, bold=bold)
    c.alignment = Alignment(
        horizontal="center" if center else "left",
        vertical="center",
        wrap_text=True,
    )
    if border:
        c.border = _BORDER
    return c


_norm_cache = {}

def normalize_type(value):
    """Приводит названия одной задачи, написанные по-разному, к единому виду для группировки.

    Чистит пробелы и пунктуацию по краям, схлопывает двойные пробелы.
    Гарантирует, что варианты, совпадающие без учёта регистра,
    ё/е и пунктуации ('вкс', 'ВКС ', 'вк с') вернутся одной строкой —
    первым встреченным написанием.
    """
    s = str(value).replace("\u00a0", " ")   # неразрывный пробел из Word/Excel
    s = re.sub(r"\s+", " ", s)              # табы, переводы строк -> пробел
    s = s.strip(" \t.,;:-—")                # края: пробелы и случайная пунктуация
    if not s:
        return ""

    # ключ: всё, что делает варианты неразличимыми для группировки
    key = s.casefold().replace("ё", "е")
    key = re.sub(r"[^\w\s]+", " ", key)     # 'вкс-подготовка' == 'вкс подготовка'
    key = re.sub(r"\s+", " ", key).strip()

    if key not in _norm_cache:
        _norm_cache[key] = s                # первое написание становится «лицом» группы
    return _norm_cache[key]



def _write_grouped_sheet(ws, title, header, groups, center_cols=()):
    """Лист: заголовок отчёта, отдел, шапка, затем для каждой группы —
    объединённый заголовок (жирный) и её строки, после группы — пустая строка."""
    n_cols = len(header)

    # Заголовок листа и отдел — обычным шрифтом, без жирного
    _cell(ws, 1, 1, title)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
    header_row = 2
    if DEPARTMENT:
        _cell(ws, header_row, 1, f"Отдел: {DEPARTMENT}")
        ws.merge_cells(start_row=header_row, start_column=1,
                       end_row=header_row, end_column=n_cols)
        header_row += 1

    # Шапка таблицы — без жирного, но с рамками
    for col, text in enumerate(header, start=1):
        _cell(ws, header_row, col, text, center=(col in center_cols),
              border=True)

    r = header_row + 1
    for group_title, rows in groups:
        # Заголовок группы — единственное жирное место на листе
        _cell(ws, r, 1, group_title, bold=True)
        ws.merge_cells(start_row=r, start_column=1,
                       end_row=r, end_column=n_cols)
        r += 1
        for row in rows:
            for col, value in enumerate(row, start=1):
                _cell(ws, r, col, value, center=(col in center_cols),
                      border=True)
            r += 1
        r += 1  # пустая строка после группы

    # Ширина колонок: merged пропускаем, датам — фиксированная ширина
    widths = {}
    for row_cells in ws.iter_rows():
        for cell in row_cells:
            if isinstance(cell, MergedCell) or cell.value is None:
                continue
            if cell.column in center_cols:
                widths[cell.column] = 12
                continue
            widths[cell.column] = max(widths.get(cell.column, 0),
                                      len(str(cell.value)) + 2)
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = min(width, 60)

    ws.freeze_panes = f"A{header_row + 1}"



def _plural_records(n):
    """Правильная форма: 1 запись, 2 записи, 5 записей."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} запись"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} записи"
    return f"{n} записей"


def build_workbook(week_start, week_end):
    """Книга Excel: два листа со старой структурой, в новом оформлении."""
    _norm_cache.clear()
    rows = server_db.entries_for_week(
        week_start.isoformat(), week_end.isoformat()
    )

    period = f"{_fmt_date(week_start)} — {_fmt_date(week_end)}"
    wb = Workbook()

    # Лист 1: по сотрудникам
    ws1 = wb.active
    ws1.title = "Еженедельный отчёт по сотрудникам"
    by_user = {}
    for rec in sorted(rows, key=lambda x: (x["user_name"], x["date"])):
        by_user.setdefault(rec["user_name"], []).append(rec)
    groups1 = [
        (name,
         [[_fmt_date(r["date"]), normalize_type(r["project"]), r["description"]]
          for r in rows_of])
        for name, rows_of in by_user.items()
    ]
    _write_grouped_sheet(
        ws1,
        f"Еженедельный отчёт по сотрудникам {period}",
        ["Дата", "Задача", "Описание"],
        groups1,
        center_cols={1},
    )

    # Лист 2: по типам задач — в заголовке группы счётчик записей
    by_type = {}
    for rec in sorted(rows, key=lambda x: (normalize_type(x["project"]),
                                        x["date"], x["user_name"])):
        by_type.setdefault(normalize_type(rec["project"]), []).append(rec)
    groups2 = [
        (f"{t} — {_plural_records(len(rows_of))}",
         [[r["user_name"], _fmt_date(r["date"]), r["description"]]
          for r in rows_of])
        for t, rows_of in by_type.items()
    ]
    ws2 = wb.create_sheet("Еженедельный отчёт по типам задач")
    _write_grouped_sheet(
        ws2,
        f"Еженедельный отчёт по типам задач {period}",
        ["Сотрудник", "Дата", "Описание"],
        groups2,
        center_cols={2},
    )

    if not rows:
        # при пустой неделе обе листы останутся с шапкой — этого достаточно,
        # но можно добавить заметку на первый лист
        _cell(ws1, 4, 1, "Записей за период нет")
        ws1.merge_cells(start_row=4, start_column=1, end_row=4, end_column=3)

    return wb




def save_snapshot(wb, week_start, week_end):
    """Сохраняет снимок недели как xlsx. Снимок больше не пересчитывается."""
    os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
    fname = f"report_{week_start.isoformat()}_{week_end.isoformat()}.xlsx"
    path = os.path.join(SNAPSHOTS_DIR, fname)
    wb.save(path)
    return path


def send_report_email(xlsx_path, week_start, week_end):
    """Отправляет отчёт вложением. Настройки — из переменных окружения."""
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "465"))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    to_addr = os.environ["REPORT_TO"]

    msg = EmailMessage()
    msg["Subject"] = f"Отчёт по задачам {week_start.isoformat()} — {week_end.isoformat()}"
    msg["From"] = user
    msg["To"] = to_addr
    msg.set_content(
        "Недельный отчёт по задачам во вложении.\n"
        f"Период: {week_start.isoformat()} — {week_end.isoformat()}"
    )

    with open(xlsx_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=os.path.basename(xlsx_path),
        )

    if port == 465:
        server = smtplib.SMTP_SSL(host, port, context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(host, port)
        server.starttls(context=ssl.create_default_context())
    with server:
        server.login(user, password)
        server.send_message(msg)


def run_weekly_report():
    """Полная цепочка недели: генерация -> снимок -> письмо."""
    start, end = week_bounds()
    wb = build_workbook(start, end)
    path = save_snapshot(wb, start, end)
    print(f"[reports] Снимок сохранён: {path}")
    try:
        send_report_email(path, start, end)
        print(f"[reports] Письмо отправлено на {os.environ.get('REPORT_TO')}")
    except KeyError:
        print("[reports] SMTP не настроен (.env) — письмо пропущено, снимок сохранён")
    except Exception as e:
        print(f"[reports] Ошибка отправки письма: {e}")

if __name__ == "__main__":
    run_weekly_report()


