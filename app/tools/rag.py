import os
from datetime import datetime
from typing import Optional, cast

from pydantic import BaseModel, Field

import fitz
from langchain.tools import tool
from langfuse import observe

from langchain_core.runnables import RunnableConfig

from app.agent.llm import create_llm
from app.agent.state import CandidateProfile
from db.repository import VacancyRepository, VacancyResult, UserProfileRepository, SearchHistoryRepository
from utils.embeddings import get_embedding_sync


_DEBUG_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "debug_search_results.txt",
)

@tool
def search_vacancies(
    query: Optional[str] = None,
    pdf_path: Optional[str] = None,
    *,
    config: RunnableConfig,
) -> str:
    """Поиск подходящих вакансий в базе данных.

    Можно передать описание текстом (query), путь к PDF-резюме (pdf_path)
    или и то и другое. Если ничего не передано, используется сохранённый
    профиль пользователя из базы данных.

    Использует гибридный поиск: top-3 по векторному поиску + top-3 по BM25.
    """
    llm = create_llm()
    search_queries: list[str] = []
    resume_summary = ""

    # загрузка сохранённого профиля из БД
    thread_id = config.get("configurable", {}).get("thread_id")
    stored_profile = None
    if thread_id:
        try:
            stored_profile = UserProfileRepository().get_current(thread_id)
        except Exception:
            pass

    # обработка pdf
    if pdf_path:
        try:
            resume_text = _extract_pdf_text(pdf_path)
            if resume_text:
                profile = _extract_profile(llm, resume_text)
                resume_summary = (
                    f"Поиск на основе резюме: {profile.summary} "
                    f"(Стек: {', '.join(profile.main_tech_stack)})"
                )
                search_queries.extend(_generate_search_queries(llm, profile))

                if not search_queries:
                    search_queries.append(resume_text[:200])
        except Exception as e:
            return f"Ошибка при обработке резюме {pdf_path}: {e}"

    # текстовый запрос
    if query:
        if stored_profile:
            generic_words = {"найди", "подбери", "покажи", "вакансии", "вакансию", "работу", "поиск", "подходящие", "мне", "пожалуйста", "что-нибудь", "подходящую"}
            query_words = [w.strip("?,.!-").lower() for w in query.split()]
            is_generic = all(w in generic_words for w in query_words) or (
                len(query_words) <= 3 
                and any(w in generic_words for w in query_words)
                and not any(w in {"python", "go", "java", "c++", "rust", "js", "javascript", "react", "vue", "ml", "devops", "qa", "frontend", "backend"} for w in query_words)
            )
            if not is_generic:
                search_queries.append(query)
        else:
            search_queries.append(query)

    # использование сохранённого профиля
    if stored_profile:
        if stored_profile.candidate_summary:
            if not resume_summary:
                resume_summary = f"Поиск на основе сохранённого профиля: {stored_profile.candidate_summary}"
            if stored_profile.candidate_summary not in search_queries:
                search_queries.append(stored_profile.candidate_summary)
        if stored_profile.main_tech_stack:
            stack_str = ", ".join(stored_profile.main_tech_stack)
            if stack_str not in search_queries:
                search_queries.append(stack_str)

    if not search_queries:
        return (
            "Пожалуйста, предоставьте описание желаемой работы, "
            "путь к PDF-резюме, или сначала сохраните свой профиль."
        )

    # hyde
    hyde_doc = _generate_hyde_vacancy(llm, search_queries)

    # гибридный поиск
    repo = VacancyRepository()
    vector_results: list[VacancyResult] = []
    bm25_results: list[VacancyResult] = []

    # векторный поиск
    if hyde_doc:
        try:
            embedding = get_embedding_sync(hyde_doc)
            vector_results.extend(repo.search_by_embedding(embedding, limit=6))
        except Exception as e:
            print(f"Vector DB Error (HyDE): {e}")

    # bm25 поиск
    for q in search_queries[:3]:
        try:
            bm25_results.extend(repo.search_by_bm25(q, limit=3))
        except Exception as e:
            print(f"BM25 Error for query '{q}': {e}")

    # rrf
    rrf_results = _rrf_merge(vector_results, bm25_results)

    if not rrf_results:
        return "К сожалению, подходящих вакансий не найдено."

    # llm re-ranking
    candidate_desc = resume_summary or " | ".join(search_queries[:2])
    reranked = _rerank_with_llm(llm, rrf_results[:15], candidate_desc)

    # сохраняем результаты
    _save_debug_results(
        reranked,
        search_queries,
        resume_summary,
        hyde_doc=hyde_doc,
        pre_rerank_results=rrf_results,
    )

    # сохраняем результаты в историю поисков (БД)
    if thread_id:
        try:
            SearchHistoryRepository().save_search_result(
                thread_id=thread_id,
                queries=search_queries,
                resume_summary=resume_summary,
                results=reranked[:10],
            )
        except Exception as e:
            print(f"Ошибка при сохранении истории поиска в БД: {e}")

    # краткий ответ
    top3_titles = [f"[{r.source}] {r.title}" for r in reranked[:3]]
    return (
        f"Найдено {len(rrf_results)} вакансий, после re-ranking: {len(reranked)}. "
        f"Топ-3: {'; '.join(top3_titles)}. "
        f"Подробный лог сохранен в debug_search_results.txt."
    )


