import json

from langchain_core.messages import ToolMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.llm import create_llm
from app.agent.state import AgentState
from app.prompts import get_system_prompt
from app.tools import (
    search_vacancies,
    save_user_profile,
    get_user_profile,
    get_user_profile_history,
)

llm = create_llm()

tools = [
    search_vacancies,
    save_user_profile,
    get_user_profile,
    get_user_profile_history,
]

tools_by_name = {t.name: t for t in tools}
llm_with_tools = llm.bind_tools(tools)

async def call_model(state: AgentState, config: RunnableConfig | None = None) -> dict:
    thread_id = config.get("configurable", {}).get("thread_id") if config else None
    profile_info = ""
    if thread_id:
        try:
            from db.repository import UserProfileRepository
            profile = UserProfileRepository().get_current(thread_id)
            if profile:
                parts = []
                if profile.candidate_summary:
                    parts.append(f"Портрет кандидата: {profile.candidate_summary}")
                if profile.main_tech_stack:
                    parts.append(f"Стек: {', '.join(profile.main_tech_stack)}")
                if profile.experience_years is not None:
                    parts.append(f"Опыт: {profile.experience_years} лет")
                if parts:
                    profile_info = "\n\nТекущий сохраненный профиль кандидата:\n" + "\n".join(parts)
        except Exception:
            pass

    system_prompt = get_system_prompt()
    if profile_info:
        system_prompt += profile_info

    response = await llm_with_tools.ainvoke(
        [SystemMessage(content=system_prompt), *state["messages"]],
        config,
    )
    return {"messages": [response]}


async def tool_node(state: AgentState, config: RunnableConfig | None = None) -> dict:
    outputs: list[ToolMessage] = []
    for tool_call in state["messages"][-1].tool_calls:
        result = await tools_by_name[tool_call["name"]].ainvoke(
            tool_call["args"], config=config
        )
        if isinstance(result, str):
            content = result
        else:
            content = json.dumps(result, ensure_ascii=False)
        outputs.append(
            ToolMessage(
                content=content,
                name=tool_call["name"],
                tool_call_id=tool_call["id"],
            )
        )
    return {"messages": outputs}


def route_agent_output(state: AgentState) -> str:
    last = state["messages"][-1]
    if last.tool_calls:
        return "continue"
    return "end"
