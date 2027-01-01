import os
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import Browser, Page, expect

from db import DATABASE_URL, get_conn

URL = "http://127.0.0.1:8000"

# アプリと同じく日本時間の「今日」を基準にする(CIは UTC で動くため)
JST_TODAY = datetime.now(timezone(timedelta(hours=9))).date()
DATE_1 = (JST_TODAY + timedelta(days=30)).isoformat()
TODAY = JST_TODAY.isoformat()

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin-dev")

USER = {
    "name": "予約一郎",
    "email": "ui-lesson@example.com",
    "password": "pilates-2026",
    "purposes": [{"purpose": "refresh"}],
}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    # ブラウザ側のカレンダーも日本時間で表示させる
    return {**browser_context_args, "timezone_id": "Asia/Tokyo"}


@pytest.fixture(autouse=True)
def reset_db():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with get_conn() as conn:
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations, login_failures RESTART IDENTITY CASCADE")


def login_as(page: Page, user=USER):
    # 画面を使わずに API で登録・ログインする(Cookie はブラウザと共有される)
    page.request.post(f"{URL}/signup", data=user)
    page.request.post(f"{URL}/login", data={"email": user["email"], "password": user["password"]})


def fill_reservation(page: Page, date=DATE_1, time="10:00"):
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", date)
    page.select_option("#time", time)


def set_browser_time(page: Page, time: str):
    # ブラウザの「今」を DATE_1 の指定時刻に固定する（実行する時間帯で結果が変わらないように）
    page.clock.set_fixed_time(datetime.fromisoformat(f"{DATE_1}T{time}+09:00"))


# ---- ログイン状態の表示 ----

def test_logged_out_shows_login_button_and_calendar(page: Page):
    page.goto(URL)
    expect(page.locator("#login-button")).to_be_visible()
    expect(page.locator("#account-button")).to_be_hidden()
    # ログインしていなくても、カレンダーは見られる
    expect(page.locator(f'.cal-day[data-date="{TODAY}"]')).to_be_visible()

    
def test_logged_in_shows_account_icon(page: Page):
    login_as(page)
    page.goto(URL)
    expect(page.locator("#account-button")).to_have_text("予")
    expect(page.locator("#login-button")).to_be_hidden()


def test_account_menu_opens_on_same_page(page: Page):
    login_as(page)
    page.goto(URL)
    expect(page.locator("#account-menu")).to_be_hidden()
    page.locator("#account-button").click()
    expect(page.locator("#account-menu")).to_be_visible()
    expect(page.locator("#account-name")).to_have_text("予約一郎 さん")
    expect(page.get_by_role("link", name="予約しているレッスン")).to_have_attribute("href", "/my-reservations")
    # ページは移動しない
    expect(page).to_have_url(f"{URL}/")


def test_account_menu_closes_on_outside_click(page: Page):
    login_as(page)
    page.goto(URL)
    page.locator("#account-button").click()
    expect(page.locator("#account-menu")).to_be_visible()
    page.locator("h1").click()
    expect(page.locator("#account-menu")).to_be_hidden()


def test_logout_stays_on_page_and_shows_login_button(page: Page):
    login_as(page)
    page.goto(URL)
    page.locator("#account-button").click()
    page.get_by_role("button", name="ログアウト").click()
    expect(page).to_have_url(f"{URL}/")
    expect(page.locator("#login-button")).to_be_visible()
    expect(page.locator("#account-button")).to_be_hidden()
    assert page.request.get(f"{URL}/me").status == 401


def test_account_name_is_shown_as_text_not_html(page: Page):
    login_as(page, {**USER, "name": "<b>危険テスト</b>"})
    page.goto(URL)
    page.locator("#account-button").click()
    # HTML として解釈されず、文字としてそのまま表示されること
    expect(page.locator("#account-name b")).to_have_count(0)
    expect(page.locator("#account-name")).to_have_text("<b>危険テスト</b> さん")


# ---- 予約 ----


def test_reserve_without_login_goes_to_login_and_back(page: Page):
    page.request.post(f"{URL}/signup", data=USER)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()
    expect(page).to_have_url(f"{URL}/login?next=%2F")

    page.fill("#email", USER["email"])
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    expect(page).to_have_url(f"{URL}/")
    expect(page.locator("#account-button")).to_be_visible()


