import itertools
import pytest
from datetime import date, datetime, timedelta
from fastapi.testclient import TestClient
import app as lesson

client = TestClient(lesson.app)
TODAY = lesson.today_jst()
FUTURE_DATE = (TODAY + timedelta(days=30)).isoformat()
OTHER_FUTURE_DATE = (TODAY + timedelta(days=31)).isoformat()

BODY = {"instructor": "Ichikawa", "date": FUTURE_DATE, "time": "10:00"}

USER = {
    "name": "お客様１",
    "email": "customer1@example.com",
    "password": "pilates-2026",
    "purposes": [{"purpose": "refresh"}],
}
OTHER_USER = {**USER, "name": "お客様２", "email": "customer2@example.com"}


def switch_user(user):
    # 今のログイン状態を消して、別ユーザーでログインし直す
    client.cookies.clear()
    client.post("/signup", json=user)
    client.post("/login", json={"email": user["email"], "password": user["password"]})


def logout():
    client.cookies.clear()


@pytest.fixture(autouse=True)
def reset_db():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in lesson.DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with lesson.get_conn() as conn:
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations, login_failures RESTART IDENTITY CASCADE")
    # 予約のテストは、USER でログインした状態から始める
    switch_user(USER)


def test_create_reservation():
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 201


def test_duplicate_slot_returns_409():
    client.post("/reservations", json=BODY)
    # 別の人でも、同じ枠は予約できない
    switch_user(OTHER_USER)
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 409


def test_cancel_frees_slot():
    created = client.post("/reservations", json=BODY).json()
    assert client.delete(f"/reservations/{created['id']}").status_code == 200
    assert client.post("/reservations", json=BODY).status_code == 201


def test_list_reservations():
    created = client.post("/reservations", json=BODY).json()
    res = client.get("/reservations")
    assert res.status_code == 200
    assert len(res.json()) == 1
    assert res.json()[0]["id"] == created["id"]
    # 名前はアカウントの名前が使われる
    assert res.json()[0]["name"] == USER["name"]


def test_list_reservations_empty():
    res = client.get("/reservations")
    assert res.status_code == 200
    assert res.json() == []


def test_index_returns_html():
    res = client.get("/")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]


def test_cancel_not_found_returns_404():
    res = client.delete("/reservations/9999")
    assert res.status_code == 404


def test_empty_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": ""})
    assert res.status_code == 422

@pytest.mark.parametrize("invalid_time", ["10時", "25:00", "10:60", "", "10:00abc", "24:00", "9:00", "08:00", "21:00", "10:30"])
def test_invalid_time_returns_422(invalid_time):
    res = client.post("/reservations", json={**BODY, "time": invalid_time})
    assert res.status_code == 422

@pytest.mark.parametrize("valid_time", ["09:00", "20:00"])
def test_valid_time_returns_201(valid_time):
    res = client.post("/reservations", json={**BODY, "time": valid_time})
    assert res.status_code == 201


@pytest.mark.parametrize("invalid_date", ["2099-02-30", "2099-13-45", "2099-00-10", "2099-02-29"])
def test_nonexistent_date_returns_422(invalid_date):
    res = client.post("/reservations", json={**BODY, "date": invalid_date})
    assert res.status_code == 422


def test_leap_day_returns_201():
    res = client.post("/reservations", json={**BODY, "date": "2096-02-29"})
    assert res.status_code == 201


def test_past_date_returns_422():
    res = client.post("/reservations", json={**BODY, "date": "2000-01-01"})
    assert res.status_code == 422
    

def test_yesterday_returns_422():
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    res = client.post("/reservations", json={**BODY, "date": yesterday})
    assert res.status_code == 422


@pytest.mark.parametrize("now, expected", [("09:59", 201), ("10:00", 422), ("10:01", 422)])
def test_today_slot_boundary(monkeypatch, now, expected):
    # 実行する時間帯で結果が変わらないように、「今」を固定する
    fixed = datetime.fromisoformat(f"{FUTURE_DATE}T{now}").replace(tzinfo=lesson.JST)
    monkeypatch.setattr(lesson, "now_jst", lambda: fixed)
    # 固定した「今日」の 10:00 の枠を予約する
    res = client.post("/reservations", json=BODY)
    assert res.status_code == expected


def test_too_long_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": "あ" * 21})
    assert res.status_code == 422


@pytest.mark.parametrize(
    "override",
    [{"time": "11:00"}, {"date": OTHER_FUTURE_DATE}],
)


def test_different_slot_is_not_duplicate(override):
    client.post("/reservations", json=BODY)
    res = client.post("/reservations", json={**BODY, **override})
    assert res.status_code == 201


def test_same_user_same_time_returns_409():
    client.post("/reservations", json=BODY)
    # 担当が違っても、同じ人は同じ日時に 2 件予約できない
    res = client.post("/reservations", json={**BODY, "instructor": "Ninomiya"})
    assert res.status_code == 409
    assert res.json()["detail"] == "同じ日時に、すでに別の予約があります"


