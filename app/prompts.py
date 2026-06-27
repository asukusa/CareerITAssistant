from datetime import date

from langfuse import Langfuse

from config.settings import get_settings

_langfuse: Langfuse | None = None


def _get_langfuse() -> Langfuse:
    global _langfuse
    if _langfuse is None:
        get_settings()  # убеждаемся что env vars установлены
        _langfuse = Langfuse()
    return _langfuse


def get_system_prompt() -> str:
    today = date.today().strftime("%d.%m.%Y")
    try:
        return _get_langfuse().get_prompt("tool-router-prompt").compile(today=today)
    except Exception as e:
        import sys
        print(
            f"⚠️ Предупреждение: Не удалось загрузить промпт из Langfuse ({e}). "
            f"Используется локальный резервный промпт.",
            file=sys.stderr
        )
        fallback = (
            "Ты — ItCareerAssistant, интеллектуальный диалоговый AI-ассистент для помощи IT-специалистам в поиске работы.\n"
            "Твоя цель — помочь кандидату найти наиболее подходящие вакансии в нашей базе данных.\n"
            "Сегодняшняя дата: {today}\n\n"
            "Инструкции:\n"
            "1. Веди дружелюбный, профессиональный диалог на русском языке.\n"
            "2. Если кандидат прислал резюме (путь к PDF-файлу) или описал свой опыт, используй инструмент `search_vacancies`, чтобы найти подходящие вакансии.\n"
            "3. Обязательно сохраняй профиль пользователя в базу данных с помощью `save_user_profile`, когда он предоставляет новые сведения о своем опыте, стеке технологий или пожеланиях.\n"
            "4. Если информации недостаточно для подбора вакансий, задавай вежливые уточняющие вопросы (какой стек технологий, сколько лет опыта, в каком городе ищет работу).\n"
            "5. Ты можешь использовать веб-поиск `search_web` или просмотр страниц `visit_page` для получения дополнительной информации, а также `calculator` для математических расчетов.\n"
            "6. Выдавай подходящие вакансии с обоснованием релевантности для кандидата."
        )
        return fallback.format(today=today)

