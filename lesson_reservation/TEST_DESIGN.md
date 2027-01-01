# テスト設計の記録（AI 生成ケースのレビュー）

仕様だけを AI に渡してテストケース（TC-01〜TC-32）を生成させ、同値分割・境界値分析・デシジョンテーブルの観点でレビューした記録です。

> 2026-12 にアカウント機能を追加し、予約時の「名前」入力を廃止しました。名前の文字数ルールはアカウント登録に移り、予約の名前に関するテストは削除しています（下表で ~~取り消し線~~ の行）。アカウント機能の設計は「4. アカウント機能のテスト設計」にまとめています。

## 1. 既存テストでカバー済み

| ID | 観点 | 対応するテスト |
|---|---|---|
| TC-01 | 正常系（基本） | `test_create_reservation` |
| TC-02 | 名前・下限-1（0文字） | ~~`test_empty_name_returns_422`~~ 削除（名前入力を廃止） |
| TC-04 | 名前・上限（20文字） | ~~`test_20_letters_name_returns_201`~~ 削除（名前入力を廃止） |
| TC-05 | 名前・上限+1（21文字） | ~~`test_too_long_name_returns_422`~~ 削除（名前入力を廃止） |
| TC-06 | 名前・半角空白のみ | ~~`test_whitespace_only_name_returns_422`~~ 削除（名前入力を廃止） |
| TC-09 | 担当者・下限-1（0文字） | `test_empty_instructor_returns_422` |
| TC-16, 17 | 時刻・下限/上限（00:00, 23:59 → 仕様変更で 09:00, 20:00） | `test_valid_time_returns_201` |
| TC-19 | 時刻・分上限+1（10:60） | `test_invalid_time_returns_422` |
| TC-21 | 重複（同担当×同日×同時刻） | `test_duplicate_slot_returns_409` |
| TC-29, 31 | キャンセル・枠解放 | `test_cancel_frees_slot` |
| TC-30 | 存在しないIDのキャンセル | `test_cancel_not_found_returns_404` |

## 2. レビュー結果を受けて追加したもの

| ID | 観点 | 判断・対応 | 対応するテスト |
|---|---|---|---|
| TC-03 | 名前・下限（1文字） | 境界値として追加 | ~~`test_1_letter_name_returns_201`~~ 削除（名前入力を廃止） |
| TC-07 | 名前・全角空白のみ | 回帰テストとして追加 | ~~`test_fullwidth_space_only_name_returns_422`~~ 削除（名前入力を廃止） |
| TC-11 | 担当者・空白のみ | 回帰テストとして追加 | `test_whitespace_only_instructor_returns_422` |
| TC-12 | 担当者・上限文字数 | 名前と揃えて上限20文字に仕様決定・実装。その後、担当者は登録済みの 10 人から選ぶ方式に変更 | `test_too_long_instructor_returns_422`, `test_unregisted_instructor_returns_422` |
| TC-13 | 日付・異常形式 | parametrize で追加 | `test_malformed_date_returns_422` |
| TC-14 | 日付・存在しない日付 | **バグ発見**（2099-02-30 等が通っていた）→ 修正して追加 | `test_nonexistent_date_returns_422`, `test_leap_day_returns_201` |
| TC-15 | 日付・過去日 | 過去日は不可（422）に仕様決定・実装 | `test_past_date_returns_422`, `test_yesterday_returns_422`, `test_today_slot_boundary` |
| TC-18, 20 | 時刻・境界（24:00, 9:00） | 既存の parametrize に追加 | `test_invalid_time_returns_422` |
| TC-22〜24 | 重複（1項目だけ異なる） | AND 条件の境界として追加 | `test_different_slot_is_not_duplicate` |
| （AI 漏れ） | 二重キャンセル | レビュー時に追加 | `test_cancel_twice_returns_404` |

## 3. 見送ったもの（理由）

| ID | 観点 | 見送った理由 |
|---|---|---|
| TC-08 | 名前・前後空白あり | `str_strip_whitespace=True` で仕様どおり動作することを確認済みのため、優先度を下げて見送り |
| TC-10 | 担当者・下限（1文字） | 名前と同じバリデーション仕組みのため省略 |
| TC-25〜28 | 重複（2項目以上異なる） | 重複判定は AND 条件のため、1項目違い（TC-22〜24）で十分であり冗長 |
| TC-32 | 必須項目の欠落 | Pydantic の標準バリデーションに委任するため見送り |

