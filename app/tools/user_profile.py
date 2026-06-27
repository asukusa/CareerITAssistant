import json
from typing import Any, Optional, List

from langchain.tools import tool
from langchain_core.runnables import RunnableConfig
from langfuse import observe

from db.repository import UserProfileRepository


def _get_thread_id(config: RunnableConfig) -> str:
    return config["configurable"]["thread_id"]



@tool
@observe(name="save_user_profile_tool")
def save_user_profile(
    change_type: str,
    resume_text: Optional[str] = None,
    user_description: Optional[str] = None,
    candidate_summary: Optional[str] = None,
    main_tech_stack: Optional[List[str]] = None,
    experience_years: Optional[int] = None,
    *,
    config: RunnableConfig,
) -> str:
    """Сохраняет или обновляет профиль пользователя в базе данных.

    Каждый вызов создаёт новую запись в истории изменений.
    Предыдущие данные не удаляются.

    Args:
        change_type: Тип изменения — 'resume', 'description' или 'full_update'.
        resume_text: Извлечённый текст из PDF-резюме.
        user_description: Дополнительное описание от пользователя.
        candidate_summary: Краткий профессиональный портрет (сводка от LLM).
        main_tech_stack: Список ключевых технологий.
        experience_years: Общий стаж работы в годах.
        config: RunnableConfig (инжектится автоматически, содержит thread_id).
    """
    thread_id = _get_thread_id(config)

    if not any([resume_text, user_description, candidate_summary, main_tech_stack, experience_years]):
        return "Ничего не передано для сохранения. Укажите хотя бы одно поле."

    repo = UserProfileRepository()
    version_id = repo.save(
        thread_id=thread_id,
        change_type=change_type,
        resume_text=resume_text,
        user_description=user_description,
        candidate_summary=candidate_summary,
        main_tech_stack=main_tech_stack,
        experience_years=experience_years,
    )
    return (
        f"[+] Профиль сохранён (версия #{version_id}, тип: {change_type}). "
        f"Thread: {thread_id}"
    )



@tool
@observe(name="get_user_profile_tool")
def get_user_profile(*, config: RunnableConfig) -> str:
    """Получает текущий профиль пользователя из базы данных.

    Возвращает JSON с полями профиля или сообщение, что профиль не найден.

    Args:
        config: RunnableConfig (инжектится автоматически, содержит thread_id).
    """
    thread_id = _get_thread_id(config)
    repo = UserProfileRepository()
    profile = repo.get_current(thread_id)

    if profile is None:
        return f"Профиль для thread {thread_id} не найден. Пользователь ещё не загружал резюме и не добавлял описание."

    return json.dumps(
        {
            "thread_id": profile.thread_id,
            "resume_text": profile.resume_text[:500] if profile.resume_text else None,
            "user_description": profile.user_description,
            "candidate_summary": profile.candidate_summary,
            "main_tech_stack": profile.main_tech_stack,
            "experience_years": profile.experience_years,
        },
        ensure_ascii=False,
        indent=2,
    )



@tool
@observe(name="get_user_profile_history_tool")
def get_user_profile_history(*, config: RunnableConfig) -> str:
    """Получает полную историю изменений профиля пользователя.

    Возвращает хронологический список всех версий профиля.

    Args:
        config: RunnableConfig (инжектится автоматически, содержит thread_id).
    """
    thread_id = _get_thread_id(config)
    repo = UserProfileRepository()
    history = repo.get_history(thread_id)

    if not history:
        return f"История изменений для thread {thread_id} пуста."

    entries: list[dict[str, Any]] = []
    for v in history:
        entries.append({
            "version_id": v.id,
            "change_type": v.change_type,
            "resume_text": v.resume_text[:200] if v.resume_text else None,
            "user_description": v.user_description,
            "candidate_summary": v.candidate_summary,
            "main_tech_stack": v.main_tech_stack,
            "experience_years": v.experience_years,
            "created_at": str(v.created_at),
        })

    return json.dumps(entries, ensure_ascii=False, indent=2)
