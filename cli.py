#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Интерфейс командной строки (CLI) процессора РМСП."""

from __future__ import annotations

import argparse
import sys

from .processor import ExcelRmspProcessor
from .rmsp_client import RmspClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Обработка Excel с ИНН через реестр МСП (HTTP JSON, без ChromeDriver)."
    )
    parser.add_argument("input_file", help="Входной Excel (.xlsx)")
    parser.add_argument(
        "output_file",
        nargs="?",
        default=None,
        help="Выходной Excel. Если не указан, перезаписывается входной файл.",
    )
    parser.add_argument("--delay", type=float, default=0.4, help="Пауза между пакетами запросов, секунды")
    parser.add_argument("--timeout", type=float, default=30.0, help="Таймаут HTTP-запроса, секунды")
    parser.add_argument("--retries", type=int, default=3, help="Число повторов HTTP-запроса")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print("Excel РМСП процессор v2 (HTTP JSON)")
    print("Входной файл: {0}".format(args.input_file))
    print("Выходной файл: {0}".format(args.output_file or args.input_file))

    client = RmspClient(timeout=args.timeout, delay=args.delay, retries=args.retries)
    processor = ExcelRmspProcessor(client=client)
    try:
        success = processor.process_excel_file(args.input_file, args.output_file)
    finally:
        client.close()

    if success:
        print("Обработка завершена успешно")
        return 0
    print("Обработка завершена с ошибками")
    return 1


if __name__ == "__main__":
    sys.exit(main())
