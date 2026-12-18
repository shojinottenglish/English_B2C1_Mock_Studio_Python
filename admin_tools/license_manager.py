#!/usr/bin/env python3
"""
大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）
管理者専用ライセンス発行・検証ツール
======================================================================
※ このフォルダ (admin_tools/) は先生・配布者専用です。
  配布先の生徒・利用者には絶対に渡さないでください！

使い方 (対話メニュー):
  python3 admin_tools/license_manager.py

使い方 (コマンド例):
  # 1) 期限付き・初回PC自動ロックの受講者用キーを発行
  python3 admin_tools/license_manager.py issue --name "山田太郎" --plan student --expires 2027-03-31 --bind-first-pc

  # 2) 14日間＆20回までの体験版キーを発行
  python3 admin_tools/license_manager.py issue --name "体験版ユーザー" --plan trial --trial-days 14 --max-launches 20

  # 3) 特定PC専用のコピー不可キーを発行（相手から端末IDを聞いて指定）
  python3 admin_tools/license_manager.py issue --name "〇〇大学 英語特講PC1" --plan school --machine PC-1234-ABCD-5678 --expires 2028-03-31

  # 4) 発行済みキーの検証・中身確認
  python3 admin_tools/license_manager.py verify EB21.xxxx.yyyy

  # 5) 発行履歴（台帳）一覧を表示
  python3 admin_tools/license_manager.py list

  # 6) 配布ビルド用の秘密鍵を新規ランダム生成（初回配布前に推奨）
  python3 admin_tools/license_manager.py rotate-secret

  # 7) このPCの端末IDを表示
  python3 admin_tools/license_manager.py my-machine-id
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
import time
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, 'reconfigure'):
        try:
            _stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from security import build_config  # noqa: E402
from security.crypto_box import get_machine_fingerprint  # noqa: E402
from security.license_guard import (  # noqa: E402
    KEY_PREFIX,
    create_license_key,
    verify_license_key_signature,
)

LOG_FILE = Path(__file__).resolve().parent / 'issued_licenses_log.jsonl'
PLAN_CHOICES = ('trial', 'student', 'school', 'master', 'standard')


def log_issued(key_str: str, payload: dict) -> dict:
    """発行済みキーとペイロードを admin_tools/issued_licenses_log.jsonl へ追記記録する。"""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        'issued_at_iso': time.strftime('%Y-%m-%d %H:%M:%S'),
        'payload': payload,
        'key': key_str,
    }
    with LOG_FILE.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return rec


def load_issued_log(limit: int = 50) -> list[dict]:
    """発行台帳の最新レコードを新しい順で返す。"""
    if not LOG_FILE.exists():
        return []
    items: list[dict] = []
    for line in LOG_FILE.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except Exception:
            continue
    items.reverse()
    return items[:limit] if limit > 0 else items


def rotate_secret_in_config() -> str:
    """新しいランダム MASTER_SECRET を生成し security/build_config.py を書き換える。"""
    new_secret = 'EB21-SEC-' + secrets.token_hex(24).upper()
    cfg_path = APP_DIR / 'security' / 'build_config.py'
    txt = cfg_path.read_text(encoding='utf-8')
    updated, count = re.subn(
        r"^MASTER_SECRET\s*=\s*['\"][^'\"]+['\"]",
        f"MASTER_SECRET = '{new_secret}'",
        txt,
        count=1,
        flags=re.M,
    )
    if count != 1:
        raise RuntimeError('security/build_config.py 内の MASTER_SECRET 行が見つかりませんでした。')
    cfg_path.write_text(updated, encoding='utf-8')
    build_config.MASTER_SECRET = new_secret
    return new_secret


def print_key_card(key_str: str, payload: dict) -> None:
    print('\n' + '=' * 72)
    print('  🔐 ライセンスキーを発行しました（以下を利用者へ渡してください）')
    print('=' * 72)
    print(f"  ライセンスID   : {payload['license_id']}")
    print(f"  使用者・団体名 : {payload['licensee']}")
    print(f"  プラン         : {payload['plan']}")
    print(f"  有効期限(固定) : {payload.get('expires_at') or '無期限'}")
    print(f"  初回起動期限   : {str(payload['trial_days']) + '日間' if payload.get('trial_days') else '指定なし'}")
    pc_lock_desc = (
        payload.get('machine_id')
        or ('初回起動PCへ自動ロック' if payload.get('bind_first_pc') else 'なし（共有PC向け）')
    )
    print(f'  PC固有ロック   : {pc_lock_desc}')
    print(f"  起動回数上限   : {str(payload['max_launches']) + '回' if payload.get('max_launches') else '無制限'}")
    print(f"  画面透かし     : {'ON' if payload.get('watermark') else 'OFF'}")
    if payload.get('note'):
        print(f"  メモ           : {payload['note']}")
    print('-' * 72)
    print('  【ライセンスキー】')
    print(f'  {key_str}')
    print('=' * 72)
    print(f'  ※ 発行台帳へ記録済み: {LOG_FILE}\n')


def print_issued_list(limit: int = 20) -> None:
    items = load_issued_log(limit=limit)
    if not items:
        print('\nまだ発行履歴はありません。\n')
        return
    print(f'\n--- 発行履歴（最新 {len(items)} 件 / 新しい順）---')
    for rec in items:
        p = rec.get('payload') or {}
        pc_lock = p.get('machine_id') or ('自動ロック' if p.get('bind_first_pc') else 'なし')
        exp = p.get('expires_at') or (f"初回{p['trial_days']}日" if p.get('trial_days') else '無期限')
        ml = f"{p['max_launches']}回" if p.get('max_launches') else '無制限'
        print(
            f"  {rec.get('issued_at_iso', '')} | {p.get('license_id', '')} | {p.get('licensee', '')} "
            f"| {p.get('plan', '')} | 期限:{exp} | 回数:{ml} | PC:{pc_lock}"
        )
    print()


def interactive_menu() -> None:
    print('=' * 72)
    print('  大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）')
    print('  管理者専用ライセンス発行・検証ツール')
    print('=' * 72)
    print(f'  このPCの端末ID : {get_machine_fingerprint()}')
    if 'DEFAULT-MASTER-SECRET' in build_config.MASTER_SECRET:
        print('  ⚠️ 注意: MASTER_SECRET が初期値のままです。他人へ配布する前に [4] で専用秘密鍵へ更新することを強く推奨します！')
    print()

    while True:
        print('操作を選んでください:')
        print('  [1] ライセンスキーを新規発行する（期限・PCロック・体験版・回数制限）')
        print('  [2] 発行済みライセンスキーを検証・中身確認する')
        print('  [3] 発行履歴（台帳）を見る')
        print('  [4] 秘密鍵 (MASTER_SECRET) を新規ランダム生成する（配布前推奨）')
        print('  [5] このPCの端末IDを再表示する')
        print('  [0] 終了')
        choice = input('\n番号を入力 > ').strip()

        if choice == '0':
            break
        elif choice == '1':
            name = input('使用者名 / 学校名 / クラス名 (例: 〇〇大学 英語特講クラス): ').strip() or 'Licensed User'
            plan = input('プラン [student / school / trial / master] (既定: student): ').strip() or 'student'
            if plan not in PLAN_CHOICES:
                print(f'⚠️ 未定義プランのため student として続行します（有効: {", ".join(PLAN_CHOICES)}）。')
                plan = 'student'
            exp = input('有効期限 YYYY-MM-DD (無期限なら空欄Enter, 例: 2027-03-31): ').strip() or None
            td_raw = input('初回起動からの有効日数 (指定なしなら空欄Enter, 例: 14): ').strip()
            trial_days = int(td_raw) if td_raw.isdigit() else None
            mid = input('指定PCの端末ID (例: PC-XXXX-XXXX-XXXX / 初回PC自動ロックなら空欄Enter): ').strip() or None
            bind_first = True
            if not mid:
                bf = input('初回アクティベーションしたPCへ自動ロック（コピー禁止）にしますか？ [Y/n]: ').strip().lower()
                bind_first = (bf != 'n')
            ml_raw = input('最大起動回数 (無制限なら空欄Enter, 例: 20): ').strip()
            max_launches = int(ml_raw) if ml_raw.isdigit() else None
            wm_raw = input('画面に透かし（登録者名・ID・端末ID）を表示しますか？ [Y/n]: ').strip().lower()
            watermark = (wm_raw != 'n')
            note = input('管理メモ (任意): ').strip()

            try:
                key_str, payload = create_license_key(
                    licensee=name,
                    plan=plan,
                    expires_at=exp,
                    trial_days=trial_days,
                    machine_id=mid,
                    bind_first_pc=bind_first,
                    max_launches=max_launches,
                    watermark=watermark,
                    note=note,
                )
            except ValueError as exc:
                print(f'\n❌ 入力エラー: {exc}\n')
                continue
            log_issued(key_str, payload)
            print_key_card(key_str, payload)
        elif choice == '2':
            k = input(f'検証したいライセンスキー ({KEY_PREFIX}.〜) を貼り付け > ').strip()
            try:
                p = verify_license_key_signature(k)
                print('\n✅ 署名検証 OK！ 内容:')
                print(json.dumps(p, ensure_ascii=False, indent=2) + '\n')
            except Exception as exc:
                print(f'\n❌ 無効なキー: {exc}\n')
        elif choice == '3':
            print_issued_list(limit=20)
        elif choice == '4':
            yn = input(
                '⚠️ 新しい秘密鍵へ切り替えると、旧秘密鍵で発行したキーは無効になります。続行しますか？ [y/N]: '
            ).strip().lower()
            if yn == 'y':
                ns = rotate_secret_in_config()
                print(
                    f'\n✅ 新しい MASTER_SECRET を security/build_config.py に保存しました！\n'
                    f'   {ns}\n'
                    f'   この状態で 4_build_exe_windows.bat を実行して EnglishB2C1MockStudio.exe をビルドしてください。\n'
                )
        elif choice == '5':
            print(f'\nこのPCの端末ID: {get_machine_fingerprint()}\n')


def main() -> None:
    parser = argparse.ArgumentParser(
        description='大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）管理者ライセンス発行ツール'
    )
    sub = parser.add_subparsers(dest='cmd')

    p_iss = sub.add_parser('issue', help='ライセンスキーを発行')
    p_iss.add_argument('--name', required=True, help='使用者名・学校名・団体名')
    p_iss.add_argument('--plan', default='student', choices=list(PLAN_CHOICES))
    p_iss.add_argument('--expires', default=None, help='有効期限 YYYY-MM-DD')
    p_iss.add_argument('--trial-days', type=int, default=None, help='初回起動からの有効日数')
    p_iss.add_argument('--machine', default=None, help='特定PC固有の端末ID (PC-XXXX-XXXX-XXXX)')
    p_iss.add_argument('--bind-first-pc', action='store_true', default=True, help='初回起動PCに自動ロック（既定ON）')
    p_iss.add_argument('--no-pc-lock', action='store_true', help='PCロックを無効化（教室共有PC向け）')
    p_iss.add_argument('--max-launches', type=int, default=None, help='最大起動回数')
    p_iss.add_argument('--no-watermark', action='store_true', help='画面透かしをOFF')
    p_iss.add_argument('--note', default='', help='管理用メモ')

    p_ver = sub.add_parser('verify', help='ライセンスキーを検証')
    p_ver.add_argument('key', help=f'{KEY_PREFIX}.〜 で始まるキー')

    sub.add_parser('rotate-secret', help='新しいランダム MASTER_SECRET を生成して build_config.py を更新')
    sub.add_parser('my-machine-id', help='このPCの端末IDを表示')

    p_list = sub.add_parser('list', help='発行履歴（台帳）を表示')
    p_list.add_argument('--limit', type=int, default=20, help='表示件数（既定: 20）')

    args = parser.parse_args()
    if not args.cmd:
        interactive_menu()
        return

    if args.cmd == 'my-machine-id':
        print(get_machine_fingerprint())
        return

    if args.cmd == 'rotate-secret':
        ns = rotate_secret_in_config()
        print(f'Rotated MASTER_SECRET -> {ns}')
        return

    if args.cmd == 'verify':
        p = verify_license_key_signature(args.key)
        print(json.dumps(p, ensure_ascii=False, indent=2))
        return

    if args.cmd == 'list':
        print_issued_list(limit=args.limit)
        return

    if args.cmd == 'issue':
        key_str, payload = create_license_key(
            licensee=args.name,
            plan=args.plan,
            expires_at=args.expires,
            trial_days=args.trial_days,
            machine_id=args.machine,
            bind_first_pc=not args.no_pc_lock,
            max_launches=args.max_launches,
            watermark=not args.no_watermark,
            note=args.note,
        )
        log_issued(key_str, payload)
        print_key_card(key_str, payload)


if __name__ == '__main__':
    main()
