# ItCareerAssistant

Агент на LangGraph, который помогает IT-специалистам искать работу. Описываешь себя текстом или загружаешь PDF-резюме — агент находит подходящие вакансии из базы (Сбер, Яндекс) и объясняет, почему они подходят.

Общаться с агентом можно через веб-интерфейс или API.

## Как это работает

Когда ты отправляешь запрос, агент:
1. Извлекает твой профиль (опыт, стек, пожелания)
2. Генерирует «идеальное описание вакансии» и ищет похожее в БД через векторный поиск
3. Дополнительно прогоняет через BM25 по ключевым словам
4. Объединяет оба результата и переранжирует через LLM
5. Возвращает топ вакансий с объяснением

## Стек

- **Python 3.12**, FastAPI, LangGraph
- **LLM**: Ollama, Google Gemini или Groq (переключается через `.env`)
- **БД**: PostgreSQL 17 + pgvector
- **Эмбеддинги**: Ollama (локально)
- **Трассировка**: Langfuse (все LLM-вызовы логируются)

## Запуск

### Через Docker (рекомендуется)

```bash
cp .env.example .env
# заполни API-ключи в .env
docker compose up -d
```

После запуска:
- Веб-интерфейс: http://localhost:8000
- Langfuse (трассировка): http://localhost:3000

### Локально

```bash
# Поднять только БД и Langfuse
docker compose up -d db langfuse_db langfuse

# Установить зависимости
uv sync

# Запустить сервер
uv run python -m uvicorn web.server:app --reload --port 8000

# Или CLI-режим (без веба)
uv run main.py
```

### Миграции БД

БД инициализируется автоматически при первом `docker compose up` — скрипт `db/init.sql` монтируется
в `docker-entrypoint-initdb.d` и запускается Postgres при создании тома.

> **Сброс базы данных** (если нужна чистая БД):
> ```powershell
> docker compose down -v; Remove-Item -Recurse -Force .\db\volumes\pg_data; docker compose up -d
> ```

### Сбор вакансий

Парсеры работают **локально**, подключаясь к БД напрямую (нужен запущенный контейнер `job_parser_db`).

```bash
# Сбербанк
uv run python -m utils.parser.sber.parse_sber_api

# Яндекс
uv run python -m utils.parser.yandex.parse_yandex_api
```

Для запуска **внутри контейнера**:

```bash
docker exec it_career_assistant python -m utils.parser.sber.parse_sber_api
docker exec it_career_assistant python -m utils.parser.yandex.parse_yandex_api
```

Вакансии сохраняются в таблицу `vacancies` (через справочник `sources`).
Для генерации эмбеддингов должен быть запущен Ollama (или настроен другой провайдер в `.env`).

### Langfuse

1. Открой http://localhost:3000
2. Зарегистрируйся, создай проект
3. Скопируй API-ключи в `.env`
4. Перезапусти: `docker compose restart app`


## Переменные окружения

Смотри `.env.example` — там всё описано. Обязательные:

| Переменная | Что это |
|---|---|
| `LLM_PROVIDER` | `ollama`, `google` или `groq` |
| `GOOGLE_API_KEY` / `GROQ_API_KEY` | Ключ выбранного провайдера (если не локально) |
| `POSTGRES_USER`, `POSTGRESQL_PASSWORD`, `POSTGRES_DB` | Данные БД |
| `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY` | Ключи Langfuse |
| `OLLAMA_EMBEDDER_MODEL` | Модель для эмбеддингов |
