import uuid
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
import bcrypt
from psycopg.rows import dict_row

from config.settings import get_settings
from web.deps import create_access_token, get_current_user
from web.models import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserInfo,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

def _get_dsn() -> str:
    return get_settings().database_dsn


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest) -> TokenResponse:
    dsn = _get_dsn()
    with psycopg.Connection[dict[str, Any]].connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM web_users WHERE username = %s",
                (body.username,),
            )
            if cur.fetchone() is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Пользователь с таким именем уже существует",
                )

            salt = bcrypt.gensalt()
            password_hash = bcrypt.hashpw(body.password.encode('utf-8'), salt).decode('utf-8')
            thread_id = str(uuid.uuid4())

            cur.execute(
                """
                INSERT INTO web_users (username, password_hash, thread_id)
                VALUES (%s, %s, %s)
                RETURNING id, username, thread_id
                """,
                (body.username, password_hash, thread_id),
            )
            row = cur.fetchone()
        conn.commit()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ошибка создания пользователя",
        )

    user = UserInfo(id=row["id"], username=row["username"], thread_id=row["thread_id"])
    token = create_access_token({"sub": str(user.id)})

    return TokenResponse(access_token=token, user=user)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest) -> TokenResponse:
    dsn = _get_dsn()
    with psycopg.Connection[dict[str, Any]].connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, thread_id, password_hash FROM web_users WHERE username = %s",
                (body.username,),
            )
            row = cur.fetchone()

    if row is None or not bcrypt.checkpw(body.password.encode('utf-8'), row["password_hash"].encode('utf-8')):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверное имя пользователя или пароль",
        )

    user = UserInfo(id=row["id"], username=row["username"], thread_id=row["thread_id"])
    token = create_access_token({"sub": str(user.id)})

    return TokenResponse(access_token=token, user=user)


@router.get("/me", response_model=UserInfo)
async def me(user: UserInfo = Depends(get_current_user)) -> UserInfo:
    return user
