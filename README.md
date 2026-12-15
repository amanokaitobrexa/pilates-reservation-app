# 予約管理アプリ（テスト練習）

[![Run Tests](https://github.com/amanokaitobrexa/python_practice/actions/workflows/test.yml/badge.svg)](https://github.com/amanokaitobrexa/python_practice/actions/workflows/test.yml)

FastAPI で作った、ピラティススタジオ向けの予約管理アプリです。
API のテストは pytest、画面のテストは Playwright で行い、CI（GitHub Actions）で自動実行しています。

## 機能

- 予約の登録
- 予約一覧の表示
- 予約のキャンセル

## 入力ルール

| 項目 | ルール | 違反時 |
|---|---|---|
| 名前 | 1〜20文字。空白のみは不可（前後の空白は削除） | 422 |
| 担当者 | 1〜20文字。空白のみは不可（前後の空白は削除） | 422 |
| 日付 | `YYYY-MM-DD` 形式で、存在する日付かつ今日以降 | 422 |
| 時刻 | `HH:MM` 形式（00:00〜23:59） | 422 |
| 重複 | 同じ担当者・同じ日付・同じ時刻の予約は1件まで | 409 |
| キャンセル | 存在しない予約 ID は 404 | 404 |

## 使用技術

Python / FastAPI / Pydantic / pytest / Playwright / HTML・JavaScript / GitHub Actions / PostgreSQL / psycopg

## 起動方法

リポジトリのルートで、依存関係をインストールします。

```bash
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

PostgreSQL にデータベースとテーブルを作成します。

```bash
createdb reservations
createdb reservations_test
psql "postgresql://postgres:postgres@localhost:5432/reservations" -f lesson_reservation/schema.sql
psql "postgresql://postgres:postgres@localhost:5432/reservations_test" -f lesson_reservation/schema.sql
```

サーバーを起動します。

```bash
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/reservations_test"
cd lesson_reservation
python3 -m uvicorn app:app --reload
```

ブラウザで `http://127.0.0.1:8000/` を開きます。


### Docker で起動する

Docker が使える環境なら、次のコマンドでアプリと PostgreSQL をまとめて起動できます

```bash
docker compose up --build

ポート `5433` は、ローカルにインストールした PostgreSQL(`5432`)と衝突しないように分けています。

---

### 追記をブランチで PR にする(ターミナル)

```zsh
cd /Users/amanokaito/env/python_practice/python_practice
git switch main
git pull
git switch -c feature/docker


## テストの実行

API のテストは、サーバーなしで実行できます。

```bash
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/reservations_test"
cd lesson_reservation
python3 -m pytest test_lesson.py -v
```

画面のテストは、**サーバーを起動した状態**で実行します。

```bash
cd lesson_reservation
python3 -m pytest test_ui_lesson.py -v
```

### HTML レポート

テスト結果を HTML で出力できます。

```bash
cd lesson_reservation
python3 -m pytest test_lesson.py --html=report-api.html --self-contained-html
open report-api.html
```

CI でも同じレポートを作成し、GitHub の実行結果（Artifacts の `test-reports`）からダウンロードできます。

## テストの設計

- **同値分割**：正常な値・異常な値のグループごとに代表値を確認
- **境界値分析**：名前・担当者の文字数（0 / 1 / 20 / 21 文字）、時刻（00:00 / 23:59 / 24:00）、日付（前日 / 当日）
- **デシジョンテーブル**：重複判定（担当者・日付・時刻の組み合わせ）

詳しい設計・AI生成テストケースのレビュー記録は [TEST_DESIGN.md](lesson_reservation/TEST_DESIGN.md) にまとめています。

## 開発の進め方

テストを先に書いて失敗（赤）を確認し、実装して成功（緑）にする流れで作りました。
Pull Request ごとに CI が走り、✅ になったものだけを `main` にマージしています。