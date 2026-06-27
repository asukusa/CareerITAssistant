from langchain.tools import tool
from ddgs import DDGS
from langfuse import observe


@tool("search_web", description="Ищет в DuckDuckGo (RU, неделя, до 10 ссылок)")
@observe(name="tool_search_web")
def search_web(query: str, max_results: int = 10) -> str:
    """Поиск в интернете через DuckDuckGo.

    Args:
        query: Поисковый запрос.
        max_results: Максимальное количество результатов (по умолчанию 10).
    """
    try:
        with DDGS() as ddgs:
            hits = ddgs.text(query, region="ru-ru", time="w", max_results=max_results)

        if not hits:
            return "No results. Результатов не найдено."

        formatted = []
        for r in hits[:max_results]:
            title = r.get("title", "")
            link = r.get("href", "")
            body = r.get("body", "")
            formatted.append(f"Title: {title}\nLink: {link}\nSnippet: {body}")

        return "\n---\n".join(formatted)

    except Exception as e:
        return f"{e}"
