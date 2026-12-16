import calendar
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

INSTRUCTORS = [
    "Ichikawa",
    "Ninomiya",
    "Miki",
    "Yotsuya",
    "Gojo",
    "Roppongi",
    "Nanase",
    "Yagi",
    "Kujou",
    "Jumonji"
]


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
    @field_validator("instructor")
    @classmethod
    def instructor_must_be_valid(cls, v: str) -> str:
        if v not in INSTRUCTORS:
            raise ValueError("登録されていないインストラクターです")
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


TIME_SLOTS = [
    "09:00", "10:00", "11:00", "12:00", "13:00", "14:00",
    "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", 
]


@app.get("/availability")
def get_availability(instructor: str, month: str):
    # month は "YYYY-MM" 形式を想定
    try:
        year, mon = map(int, month.split("-"))
        last_day = calendar.monthrange(year, mon)[1]
    except (ValueError, IndexError):
        raise HTTPException(status_code=422, detail="月は YYYY-MM 形式で指定してください")

    start_date = f"{year:04d}-{mon:02d}-01"
    end_date = f"{year:04d}-{mon:02d}-{last_day:02d}"

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT date::text, time
            FROM reservations
            WHERE instructor = %s AND date BETWEEN %s AND %s
            """,
            (instructor.strip(), start_date, end_date),
        ).fetchall()

    booked_by_date: dict[str, list[str]] = {}
    for row in rows:
        booked_by_date.setdefault(row["date"], []).append(row["time"])

    return {
        "month": month,
        "instructor": instructor.strip(),
        "slots": TIME_SLOTS,
        "booked": booked_by_date
    }


@app.get("/instructors")
def list_instructors():
    return {"instructors": INSTRUCTORS}