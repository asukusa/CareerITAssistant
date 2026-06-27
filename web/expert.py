from typing import Any, cast

from langfuse import observe
from pydantic import BaseModel, Field


class VacancyExpertAnalysis(BaseModel):
    ai_explanation: str = Field(
        description="Почему эта вакансия подходит кандидату"
    )
    expert_advice: str = Field(
        description="Что улучшить в резюме для повышения шансов на эту вакансию"
    )


class ExpertBatchResponse(BaseModel):
    analyses: list[VacancyExpertAnalysis] = Field(
        description="Список анализов, по одному на каждую вакансию (в том же порядке)"
    )


@observe(name="generate_expert_analysis")
def generate_expert_analysis(
    llm: Any,
    candidate_description: str,
    vacancies: list[dict[str, Any]],
) -> list[VacancyExpertAnalysis]:
    if not vacancies:
        return []

    vacancy_lines: list[str] = []
    for i, v in enumerate(vacancies, 1):
        salary_part = ""
        if v.get("salary_min") or v.get("salary_max"):
            salary_part = f" | ЗП: {v.get('salary_min', '...')} – {v.get('salary_max', '...')}"
        vacancy_lines.append(
            f"{i}. {v.get('title', 'Без названия')}"
            f" | {v.get('specialization', 'N/A')}"
            f" | {v.get('city', 'N/A')}"
            f"{salary_part}"
        )

    vacancies_text = "\n".join(vacancy_lines)

    prompt = (
        "Ты — карьерный консультант в IT.\n\n"
        f"Профиль кандидата:\n{candidate_description}\n\n"
        f"Список вакансий:\n{vacancies_text}\n\n"
        "Для КАЖДОЙ вакансии (в том же порядке) дай:\n"
        "1. ai_explanation — краткое объяснение (2-3 предложения), "
        "почему эта вакансия подходит: совпадающие навыки, релевантный опыт.\n"
        "2. expert_advice — конкретный совет (2-3 предложения), "
        "как подкорректировать резюме, чтобы с большей вероятностью пройти ATS системы и понравиться HR-специалистам. Что добавить или изменить.\n\n"
        "Отвечай на русском языке. Всегда обращайся к пользователю словом 'Кандидат', не используй его реальное имя. Будь конкретным — называй технологии и навыки."
    )

    try:
        structured_llm = llm.with_structured_output(ExpertBatchResponse)
        response = cast(ExpertBatchResponse, structured_llm.invoke(prompt))
        return response.analyses
    except Exception as e:
        print(f"[-] Ошибка генерации экспертного анализа: {e}")
        return [
            VacancyExpertAnalysis(
                ai_explanation="Анализ временно недоступен.",
                expert_advice="Попробуйте обновить страницу позже.",
            )
            for _ in vacancies
        ]
