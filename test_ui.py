from playwright.sync_api import Page, expect


def test_add_todo(page: Page):
    page.goto("https://demo.playwright.dev/todomvc/")

    page.get_by_placeholder("What needs to be done?").fill("牛乳を買う")
    page.keyboard.press("Enter")

    expect(page.get_by_test_id("todo-title")).to_have_text("牛乳を買う")


def test_complete_todo(page: Page):
    page.goto("https://demo.playwright.dev/todomvc/")

    input_box = page.get_by_placeholder("What needs to be done?")
    input_box.fill("牛乳を買う")
    input_box.press("Enter")
    input_box.fill("パンを買う")
    input_box.press("Enter")

    # 2件追加されたことを確認
    expect(page.get_by_test_id("todo-title")).to_have_count(2)

    # 1件目のチェックボックスを押して完了にする
    page.get_by_role("checkbox", name="Toggle Todo").first.check()

    # 完了クラス（completed）が付いたことを確認
    expect(page.locator(".todo-list li").first).to_have_class("completed")