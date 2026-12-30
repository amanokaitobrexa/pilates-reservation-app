import pytest
from playwright.sync_api import Page, expect

from db import DATABASE_URL, get_conn

URL = "http://127.0.0.1:8000"

USER = {
    "name": "アカウント画面テス太郎",
    "email": "account-ui-testaro@example.com",
    "password": "pilates-2026",
}

@pytest.fixture(autouse=True)
def reset_users():
    # 本番用の DB を誤って消さないための安全装置
    assert "test" in DATABASE_URL, "テスト用 DB (reservations_test)を指定してください"
    with get_conn() as conn:
        conn.execute("TRUNCATE users, sessions, user_purposes, reservations, login_failures RESTART IDENTITY CASCADE")


def fill_signup_form(page: Page, purposes=("refresh",)):
    page.fill("#name", USER["name"])
    page.fill("#email", USER["email"]) 
    page.fill("#password", USER["password"])
    for value in purposes:
        page.check(f'input[name="purpose"][value="{value}"]')


def signup(page: Page):
    page.goto(f"{URL}/signup")
    fill_signup_form(page)
    page.get_by_role("button", name="登録する").click()
    expect(page).to_have_url(f"{URL}/")


def test_signup_then_logged_in_and_back_to_top(page: Page):
    signup(page)
    # 登録と同時にログインしている
    res = page.request.get(f"{URL}/me")
    assert res.status == 200
    assert res.json()["email"] == USER["email"]


def test_signup_duplicate_email_shows_error(page: Page):
    signup(page)
    page.context.clear_cookies()
    page.goto(f"{URL}/signup")
    fill_signup_form(page)
    page.get_by_role("button", name="登録する").click()
    expect(page.locator("#message")).to_have_text("このメールアドレスは登録済みです")
    expect(page).to_have_url(f"{URL}/signup")


def test_signup_without_purpose_shows_error(page: Page):
    page.goto(f"{URL}/signup")
    fill_signup_form(page, purposes=())
    page.get_by_role("button", name="登録する").click()
    expect(page.locator("#message")).to_have_text("利用目的を1つ以上選んでください")


def test_other_detail_input_shows_only_when_checked(page: Page):
    page.goto(f"{URL}/signup")
    expect(page.locator("#purpose-detail")).to_be_hidden()
    page.check("#purpose-other")
    expect(page.locator("#purpose-detail")).to_be_visible()
    page.uncheck("#purpose-other")
    expect(page.locator("#purpose-detail")).to_be_hidden()


def test_login_wrong_password_shows_error(page: Page):
    signup(page)
    page.context.clear_cookies()
    page.goto(f"{URL}/login")
    page.fill("#email", USER["email"])  
    page.fill("#password", "wrong-password")
    page.get_by_role("button", name="ログイン").click()
    expect(page.locator("#message")).to_have_text("メールアドレスかパスワードが違います")
    expect(page).to_have_url(f"{URL}/login")


def test_login_returns_to_next_page(page: Page):
    signup(page)
    page.context.clear_cookies()
    page.goto(f"{URL}/login?next=/admin")
    page.fill("#email", USER["email"])  
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    expect(page).to_have_url(f"{URL}/admin")


def test_login_ignores_external_next(page: Page):
    signup(page)
    page.context.clear_cookies()
    page.goto(f"{URL}/login?next=https://example.com")
    page.fill("#email", USER["email"])  
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    # 外部のサイトではなく、トップページに戻る
    expect(page).to_have_url(f"{URL}/")


def test_login_page_links_to_signup_with_next(page: Page):
    page.goto(f"{URL}/login?next=/admin")
    page.get_by_role("link", name="新規登録").click()
    expect(page).to_have_url(f"{URL}/signup?next=%2Fadmin")


def test_login_locked_shows_message(page: Page):
    signup(page)
    page.context.clear_cookies()
    # 画面を使わずに、5 回失敗させる
    for _ in range(5):
        page.request.post(f"{URL}/login", data={"email": USER["email"], "password": "wrong-password"})

    page.goto(f"{URL}/login")
    page.fill("#email", USER["email"])
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    expect(page.locator("#message")).to_have_text(" ログインの試行回数が上限に達しました。しばらくしてからお試しください")


EXTERNAL_NEXTS = [
    "https://example.com",
    "//example.com",
    "/%5Cexample.com",
    "/%09/example.com",
    "/%0A/example.com",
]

@pytest.mark.parametrize("next_url", EXTERNAL_NEXTS)
def test_login_never_goes_to_external_site(page: Page, next_url):
    signup(page)
    page.context.clear_cookies()
    page.goto(f"{URL}/login?next={next_url}")
    page.fill("#email", USER["email"])
    page.fill("#password", USER["password"])
    page.get_by_role("button", name="ログイン").click()
    expect(page).to_have_url(f"{URL}/")


@pytest.mark.parametrize("next_url", EXTERNAL_NEXTS)
def test_signup_never_goes_to_external_site(page: Page, next_url):
    page.goto(f"{URL}/signup?next={next_url}")
    fill_signup_form(page)
    page.get_by_role("button", name="登録する").click()
    expect(page).to_have_url(f"{URL}/")