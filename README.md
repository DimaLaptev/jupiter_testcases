# РМСП процессор v2

Новый проект без ChromeDriver: обработка Excel с ИНН через HTTP JSON витрины [rmsp.nalog.ru](https://rmsp.nalog.ru).

## Архитектура (architecture)

Выбран **вариант A**: HTTP-клиент (HTTP client) к `POST https://rmsp.nalog.ru/search-proc.json`.

- Одиночный поиск: `mode=quick`, поле `query`.
- Пакетный поиск (batch): `mode=inn-list`, поле `innList` (до 10 ИНН в пакете — размер страницы витрины по умолчанию).
- Если пакетный запрос падает, клиент переходит на поштучный `mode=quick`.

Поля ответа JSON:

- `category` — код категории (0–3)
- `dtregistry` — дата включения
- `dtregistryout` — дата исключения (если есть)
- `name_ex` — наименование

### Почему не другие варианты

- **Playwright**: нужен браузер в образе Docker, медленнее, сложнее сопровождать.
- **Открытые данные ФНС (XML)**: официальный канал для полной выгрузки, но неудобен для точечной проверки актуального среза по списку ИНН.
- **Гибрид Playwright**: запасной путь имеет смысл только если JSON станет недоступен.

## Запуск

Из корня репозитория `parse_rmsp`:

```bash
python -m rmsp_processor_v2 test.xlsx processed_v2.xlsx
```

Зависимости:

```bash
pip install -r rmsp_processor_v2/requirements.txt
```

## Столбцы Excel

Обязательные (строка заголовков определяется автоматически, 1-я или 4-я):

- `ИНН`
- `Дата заключения`

Заполняются:

- `СМСП Робот`
- `Категория Робот`
- `Дата включения Робот`
- `Дата исключения Робот`
- `Расхождения в датах Робот` — `да`, если дата договора раньше даты включения

## Docker

Сборка из директории проекта:

```bash
docker build -t rmsp-processor:v2 rmsp_processor_v2
```

Прогон с монтированием каталога данных:

```bash
docker run --rm -v /path/to/data:/data rmsp-processor:v2 /data/test.xlsx /data/processed.xlsx
```

В Git Bash на Windows отключите конвертацию путей (path conversion):

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "c:/Dev/parse_rmsp:/data" rmsp-processor:v2 /data/test.xlsx /data/processed.xlsx
```

Контейнеру нужен исходящий HTTPS к `https://rmsp.nalog.ru`.
