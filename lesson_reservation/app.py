import secrets
import calendar
import datetime
import os
import psycopg

from db import get_conn, DATABASE_URL
import accounts
from accounts import get_current_user, get_optional_user, is_login_locked, record_login_failure
from fastapi import Depends, FastAPI, HTTPException, Header
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pathlib import Path
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

# スタジオは日本にあるので、「今日」は日本時間で判定する
# (Render などのサーバーは UTC で動くため、date.today()だと 0~9 時にずれる)
JST = datetime.timezone(datetime.timedelta(hours=9))


def now_jst() -> datetime.datetime:
    return datetime.datetime.now(JST)
def today_jst() -> datetime.date:
    return now_jst().date()
def has_started(date: str, time: str) -> bool:
    # 開始時刻ちょうどから「過ぎた」とみなす
    start = datetime.datetime.fromisoformat(f"{date}T{time}").replace(tzinfo=JST)
    return start <= now_jst()
BASE_DIR = Path(__file__).resolve().parent

app = FastAPI()
app.include_router(accounts.router)


@app.middleware("http")
async def disable_cache(request, call_next):
    # ログアウト後に「戻る」を押しても、前の内容が見えないように、ブラウザに保存させない
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # 入力された値（パスワードなど）は送り返さず、場所と理由だけを返す
    errors = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})

INSTRUCTORS = [
    "Ichikawa",
    "Ninomiya",
    "Miki",
    "Yotsuya",
    "Gojo",
    "Roppongi",
    "Nanase",
    "Yagi",
    "Kuri",
    "Jumonji"
]


class ReservationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    instructor: str = Field(min_length=1, max_length=20)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str

    @field_validator("date")
    @classmethod
    def date_must_be_valid_and_not_past(cls, v: str) -> str:
        try:
            d = datetime.date.fromisoformat(v)
        except ValueError:
            raise ValueError("存在しない日付です")
        if d < today_jst():
            raise ValueError("過去の日付は予約できません")
        return v
    
    @field_validator("instructor")
    @classmethod
    def instructor_must_be_valid(cls, v: str) -> str:
        if v not in INSTRUCTORS:
            raise ValueError("登録されていないインストラクターです")
        return v

    @field_validator("time")
    @classmethod
    def time_must_be_slot(cls, v: str) -> str:
        if v not in TIME_SLOTS:
            raise ValueError("予約できる時刻は、9:00~20:00 の毎時ちょうどです")
        return v

    @model_validator(mode="after")
    def slot_must_not_have_started(self):
        # 日付と時刻の両方がそろってから、開始時刻を過ぎていないか確かめる
        if has_started(self.date, self.time):
            raise ValueError("過ぎた時刻は予約できません")
        return self

def is_admin(password: str | None) -> bool:
    # 文字列を比較するときは、タイミング攻撃を防ぐために　 compare_digest を使う
    return password is not None and secrets.compare_digest(
        password.encode(), ADMIN_PASSWORD.encode()
    )


# login_failures テーブルで、講師画面の失敗を数えるための名前
# # （メールアドレスの形ではないので、お客様の記録とは重ならない）
ADMIN_LOCK_KEY = "admin"


def require_admin(password: str | None) -> None:
    # 講師のパスワードを確かめる。続けて間違えたら、しばらく受け付けない
    if password is None:
        raise HTTPException(status_code=401, detail="パスワードが違います")
    with get_conn() as conn:
        if is_login_locked(conn, ADMIN_LOCK_KEY):
            raise HTTPException(status_code=429, detail="試行回数が上限に達しました。しばらくしてからお試しください",)
    if not is_admin(password):
        # with の中で raise すると記録が取り消されるので、with を抜けてから raise する
        with get_conn() as conn:
            record_login_failure(conn, ADMIN_LOCK_KEY)
        raise HTTPException(status_code=401, detail="パスワードが違います")
    with get_conn() as conn:
        # 正しいパスワードなら、失敗の記録を消す
        conn.execute("DELETE FROM login_failures WHERE email = %s", (ADMIN_LOCK_KEY,))


