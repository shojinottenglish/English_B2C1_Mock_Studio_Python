"""
暗号化アセット保管庫 (assets.eb2)
==================================
配布用 .exe ビルド時に web/ および data/ 配下の全教材・UIファイルを
1 つの暗号化バイナリ (assets.eb2) へ封入し、実行時はディスクへ一切展開せず
メモリ (RAM) 上だけで復号・配信します。

※ 以下は安全のため絶対に封入しません:
   - user_data/（学習履歴 progress.json・ライセンス .eb2_license.dat・tts_cache 等）
   - admin_tools/（ライセンス発行ツール・発行台帳）
   - tests/, docs/, __pycache__/
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from . import build_config
from .crypto_box import open_bytes, seal_bytes

VAULT_FILENAME = 'assets.eb2'
VAULT_CONTEXT = b'eb2-b2c1-asset-vault-v1'
_ALLOWED_ROOTS = ('web', 'data')
_EXCLUDED_PARTS = frozenset({'user_data', 'admin_tools', 'tests', 'docs', '__pycache__'})


def pack_assets_to_vault(
    app_dir: Path,
    output_path: Path,
    secret: str | None = None,
) -> tuple[int, int, list[str]]:
    """
    web/ と data/ のみを暗号化バイナリ assets.eb2 へパッキングする。

    Returns:
        (file_count, encrypted_size_bytes, packed_relative_paths)
    """
    root_dir = Path(app_dir).resolve()
    out_path = Path(output_path)
    sec = secret if secret is not None else build_config.MASTER_SECRET

    buf = io.BytesIO()
    packed_paths: list[str] = []

    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel_root in _ALLOWED_ROOTS:
            base = root_dir / rel_root
            if not base.exists() or not base.is_dir():
                continue
            for p in sorted(base.rglob('*')):
                if not p.is_file():
                    continue
                if p.name.startswith('.') or p.suffix in ('.pyc', '.pyo'):
                    continue
                rel = p.relative_to(root_dir)
                if any(part in _EXCLUDED_PARTS or part.startswith('.') for part in rel.parts):
                    continue
                arc = rel.as_posix()
                zf.writestr(arc, p.read_bytes())
                packed_paths.append(arc)

    encrypted = seal_bytes(
        buf.getvalue(),
        sec + '|' + build_config.APP_BUILD_ID,
        context=VAULT_CONTEXT,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encrypted)
    return len(packed_paths), len(encrypted), packed_paths


class AssetVault:
    """暗号化 assets.eb2 をオンメモリ復号して提供する読み取り専用ストア。"""

    def __init__(self, vault_path: Path, secret: str | None = None):
        self.vault_path = Path(vault_path)
        self._files: dict[str, bytes] = {}
        self.loaded = False

        if self.vault_path.exists() and self.vault_path.is_file():
            sec = secret if secret is not None else build_config.MASTER_SECRET
            raw_zip = open_bytes(
                self.vault_path.read_bytes(),
                sec + '|' + build_config.APP_BUILD_ID,
                context=VAULT_CONTEXT,
            )
            with zipfile.ZipFile(io.BytesIO(raw_zip), 'r') as zf:
                for name in zf.namelist():
                    if not name.endswith('/'):
                        normalized = name.lstrip('/').replace('\\', '/')
                        self._files[normalized] = zf.read(name)
            self.loaded = True

    def get(self, rel_path: str) -> bytes | None:
        key = rel_path.lstrip('/').replace('\\', '/')
        return self._files.get(key)

    def has(self, rel_path: str) -> bool:
        return self.get(rel_path) is not None

    def list_prefix(self, prefix: str) -> list[str]:
        p = prefix.lstrip('/').replace('\\', '/')
        return sorted(k for k in self._files.keys() if k.startswith(p))
