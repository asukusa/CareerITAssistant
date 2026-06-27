from dataclasses import dataclass
from typing import Any, LiteralString, cast

import numpy as np
import psycopg
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from psycopg.rows import dict_row

from config.settings import get_settings


@dataclass(frozen=True)
class VacancyResult:
    source: str
    title: str
    specialization: str | None
    city: str | None
    salary_min: int | None
    salary_max: int | None
    similarity: float
    search_type: str = "vector"
    rrf_score: float = 0.0


class VacancyRepository:
    _VECTOR_QUERY: LiteralString = """
        SELECT s.display_name AS source,
               v.title,
               v.specialization,
               v.city,
               v.salary_min,
               v.salary_max,
               (1 - (v.embedding <=> %(emb)s::vector)) AS similarity
        FROM vacancies v
        JOIN sources s ON v.source_id = s.id
        WHERE v.embedding IS NOT NULL AND v.is_active = TRUE
        ORDER BY v.embedding <=> %(emb)s::vector
        LIMIT %(lim)s;
    """

    _TEXT_QUERY: LiteralString = """
        SELECT v.id,
               s.display_name AS source,
               v.title,
               v.specialization,
               v.city,
               v.salary_min,
               v.salary_max,
               v.description_text
        FROM vacancies v
        JOIN sources s ON v.source_id = s.id
        WHERE v.description_text IS NOT NULL AND v.is_active = TRUE;
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or get_settings().database_dsn

    def search_by_embedding(
        self,
        embedding: list[float],
        limit: int = 5,
    ) -> list[VacancyResult]:
        emb_str = str(embedding)
        params: dict[str, Any] = {"emb": emb_str, "lim": limit}

        rows: list[dict[str, Any]] = []
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(self._VECTOR_QUERY, params)
                rows.extend(cast(list[dict[str, Any]], cur.fetchall()))

        return self._deduplicate(rows, search_type="vector")

    def search_by_bm25(
        self,
        query: str,
        limit: int = 3,
    ) -> list[VacancyResult]:
        docs = self._load_bm25_documents()
        if not docs:
            return []

        retriever = BM25Retriever.from_documents(
            docs,
            bm25_params={"k1": 1.5, "b": 0.75, "epsilon": 0.25},
        )
        retriever.k = limit

        scored = self._bm25_search_with_scores(retriever, query, limit)

        results: list[VacancyResult] = []
        for doc, score in scored:
            meta = doc.metadata
            results.append(
                VacancyResult(
                    source=meta["source"],
                    title=meta["title"],
                    specialization=meta.get("specialization"),
                    city=meta.get("city"),
                    salary_min=meta.get("salary_min"),
                    salary_max=meta.get("salary_max"),
                    similarity=score,
                    search_type="bm25",
                )
            )
        return results

    def _load_bm25_documents(self) -> list[Document]:
        docs: list[Document] = []

        with psycopg.connect(self._dsn) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(self._TEXT_QUERY)
                for row in cur.fetchall():
                    text = row.get("description_text")
                    if not text:
                        continue
                    docs.append(
                        Document(
                            page_content=text,
                            metadata={
                                "source": row["source"] or "",
                                "title": row["title"] or "",
                                "specialization": row.get("specialization"),
                                "city": row.get("city"),
                                "salary_min": row.get("salary_min"),
                                "salary_max": row.get("salary_max"),
                            },
                        )
                    )

        return docs

    @staticmethod
    def _bm25_search_with_scores(
        retriever: BM25Retriever,
        query: str,
        k: int,
    ) -> list[tuple[Document, float]]:
        processed_query = retriever.preprocess_func(query)
        scores = retriever.vectorizer.get_scores(processed_query)
        top_indices = np.argsort(scores)[::-1][:k]
        return [(retriever.docs[i], float(scores[i])) for i in top_indices]

    @staticmethod
    def _deduplicate(
        rows: list[dict[str, Any]],
        search_type: str = "vector",
    ) -> list[VacancyResult]:
        seen: set[tuple[str, str, str | None]] = set()
        results: list[VacancyResult] = []
        for r in sorted(rows, key=lambda x: x["similarity"], reverse=True):
            key = (r["source"], r["title"], r.get("city"))
            if key in seen:
                continue
            seen.add(key)
            results.append(
                VacancyResult(
                    source=r["source"],
                    title=r["title"],
                    specialization=r.get("specialization"),
                    city=r.get("city"),
                    salary_min=r.get("salary_min"),
                    salary_max=r.get("salary_max"),
                    similarity=r["similarity"],
                    search_type=search_type,
                )
            )
        return results



@dataclass(frozen=True)
class UserProfile:
    thread_id: str
    resume_text: str | None
    user_description: str | None
    candidate_summary: str | None
    main_tech_stack: list[str] | None
    experience_years: int | None


@dataclass(frozen=True)
class UserProfileVersion:
    id: int
    thread_id: str
    change_type: str
    resume_text: str | None
    user_description: str | None
    candidate_summary: str | None
    main_tech_stack: list[str] | None
    experience_years: int | None
    created_at: Any  # datetime


class UserProfileRepository:
    _UPSERT_CURRENT: LiteralString = """
        INSERT INTO user_profiles
            (thread_id, resume_text, user_description,
             candidate_summary, main_tech_stack, experience_years, updated_at)
        VALUES
            (%(tid)s, %(rt)s, %(ud)s, %(cs)s, %(mts)s, %(ey)s, NOW())
        ON CONFLICT (thread_id) DO UPDATE SET
            resume_text       = COALESCE(EXCLUDED.resume_text, user_profiles.resume_text),
            user_description  = COALESCE(EXCLUDED.user_description, user_profiles.user_description),
            candidate_summary = COALESCE(EXCLUDED.candidate_summary, user_profiles.candidate_summary),
            main_tech_stack   = COALESCE(EXCLUDED.main_tech_stack, user_profiles.main_tech_stack),
            experience_years  = COALESCE(EXCLUDED.experience_years, user_profiles.experience_years),
            updated_at        = NOW();
    """

    _INSERT_HISTORY: LiteralString = """
        INSERT INTO user_profile_history
            (thread_id, change_type, resume_text, user_description,
             candidate_summary, main_tech_stack, experience_years)
        VALUES
            (%(tid)s, %(ct)s, %(rt)s, %(ud)s, %(cs)s, %(mts)s, %(ey)s)
        RETURNING id;
    """

    _SELECT_CURRENT: LiteralString = """
        SELECT thread_id, resume_text, user_description,
               candidate_summary, main_tech_stack, experience_years
        FROM user_profiles
        WHERE thread_id = %(tid)s;
    """

    _SELECT_HISTORY: LiteralString = """
        SELECT id, thread_id, change_type, resume_text, user_description,
               candidate_summary, main_tech_stack, experience_years, created_at
        FROM user_profile_history
        WHERE thread_id = %(tid)s
        ORDER BY created_at ASC;
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or get_settings().database_dsn

    def save(
        self,
        thread_id: str,
        change_type: str,
        *,
        resume_text: str | None = None,
        user_description: str | None = None,
        candidate_summary: str | None = None,
        main_tech_stack: list[str] | None = None,
        experience_years: int | None = None,
    ) -> int:
        params: dict[str, Any] = {
            "tid": thread_id,
            "ct": change_type,
            "rt": resume_text,
            "ud": user_description,
            "cs": candidate_summary,
            "mts": main_tech_stack,
            "ey": experience_years,
        }
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(self._INSERT_HISTORY, params)
                version_id: int = cur.fetchone()["id"]  # type: ignore[index]
                cur.execute(self._UPSERT_CURRENT, params)
            conn.commit()
        return version_id

    def get_current(self, thread_id: str) -> UserProfile | None:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(self._SELECT_CURRENT, {"tid": thread_id})
                row = cur.fetchone()
        if not row:
            return None
        return UserProfile(**cast(dict[str, Any], row))

    def get_history(self, thread_id: str) -> list[UserProfileVersion]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(self._SELECT_HISTORY, {"tid": thread_id})
                rows = cur.fetchall()
        return [UserProfileVersion(**cast(dict[str, Any], r)) for r in rows]