## 4. アカウント機能のテスト設計

アカウント登録・ログイン・予約の権限について、同値分割・境界値分析・デシジョンテーブルと、セキュリティの観点でテストを設計しました。

### 4-1. 登録の入力チェック（同値分割・境界値分析）

| 観点 | 値 | 期待 | 対応するテスト |
|---|---|---|---|
| パスワード・下限-1 | 7文字 | 422 | `test_signup_short_password_returns_422` |
| パスワード・下限 | 8文字 | 201 | `test_signup_password_8_chars_returns_201` |
| メール・形式違い | `abc` | 422 | `test_signup_invalid_email_returns_422` |
| メール・重複 | 登録済みのアドレス | 409 | `test_signup_duplicate_email_returns_409` |
| メール・大文字小文字 | `PilaJiro@Example.com` と `pilajiro@example.com` | 同じアドレスとして扱う | `test_signup_email_is_case_insensitive`, `test_login_is_case_insensitive` |
| 利用目的・0個 | `[]` | 422 | `test_signup_empty_purposes_returns_422` |
| 利用目的・複数 | 2個以上 | 201 | `test_signup_with_multiple_purposes_returns_201` |
| 名前・上限 / 上限+1 | 20文字 / 21文字 | 201 / 422 | `test_signup_name_length_boundary` |
| 利用目的・重複 | 同じ目的を2回 | 422 | `test_signup_duplicate_purposes_returns_422` |

### 4-2. 「その他」と記入内容（デシジョンテーブル）

| | ルール1 | ルール2 | ルール3 | ルール4 |
|---|---|---|---|---|
| 条件：「その他」を選んだ | Y | Y | N | N |
| 条件：内容を記入した | Y | N | Y | N |
| 結果 | 201 | 422 | 422 | 201 |
| 対応するテスト | `test_signup_with_multiple_purposes_returns_201` | `test_signup_other_without_detail_returns_422` | `test_signup_detail_without_other_returns_422` | `test_signup_returns_201_without_password` |

空白だけの記入は「記入なし」として扱います（ルール2 と同じ）。

### 4-3. 予約の権限（デシジョンテーブル）

| | ルール1 | ルール2 | ルール3 | ルール4 |
|---|---|---|---|---|
| 条件：ログインしている | N | Y | Y | —（講師） |
| 条件：自分の予約 | — | Y | N | — |
| 結果：キャンセル | 401 | 成功 | 404 | 成功 |
| 対応するテスト | `test_cancel_without_login_returns_401` | `test_cancel_frees_slot` | `test_other_user_cannot_cancel` | 画面テスト（講師画面からキャンセル） |

他人の予約を 403 ではなく 404 にしているのは、その ID の予約が存在すること自体を他人に知らせないためです。

### 4-4. セキュリティの観点

| 観点 | 確かめていること | 対応するテスト |
|---|---|---|
| パスワードの保存 | DB に平文で保存されない（argon2 のハッシュ） | `test_password_is_not_stored_as_plain_text` |
| セッションの保存 | トークンが DB に平文で保存されない（SHA-256） | `test_session_token_is_not_stored_as_plain_text` |
| Cookie | HttpOnly が付いている（JavaScript から読めない） | `test_login_cookie_is_httponly` |
| ログインの失敗理由 | メール違い・パスワード違いで同じ 401 を返す（登録の有無を推測させない） | `test_login_wrong_password_returns_401`, `test_login_unknown_email_returns_same_401` |
| セッションの期限 | 期限切れのセッションは 401 | `test_expired_session_returns_401` |
| ログアウト | DB のセッションも削除される | `test_logout_deletes_session_row` |
| 戻り先の検証 | `next` に外部サイトを指定しても、自サイトのトップへ戻る（タブや改行を挟んだ形も含む） | `test_login_never_goes_to_external_site`、`test_signup_never_goes_to_external_site`（画面） |
| XSS | アカウント名の `<b>` などが HTML として解釈されない | `test_account_name_is_shown_as_text_not_html`（画面） |
| ログアウト後の表示 | ブラウザの「戻る」を押しても、予約の一覧が見えない | `test_back_after_logout_does_not_show_reservations`、`test_restored_page_does_not_show_reservations_after_logout`（画面） |

### 4-5. 設計の整理で見つかった未作成のテスト

