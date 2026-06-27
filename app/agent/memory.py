from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from config.settings import get_settings


def get_connection_string() -> str:
    return get_settings().database_url


def get_checkpointer() -> AsyncPostgresSaver:
    return AsyncPostgresSaver.from_conn_string(get_connection_string())