def _extract_pdf_text(pdf_path: str) -> str:
    text = ""
    with fitz.open(pdf_path) as doc:
        for page in doc:
            text += page.get_text()
    return text.strip()


def _extract_profile(llm, text: str) -> CandidateProfile:
    structured = llm.with_structured_output(CandidateProfile)
    return cast(
        CandidateProfile,
        structured.invoke(
            f"Изучи текст резюме и выдели ключевую информацию на русском языке:\n{text}"
        ),
    )


def _generate_search_queries(llm, profile: CandidateProfile) -> list[str]:
    prompt = (
        f"На основе данных кандидата:\n"
        f"- Стек: {profile.main_tech_stack}\n"
        f"- Опыт: {profile.experience_years} лет\n"
        f"- О себе: {profile.summary}\n\n"
        f"Сформулируй 2 коротких поисковых запроса для поиска вакансий.\n"
        f"Запросы должны точно отражать ОСНОВНУЮ специализацию кандидата.\n"
        f"НЕ включай общие термины (Python, Docker), фокусируйся на роли и домене.\n"
        f"Выдай только запросы, по одному на строку."
    )
    resp = llm.invoke(prompt, temperature=0)
    return [q.strip() for q in resp.content.split("\n") if q.strip()]


@observe(name="generate_hyde_vacancy")
def _generate_hyde_vacancy(llm, search_queries: list[str]) -> str | None:
    combined_context = "\n".join(search_queries[:3])
    prompt = (
        "Ты — HR-специалист в крупной IT-компании.\n"
        "На основе описания кандидата ниже напиши ОДНО гипотетическое описание "
        "вакансии, которая идеально подойдёт этому кандидату.\n\n"
        "Формат описания:\n"
        "1. Обязанности (5-7 пунктов)\n"
        "2. Требования к кандидату (5-7 пунктов)\n\n"
        "Пиши на русском языке, конкретно и с техническими деталями.\n"
        "НЕ добавляй название вакансии, компанию или зарплату.\n"
        "Выдай ТОЛЬКО текст описания.\n\n"
        f"Описание кандидата:\n{combined_context}"
    )
    try:
        resp = llm.invoke(prompt, temperature=0)
        hyde_text = resp.content.strip()
        return hyde_text if hyde_text else None
    except Exception as e:
        print(f"HyDE generation error: {e}")
        return None


class _VacancyScore(BaseModel):
    index: int = Field(description="Индекс вакансии (начиная с 0)")
    score: int = Field(ge=0, le=10, description="Релевантность 0-10")
    reason: str = Field(description="Краткая причина оценки (1 предложение)")


class _RerankResponse(BaseModel):
    scores: list[_VacancyScore] = Field(description="Оценки для каждой вакансии")


RERANK_THRESHOLD = 5


@observe(name="rerank_with_llm")
def _rerank_with_llm(
    llm,
    results: list[VacancyResult],
    candidate_description: str,
) -> list[VacancyResult]:
    if not results:
        return results

    vacancy_list = "\n".join(
        f"[{i}] {r.title} | Специализация: {r.specialization} | {r.source}"
        for i, r in enumerate(results)
    )

    prompt = (
        "Ты — эксперт по подбору IT-кадров.\n\n"
        f"Профиль кандидата:\n{candidate_description}\n\n"
        f"Вакансии:\n{vacancy_list}\n\n"
        "Оцени релевантность КАЖДОЙ вакансии для этого кандидата от 0 до 10:\n"
        "- 8-10: идеальное совпадение по роли и стеку\n"
        "- 5-7: частичное совпадение, может подойти\n"
        "- 0-4: не подходит (другая роль, другой стек)\n\n"
        "ВАЖНО: оценивай по ОСНОВНОЙ специализации кандидата, "
        "а не по наличию отдельных совпадающих технологий."
    )

    try:
        structured = llm.with_structured_output(_RerankResponse)
        response = cast(_RerankResponse, structured.invoke(prompt, temperature=0))

        score_map: dict[int, _VacancyScore] = {
            s.index: s for s in response.scores
            if 0 <= s.index < len(results)
        }

        reranked: list[VacancyResult] = []
        for i, r in enumerate(results):
            vs = score_map.get(i)
            if vs and vs.score >= RERANK_THRESHOLD:
                reranked.append(r)

        reranked.sort(
            key=lambda r: (
                score_map.get(results.index(r), _VacancyScore(index=0, score=0, reason="")).score,
                r.rrf_score,
            ),
            reverse=True,
        )

        return reranked if reranked else results[:5]

    except Exception as e:
        print(f"Re-ranking error: {e}")
        return results

