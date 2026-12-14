# テスト設計の記録（AI 生成ケースのレビュー）

仕様だけを AI に渡してテストケース（TC-01〜TC-32）を生成させ、同値分割・境界値分析・デシジョンテーブルの観点でレビューした記録です。

## 1. 既存テストでカバー済み

| ID | 観点 | 対応するテスト |
|---|---|---|
| TC-01 | 正常系（基本） | `test_create_reservation` |
| TC-02 | 名前・下限-1（0文字） | `test_empty_name_returns_422` |
| TC-04 | 名前・上限（20文字） | `test_20_letters_name_returns_201` |
| TC-05 | 名前・上限+1（21文字） | `test_too_long_name_returns_422` |
| TC-06 | 名前・半角空白のみ | `test_whitespace_only_name_returns_422` |
| TC-09 | 担当者・下限-1（0文字） | `test_empty_instructor_returns_422` |
| TC-16, 17 | 時刻・下限/上限（00:00, 23:59） | `test_valid_time_returns_201` |
| TC-19 | 時刻・分上限+1（10:60） | `test_invalid_time_returns_422` |
| TC-21 | 重複（同担当×同日×同時刻） | `test_duplicate_slot_returns_409` |
| TC-29, 31 | キャンセル・枠解放 | `test_cancel_frees_slot` |
| TC-30 | 存在しないIDのキャンセル | `test_cancel_not_found_returns_404` |

## 2. レビュー結果を受けて追加したもの

| ID | 観点 | 判断・対応 | 対応するテスト |
|---|---|---|---|
| TC-03 | 名前・下限（1文字） | 境界値として追加 | `test_1_letter_name_returns_201` |
| TC-07 | 名前・全角空白のみ | 回帰テストとして追加 | `test_fullwidth_space_only_name_returns_422` |
| TC-11 | 担当者・空白のみ | 回帰テストとして追加 | `test_whitespace_only_instructor_returns_422` |
| TC-12 | 担当者・上限文字数 | 名前と揃えて上限20文字に仕様決定・実装 | `test_20_letters_instructor_returns_201`, `test_too_long_instructor_returns_422` |
| TC-13 | 日付・異常形式 | parametrize で追加 | `test_malformed_date_returns_422` |
| TC-14 | 日付・存在しない日付 | **バグ発見**（2099-02-30 等が通っていた）→ 修正して追加 | `test_nonexistent_date_returns_422`, `test_leap_day_returns_201` |
| TC-15 | 日付・過去日 | 過去日は不可（422）に仕様決定・実装 | `test_past_date_returns_422`, `test_yesterday_returns_422`, `test_today_returns_201` |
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