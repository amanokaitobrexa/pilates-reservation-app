from datetime import date, timedelta

import httpx
import pytest
from playwright.sync_api import Page, expect

URL = "http://127.0.0.1:8000"
DATE_1 = (date.today() + timedelta(days=30)).isoformat()
DATE_2 = (date.today() + timedelta(days=31)).isoformat()



def clear_all_reservations():
    res = httpx.get(f"{URL}/reservations")
    for r in res.json():
        httpx.delete(f"{URL}/reservations/{r['id']}")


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
    page.fill("#instructor", "インストラク太郎")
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
    page.fill("#instructor", "佐藤")
    page.fill("#date", DATE_2)
    page.fill("#time", "11:00")
    page.get_by_role("button", name="予約する").click()

    row = page.locator("#list li", has_text="危険テスト")
    # HTML として解釈されず、文字としてそのまま表示されること
    expect(row.locator("b")).to_have_count(0)
    expect(row).to_contain_text("<b>危険テスト</b>")


def test_past_date_shows_create_error(page: Page):
    page.goto(URL)

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    page.fill("#name", "テスト太郎")
    page.fill("#instructor", "佐藤")
    page.fill("#date", yesterday)
    page.fill("#time", "10:00")
    page.get_by_role("button", name="予約する").click()

    expect(page.locator("#message")).to_have_text("過去の日付は予約できません")

