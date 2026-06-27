import app.utils.compat  # noqa
import json
import os
import traceback
import psycopg
from psycopg.rows import dict_row
from config.settings import get_settings
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langfuse.callback import CallbackHandler as LangfuseCallbackHandler
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graph import build_graph
from app.agent.llm import create_llm

_memory = MemorySaver()

from db.repository import UserProfileRepository, VacancyRepository, SearchHistoryRepository
from web.deps import verify_token
from web.expert import generate_expert_analysis
from web.models import ChatMessage, ProfileResponse, VacancyCard

router = APIRouter(tags=["chat"])


def _build_profile_response(thread_id: str) -> ProfileResponse:
    repo = UserProfileRepository()
    profile = repo.get_current(thread_id)
    if profile is None:
        return ProfileResponse(thread_id=thread_id)
    return ProfileResponse(
        thread_id=profile.thread_id,
        resume_text=profile.resume_text,
        user_description=profile.user_description,
        candidate_summary=profile.candidate_summary,
        main_tech_stack=profile.main_tech_stack,
        experience_years=profile.experience_years,
    )


async def _send_json(ws: WebSocket, msg: ChatMessage) -> None:
    await ws.send_text(msg.model_dump_json(exclude_none=True))


def _extract_vacancy_data(repo: VacancyRepository) -> list[dict[str, Any]]:

    
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    json_path = os.path.join(base_dir, "latest_search.json")
    
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Ошибка чтения latest_search.json: {e}")
            
    return []


def _detect_search_vacancies_call(messages: list[Any]) -> bool:
    for msg in messages:
        if isinstance(msg, ToolMessage) and msg.name == "search_vacancies":
            return True
    return False


def _detect_profile_update(messages: list[Any]) -> bool:
    for msg in messages:
        if isinstance(msg, ToolMessage) and msg.name == "save_user_profile":
            return True
    return False


def _extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_parts = []
        for part in content:
            if isinstance(part, str):
                text_parts.append(part)
            elif isinstance(part, dict) and part.get("type") == "text":
                text_parts.append(part.get("text", ""))
        return "".join(text_parts)
    return str(content)


