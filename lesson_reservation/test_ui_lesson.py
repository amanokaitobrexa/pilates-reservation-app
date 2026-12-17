import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from playwright.sync_api import Browser, Page, expect

URL = "http://127.0.0.1:8000"

# アプリと同じく日本時間の「今日」を基準にする(CIは UTC で動くため)
JST_TODAY = datetime.now(timezone(timedelta(hours=9))).date()
DATE_1 = (JST_TODAY + timedelta(days=30)).isoformat()
DATE_2 = (JST_TODAY + timedelta(days=31)).isoformat()
TODAY = JST_TODAY.isoformat()

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin-dev")
ADMIN_HEADERS = {"X-Admin-Password": ADMIN_PASSWORD}


def clear_all_reservations():
    res = httpx.get(f"{URL}/admin/reservations", headers=ADMIN_HEADERS)
    for r in res.json():
        httpx.delete(f"{URL}/reservations/{r['id']}", headers=ADMIN_HEADERS)


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    # ブラウザ側のカレンダーも日本時間で表示させる
    return {**browser_context_args, "timezone_id": "Asia/Tokyo"}


@pytest.fixture(autouse=True)
def cleanup_reserbations():
    clear_all_reservations()
    yield
    clear_all_reservations()


def test_reserve_duplicate_and_cancel(page: Page):
    # confirm（「キャンセルしますか？」）が出たら自動でOKを押す設定
    page.on("dialog", lambda dialog: dialog.accept())

    page.goto(URL)

    # 1. 予約を登録する
    page.fill("#name", "プレイライ太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("予約しました")
    expect(page.locator("#list")).to_contain_text("プレイライ太郎")
  
    # 2. 同じ担当者・日時で重複エラーが出ることを確認
    page.fill("#name", "プレイライ次郎")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("この枠はすでに予約済みです")

    # 3. キャンセルボタンを押すと一覧から消えることを確認
    row = page.locator("#list li", has_text="プレイライ太郎")
    row.get_by_role("button", name="キャンセル").click()

    expect(page.locator("#message")).to_have_text("キャンセルしました")
    expect(page.locator("#list")).not_to_contain_text("プレイライ太郎")

def test_name_is_shown_as_text_not_html(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(URL)

    page.fill("#name", "<b>危険テスト</b>")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_2)
    page.fill("#time", "11:00")
    page.get_by_role("button", name="予約する").click()

    row = page.locator("#list li", has_text="危険テスト")
    # HTML として解釈されず、文字としてそのまま表示されること
    expect(row.locator("b")).to_have_count(0)
    expect(row).to_contain_text("<b>危険テスト</b>")


def test_past_date_shows_create_error(page: Page):
    page.goto(URL)

    yesterday = (JST_TODAY - timedelta(days=1)).isoformat()
    page.fill("#name", "テスト太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", yesterday)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("過去の日付は予約できません")


def test_reservation_persists_after_reload(page: Page):
    page.goto(URL)

    page.fill("#name", "永続化テスト")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#list")).to_contain_text("永続化テスト")

    # ページを再読み込みしても DB から再取得して表示されること
    page.reload()
    expect(page.locator("#list")).to_contain_text("永続化テスト")


def test_cancel_dismiss_keeps_reservation(page: Page):
    # confirm ダイアログで「キャンセル」を押す設定
    page.on("dialog", lambda dialog: dialog.dismiss())
    page.goto(URL)

    page.fill("#name", "キャンセル太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    row = page.locator("#list li", has_text="キャンセル太郎")
    row.get_by_role("button", name="キャンセル").click()

    # 削除されずに一覧に残っていること
    expect(page.locator("#list")).to_contain_text("キャンセル太郎")
    
def test_empty_state_toggles_with_reservations(page: Page):
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(URL)

    # 最初は予約0件なので「現在。予約はありません」が表示されていること
    page.fill("#name", "空状態テスト")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#list")).to_contain_text("空状態テスト")
    expect(page.locator("#empty")).to_be_hidden()

    # キャンセルして0件に戻ると再び表示されること
    row = page.locator("#list li", has_text="空状態テスト")
    row.get_by_role("button", name="キャンセル").click()

    expect(page.locator("#empty")).to_be_visible()


def test_invalid_time_shows_error_message(page: Page):
    page.goto(URL)

    page.fill("#name", "時刻エラーテスト")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "25:00")
    page.get_by_role("button", name="予約する").click()

    # サーバーの 422 エラーが、画面向けの日本語メッセージに変換されて表示されること
    expect(page.locator("#message")).to_have_text("時刻の入力形式を確認してください")
    # エラー用のスタイル（error クラス）が付いていること
    expect(page.locator("#message")).to_have_class("error")
    # 予約は作られず、一覧は空のままであること
    expect(page.locator("#empty")).to_be_visible()


def test_calendar_day_click_shows_slots(page: Page):
    page.goto(URL)

    page.locator(f'.cal-day[data-date="{TODAY}"]').click()

    expect(page.locator("#slot-title")).to_contain_text(TODAY)
    expect(page.locator("#slot-list .slot-btn")).to_have_count(12)


def test_calendar_slot_click_autofills_form(page: Page):
    page.goto(URL)

    page.locator(f'.cal-day[data-date="{TODAY}"]').click()
    page.locator("#slot-list .slot-btn", has_text="10:00").click()

    expect(page.locator("#instructor")).to_have_value("Ichikawa")
    expect(page.locator("#date")).to_have_value(TODAY)
    expect(page.locator("#time")).to_have_value("10:00")
    expect(page.locator("#name")).to_be_focused()


def test_booked_slot_is_disabled_in_calendar(page: Page):
    page.goto(URL)

    page.fill("#name", "カレンダー太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", TODAY)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#message")).to_have_text("予約しました")

    page.locator(f'.cal-day[data-date="{TODAY}"]').click()

    expect(page.locator("#slot-list .slot-btn", has_text="10:00")).to_be_disabled()
    expect(page.locator("#slot-list .slot-btn", has_text="11:00")).to_be_enabled()


def test_list_instructor_dropdown_10_options(page: Page):
    page.goto(URL)

    expect(page.locator("#cal-instructor option")).to_have_count(10)
    expect(page.locator("#instructor option")).to_have_count(10)


def test_other_browser_cannot_see_my_reservation(page: Page, browser: Browser):
    page.goto(URL)
    page.fill("#name", "自分だけ太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#list")).to_contain_text("自分だけ太郎")

    # 別のブラウザ(保存領域が別)で開くと、予約は見えない
    other = browser.new_context(timezone_id="Asia/Tokyo")
    other_page = other.new_page()
    other_page.goto(URL)
    expect(other_page.locator("#list li")).to_have_count(0)
    other.close()