テスト設計を表にまとめたことで、次の 3 つのテストがないことに気づき、追加しました（実装はすでにあったため、最初から成功。入力チェックを一時的に外すと失敗することを確認済み）。

| 観点 | 期待 |
|---|---|
| 名前の境界値（20文字 / 21文字） | 201 / 422 |
| 「その他」以外で内容を記入（4-2 ルール3） | 422 |
| 同じ利用目的の重複 | 422 |


### 4-6. 講師画面（予約者・講師ごとの表示）

| 観点 | 確かめていること | 対応するテスト |
|---|---|---|
| API の返り値 | 予約者を区別する `user_id` と `email` が含まれる | `test_admin_list_includes_customer_info` |
| 同姓同名 | 名前が同じでも、アカウントが違えば別の人として表示する | `test_admin_page_groups_reservations_by_customer`（画面） |
| キャンセル後の表示 | 「予約者ごと」の表示のまま、一覧が更新される | `test_admin_can_cancel_in_customer_view`（画面） |
| 講師ごとの表示 | 予約のある講師だけが予約画面のプルダウンと同じ順に並び、件数と予約が正しい | `test_admin_page_groups_reservations_by_instructor`（画面） |


### 4-7. 予約できる時刻の見直し

営業時間外（03:17 など）や、今日の過ぎた時刻でも予約できることに気づき、仕様を決めて修正しました。

| 観点 | 値 | 期待 | 対応するテスト |
|---|---|---|---|
| 営業時間・下限-1 / 下限 | 08:00 / 09:00 | 422 / 201 | `test_invalid_time_returns_422`, `test_valid_time_returns_201` |
| 営業時間・上限 / 上限+1 | 20:00 / 21:00 | 201 / 422 | `test_valid_time_returns_201`, `test_invalid_time_returns_422` |
| 枠の途中の時刻 | 10:30 | 422 | `test_invalid_time_returns_422` |
| 開始時刻の前後（10:00 の枠） | 今が 09:59 / 10:00 / 10:01 | 201 / 422 / 422 | `test_today_slot_boundary` |
| 画面の選択肢 | 09:00〜20:00 の 12 個 | 選択式で表示 | `test_time_dropdown_has_12_slots`（画面） |
| 過ぎた枠の表示 | 今が 10:00 | 10:00 は選べず、11:00 は選べる | `test_started_slot_is_disabled_in_calendar`（画面） |

実行する時間帯で結果が変わらないように、テストでは「今」の時刻を固定しています。


### 4-8. 同じ日時の予約（デシジョンテーブル）

同じ人が、担当違いで同じ日時に 2 件予約できることに気づき、DB の UNIQUE 制約（予約者・日付・時刻）を追加しました。

| | ルール1 | ルール2 | ルール3 | ルール4 |
|---|---|---|---|---|
| 条件：日時が同じ | Y | Y | Y | N |
| 条件：担当者が同じ | Y | N | N | — |
| 条件：予約者が同じ | — | Y | N | — |
| 結果 | 409（枠が予約済み） | 409（別の予約あり） | 201 | 201 |
| 対応するテスト | `test_duplicate_slot_returns_409` | `test_same_user_same_time_returns_409` | `test_other_user_can_reserve_same_time_with_other_instructor` | `test_different_slot_is_not_duplicate` |


### 4-9. ログインの試行回数の制限

パスワードの総当たりを防ぐため、続けて 5 回失敗したら 15 分間ログインできないようにしました。

| 観点 | 値 | 期待 | 対応するテスト |
|---|---|---|---|
| 失敗の回数（境界値） | 4 回 / 5 回 | 200 / 429 | `test_login_is_locked_after_5_failures` |
| ロックの時間（境界値） | 14 分後 / 15 分後 | 429 / 200 | `test_login_lock_expires_after_15_minutes` |
| 成功したとき | 4 回失敗 → 成功 → 4 回失敗 | 数え直すので 200 | `test_login_success_resets_failures` |
| 古い失敗 | 4 回失敗 → 15 分後に 1 回失敗 | 数え直すので 200 | `test_old_login_failures_are_not_counted` |
| ほかの人への影響 | 別のメールで 5 回失敗 | 200 | `test_login_lock_does_not_affect_other_user` |
| 登録のないメール | 5 回失敗 | 429（登録の有無を推測させない） | `test_unknown_email_is_also_locked` |
| 画面の表示 | ロック中にログイン | 上限に達したことを表示 | `test_login_locked_shows_message`（画面） |

