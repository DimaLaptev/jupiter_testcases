#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пакет процессора РМСП без ChromeDriver."""

from .processor import ExcelRmspProcessor
from .rmsp_client import RmspClient

__all__ = ["ExcelRmspProcessor", "RmspClient"]
