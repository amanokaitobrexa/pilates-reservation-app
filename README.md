# 予約管理アプリ（テスト練習）

[![Run Tests](https://github.com/amanokaitobrexa/python_practice/actions/workflows/test.yml/badge.svg)](https://github.com/amanokaitobrexa/python_practice/actions/workflows/test.yml)

FastAPI で作った予約管理の API と画面です。
API のテストは pytest、画面のテストは Playwright で行っています。

## 機能
- 予約の登録（同じ担当者・同じ日時の重複は不可）
- 予約一覧の表示
- 予約のキャンセル

## 使用技術
Python / FastAPI / Pydantic / pytest / Playwright / HTML・JavaScript

## 起動方法

```bash
cd lesson_reservation
python3 -m pip install fastapi uvicorn httpx pytest pytest-playwright pytest-html
python3 -m playwright install chromium
python3 -m uvicorn app:app --reload
```

ブラウザで `http://127.0.0.1:8000/` を開きます。

テストの結果は Actions タブで確認できます。

## テストの実行

```bash
cd lesson_reservation
python3 -m pytest -v
python3 -m pytest --html=report.html --self-contained-html
```

※ UI テストは、サーバーを起動した状態で実行してください。

## 開発の進め方
テストを先に書いて失敗（赤）を確認し、実装して成功（緑）にする流れで作りました。