from playwright.sync_api import Page, expect

URL = "http://127.0.0.1:8000/"


def test_reserve_duplicate_and_cancel(page: Page):
    # confirm（「キャンセルしますか？」）が出たら自動でOKを押す設定
    page.on("dialog", lambda dialog: dialog.accept())

    page.goto(URL)

    # 1. 予約を登録する
    page.fill("#name", "プレイライ太郎")
    page.fill("#instructor", "インストラク太郎")
    page.fill("#date", "2026-12-12")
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
    row.page.get_by_role("button", name="キャンセル").click()

    expect(page.locator("#message")).to_have_text("キャンセルしました")
    expect(page.locator("#list")).not_to_contain_text("プレイライ太郎")