def _get_last_ai_content(messages: list[Any]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content and not msg.tool_calls:
            return _extract_text_content(msg.content)
    return "Не удалось получить ответ от ассистента."


def _parse_search_results_from_tool(messages: list[Any]) -> list[dict[str, Any]]:
    for msg in messages:
        if isinstance(msg, ToolMessage) and msg.name == "search_vacancies":
            break

    return []


@router.websocket("/api/chat/ws")
async def chat_websocket(ws: WebSocket, token: str = "") -> None:
    payload = verify_token(token)
    if payload is None:
        await ws.close(code=4001, reason="Недействительный токен")
        return

    user_id = payload.get("sub")
    if user_id is None:
        await ws.close(code=4001, reason="Некорректный токен")
        return

    dsn = get_settings().database_dsn
    with psycopg.Connection[dict[str, Any]].connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, thread_id FROM web_users WHERE id = %s",
                (int(user_id),),
            )
            user_row = cur.fetchone()

    if user_row is None:
        await ws.close(code=4001, reason="Пользователь не найден")
        return

    thread_id: str = user_row["thread_id"]

    await ws.accept()

    try:
        profile_resp = _build_profile_response(thread_id)
        await _send_json(ws, ChatMessage(type="profile_update", profile=profile_resp))
    except Exception as e:
        print(f"Ошибка загрузки профиля: {e}")

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                content = data.get("content", "").strip()
            except (json.JSONDecodeError, AttributeError):
                content = raw.strip()

            if not content:
                continue

            await _send_json(ws, ChatMessage(type="typing", status=True))

            try:
                graph = build_graph(_memory)

                langfuse_handler = LangfuseCallbackHandler()

                config: RunnableConfig = {
                    "configurable": {"thread_id": thread_id},
                    "callbacks": [langfuse_handler],
                    "metadata": {
                        "langfuse_session_id": thread_id,
                        "langfuse_user_id": str(user_row["id"]),
                        "source": "web_chat"
                    },
                    "recursion_limit": 25,
                }

                final_messages: list[Any] = []
                async for state in graph.astream(
                    {"messages": [HumanMessage(content=content)]},
                    config=config,
                    stream_mode="values",
                ):
                    if "messages" in state:
                        final_messages = state["messages"]

                final_response = _get_last_ai_content(final_messages)

                if _detect_search_vacancies_call(final_messages):
                    try:
                        vacancy_repo = VacancyRepository()

                        profile_repo = UserProfileRepository()
                        candidate_profile = profile_repo.get_current(thread_id)

                        candidate_desc = ""
                        if candidate_profile:
                            parts: list[str] = []
                            if candidate_profile.candidate_summary:
                                parts.append(candidate_profile.candidate_summary)
                            if candidate_profile.main_tech_stack:
                                parts.append(f"Стек: {', '.join(candidate_profile.main_tech_stack)}")
                            if candidate_profile.experience_years:
                                parts.append(f"Опыт: {candidate_profile.experience_years} лет")
                            candidate_desc = ". ".join(parts)

                        vacancy_data: list[dict[str, Any]] = []
                        for msg in final_messages:
                            if isinstance(msg, ToolMessage) and msg.name == "search_vacancies":
                                vacancy_data = SearchHistoryRepository().get_latest_search_result(thread_id)
                                break

                        if vacancy_data and candidate_desc:
                            llm = create_llm()
                            analyses = generate_expert_analysis(
                                llm, candidate_desc, vacancy_data[:10]
                            )

                            cards: list[VacancyCard] = []
                            for i, v in enumerate(vacancy_data[:10]):
                                analysis = analyses[i] if i < len(analyses) else None
                                cards.append(
                                    VacancyCard(
                                        title=v.get("title", "Без названия"),
                                        company=v.get("source"),
                                        city=v.get("city"),
                                        salary_min=v.get("salary_min"),
                                        salary_max=v.get("salary_max"),
                                        search_type=v.get("search_type"),
                                        ai_explanation=analysis.ai_explanation if analysis else None,
                                        expert_advice=analysis.expert_advice if analysis else None,
                                    )
                                )

                            await _send_json(
                                ws,
                                ChatMessage(type="vacancies", vacancies=cards),
                            )
                        elif vacancy_data:
                            cards = [
                                VacancyCard(
                                    title=v.get("title", "Без названия"),
                                    company=v.get("source"),
                                    city=v.get("city"),
                                    salary_min=v.get("salary_min"),
                                    salary_max=v.get("salary_max"),
                                    search_type=v.get("search_type"),
                                )
                                for v in vacancy_data[:10]
                            ]
                            await _send_json(
                                ws,
                                ChatMessage(type="vacancies", vacancies=cards),
                            )

                    except Exception as e:
                        print(f"Ошибка обработки вакансий: {e}")
                        traceback.print_exc()

                await _send_json(
                    ws,
                    ChatMessage(type="message", role="assistant", content=final_response),
                )

                if _detect_profile_update(final_messages):
                    try:
                        updated_profile = _build_profile_response(thread_id)
                        await _send_json(
                            ws,
                            ChatMessage(type="profile_update", profile=updated_profile),
                        )
                    except Exception as e:
                        print(f"Ошибка обновления профиля: {e}")

            except Exception as e:
                print(f"Ошибка обработки сообщения: {e}")
                traceback.print_exc()
                await _send_json(
                    ws,
                    ChatMessage(
                        type="error",
                        message=f"Произошла ошибка при обработке запроса: {e!s}",
                    ),
                )

            finally:
                await _send_json(ws, ChatMessage(type="typing", status=False))

    except WebSocketDisconnect:
        print(f"Клиент отключился: thread_id={thread_id}")
    except Exception as e:
        print(f"Ошибка WebSocket: {e}")
        traceback.print_exc()
