#!/bin/bash
cd "$(dirname "$0")"
echo "===================================================================="
echo "  大学中級レベル英語 一次模擬試験スタジオ (English B2-C1 Mock Studio)"
echo "  超自然AIニューラル日英音声パック (edge-tts / 英語10種＋日本語7種) セットアップ"
echo "===================================================================="
echo ""
echo "ネイティブ英語10種（Ava・Andrew・Brian・Jenny・Guy・Aria・Sonia・Ryan・Natasha・William）と"
echo "日本語7種（ナナミ・ケイタ・アオイ・ダイチ・マユ・ナオキ・シオリ）の自然なAIニューラル音声を"
echo "有効化するため edge-tts をインストールします。"
echo "リスニング本番の男女会話・パッセージ講義・Real-Lifeアナウンス音声やMP3保存が利用できるようになります。"
echo ""

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 が見つかりませんでした。Python 3.10以降をインストールしてください。"
  echo "https://www.python.org/downloads/"
  read -r -p "Enterキーを押すと閉じます..."
  exit 1
fi

echo "[Step 1/2] edge-tts をインストール中..."
if python3 -m pip install --upgrade edge-tts 2>/dev/null; then
  echo "[OK] インストール完了"
elif python3 -m pip install --user --upgrade edge-tts 2>/dev/null; then
  echo "[OK] ユーザー領域へインストール完了"
elif python3 -m pip install --break-system-packages --upgrade edge-tts; then
  echo "[OK] インストール完了"
else
  echo ""
  echo "[ERROR] edge-tts のインストールに失敗しました。インターネット接続をご確認ください。"
  read -r -p "Enterキーを押すと閉じます..."
  exit 1
fi

echo ""
echo "[Step 2/2] 動作確認中..."
if python3 -c "import edge_tts; print('[OK] edge-tts の読み込みに成功しました！')"; then
  echo ""
  echo "===================================================================="
  echo "  ✅ 英語10種＋日本語7種のAIニューラル音声が使えるようになりました！"
  echo "  start_mac.command でアプリ（ポート8795）を起動すると、"
  echo "  自動でAIニューラル音声（男女別リスニング＆日英クリック音読）が有効になります。"
  echo "===================================================================="
else
  echo "[ERROR] edge-tts の確認に失敗しました。"
fi
echo ""
read -r -p "Enterキーを押すと閉じます..."
