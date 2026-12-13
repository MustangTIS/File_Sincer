リリース案内セクションを追加した `README.md` の全文をまとめました。GitHub リポジトリの `[https://github.com/MustangTIS/File_Sincer/releases](https://github.com/MustangTIS/File_Sincer/releases)`（および `v1.0.0` タグURL）にそのまま繋がる形で入れてあります。

```markdown
<p align="center">
  <img src="Assets/File_Sincer.png" alt="File_Sincer Icon" width="128">
</p>

# File_Sincer

指定したフォルダやファイルをシンプルかつ安全に同期・バックアップするための Windows 向け GUI ツールです。

![File_Sincer ScreenShot](Assets/ScreenShot1.jpg)

## ダウンロード・リリース

最新版や配布パッケージ（`file_sincer-v1.0.zip` など）は GitHub Releases から取得できます[cite: 2]。

- **Releases 一覧:** https://github.com/MustangTIS/File_Sincer/releases[cite: 2]
- **v1.0.0 リリース:** https://github.com/MustangTIS/File_Sincer/releases/tag/v1.0.0[cite: 2]

## 動作環境・種別

- **対応 OS:** Windows 11 / Windows Server 2019 以降（Windows Server 2022 / 2025 推奨）
- **ソフト種別:** フリーウェア

## 主な機能

- **フォルダ同期 / 個別ファイル同期の両対応:** ディレクトリ単位・単一ファイル単位のジョブを登録可能
- **同期モードの切り替え:**
  - **追加・更新のみ:** 同期元の新規・更新ファイルをコピー
  - **ミラー:** 同期元に存在しない同期先ファイル・フォルダを削除
- **ファイル比較方法の選択:**
  - **サイズ + 更新日時:** 高速な標準比較
  - **MD5 ハッシュ比較:** ハッシュ値による確実な比較（ジョブ一覧の `MD5` 列で `ON` / `-` を確認可能）
- **テスト実行モード:** 実際の変更を行わず、新規・更新・削除・エラーのログを確認可能（新規ジョブは安全のため初期状態 `ON`）
- **柔軟な手動実行と停止:** 「全ジョブを実行」「自動実行ジョブを実行」「選択ジョブを実行」「停止」に対応
- **自動更新スケジュール:** 間隔（秒 / 分 / 時間）、毎日、毎週、毎月（1〜31日・末日繰り上げ対応）を指定可能（起動時は誤作動防止のため `OFF`）
- **ジョブ一覧の操作・並び替え:** 上下移動ボタンおよび右クリックメニューからの並び替え・実行・編集・削除に対応
- **実行ログ管理:** `logs\` フォルダへのログ保存、「ログフォルダを開く」「ログファイルを削除」に対応

## ディレクトリ構成

```text
File_Sincer/
├── Assets/
│   ├── File_Sincer.png
│   └── ScreenShot1.jpg
└── File_Sincer/
    ├── File_Sincer.ico
    ├── File_Sincer.py
    ├── py-exe.bat
    ├── ReadMe.txt
    └── run_music_sync.bat

```

※ 初回起動・設定保存時に `File_Sincer\` 配下へ `file_sincer_jobs.json` と `logs\` フォルダが自動生成されます。

## 使い方

1. `File_Sincer.exe` または `File_Sincer.py` を起動します。
2. 「追加」ボタンからジョブ名・同期対象（フォルダ / ファイル）・同期元・同期先・同期方式・オプションを設定します。
3. まずはテスト実行（`ON`）のまま「選択ジョブを実行」「自動実行ジョブを実行」「全ジョブを実行」などで実行ログを確認します。
4. 問題がなければジョブを「編集」**し、**「テスト実行」のチェックを外して本番実行に切り替えます。
5. 定期的に自動同期する場合は、ジョブの「自動更新の対象に含める」にチェックを入れ、スケジュール欄を設定してから「自動更新を有効にする」を `ON` にします。

## 注意事項・免責事項

* **ミラー方式**を有効にして本番実行すると、同期先にのみ存在するファイルやフォルダが削除されます。初回は必ずテスト実行で内容を確認してください。
* MD5 ハッシュ比較はファイル内容を読み込むため、大容量ファイルや多数ファイルがある場合は処理時間がかかります。
* 設定ファイル（`file_sincer_jobs.json`）やログ（`logs\`）の書き込み権限が必要なため、`C:\Program Files` 配下ではなく書き込み可能な作業フォルダに配置してご利用ください。
* 本ツールの使用および使用不能から生じるいかなる障害・損害についても、作者は一切の責任を負いません。重要なデータは必ず事前にバックアップを取ったうえでご利用ください。

## 作者・ライセンス

* **作者:** Mustang_TIS
* **Webサイト:** https://mustangtis.wjg.jp/
* **Copyright:** Copyright (c) 2026 Mustang_TIS (mustangtis.wjg.jp). All rights reserved.

```

タグ名やリポジトリ名が `File_Sincer` / `v1.0.0` で合っていれば、そのまま配置して反映できます[cite: 2, 3]。

```