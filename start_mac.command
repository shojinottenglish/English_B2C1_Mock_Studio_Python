#!/bin/bash
cd "$(dirname "$0")"
echo "===================================================================="
echo "  English B2-C1 Mock Studio — Port 8795"
echo "  大学中級レベル英語 一次模擬試験スタジオ（全30回・音声＆A3二段Word対応）"
echo "===================================================================="
if command -v python3 >/dev/null 2>&1; then
  python3 app.py "$@"
else
  echo "[ERROR] python3 が見つかりませんでした。Python 3.10以降をインストールしてください。"
  echo "https://www.python.org/downloads/"
  read -r -p "Enterキーを押すと閉じます..."
  exit 1
fi