def test_admin_page_shows_all_reservations(page: Page, browser: Browser):
    page.goto(URL)
    page.fill("#name", "講師に見える太郎")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#list")).to_contain_text("講師に見える太郎")

    other = browser.new_context(timezone_id="Asia/Tokyo")
    admin = other.new_page()
    admin.goto(f"{URL}/admin")
    admin.fill("#password", ADMIN_PASSWORD)
    admin.get_by_role("button", name="表示する").click()
    expect(admin.locator("#rows")).to_contain_text("講師に見える太郎")
    other.close()


def test_admin_cancel_removes_from_customer_list(page: Page, browser: Browser):
    page.goto(URL)
    page.fill("#name", "講師がキャンセル")
    page.select_option("#instructor", "Ichikawa")
    page.fill("#date", DATE_1)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()
    expect(page.locator("#list")).to_contain_text("講師がキャンセル")

    # 講師画面からキャンセルする
    other = browser.new_context(timezone_id="Asia/Tokyo")
    admin = other.new_page()
    admin.on("dialog", lambda dialog: dialog.accept())
    admin.goto(f"{URL}/admin")
    admin.fill("#password", ADMIN_PASSWORD)
    admin.get_by_role("button", name="表示する").click()
    expect(admin.locator("#rows")).to_contain_text("講師がキャンセル")
    admin.locator("#rows tr", has_text="講師がキャンセル").get_by_role("button", name="キャンセル").click()
    expect(admin.locator("#message")).to_contain_text("キャンセルしました")
    other.close()

    # 予約者の画面を再読み込みすると、一覧から消えている
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(page.locator("#list")).not_to_contain_text("講師がキャンセル")