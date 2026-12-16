# -*- coding: utf-8 -*-
"""Сверка ручного регистра-шаблона и книги, которую заполнил макрос.

Обычный регистр и регистр РЕПО — разные книги, как в окнах выбора макроса.
Сделки и их число не сопоставляются. Проверяются место дописанных строк и формулы.
Налог строки сделки — ОКРУГЛ без ЕСЛИ. Материальная выгода — формула, не число.
Старая формула 24 000 000 с #ССЫЛКА! над «Всего» допустима. Канон порога над «Всего» — ошибка.

Запуск:
  python compare_registers.py --ordinary-hand РУЧНОЙ_ОБЫЧНЫЙ.xlsx --ordinary-macro МАКРОС_ОБЫЧНЫЙ.xlsx --repo-hand РУЧНОЙ_РЕПО.xlsx --repo-macro МАКРОС_РЕПО.xlsx
  python compare_registers.py --self-test

Код возврата 1, если в файле макроса есть ошибки.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

TOL = 0.05
MAX_CELLS = 8
SCAN_EXTRA = 15000

ORD_SPEC = [
    ("code", "код ц/б", "", 1),
    ("dealBuy", "номер|сделк|приобрет", "реализац|погаш", 1),
    ("dateBuy", "дата|заключен|приобрет", "", 1),
    ("dateRight", "переход|права|приобрет", "", 1),
    ("datePay", "дата|оплат|приобрет", "", 1),
    ("qtyInit", "первоначальн|количеств", "", 1),
    ("qtyFact", "фактическ|количеств", "", 1),
    ("priceBuy", "цена|приобрет", "рыноч|реализ|купон", 1),
    ("marketLow", "нижняя граница", "реализ", 1),
    ("matBenefit", "материальная выгода", "налог|уплачен", 1),
    ("investor", "инвестор", "", 1),
    ("rateBuy", "курс|оплат", "выруч|купон", 1),
    ("costNom", "стоимость|приобрет|номинал", "", 1),
    ("costRub", "стоимость|приобрет|руб", "купон", 1),
    ("saleNo", "номер|сделк|реализац", "", 1),
    ("saleDate", "дата|заключен", "приобрет", 1),
    ("saleRight", "переход|права", "приобрет", 1),
    ("saleCash", "получен|средств", "", 1),
    ("saleQty", "количеств", "первоначальн|фактическ", 1),
    ("salePrice", "цена|реализац", "", 1),
    ("saleRate", "курс|выруч", "", 1),
    ("saleAmt1", "стоимость|реализац", "руб", 1),
    ("saleAmt2", "стоимость|реализац|руб", "", 1),
    ("nomLeft", "номинал", "реализац|приобрет|валют|дат", 1),
    ("nomSale", "номинал|реализац", "стоимость|сумм|нкд", 1),
    ("nomBuy", "номинал|приобрет", "стоимость|сумм|нкд", 1),
    ("income1530", "доход|1530", "расход", 1),
    ("expense201", "расход|приобрет", "купон", 1),
    ("finrez", "финансовый результат", "", 1),
    ("taxRate", "ставка налогообл", "", 1),
    ("taxSum", "сумма исчисленного налога", "", 1),
    ("coupOther", "иные доходы", "", 1),
    ("coupDep", "купонным выплатам", "", 1),
    ("coupRub", "купон|сумма|руб", "нкд|учет|валют", 1),
    ("coupNkdRub", "купон|учет|нкд", "", 1),
    ("coupExp", "купон|расход|приобрет", "", 1),
    ("nkd3", "нкд уплачен", "", 3),
    ("saleNkd", "нкд|получен", "", 1),
    ("saleNkd2", "нкд|получен", "", 2),
    ("commBuy", "комиссия брокера", "реализ", 1),
    ("commBuy2", "комиссия брокера", "реализ", 2),
    ("counterBuy", "комиссия контрагента", "реализ", 1),
    ("commExchBuy", "комиссия|биржа", "реализ", 1),
    ("commExchSale", "комиссия|биржа|реализ", "", 1),
    ("saleComm", "комиссия|брокер|реализ", "", 1),
    ("saleCounter", "комиссия|контрагент", "приобрет", 1),
]

REPO_SPEC = [
    ("investor", "инвестор", "", 1),
    ("code", "код ц/б", "", 1),
    ("issue", "выпуск", "", 1),
    ("dealNo", "номер|сделк|репо", "", 1),
    ("concl", "дата|заключен", "", 1),
    ("dir1", "направление", "", 1),
    ("dir2", "направление", "", 2),
    ("in1", "поступлен", "", 1),
    ("in2", "поступлен", "", 2),
    ("pay1", "дата|оплат", "курс", 1),
    ("pay2", "дата|оплат", "курс", 2),
    ("qty1", "количеств", "", 1),
    ("qty2", "количеств", "", 2),
    ("nom1", "номинал", "валют", 1),
    ("nom2", "номинал", "валют", 2),
    ("price1", "цена сделки", "", 1),
    ("price2", "цена сделки", "", 2),
    ("rate1", "курс", "ключев|ставк", 1),
    ("rate2", "курс", "ключев|ставк", 2),
    ("amt1", "сумма в валюте", "нкд", 1),
    ("amt2", "сумма в валюте", "нкд", 2),
    ("rub1", "сумма|руб", "нкд|налог|убыт", 1),
    ("rub2", "сумма|руб", "нкд|налог|убыт", 2),
    ("nkd1", "нкд|уплач", "", 1),
    ("nkd1r", "нкд|уплач", "", 2),
    ("nkd2", "нкд|получен", "", 1),
    ("nkd2r", "нкд|получен", "", 2),
    ("income", "доходы в виде", "1537", 1),
    ("expense", "расходы в виде", "211|ограничен", 1),
    ("exch", "комиссия|бирж", "", 1),
    ("broker", "комиссия брокера", "бирж", 1),
    ("base", "налоговая база", "", 1),
    ("rateRepo", "фактическая процентная", "", 1),
    ("limRub", "1,8", "", 1),
    ("limFx", "0,8", "", 1),
]

LABEL_BITS = (
    "всего",
    "итого",
    "депозитар",
    "удержан",
    "к удержанию",
    "сумма дохода",
    "в ноль",
    "начальник",
)
FOOTER_BITS = ("депозитарн", "удержан", "к удержанию", "сумма дохода", "в ноль")
DATE_FORMAT_BITS = ("yy", "yyyy", "dd", "hh", "гг", "дд", "чч")
QTY_DATE_KEYS = {
    "qtyInit",
    "qtyFact",
    "saleQty",
    "qty1",
    "qty2",
    "costNom",
    "costRub",
    "saleAmt1",
    "saleAmt2",
    "amt1",
    "amt2",
    "rub1",
    "rub2",
    "coupOther",
    "coupDep",
    "income1530",
    "expense201",
    "finrez",
}
_QUOTE = re.compile(r'"(?:[^"]|"")*"')
_RANGE = re.compile(r"\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)")
_CELL = re.compile(r"(?<![A-Z0-9_])\$?([A-Z]{1,3})\$?(\d+)")
_FUNCS = (
    ("ROUNDUP", "ОКРУГЛВВЕРХ"),
    ("ROUNDDOWN", "ОКРУГЛВНИЗ"),
    ("ROUND", "ОКРУГЛ"),
    ("SUMIFS", "СУММЕСЛИМН"),
    ("SUMIF", "СУММЕСЛИ"),
    ("SUM", "СУММ"),
    ("IFERROR", "ЕСЛИОШИБКА"),
    ("IF", "ЕСЛИ"),
)


class Grid:
    def __init__(self, ws):
        self.ws = ws
        self.anchor = {}
        for mr in ws.merged_cells.ranges:
            val = ws.cell(mr.min_row, mr.min_col).value
            last_r = min(mr.max_row, mr.min_row + 6)
            last_c = min(mr.max_col, 130)
            for r in range(mr.min_row, last_r + 1):
                for c in range(mr.min_col, last_c + 1):
                    self.anchor[(r, c)] = val

    def raw(self, r, c):
        value = self.ws.cell(r, c).value
        if value is None:
            value = self.anchor.get((r, c))
        return value

    def text(self, r, c):
        value = self.raw(r, c)
        if value is None:
            return ""
        return str(value)

    def formula(self, r, c):
        value = self.ws.cell(r, c).value
        if isinstance(value, str) and value.startswith("="):
            return value
        if isinstance(value, str) and value.startswith("{=") and value.endswith("}"):
            return value[1:-1]
        return ""

    def number_format(self, r, c):
        return self.ws.cell(r, c).number_format or "General"


class Report:
    def __init__(self):
        self.rows = []
        self.checked = 0
        self.scope = ""
        self._groups = {}

    def add(self, level, where, sheet, cell, text):
        if where == "шаблон" and level == "ошибка":
            level = "замечание"
        label = sheet
        if self.scope and sheet:
            label = "%s, %s" % (self.scope, sheet)
        elif self.scope:
            label = self.scope
        key = (level, where, label, text)
        bucket = self._groups.setdefault(key, [])
        if cell and cell not in bucket:
            bucket.append(cell)

    def line(self, text):
        self.rows.append(text)

    @property
    def errors(self):
        return sum(1 for level, where, _, _ in self._groups if level == "ошибка" and where == "макрос")

    def render(self):
        order = {"ошибка": 0, "замечание": 1, "справка": 2}
        items = sorted(self._groups.items(), key=lambda kv: (order.get(kv[0][0], 9), kv[0][1], kv[0][2], kv[0][3]))
        body = list(self.rows)
        for (level, where, sheet, text), cells in items:
            bits = [where]
            if sheet:
                bits.append("лист «%s»" % sheet)
            where_cell = _cell_list(cells)
            if where_cell:
                bits.append(where_cell)
            body.append("[%s] %s: %s" % (level, ", ".join(bits), text))
        n_warn = sum(1 for level, _, _, _ in self._groups if level == "замечание")
        n_info = sum(1 for level, _, _, _ in self._groups if level == "справка")
        body.append("")
        body.append(
            "Проверено формул (formula): %d. Ошибок макроса: %d. Замечаний: %d. Справок: %d."
            % (self.checked, self.errors, n_warn, n_info)
        )
        return "\n".join(body)


def _cell_list(cells):
    if not cells:
        return ""
    shown = cells[:MAX_CELLS]
    tail = ""
    if len(cells) > MAX_CELLS:
        tail = " и ещё %d" % (len(cells) - MAX_CELLS)
    return ", ".join(shown) + tail


def squash(text):
    text = str(text or "")
    text = text.replace("\xa0", " ").replace("ё", "е").replace("Ё", "е")
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r" +", " ", text)
    return text.strip().lower()


def header_ok(text, must, must_not):
    if not must:
        return False
    for part in must.split("|"):
        if part not in text:
            return False
    if must_not:
        for part in must_not.split("|"):
            if part and part in text:
                return False
    return True


def col_header(grid, header, col):
    parts = [grid.text(header + i, col) for i in range(3)]
    return squash(" ".join(parts))


def find_col(grid, header, must, must_not="", nth=1):
    seen = 0
    for col in range(1, 131):
        if header_ok(col_header(grid, header, col), must, must_not):
            seen += 1
            if seen == nth:
                return col
    return 0


def map_spec(grid, header, spec):
    cols = {}
    for key, must, must_not, nth in spec:
        cols[key] = find_col(grid, header, must, must_not, nth)
    return cols


def map_ordinary(grid, header):
    cols = map_spec(grid, header, ORD_SPEC)
    if not cols["income1530"]:
        cols["income1530"] = find_col(grid, header, "доходы от реализации", "")
    if not cols["taxRate"]:
        cols["taxRate"] = find_col(grid, header, "ставка", "предельн|купон")
    if not cols["commBuy2"]:
        cols["commBuy2"] = cols["commBuy"]
    if not cols["saleNkd2"]:
        cols["saleNkd2"] = cols["saleNkd"]
    return cols


def map_repo(grid, header):
    cols = map_spec(grid, header, REPO_SPEC)
    if not cols["limRub"]:
        cols["limRub"] = find_col(grid, header, "1.8", "")
    if not cols["limFx"]:
        cols["limFx"] = find_col(grid, header, "0.8", "")
    if not cols["amt1"]:
        cols["amt1"] = find_col(grid, header, "сумма в валюте", "", 1)
    if not cols["amt2"]:
        cols["amt2"] = find_col(grid, header, "сумма в валюте", "", 3)
    if not cols["rub1"]:
        cols["rub1"] = find_col(grid, header, "сумма|руб", "", 1)
    if not cols["rub2"]:
        cols["rub2"] = find_col(grid, header, "сумма|руб", "", 3)
    return cols


def find_marker(grid, phrase, cols_limit):
    folded = squash(phrase)
    for row in range(1, 46):
        for col in range(1, cols_limit + 1):
            if folded in squash(grid.text(row, col)):
                return row
    return 0


def is_number_row(grid, row):
    hits = 0
    for col in range(1, 21):
        value = grid.raw(row, col)
        if isinstance(value, bool) or isinstance(value, str):
            if isinstance(value, str):
                text = value.strip().replace(",", ".")
                if not re.fullmatch(r"\d+(\.\d+)?", text):
                    continue
                value = float(text)
            else:
                continue
        if isinstance(value, datetime):
            continue
        if not isinstance(value, (int, float)):
            continue
        number = float(value)
        if 0 < number < 150 and number == int(number) and int(number) in (col - 1, col, col + 1):
            hits += 1
    return hits >= 8


def is_total_text(text):
    folded = squash(text).replace(":", "").replace(".", "").strip()
    return folded in ("всего", "итого")


def is_total_row(grid, row):
    for col in range(1, 13):
        if is_total_text(grid.text(row, col)):
            return True
    return False


def is_label_text(text):
    folded = squash(text)
    return any(bit in folded for bit in LABEL_BITS)


def is_footer_row(grid, row):
    for col in range(1, 91):
        folded = squash(grid.text(row, col))
        if any(bit in folded for bit in FOOTER_BITS):
            return True
    return False


def is_security(text):
    raw = str(text or "").strip()
    if not raw or is_label_text(raw):
        return False
    upper = re.sub(r"\s+", "", raw.upper())
    if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", upper):
        return True
    compact = raw.replace(" ", "").replace(",", ".")
    if re.fullmatch(r"\d+(\.\d+)?", compact):
        return float(compact) > 20
    digits = re.sub(r"\D", "", raw)
    return len(digits) >= 6 and len(raw) >= 6


def is_deal_id(text):
    raw = str(text or "").strip()
    if not raw or is_label_text(raw):
        return False
    if re.fullmatch(r"\d+(\.0+)?", raw):
        return int(float(raw)) >= 150
    digits = re.sub(r"\D", "", raw)
    return len(digits) >= 6


def date_state(value):
    if value is None:
        return "empty"
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return "empty"
        compact = text.replace(",", ".")
        if re.fullmatch(r"\d+(\.\d+)?", compact):
            number = float(compact)
            if number <= 0:
                return "empty"
            return "bad" if number <= 1000 else "ok"
        return "ok"
    if isinstance(value, (datetime, date)):
        return "bad" if value.year < 1990 else "ok"
    if isinstance(value, bool):
        return "empty"
    if isinstance(value, (int, float)):
        if float(value) <= 0:
            return "empty"
        return "bad" if float(value) <= 1000 else "ok"
    return "ok"


def is_date_format(fmt):
    if not fmt or fmt == "General":
        return False
    text = re.sub(r"\[[^\]]*\]", "", str(fmt))
    text = re.sub(r'"[^"]*"', "", text).lower()
    return any(bit in text for bit in DATE_FORMAT_BITS)


def addr(col, row):
    return "%s%d" % (get_column_letter(col), row)


def _protect(text):
    found = []

    def repl(match):
        found.append(match.group(0))
        return "‹%d›" % (len(found) - 1)

    return _QUOTE.sub(repl, text), found


def _restore(text, found):
    def repl(match):
        return found[int(match.group(1))]

    return re.sub(r"‹(\d+)›", repl, text)


def to_local(formula):
    if not isinstance(formula, str):
        return ""
    text = formula.strip()
    if text.startswith("{=") and text.endswith("}"):
        text = text[1:-1].strip()
    if not text.startswith("="):
        return ""
    text = text[1:].replace("_xlfn.", "").replace("_xludf.", "")
    text, found = _protect(text)
    english = re.search(r"\b(ROUND|SUM|IF|IFERROR)\b", text, re.I) or re.search(r"\bN\s*\(", text)
    dotted = re.search(r"\d\.\d", text)
    comma_dec = re.search(r"\d,\d", text)
    if english or (";" not in text and dotted and not comma_dec):
        text = re.sub(r"(\d)\.(\d)", r"\1§\2", text)
        text = text.replace(",", ";")
        text = text.replace("§", ",")
    for src, dst in _FUNCS:
        text = re.sub(r"\b" + src + r"\b", dst, text, flags=re.I)
    text = re.sub(r"\bN\s*\(", "Ч(", text, flags=re.I)
    text = re.sub(r"\s+", "", text)
    text = _restore(text, found)
    return "=" + text


def loosen(signature):
    return re.sub(r"ОКРУГЛ\(\((.+?)\);2\)", r"ОКРУГЛ(\1;2)", signature)


def norm_ops(signature):
    return re.sub(r"(\{[^}]+\})%", r"\1/100", signature)


def signature(formula, row, col_of_key, total_row):
    local = to_local(formula)
    if not local:
        return "", []
    ranges = []
    for col1, row1, col2, row2 in _RANGE.findall(local):
        ranges.append((column_index_from_string(col1), int(row1), column_index_from_string(col2), int(row2)))

    def range_repl(match):
        left = column_index_from_string(match.group(1))
        right = column_index_from_string(match.group(3))
        k1 = col_of_key.get(left, "c%d" % left)
        k2 = col_of_key.get(right, "c%d" % right)
        return "{%s:%s}" % (k1, k2)

    body = _RANGE.sub(range_repl, local)

    def cell_repl(match):
        col = column_index_from_string(match.group(1))
        ref_row = int(match.group(2))
        name = col_of_key.get(col, "c%d" % col)
        if ref_row == row:
            return "{" + name + "}"
        if total_row and ref_row == total_row:
            return "{" + name + "@всего}"
        return "{" + name + "@%d}" % ref_row

    body = _CELL.sub(cell_repl, body)
    return norm_ops(loosen(body)), ranges


def col_key_map(cols):
    out = {}
    for key, col in cols.items():
        col = int(col or 0)
        if col > 0 and col not in out:
            out[col] = key
    return out


def token(cols, col_of_key, key):
    col = int(cols.get(key) or 0)
    if col <= 0:
        return ""
    return "{" + col_of_key.get(col, "c%d" % col) + "}"


def span_token(cols, col_of_key, key):
    name = token(cols, col_of_key, key).strip("{}")
    if not name:
        return ""
    return "{%s:%s}" % (name, name)


def addend_token(cols, col_of_key, key, base_key, offset, at=""):
    col = int(cols.get(key) or 0)
    if col <= 0:
        base = int(cols.get(base_key) or 0)
        if base > offset:
            col = base - offset
    if col <= 0:
        return ""
    name = col_of_key.get(col, "c%d" % col)
    if at:
        return "{%s@%s}" % (name, at)
    return "{" + name + "}"


def join_sum(cols, col_of_key, keys):
    seen = []
    for key in keys:
        piece = token(cols, col_of_key, key)
        if piece and piece not in seen:
            seen.append(piece)
    if not seen:
        return "0"
    return "СУММ(" + "+".join(seen) + ")"


def join_plus(cols, col_of_key, keys):
    seen = []
    for key in keys:
        piece = token(cols, col_of_key, key)
        if piece and piece not in seen:
            seen.append(piece)
    return "+".join(seen)


def expected_finrez(cols, col_of_key, percent):
    if percent:
        inc = join_sum(cols, col_of_key, ("saleAmt2", "saleNkd2"))
        sale_comm = join_sum(cols, col_of_key, ("commExchSale", "saleCounter", "saleComm"))
        buy = join_sum(cols, col_of_key, ("commExchBuy", "counterBuy", "commBuy2", "costRub"))
        nom_b = token(cols, col_of_key, "nomBuy")
        nom_s = token(cols, col_of_key, "nomSale")
        nkd = token(cols, col_of_key, "nkd3")
        fin = inc + "-" + sale_comm
        if nom_b and nom_s:
            fin += "-" + buy + "/" + nom_b + "*" + nom_s
        else:
            fin += "-" + buy
        if nkd:
            fin += "-" + nkd
    else:
        inc = join_sum(cols, col_of_key, ("saleAmt1",))
        sale_comm = join_sum(cols, col_of_key, ("commExchSale", "saleCounter", "saleComm"))
        buy = join_sum(cols, col_of_key, ("commExchBuy", "counterBuy", "commBuy2", "costNom"))
        fin = inc + "-" + sale_comm + "-" + buy
    return "=" + fin


def amount_options(qty, price, nom=None):
    opts = []
    if qty and price and nom:
        opts.append("=ОКРУГЛ(%s*%s*%s/100;2)" % (qty, price, nom))
    if qty and price:
        opts.append("=ОКРУГЛ(%s*%s;2)" % (qty, price))
    return opts


def sheet_limit(ws, header):
    last = int(ws.max_row or header)
    cap = header + SCAN_EXTRA
    return min(last, cap), last > cap


def layout_rows(grid, header, limit, number_row, data_fn):
    totals = []
    data = []
    footers = []
    for row in range(header + 1, limit + 1):
        if is_total_row(grid, row):
            totals.append(row)
            continue
        if number_row and row == number_row:
            continue
        if data_fn(row):
            data.append(row)
            continue
        if is_footer_row(grid, row):
            footers.append(row)
    return totals, data, footers


def cached_number(ws, row, col):
    if ws is None:
        return None
    value = ws.cell(row, col).value
    if isinstance(value, bool) or isinstance(value, (datetime, date)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def sum_cached(ws, col, start, end):
    if ws is None:
        return None
    total = 0.0
    for row in range(start, end + 1):
        number = cached_number(ws, row, col)
        if number is None and ws.cell(row, col).value not in (None, ""):
            return None
        total += number or 0.0
    return total


def nearly(left, right, tol=TOL):
    return abs(left - right) <= tol


def check_ranges(report, where, sheet, cell, ranges, col, number_row, first_deal, last_deal, total_row):
    for col1, row1, col2, row2 in ranges:
        if col1 != col or col2 != col:
            report.add("замечание", where, sheet, cell, "СУММ (SUM) ссылается не на свой столбец")
            continue
        if number_row and row1 <= number_row:
            report.add("ошибка", where, sheet, cell, "СУММ включает строку номеров")
        elif first_deal and row1 > first_deal:
            report.add("ошибка", where, sheet, cell, "СУММ начинается ниже первой сделки и теряет верхние строки")
        if total_row and row2 >= total_row:
            report.add("ошибка", where, sheet, cell, "СУММ захватывает строку «Всего» или то, что ниже")
        elif last_deal and row2 < last_deal:
            report.add("ошибка", where, sheet, cell, "СУММ заканчивается выше последней сделки")
        elif last_deal and row2 > last_deal:
            report.add("замечание", where, sheet, cell, "СУММ захватывает пустые строки над «Всего»")


def consider_formula(report, where, sheet, cell, formula, sig, expected, role, hand_shapes):
    if not formula:
        report.add("ошибка", where, sheet, cell, role + ": нет формулы")
        return False
    upper = formula.upper()
    if "#REF!" in upper or "ССЫЛКА" in upper:
        report.add("ошибка", where, sheet, cell, role + ": формула содержит #ССЫЛКА!")
        return False
    report.checked += 1
    if sig in expected:
        return True
    known = hand_shapes.get(role, set())
    if sig in known:
        report.add("замечание", where, sheet, cell, role + ": формула как в шаблоне, канон другой")
        return False
    short = sig if len(sig) <= 180 else sig[:177] + "..."
    want = " или ".join(expected) if expected else "формула канона"
    if len(want) > 180:
        want = want[:177] + "..."
    report.add("ошибка", where, sheet, cell, role + ": «%s». Ожидалось: %s" % (short, want))
    return False


def record(shapes, role, sig):
    if sig:
        shapes.setdefault(role, set()).add(sig)


def check_date_cell(report, where, sheet, grid, row, col, title, required):
    if col <= 0:
        return
    state = date_state(grid.raw(row, col))
    cell = addr(col, row)
    if state == "bad":
        report.add("ошибка", where, sheet, cell, title + ": в ячейке число не похоже на дату")
    elif state == "empty" and required:
        report.add("замечание", where, sheet, cell, title + ": дата пустая")


def check_date_formats(report, where, sheet, grid, cols, rows):
    for key in QTY_DATE_KEYS:
        col = int(cols.get(key) or 0)
        if col <= 0:
            continue
        for row in rows:
            if is_date_format(grid.number_format(row, col)):
                report.add(
                    "ошибка",
                    where,
                    sheet,
                    addr(col, row),
                    "у количества или суммы формат даты (из-за него видно 01.01.1900)",
                )


def formula_blob(grid, row):
    bits = []
    for col in range(1, 81):
        formula = grid.formula(row, col)
        if formula:
            bits.append(formula)
    return "\n".join(bits)


def row_is_blank(grid, row):
    for col in range(1, 81):
        if grid.formula(row, col):
            return False
        if grid.text(row, col).strip():
            return False
    return True


def gap_kind(grid, row, fin_col, total):
    if row_is_blank(grid, row):
        return "empty"
    blob = formula_blob(grid, row)
    upper = blob.upper()
    if "24000000" in blob and fin_col:
        letter = get_column_letter(fin_col)
        if "#REF!" not in upper and "ССЫЛКА" not in blob and re.search(r"%s\$?%d\b" % (letter, total), blob, re.I):
            return "canon"
    return "junk"


def threshold_gaps(report, where, sheet, grid, fin_col, last_deal, total):
    allowed = []
    if not last_deal or not total or last_deal + 1 >= total:
        return allowed
    for row in range(last_deal + 1, total):
        kind = gap_kind(grid, row, fin_col, total)
        if kind == "empty":
            allowed.append(row)
        elif kind == "canon":
            report.add("ошибка", where, sheet, "A%d" % row, "порог 24 000 000 записан над «Всего»")
            allowed.append(row)
        else:
            report.add("ошибка", where, sheet, "A%d" % row, "над «Всего» остались формулы или значения")
            allowed.append(row)
    return allowed


def check_investor_copy(report, where, grid, cols, header, number_row, total, data):
    if where != "макрос":
        return
    col = int(cols.get("investor") or 0)
    if col <= 0 or not total:
        return
    donors = set()
    for row in range(header + 1, total):
        if number_row and row == number_row:
            continue
        if row in data or is_total_row(grid, row) or is_footer_row(grid, row):
            continue
        text = grid.text(row, col).strip()
        if text:
            donors.add(squash(text))
    if not donors:
        return
    for row in data:
        text = squash(grid.text(row, col))
        if text and text in donors:
            report.add(
                "ошибка",
                where,
                grid.ws.title,
                addr(col, row),
                "инвестор скопирован со строки без кода бумаги",
            )


def place_block(report, where, sheet, header, number_row, total, data, footers, kind_name, allowed_gaps=()):
    if not total:
        report.add("ошибка", where, sheet, "", "нет строки «Всего»")
        return
    above = [row for row in data if row < total]
    report.line(
        "%s, лист «%s»: %s, строка номеров %s, сделок %d, «Всего» %d"
        % (
            where,
            sheet,
            kind_name,
            str(number_row) if number_row else "не найдена",
            len(above),
            total,
        )
    )
    if not number_row:
        report.add(
            "замечание",
            where,
            sheet,
            "",
            "строка номеров не найдена (в первых 20 столбцах меньше 8 номеров колонок)",
        )
    for row in data:
        if number_row and header < row < number_row:
            report.add("ошибка", where, sheet, "A%d" % row, "сделка стоит выше строки номеров")
        if row > total:
            report.add("ошибка", where, sheet, "A%d" % row, "сделка стоит ниже «Всего»")
    if above and above[-1] + 1 != total:
        gaps = [row for row in range(above[-1] + 1, total) if row not in allowed_gaps]
        if gaps:
            report.add(
                "ошибка",
                where,
                sheet,
                "A%d" % total,
                "между последней сделкой и «Всего» есть лишние строки",
            )
    if len(above) >= 2:
        present = set(above)
        for row in range(above[0] + 1, above[-1]):
            if row not in present and row != number_row:
                report.add("замечание", where, sheet, "A%d" % row, "пустая строка внутри блока сделок")
    for row in footers:
        if row < total:
            report.add("ошибка", where, sheet, "A%d" % row, "подпись подвала стоит выше «Всего»")
        elif row == total + 1:
            report.add("ошибка", where, sheet, "A%d" % row, "подпись подвала стоит на строке порога под «Всего»")


def numeric_plain(report, where, sheet, values, col, start, end, total_row, title):
    if values is None or start <= 0 or end < start:
        return False
    got = cached_number(values, total_row, col)
    body = sum_cached(values, col, start, end)
    if got is None or body is None:
        return False
    if not nearly(got, body):
        report.add(
            "замечание",
            where,
            sheet,
            addr(col, total_row),
            "%s: кэш (cache) %s не сходится с суммой столбца %s" % (title, _money(got), _money(body)),
        )
    return True


def _money(value):
    return ("%.2f" % value).replace(".", ",")


def check_ordinary(report, where, grid, values, hand_shapes, shapes):
    header = find_marker(grid, "код ц/б", 40)
    if not header:
        return
    cols = map_ordinary(grid, header)
    if not cols.get("code"):
        return
    if not cols.get("costNom") and not cols.get("dealBuy"):
        report.add("замечание", where, grid.ws.title, "", "шапка с «Код ц/б» не похожа на обычный регистр")
        return
    col_of_key = col_key_map(cols)
    number_row = 0
    for row in range(header + 1, header + 13):
        if is_number_row(grid, row):
            number_row = row
            break
    limit, truncated = sheet_limit(grid.ws, header)
    if truncated:
        report.add("замечание", where, grid.ws.title, "", "лист очень длинный, смотрел только %d строк под шапкой" % SCAN_EXTRA)

    def is_data(row):
        if number_row and row == number_row:
            return False
        return is_security(grid.text(row, cols["code"])) or is_deal_id(grid.text(row, cols.get("dealBuy") or 0)) or is_deal_id(
            grid.text(row, cols.get("saleNo") or 0)
        )

    totals, data, footers = layout_rows(grid, header, limit, number_row, is_data)
    mid = totals[:-1] if len(totals) > 1 else []
    total = totals[-1] if totals else 0
    for row in mid:
        if not total or row < total:
            report.add("ошибка", where, grid.ws.title, "A%d" % row, "ещё одна строка «Всего» выше последней")
    above = [row for row in data if row < total]
    last_deal = above[-1] if above else 0
    allowed = threshold_gaps(report, where, grid.ws.title, grid, int(cols.get("finrez") or 0), last_deal, total)
    place_block(report, where, grid.ws.title, header, number_row, total, data, footers, "обычный регистр", allowed)
    check_investor_copy(report, where, grid, cols, header, number_row, total, above)
    if not total:
        return
    orange = total + 1
    first_deal = above[0] if above else 0
    check_date_formats(report, where, grid.ws.title, grid, cols, above + [total, orange])
    _ordinary_rows(report, where, grid, cols, col_of_key, above, total, hand_shapes, shapes)
    _ordinary_totals(
        report, where, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, hand_shapes, shapes
    )


def _sold(grid, cols, row):
    if is_deal_id(grid.text(row, int(cols.get("saleNo") or 0))):
        return True
    qty_col = int(cols.get("saleQty") or 0)
    if qty_col <= 0:
        return False
    value = grid.raw(row, qty_col)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) > 0
    return False


def _ordinary_rows(report, where, grid, cols, col_of_key, data, total, hand_shapes, shapes):
    sheet = grid.ws.title
    qty = token(cols, col_of_key, "qtyFact")
    price = token(cols, col_of_key, "priceBuy")
    nom = token(cols, col_of_key, "nomLeft")
    cost_opts = amount_options(qty, price, nom)
    sale_qty = token(cols, col_of_key, "saleQty")
    sale_price = token(cols, col_of_key, "salePrice")
    sale_nom = token(cols, col_of_key, "nomSale")
    sale_opts = amount_options(sale_qty, sale_price, sale_nom)
    cost_rub = ""
    cost_nom = token(cols, col_of_key, "costNom")
    rate = token(cols, col_of_key, "rateBuy")
    if cost_nom and rate and int(cols.get("costRub") or 0) not in (0, int(cols.get("costNom") or 0)):
        cost_rub = "=%s*%s" % (cost_nom, rate)
    sale_amt = token(cols, col_of_key, "saleAmt1")
    sale_rate = token(cols, col_of_key, "saleRate")
    sale_amt2 = ""
    if sale_amt and sale_rate and int(cols.get("saleAmt2") or 0) not in (0, int(cols.get("saleAmt1") or 0)):
        sale_amt2 = "=%s*%s" % (sale_amt, sale_rate)
    income = join_plus(cols, col_of_key, ("saleAmt2", "saleNkd2"))
    expense = join_plus(cols, col_of_key, ("costRub", "nkd3", "commExchBuy", "commBuy2", "counterBuy", "commExchSale", "saleComm", "saleCounter"))
    fin_pct = expected_finrez(cols, col_of_key, True)
    fin_stock = expected_finrez(cols, col_of_key, False)
    fin_tok = token(cols, col_of_key, "finrez")
    rate_tok = token(cols, col_of_key, "taxRate")
    tax = ""
    if fin_tok and rate_tok:
        tax = norm_ops("=ОКРУГЛ(%s*%s%%;0)" % (fin_tok, rate_tok))
    low = token(cols, col_of_key, "marketLow")
    benefit_qty = token(cols, col_of_key, "qtyFact")
    benefit = ""
    if low and benefit_qty and price:
        benefit = "=ОКРУГЛ(%s*%s;2)-ОКРУГЛ(%s*%s;2)" % (low, benefit_qty, price, benefit_qty)
    for row in data:
        sold = _sold(grid, cols, row)
        if benefit:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "matBenefit", "материальная выгода", [benefit], hand_shapes, shapes)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "costNom", "сумма покупки", cost_opts, hand_shapes, shapes)
        if cost_rub:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "costRub", "сумма покупки в рублях", [cost_rub], hand_shapes, shapes)
        for key, title in (("dateBuy", "дата заключения"), ("dateRight", "дата перехода права"), ("datePay", "дата оплаты")):
            check_date_cell(report, where, sheet, grid, row, int(cols.get(key) or 0), title, False)
        if not sold:
            fin_col = int(cols.get("finrez") or 0)
            if fin_col and grid.formula(row, fin_col):
                report.add("замечание", where, sheet, addr(fin_col, row), "на строке без продажи есть формула финансового результата")
            continue
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "saleAmt1", "сумма продажи", sale_opts, hand_shapes, shapes)
        if sale_amt2:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "saleAmt2", "сумма продажи в рублях", [sale_amt2], hand_shapes, shapes)
        if income:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "income1530", "доход 1530", ["=" + income], hand_shapes, shapes)
        if expense:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "expense201", "расход 201", ["=" + expense], hand_shapes, shapes)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "finrez", "финансовый результат", [fin_pct, fin_stock], hand_shapes, shapes)
        if tax:
            _one(report, where, sheet, grid, cols, col_of_key, row, total, "taxSum", "налог строки", [tax], hand_shapes, shapes)
        check_date_cell(report, where, sheet, grid, row, int(cols.get("saleDate") or 0), "дата заключения продажи", False)


def _one(report, where, sheet, grid, cols, col_of_key, row, total, key, title, expected, hand_shapes, shapes):
    col = int(cols.get(key) or 0)
    if col <= 0 or not expected:
        return
    formula = grid.formula(row, col)
    sig, _ranges = signature(formula, row, col_of_key, total)
    record(shapes, title, sig)
    consider_formula(report, where, sheet, addr(col, row), formula, sig, expected, title, hand_shapes)


def _ordinary_totals(report, where, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, hand_shapes, shapes):
    sheet = grid.ws.title
    if is_footer_row(grid, orange):
        report.add("ошибка", where, sheet, "A%d" % orange, "подпись подвала стоит на строке порога под «Всего»")
    pairs = (
        ("coupOther", "иные доходы на «Всего»", None, 0),
        ("coupDep", "купонный расход на «Всего»", None, 0),
    )
    for key, title, _base, _off in pairs:
        _total_plain(report, where, sheet, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, key, title, hand_shapes, shapes)
    _total_plus(
        report, where, sheet, grid, values, cols, col_of_key, total, number_row, first_deal, last_deal,
        "income1530", "coupRub", 5, "доход 1530 на «Всего»", hand_shapes, shapes,
    )
    _total_plus(
        report, where, sheet, grid, values, cols, col_of_key, total, number_row, first_deal, last_deal,
        "expense201", "coupExp", 4, "расход 201 на «Всего»", hand_shapes, shapes,
    )
    _total_fin(report, where, sheet, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, hand_shapes, shapes)
    _total_tax(report, where, sheet, grid, cols, col_of_key, total, orange, hand_shapes, shapes)
    seen = {int(cols.get(key) or 0) for key in ("coupOther", "coupDep", "income1530", "expense201", "finrez", "taxSum")}
    for col in range(1, 131):
        if col in seen:
            continue
        formula = grid.formula(total, col)
        if not formula:
            continue
        sig, ranges = signature(formula, total, col_of_key, total)
        if "СУММ(" not in sig and "SUM(" not in formula.upper():
            continue
        title = "сумма столбца на «Всего»"
        record(shapes, title, sig)
        check_ranges(report, where, sheet, addr(col, total), ranges, col, number_row, first_deal, last_deal, total)


def _total_plain(report, where, sheet, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, key, title, hand_shapes, shapes):
    col = int(cols.get(key) or 0)
    sp = span_token(cols, col_of_key, key)
    if col <= 0 or not sp:
        report.add("замечание", where, sheet, "", title + ": столбец не найден по шапке")
        return
    expected = ["=СУММ(" + sp + ")"]
    formula = grid.formula(total, col)
    sig, ranges = signature(formula, total, col_of_key, total)
    record(shapes, title, sig)
    consider_formula(report, where, sheet, addr(col, total), formula, sig, expected, title, hand_shapes)
    check_ranges(report, where, sheet, addr(col, total), ranges, col, number_row, first_deal, last_deal, total)
    if ranges:
        numeric_plain(report, where, sheet, values, col, ranges[0][1], ranges[0][3], total, title)


def _total_plus(report, where, sheet, grid, values, cols, col_of_key, total, number_row, first_deal, last_deal, key, add_key, offset, title, hand_shapes, shapes):
    col = int(cols.get(key) or 0)
    sp = span_token(cols, col_of_key, key)
    add = addend_token(cols, col_of_key, add_key, key, offset)
    if col <= 0 or not sp or not add:
        report.add("замечание", where, sheet, "", title + ": столбец не найден по шапке")
        return
    expected = ["=СУММ(" + sp + ")+" + add]
    if key == "expense201":
        below = _row_token(cols, col_of_key, "coupExp", total + 3)
        if below:
            expected = ["=СУММ(" + sp + ")+" + add + "+" + below]
    formula = grid.formula(total, col)
    sig, ranges = signature(formula, total, col_of_key, total)
    record(shapes, title, sig)
    consider_formula(report, where, sheet, addr(col, total), formula, sig, expected, title, hand_shapes)
    check_ranges(report, where, sheet, addr(col, total), ranges, col, number_row, first_deal, last_deal, total)
    if not ranges or values is None:
        return
    body = sum_cached(values, col, ranges[0][1], ranges[0][3])
    add_col = _token_col(add, col_of_key)
    extra = cached_number(values, total, add_col) if add_col else None
    got = cached_number(values, total, col)
    if body is None or extra is None or got is None:
        return
    if not nearly(got, body + extra):
        report.add("замечание", where, sheet, addr(col, total), title + ": кэш не сходится с СУММ плюс соседняя ячейка")


def _row_token(cols, col_of_key, key, row):
    name = token(cols, col_of_key, key).strip("{}")
    if not name or row <= 0:
        return ""
    return "{%s@%d}" % (name, row)


def _token_col(token_text, col_of_key):
    name = token_text.strip("{}").split("@")[0]
    for col, key in col_of_key.items():
        if key == name:
            return col
    if name.startswith("c") and name[1:].isdigit():
        return int(name[1:])
    return 0


def _total_fin(report, where, sheet, grid, values, cols, col_of_key, total, orange, number_row, first_deal, last_deal, hand_shapes, shapes):
    col = int(cols.get("finrez") or 0)
    sp = span_token(cols, col_of_key, "finrez")
    add = addend_token(cols, col_of_key, "coupNkdRub", "finrez", 6)
    add_orange = addend_token(cols, col_of_key, "coupNkdRub", "finrez", 6, "всего")
    if col <= 0 or not sp or not add:
        report.add("замечание", where, sheet, "", "финансовый результат на «Всего»: столбец не найден по шапке")
        return
    fin_name = token(cols, col_of_key, "finrez")
    below = _row_token(cols, col_of_key, "coupExp", total + 3)
    expected = "=ЕСЛИ((СУММ(" + sp + ")+" + add + ")>24000000;24000000;СУММ(" + sp + ")+" + add + ")"
    if below:
        expected += "-" + below
    formula = grid.formula(total, col)
    sig, ranges = signature(formula, total, col_of_key, total)
    record(shapes, "финрезультат на «Всего»", sig)
    consider_formula(report, where, sheet, addr(col, total), formula, sig, [expected], "финрезультат на «Всего»", hand_shapes)
    check_ranges(report, where, sheet, addr(col, total), ranges, col, number_row, first_deal, last_deal, total)
    orange_expected = "=ЕСЛИ(" + fin_name + "@всего<24000000;0;СУММ(" + sp + ")-" + fin_name + "@всего+" + add_orange + ")"
    orange_expected = orange_expected.replace(fin_name + "@всего", fin_name[:-1] + "@всего}")
    # fin_name already includes braces. Rebuild cleanly.
    bare = fin_name[1:-1]
    orange_expected = "=ЕСЛИ({%s@всего}<24000000;0;СУММ(%s)-{%s@всего}+%s)" % (bare, sp, bare, add_orange)
    oformula = grid.formula(orange, col)
    osig, _oranges = signature(oformula, orange, col_of_key, total)
    record(shapes, "финрезультат на строке порога", osig)
    consider_formula(
        report, where, sheet, addr(col, orange), oformula, osig, [orange_expected], "финрезультат на строке порога", hand_shapes
    )
    if not ranges or values is None:
        return
    body = sum_cached(values, col, ranges[0][1], ranges[0][3])
    add_col = _token_col(add, col_of_key)
    extra = cached_number(values, total, add_col) if add_col else None
    got = cached_number(values, total, col)
    if body is None or extra is None or got is None:
        return
    raw = body + extra
    want = 24000000.0 if raw > 24000000 else raw
    if not nearly(got, want):
        report.add("замечание", where, sheet, addr(col, total), "финрезультат на «Всего»: кэш не сходится с ограничением 24 000 000")


def _total_tax(report, where, sheet, grid, cols, col_of_key, total, orange, hand_shapes, shapes):
    col = int(cols.get("taxSum") or 0)
    fin = token(cols, col_of_key, "finrez")
    rate = token(cols, col_of_key, "taxRate")
    if col <= 0 or not fin or not rate:
        report.add("замечание", where, sheet, "", "налог на «Всего»: столбец не найден по шапке")
        return
    expected = norm_ops("=ЕСЛИ(%s>0;ОКРУГЛ(%s*%s%%;0);0)" % (fin, fin, rate))
    for row, title in ((total, "налог на «Всего»"), (orange, "налог на строке порога")):
        formula = grid.formula(row, col)
        sig, _ranges = signature(formula, row, col_of_key, total)
        record(shapes, title, sig)
        consider_formula(report, where, sheet, addr(col, row), formula, sig, [expected], title, hand_shapes)


def _filled(grid, col, row):
    if col <= 0:
        return False
    value = grid.raw(row, col)
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def check_repo(report, where, grid, values, hand_shapes, shapes):
    header = find_marker(grid, "номер сделки репо", 90)
    if not header:
        return
    cols = map_repo(grid, header)
    if not cols.get("dealNo"):
        report.add("замечание", where, grid.ws.title, "", "на листе есть «Номер сделки РЕПО», но столбец номера не найден")
        return
    col_of_key = col_key_map(cols)
    number_row = 0
    for row in range(header + 1, header + 13):
        if is_number_row(grid, row):
            number_row = row
            break
    limit, truncated = sheet_limit(grid.ws, header)
    if truncated:
        report.add("замечание", where, grid.ws.title, "", "лист очень длинный, смотрел только %d строк под шапкой" % SCAN_EXTRA)
    deal_col = int(cols["dealNo"])

    def is_data(row):
        return is_deal_id(grid.text(row, deal_col))

    totals, data, footers = layout_rows(grid, header, limit, number_row, is_data)
    total = totals[-1] if totals else 0
    for row in totals[:-1]:
        report.add("ошибка", where, grid.ws.title, "A%d" % row, "ещё одна строка «Всего» выше последней")
    place_block(report, where, grid.ws.title, header, number_row, total, data, footers, "регистр РЕПО")
    if not total:
        return
    above = [row for row in data if row < total]
    first_deal = above[0] if above else 0
    last_deal = above[-1] if above else 0
    check_date_formats(report, where, grid.ws.title, grid, cols, above + [total])
    _repo_rows(report, where, grid, cols, col_of_key, above, total, hand_shapes, shapes)
    _repo_order(report, where, grid, cols, above)
    _repo_sums(report, where, grid, values, cols, col_of_key, total, number_row, first_deal, last_deal, shapes)


def _repo_rows(report, where, grid, cols, col_of_key, data, total, hand_shapes, shapes):
    sheet = grid.ws.title
    for row in data:
        leg1 = _filled(grid, int(cols.get("dir1") or 0), row) or _filled(grid, int(cols.get("qty1") or 0), row)
        leg2 = _filled(grid, int(cols.get("dir2") or 0), row) or _filled(grid, int(cols.get("qty2") or 0), row)
        if not leg1:
            report.add("ошибка", where, sheet, addr(int(cols["dealNo"]), row), "строка РЕПО без первой части")
        for key, title, need in (
            ("concl", "дата заключения РЕПО", leg1),
            ("in1", "дата поступления первой части", leg1),
            ("pay1", "дата оплаты первой части", leg1),
            ("in2", "дата поступления второй части", leg2),
            ("pay2", "дата оплаты второй части", leg2),
        ):
            check_date_cell(report, where, sheet, grid, row, int(cols.get(key) or 0), title, False)
        _repo_amt(report, where, sheet, grid, cols, col_of_key, row, total, "1", leg1, hand_shapes, shapes)
        _repo_amt(report, where, sheet, grid, cols, col_of_key, row, total, "2", leg2, hand_shapes, shapes)
        _repo_sign(report, where, sheet, grid, cols, col_of_key, row, total, hand_shapes, shapes)


def _repo_amt(report, where, sheet, grid, cols, col_of_key, row, total, part, needed, hand_shapes, shapes):
    if not needed:
        return
    qty = token(cols, col_of_key, "qty" + part)
    nom = token(cols, col_of_key, "nom" + part)
    price = token(cols, col_of_key, "price" + part)
    # Макрос пишет количество * номинал * цена / 100.
    opts = []
    if qty and nom and price:
        opts.append("=ОКРУГЛ(%s*%s*%s/100;2)" % (qty, nom, price))
    if qty and price:
        opts.append("=ОКРУГЛ(%s*%s;2)" % (qty, price))
    _one(report, where, sheet, grid, cols, col_of_key, row, total, "amt" + part, "сумма части " + part, opts, hand_shapes, shapes)
    amt = token(cols, col_of_key, "amt" + part)
    rate = token(cols, col_of_key, "rate" + part)
    if amt and rate:
        _one(
            report, where, sheet, grid, cols, col_of_key, row, total, "rub" + part,
            "рубли части " + part, ["=ОКРУГЛ(%s*%s;2)" % (amt, rate)], hand_shapes, shapes,
        )
    nkd = token(cols, col_of_key, "nkd" + part)
    nkd_r = "nkd1r" if part == "1" else "nkd2r"
    if nkd and rate and int(cols.get(nkd_r) or 0):
        _one(
            report, where, sheet, grid, cols, col_of_key, row, total, nkd_r,
            "НКД в рублях части " + part, ["=ОКРУГЛ(%s*%s;2)" % (nkd, rate)], hand_shapes, shapes,
        )


def _repo_sign(report, where, sheet, grid, cols, col_of_key, row, total, hand_shapes, shapes):
    direction = squash(grid.text(row, int(cols.get("dir1") or 0)))
    if not direction:
        report.add("замечание", where, sheet, addr(int(cols.get("dir1") or 1), row), "у строки РЕПО пустое направление первой части")
        return
    amt1 = token(cols, col_of_key, "amt1")
    nkd1 = token(cols, col_of_key, "nkd1")
    amt2 = token(cols, col_of_key, "amt2")
    nkd2 = token(cols, col_of_key, "nkd2")
    rate2 = token(cols, col_of_key, "rate2")
    income = token(cols, col_of_key, "income")
    expense = token(cols, col_of_key, "expense")
    if amt1 and nkd1 and amt2 and nkd2 and rate2 and income and expense:
        if direction.startswith("покуп"):
            expr = "(-%s-%s+%s+%s)*%s" % (amt1, nkd1, amt2, nkd2, rate2)
            inc = "=ЕСЛИ(%s>0;%s;0)" % (expr, expr)
            exp = '=ЕСЛИ(%s=0;%s;"")' % (income, expr)
        else:
            expr = "(%s+%s-%s-%s)*%s" % (amt1, nkd1, amt2, nkd2, rate2)
            exp = "=ЕСЛИ(%s<0;%s;0)" % (expr, expr)
            inc = '=ЕСЛИ(%s=0;%s;"")' % (expense, expr)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "income", "доход РЕПО", [inc], hand_shapes, shapes)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "expense", "расход РЕПО", [exp], hand_shapes, shapes)
    exch = token(cols, col_of_key, "exch")
    broker = token(cols, col_of_key, "broker")
    if income and expense and exch and broker:
        base = "=ЕСЛИ(Ч(%s)=0;%s-%s-%s;%s-%s-%s)" % (income, expense, exch, broker, income, exch, broker)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "base", "налоговая база РЕПО", [base], hand_shapes, shapes)
    pay1 = token(cols, col_of_key, "pay1")
    pay2 = token(cols, col_of_key, "pay2")
    rub1 = token(cols, col_of_key, "rub1")
    nkd1r = token(cols, col_of_key, "nkd1r")
    if expense and pay1 and pay2 and rub1 and nkd1r:
        rate = "=ОКРУГЛ(-%s/(%s-%s)*365*100/(%s+%s);2)" % (expense, pay2, pay1, rub1, nkd1r)
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "rateRepo", "ставка РЕПО", [rate], hand_shapes, shapes)
    if int(cols.get("limRub") or 0):
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "limRub", "предел рублей", ["=16,5*1,8"], hand_shapes, shapes)
    if int(cols.get("limFx") or 0):
        _one(report, where, sheet, grid, cols, col_of_key, row, total, "limFx", "предел валюты", ["=16,5*0,8"], hand_shapes, shapes)


def _repo_order(report, where, grid, cols, data):
    issue_col = int(cols.get("issue") or 0)
    deal_col = int(cols.get("dealNo") or 0)
    if issue_col <= 0 or len(data) < 2:
        return
    prev = None
    for row in data:
        issue = squash(grid.text(row, issue_col))
        deal = str(grid.raw(row, deal_col) or "").strip()
        key = (issue, _deal_sort(deal))
        if prev is not None and key < prev:
            report.add("замечание", where, grid.ws.title, "A%d" % row, "строки РЕПО идут не по выпуску и номеру сделки")
            return
        prev = key


def _deal_sort(text):
    if re.fullmatch(r"\d+(\.0+)?", text):
        return (0, int(float(text)))
    return (1, text)


def _repo_sums(report, where, grid, values, cols, col_of_key, total, number_row, first_deal, last_deal, shapes):
    sheet = grid.ws.title
    found = False
    for col in range(1, 131):
        formula = grid.formula(total, col)
        if not formula:
            continue
        sig, ranges = signature(formula, total, col_of_key, total)
        if "СУММ(" not in sig:
            continue
        found = True
        record(shapes, "сумма РЕПО на «Всего»", sig)
        check_ranges(report, where, sheet, addr(col, total), ranges, col, number_row, first_deal, last_deal, total)
        if ranges and re.fullmatch(r"=СУММ\(\{[^}]+:[^}]+\}\)", sig):
            numeric_plain(report, where, sheet, values, col, ranges[0][1], ranges[0][3], total, "сумма РЕПО")
    if not found and first_deal:
        report.add("замечание", where, sheet, "A%d" % total, "на «Всего» нет формулы СУММ")


def compare_shapes(report, hand_shapes, macro_shapes):
    roles = sorted(set(hand_shapes) | set(macro_shapes))
    for role in roles:
        only_macro = macro_shapes.get(role, set()) - hand_shapes.get(role, set())
        only_hand = hand_shapes.get(role, set()) - macro_shapes.get(role, set())
        if only_macro:
            report.add("справка", "макрос", "", "", role + ": в макросе %d форм, которых нет в шаблоне" % len(only_macro))
        if only_hand:
            report.add("справка", "шаблон", "", "", role + ": в шаблоне %d форм, которых нет в макросе" % len(only_hand))


def load_pair(path):
    book = load_workbook(path, data_only=False)
    try:
        values = load_workbook(path, data_only=True)
    except Exception:
        values = None
    return book, values


def check_kind(report, where, book, values, kind, hand_shapes, shapes):
    count = 0
    for ws in book.worksheets:
        grid = Grid(ws)
        value_ws = values[ws.title] if values is not None and ws.title in values.sheetnames else None
        if kind == "repo":
            if not find_marker(grid, "номер сделки репо", 90):
                continue
            count += 1
            check_repo(report, where, grid, value_ws, hand_shapes, shapes)
        else:
            if find_marker(grid, "номер сделки репо", 90):
                continue
            if not find_marker(grid, "код ц/б", 40):
                continue
            count += 1
            check_ordinary(report, where, grid, value_ws, hand_shapes, shapes)
    return count


def _close_pair(book, values):
    if book is not None:
        book.close()
    if values is not None:
        values.close()


def run_side(report, title, hand_path, macro_path, kind, hand_shapes, macro_shapes):
    report.line(title)
    report.line("Шаблон (template): %s" % hand_path)
    report.line("Макрос (macro): %s" % macro_path)
    report.line("")
    report.scope = title
    hand_book = None
    hand_values = None
    macro_book = None
    macro_values = None
    try:
        try:
            hand_book, hand_values = load_pair(hand_path)
        except Exception as exc:
            report.add("ошибка", "макрос", "", "", "не открылся шаблон «%s»: %s" % (title, exc))
            return
        try:
            macro_book, macro_values = load_pair(macro_path)
        except Exception as exc:
            report.add("ошибка", "макрос", "", "", "не открылся файл макроса «%s»: %s" % (title, exc))
            return
        marker = "«Номер сделки РЕПО»" if kind == "repo" else "«Код ц/б»"
        hand_count = check_kind(report, "шаблон", hand_book, hand_values, kind, {}, hand_shapes)
        macro_count = check_kind(report, "макрос", macro_book, macro_values, kind, hand_shapes, macro_shapes)
        if macro_count == 0:
            report.add("ошибка", "макрос", "", "", "в файле макроса «%s» нет листа с шапкой %s" % (title, marker))
        if hand_count == 0:
            report.add("замечание", "шаблон", "", "", "в шаблоне «%s» нет листа с шапкой %s, сверка только с каноном" % (title, marker))
    finally:
        report.scope = ""
        _close_pair(hand_book, hand_values)
        _close_pair(macro_book, macro_values)


def run_compare(ordinary_hand, ordinary_macro, repo_hand, repo_macro):
    report = Report()
    report.line("Сделки и их число не сравниваются. Обычный регистр и регистр РЕПО — разные книги.")
    report.line("")
    hand_shapes = {}
    macro_shapes = {}
    if ordinary_hand and ordinary_macro:
        run_side(report, "Обычный регистр", ordinary_hand, ordinary_macro, "ordinary", hand_shapes, macro_shapes)
    if repo_hand and repo_macro:
        run_side(report, "Регистр РЕПО", repo_hand, repo_macro, "repo", hand_shapes, macro_shapes)
    compare_shapes(report, hand_shapes, macro_shapes)
    return report


def _unit_formulas():
    assert to_local("=ROUND((H6*I6*J6/100),2)") == "=ОКРУГЛ((H6*I6*J6/100);2)"
    assert loosen(to_local("=ROUND((H6*I6*J6/100),2)")) == "=ОКРУГЛ(H6*I6*J6/100;2)"
    assert to_local("=16.5*1.8") == "=16,5*1,8"
    assert to_local("=16,5*1,8") == "=16,5*1,8"
    got = to_local('=IF(N(AB5)=0,AC5-AD5-AE5,AB5-AD5-AE5)')
    assert got == "=ЕСЛИ(Ч(AB5)=0;AC5-AD5-AE5;AB5-AD5-AE5)", got
    assert to_local('=IF(A1=0,B1,"")') == '=ЕСЛИ(A1=0;B1;"")'


def _headers(ws, row, pairs):
    for col, text in pairs:
        ws.cell(row, col, text)


def _number_row(ws, row):
    for col in range(1, 21):
        ws.cell(row, col, col)


def _ord_headers():
    return [
        (1, "Код ц/б"),
        (2, "Номер сделки приобретения"),
        (3, "Дата заключения приобретения"),
        (4, "Дата перехода права приобретения"),
        (5, "Дата оплаты приобретения"),
        (6, "Первоначальное количество"),
        (7, "Фактическое количество"),
        (8, "Цена приобретения"),
        (9, "Номинал"),
        (10, "Стоимость приобретения в валюте номинала"),
        (11, "Курс оплаты"),
        (12, "Стоимость приобретения руб"),
        (13, "Номер сделки реализации"),
        (14, "Дата заключения"),
        (15, "Количество"),
        (16, "Цена реализации"),
        (17, "Номинал реализации"),
        (18, "Стоимость реализации в валюте цены"),
        (19, "Курс выручки"),
        (20, "Стоимость реализации руб"),
        (21, "Доходы от реализации"),
        (22, "Расход на приобретение"),
        (23, "Финансовый результат"),
        (24, "Ставка налогообложения"),
        (25, "Сумма исчисленного налога"),
        (26, "Иные доходы"),
        (27, "Расходы по купонным выплатам"),
        (28, "Купоны сумма руб"),
        (29, "Купон с учетом НКД"),
        (30, "Купон расход на приобретение"),
        (31, "Номинал на дату приобретения"),
        (32, "Инвестор"),
        (33, "Нижняя граница"),
        (34, "Материальная выгода"),
    ]


def _put_ordinary_deal(ws, row, kind, deal_no, isin):
    when = datetime(2026, 1, 20, 21, 45, 0)
    ws.cell(row, 1, isin)
    ws.cell(row, 2, deal_no)
    for col in (3, 4, 5):
        ws.cell(row, col, when)
    ws.cell(row, 6, 10)
    ws.cell(row, 7, 10)
    ws.cell(row, 8, 100)
    ws.cell(row, 9, 1000)
    ws.cell(row, 11, 1)
    ws.cell(row, 31, 1000)
    qty, price, nom = get_column_letter(7), get_column_letter(8), get_column_letter(9)
    cost, rate = get_column_letter(10), get_column_letter(11)
    if kind == "percent":
        ws.cell(row, 10, "=ROUND((%s%d*%s%d*%s%d/100),2)" % (qty, row, price, row, nom, row))
    else:
        ws.cell(row, 10, "=ROUND((%s%d*%s%d),2)" % (qty, row, price, row))
    ws.cell(row, 12, "=%s%d*%s%d" % (cost, row, rate, row))
    low, qty_l, price_l = get_column_letter(33), get_column_letter(7), get_column_letter(8)
    ws.cell(row, 34, "=ROUND((%s%d*%s%d),2)-ROUND((%s%d*%s%d),2)" % (low, row, qty_l, row, price_l, row, qty_l, row))
    if kind == "purchase":
        return
    ws.cell(row, 13, deal_no + 1)
    ws.cell(row, 14, when)
    ws.cell(row, 15, 4)
    ws.cell(row, 16, 90)
    ws.cell(row, 17, 1000)
    ws.cell(row, 19, 1)
    ws.cell(row, 24, 13)
    sq, sp, sn = get_column_letter(15), get_column_letter(16), get_column_letter(17)
    sa, sr = get_column_letter(18), get_column_letter(19)
    if kind == "percent":
        ws.cell(row, 18, "=ROUND((%s%d*%s%d*%s%d/100),2)" % (sq, row, sp, row, sn, row))
    else:
        ws.cell(row, 18, "=ROUND((%s%d*%s%d),2)" % (sq, row, sp, row))
    ws.cell(row, 20, "=%s%d*%s%d" % (sa, row, sr, row))
    sale_rub = get_column_letter(20)
    cost_rub = get_column_letter(12)
    cost_nom = get_column_letter(10)
    nom_b, nom_s = get_column_letter(31), get_column_letter(17)
    fin, taxr, tax = get_column_letter(23), get_column_letter(24), get_column_letter(25)
    ws.cell(row, 21, "=%s%d" % (sale_rub, row))
    ws.cell(row, 22, "=%s%d" % (cost_rub, row))
    if kind == "percent":
        ws.cell(
            row, 23,
            "=SUM(%s%d)-0-SUM(%s%d)/%s%d*%s%d" % (sale_rub, row, cost_rub, row, nom_b, row, nom_s, row),
        )
    else:
        ws.cell(row, 23, "=SUM(%s%d)-0-SUM(%s%d)" % (sa, row, cost_nom, row))
    ws.cell(row, 25, "=ROUND(%s%d*%s%d%%,0)" % (fin, row, taxr, row))


def _put_ordinary_total(ws, total, orange, start, end, bad_sum):
    sum_from = start - 1 if bad_sum else start
    ws.cell(total, 1, "Всего:")
    for col in (26, 27):
        letter = get_column_letter(col)
        ws.cell(total, col, "=SUM(%s%d:%s%d)" % (letter, sum_from, letter, end))
    inc, rub = get_column_letter(21), get_column_letter(28)
    exp, exp_add = get_column_letter(22), get_column_letter(30)
    fin, nkd = get_column_letter(23), get_column_letter(29)
    rate, tax = get_column_letter(24), get_column_letter(25)
    ws.cell(total, 21, "=SUM(%s%d:%s%d)+%s%d" % (inc, start, inc, end, rub, total))
    bp = get_column_letter(30)
    extra = total + 3
    ws.cell(total, 22, "=SUM(%s%d:%s%d)+%s%d+%s%d" % (exp, start, exp, end, exp_add, total, bp, extra))
    ws.cell(total, 23, "=IF((SUM(%s%d:%s%d)+%s%d)>24000000,24000000,SUM(%s%d:%s%d)+%s%d)-%s%d" % (fin, start, fin, end, nkd, total, fin, start, fin, end, nkd, total, bp, extra))
    ws.cell(orange, 23, "=IF(%s%d<24000000,0,SUM(%s%d:%s%d)-%s%d+%s%d)" % (fin, total, fin, start, fin, end, fin, total, nkd, total))
    ws.cell(total, 24, 13)
    ws.cell(orange, 24, 13)
    ws.cell(total, 25, "=IF(%s%d>0,ROUND(%s%d*%s%d%%,0),0)" % (fin, total, fin, total, rate, total))
    ws.cell(orange, 25, "=IF(%s%d>0,ROUND(%s%d*%s%d%%,0),0)" % (fin, orange, fin, orange, rate, orange))
    ws.cell(orange + 1, 1, "Итого депозитарные расходы")


def build_ordinary(ws, deals, bad=False, stale=False):
    header, number, first = 10, 13, 14
    _headers(ws, header, _ord_headers())
    _number_row(ws, number)
    for offset, deal in enumerate(deals):
        _put_ordinary_deal(ws, first + offset, deal[0], deal[1], deal[2])
    last = first + len(deals) - 1
    extra = (1 if bad else 0) + (1 if stale else 0)
    total = last + 1 + extra
    _put_ordinary_total(ws, total, total + 1, first, last, bad)
    if bad:
        gap = last + 1
        fin = get_column_letter(23)
        ws.cell(gap, 23, "=IF(%s%d<24000000,0,SUM(%s%d:%s%d)-%s%d+%s%d)" % (fin, total, fin, first, fin, last, fin, total, fin, total))
        ws.cell(gap, 32, "Начальник отдела")
        ws.cell(first, 32, "Начальник отдела")
        ws.cell(first, 34, -100000)
        ws.cell(first, 3, 3)
        ws.cell(first, 7).number_format = "DD.MM.YYYY"
        ws.cell(total + 4, 1, "RU000A0ZZZZ9")
        ws.cell(total + 4, 2, 19999999999)


def _repo_headers():
    return [
        (1, "Инвестор"),
        (2, "Код ц/б"),
        (3, "Выпуск"),
        (4, "Номер сделки РЕПО"),
        (5, "Дата заключения"),
        (6, "Направление"),
        (7, "Дата поступления"),
        (8, "Дата оплаты"),
        (9, "Количество"),
        (10, "Номинал"),
        (11, "Цена сделки"),
        (12, "Курс"),
        (13, "Сумма в валюте"),
        (14, "Сумма руб"),
        (15, "НКД уплаченный"),
        (16, "Направление"),
        (17, "Дата поступления"),
        (18, "Дата оплаты"),
        (19, "Количество"),
        (20, "Номинал"),
        (21, "Цена сделки"),
        (22, "Курс"),
        (23, "Сумма в валюте"),
        (24, "Сумма руб"),
        (25, "НКД полученный"),
        (26, "НКД уплаченный руб"),
        (27, "НКД полученный руб"),
        (28, "Доходы в виде процентов"),
        (29, "Расходы в виде процентов"),
        (30, "Комиссия биржи"),
        (31, "Комиссия брокера"),
        (32, "Налоговая база"),
        (33, "Фактическая процентная ставка"),
        (34, "Предел 1,8"),
        (35, "Предел 0,8"),
    ]


def _put_repo_row(ws, row, direction, deal_no, issue):
    when = datetime(2026, 1, 12, 12, 0, 0)
    pay = datetime(2026, 1, 13, 0, 0, 0)
    pay2 = datetime(2026, 2, 13, 0, 0, 0)
    ws.cell(row, 2, "RU000A0JX0J2")
    ws.cell(row, 3, issue)
    ws.cell(row, 4, deal_no)
    ws.cell(row, 5, when)
    ws.cell(row, 6, direction)
    ws.cell(row, 7, when)
    ws.cell(row, 8, pay)
    ws.cell(row, 9, 10)
    ws.cell(row, 10, 1000)
    ws.cell(row, 11, 99)
    ws.cell(row, 12, 1)
    ws.cell(row, 15, 5)
    ws.cell(row, 16, "Покупка" if direction == "Продажа" else "Продажа")
    ws.cell(row, 17, pay2)
    ws.cell(row, 18, pay2)
    ws.cell(row, 19, 10)
    ws.cell(row, 20, 1000)
    ws.cell(row, 21, 101)
    ws.cell(row, 22, 1)
    ws.cell(row, 25, 6)
    ws.cell(row, 30, 1)
    ws.cell(row, 31, 2)

    def L(col):
        return get_column_letter(col)

    ws.cell(row, 13, "=ROUND(%s%d*%s%d*%s%d/100,2)" % (L(9), row, L(10), row, L(11), row))
    ws.cell(row, 14, "=ROUND(%s%d*%s%d,2)" % (L(13), row, L(12), row))
    ws.cell(row, 26, "=ROUND(%s%d*%s%d,2)" % (L(15), row, L(12), row))
    ws.cell(row, 23, "=ROUND(%s%d*%s%d*%s%d/100,2)" % (L(19), row, L(20), row, L(21), row))
    ws.cell(row, 24, "=ROUND(%s%d*%s%d,2)" % (L(23), row, L(22), row))
    ws.cell(row, 27, "=ROUND(%s%d*%s%d,2)" % (L(25), row, L(22), row))
    if direction == "Покупка":
        expr = "(-%s%d-%s%d+%s%d+%s%d)*%s%d" % (L(13), row, L(15), row, L(23), row, L(25), row, L(22), row)
        ws.cell(row, 28, "=IF(%s>0,%s,0)" % (expr, expr))
        ws.cell(row, 29, '=IF(%s%d=0,%s,"")' % (L(28), row, expr))
    else:
        expr = "(%s%d+%s%d-%s%d-%s%d)*%s%d" % (L(13), row, L(15), row, L(23), row, L(25), row, L(22), row)
        ws.cell(row, 29, "=IF(%s<0,%s,0)" % (expr, expr))
        ws.cell(row, 28, '=IF(%s%d=0,%s,"")' % (L(29), row, expr))
    ws.cell(row, 32, "=IF(N(%s%d)=0,%s%d-%s%d-%s%d,%s%d-%s%d-%s%d)" % (L(28), row, L(29), row, L(30), row, L(31), row, L(28), row, L(30), row, L(31), row))
    ws.cell(row, 33, "=ROUND((-%s%d/(%s%d-%s%d)*365*100/(%s%d+%s%d)),2)" % (L(29), row, L(18), row, L(8), row, L(14), row, L(26), row))
    ws.cell(row, 34, "=16.5*1.8")
    ws.cell(row, 35, "=16.5*0.8")


def build_repo(ws, rows, bad=False):
    header, number, first = 10, 13, 14
    _headers(ws, header, _repo_headers())
    _number_row(ws, number)
    for offset, item in enumerate(rows):
        _put_repo_row(ws, first + offset, item[0], item[1], item[2])
    last = first + len(rows) - 1
    total = last + 1
    ws.cell(total, 1, "Всего:")
    start = number if bad else first
    letter = get_column_letter(9)
    ws.cell(total, 9, "=SUM(%s%d:%s%d)" % (letter, start, letter, last))
    if bad:
        ws.cell(first, 7, 7)
        ws.cell(total + 3, 4, 18888888888)
        ws.cell(total + 3, 3, "Выпуск Я")


def _save_ordinary(path, deals, bad=False, stale=False):
    book = Workbook()
    ws = book.active
    ws.title = "Клиент"
    build_ordinary(ws, deals, bad=bad, stale=stale)
    book.save(path)
    book.close()


def _save_repo(path, rows, bad=False):
    book = Workbook()
    ws = book.active
    ws.title = "Клиент"
    build_repo(ws, rows, bad=bad)
    book.save(path)
    book.close()


def self_test():
    _unit_formulas()
    folder = Path(tempfile.mkdtemp(prefix="cmp-reg-"))
    ordinary_hand = folder / "ordinary-hand.xlsx"
    ordinary_ok = folder / "ordinary-macro.xlsx"
    ordinary_bad = folder / "ordinary-bad.xlsx"
    repo_hand = folder / "repo-hand.xlsx"
    repo_ok = folder / "repo-macro.xlsx"
    repo_bad = folder / "repo-bad.xlsx"
    _save_ordinary(ordinary_hand, [("purchase", 15304929811, "RU000A0JX0J2"), ("stock", 15304929812, "RU000A0JX0J2")])
    _save_ordinary(
        ordinary_ok,
        [
            ("purchase", 16000000001, "RU000A0AAAA1"),
            ("stock", 16000000002, "RU000A0AAAA1"),
            ("percent", 16000000003, "RU000A0AAAA2"),
        ],
        stale=True,
    )
    _save_ordinary(ordinary_bad, [("purchase", 17000000001, "RU000A0BBBB1"), ("stock", 17000000002, "RU000A0BBBB1")], bad=True)
    _save_repo(repo_hand, [("Покупка", 20000000001, "Альфа")])
    _save_repo(repo_ok, [("Покупка", 20000000009, "Альфа"), ("Продажа", 20000000010, "Бета")])
    _save_repo(repo_bad, [("Покупка", 20000000011, "Гамма")], bad=True)
    ok = run_compare(str(ordinary_hand), str(ordinary_ok), str(repo_hand), str(repo_ok))
    bad = run_compare(str(ordinary_hand), str(ordinary_bad), str(repo_hand), str(repo_bad))
    print(ok.render())
    print("---")
    print(bad.render())
    problems = []
    if ok.errors:
        problems.append("эталон дал ошибки макроса: %d" % ok.errors)
    if ok.checked < 20:
        problems.append("мало проверенных формул: %d" % ok.checked)
    text = bad.render()
    for needle in ("строку номеров", "ниже «Всего»", "не похоже на дату", "формат даты", "над «Всего»", "материальная выгода", "инвестор скопирован"):
        if needle not in text:
            problems.append("плохой файл не поймал: %s" % needle)
    if bad.errors < 4:
        problems.append("у плохого файла слишком мало ошибок: %d" % bad.errors)
    if problems:
        print("SELF-TEST FAIL")
        for item in problems:
            print(item)
        return 1
    print("SELF-TEST OK")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="Сверить шаблоны регистров и файлы макроса по формулам и месту строк")
    parser.add_argument("--ordinary-hand", help="ручная книга обычного регистра")
    parser.add_argument("--ordinary-macro", help="книга обычного регистра после макроса")
    parser.add_argument("--repo-hand", help="ручная книга регистра РЕПО")
    parser.add_argument("--repo-macro", help="книга регистра РЕПО после макроса")
    parser.add_argument("--self-test", action="store_true", help="проверить сам скрипт на маленьких книгах")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    ordinary = bool(args.ordinary_hand or args.ordinary_macro)
    repo = bool(args.repo_hand or args.repo_macro)
    if ordinary and not (args.ordinary_hand and args.ordinary_macro):
        print("Для обычного регистра нужны оба файла: --ordinary-hand и --ordinary-macro.")
        return 2
    if repo and not (args.repo_hand and args.repo_macro):
        print("Для регистра РЕПО нужны оба файла: --repo-hand и --repo-macro.")
        return 2
    if not ordinary and not repo:
        parser.print_help()
        print("Нужна хотя бы одна пара: обычный регистр или регистр РЕПО.")
        return 2
    report = run_compare(args.ordinary_hand, args.ordinary_macro, args.repo_hand, args.repo_macro)
    print(report.render())
    return 1 if report.errors else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
