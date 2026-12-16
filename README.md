# ピラティススタジオ向け予約管理アプリ

[![Run Tests](https://github.com/amanokaitobrexa/pilates-reservation-app/actions/workflows/test.yml/badge.svg)](https://github.com/amanokaitobrexa/pilates-reservation-app/actions/workflows/test.yml)

FastAPI と PostgreSQL で作った予約管理アプリです。API は pytest、画面は Playwright でテストし、GitHub Actions で PR ごとに自動実行しています。Docker Compose を使えば、`docker compose up --build` の 1 コマンドで起動できます。

**公開 URL**：<https://pilates-reservation-app.onrender.com>

無料プランのため、初回表示に 1 分ほどかかることがあります。

## 主な特徴

- 予約の登録・一覧・キャンセル（PostgreSQL に永続化）
- 入力チェック（文字数、実在する日付、過去日の禁止、時刻の形式）と、重複予約の防止（DB の UNIQUE 制約）
- テスト：API 56 件（pytest）と画面 14 件（Playwright）。同値分割・境界値分析で設計（[TEST_DESIGN.md](lesson_reservation/TEST_DESIGN.md)）
- CI（GitHub Actions）で PostgreSQL を立てて自動テストし、HTML レポートを Artifacts に出力
- Docker Compose でアプリと DB をまとめて起動

## 画面・テスト結果

![予約画面](docs/screenshot.png)

![API テストレポート（56 件）](docs/test-report-api.png)

![画面テストレポート（14 件）](docs/test-report-ui.png)

![CI の実行結果](docs/ci-passed.png)

## 機能

- 予約の登録
- 予約一覧の表示
- 予約のキャンセル
- 月カレンダーで空き状況（○：空きあり／△：残りわずか／×：満席）を確認でき、日付をクリックすると時間帯を表示
- 空き時間帯をクリックすると、予約フォームの担当・日付・時刻に自動入力
- 予約一覧は、この端末で予約したものだけが表示される（予約時に発行される合言葉で管理）
- 講師用の画面（/admin）で、全件の確認とキャンセルができる
- 担当者は 10 人からプルダウンで選択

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

Python 3.13 / FastAPI / Pydantic / PostgreSQL 18 / psycopg / pytest / Playwright / Docker / GitHub Actions / HTML・JavaScript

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
```
ポート `5433` は、ローカルにインストールした PostgreSQL(`5432`)と衝突しないように分けています。

---

## 公開（デプロイ）
- 公開先：Render（Docker の Web Service + PostgreSQL）
- 手順の要約：DB を作る → schema.sql を流す → Web Service を作る → 環境変数を設定する
- 環境変数：`DATABASE_URL`（DB の接続先）、`ADMIN_PASSWORD`（講師画面のパスワード）、`PORT`（8000）
- main にマージすると自動で再デプロイされる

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

### 追記をブランチで PR にする(ターミナル)

```zsh
cd pilates-reservation-app
git switch main
git pull
git switch -c feature/xxx
```