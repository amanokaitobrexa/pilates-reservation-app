import pytest
from fastapi.testclient import TestClient

import app as lesson
from db import get_conn, DATABASE_URL

client = TestClient(lesson.app)

SIGNUP = {
    "name": "ピラ次郎",
    "email": "pilajiro@example.com",
    "password": "pilajiro-2026",
    "purposes": [{"purpose": "posture"}],
}


@pytest.fixture(autouse=True)
def reset_db():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with get_conn() as conn:
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations RESTART IDENTITY CASCADE")


def test_signup_returns_201_without_password():
    res = client.post("/signup", json=SIGNUP)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "pilajiro@example.com"
    # パスワードもハッシュも、返り値に含めてはいけない
    assert "password" not in body
    assert "password_hash" not in body


def test_signup_duplicate_email_returns_409():
    client.post("/signup", json=SIGNUP)
    res = client.post("/signup", json={**SIGNUP, "name": "別の人"})
    assert res.status_code == 409


def test_signup_short_password_returns_422():
    res = client.post("/signup", json={**SIGNUP, "password": "a" * 7})
    assert res.status_code == 422

    
def test_password_is_not_stored_as_plain_text():
    client.post("/signup", json=SIGNUP)
    with get_conn() as conn:
        row = conn.execute("SELECT password_hash FROM users").fetchone()
    assert row["password_hash"] != SIGNUP["password"]


def test_signup_with_multiple_purposes_returns_201():
    purposes = [
        {"purpose": "refresh"},
        {"purpose": "other", "detail": "リハビリ"}
    ]
    res = client.post("/signup", json={**SIGNUP, "purposes": purposes})
    assert res.status_code == 201
    assert len(res.json()["purposes"]) == 2


def test_signup_email_is_case_insensitive():
    client.post("/signup", json=SIGNUP)
    res = client.post("/signup", json={**SIGNUP, "email": "PilaJiro@Example.com"})
    assert res.status_code == 409


def test_signup_invalid_email_returns_422():
    res = client.post("/signup", json={**SIGNUP, "email": "abc"})
    assert res.status_code == 422


def test_signup_empty_purposes_returns_422():
    res = client.post("/signup", json={**SIGNUP, "purposes": []})
    assert res.status_code == 422


def test_signup_other_without_detail_returns_422():
    res = client.post("/signup", json={**SIGNUP, "purposes": [{"purpose": "other"}]})
    assert res.status_code == 422


def test_signup_password_8_chars_returns_201():
    res = client.post("/signup", json={**SIGNUP, "password": "a" * 8})
    assert res.status_code == 201
























