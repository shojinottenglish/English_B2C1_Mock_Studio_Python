"""
大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）— ビルド＆ライセンス設定
====================================================================================================
※ 他人へ配布する .exe をビルドする際、admin_tools/build_protected_exe.py が
  この設定（特に PROTECTED_RELEASE = True および任意の BUILD_EXPIRES_AT）を
  ビルド用の一時コピーへ自動で焼き込みます。
※ MASTER_SECRET は絶対に配布先へ公開しないでください！
"""

# 製品メタデータ
APP_NAME_JA = '大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1）'
APP_NAME_EN = 'English B2-C1 Mock Studio'
APP_ID = 'english_b2c1_mock_studio'
DEFAULT_PORT = 8795
LICENSE_PREFIX = 'EB21'
VAULT_FILENAME = 'assets.eb2'

# 配布ビルド識別子（アプリごとに固有のローカルアンカー名・暗号化コンテキストに使用）
APP_BUILD_ID = 'english_b2c1_mock_studio'

# True にするとライセンス未認証時の強制ロック・コピー抑止・再配布ボタン封印が有効化されます
# （通常開発時は False。コマンド引数 --protected または .exe 配布ビルド時に True）
PROTECTED_RELEASE = False

# 暗号署名・暗号化パック用のマスター秘密鍵（配布ビルド前に 3_license_manager.bat で固有鍵へ変更推奨）
MASTER_SECRET = 'EB21-DEFAULT-MASTER-SECRET-CHANGE-BEFORE-PUBLIC-RELEASE-2026'

# 任意の .exe ビルド全体有効期限（YYYY-MM-DD 形式。空欄ならビルド全体期限なし）
# 4_build_exe_windows.bat または build_protected_exe.py --build-expires で自動設定可能
BUILD_EXPIRES_AT = ''

# 配布時のブラウザ保護オプション（右クリック・Ctrl+S/U/P/C・教材テキスト選択の抑止）
ANTI_COPY_UI = True

# 画面透かし（ウォーターマーク）表示（登録者名・ライセンスID・端末IDを薄く表示）
ENABLE_WATERMARK = True

# 失効済みライセンスID一覧（特定の流出キーを次回ビルドで無効化したい場合に追記）
REVOKED_LICENSE_IDS = []

# 任意のオンライン失効チェックURL（オフライン教室利用では空のままにしてください）
ONLINE_REVOCATION_URL = ''
