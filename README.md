# ピラティススタジオ向け予約管理アプリ

[![Run Tests](https://github.com/amanokaitobrexa/pilates-reservation-app/actions/workflows/test.yml/badge.svg)](https://github.com/amanokaitobrexa/pilates-reservation-app/actions/workflows/test.yml)

FastAPI と PostgreSQL で作った予約管理アプリです。API は pytest、画面は Playwright でテストし、GitHub Actions で PR ごとに自動実行しています。Docker Compose を使えば、`docker compose up --build` の 1 コマンドで起動できます。

**公開 URL**：<https://pilates-reservation-app.onrender.com>

> ※ Render の無料プランのため、しばらくアクセスがないと初回の表示に 1 分ほどかかることがあります。エラー（502）が表示された場合は、1 分ほど待ってから再読み込みしてください。

## 主な特徴

- アカウント登録・ログイン・ログアウト（予約はアカウントに紐づく）
- 予約の登録・自分の予約の一覧・キャンセル・受講履歴（PostgreSQL に永続化）
- 入力チェック（文字数、実在する日付、営業時間内の時刻、過ぎた日時の禁止）と、重複予約の防止（DB の UNIQUE 制約）
- セキュリティ：パスワードは argon2 でハッシュ化、セッションは HttpOnly・Secure・SameSite の Cookie、ログイン後の戻り先は自サイト内のみ許可、ログインと講師画面の試行回数を制限、ログアウト後に「戻る」で予約が見えないよう対策
- テスト：API 123 件（pytest）と画面 68 件（Playwright）。同値分割・境界値分析で設計（[TEST_DESIGN.md](lesson_reservation/TEST_DESIGN.md)）
- CI（GitHub Actions）で PostgreSQL を立てて自動テストし、HTML レポートを Artifacts に出力
- Docker Compose でアプリと DB をまとめて起動

## 画面・テスト結果

![予約画面](docs/screenshot.png)

![予約しているレッスンの画面](docs/my-reservations.png)

講師用の画面では、同じ予約を「日付順」「予約者ごと」「講師ごと」に切り替えて確認できます（データはダミーです）。

![講師用画面の日付順の一覧](docs/admin-date.png)

| 予約者ごと | 講師ごと |
|---|---|
| ![講師用画面の予約者ごとの一覧](docs/admin-customer.png) | ![講師用画面の講師ごとの一覧](docs/admin-instructor.png) |

過ぎた予約は「受講履歴」に分かれ、新しい順に並びます。

![講師用画面の受講履歴](docs/admin-history.png)

![API テストレポート](docs/test-report-api.png)

![画面テストレポート](docs/test-report-ui.png)

![CI の実行結果](docs/ci-passed.png)

## 工夫した点

- **重複予約を DB で防ぐ**：同時に予約されても 1 件だけが通るように、アプリの確認だけに頼らず、DB の UNIQUE 制約で防いでいます。
- **テストが本当に不具合を見つけるか確かめる**：セキュリティのテストを追加したときは、コードをわざと壊し、テストが失敗することを確認しました。
- **どこでも同じ版で動かす**：直接使うライブラリの版を固定し、手元・CI・本番の違いによる不具合を減らしています。

## 苦労した点

### ログアウト後に「戻る」で予約が見える

原因がブラウザによって違いました。Chrome は保存した予約データを使い回し、Safari は画面を丸ごと保存していました。
応答を保存させない設定に加え、画面を離れるときに一覧を消し、戻ったときに読み込み直すようにして、両方で解決しました（[BUG-06](docs/qa/BUG_REPORTS.md)）。

### テストが正しくても、仕様の考え漏れは見つからない

「担当が違えば予約できる」を正しい動作としてテストしていたため、同じ人が同じ日時に 2 件予約できることを見逃していました（[BUG-01](docs/qa/BUG_REPORTS.md)）。
それからは、不具合を直すときに「見逃した理由」も考え、次のテストに生かしています。

見つけた不具合と対応は、[不具合報告書](docs/qa/BUG_REPORTS.md)にまとめています。

## 機能

### 予約者
- 予約ページとカレンダーは、ログインしなくても見られる
- 月カレンダーで空き状況（○：空きあり／△：残りわずか／×：満席）を確認でき、日付をクリックすると時間帯を表示
- 空き時間帯をクリックすると、予約フォームの担当・日付・時刻に自動入力
- 担当者は 10 人からプルダウンで選択
- 予約にはログインが必要。未ログインで予約しようとするとログイン画面へ移り、ログイン後に元のページへ戻る
- 予約の前に確認のダイアログ、完了後に担当・日時を示すダイアログを表示
- 新規登録では、名前・メールアドレス・パスワード・利用目的（複数選択、「その他」は内容を記入）を入力
- 右上のアイコンからメニューを開き、「予約しているレッスン」の一覧とキャンセル、ログアウトができる
- 開始時刻を過ぎた予約は、同じ画面の「受講履歴」に新しい順で表示される

### 講師
- 講師用の画面（/admin）で、全件の確認とキャンセルができる（日付順／予約者ごと/講師ごとに切り替え）
- 講師用の画面は「これから」と「受講履歴」を切り替えられ、来なかった人の記録は受講履歴から削除できる

## 入力ルール

### 予約

| 項目 | ルール | 違反時 |
|---|---|---|
| ログイン | 予約・一覧・キャンセルにはログインが必要 | 401 |
| 担当者 | 1〜20文字。空白のみは不可（前後の空白は削除） | 422 |
| 日付 | `YYYY-MM-DD` 形式で、存在する日付かつ今日以降（日本時間） | 422 |
| 時刻 | 9:00〜20:00 の毎時ちょうど。開始時刻を過ぎた枠は不可（日本時間） | 422 |
| 重複 | 同じ担当者・同じ日付・同じ時刻の予約は1件まで | 409 |
| 同じ人の重複 | 同じ人は、担当者が違っても同じ日時に 1 件まで | 409 |
| キャンセル | 存在しない予約、または他の人の予約は 404 | 404 |
| 過ぎた予約のキャンセル | 開始時刻を過ぎた予約は、予約者はキャンセルできない（講師はできる） | 409 |

### アカウント登録

| 項目 | ルール | 違反時 |
|---|---|---|
| 名前 | 1〜20文字。空白のみは不可（前後の空白は削除） | 422 |
| メールアドレス | メールアドレスの形式。大文字・小文字は区別しない | 422 |
| メールアドレスの重複 | 登録済みのアドレスは使えない | 409 |
| パスワード | 8〜128文字 | 422 |
| 利用目的 | 1つ以上選ぶ。同じ目的の重複は不可 | 422 |
| その他の内容 | 「その他」を選んだときだけ記入（100文字まで） | 422 |

### ログイン

| 項目 | ルール | 違反時 |
|---|---|---|
| メールアドレスとパスワード | 登録した組み合わせと一致すること | 401 |
| 試行回数 | 同じメールアドレスで 5 回続けて失敗すると、最後の失敗から 15 分間ログインできない | 429 |
| 講師画面のパスワード | 5 回続けて間違えると、最後の失敗から 15 分間使えない | 429 |

## 使用技術

Python 3.13 / FastAPI / Pydantic / PostgreSQL 18 / psycopg / argon2-cffi / pytest / Playwright / Docker / GitHub Actions / HTML・JavaScript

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
- 環境変数：`DATABASE_URL`（DB の接続先）、`ADMIN_PASSWORD`（講師画面のパスワード）、`COOKIE_SECURE`（`true` で Cookie を HTTPS のときだけ送る）、`PORT`（8000）
- main にマージすると自動で再デプロイされる

## テストの実行

API のテストは、サーバーなしで実行できます。

```bash
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/reservations_test"
cd lesson_reservation
python3 -m pytest test_lesson.py test_accounts.py -v
```

画面のテストは、**サーバーを起動した状態**で実行します。

```bash
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/reservations_test"
cd lesson_reservation
python3 -m pytest test_ui_lesson.py test_ui_accounts.py test_ui_my_reservations.py -v
```

### HTML レポート

テスト結果を HTML で出力できます。

```bash
cd lesson_reservation
python3 -m pytest test_lesson.py test_accounts.py --html=report-api.html --self-contained-html
open report-api.html
```

CI でも同じレポートを作成し、GitHub の実行結果（Artifacts の `test-reports`）からダウンロードできます。

## テストの設計

- **同値分割**：正常な値・異常な値のグループごとに代表値を確認
- **境界値分析**：名前・担当者の文字数（0 / 1 / 20 / 21 文字）、パスワードの文字数（7 / 8 文字）、時刻（08:00 / 09:00 / 20:00 / 21:00）、開始時刻の前後（09:59 / 10:00 / 10:01）、日付（前日 / 当日）
- **デシジョンテーブル**：重複判定（担当者・日付・時刻の組み合わせ）

詳しい設計・AI生成テストケースのレビュー記録は [TEST_DESIGN.md](lesson_reservation/TEST_DESIGN.md) にまとめています。

手動テストの資料は次の 4 つです。

- [テスト計画書](docs/qa/TEST_PLAN.md)
- [テストケース](docs/qa/TEST_CASES.md)
- [テスト結果報告書](docs/qa/TEST_RESULTS.md)
- [不具合報告書](docs/qa/BUG_REPORTS.md)

## 開発の進め方

テストを先に書いて失敗（赤）を確認し、実装して成功（緑）にする流れで作りました。
Pull Request ごとに CI が走り、成功しないと `main` にマージできない設定にしています。

### 追記をブランチで PR にする(ターミナル)

```zsh
cd pilates-reservation-app
git switch main
git pull
git switch -c feature/xxx
```