#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Обработка Excel: поиск ИНН в РМСП и заполнение служебных столбцов."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from .excel_io import REQUIRED_COLUMNS, cell_to_inn, load_excel, save_excel
from .models import SearchResult
from .rmsp_client import RmspClient

INPUT_COLUMNS = {
    "inn": "ИНН",
    "contract_date": "Дата заключения",
}

OUTPUT_COLUMNS = {
    "smsp_robot": "СМСП Робот",
    "category_robot": "Категория Робот",
    "inclusion_date_robot": "Дата включения Робот",
    "exclusion_date_robot": "Дата исключения Робот",
    "date_discrepancy_robot": "Расхождения в датах Робот",
}

EMPTY_EXCLUSION = {"не указана", "не найдена", "(пусто)", "пусто", "-"}


def parse_date(date_value) -> date | None:
    """Разобрать дату из ячейки Excel или строки РМСП."""
    if date_value is None or (isinstance(date_value, float) and pd.isna(date_value)) or pd.isna(date_value):
        return None
    if date_value == "":
        return None
    if isinstance(date_value, datetime):
        return date_value.date()
    if isinstance(date_value, date):
        return date_value
    if isinstance(date_value, pd.Timestamp):
        return date_value.date()

    text = str(date_value).strip()
    if " " in text:
        text = text.split(" ", 1)[0]
    formats = ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%y", "%d/%m/%y")
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def compare_dates(contract_date, inclusion_date) -> str:
    """Сравнить дату договора и дату включения: «да» если договор раньше включения."""
    contract_parsed = parse_date(contract_date)
    inclusion_parsed = parse_date(inclusion_date)
    if not contract_parsed or not inclusion_parsed:
        return ""
    return "да" if contract_parsed < inclusion_parsed else "нет"


def _clean_exclusion(value: str) -> str:
    text = (value or "").strip()
    if not text or text.lower() in EMPTY_EXCLUSION:
        return ""
    return text


def apply_result(result: SearchResult, contract_date) -> dict:
    """Преобразовать результат поиска в значения выходных столбцов."""
    if not result.found:
        return {
            "smsp_robot": "нет",
            "category_robot": "",
            "inclusion_date_robot": "",
            "exclusion_date_robot": "",
            "date_discrepancy_robot": "",
        }
    discrepancy = compare_dates(contract_date, result.inclusion_date)
    return {
        "smsp_robot": "да",
        "category_robot": result.category,
        "inclusion_date_robot": result.inclusion_date,
        "exclusion_date_robot": _clean_exclusion(result.exclusion_date),
        "date_discrepancy_robot": discrepancy,
    }


class ExcelRmspProcessor:
    """Процессор Excel-файла с ИНН через HTTP-клиент РМСП."""

    def __init__(self, client: RmspClient | None = None) -> None:
        self.client = client or RmspClient()

    def process_excel_file(self, input_file: str, output_file: str | None = None) -> bool:
        frame, _header_row = load_excel(input_file)
        missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
        if missing:
            print("Отсутствуют обязательные столбцы: {0}".format(missing))
            print("Доступные столбцы: {0}".format(list(frame.columns)))
            return False

        for column in OUTPUT_COLUMNS.values():
            if column not in frame.columns:
                frame[column] = ""
                print("Добавлен столбец: {0}".format(column))

        inns: list[str] = []
        for value in frame[INPUT_COLUMNS["inn"]]:
            inns.append(cell_to_inn(value))

        unique_inns = [inn for inn in dict.fromkeys(inns) if inn]
        print("Строк: {0}. Уникальных ИНН: {1}".format(len(frame), len(unique_inns)))

        lookup = self.client.search_many(unique_inns)

        processed_count = 0
        found_count = 0
        for row_number, (frame_index, inn) in enumerate(zip(frame.index, inns), start=1):
            contract_date = frame.at[frame_index, INPUT_COLUMNS["contract_date"]]
            if not inn:
                result = SearchResult(found=False, message="Пустой ИНН")
                print("Строка {0}: пустой ИНН, пропускаем".format(row_number))
            else:
                result = lookup.get(inn, SearchResult(found=False, inn=inn, message="Нет данных поиска"))
                status = "найдена" if result.found else "не найдена"
                print("Строка {0}: ИНН {1} — {2}".format(row_number, inn, status))
                if result.found:
                    found_count += 1
                    print("  Категория: {0}".format(result.category))
                    print("  Дата включения: {0}".format(result.inclusion_date))
                    if result.exclusion_date:
                        print("  Дата исключения: {0}".format(result.exclusion_date))

            values = apply_result(result, contract_date)
            frame.at[frame_index, OUTPUT_COLUMNS["smsp_robot"]] = values["smsp_robot"]
            frame.at[frame_index, OUTPUT_COLUMNS["category_robot"]] = values["category_robot"]
            frame.at[frame_index, OUTPUT_COLUMNS["inclusion_date_robot"]] = values["inclusion_date_robot"]
            frame.at[frame_index, OUTPUT_COLUMNS["exclusion_date_robot"]] = values["exclusion_date_robot"]
            frame.at[frame_index, OUTPUT_COLUMNS["date_discrepancy_robot"]] = values["date_discrepancy_robot"]
            if values["date_discrepancy_robot"] == "да":
                print("  Обнаружено расхождение в датах")
            processed_count += 1

        print("Обработка завершена. Всего: {0}. Найдено: {1}. Не найдено: {2}".format(
            processed_count, found_count, processed_count - found_count
        ))

        target = output_file or input_file
        save_excel(frame, target)
        return True
