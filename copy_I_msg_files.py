# 1.4

import os
import shutil
from datetime import date
from typing import Callable, List, Optional

from config_ews import DOMRF_OPEN_DIR, DOMRFIA_OPEN_DIR, EIS_DIR, gpb_notice_recipients

dir_list = [DOMRF_OPEN_DIR, DOMRFIA_OPEN_DIR]


def _dir_has_files(directory: str) -> bool:
    """True, если каталог (directory) существует и в нём есть хотя бы один файл (file)."""
    if not directory or not os.path.isdir(directory):
        return False
    return any(
        os.path.isfile(os.path.join(directory, name))
        for name in os.listdir(directory)
    )


def _collect_empty_dirs(directories_list: List[str]) -> List[str]:
    """Возвращает список пустых или отсутствующих каталогов (directories)."""
    empty = []
    for directory in directories_list:
        if not _dir_has_files(directory):
            empty.append(directory or "(путь не задан)")
    return empty


def _html_list(items: List[str]) -> str:
    rows = "".join(f"<li>{item}</li>" for item in items)
    return f"<ul>{rows}</ul>"


def _deliver(
    subject: str,
    html_body: str,
    recipients: List[str],
    send_mail: Optional[Callable] = None,
) -> None:
    """Одно и то же письмо каждому адресу. Пустой список — только текст в консоль."""
    if not recipients:
        print("[!] Получатели не заданы — письмо не отправлено")
        print(html_body)
        return
    mail = send_mail
    if mail is None:
        from validate_gpb_files import send_email

        mail = send_email
    for address in recipients:
        mail(subject, html_body, address)


def copy_I_msg_files(
    directories_list: list = None,
    today: Optional[date] = None,
    is_non_working: Optional[Callable[[date], bool]] = None,
    recipients: Optional[List[str]] = None,
    send_mail: Optional[Callable] = None,
    destination: Optional[str] = None,
) -> None:
    """Скопировать I_*.msg из открытых папок. В нерабочий день выходит без письма."""
    if today is None:
        from vtb_download import moscow_today

        today = moscow_today()
    if is_non_working is None:
        from get_month_name_dir import _is_non_working_day

        is_non_working = _is_non_working_day
    if is_non_working(today):
        print(f"copy_I_msg_files: {today.isoformat()} нерабочий день — пропуск")
        return

    directories = directories_list if directories_list is not None else dir_list
    addresses = recipients if recipients is not None else gpb_notice_recipients(include_dev=True)
    target = EIS_DIR if destination is None else destination

    empty_dirs = _collect_empty_dirs(directories)
    copy_errors: List[str] = []
    copied = 0
    for directoria in directories:
        if not directoria or not os.path.isdir(directoria):
            continue
        for filename in os.listdir(directoria):
            if not filename.lower().endswith(".msg") or filename[:2] != "I_":
                continue
            try:
                shutil.copy(os.path.join(directoria, filename), target)
                copied += 1
                print(f"Файл {filename} успешно скопирован")
            except Exception as exc:
                message = f"{filename}: {exc}"
                copy_errors.append(message)
                print(f"Ошибка при копировании файла {message}")

    if empty_dirs or copy_errors:
        parts = ["<p>Копирование I_*.msg завершилось с ошибкой.</p>"]
        if empty_dirs:
            print(f"[!] Пустые или отсутствующие папки: {empty_dirs}")
            parts.append("<p>Пустые или отсутствующие папки:</p>")
            parts.append(_html_list(empty_dirs))
        if copy_errors:
            parts.append("<p>Не скопированы:</p>")
            parts.append(_html_list(copy_errors))
        _deliver(
            "ГПБ: возможно ошибка авторасшифровки",
            "<html><body>" + "".join(parts) + "</body></html>",
            addresses,
            send_mail,
        )
        return

    _deliver(
        "ГПБ: авторасшифровка выполнена",
        (
            "<html><body><p>Обе открытые папки непустые. "
            f"Скопировано I_*.msg: {copied}.</p></body></html>"
        ),
        addresses,
        send_mail,
    )


if __name__ == "__main__":
    copy_I_msg_files(dir_list)