時間の経過は、実際に待つ代わりに、最後に失敗した時刻を DB で過去にずらして確認しています。

### 4-10. セキュリティテストの見直し

守りの仕組みと既存のテストを突き合わせ、足りない観点を洗い出しました。その中で見つけた 3 つの弱点は修正しています（[不具合報告書](../docs/qa/BUG_REPORTS.md)の BUG-07〜09）。

| 観点 | 値 | 期待 | 対応するテスト |
|---|---|---|---|
| 講師画面の失敗の回数（境界値） | 4 回 / 5 回 | 200 / 429 | `test_admin_is_locked_after_5_failures` |
| 講師画面のロックの時間（境界値） | 14 分後 / 15 分後 | 429 / 200 | `test_admin_lock_expires_after_15_minutes` |
| 別の入口からの総当たり | キャンセルの API で 5 回失敗 | 一覧もキャンセルも 429 | `test_admin_cancel_failures_are_also_counted` |
| お客様への影響 | 講師画面がロック中 | ログインとキャンセルができる | `test_admin_lock_does_not_affect_customers` |
| 使えない文字 | NUL 文字、壊れた文字 | 422 | `test_signup_unusable_character_returns_422`, `test_login_unusable_password_returns_422` |
| 存在しない年月 | `0000-01`、`10000-01` | 422 | `test_availability_invalid_month_returns_422` |
| エラーの内容 | 短いパスワードで登録 | 入力したパスワードを返さない | `test_validation_error_does_not_return_password` |
| 古い Cookie | ログアウト前の Cookie を送る | 401 | `test_old_cookie_cannot_be_used_after_logout` |
| Cookie の属性 | `COOKIE_SECURE` が true / false | Secure が付く / 付かない。どちらも SameSite=Lax | `test_login_cookie_attributes` |
| なりすまし | 他人の `user_id` を混ぜて予約 | ログイン中の人の予約になる | `test_create_ignores_user_id_in_body` |
| 講師画面の XSS | 名前が `<b>` を含む | 3 つの表示とも、文字として表示する | `test_admin_page_shows_name_as_text_not_html`（画面） |

最初から成功したテストは、コードを一時的に壊すと失敗することも確認しました。

### 4-11. 受講履歴

キャンセルされずに開始時刻を過ぎた予約を、受講履歴として表示します。出欠は記録していないため、来なかった人の予約は講師が講師画面から消す運用です。

| 観点 | 値 | 期待 | 対応するテスト |
|---|---|---|---|
| 履歴に切り替わる時刻（10:00 の予約） | 今が 09:59 / 10:00 / 10:01 | 予約 / 履歴 / 履歴 | `test_reservation_becomes_past_at_start_time` |
| 予約者によるキャンセル | 自分の過ぎた予約 | 409（履歴は残る） | `test_customer_cannot_cancel_past_reservation` |
| 他人によるキャンセル | 他人の過ぎた予約 | 404（予約があることを知らせない） | `test_other_users_past_reservation_returns_404` |
| 講師によるキャンセル | 過ぎた予約 | 200 | `test_admin_can_cancel_past_reservation` |
| 画面の表示 | これからの予約 1 件、過ぎた予約 2 件 | 別々に表示。履歴は新しい順で、キャンセルボタンなし | `test_past_reservations_are_shown_as_history`（画面） |
| 履歴がないとき | これからの予約だけ | 受講履歴の枠を出さない | `test_history_is_hidden_when_empty`（画面） |
| 画面を離れたとき | 履歴が 1 件 | 履歴を画面から消す | `test_history_is_cleared_when_leaving_page`（画面） |
| 講師画面の API | 過ぎた予約とこれからの予約 | `is_past` が true / false | `test_admin_list_marks_past_reservations` |
| 講師画面の切り替え | 「これから」/「受講履歴」 | 別々に表示。履歴は新しい順で、ボタンは「記録を削除」 | `test_admin_page_separates_upcoming_and_history`（画面） |
| 講師画面の件数 | これから 1 件、過ぎた予約 2 件 | 混ざらずに 1件 / 2件 | `test_admin_counts_do_not_mix_upcoming_and_history`（画面） |
| 講師による記録の削除 | 受講履歴の 1 件 | 記録が消え、受講履歴の表示のまま | `test_admin_can_delete_history_record`（画面） |