import datetime
import itertools

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pathlib import Path
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI()

reservations = []
id_counter = itertools.count(1)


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
    for r in reservations:
        if (
            r["instructor"] == data.instructor
            and r["date"] == data.date
            and r["time"] == data.time
        ):
            raise HTTPException(status_code=409, detail="この枠はすでに予約済みです")

    item = {"id": next(id_counter), **data.model_dump()}
    reservations.append(item)
    return item


@app.delete("/reservations/{reservation_id}")
def cancel_reservation(reservation_id: int):
    for r in reservations:
        if r["id"] == reservation_id:
            reservations.remove(r)
            return {"message": "キャンセルしました"}

    raise HTTPException(status_code=404, detail="予約が見つかりません")


@app.get("/reservations")
def list_reservations():
    return reservations


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")