@app.post("/reservations", status_code=201)
def create_reservation(data: ReservationCreate, user: dict =
Depends(get_current_user)):
    try: 
        with get_conn() as conn:
            row = conn.execute(
                """
                INSERT INTO reservations (user_id, instructor, date, time)
                VALUES (%s, %s, %s, %s)
                RETURNING id, instructor, date::text, time
                """,
                (user["id"], data.instructor, data.date, data.time),
            ).fetchone()
    except psycopg.errors.UniqueViolation as e:
        # どちらの制約に違反したかで、メッセージを変える
        if e.diag.constraint_name == "reservations_user_time_unique":
            raise HTTPException(status_code=409, detail="同じ日時に、すでに別の予約があります")
        raise HTTPException(status_code=409, detail="この枠はすでに予約済みです")

    return {**row, "name": user["name"]}


@app.delete("/reservations/{reservation_id}")
def cancel_reservation(
    reservation_id: int, 
    x_admin_password: str | None = Header(default=None),
    user: dict | None = Depends(get_optional_user),
):
    if x_admin_password is not None:
        require_admin(x_admin_password)
    with get_conn() as conn:
        if x_admin_password is not None:
            # 講師は全件キャンセルできる
            cur = conn.execute(
                "DELETE FROM reservations WHERE id = %s",
                (reservation_id,),
            )
        elif user is not None:
            # 予約者は、自分の予約だけキャンセルできる
            row = conn.execute(
                "SELECT date::text, time FROM reservations WHERE id = %s AND user_id = %s",
                (reservation_id, user["id"]),
            ).fetchone()
            if row is not None and has_started(row["date"], row["time"]):
                raise HTTPException(status_code=409, detail="開始時刻を過ぎた予約はキャンセルできません")
            cur = conn.execute(
                "DELETE FROM reservations WHERE id = %s AND user_id = %s",
                (reservation_id, user["id"]),
            )
        else:
            raise HTTPException(status_code=401, detail="ログインしてください")

        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="予約が見つかりません")

    return {"message": "キャンセルしました"}


@app.get("/reservations")
def list_reservations(user: dict = Depends(get_current_user)):
    # ログイン中のユーザーの予約だけを返す
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT reservations.id, users.name, reservations.instructor,          reservations.date::text, reservations.time
            FROM reservations
            JOIN users ON users.id = reservations.user_id
            WHERE reservations.user_id = %s
            ORDER BY reservations.date, reservations.time
            """,
            (user["id"],),
        ).fetchall()
        # 開始時刻を過ぎた予約は、画面で受講履歴として表示する
        return[{**r, "is_past": has_started(r["date"], r["time"])} for r in rows]


@app.get("/admin")
def admin_page():
    return FileResponse(BASE_DIR / "admin.html")


@app.get("/admin/reservations")
def admin_list_reservations(x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT reservations.id, reservations.user_id, users.name, users.email,
            reservations.instructor, reservations.date::text, reservations.time
            FROM reservations
            JOIN users ON users.id = reservations.user_id
            ORDER BY reservations.date, reservations.time
            """
        ).fetchall()
    return [{**r, "is_past": has_started(r["date"], r["time"])} for r in rows]


@app.get("/my-reservations")
def my_reservations_page():
    return FileResponse(BASE_DIR / "my-reservations.html")

@app.get("/login")
def login_page():
    return FileResponse(BASE_DIR / "login.html")

@app.get("/signup")
def signup_page():
    return FileResponse(BASE_DIR / "signup.html")


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")


TIME_SLOTS = [
    "09:00", "10:00", "11:00", "12:00", "13:00", "14:00",
    "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", 
]


@app.get("/availability")
def get_availability(instructor: str, month: str):
    # month は "YYYY-MM" 形式を想定
    try:
        first_day = datetime.date.fromisoformat(f"{month}-01")
    except ValueError:
        raise HTTPException(status_code=422, detail="月は YYYY-MM 形式で指定してください")
    if "\x00" in instructor:
        raise HTTPException(status_code=422, detail="使えない文字が含まれています")
    year, mon = first_day.year, first_day.month
    last_day = calendar.monthrange(year, mon)[1]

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


# 講師画面のパスワード(本番では環境変数で必ず変更する)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin-dev")