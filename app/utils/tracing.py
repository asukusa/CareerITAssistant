import app.utils.compat  # noqa
from langfuse.callback import CallbackHandler
from config.settings import get_settings

def get_langfuse_callback(
    thread_id: str | None = None, 
    user_id: str | None = None,
    tags: list[str] | None = None,
    version: str | None = None,
    metadata: dict | None = None
):
    """
    Создает Langfuse callback handler.
    В SDK v3 ключи берутся из ENV.
    """
    # Временное решение: инициализация без параметров для совместимости с v3.
    # TODO: Добавить session_id через контекст или trace.
    handler = CallbackHandler()
    
    return handler
