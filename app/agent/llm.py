from functools import lru_cache

from langchain_core.language_models import BaseChatModel

from config.settings import get_settings


@lru_cache()
def create_llm() -> BaseChatModel:
    settings = get_settings()

    provider = settings.LLM_PROVIDER.strip().strip("'\"").lower()
    match provider:
        case "google":
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=settings.GOOGLE_LLM_MODEL,
                google_api_key=settings.GOOGLE_API_KEY.get_secret_value(),
                temperature=0,
            )
        case "ollama":
            from langchain_ollama import ChatOllama
            return ChatOllama(
                model=settings.OLLAMA_LLM_MODEL,
                base_url=settings.OLLAMA_BASE_URL,
                temperature=0,
            )
        case "groq":
            from langchain_groq import ChatGroq
            return ChatGroq(
                model=settings.GROQ_LLM_MODEL,
                api_key=settings.GROQ_API_KEY,
                temperature=0,
            )
        case _:
            raise ValueError(f"Unsupported LLM provider: {provider}")
