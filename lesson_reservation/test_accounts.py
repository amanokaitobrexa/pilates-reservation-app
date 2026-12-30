import json
import pytest
from fastapi.testclient import TestClient
import accounts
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
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations, login_failures RESTART IDENTITY CASCADE")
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
    purposes = [{"purpose": "refresh", "detail": "リハビリ"}]
    res = client.post("/signup", json={**SIGNUP, "purposes": purposes})
    assert res.status_code == 422

def test_signup_duplicate_purposes_returns_422():
    purposes = [{"purpose": "refresh"}, {"purpose": "refresh"}]
    res = client.post("/signup", json={**SIGNUP, "purposes": purposes})
    assert res.status_code == 422


# ---- ログインの試行回数の制限 ----

def fail_login(times, email=SIGNUP["email"]):
    for _ in range(times):
        assert login(email=email, password="wrong-password").status_code == 401


def set_last_failure(minutes_ago):
    # 15 分待つ代わりに、最後に失敗した時刻を過去にずらす
    with get_conn() as conn:
        conn.execute(
            "UPDATE login_failures SET last_failed_at = now() - make_interval(mins => %s)", (minutes_ago,),
        )


@pytest.mark.parametrize("failures, expected", [(4, 200), (5, 429)])
def test_login_is_locked_after_5_failures(failures, expected):
    client.post("/signup", json=SIGNUP)
    fail_login(failures)
    # ロック中は、正しいパスワードでもログインできない
    assert login().status_code == expected


@pytest.mark.parametrize("minutes_ago, expected", [(14, 429), (15, 200)])
def test_login_lock_expires_after_15_minutes(minutes_ago, expected):
    client.post("/signup", json=SIGNUP)
    fail_login(5)
    set_last_failure(minutes_ago)
    assert login().status_code == expected


def test_login_success_resets_failures():
    client.post("/signup", json=SIGNUP)
    fail_login(4)
    assert login().status_code == 200
    # 記録が消えているので、もう 4 回失敗してもロックされない
    fail_login(4)
    assert login().status_code == 200


def test_old_login_failures_are_not_counted():
    client.post("/signup", json=SIGNUP)
    fail_login(4)
    set_last_failure(15)
    # 15 分以上経っているので、5 回目ではなく 1 回目として数える
    fail_login(1)
    assert login().status_code == 200


def test_login_lock_does_not_affect_other_user():
    client.post("/signup", json=SIGNUP)
    fail_login(5, email="other@example.com")
    assert login().status_code == 200


def test_unknown_email_is_also_locked():
    # 登録のないメールも同じ動きにして、登録の有無を推測させない
    fail_login(5, email="unknown@example.com")
    assert login(email="unknown@example.com").status_code == 429


# ---- 特殊な文字の入力 ----

# \x00 は NUL 文字、\ud800 は単独では使えない壊れた文字
@pytest.mark.parametrize("bad", ["\x00", "\ud800"])
@pytest.mark.parametrize(
    "make_override",
    [
        lambda bad: {"name": f"ピラ{bad}太郎"},
        lambda bad: {"purposes": [{"purpose": "other", "detail": f"腰痛{bad}"}]},
    ],
    ids=["name", "detail"],
)
def test_signup_unusable_character_returns_422(make_override, bad):
    # json= では壊れた文字を送れないので、自分で JSON の文字列にして送る
    body = json.dumps({**SIGNUP, **make_override(bad)})
    res = client.post("/signup", content=body, headers={"Content-Type": "application/json"})
    assert res.status_code == 422


def test_validation_error_does_not_return_password():
    res = client.post("/signup", json={**SIGNUP, "password": "secret7"})
    assert res.status_code == 422
    # 入力したパスワードを、エラーの中に含めて送り返さない
    assert "secret7" not in res.text
    assert res.json()["detail"][0]["loc"] == ["body", "password"]


@pytest.mark.parametrize("password", ["a" * 129, "pilates\ud800"], ids=["129_chars", "broken_char"])
def test_login_unusable_password_returns_422(password):
    body = json.dumps({"email": SIGNUP["email"], "password": password})
    res = client.post("/login", content=body, headers={"Content-Type": "application/json"})
    assert res.status_code == 422


# ---- Cookie とログアウト ----
def test_old_cookie_cannot_be_used_after_logout():
    client.post("/signup", json=SIGNUP)
    old_token = login().cookies["session"]
    client.post("/logout")
    # ログアウト前にコピーしておいた Cookie を、もう一度送る
    client.cookies.set("session", old_token)
    assert client.get("/me").status_code == 401


@pytest.mark.parametrize("secure", [True, False])
def test_login_cookie_attributes(monkeypatch, secure):
    # 本番(COOKIE_SECURE=true)と手元(false)の、両方の設定で確かめる
    monkeypatch.setattr(accounts, "COOKIE_SECURE", secure)
    client.post("/signup", json=SIGNUP)
    cookie = login().headers["set-cookie"].lower()
    assert "samesite=lax" in cookie
    assert ("secure" in cookie) == secure