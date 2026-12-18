#!/usr/bin/env python3
"""
大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）
配布保護版単体 .exe 自動ビルダー
=====================================================================
このスクリプトを実行すると、以下を全自動で行います:
  1. 実行時コードのみ（app.py, mock_engine/, security/）を一時ステージフォルダへ複製
     ※ admin_tools/, user_data/, tests/, docs/ は絶対にコピー・同梱しません！
  2. ステージ側 security/build_config.py に PROTECTED_RELEASE = True
     （および任意の --build-expires YYYY-MM-DD / --anti-copy-off）を焼き込み
  3. web/ と data/（全30回模擬試験データ＋傾向分析データ）を暗号化バイナリ assets.eb2 へ封入
     → 配布先でフォルダを見ても問題データやHTML/JSの生ファイルは一切見えない！
  4. 純Python生成の 32x32 RGBA .ico アイコンを付与し、PyInstaller (--onefile --noconsole) で
     単体実行ファイル EnglishB2C1MockStudio.exe をビルド
  5. 配布専用フォルダ dist_release/ に .exe と利用者向けガイドだけを出力
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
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
from security.asset_vault import VAULT_FILENAME, pack_assets_to_vault  # noqa: E402


def generate_app_ico(out_path: Path) -> None:
    """
    Pillow不要: ミッドナイトネイビー(#1e3a5f)＆ディープティール(#0f4c5c)＆ゴールド(#f59e0b)の
    32x32 RGBA .ico アイコン（B2バッジ意匠）を純Pythonで生成する。
    """
    w, h = 32, 32
    pixels = bytearray()

    # BGRA byte order for Windows ICO BMP payload
    TRANSPARENT = (0x00, 0x00, 0x00, 0x00)
    NAVY_TOP = (0x5F, 0x3A, 0x1E, 0xFF)      # #1e3a5f
    TEAL_BOT = (0x5C, 0x4C, 0x0F, 0xFF)      # #0f4c5c
    GOLD = (0x0B, 0x9E, 0xF5, 0xFF)          # #f59e0b
    EMERALD = (0x81, 0xB9, 0x10, 0xFF)       # #10b981
    WHITE = (0xFC, 0xFA, 0xF8, 0xFF)         # #f8fafc

    for y in range(h - 1, -1, -1):  # BMP bottom-up scanlines
        for x in range(w):
            dx = abs(x - 15.5)
            dy = abs(y - 15.5)

            corner_clip = (dx > 12.5 and dy > 12.5 and ((dx - 12.5) ** 2 + (dy - 12.5) ** 2) > 9.0)
            if dx > 14.5 or dy > 14.5 or corner_clip:
                color = TRANSPARENT
            else:
                inner_corner = (dx > 10.5 and dy > 10.5 and ((dx - 10.5) ** 2 + (dy - 10.5) ** 2) > 6.5)
                if dx > 12.5 or dy > 12.5 or inner_corner:
                    color = GOLD
                else:
                    color = TEAL_BOT if y >= 18 else NAVY_TOP

                    # Crisp white geometric 'B' (left, x: 7..14, y: 8..22)
                    is_b_left = (7 <= x <= 9 and 8 <= y <= 22)
                    is_b_top = (7 <= x <= 13 and 8 <= y <= 10)
                    is_b_mid = (7 <= x <= 13 and 14 <= y <= 16)
                    is_b_bot = (7 <= x <= 13 and 20 <= y <= 22)
                    is_b_ur = (12 <= x <= 14 and 9 <= y <= 14)
                    is_b_lr = (12 <= x <= 14 and 16 <= y <= 21)

                    # Crisp white geometric '2' (right, x: 17..24, y: 8..22)
                    is_2_top = (17 <= x <= 24 and 8 <= y <= 10)
                    is_2_ur = (22 <= x <= 24 and 10 <= y <= 15)
                    is_2_mid = (17 <= x <= 24 and 14 <= y <= 16)
                    is_2_ll = (17 <= x <= 19 and 16 <= y <= 21)
                    is_2_bot = (17 <= x <= 24 and 20 <= y <= 22)

                    # Emerald accent bar beneath B2 (x: 7..24, y: 24..25)
                    is_bar = (7 <= x <= 24 and 24 <= y <= 25)

                    if (
                        is_b_left or is_b_top or is_b_mid or is_b_bot or is_b_ur or is_b_lr
                        or is_2_top or is_2_ur or is_2_mid or is_2_ll or is_2_bot
                    ):
                        color = WHITE
                    elif is_bar:
                        color = EMERALD

            pixels.extend(color)

    and_mask = bytes(((w + 31) // 32) * 4 * h)
    bih = struct.pack('<IiiHHIIiiII', 40, w, h * 2, 1, 32, 0, len(pixels) + len(and_mask), 0, 0, 0, 0)
    img_data = bih + bytes(pixels) + and_mask
    ico_hdr = struct.pack('<HHH', 0, 1, 1)
    ico_dir = struct.pack('<BBBBHHII', w, h, 0, 0, 1, 32, len(img_data), 6 + 16)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(ico_hdr + ico_dir + img_data)


def discover_package_modules(stage_dir: Path, package_name: str) -> list[str]:
    """指定パッケージ配下の全 .py モジュールを列挙して --hidden-import 漏れを防ぐ。"""
    pkg_dir = stage_dir / package_name
    modules: list[str] = []
    if not pkg_dir.exists():
        return modules
    modules.append(package_name)
    for py_file in sorted(pkg_dir.rglob('*.py')):
        if '__pycache__' in py_file.parts:
            continue
        rel = py_file.relative_to(stage_dir).with_suffix('')
        parts = list(rel.parts)
        if parts[-1] == '__init__':
            parts = parts[:-1]
        mod_name = '.'.join(parts)
        if mod_name and mod_name not in modules:
            modules.append(mod_name)
    return modules


def validate_build_expires(raw_date: str) -> str:
    cleaned = str(raw_date or '').strip()
    if not cleaned:
        return ''
    try:
        dt = datetime.datetime.strptime(cleaned, '%Y-%m-%d')
    except ValueError as exc:
        raise ValueError(
            f'--build-expires は YYYY-MM-DD 形式で指定してください（指定値: {cleaned!r}）。'
        ) from exc
    return dt.strftime('%Y-%m-%d')


def main() -> None:
    parser = argparse.ArgumentParser(
        description='大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）保護済み単体 .exe ビルドツール'
    )
    parser.add_argument(
        '--name',
        default='EnglishB2C1MockStudio',
        help='出力実行ファイル名 (既定: EnglishB2C1MockStudio)',
    )
    parser.add_argument(
        '--build-expires',
        default='',
        help='任意の .exe ビルド全体有効期限 (YYYY-MM-DD、空欄なら無期限)',
    )
    parser.add_argument('--console', action='store_true', help='デバッグ用にコンソール窓を表示する')
    parser.add_argument('--anti-copy-off', action='store_true', help='ブラウザ右クリック/選択抑止をOFFにする')
    args = parser.parse_args()

    try:
        build_expires_at = validate_build_expires(args.build_expires)
    except ValueError as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        sys.exit(2)

    print('=' * 72)
    print('  大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）')
    print('  配布保護版 単体 .exe 自動ビルド開始')
    print('=' * 72)
    if build_expires_at:
        print(f'  ビルド全体有効期限 (BUILD_EXPIRES_AT): {build_expires_at}')
    else:
        print('  ビルド全体有効期限 (BUILD_EXPIRES_AT): なし（個別ライセンスキー期限に従う）')

    if 'DEFAULT-MASTER-SECRET' in build_config.MASTER_SECRET:
        print('\n⚠️ 警告: MASTER_SECRET が初期値のままです！')
        print('   本番配布前に `3_license_manager.bat`（メニュー [4]）で')
        print('   あなた専用の秘密鍵を作成しておくことを強くおすすめします。\n')

    stage_dir = Path(tempfile.mkdtemp(prefix='eb2_b2c1_exe_build_'))
    try:
        # 1. Copy ONLY runtime code (NEVER admin_tools/, user_data/, tests/, docs/)
        shutil.copy2(APP_DIR / 'app.py', stage_dir / 'app.py')
        shutil.copytree(
            APP_DIR / 'mock_engine',
            stage_dir / 'mock_engine',
            ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyo'),
        )
        shutil.copytree(
            APP_DIR / 'security',
            stage_dir / 'security',
            ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyo'),
        )

        # 2. Bake PROTECTED_RELEASE = True (and optional BUILD_EXPIRES_AT / ANTI_COPY_UI)
        cfg_file = stage_dir / 'security' / 'build_config.py'
        cfg_txt = cfg_file.read_text(encoding='utf-8')
        cfg_txt = re.sub(
            r'^PROTECTED_RELEASE\s*=\s*(?:True|False)',
            'PROTECTED_RELEASE = True',
            cfg_txt,
            flags=re.M,
        )
        if build_expires_at:
            cfg_txt = re.sub(
                r"^BUILD_EXPIRES_AT\s*=\s*['\"][^'\"]*['\"]",
                f"BUILD_EXPIRES_AT = '{build_expires_at}'",
                cfg_txt,
                flags=re.M,
            )
        if args.anti_copy_off:
            cfg_txt = re.sub(
                r'^ANTI_COPY_UI\s*=\s*(?:True|False)',
                'ANTI_COPY_UI = False',
                cfg_txt,
                flags=re.M,
            )
        cfg_file.write_text(cfg_txt, encoding='utf-8')

        # 3. Encrypt web/ and data/ into assets.eb2 (NEVER user_data/, admin_tools/, tests/, docs/)
        vault_out = stage_dir / VAULT_FILENAME
        f_cnt, v_size, packed_list = pack_assets_to_vault(
            APP_DIR,
            vault_out,
            secret=build_config.MASTER_SECRET,
        )
        exam_cnt = sum(1 for p in packed_list if p.startswith('data/exams/'))
        print(f'[1/3] 教材・Webアセット暗号化完了: {f_cnt}ファイル → {VAULT_FILENAME} ({v_size / 1024:.1f} KB)')
        print(f'      封入模擬試験データ: {exam_cnt}回分 + 傾向分析データ + Web UI一式')
        print('      ※ user_data/・admin_tools/・tests/・docs/ は安全のため完全除外済みです。')

        # 4. Generate custom 32x32 .ico icon without Pillow
        ico_path = stage_dir / 'app_icon.ico'
        generate_app_ico(ico_path)

        # 5. Collect all hidden imports for mock_engine and security
        hidden_imports: list[str] = []
        for pkg in ('mock_engine', 'security'):
            hidden_imports.extend(discover_package_modules(stage_dir, pkg))

        sep = ';' if os.name == 'nt' else ':'
        pyi_cmd = [
            sys.executable, '-m', 'PyInstaller',
            '--noconfirm',
            '--clean',
            '--onefile',
            '--name', args.name,
            '--icon', str(ico_path),
            '--add-data', f'{vault_out}{sep}.',
            '--paths', str(stage_dir),
            '--exclude-module', 'admin_tools',
            '--collect-submodules', 'mock_engine',
            '--collect-submodules', 'security',
        ]
        for mod in hidden_imports:
            pyi_cmd.extend(['--hidden-import', mod])
        pyi_cmd.extend([
            '--distpath', str(stage_dir / 'dist'),
            '--workpath', str(stage_dir / 'build'),
            '--specpath', str(stage_dir),
            str(stage_dir / 'app.py'),
        ])
        if not args.console:
            pyi_cmd.insert(4, '--noconsole')

        print(f'[2/3] PyInstaller で単体実行ファイル ({args.name}) をビルド中...')
        print('      同梱モジュール: ' + ', '.join(hidden_imports))
        subprocess.run(pyi_cmd, check=True)

        # 6. Output ONLY <name>.exe + Japanese user guide into dist_release/
        release_dir = APP_DIR / 'dist_release'
        release_dir.mkdir(parents=True, exist_ok=True)
        exe_ext = '.exe' if os.name == 'nt' else ''
        built_bin = stage_dir / 'dist' / f'{args.name}{exe_ext}'
        target_bin = release_dir / f'{args.name}{exe_ext}'
        shutil.copy2(built_bin, target_bin)

        build_exp_note = (
            f'   - 本配布版アプリ全体の利用期限: {build_expires_at} まで\n'
            if build_expires_at
            else ''
        )
        guide = release_dir / '起動とライセンス認証ガイド.txt'
        guide.write_text(
            '==================================================================\n'
            '  大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1）\n'
            '  (English B2-C1 Mock Studio)\n'
            '  ご利用・ライセンス認証ガイド\n'
            '==================================================================\n\n'
            f'1. {args.name}{exe_ext} をダブルクリックして起動してください。\n'
            '   （自動でブラウザが開きます。初回は起動に数秒かかる場合があります）\n'
            '   ※ Windows で「Windows によってPCが保護されました」と表示された場合は、\n'
            '     「詳細情報」→「実行」を押して起動してください。\n\n'
            '2. 初回起動時は「ライセンス認証画面」が表示されます。\n'
            '   - 管理者（先生）から発行されたライセンスキー（EB21.〜）を入力して\n'
            '     「ライセンスキーを認証して起動する」を押してください。\n'
            '   - PC専用キーの発行が必要な場合は、認証画面に表示される\n'
            '     「このPCの端末ID (PC-XXXX-XXXX-XXXX)」をコピーして管理者へお知らせください。\n\n'
            '3. 学習データの保存場所:\n'
            '   - 解答履歴・途中保存・間違い直しノート・語彙習熟度・音声設定は\n'
            '     このアプリと同じフォルダ内に自動作成される user_data フォルダへ保存されます。\n\n'
            '4. 注意事項:\n'
            '   - 本アプリは端末固有ライセンスおよび利用期限で保護されています。\n'
            + build_exp_note +
            '   - 別のPCへコピーしても起動できません。\n'
            '   - PCのシステム時計を過去へ戻すと保護機能が作動し起動ロックされます。\n',
            encoding='utf-8',
        )

        print('\n' + '=' * 72)
        print('  ✅ 配布保護版 実行ファイルのビルドが完了しました！')
        print('=' * 72)
        print(f'  出力ファイル : {target_bin}')
        print(f'  利用者ガイド : {guide}')
        print(f'  配布フォルダ : {release_dir}')
        print('  ※ dist_release/ の中身だけを配布してください。')
        print('  ※ admin_tools/ と security/build_config.py は絶対に配布しないでください！')
        print('=' * 72)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
