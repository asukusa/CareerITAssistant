import asyncio
import sys
import uuid

from langchain_core.messages import BaseMessage

from config.settings import get_settings
from app.agent.graph import build_graph
from app.utils.tracing import get_langfuse_callback

get_settings()

from langfuse import Langfuse
langfuse = Langfuse()


async def aprint_stream(stream) -> None:
    async for snapshot in stream:
        messages = snapshot.get("messages", [])
        if not messages:
            continue
        message: BaseMessage = messages[-1]
        if isinstance(message, tuple):
            print(message)
        else:
            message.pretty_print()


async def get_user_input(prompt: str) -> str:
    prompt = prompt + r"найди мне подходящую вакансию "
    return await asyncio.to_thread(input, prompt)


async def amain() -> None:
    print("ItCareerAssistant (LangGraph) запущен. Введите 'q' для выхода.")
    print("   Введите 'new' для начала нового диалога.\n")

    thread_id = str(uuid.uuid4())
    print(f"Thread: {thread_id}\n")

    graph = build_graph()

    while True:
        user_input = await get_user_input("User: ")
        user_input = user_input.strip()

        if not user_input:
            continue
        if user_input.lower() == "q":
            print("До свидания!")
            break
        if user_input.lower() == "new":
            thread_id = str(uuid.uuid4())
            print(f"\nНовый диалог. Thread: {thread_id}\n")
            continue

        langfuse_handler = get_langfuse_callback()
        config = {
            "configurable": {"thread_id": thread_id},
            "callbacks": [langfuse_handler],
            "metadata": {"langfuse_session_id": thread_id},
        }

        await aprint_stream(
            graph.astream(
                {"messages": [("user", user_input)]},
                config=config,
                stream_mode="values",
            )
        )

        langfuse.flush()
        print()


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        print("\n👋 Принудительное завершение.")


if __name__ == "__main__":
    main()