VECTOR_THRESHOLD = 0.55
BM25_THRESHOLD = 5.0
RRF_K = 60


def _rrf_merge(
    vector_results: list[VacancyResult],
    bm25_results: list[VacancyResult],
) -> list[VacancyResult]:
    filtered_vector = [
        r for r in vector_results if r.similarity >= VECTOR_THRESHOLD
    ]
    filtered_bm25 = [
        r for r in bm25_results if r.similarity >= BM25_THRESHOLD
    ]

    _Key = tuple[str, str, str | None]

    rrf_scores: dict[_Key, float] = {}
    best_result: dict[_Key, VacancyResult] = {}
    search_types: dict[_Key, set[str]] = {}

    for rank, r in enumerate(
        sorted(filtered_vector, key=lambda x: x.similarity, reverse=True), 1
    ):
        key: _Key = (r.source, r.title, r.city)
        rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
        if key not in best_result:
            best_result[key] = r
        search_types.setdefault(key, set()).add("vector")

    for rank, r in enumerate(
        sorted(filtered_bm25, key=lambda x: x.similarity, reverse=True), 1
    ):
        key = (r.source, r.title, r.city)
        rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
        if key not in best_result:
            best_result[key] = r
        search_types.setdefault(key, set()).add("bm25")

    merged: list[VacancyResult] = []
    for key in sorted(rrf_scores, key=lambda k: rrf_scores[k], reverse=True):
        r = best_result[key]
        types = search_types[key]
        fused_type = "vector+bm25" if len(types) > 1 else next(iter(types))

        merged.append(
            VacancyResult(
                source=r.source,
                title=r.title,
                specialization=r.specialization,
                city=r.city,
                salary_min=r.salary_min,
                salary_max=r.salary_max,
                similarity=r.similarity,
                search_type=fused_type,
                rrf_score=rrf_scores[key],
            )
        )

    return merged


def _save_debug_results(
    results: list[VacancyResult],
    queries: list[str],
    resume_summary: str,
    *,
    hyde_doc: str | None = None,
    pre_rerank_results: list[VacancyResult] | None = None,
) -> None:
    try:
        with open(_DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*70}\n")
            f.write(f"  Дата: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"  Запросы: {queries}\n")
            if resume_summary:
                f.write(f"  {resume_summary}\n")
            if hyde_doc:
                f.write(f"\n  --- HyDE Document ---\n")
                for line in hyde_doc.split("\n"):
                    f.write(f"  {line}\n")
                f.write(f"  --- /HyDE ---\n")
            f.write(f"{'='*70}\n\n")

            if pre_rerank_results:
                f.write(f"  До re-ranking: {len(pre_rerank_results)} вакансий\n")
                f.write(f"  После re-ranking: {len(results)} вакансий\n")
                removed = set(r.title for r in pre_rerank_results) - set(r.title for r in results)
                if removed:
                    f.write(f"  Отсеяны: {', '.join(removed)}\n")
                f.write(f"\n")

            for i, r in enumerate(results, 1):
                f.write(
                    f"  #{i}  [{r.search_type.upper()}]  "
                    f"RRF: {r.rrf_score:.6f}  "
                    f"Original: {r.similarity:.4f}\n"
                )
                f.write(f"  [{r.source}] {r.title}\n")
                f.write(f"  Специализация: {r.specialization}\n")
                f.write(f"  Город: {r.city}")
                if r.salary_min or r.salary_max:
                    f.write(f"  (ЗП: {r.salary_min or '...'} - {r.salary_max or '...'}")
                f.write(f"\n  {'─'*50}\n")

            f.write(f"\n  Всего результатов: {len(results)}\n\n")
    except Exception as e:
        print(f"Warning: could not write debug file: {e}")

    try:
        import json
        json_path = os.path.join(os.path.dirname(_DEBUG_FILE), "latest_search.json")
        dump_data = [
            {
                "title": r.title,
                "specialization": r.specialization,
                "city": r.city,
                "salary_min": r.salary_min,
                "salary_max": r.salary_max,
                "source": r.source,
                "search_type": r.search_type
            } for r in results[:10]
        ]
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(dump_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(e)


def _format_results(results: list[VacancyResult], resume_summary: str) -> str:
    parts: list[str] = []
    if resume_summary:
        parts.append(f"**{resume_summary}**\n")

    parts.append("Найденные вакансии:\n")
    for r in results:
        salary = ""
        if r.salary_min or r.salary_max:
            salary = f" (ЗП: {r.salary_min or '...'} - {r.salary_max or '...'})"

        search_badge = f"[{r.search_type.upper()}]"
        parts.append(
            f"- {search_badge} [{r.source}] **{r.title}**\n"
            f"  Специализация: {r.specialization}\n"
            f"  Город: {r.city}{salary}\n"
            f"  RRF: {r.rrf_score:.4f}\n"
        )
    return "\n".join(parts)