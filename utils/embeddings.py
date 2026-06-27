from functools import lru_cache

from langchain_ollama import OllamaEmbeddings

from config.settings import get_settings


@lru_cache()
def _get_embedder() -> OllamaEmbeddings:
    settings = get_settings()
    return OllamaEmbeddings(
        model=settings.OLLAMA_EMBEDDER_MODEL,
        base_url=settings.OLLAMA_BASE_URL,
    )


def combine_texts(*fields: str | None) -> str:
    parts = [f.strip() for f in fields if f and f.strip()]
    return "\n\n".join(parts)


async def get_embedding(text: str) -> list[float]:
    return await _get_embedder().aembed_query(text)


def get_embedding_sync(text: str) -> list[float]:
    return _get_embedder().embed_query(text)
