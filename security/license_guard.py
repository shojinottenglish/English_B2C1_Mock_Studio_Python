"""
大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1 / English B2-C1 Mock Studio）
ライセンス保護・期限管理・コピー防止エンジン
====================================================================
対応機能:
  1. HMAC-SHA256 署名付きオフライン・ライセンスキー (EB21.<payload>.<sig>)
  2. PC固有ハードウェアIDロック（指定PC専用キー / 初回起動自動ロック）
  3. 有効期限チェック（固定日 YYYY-MM-DD ＆ 初回起動から N 日間体験）
  4. ビルド全体有効期限チェック（BUILD_EXPIRES_AT + アンカー時刻照合で時計戻し回避を防止）
  5. PC時計巻き戻し検知（アプリフォルダ＋OSユーザー領域の二重暗号アンカー）
  6. 最大起動回数制限（体験版での回数制限）
  7. 失効リスト（ローカル内蔵＋任意のオンライン失効URL）
  8. 画面透かし（登録者名・ライセンスID・端末ID・期限）＆ 再配布封印
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.request
from pathlib import Path

from . import build_config
from .crypto_box import get_machine_fingerprint, open_json, seal_json

KEY_PREFIX = 'EB21'
LICENSE_FILENAME = '.eb2_license.dat'
LICENSE_CONTEXT = b'eb21-b2c1-license-vault-v1'
ANCHOR_CONTEXT = b'eb21-b2c1-clock-anchor-v1'
CLOCK_SKEW_TOLERANCE_SEC = 600  # 10分以内の軽微な時計補正は許容


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _b64u_decode(s: str) -> bytes:
    pad = '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode('ascii'))


def _parse_expiry_epoch(date_str: str) -> int:
    """YYYY-MM-DD をその日の 23:59:59 UTC タイムスタンプに変換する。"""
    cleaned = str(date_str or '').strip()
    dt = datetime.datetime.strptime(cleaned, '%Y-%m-%d')
    dt_end = dt.replace(hour=23, minute=59, second=59, tzinfo=datetime.timezone.utc)
    return int(dt_end.timestamp())


def _normalize_date_str(date_str: str | None) -> str | None:
    if date_str is None:
        return None
    cleaned = str(date_str).strip()
    if not cleaned:
        return None
    dt = datetime.datetime.strptime(cleaned, '%Y-%m-%d')
    return dt.strftime('%Y-%m-%d')


def sign_license_payload(payload: dict, secret: str | None = None) -> str:
    """管理者ツール用: ペイロード辞書から改ざん不可な EB21 ライセンスキー文字列を発行する。"""
    sec = (secret if secret is not None else build_config.MASTER_SECRET).encode('utf-8')
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')
    p_b64 = _b64u_encode(raw)
    sig = hmac.new(sec, f'{KEY_PREFIX}.{p_b64}'.encode('ascii'), hashlib.sha256).digest()[:24]
    return f'{KEY_PREFIX}.{p_b64}.{_b64u_encode(sig)}'


def verify_license_key_signature(key_str: str, secret: str | None = None) -> dict:
    """ライセンスキーのフォーマットと HMAC-SHA256 署名を定数時間検証してペイロードを返す。"""
    cleaned = ''.join(str(key_str or '').split())
    parts = cleaned.split('.')
    if len(parts) != 3 or parts[0] != KEY_PREFIX:
        raise ValueError(
            f'ライセンスキーの形式が正しくありません（{KEY_PREFIX}.〜 で始まるキーを入力してください）。'
        )
    _, p_b64, s_b64 = parts
    sec = (secret if secret is not None else build_config.MASTER_SECRET).encode('utf-8')
    expected = hmac.new(sec, f'{KEY_PREFIX}.{p_b64}'.encode('ascii'), hashlib.sha256).digest()[:24]
    try:
        given = _b64u_decode(s_b64)
        payload = json.loads(_b64u_decode(p_b64).decode('utf-8'))
    except Exception as exc:
        raise ValueError('ライセンスキーのデコードに失敗しました。') from exc

    if not hmac.compare_digest(expected, given):
        raise ValueError('ライセンスキーの署名が無効です（キーの誤入力・別ビルド用キー・または改ざん）。')
    if not isinstance(payload, dict) or not payload.get('license_id'):
        raise ValueError('ライセンスデータに必須項目が不足しています。')
    return payload


def create_license_key(
    licensee: str,
    plan: str = 'standard',
    expires_at: str | None = None,
    trial_days: int | None = None,
    machine_id: str | None = None,
    bind_first_pc: bool = True,
    max_launches: int | None = None,
    modules: list[str] | None = None,
    watermark: bool = True,
    note: str = '',
    license_id: str | None = None,
    secret: str | None = None,
) -> tuple[str, dict]:
    """各種制限オプションを組み合わせた署名付き EB21 ライセンスキーを生成する。"""
    norm_exp = _normalize_date_str(expires_at)
    norm_trial = int(trial_days) if trial_days not in (None, '', 0, '0') else None
    if norm_trial is not None and norm_trial <= 0:
        raise ValueError('初回起動からの有効日数は 1 以上の整数で指定してください。')
    norm_max_launches = int(max_launches) if max_launches not in (None, '', 0, '0') else None
    if norm_max_launches is not None and norm_max_launches <= 0:
        raise ValueError('最大起動回数は 1 以上の整数で指定してください。')
    norm_machine = str(machine_id).strip().upper() if machine_id and str(machine_id).strip() else None
    lid = license_id or f'LIC-{time.strftime("%Y%m")}-{secrets.token_hex(3).upper()}'
    payload = {
        'license_id': lid,
        'licensee': str(licensee or '').strip() or 'Licensed User',
        'plan': str(plan or 'standard').strip() or 'standard',
        'issued_at': int(time.time()),
        'expires_at': norm_exp,
        'trial_days': norm_trial,
        'machine_id': norm_machine,
        'bind_first_pc': bool(bind_first_pc),
        'max_launches': norm_max_launches,
        'modules': list(modules) if modules else ['all'],
        'watermark': bool(watermark),
        'note': str(note or '').strip(),
    }
    return sign_license_payload(payload, secret=secret), payload


def _get_os_anchor_path(build_id: str) -> Path:
    """ユーザーホーム / LocalAppData 側の隠し副次アンカーファイルパスを返す。"""
    h = hashlib.sha256(f'eb2-anchor:{build_id}'.encode('utf-8')).hexdigest()[:16]
    if os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'EMS_B2C1_Mock_Guard'
    else:
        base = Path.home() / '.config' / 'ems_b2c1_mock_guard'
    return base / f'.anchor_{h}.dat'


class LicenseGuard:
    """起動時・APIアクセス時のライセンス検証・ビルド期限・コピー防止・時計巻き戻し検知を一括管理する。"""

    def __init__(
        self,
        user_data_dir: Path,
        protected_mode: bool | None = None,
        secret: str | None = None,
        build_expires_at: str | None = None,
    ):
        self.user_data_dir = Path(user_data_dir)
        self.protected_mode = (
            bool(build_config.PROTECTED_RELEASE)
            if protected_mode is None
            else bool(protected_mode)
        )
        self.secret = secret if secret is not None else build_config.MASTER_SECRET
        raw_build_exp = (
            build_config.BUILD_EXPIRES_AT
            if build_expires_at is None
            else build_expires_at
        )
        self.build_expires_at = str(raw_build_exp or '').strip()
        self.build_id = build_config.APP_BUILD_ID
        self.machine_id = get_machine_fingerprint()
        self.vault_path = self.user_data_dir / LICENSE_FILENAME
        self.anchor_path = _get_os_anchor_path(self.build_id)
        self._machine_secret = f'{self.secret}|MACHINE|{self.machine_id}|{self.build_id}'
        self._online_revoked_cache: set[str] | None = None
        self._status = self._evaluate(count_launch=True)

    def _read_encrypted(self, path: Path, context: bytes) -> tuple[dict | None, str | None]:
        if not path.exists():
            return None, None
        try:
            data = open_json(path.read_bytes(), self._machine_secret, context=context)
            return data if isinstance(data, dict) else None, None
        except Exception as exc:
            return None, str(exc)

    def _write_encrypted(self, path: Path, data: dict, context: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = seal_json(data, self._machine_secret, context=context)
        tmp = path.with_suffix(path.suffix + '.tmp')
        tmp.write_bytes(blob)
        os.replace(tmp, path)

    def _fetch_online_revocations(self) -> set[str]:
        local_revoked = set(build_config.REVOKED_LICENSE_IDS or [])
        if self._online_revoked_cache is None:
            online_revoked: set[str] = set()
            url = (build_config.ONLINE_REVOCATION_URL or '').strip()
            if url:
                try:
                    with urllib.request.urlopen(url, timeout=3) as resp:
                        body = json.loads(resp.read().decode('utf-8'))
                        if isinstance(body, list):
                            online_revoked.update(str(x) for x in body)
                        elif isinstance(body, dict) and isinstance(body.get('revoked'), list):
                            online_revoked.update(str(x) for x in body['revoked'])
                except Exception:
                    pass
            self._online_revoked_cache = online_revoked
        return local_revoked | self._online_revoked_cache

    def _is_default_secret(self) -> bool:
        return 'DEFAULT-MASTER-SECRET' in self.secret

    def _build_locked_status(
        self,
        reason_code: str,
        message: str,
        payload: dict | None = None,
        launches_used: int = 0,
    ) -> dict:
        return {
            'protectedMode': self.protected_mode,
            'authorized': not self.protected_mode,
            'licenseValid': False,
            'reasonCode': reason_code,
            'message': message,
            'machineId': self.machine_id,
            'antiCopyUi': bool(self.protected_mode and build_config.ANTI_COPY_UI),
            'watermark': False,
            'watermarkText': '',
            'allowedModules': ['all'] if not self.protected_mode else [],
            'license': payload,
            'daysRemaining': None,
            'launchesUsed': launches_used,
            'launchesRemaining': None,
            'buildExpiresAt': self.build_expires_at or None,
            'isDefaultSecret': self._is_default_secret(),
            'canIssueKeys': not self.protected_mode,
        }

    def _collect_global_last_seen(self, vault: dict | None, anchor: dict | None) -> int:
        candidates = [0]
        if isinstance(vault, dict):
            candidates.append(int(vault.get('last_seen_utc') or 0))
        if isinstance(anchor, dict):
            candidates.append(int(anchor.get('global_last_seen_utc') or 0))
            licenses_map = anchor.get('licenses')
            if isinstance(licenses_map, dict):
                for rec in licenses_map.values():
                    if isinstance(rec, dict):
                        candidates.append(int(rec.get('last_seen_utc') or 0))
        return max(candidates)

    def _check_build_expiry(self, now: int, global_last_seen: int) -> tuple[int | None, dict | None]:
        """ビルド全体有効期限 (BUILD_EXPIRES_AT) を現在時刻とアンカー最終時刻の両方で検証する。"""
        if not self.build_expires_at:
            return None, None
        try:
            build_exp_epoch = _parse_expiry_epoch(self.build_expires_at)
        except Exception:
            return None, self._build_locked_status(
                'BUILD_EXPIRED',
                'ビルド全体有効期限の設定書式が不正です。管理者へお問い合わせください。',
            )
        effective_now = max(now, global_last_seen)
        if effective_now > build_exp_epoch:
            return build_exp_epoch, self._build_locked_status(
                'BUILD_EXPIRED',
                f'この配布版アプリの全体利用期限（{self.build_expires_at}）を過ぎています。管理者から最新版のアプリを入手してください。',
            )
        return build_exp_epoch, None

    def _evaluate(self, count_launch: bool = False) -> dict:
        now = int(time.time())
        vault, vault_err = self._read_encrypted(self.vault_path, LICENSE_CONTEXT)
        anchor, _anchor_err = self._read_encrypted(self.anchor_path, ANCHOR_CONTEXT)
        global_last_seen = self._collect_global_last_seen(vault, anchor)

        # 0. ビルド全体の有効期限チェック
        build_exp_epoch, build_expired_status = self._check_build_expiry(now, global_last_seen)
        if build_expired_status is not None:
            return build_expired_status

        # 1. 別PCへのコピー・改ざん検知
        if vault_err:
            return self._build_locked_status(
                'COPIED_OR_TAMPERED',
                '別のPCへコピーされたか、ライセンスファイルが改ざん・破損しています。このPC専用の正規ライセンスキーを再認証してください。',
            )

        # 2. ライセンス未登録
        if not vault or not vault.get('key'):
            if global_last_seen > 0 and now + CLOCK_SKEW_TOLERANCE_SEC < global_last_seen:
                return self._build_locked_status(
                    'CLOCK_ROLLBACK',
                    'PCのシステム時計が過去へ巻き戻されたことを検知しました。正確な日時に戻してから再起動してください。',
                )
            return self._build_locked_status(
                'NOT_ACTIVATED',
                f'ライセンスキーが未登録です。発行されたライセンスキー（{KEY_PREFIX}.〜）を入力して認証してください。',
            )

        # 3. キー署名検証
        try:
            payload = verify_license_key_signature(vault['key'], secret=self.secret)
        except ValueError as exc:
            return self._build_locked_status('INVALID_SIGNATURE', str(exc))

        lid = payload['license_id']

        # 4. 失効リストチェック
        if lid in self._fetch_online_revocations():
            return self._build_locked_status(
                'REVOKED',
                f'このライセンス（{lid}）は管理者により無効化（失効）されています。',
                payload,
            )

        # 5. PC固有IDロック検証
        req_machine = payload.get('machine_id')
        if req_machine and req_machine.upper() != self.machine_id.upper():
            return self._build_locked_status(
                'MACHINE_MISMATCH',
                f'このライセンスは別端末（{req_machine}）専用です。このPC（{self.machine_id}）では利用できません。',
                payload,
            )

        bound_machine = vault.get('bound_machine_id')
        if payload.get('bind_first_pc') and bound_machine and bound_machine.upper() != self.machine_id.upper():
            return self._build_locked_status(
                'MACHINE_MISMATCH',
                'このライセンスは初回登録されたPCにロックされています（別PCへのコピー不可）。',
                payload,
            )

        # 6. 二重アンカーによる時計巻き戻し検知
        anchor_rec = (anchor or {}).get('licenses', {}).get(lid, {}) if isinstance(anchor, dict) else {}
        last_seen = max(
            global_last_seen,
            int(vault.get('last_seen_utc') or 0),
            int(anchor_rec.get('last_seen_utc') or 0),
        )
        if last_seen > 0 and now + CLOCK_SKEW_TOLERANCE_SEC < last_seen:
            return self._build_locked_status(
                'CLOCK_ROLLBACK',
                'PCのシステム時計が過去へ巻き戻されたことを検知しました。正確な日時に戻してから再起動してください。',
                payload,
            )

        # 7. 初回アクティベーション時刻（早い方を採用）
        first_act_candidates = [
            int(x) for x in (vault.get('first_activated_utc'), anchor_rec.get('first_activated_utc')) if x
        ]
        first_activated = min(first_act_candidates) if first_act_candidates else now

        # 8. 起動回数（大きい方を採用）
        prev_launches = max(int(vault.get('launch_count') or 0), int(anchor_rec.get('launch_count') or 0))
        launches_used = prev_launches + (1 if count_launch else 0)
        max_launches = payload.get('max_launches')
        if max_launches and launches_used > int(max_launches):
            return self._build_locked_status(
                'LAUNCH_LIMIT_EXCEEDED',
                f'このライセンスの上限起動回数（{max_launches}回）に達しました。新しいライセンスキーを入力してください。',
                payload,
                launches_used=prev_launches,
            )

        # 9. 有効期限チェック
        effective_now = max(now, last_seen)
        license_expiry_epochs: list[int] = []
        if payload.get('expires_at'):
            try:
                license_expiry_epochs.append(_parse_expiry_epoch(payload['expires_at']))
            except Exception:
                return self._build_locked_status('INVALID_EXPIRY', '有効期限の書式が不正です。', payload)
        if payload.get('trial_days'):
            license_expiry_epochs.append(first_activated + int(payload['trial_days']) * 86400)

        license_expiry = min(license_expiry_epochs) if license_expiry_epochs else None
        license_expiry_str = None
        if license_expiry is not None:
            license_expiry_str = datetime.datetime.fromtimestamp(
                license_expiry, tz=datetime.timezone.utc
            ).strftime('%Y-%m-%d')
            if effective_now > license_expiry:
                return self._build_locked_status(
                    'EXPIRED',
                    f'利用期限（{license_expiry_str}）を過ぎています。新しいライセンスキーを入力してください。',
                    payload,
                    launches_used=launches_used,
                )

        # 総合残り日数
        all_expiry_epochs = [e for e in (license_expiry, build_exp_epoch) if e is not None]
        overall_expiry = min(all_expiry_epochs) if all_expiry_epochs else None
        days_remaining = None
        overall_expiry_str = None
        if overall_expiry is not None:
            days_remaining = max(0, int((overall_expiry - effective_now + 86399) // 86400))
            overall_expiry_str = datetime.datetime.fromtimestamp(
                overall_expiry, tz=datetime.timezone.utc
            ).strftime('%Y-%m-%d')

        # 10. 二重暗号アンカーを更新保存
        new_last_seen = max(now, last_seen)
        vault['bound_machine_id'] = self.machine_id
        vault['first_activated_utc'] = first_activated
        vault['last_seen_utc'] = new_last_seen
        vault['launch_count'] = launches_used
        try:
            self._write_encrypted(self.vault_path, vault, LICENSE_CONTEXT)
        except Exception:
            pass

        anchor_data = anchor if isinstance(anchor, dict) else {'licenses': {}}
        if not isinstance(anchor_data.get('licenses'), dict):
            anchor_data['licenses'] = {}
        anchor_data['global_last_seen_utc'] = max(new_last_seen, int(anchor_data.get('global_last_seen_utc') or 0))
        anchor_data['licenses'][lid] = {
            'first_activated_utc': first_activated,
            'last_seen_utc': new_last_seen,
            'launch_count': launches_used,
            'machine_id': self.machine_id,
        }
        try:
            self._write_encrypted(self.anchor_path, anchor_data, ANCHOR_CONTEXT)
        except Exception:
            pass

        modules = payload.get('modules') or ['all']
        show_wm = bool(payload.get('watermark', True)) and bool(build_config.ENABLE_WATERMARK)
        wm_text = f"{payload.get('licensee', '')} | {lid} | {self.machine_id}"
        if overall_expiry_str:
            wm_text += f' | 期限:{overall_expiry_str}'

        return {
            'protectedMode': self.protected_mode,
            'authorized': True,
            'licenseValid': True,
            'reasonCode': 'OK',
            'message': '正規ライセンス認証済み',
            'machineId': self.machine_id,
            'antiCopyUi': bool(self.protected_mode and build_config.ANTI_COPY_UI),
            'watermark': show_wm,
            'watermarkText': wm_text,
            'allowedModules': modules,
            'license': {
                'licenseId': lid,
                'licensee': payload.get('licensee'),
                'plan': payload.get('plan'),
                'expiresAt': license_expiry_str,
                'trialDays': payload.get('trial_days'),
                'machineLocked': bool(payload.get('machine_id') or payload.get('bind_first_pc')),
                'maxLaunches': max_launches,
                'modules': modules,
                'note': payload.get('note', ''),
            },
            'daysRemaining': days_remaining,
            'launchesUsed': launches_used,
            'launchesRemaining': (int(max_launches) - launches_used) if max_launches else None,
            'buildExpiresAt': self.build_expires_at or None,
            'isDefaultSecret': self._is_default_secret(),
            'canIssueKeys': not self.protected_mode,
        }

    def get_status(self, refresh: bool = False) -> dict:
        if refresh:
            self._status = self._evaluate(count_launch=False)
        return self._status

    def is_authorized(self) -> bool:
        return bool(self._status.get('authorized'))

    def activate(self, key_str: str) -> dict:
        """新しいライセンスキーを検証して端末固有暗号Vaultへ登録する。"""
        now = int(time.time())
        anchor, _ = self._read_encrypted(self.anchor_path, ANCHOR_CONTEXT)
        global_last_seen = self._collect_global_last_seen(None, anchor)
        _, build_expired_status = self._check_build_expiry(now, global_last_seen)
        if build_expired_status is not None:
            self._status = build_expired_status
            raise ValueError(build_expired_status['message'])

        payload = verify_license_key_signature(key_str, secret=self.secret)
        lid = payload['license_id']
        if lid in self._fetch_online_revocations():
            raise ValueError(f'このライセンス（{lid}）は管理者により失効しています。')
        req_machine = payload.get('machine_id')
        if req_machine and req_machine.upper() != self.machine_id.upper():
            raise ValueError(
                f'端末IDが一致しません。このキーは {req_machine} 専用です（このPCの端末ID: {self.machine_id}）。'
            )

        anchor_rec = (anchor or {}).get('licenses', {}).get(lid, {}) if isinstance(anchor, dict) else {}
        first_activated = int(anchor_rec.get('first_activated_utc') or now)
        prev_launches = int(anchor_rec.get('launch_count') or 0)

        vault_data = {
            'key': ''.join(str(key_str).split()),
            'bound_machine_id': self.machine_id,
            'first_activated_utc': first_activated,
            'last_seen_utc': max(now, global_last_seen),
            'launch_count': prev_launches,
        }
        self._write_encrypted(self.vault_path, vault_data, LICENSE_CONTEXT)
        self._status = self._evaluate(count_launch=True)
        if not self._status['licenseValid']:
            raise ValueError(self._status['message'])
        return self._status

    def deactivate(self) -> dict:
        """ローカルのライセンス登録を解除する（アンカーの履歴は不正リセット防止のため残す）。"""
        if self.vault_path.exists():
            self.vault_path.unlink()
        self._status = self._evaluate(count_launch=False)
        return self._status
