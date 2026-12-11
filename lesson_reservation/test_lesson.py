import pytest
from fastapi.testclient import TestClient
import app as lesson

client = TestClient(lesson.app)

BODY = {"name": "お客様１", "instructor": "スタッフ１", "date": "2026-12-20", "time": "10:00"}


@pytest.fixture(autouse=True)
def reset_reservations():
    lesson.reservations.clear()


def test_create_reservation():
    res = client.post("/reservations", json=BODY)
    assert res.status_code == 201


def test_duplicate_slot_returns_409():
    client.post("/reservations", json=BODY)
    res = client.post("/reservations", json={**BODY, "name": "お客様２"})
    assert res.status_code == 409


def test_cancel_frees_slot():
    created = client.post("/reservations", json=BODY).json()
    assert client.delete(f"/reservations/{created['id']}").status_code == 200
    assert client.post("/reservations", json=BODY).status_code == 201


def test_list_reservations():
    client.post("/reservations", json=BODY)
    res = client.get("/reservations")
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