import os
from datetime import datetime, timedelta, timezone
from typing import Any

import psycopg
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt
from psycopg.rows import dict_row

from config.settings import get_settings
from web.models import UserInfo

JWT_SECRET: str = os.getenv(
    "JWT_SECRET", "it-career-assistant-secret-key-change-in-production"
)
JWT_ALGORITHM: str = "HS256"
JWT_EXPIRE_HOURS: int = 24


def create_access_token(data: dict[str, Any]) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> dict[str, Any] | None:
    try:
        payload: dict[str, Any] = jwt.decode(
            token, JWT_SECRET, algorithms=[JWT_ALGORITHM]
        )
        return payload
    except JWTError:
        return None

async def get_current_user(request: Request) -> UserInfo:
    auth_header: str | None = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Отсутствует токен авторизации",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header.removeprefix("Bearer ").strip()
    payload = verify_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный токен",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Некорректный токен: отсутствует идентификатор пользователя",
        )

    dsn = get_settings().database_dsn
    with psycopg.Connection[dict[str, Any]].connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, thread_id FROM web_users WHERE id = %s",
                (int(user_id),),
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден",
        )

    return UserInfo(
        id=row["id"],
        username=row["username"],
        thread_id=row["thread_id"],
    )
