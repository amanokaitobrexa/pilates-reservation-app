import datetime
import hashlib
import os
import secrets
from typing import Literal

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from db import get_conn

router = APIRouter()
password_hasher = PasswordHasher()
SESSION_COOKIE = "session"
SESSION_DAYS = 7
# 同じメールで続けて失敗したら、最後に失敗から一定時間ログインできなくする
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_TIME = datetime.timedelta(minutes=15)
# 本番(https)では true にして、Cookie を https のときだけ送らせる
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false") == "true"
# 存在しないメールでも、パスワード称号と同じだけ時間をかけるためのダミー
DUMMY_HASH = password_hasher.hash("dummy-password")


def reject_nul(v: str | None) -> str | None:
    # NUL 文字は PostgreSQL に保存できないので、入力チェックで断る
    if v is not None and "\x00" in v:
        raise ValueError("使えない文字が含まれています")
    return v


class Purpose(BaseModel):
    purpose: Literal["refresh", "performance", "posture", "condition", "other"]
    detail: str | None = Field(default=None, max_length=100)
    _check_detail = field_validator("detail")(reject_nul)

    @model_validator(mode="after")
    def other_needs_detail(self):
        # 空白だけの記入は「記入なし」として扱う
        if self.detail is not None:
            self.detail = self.detail.strip() or None
        # DB の other_needs_detail 制約と同じルールを、入力チェックでも行う
        if (self.purpose == "other") != (self.detail is not None):
            raise ValueError("「その他」を選んだ時だけ内容を入力してください")
        return self


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    purposes: list[Purpose] = Field(min_length=1)
    _check_name = field_validator("name")(reject_nul)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("purposes")
    @classmethod
    def no_duplicate_purpose(cls, v: list[Purpose]) -> list[Purpose]:
        if len({p.purpose for p in v}) != len(v):
            raise ValueError("同じ利用目的が重複しています")
        return v


@router.post("/signup", status_code=201)
def signup(data: SignupRequest):
    password_hash = password_hasher.hash(data.password)
    try:
        with get_conn() as conn:
            user = conn.execute(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES (%s, %s, %s)
                RETURNING id, name, email
                """,
                (data.name, data.email, password_hash),
            ).fetchone()
            for p in data.purposes:
                conn.execute(
                    "INSERT INTO user_purposes (user_id, purpose, detail) VALUES (%s, %s, %s)",(user["id"], p.purpose, p.detail),
                )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="このメールアドレスは登録済みです")
    return {**user, "purposes": [p.model_dump() for p in data.purposes]}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, v: str) -> str:
        return v.lower()


def is_login_locked(conn, email: str) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM login_failures
        WHERE email = %s AND failed_count >= %s AND last_failed_at > now() - %s
        """,
        (email, LOGIN_MAX_FAILURES, LOGIN_LOCK_TIME),
    ).fetchone()
    return row is not None


def record_login_failure(conn, email: str) -> None:
    # 初めての失敗なら 1 件目として登録し、2 回目からは回数を増やす
    # 前の失敗から時間が経っていれば、1 回目から数え直す
    conn.execute(
        """
        INSERT INTO login_failures (email, failed_count, last_failed_at)
        VALUES (%s, 1, now())
        ON CONFLICT (email) DO UPDATE SET
            failed_count = CASE
                WHEN login_failures.last_failed_at > now() - %s THEN login_failures.failed_count + 1
                ELSE 1
            END,
            last_failed_at = now()
        """,
        (email,LOGIN_LOCK_TIME),
    )
    

@router.post("/login")
def login(data: LoginRequest, response: Response):
    with get_conn() as conn:
        if is_login_locked(conn, data.email):
            raise HTTPException(
                status_code=429,
                detail="ログインの試行回数が上限に達しました。しばらくしてからお試しください"
            )
        user = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = %s",
            (data.email,),
        ).fetchone()
    # 登録のないメールでも、同じだけ時間をかけて、同じように失敗を数える
    password_ok = verify_password(user["password_hash"] if user else DUMMY_HASH, data.password)
    if user is None or not password_ok:
        # with の中で raise すると記録が取り消されるので、with を抜けてから raise にする
        with get_conn() as conn:
            record_login_failure(conn, data.email)
        raise HTTPException(status_code=401, detail="メールアドレスかパスワードが違います")

    token = secrets.token_urlsafe(32)
    with get_conn() as conn:
        # ログインできたら、失敗の記録を消す
        conn.execute("DELETE FROM login_failures WHERE email = %s", (data.email,))
        conn.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at)
            VALUES (%s, %s, now() + %s)
            """,
            (hash_token(token), user["id"], datetime.timedelta(days=SESSION_DAYS)),
        )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
    )
    return {"id": user["id"], "name": user["name"], "email": user["email"], }


def get_optional_user(session: str | None = Cookie(default=None)):
    # ログインしていなければ None を返す（エラーにはしない）
    if session is None:
        return None
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT users.id, users.name, users.email
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = %s AND sessions.expires_at > now()
            """,
            (hash_token(session),),
        ).fetchone()


def get_current_user(user: dict | None = Depends(get_optional_user)):
    # ログイン必須の API で使う。ログインしていなければ 401
    if user is None:
        raise HTTPException(status_code=401, detail="ログインしてください")
    return user


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, session: str | None = Cookie(default=None)):
    if session is not None:
        with get_conn() as conn:
            conn.execute(
                "DELETE FROM sessions WHERE token_hash = %s",
                (hash_token(session),),
            )
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=COOKIE_SECURE, samesite="lax"
    )
