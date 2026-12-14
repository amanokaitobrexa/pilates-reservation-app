import datetime
import os
import psycopg

from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pathlib import Path
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI()


class ReservationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=20)
    instructor: str = Field(min_length=1, max_length=20)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @field_validator("date")
    @classmethod
    def date_must_be_valid_and_not_past(cls, v: str) -> str:
        try:
            d = datetime.date.fromisoformat(v)
        except ValueError:
            raise ValueError("存在しない日付です")
        if d < datetime.date.today():
            raise ValueError("過去の日付は予約できません")
        return v


@app.post("/reservations", status_code=201)
def create_reservation(data: ReservationCreate):
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                INSERT INTO reservations (name, instructor, date, time)
                VALUES (%s, %s, %s, %s)
                RETURNING id, name, instructor, date::text, time
                """,
                (data.name, data.instructor, data.date, data.time),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="この枠はすでに予約済みです")

    return row


@app.delete("/reservations/{reservation_id}")
def cancel_reservation(reservation_id: int):
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM reservations WHERE id = %s",
            (reservation_id,),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="予約が見つかりません")

    return {"message": "キャンセルしました"}

@app.get("/reservations")
def list_reservations():
    with get_conn() as conn:
        return conn.execute(
            "SELECT id, name, instructor, date::text, time FROM reservations ORDER BY id"
        ).fetchall()


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")


DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresq://postgres:postgres@localhost:5432/reservations",
)


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)