"""Письмо о выгрузке ЭДО Регион: успех или падение всей задачи."""

from __future__ import annotations

import logging
from html import escape
from typing import Callable, Optional

from config_ews import gpb_notice_recipients

logger = logging.getLogger(__name__)

SendMail = Callable[[str, str, str], object]


def notify_region_download(
    ok: bool,
    detail: str = "",
    recipients: Optional[list[str]] = None,
    send_mail: Optional[SendMail] = None,
) -> None:
    """Каждому адресату своё письмо. Пустой список адресов — только строка в лог."""
    if recipients is None:
        addresses = gpb_notice_recipients()
    else:
        addresses = [item.strip() for item in recipients if item and item.strip()]
    if ok:
        subject = "Регион: выгрузка ЭДО выполнена"
        body = (
            "<html><body><p>Выгрузка ЭДО Регион завершилась успешно.</p></body></html>"
        )
    else:
        subject = "Регион: ошибка выгрузки ЭДО"
        text = escape(detail or "задача завершилась с ошибкой")
        body = (
            "<html><body><p>Выгрузка ЭДО Регион завершилась с ошибкой.</p>"
            f"<p>{text}</p></body></html>"
        )
    if not addresses:
        logger.warning("Регион: получатели не заданы — письмо не отправлено. %s", subject)
        return
    mail = send_mail
    if mail is None:
        from validate_gpb_files import send_email

        mail = send_email
    for address in addresses:
        mail(subject, body, address)
