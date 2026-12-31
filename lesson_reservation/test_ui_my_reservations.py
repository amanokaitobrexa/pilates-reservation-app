from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import Browser, Page, expect

from db import DATABASE_URL, get_conn

URL = "http://127.0.0.1:8000"

JST_TODAY = datetime.now(timezone(timedelta(hours=9))).date()
DATE_1 = (JST_TODAY + timedelta(days=30)).isoformat()
DATE_2 = (JST_TODAY + timedelta(days=31)).isoformat()

USER = {
    "name": "一覧次郎",
    "email": "ui-my@example.com",
    "password": "pilates-2026",
    "purposes": [{"purpose": "refresh"}],
}
OTHER_USER = {
    "name": "他人次郎",
    "email": "ui-other@example.com",
    "password": "pilates-2026",
    "purposes": [{"purpose": "posture"}],
}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "timezone_id": "Asia/Tokyo"}


@pytest.fixture(autouse=True)
def reset_db():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with get_conn() as conn:
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations, login_failures RESTART IDENTITY CASCADE")


def login_as(page: Page, user=USER):
    page.request.post(f"{URL}/signup", data=user)
    page.request.post(f"{URL}/login", data={"email": user["email"], "password": user["password"]})


def reserve(page: Page, date=DATE_1, time="10:00"):
    # 画面を使わずに API で予約する
    res = page.request.post(f"{URL}/reservations", data={"instructor": "Ichikawa", "date": date, "time": time})
    assert res.status == 201


def test_logged_out_goes_to_login_and_back(page: Page):
    page.request.post(f"{URL}/signup", data=USER)
    page.goto(f"{URL}/my-reservations")
    expect(page).to_have_url(f"{URL}/login?next=%2Fmy-reservations")

    page.fill("#email", USER["email"])
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    expect(page).to_have_url(f"{URL}/my-reservations")


def test_shows_empty_state(page: Page):
    login_as(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator("#list li")).to_have_count(0)


def test_shows_my_reservations_in_date_order(page: Page):
    login_as(page)
    reserve(page, date=DATE_2, time="11:00")
    reserve(page, date=DATE_1, time="10:00")
    page.goto(f"{URL}/my-reservations")

    rows = page.locator("#list li")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text(f"{DATE_1} 10:00")
    expect(rows.nth(1)).to_contain_text(f"{DATE_2} 11:00")
    expect(rows.nth(0)).to_contain_text("担当：Ichikawa")
    expect(page.locator("#empty")).to_be_hidden()


def test_does_not_show_other_users_reservations(page: Page, browser: Browser):
    other = browser.new_context(timezone_id="Asia/Tokyo")
    other_page = other.new_page()
    login_as(other_page, OTHER_USER)
    reserve(other_page)
    other.close()

    login_as(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#empty")).to_be_visible()


def test_cancel_removes_reservation(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")

    page.locator("#list li", has_text=DATE_1).get_by_role("button", name="キャンセル").click()
    expect(page.locator("#message")).to_have_text("キャンセルしました")
    expect(page.locator("#list li")).to_have_count(0)
    expect(page.locator("#empty")).to_be_visible()

    # 再読み込みしても戻ってこない(DB から消えている)
    page.reload()
    expect(page.locator("#empty")).to_be_visible()


def test_cancel_dismiss_keeps_reservation(page: Page):
    page.on("dialog", lambda dialog: dialog.dismiss())
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")

    page.locator("#list li", has_text=DATE_1).get_by_role("button", name="キャンセル").click()
    expect(page.locator("#list li")).to_have_count(1)


def test_menu_link_opens_my_reservations(page: Page):
    login_as(page)
    reserve(page)
    page.goto(URL)
    page.locator("#account-button").click()
    page.get_by_role("link", name="予約しているレッスン").click()
    expect(page).to_have_url(f"{URL}/my-reservations")
    expect(page.locator("#list li")).to_have_count(1)


def test_back_after_logout_does_not_show_reservations(page: Page):
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#list li")).to_have_count(1)

    page.get_by_role("link", name="予約ページへ戻る").click()
    page.locator("#account-button").click()
    page.get_by_role("button", name="ログアウト").click()
    expect(page.locator("#message")).to_have_text("ログアウトしました")

    # ブラウザの「戻る」を押しても、前の一覧は見えず、ログイン画面に戻る
    page.go_back()
    expect(page).to_have_url(f"{URL}/login?next=%2Fmy-reservations")


def test_restored_page_does_not_show_reservations_after_logout(page: Page):
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#list li")).to_have_count(1)

    # ブラウザが画面を保存するときの動きを再現する。保存する前に、一覧を消す
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true }))")
    expect(page.locator("#list li")).to_have_count(0)

    # ログアウトしてから、保存した画面に戻ると、ログイン画面に移る
    page.request.post(f"{URL}/logout")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true }))")
    expect(page).to_have_url(f"{URL}/login?next=%2Fmy-reservations")


def test_restored_page_shows_reservations_while_logged_in(page: Page):
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#list li")).to_have_count(1)
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true }))")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true }))")
    # ログインしたままなら、一覧をもう一度読み込んで表示する
    expect(page.locator("#list li")).to_have_count(1)


def add_past_reservation(days_ago):
    # 過去の予約は API では作れないので、DB に直接入れる
    day = (JST_TODAY - timedelta(days=days_ago)).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reservations (user_id, instructor, date, time)
            SELECT id, 'Ichikawa', %s, '10:00' FROM users WHERE email = %s
            """, 
            (day, USER["email"]),
        )
    return day


def test_past_reservations_are_shown_as_history(page: Page):
    login_as(page)
    older = add_past_reservation(days_ago=2)
    newer = add_past_reservation(days_ago=1)
    reserve(page)
    page.goto(f"{URL}/my-reservations")

    # これからの予約だけが、上の一覧に出る
    expect(page.locator("#list li")).to_have_count(1)
    expect(page.locator("#list li")).to_contain_text(DATE_1)

    # 過ぎた予約は、新しい順で受講履歴に出て、キャンセルボタンは出ない
    rows = page.locator("#history-list li")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text(newer)
    expect(rows.nth(1)).to_contain_text(older)
    expect(rows.get_by_role("button")).to_have_count(0)


def test_history_is_hidden_when_empty(page: Page):
    login_as(page)
    reserve(page)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#list li")).to_have_count(1)
    expect(page.locator("#history")).to_be_hidden()


def test_history_is_cleared_when_leaving_page(page: Page):
    login_as(page)
    add_past_reservation(days_ago=1)
    page.goto(f"{URL}/my-reservations")
    expect(page.locator("#history-list li")).to_have_count(1)
    expect(page.locator("#empty")).to_be_visible()

    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true }))")
    expect(page.locator("#history-list li")).to_have_count(0)