def test_reserve_and_duplicate(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    login_as(page)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("予約しました")

    # 同じ担当者・日時はもう予約できない
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("この枠はすでに予約済みです")


def test_confirm_dialog_shows_details_and_reserves(page: Page):
    messages = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()

    page.on("dialog", accept)
    login_as(page)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("予約しました")
    # 確認と完了のダイアログに、予約する内容が表示されていること
    assert messages == [f"{DATE_1} 10:00 (担当：Ichikawa)\nこの内容で予約を確定しますか？", f"予約が完了しました\n{DATE_1} 10:00 (担当：Ichikawa)",
    ]


def test_failed_reservation_does_not_show_complete_dialog(page: Page):
    messages = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()

    page.on("dialog", accept)
    login_as(page)
    # 先に同じ枠を予約しておき、画面からの予約を失敗させる
    page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": "10:00"})
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("この枠はすでに予約済みです")
    # 出るのは確認のダイアログだけで、完了のダイアログは出ない
    assert len(messages) == 1


def test_confirm_dialog_dismiss_does_not_reserve(page: Page):
    page.on("dialog", lambda dialog: dialog.dismiss())
    login_as(page)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()

    # メッセージは出ず、予約も作られていないこと
    expect(page.locator("#message")).to_be_empty()
    assert page.request.get(f"{URL}/reservations").json() == []
    
def test_past_date_shows_create_error(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    login_as(page)
    page.goto(URL)
    yesterday = (JST_TODAY - timedelta(days=1)).isoformat()
    fill_reservation(page, date=yesterday)
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("過去の日付は予約できません")

    
    # エラー用のスタイル (error クラス) がついていること
    expect(page.locator("#message")).to_have_class("error")


def test_time_dropdown_has_12_slots(page: Page):
    page.goto(URL)
    options = page.locator("#time option")
    expect(options).to_have_count(12)
    expect(options.first).to_have_text("09:00")
    expect(options.last).to_have_text("20:00")


# ---- カレンダー ----

def test_calendar_day_click_shows_slots(page: Page):
    page.goto(URL)
    page.locator(f'.cal-day[data-date="{TODAY}"]').click()
    expect(page.locator("#slot-title")).to_contain_text(TODAY)
    expect(page.locator("#slot-list .slot-btn")).to_have_count(12)
    

def test_calendar_slot_click_autofills_form(page: Page):
    set_browser_time(page, "08:00")
    page.goto(URL)
    page.locator(f'.cal-day[data-date="{DATE_1}"]').click()
    page.locator("#slot-list .slot-btn", has_text="10:00").click()
    expect(page.locator("#instructor")).to_have_value("Ichikawa")
    expect(page.locator("#date")).to_have_value(DATE_1)
    expect(page.locator("#time")).to_have_value("10:00")
    # すぐに「予約する」を押せるように、ボタンにフォーカスが写る
    expect(page.get_by_role("button", name="予約する")).to_be_focused()


def test_booked_slot_is_disabled_in_calendar(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    set_browser_time(page, "08:00")
    login_as(page)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("予約しました")

    page.locator(f'.cal-day[data-date="{DATE_1}"]').click()
    expect(page.locator("#slot-list .slot-btn", has_text="10:00")).to_be_disabled()
    expect(page.locator("#slot-list .slot-btn", has_text="11:00")).to_be_enabled()


def test_started_slot_is_disabled_in_calendar(page: Page):
    set_browser_time(page, "10:00")
    page.goto(URL)
    page.locator(f'.cal-day[data-date="{DATE_1}"]').click()
    # ちょうど 10:00 なら 10:00 の枠は選べず、11:00 の枠は選べる
    expect(page.locator("#slot-list .slot-btn", has_text="10:00")).to_be_disabled()
    expect(page.locator("#slot-list .slot-btn", has_text="11:00")).to_be_enabled()


def test_list_instructor_dropdown_10_options(page: Page):
    page.goto(URL)
    expect(page.locator("#cal-instructor option")).to_have_count(10)
    expect(page.locator("#instructor option")).to_have_count(10)
 

@pytest.mark.parametrize("changed, other", [("#cal-instructor", "#instructor"), ("#instructor", "#cal-instructor")])
def test_calendar_and_form_use_same_instructor(page: Page, changed, other):
    page.goto(URL)
    expect(page.locator("#instructor option")).to_have_count(10)
    page.select_option(changed, "Miki")
    # 片方を変えたら、もう片方とカレンダーの空き状況も Miki に変わる
    expect(page.locator(other)).to_have_value("Miki")
    page.locator(f'.cal-day[data-date="{TODAY}"]').click()
    expect(page.locator("#slot-title")).to_contain_text("担当：Miki")


# ---- 講師画面 ----

def test_admin_page_shows_reservation_with_account_name(page: Page, browser: Browser):
    page.on("dialog", lambda dialog: dialog.accept())
    login_as(page)
    page.goto(URL)
    fill_reservation(page)
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("予約しました")

    other = browser.new_context(timezone_id="Asia/Tokyo")
    admin = other.new_page()
    admin.goto(f"{URL}/admin")
    admin.fill("#password", ADMIN_PASSWORD)
    admin.get_by_role("button", name="表示する").click()
    expect(admin.locator("#rows")).to_contain_text("予約一郎")
    other.close()


def test_admin_page_groups_reservations_by_customer(page: Page):
    # 名前が同じでも、アカウントが違えば別の人としてまとめる
    same_name = {**USER, "email": "ui-lesson-2@example.com"}
    login_as(page)
    for time in ["10:00", "12:00"]:
        page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": time})
    login_as(page, same_name)
    page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": "11:00"})

    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    page.get_by_role("button", name="予約者ごと").click()

    customers = page.locator(".customer")
    expect(customers).to_have_count(2)
    expect(customers.nth(0)).to_contain_text("予約一郎 さん (2件)")
    expect(customers.nth(0)).to_contain_text("ui-lesson@example.com")
    
    expect(customers.nth(0).locator("tbody tr")).to_have_count(2)
    expect(customers.nth(1)).to_contain_text("予約一郎 さん (1件)")
    expect(customers.nth(1)).to_contain_text("ui-lesson-2@example.com")

def test_admin_can_cancel_in_customer_view(page: Page):
    login_as(page)
    page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": "10:00"})
    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    page.get_by_role("button", name="予約者ごと").click()

    page.on("dialog", lambda dialog: dialog.accept())
    page.locator(".customer").get_by_role("button", name="キャンセル").click()
    expect(page.locator("#message")).to_have_text("キャンセルしました")
    # キャンセルしても「予約者ごと」の表示のまま、予約だけが消える
    expect(page.locator(".customer")).to_have_count(0)
    expect(page.locator("#empty")).to_be_visible()


def test_admin_page_groups_reservations_by_instructor(page: Page):
    login_as(page)
    # プルダウンでは Ninomiya が Miki より先。名前順や予約の早い順とは、逆になる組み合わせにする
    for instructor, time in [("Miki", "10:00"), ("Ninomiya", "11:00"), ("Miki", "12:00")]:
        page.request.post(f"{URL}/reservations", data={"instructor": instructor, "date": DATE_1, "time": time})

    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    page.get_by_role("button", name="講師ごと").click()

    instructors = page.locator(".instructor")
    # 予約のある講師だけが、予約画面のプルダウンと同じ順に並ぶ
    expect(instructors.locator("h2")).to_have_text(["Ninomiya (1件)", "Miki (2件)"])
    expect(instructors.nth(1).locator("tbody tr")).to_have_count(2)
    expect(instructors.nth(1)).to_contain_text("予約一郎")
    # 他の表示は隠れている
    expect(page.locator("#date-view")).to_be_hidden()
    expect(page.locator("#customer-view")).to_be_hidden()


@pytest.mark.parametrize("view", ["date", "customer", "instructor"])
def test_admin_page_is_readable_on_narrow_screen(page: Page, view):
    # 名前が一番長い（20文字）場合で確認する
    login_as(page, {**USER, "name": "あ" * 20})
    res = page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": "10:00"})
    assert res.status == 201

    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    page.click(f"#view-{view}")

    # 文字が縦に並ぶと、ボタンの高さが大きくなる
    button = page.get_by_role("button", name="キャンセル")
    expect(button).to_have_count(1)
    assert button.bounding_box()["height"] < 50
    # 画面が横にはみ出さない
    assert page.evaluate("document.documentElement.scrollWidth") <= 375


@pytest.mark.parametrize("name", ["葵", "あ" * 20])
def test_admin_date_view_puts_name_and_cancel_on_second_line(page: Page, name):
    login_as(page, {**USER, "name": name})
    res = page.request.post(f"{URL}/reservations", data={"instructor": "Miki", "date": DATE_1, "time": "10:00"})
    assert res.status == 201

    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()

    cells = page.locator("#rows tr td")
    expect(cells).to_have_count(5)
    date_box = cells.nth(0).bounding_box()
    # 名前とキャンセルは、日付の下の段にある
    for i in (3, 4):
        assert cells.nth(i).bounding_box()["y"] >= date_box["y"] + date_box["height"]


def test_admin_page_shows_error_and_lock_message(page: Page):
    login_as(page)
    res = page.request.post(f"{URL}/reservations", data={"instructor": "Miki", "date": DATE_1, "time": "10:00"})
    assert res.status == 201

    page.goto(f"{URL}/admin")
    page.fill("#password", "wrong-password")
    page.get_by_role("button", name="表示する").click()
    expect(page.locator("#message")).to_have_text("パスワードが違います")
    expect(page.locator("#rows tr")).to_have_count(0)

    # 画面で 1 回失敗したので、残りの 4 回は API で失敗させる
    for _ in range(4):
        page.request.get(f"{URL}/admin/reservations", headers={"X-Admin-Password": "wrong-password"})
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    expect(page.locator("#message")).to_have_text("試行回数が上限に達しました。しばらくしてからお試しください")
    expect(page.locator("#rows tr")).to_have_count(0)


@pytest.mark.parametrize("view", ["date","customer","instructor"])
def test_admin_page_shows_name_as_text_not_html(page: Page, view):
    login_as(page, {**USER, "name": "<b>危険テスト</b>"})
    res = page.request.post(f"{URL}/reservations", data={"instructor": "Miki", "date": DATE_1, "time": "10:00"})
    assert res.status == 201

    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()
    page.click(f"#view-{view}")

    # HTML として解釈されず、文字としてそのまま表示されること
    area = page.locator(f"#{view}-view")
    expect(area).to_contain_text("<b>危険テスト</b>")
    expect(area.locator("b")).to_have_count(0)


# ---- 講師画面の受講履歴 ----

def add_past_reservation(days_ago, instructor="Ichikawa"):
    # 過去の予約は API では作れないので、DB に直接入れる
    day = (JST_TODAY - timedelta(days=days_ago)).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reservations (user_id, instructor, date, time)
            SELECT id, %s, %s, '10:00' FROM users WHERE email = %s
            """,
            (instructor, day, USER["email"]),
        )
    return day


def open_admin(page: Page):
    page.goto(f"{URL}/admin")
    page.fill("#password", ADMIN_PASSWORD)
    page.get_by_role("button", name="表示する").click()


def test_admin_page_separates_upcoming_and_history(page: Page):
    login_as(page)
    older = add_past_reservation(days_ago=2)
    newer = add_past_reservation(days_ago=1)
    page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": DATE_1, "time": "10:00"})
    open_admin(page)

    # 最初は、これからの予約だけが出る
    rows = page.locator("#rows tr")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text(DATE_1)
    expect(rows.get_by_role("button")).to_have_text("キャンセル")

    # 受講履歴は新しい順で、ボタンの名前も変わる
    page.get_by_role("button", name="受講履歴").click()
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text(newer)
    expect(rows.nth(1)).to_contain_text(older)
    expect(rows.get_by_role("button")).to_have_text(["記録を削除", "記録を削除"])


def test_admin_counts_do_not_mix_upcoming_and_history(page: Page):
    login_as(page)
    add_past_reservation(days_ago=1, instructor="Miki")
    add_past_reservation(days_ago=2, instructor="Miki")
    page.request.post(f"{URL}/reservations", data={"instructor": "Miki", "date": DATE_1, "time": "10:00"})
    open_admin(page)

    page.get_by_role("button", name="講師ごと").click()
    expect(page.locator(".instructor h2")).to_have_text(["Miki (1件)"])
    # 期間を切り替えても、「講師ごと」の表示のまま、件数が変わる
    page.get_by_role("button", name="受講履歴").click()
    expect(page.locator(".instructor h2")).to_have_text(["Miki (2件)"])


def test_admin_can_delete_history_record(page: Page):
    login_as(page)
    add_past_reservation(days_ago=1)
    open_admin(page)
    expect(page.locator("#empty")).to_have_text("予約はありません")
    page.get_by_role("button", name="受講履歴").click()

    page.on("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="記録を削除").click()
    expect(page.locator("#message")).to_have_text("記録を削除しました")
    # 削除しても受講履歴の表示のまま、記録だけが消える
    expect(page.locator("#rows tr")).to_have_count(0)
    expect(page.locator("#empty")).to_have_text("受講履歴はありません")