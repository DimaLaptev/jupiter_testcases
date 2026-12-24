#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Чтение и запись Excel (Excel I/O) с автоопределением строки заголовков."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("ИНН", "Дата заключения")
HEADER_SCAN_ROWS = 15


def detect_header_row(file_path: str | Path, scan_rows: int = HEADER_SCAN_ROWS) -> int:
    """Вернуть индекс строки заголовков (0-based), где есть ИНН и Дата заключения."""
    preview = pd.read_excel(file_path, header=None, nrows=scan_rows)
    required = set(REQUIRED_COLUMNS)
    for index, row in preview.iterrows():
        values = {str(value).strip() for value in row.tolist() if pd.notna(value)}
        if required.issubset(values):
            return int(index)
    raise ValueError(
        "Не найдены обязательные столбцы {0}. "
        "Проверьте, что в первых {1} строках есть заголовки «ИНН» и «Дата заключения».".format(
            list(REQUIRED_COLUMNS), scan_rows
        )
    )


def load_excel(file_path: str | Path) -> tuple[pd.DataFrame, int]:
    """Загрузить Excel и вернуть (DataFrame, индекс строки заголовков)."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError("Файл не найден: {0}".format(path))
    if path.suffix.lower() not in {".xlsx", ".xls"}:
        raise ValueError("Неподдерживаемый формат файла: {0}".format(path))

    header_row = detect_header_row(path)
    frame = pd.read_excel(path, header=header_row)
    print(
        "Файл загружен: {0}. Строка заголовков: {1}. Строк: {2}. Столбцов: {3}".format(
            path, header_row + 1, len(frame), len(frame.columns)
        )
    )
    print("Найденные столбцы: {0}".format(list(frame.columns)))
    return frame, header_row


def save_excel(frame: pd.DataFrame, file_path: str | Path) -> None:
    """Сохранить DataFrame в Excel без индекса."""
    path = Path(file_path)
    frame.to_excel(path, index=False)
    print("Результат сохранён: {0}".format(path))


def cell_to_inn(value) -> str:
    """Преобразовать ячейку Excel в строку ИНН без потери ведущих нулей, если они ещё есть."""
    try:
        if value is None or pd.isna(value):
            return ""
    except (ValueError, TypeError):
        pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none"}:
        return ""
    if text.endswith(".0") and text.replace(".", "", 1)[:-1].isdigit():
        text = text[:-2]
    text = text.replace(" ", "").replace("-", "")
    if text.isdigit():
        if len(text) <= 10:
            text = text.zfill(10)
        elif len(text) <= 12:
            text = text.zfill(12)
    return text