class SearchHistoryRepository:
    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or get_settings().database_dsn

    def save_search_result(
        self,
        thread_id: str,
        queries: list[str],
        resume_summary: str | None,
        results: list[VacancyResult],
    ) -> None:
        if not thread_id:
            return

        import json

        # Конвертируем VacancyResult в dict
        results_data = [
            {
                "title": r.title,
                "specialization": r.specialization,
                "city": r.city,
                "salary_min": r.salary_min,
                "salary_max": r.salary_max,
                "source": r.source,
                "search_type": r.search_type,
                "similarity": float(r.similarity),
                "rrf_score": float(r.rrf_score),
            }
            for r in results
        ]

        check_sql = "SELECT 1 FROM web_users WHERE thread_id = %(tid)s"
        query_sql = """
            INSERT INTO search_history (thread_id, queries, resume_summary, results)
            VALUES (%(tid)s, %(queries)s, %(resume_summary)s, %(results)s)
        """

        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(check_sql, {"tid": thread_id})
                if not cur.fetchone():
                    print(f"Warning: thread_id '{thread_id}' not found in web_users. Skipping search history save.")
                    return

                cur.execute(
                    query_sql,
                    {
                        "tid": thread_id,
                        "queries": json.dumps(queries),
                        "resume_summary": resume_summary,
                        "results": json.dumps(results_data),
                    },
                )
            conn.commit()

    def get_latest_search_result(self, thread_id: str) -> list[dict[str, Any]]:
        if not thread_id:
            return []

        import json

        query_sql = """
            SELECT results FROM search_history
            WHERE thread_id = %(tid)s
            ORDER BY created_at DESC
            LIMIT 1
        """
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(query_sql, {"tid": thread_id})
                row = cur.fetchone()

        if row and row.get("results"):
            res = row["results"]
            if isinstance(res, str):
                return json.loads(res)
            return res
        return []

