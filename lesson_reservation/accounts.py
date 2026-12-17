from typing import Literal

import psycopg
from argon2 import PasswordHasher
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from db import get_conn

router = APIRouter()
password_hasher = PasswordHasher()


class Purpose(BaseModel):
    purpose: Literal["refresh", "performance", "posture", "condition", "other"]
    detail: str | None = Field(default=None, max_length=100)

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
    