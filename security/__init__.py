"""
大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）
セキュリティ＆ライセンス保護パッケージ
"""
from . import build_config
from .asset_vault import VAULT_FILENAME, AssetVault, pack_assets_to_vault
from .crypto_box import (
    get_machine_fingerprint,
    open_bytes,
    open_json,
    seal_bytes,
    seal_json,
)
from .license_guard import (
    KEY_PREFIX,
    LICENSE_FILENAME,
    LicenseGuard,
    create_license_key,
    sign_license_payload,
    verify_license_key_signature,
)

__all__ = [
    'build_config',
    'VAULT_FILENAME',
    'AssetVault',
    'pack_assets_to_vault',
    'get_machine_fingerprint',
    'open_bytes',
    'open_json',
    'seal_bytes',
    'seal_json',
    'KEY_PREFIX',
    'LICENSE_FILENAME',
    'LicenseGuard',
    'create_license_key',
    'sign_license_payload',
    'verify_license_key_signature',
]
