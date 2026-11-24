import os
from dotenv import load_dotenv

load_dotenv()

# Получатель уведомлений разработчика (developer validation recipient) — укажите email вручную
DEV_VALIDATION_RECIPIENT = ""

MAIL_SERVER_NAME = os.getenv("MAIL_SERVER_NAME")

MAIL_1_ADDRESS = os.getenv("MAIL_1_ADDRESS")
MAIL_1_USERNAME = os.getenv("MAIL_1_USERNAME")
MAIL_1_PASSWORD = os.getenv("MAIL_1_PASSWORD")

MAIL_2_ADDRESS = os.getenv("MAIL_2_ADDRESS")
MAIL_2_USERNAME = os.getenv("MAIL_2_USERNAME")
MAIL_2_PASSWORD = os.getenv("MAIL_2_PASSWORD")

# Получатели отчётов валидации (validation report recipients)
GPB_VALIDATION_RECIPIENT = os.getenv("GPB_VALIDATION_RECIPIENT")
GPB_VALIDATION_RECIPIENT_2 = os.getenv("GPB_VALIDATION_RECIPIENT_2")
RSD_VALIDATION_RECIPIENT = os.getenv("RSD_VALIDATION_RECIPIENT")


def gpb_notice_recipients(include_dev: bool = False) -> list:
    """Адреса писем о скачивании. Пустые пропускаются, порядок сохраняется."""
    raw = [GPB_VALIDATION_RECIPIENT, GPB_VALIDATION_RECIPIENT_2]
    if include_dev:
        raw.append(DEV_VALIDATION_RECIPIENT)
    found = []
    for item in raw:
        address = (item or "").strip()
        if address and address not in found:
            found.append(address)
    return found

USE_AUTODISCOVER = os.getenv("USE_AUTODISCOVER", "False").lower()

# Директории (directories) для обработки файлов
REPORS_DEPO_DIRECTORY = os.getenv("REPORS_DEPO_DIRECTORY")
GPB_BASE_DIR = os.getenv("REPORS_DEPO_DIRECTORY")
DECODE = os.getenv("DECODE")
DOMRF_OPEN_DIR = os.getenv("DOMRF_OPEN_DIR")
DOMRFIA_OPEN_DIR = os.getenv("DOMRFIA_OPEN_DIR")
DOMRF_SECRET_DIR = os.getenv("DOMRF_SECRET_DIR")
DOMRFIA_SECRET_DIR = os.getenv("DOMRFIA_SECRET_DIR")
EIS_DIR = os.getenv("EIS_DIR")
REPORTS_DIR = os.getenv("REPORTS_DIR")
