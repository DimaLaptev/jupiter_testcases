#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTTP-клиент (HTTP client) реестра МСП без браузера и ChromeDriver."""

from __future__ import annotations

import re
import time
from typing import Iterable

import requests

from .models import CATEGORY_BY_CODE, SearchResult

SEARCH_URL = "https://rmsp.nalog.ru/search-proc.json"
SEARCH_PAGE_URL = "https://rmsp.nalog.ru/search.html"
DEFAULT_CHUNK_SIZE = 10
INN_RE = re.compile(r"^\d{10}$|^\d{12}$")


class RmspClientError(RuntimeError):
    """Ошибка обращения к витрине РМСП."""


class RmspClient:
    """Клиент поиска по ИНН через POST search-proc.json."""

    def __init__(
        self,
        timeout: float = 30.0,
        delay: float = 0.4,
        retries: int = 3,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
    ) -> None:
        self.timeout = timeout
        self.delay = delay
        self.retries = retries
        self.chunk_size = chunk_size
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Origin": "https://rmsp.nalog.ru",
                "Referer": "https://rmsp.nalog.ru/search.html",
            }
        )
        self._warmup()

    def _warmup(self) -> None:
        """Получить cookie сессии (session cookie) с главной страницы поиска."""
        try:
            self.session.get(SEARCH_PAGE_URL, timeout=self.timeout)
        except requests.RequestException as exc:
            print("Предупреждение: не удалось прогреть сессию РМСП: {0}".format(exc))

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "RmspClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    @staticmethod
    def validate_inn(inn: str) -> str | None:
        if not inn:
            return None
        cleaned = inn.replace(" ", "").replace("-", "")
        if not INN_RE.match(cleaned):
            return None
        return cleaned

    def search_by_inn(self, inn: str) -> SearchResult:
        """Поиск одного ИНН в режиме quick."""
        validated = self.validate_inn(inn)
        if not validated:
            return SearchResult(found=False, inn=inn or "", message="Некорректный формат ИНН")

        payload = {
            "mode": "quick",
            "query": validated,
            "sortField": "NAME_EX",
            "sort": "ASC",
        }
        data = self._post(payload)
        rows = data.get("data") or []
        if not rows:
            return SearchResult(found=False, inn=validated, message="Организация не найдена в реестре")
        return self._row_to_result(rows[0], fallback_inn=validated)

    def search_many(self, inns: Iterable[str]) -> dict[str, SearchResult]:
        """Пакетный поиск уникальных ИНН через mode=inn-list, с fallback по одному."""
        unique: list[str] = []
        seen: set[str] = set()
        results: dict[str, SearchResult] = {}

        for inn in inns:
            validated = self.validate_inn(inn)
            if not validated:
                results[inn] = SearchResult(found=False, inn=inn or "", message="Некорректный формат ИНН")
                continue
            if validated not in seen:
                seen.add(validated)
                unique.append(validated)

        for offset in range(0, len(unique), self.chunk_size):
            chunk = unique[offset : offset + self.chunk_size]
            print("Пакетный поиск (batch) ИНН {0}–{1} из {2}".format(
                offset + 1, offset + len(chunk), len(unique)
            ))
            try:
                results.update(self._search_inn_list(chunk))
            except Exception as exc:
                print("Пакетный поиск не удался, переход на поштучный запрос: {0}".format(exc))
                for inn in chunk:
                    results[inn] = self.search_by_inn(inn)
                    time.sleep(self.delay)
            if offset + self.chunk_size < len(unique):
                time.sleep(self.delay)

        for inn in unique:
            results.setdefault(inn, SearchResult(found=False, inn=inn, message="Организация не найдена в реестре"))
        return results

    def _search_inn_list(self, inns: list[str]) -> dict[str, SearchResult]:
        payload = {
            "mode": "inn-list",
            "innList": "\n".join(inns),
            "sortField": "NAME_EX",
            "sort": "ASC",
        }
        data = self._post(payload)
        mapped: dict[str, SearchResult] = {}
        for row in data.get("data") or []:
            result = self._row_to_result(row)
            if result.inn:
                mapped[result.inn] = result
        for inn in inns:
            if inn not in mapped:
                mapped[inn] = SearchResult(
                    found=False, inn=inn, message="Организация не найдена в реестре"
                )
        return mapped

    def _post(self, payload: dict) -> dict:
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = self.session.post(SEARCH_URL, data=payload, timeout=self.timeout)
                if response.status_code == 200:
                    data = response.json()
                    if isinstance(data, dict) and data.get("STATUS") and int(data.get("STATUS")) >= 400:
                        raise RmspClientError("РМСП вернул ошибку: {0}".format(data))
                    return data
                last_error = RmspClientError(
                    "HTTP {0}: {1}".format(response.status_code, response.text[:300])
                )
            except (requests.RequestException, ValueError, RmspClientError) as exc:
                last_error = exc
            if attempt < self.retries:
                time.sleep(min(2 ** attempt, 8) * 0.25)
        raise RmspClientError("Не удалось выполнить запрос к РМСП: {0}".format(last_error))

    @staticmethod
    def _format_date(value) -> str:
        if value is None:
            return ""
        text = str(value).strip()
        if not text or text in {"-", "None"}:
            return ""
        if " " in text:
            text = text.split(" ", 1)[0]
        return text

    @classmethod
    def _row_to_result(cls, row: dict, fallback_inn: str = "") -> SearchResult:
        category_raw = row.get("category")
        try:
            category = CATEGORY_BY_CODE.get(int(category_raw), str(category_raw or ""))
        except (TypeError, ValueError):
            category = str(category_raw or "")
        inn = str(row.get("inn") or fallback_inn or "").strip()
        return SearchResult(
            found=True,
            inn=inn,
            organization_name=str(row.get("name_ex") or "").strip(),
            category=category,
            inclusion_date=cls._format_date(row.get("dtregistry")),
            exclusion_date=cls._format_date(row.get("dtregistryout")),
            raw=row,
        )
