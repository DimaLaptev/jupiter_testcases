#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Модели данных (data models) результата поиска в РМСП."""

from __future__ import annotations

from dataclasses import dataclass, field


CATEGORY_BY_CODE = {
    0: "Не является субъектом МСП",
    1: "Микропредприятие",
    2: "Малое предприятие",
    3: "Среднее предприятие",
}


@dataclass
class SearchResult:
    """Результат поиска одного ИНН в реестре МСП."""

    found: bool
    inn: str = ""
    organization_name: str = ""
    category: str = ""
    inclusion_date: str = ""
    exclusion_date: str = ""
    message: str = ""
    raw: dict = field(default_factory=dict)
