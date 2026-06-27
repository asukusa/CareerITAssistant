import json
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

import psycopg
from langfuse.decorators import observe
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from config.settings import get_settings
from utils.embeddings import get_embedding, combine_texts



class NormalizedVacancy(BaseModel):
    external_id: str
    title: str
    specialization: str | None = None
    city: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    url: str | None = None
    description_text: str | None = None
    raw_data: dict[str, Any] = Field(default_factory=dict)
    published_at: datetime | None = None


class BaseVacancyParser(ABC):
    source_name: str
    source_display_name: str

    def __init__(self) -> None:
        settings = get_settings()
        self._dsn = settings.database_dsn

    @abstractmethod
    async def fetch_vacancies(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    def normalize(self, raw: dict[str, Any]) -> NormalizedVacancy:
        ...

    @observe(name="parser_run")
    async def run(self) -> int:
        print(f" [{self.source_display_name}] Запуск парсинга...")

        raw_vacancies = await self.fetch_vacancies()
        print(f"    Получено {len(raw_vacancies)} сырых вакансий")

        normalized: list[NormalizedVacancy] = []
        for raw in raw_vacancies:
            try:
                vacancy = self.normalize(raw)
                normalized.append(vacancy)
            except Exception as e:
                title = raw.get("title", "???")
                print(f"   [i] Ошибка нормализации '{title}': {e}")

        print(f"   [+] Нормализовано {len(normalized)} вакансий")

        saved = await self._save_batch(normalized)
        print(f"[+] [{self.source_display_name}] Сохранено {saved} вакансий")
        return saved

    async def _save_batch(self, vacancies: list[NormalizedVacancy]) -> int:
        if not vacancies:
            return 0

        conn = await psycopg.AsyncConnection[dict[str, Any]].connect(
            self._dsn, row_factory=dict_row,
        )
        saved = 0

        async with conn:
            source_id = await self._ensure_source(conn)

            for vac in vacancies:
                try:
                    embedding = None
                    if vac.description_text:
                        try:
                            embedding = await get_embedding(vac.description_text)
                        except Exception as emb_err:
                            print(f"   [i] Эмбеддинг недоступен для '{vac.title}': {emb_err}")

                    await self._upsert_vacancy(conn, source_id, vac, embedding)
                    saved += 1
                except Exception as e:
                    print(f"   [-] Ошибка сохранения '{vac.title}': {e}")

            await conn.commit()

        return saved


    async def _ensure_source(self, conn: psycopg.AsyncConnection[Any]) -> int:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO sources (name, display_name, base_url)
                VALUES (%s, %s, %s)
                ON CONFLICT (name) DO UPDATE SET
                    display_name = EXCLUDED.display_name
                RETURNING id;
                """,
                (self.source_name, self.source_display_name, self._get_base_url()),
            )
            row = await cur.fetchone()
            return row["id"]  # type: ignore[index]

    @abstractmethod
    def _get_base_url(self) -> str:
        ...

    @staticmethod
    async def _upsert_vacancy(
        conn: psycopg.AsyncConnection[Any],
        source_id: int,
        vac: NormalizedVacancy,
        embedding: list[float] | None,
    ) -> None:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO vacancies (
                    source_id, external_id, title, specialization, city,
                    salary_min, salary_max, url, description_text,
                    raw_data, embedding, published_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, CURRENT_TIMESTAMP
                )
                ON CONFLICT (source_id, external_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    specialization = EXCLUDED.specialization,
                    city = EXCLUDED.city,
                    salary_min = EXCLUDED.salary_min,
                    salary_max = EXCLUDED.salary_max,
                    url = EXCLUDED.url,
                    description_text = EXCLUDED.description_text,
                    raw_data = EXCLUDED.raw_data,
                    embedding = EXCLUDED.embedding,
                    published_at = EXCLUDED.published_at,
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (
                    source_id,
                    vac.external_id,
                    vac.title,
                    vac.specialization,
                    vac.city,
                    vac.salary_min,
                    vac.salary_max,
                    vac.url,
                    vac.description_text,
                    json.dumps(vac.raw_data, ensure_ascii=False),
                    str(embedding) if embedding else None,
                    vac.published_at,
                ),
            )
