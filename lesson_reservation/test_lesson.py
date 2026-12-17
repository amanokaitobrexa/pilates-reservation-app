import itertools
import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient
import app as lesson

client = TestClient(lesson.app)
TODAY = lesson.today_jst()
FUTURE_DATE = (TODAY + timedelta(days=30)).isoformat()
OTHER_FUTURE_DATE = (TODAY + timedelta(days=31)).isoformat()

BODY = {"name": "お客様１", "instructor": "Ichikawa", "date": FUTURE_DATE, "time": "10:00"}


@pytest.fixture(autouse=True)
def reset_reservations():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in lesson.DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with lesson.get_conn() as conn:
        conn.execute("TRUNCATE reservations RESTART IDENTITY")

def test_create_reservation():
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 201


def test_duplicate_slot_returns_409():
    client.post("/reservations", json=BODY)
    res = client.post("/reservations", json={**BODY, "name": "お客様２"})
    assert res.status_code == 409


def test_cancel_frees_slot():
    created = client.post("/reservations", json=BODY).json()
    headers = {"X-Reservation-Token": created["token"]}
    assert client.delete(f"/reservations/{created['id']}", headers=headers).status_code == 200
    assert client.post("/reservations", json=BODY).status_code == 201


def test_list_reservations():
    created = client.post("/reservations", json=BODY).json()
    res = client.get("/reservations", headers={"X-Reservation-Token": created["token"]})
    assert res.status_code == 200
    assert len(res.json()) == 1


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


def test_empty_name_returns_422():
    res = client.post("/reservations", json={**BODY, "name": ""})
    assert res.status_code == 422

def test_empty_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": ""})
    assert res.status_code == 422

@pytest.mark.parametrize("invalid_time", ["10時", "25:00", "10:60", "", "10:00abc", "24:00", "9:00"])
def test_invalid_time_returns_422(invalid_time):
    res = client.post("/reservations", json={**BODY, "time": invalid_time})
    assert res.status_code == 422

@pytest.mark.parametrize("valid_time", ["00:00", "23:59"])
def test_valid_time_returns_201(valid_time):
    res = client.post("/reservations", json={**BODY, "time": valid_time})
    assert res.status_code == 201

def test_20_letters_name_returns_201():
    res = client.post("/reservations", json={**BODY, "name": "あ" * 20})
    assert res.status_code == 201

def test_too_long_name_returns_422():
    res = client.post("/reservations", json={**BODY, "name": "あ" * 21})
    assert res.status_code == 422

def test_whitespace_only_name_returns_422():
    res = client.post("/reservations", json={**BODY, "name": "   "})
    assert res.status_code == 422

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


def test_today_returns_201():
    res = client.post("/reservations", json={**BODY, "date": TODAY.isoformat()})
    assert res.status_code == 201


def test_too_long_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": "あ" * 21})
    assert res.status_code == 422


@pytest.mark.parametrize(
    "override",
    [{"time": "11:00"}, {"date": OTHER_FUTURE_DATE}, {"instructor": "Ninomiya"}],
)
def test_different_slot_is_not_duplicate(override):
    client.post("/reservations", json=BODY)
    res = client.post("/reservations", json={**BODY, **override})
    assert res.status_code == 201


@pytest.mark.parametrize("malformed_date", ["2026/12/20", "2026-1-1", "", "abc"])
def test_malformed_date_returns_422(malformed_date):
    res = client.post("/reservations", json={**BODY, "date": malformed_date})
    assert res.status_code == 422


def test_cancel_twice_returns_404():
    created = client.post("/reservations", json=BODY).json()
    headers = {"X-Reservation-Token": created["token"]}
    client.delete(f"/reservations/{created['id']}", headers=headers)
    res = client.delete(f"/reservations/{created['id']}", headers=headers)
    assert res.status_code == 404


def test_whitespace_only_instructor_returns_422():
    res = client.post("/reservations", json={**BODY, "instructor": "   "})
    assert res.status_code == 422


def test_fullwidth_space_only_name_returns_422():
    res = client.post("/reservations", json={**BODY, "name": "　　"})
    assert res.status_code == 422


def test_1_letter_name_returns_201():
    res = client.post("/reservations", json={**BODY, "name": "あ"})
    assert res.status_code == 201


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


@pytest.mark.parametrize("bad_month", ["2026-13", "2026/12", "abc", ""])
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


def test_create_returns_token():
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 201
    assert len(res.json()["token"]) > 0


def test_other_user_cannot_see_reservation():
    client.post("/reservations", json=BODY)
    res = client.get("/reservations", headers={"X-Reservation-Token": "other-user-token"})
    assert res.status_code == 200
    assert res.json() == []


def test_other_user_cannot_cancel():
    created = client.post("/reservations", json=BODY).json()
    res = client.delete(
        f"/reservations/{created['id']}",
        headers={"X-Reservation-Token": "other-user-token"}
    )
    assert res.status_code == 404
    # 予約は残っていること
    mine = client.get("/reservations", headers={"X-Reservation-Token": created["token"]}).json()
    assert len(mine) == 1


def test_admin_can_cancel_any_reservation():
    created = client.post("/reservations", json=BODY).json()
    res = client.delete(f"/reservations/{created['id']}", headers=ADMIN_HEADERS)
    assert res.status_code == 200


def test_wrong_admin_password_cannot_cancel():
    created = client.post("/reservations", json=BODY).json()
    res = client.delete(
        f"/reservations/{created['id']}",
        headers={"X-Admin-Password": "wrong"},
    )
    assert res.status_code == 404


def test_admin_list_requires_password():
    client.post("/reservations", json=BODY)
    assert client.get("/admin/reservations").status_code == 401
    assert client.get("/admin/reservations", headers={"X-Admin-Password": "wrong"}).status_code == 401


def test_admin_list_returns_all_reservations():
    client.post("/reservations", json=BODY)
    client.post("/reservations", json={**BODY, "instructor": "Ninomiya"})
    res = client.get("/admin/reservations", headers=ADMIN_HEADERS)
    assert res.status_code == 200
    assert len(res.json()) == 2
    
    assert "token" not in res.json()[0]

 