def test_other_user_can_reserve_same_time_with_other_instructor():
    client.post("/reservations", json=BODY)
    switch_user(OTHER_USER)
    res = client.post("/reservations", json={**BODY, "instructor": "Ninomiya"})
    assert res.status_code == 201


@pytest.mark.parametrize("malformed_date", ["2026/12/20", "2026-1-1", "", "abc"])
def test_malformed_date_returns_422(malformed_date):
    res = client.post("/reservations", json={**BODY, "date": malformed_date})
    assert res.status_code == 422


def test_cancel_twice_returns_404():
    created = client.post("/reservations", json=BODY).json()
    client.delete(f"/reservations/{created['id']}")
    res = client.delete(f"/reservations/{created['id']}")
    assert res.status_code == 404


def test_whitespace_only_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": "   "})
    assert res.status_code == 422


def test_availability_returns_booked_slots():
    client.post("/reservations", json=BODY)
    month = FUTURE_DATE[:7]  # "YYYY-MM"
    res = client.get(f"/availability?instructor={BODY['instructor']}&month={month}")
    assert res.status_code == 200
    data = res.json()
    assert data["month"] == month
    assert data["instructor"] == BODY["instructor"]
    assert "10:00" in data["slots"]
    assert data["booked"][FUTURE_DATE] == ["10:00"]


def test_availability_filters_by_instructor():
    client.post("/reservations", json=BODY)
    month = FUTURE_DATE[:7]
    res = client.get(f"/availability?instructor=別の担当者&month={month}")
    assert res.status_code == 200
    assert res.json()["booked"] == {}


@pytest.mark.parametrize("bad_month", ["2026-13", "2026/12", "abc", "", "0000-01", "10000-01", "2026-1"])
def test_availability_invalid_month_returns_422(bad_month):
    res = client.get(f"/availability?instructor=スタッフ１&month={bad_month}")
    assert res.status_code == 422


def test_list_instructors():
    res = client.get("/instructors")
    assert res.status_code == 200
    assert len(res.json()["instructors"]) == 10


def test_unregisted_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": "存在しない人"})
    assert res.status_code == 422


ADMIN_HEADERS = {"X-Admin-Password": lesson.ADMIN_PASSWORD}


def test_create_returns_account_name():
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 201
    assert res.json()["name"] == USER["name"]
    assert "token" not in res.json()


def test_other_user_cannot_see_reservation():
    client.post("/reservations", json=BODY)
    switch_user(OTHER_USER)
    res = client.get("/reservations")
    assert res.status_code == 200
    assert res.json() == []


def test_other_user_cannot_cancel():
    created = client.post("/reservations", json=BODY).json()
    switch_user(OTHER_USER)
    res = client.delete(f"/reservations/{created['id']}")
    assert res.status_code == 404
    # 予約は残っていること
    switch_user(USER)
    assert len(client.get("/reservations").json()) == 1


def test_create_without_login_returns_401():
    logout()
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 401

    
def test_list_without_login_returns_401():
    logout()
    res = client.get("/reservations")
    assert res.status_code == 401


def test_cancel_without_login_returns_401():
    created = client.post("/reservations", json=BODY).json()
    logout()
    res = client.delete(f"/reservations/{created['id']}")
    assert res.status_code == 401


def test_calendar_works_without_login():
    client.post("/reservations", json=BODY)
    logout()
    month = FUTURE_DATE[:7]
    assert client.get("/").status_code == 200
    assert client.get("/instructors").status_code == 200
    res = client.get(f"/availability?instructor={BODY['instructor']}&month={month}")
    assert res.status_code == 200
    assert res.json()["booked"][FUTURE_DATE] == ["10:00"]


def test_admin_can_cancel_any_reservation():
    created = client.post("/reservations", json=BODY).json()
    res = client.delete(f"/reservations/{created['id']}", headers=ADMIN_HEADERS)
    assert res.status_code == 200


def test_wrong_admin_password_cannot_cancel():
    created = client.post("/reservations", json=BODY).json()
    logout()
    res = client.delete(
        f"/reservations/{created['id']}",
        headers={"X-Admin-Password": "wrong"},
    )
    assert res.status_code == 401


def test_admin_list_requires_password():
    client.post("/reservations", json=BODY)
    assert client.get("/admin/reservations").status_code == 401
    assert client.get("/admin/reservations", headers={"X-Admin-Password": "wrong"}).status_code == 401


def test_admin_list_returns_all_reservations():
    client.post("/reservations", json=BODY)
    client.post("/reservations", json={**BODY, "instructor": "Ninomiya", "time": "11:00"})
    res = client.get("/admin/reservations", headers=ADMIN_HEADERS)
    assert res.status_code == 200
    assert len(res.json()) == 2
    
    assert res.json()[0]["name"] == USER["name"]


def test_admin_list_includes_customer_info():
    client.post("/reservations", json=BODY)
    switch_user(OTHER_USER)
    client.post("/reservations", json={**BODY, "time": "11:00"})

    first, second = client.get("/admin/reservations", headers=ADMIN_HEADERS).json()
    assert first["email"] == USER["email"]
    assert second["email"] == OTHER_USER["email"]
    # 予約者ごとにまとめるための ID は、人によって違う
    assert first["user_id"] != second["user_id"]


