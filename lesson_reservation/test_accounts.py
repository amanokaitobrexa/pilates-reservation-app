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
    # 前のテストのログイン状態(Cookie)を持ち越さない
    client.cookies.clear()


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


def login(email=SIGNUP["email"], password=SIGNUP["password"]):
    return client.post("/login", json={"email": email, "password": password})


def test_login_returns_200_and_sets_cookie():
    client.post("/signup", json=SIGNUP)
    res = login()
    assert res.status_code == 200
    assert res.json()["email"] == SIGNUP["email"]
    assert "password_hash" not in res.json()
    assert "session" in res.cookies


def test_login_cookie_is_httponly():
    client.post("/signup", json=SIGNUP)
    res = login()
    assert "httponly" in res.headers["set-cookie"].lower()


def test_login_wrong_password_returns_401():
    client.post("/signup", json=SIGNUP)
    res = login(password="wrong-password")
    assert res.status_code == 401


def test_login_unknown_email_returns_same_401():
    client.post("/signup", json=SIGNUP)
    wrong_password = login(password="wrong-password")
    unknown_email = login(email="nobody@example.com")
    assert unknown_email.status_code == 401
    # どちらが違うのかを教えない(登録済みのメールを調べられないようにする)
    assert unknown_email.json() == wrong_password.json()


def test_login_is_case_insensitive():
    client.post("/signup", json=SIGNUP)
    res = login(email="PilaJiro@Example.com")
    assert res.status_code == 200


def test_me_without_login_returns_401():
    res = client.get("/me")
    assert res.status_code == 401


def test_me_after_login_returns_user():
    client.post("/signup", json=SIGNUP)
    login()
    res = client.get("/me")
    assert res.status_code == 200
    assert res.json()["name"] == SIGNUP["name"]


def test_logout_then_me_returns_401():
    client.post("/signup", json=SIGNUP)
    login()
    res = client.post("/logout")
    assert res.status_code == 204
    assert client.get("/me").status_code == 401


def test_logout_deletes_session_row():
    client.post("/signup", json=SIGNUP)
    login()
    client.post("/logout")
    with get_conn() as conn:
        count = conn.execute("SELECT count(*) AS n FROM sessions").fetchone()["n"]
    assert count == 0


def test_session_token_is_not_stored_as_plain_text():
    client.post("/signup", json=SIGNUP)
    res = login()
    with get_conn() as conn:
        row = conn.execute("SELECT token_hash FROM sessions").fetchone()
    assert row["token_hash"] != res.cookies["session"]


def test_expired_session_returns_401():
    client.post("/signup", json=SIGNUP)
    login()
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert client.get("/me").status_code == 401


@pytest.mark.parametrize("name, expected", [
    ("あ" * 20, 201),
    ("あ" * 21, 422),
])
def test_signup_name_length_boundary(name, expected):
    res = client.post("/signup", json={**SIGNUP, "name": name})
    assert res.status_code == expected


def test_signup_detail_without_other_returns_422():
    purposes = [{"purpose": "refresh"}, {"detail": "リハビリ"}]
    res = client.post("/signup", json={**SIGNUP, "purposes": purposes})
    assert res.status_code ==422


def test_signup_duplicate_purposes_returns_422():
    purposes = [{"purpose": "refresh"}, {"purpose": "refresh"}]
    res = client.post("/signup", json={**SIGNUP, "purposes": purposes})
    assert res.status_code == 422