# ---- 講師用パスワードの試行回数の制限 ----

WRONG_ADMIN = {"X-Admin-Password": "wrong"}


def fail_admin(times):
    for _ in range(times):
        assert client.get("/admin/reservations", headers=WRONG_ADMIN).status_code == 401


@pytest.mark.parametrize("failures, expected", [(4, 200), (5, 429)])
def test_admin_is_locked_after_5_failures(failures, expected):
    fail_admin(failures)
    # ロック中は、正しいパスワードでも見られない
    assert client.get("/admin/reservations", headers=ADMIN_HEADERS).status_code == expected


def test_admin_cancel_failures_are_also_counted():
    created = client.post("/reservations", json=BODY).json()
    url = f"/reservations/{created['id']}"
    # キャンセルの API を使って、パスワードを何度も試すこともできない
    for _ in range(5):
        assert client.delete(url, headers=WRONG_ADMIN).status_code == 401
    assert client.delete(url, headers=ADMIN_HEADERS).status_code == 429
    assert client.get("/admin/reservations", headers=ADMIN_HEADERS).status_code == 429


@pytest.mark.parametrize("minutes_ago, expected", [(14, 429), (15, 200)])
def test_admin_lock_expires_after_15_minutes(minutes_ago, expected):
    fail_admin(5)
    # 15 分待つ代わりに、最後に失敗した時刻を過去にずらす
    with lesson.get_conn() as conn:
        conn.execute(
            "UPDATE login_failures SET last_failed_at = now() - make_interval(mins => %s)", (minutes_ago,),
        )
    assert client.get("/admin/reservations", headers=ADMIN_HEADERS).status_code == expected


def test_admin_success_resets_failures():
    fail_admin(4)
    assert client.get("/admin/reservations", headers=ADMIN_HEADERS).status_code == 200
    fail_admin(4)
    assert client.get("/admin/reservations", headers=ADMIN_HEADERS).status_code == 200


def test_admin_lock_does_not_affect_customers():
    created = client.post("/reservations", json=BODY).json()
    fail_admin(5)
    # お客様は、いつも通りログインと自分の予約のキャンセルができる
    res = client.post("/login", json={"email": USER["email"], "password": USER["password"]})
    assert res.status_code == 200
    assert client.delete(f"/reservations/{created['id']}").status_code == 200


def test_availability_nul_character_returns_422():
    res = client.get(f"/availability?instructor=Miki%00&month={FUTURE_DATE[:7]}")
    assert res.status_code == 422


def test_create_ignores_user_id_in_body():
    # OTHER_USER を登録して ID を調べてから、USER に戻る
    switch_user(OTHER_USER)
    other_id = client.get("/me").json()["id"]
    switch_user(USER)
    res = client.post("/reservations", json={**BODY, "user_id": other_id, "name": OTHER_USER["name"]})
    assert res.status_code == 201
    # 送った user_id は使われず、ログイン中の USER の予約になる
    assert res.json()["name"] == USER["name"]
    assert len(client.get("/reservations").json()) == 1
    switch_user(OTHER_USER)
    assert client.get("/reservations").json() == []


def add_past_reservation(email=USER["email"]):
    # 過去の予約は API では作れないので、DB に直接入れる
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    with lesson.get_conn() as conn:
        return conn.execute(
            """
            INSERT INTO reservations (user_id, instructor, date, time)
            SELECT id, 'Ichikawa', %s, '10:00' FROM users WHERE email = %s
            RETURNING id
            """,
            (yesterday, email),
        ).fetchone()["id"]


@pytest.mark.parametrize("hour, minute, expected", [(9, 59, False), (10, 0, True), (10, 1, True)])
def test_reservation_becomes_past_at_start_time(monkeypatch, hour, minute, expected):
    client.post("/reservations", json=BODY)
    d = date.fromisoformat(FUTURE_DATE)
    fixed = datetime(d.year, d.month, d.day, hour, minute, tzinfo=lesson.JST)
    monkeypatch.setattr(lesson, "now_jst", lambda: fixed)
    assert client.get("/reservations").json()[0]["is_past"] is expected


def test_customer_cannot_cancel_past_reservation():
    reservation_id = add_past_reservation()
    assert client.delete(f"/reservations/{reservation_id}").status_code == 409
    # 履歴は消えずに残っている
    assert len(client.get("/reservations").json()) == 1


def test_other_users_past_reservation_returns_404():
    reservation_id = add_past_reservation()
    switch_user(OTHER_USER)
    assert client.delete(f"/reservations/{reservation_id}").status_code == 404


def test_admin_can_cancel_past_reservation():
    reservation_id = add_past_reservation()
    res = client.delete(f"/reservations/{reservation_id}", headers={"X-Admin-Password": lesson.ADMIN_PASSWORD})
    assert res.status_code == 200


def test_admin_list_marks_past_reservations():
    add_past_reservation()
    client.post("/reservations", json=BODY)
    rows = client.get("/admin/reservations", headers=ADMIN_HEADERS).json()
    assert [r["is_past"] for r in rows] == [True, False]