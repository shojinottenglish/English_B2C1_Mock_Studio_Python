#!/usr/bin/env python3
"""
English B2-C1 Mock Studio (大学中級レベル英語 一次模擬試験スタジオ / CEFR B2–C1)
================================================================================
・Python標準ライブラリのみで完全動作（pip install 不要、Python 3.10+）
・全30回オリジナル模擬試験（リーディング31問＋英文要約60〜70語＋意見論述120〜150語・4観点中2点選択＋
  リスニング3部29問［Part 1対話12問・Part 2パッセージA〜F各2問・Part 3 Real-Life 5問］）
・自動採点＆推定3技能換算スコア（各750点・2250点満点・合格目安 1792）
・リアルタイム語数＆4観点ルーブリック英作文診断、男女別ネイティブ音声リスニング（任意 edge-tts
  ニューラル音声＋ブラウザ標準音声フォールバック）、A3二段2ページ自動収容UDフォント Word (.docx) 出力
・学習進捗・途中保存ドラフト・タイマー・採点履歴・間違い直しノート・語彙習熟度・設定を
  `./user_data/progress.json` へスレッドセーフ＆アトミック保存

起動方法:
  python3 app.py
  python3 app.py --port 8795 --no-browser
  python3 app.py --protected
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import mimetypes
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Prevent Windows cp932 UnicodeEncodeError when printing Japanese/emoji logs
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

APP_VERSION = "1.0.0"
APP_NAME_JA = "大学中級レベル英語 一次模擬試験スタジオ（CEFR B2–C1）"
APP_NAME_EN = "English B2-C1 Mock Studio"
DEFAULT_PORT = 8795

IS_FROZEN = bool(getattr(sys, "frozen", False))
if IS_FROZEN:
    BUNDLE_DIR = Path(sys._MEIPASS).resolve()
    RUNTIME_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    RUNTIME_DIR = BUNDLE_DIR

BASE_DIR = BUNDLE_DIR
WEB_DIR = BUNDLE_DIR / "web"
DATA_DIR = BUNDLE_DIR / "data"
USER_DATA_DIR = RUNTIME_DIR / "user_data"
PROGRESS_FILE = USER_DATA_DIR / "progress.json"
TTS_CACHE_DIR = USER_DATA_DIR / "tts_cache"

if str(BUNDLE_DIR) not in sys.path:
    sys.path.insert(0, str(BUNDLE_DIR))

import mock_engine  # noqa: E402
from mock_engine import (  # noqa: E402
    DEFAULT_EN_FEMALE_VOICE_ID,
    DEFAULT_EN_MALE_VOICE_ID,
    DEFAULT_EN_NARRATOR_VOICE_ID,
    DEFAULT_FONT_KEY,
    DEFAULT_JA_VOICE_ID,
    DEFAULT_ORIENTATION,
    MAX_SKILL_SCALED,
    MAX_TOTAL_SCALED,
    NEURAL_EN_VOICES,
    NEURAL_JA_VOICES,
    PASS_SCALED_THRESHOLD,
    UD_FONT_CATALOG,
    analyze_writing_essay,
    analyze_writing_summary,
    build_vocab_deck,
    clear_tts_cache,
    export_all_exams_zip,
    generate_exam_docx,
    get_analysis,
    get_exam,
    get_font_catalog,
    get_tts_status,
    grade_exam,
    is_neural_available,
    list_exams_summary,
    load_all_exams,
    set_asset_vault,
    synthesize_bilingual_mp3,
    synthesize_full_listening_mp3,
    synthesize_listening_item,
    synthesize_utterance,
)
from security import build_config  # noqa: E402
from security.asset_vault import VAULT_FILENAME, AssetVault  # noqa: E402
from security.license_guard import (  # noqa: E402
    LicenseGuard,
    create_license_key,
    verify_license_key_signature,
)

PASS_SCORE_THRESHOLD = int(getattr(mock_engine, "PASS_SCALED_THRESHOLD", 1792))
MAX_TOTAL_SCORE = int(getattr(mock_engine, "MAX_TOTAL_SCALED", 2250))
MAX_SKILL_SCORE = int(getattr(mock_engine, "MAX_SKILL_SCALED", 750))

# Extra MIME types for clean static & download serving
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/json", ".json")

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ZIP_MIME = "application/zip"
MP3_MIME = "audio/mpeg"

ASSET_VAULT: AssetVault | None = None
LICENSE_GUARD: LicenseGuard | None = None
PROTECTED_MODE: bool = bool(build_config.PROTECTED_RELEASE)

PROGRESS_LOCK = threading.RLock()
LICENSE_LOCK = threading.RLock()
_VALID_JA_VOICES = {v["id"] for v in NEURAL_JA_VOICES}
_VALID_EN_VOICES = {v["id"] for v in NEURAL_EN_VOICES}
_VALID_DOCX_FONTS = set(UD_FONT_CATALOG.keys())


# ---------------------------------------------------------------------------
# Helpers: Time, Directories, Runtime Security Init, Atomic Progress Store
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _today_str() -> str:
    return datetime.date.today().isoformat()


def _extract_scaled(record: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {}
    if isinstance(record.get("scaled"), dict):
        return record["scaled"]
    if isinstance(record.get("scaled_scores"), dict):
        return record["scaled_scores"]
    if isinstance(record.get("scaled_score"), dict):
        return record["scaled_score"]
    for v in record.values():
        if isinstance(v, dict) and {"total", "reading", "writing", "listening"}.issubset(v.keys()):
            return v
    return {}


def ensure_dirs() -> None:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def init_runtime(protected_override: bool | None = None) -> None:
    """Initialize encrypted AssetVault (if present) and LicenseGuard."""
    global ASSET_VAULT, LICENSE_GUARD, PROTECTED_MODE
    with LICENSE_LOCK:
        ensure_dirs()
        PROTECTED_MODE = (
            bool(build_config.PROTECTED_RELEASE)
            if protected_override is None
            else bool(protected_override)
        )
        vault_file = BUNDLE_DIR / VAULT_FILENAME
        if vault_file.exists():
            ASSET_VAULT = AssetVault(vault_file)
        else:
            ASSET_VAULT = None
        set_asset_vault(ASSET_VAULT)
        LICENSE_GUARD = LicenseGuard(USER_DATA_DIR, protected_mode=PROTECTED_MODE)


def _get_license_guard() -> LicenseGuard:
    """Ensure LICENSE_GUARD is initialized (supports tests that start ThreadingHTTPServer directly)."""
    if LICENSE_GUARD is None:
        init_runtime()
    assert LICENSE_GUARD is not None
    return LICENSE_GUARD


def _resolve_issued_log_path() -> Path:
    try:
        from admin_tools import license_manager as _lm

        return Path(_lm.LOG_FILE)
    except Exception:
        return RUNTIME_DIR / "admin_tools" / "issued_licenses_log.jsonl"


def _default_progress() -> dict[str, Any]:
    return {
        "version": APP_VERSION,
        "settings": {
            "target_exam_date": "2027-01-24",
            "student_name": "",
            "theme": "light",
            "font_size": "std",
            "voice_engine": "auto",
            "en_female_voice": DEFAULT_EN_FEMALE_VOICE_ID,
            "en_male_voice": DEFAULT_EN_MALE_VOICE_ID,
            "en_narrator_voice": DEFAULT_EN_NARRATOR_VOICE_ID,
            "ja_voice": DEFAULT_JA_VOICE_ID,
            "speech_rate": 1.0,
            "ja_speech_rate": 1.05,
            "click_to_read": True,
            "bilingual_speech": True,
            "docx_font": DEFAULT_FONT_KEY,
            "docx_orientation": DEFAULT_ORIENTATION,
        },
        "sessions": {},
        "attempts": [],
        "latest_results": {},
        "mistakes": [],
        "vocab_progress": {},
        "streak": {
            "current": 0,
            "best": 0,
            "last_study_date": None,
        },
        "daily_activity": {},
    }


def _merge_defaults(data: Any) -> dict[str, Any]:
    base = _default_progress()
    if not isinstance(data, dict):
        return base
    for key, val in base.items():
        if key not in data or data[key] is None:
            data[key] = copy.deepcopy(val)
        elif isinstance(val, dict) and isinstance(data[key], dict):
            for sk, sv in val.items():
                data[key].setdefault(sk, copy.deepcopy(sv))
    return data


def load_progress() -> dict[str, Any]:
    with PROGRESS_LOCK:
        ensure_dirs()
        if not PROGRESS_FILE.exists():
            prog = _default_progress()
            save_progress(prog)
            return prog
        try:
            raw = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            return _merge_defaults(raw)
        except Exception:
            prog = _default_progress()
            save_progress(prog)
            return prog


def save_progress(prog: dict[str, Any]) -> None:
    """Atomically persist progress.json via temp file + os.replace."""
    with PROGRESS_LOCK:
        ensure_dirs()
        tmp_path = PROGRESS_FILE.with_name(f".progress_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp")
        payload = json.dumps(prog, ensure_ascii=False, indent=2)
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, PROGRESS_FILE)


def _touch_streak(prog: dict[str, Any], increment: int = 1) -> None:
    today = _today_str()
    streak = prog["streak"]
    last = streak.get("last_study_date")
    if last != today:
        if last:
            try:
                last_dt = datetime.date.fromisoformat(last)
                diff = (datetime.date.today() - last_dt).days
                if diff == 1:
                    streak["current"] = int(streak.get("current", 0)) + 1
                elif diff > 1:
                    streak["current"] = 1
                else:
                    streak["current"] = max(1, int(streak.get("current", 0)))
            except Exception:
                streak["current"] = 1
        else:
            streak["current"] = 1
        streak["last_study_date"] = today
        streak["best"] = max(int(streak.get("best", 0)), int(streak["current"]))

    if increment > 0:
        daily = prog["daily_activity"]
        daily[today] = int(daily.get(today, 0)) + increment
        if len(daily) > 180:
            for old_k in sorted(daily.keys())[:-180]:
                del daily[old_k]


def _content_disposition_attachment(filename_utf8: str, fallback_ascii: str) -> str:
    quoted = urllib.parse.quote(filename_utf8, safe="")
    clean_ascii = re.sub(r"[^A-Za-z0-9._\-]", "_", fallback_ascii)
    return f"attachment; filename=\"{clean_ascii}\"; filename*=UTF-8''{quoted}"


def _voice_prefs_from_settings(settings: dict[str, Any], override: dict[str, Any] | None = None) -> dict[str, str]:
    prefs = {
        "female": str(settings.get("en_female_voice") or DEFAULT_EN_FEMALE_VOICE_ID),
        "male": str(settings.get("en_male_voice") or DEFAULT_EN_MALE_VOICE_ID),
        "narrator": str(settings.get("en_narrator_voice") or DEFAULT_EN_NARRATOR_VOICE_ID),
        "ja": str(settings.get("ja_voice") or DEFAULT_JA_VOICE_ID),
    }
    if isinstance(override, dict):
        for k in ("female", "male", "narrator", "ja"):
            if override.get(k):
                prefs[k] = str(override[k])
    return prefs


def _app_info_payload(include_fonts: bool = True) -> dict[str, Any]:
    return {
        "name": APP_NAME_JA,
        "english_name": APP_NAME_EN,
        "level_badge": "CEFR B2–C1",
        "version": APP_VERSION,
        "target_pass_score": PASS_SCORE_THRESHOLD,
        "max_total_score": MAX_TOTAL_SCORE,
        "max_skill_score": MAX_SKILL_SCORE,
        "written_minutes": 90,
        "listening_minutes": 29,
        "docx_fonts": get_font_catalog() if include_fonts else [],
        "protected_mode": PROTECTED_MODE,
    }


# ---------------------------------------------------------------------------
# KPI & Catalog Builders
# ---------------------------------------------------------------------------

def _build_enriched_catalog(prog: dict[str, Any]) -> list[dict[str, Any]]:
    summaries = list_exams_summary(DATA_DIR)
    sessions = prog.get("sessions") or {}
    latest_results = prog.get("latest_results") or {}
    attempts = prog.get("attempts") or []

    attempt_counts: dict[str, int] = {}
    best_score_map: dict[str, int] = {}
    for att in attempts:
        eid = str(att.get("exam_id", ""))
        if not eid:
            continue
        attempt_counts[eid] = attempt_counts.get(eid, 0) + 1
        sc = _extract_scaled(att)
        sc_total = int(sc.get("total") or 0)
        if sc_total > best_score_map.get(eid, 0):
            best_score_map[eid] = sc_total

    enriched: list[dict[str, Any]] = []
    for item in summaries:
        eid = str(item.get("exam_id", ""))
        sess = sessions.get(eid)
        latest = latest_results.get(eid)

        if latest:
            status = "completed"
        elif sess:
            status = "in_progress"
        else:
            status = "unstarted"

        latest_scaled = None
        latest_passed = False
        sc = _extract_scaled(latest)
        if sc:
            latest_scaled = int(sc.get("total", 0))
            latest_passed = bool(sc.get("passed", False))

        answered_cnt = 0
        saved_at = None
        if isinstance(sess, dict):
            r_map = sess.get("reading") or {}
            l_map = sess.get("listening") or {}
            answered_cnt = sum(1 for v in r_map.values() if v) + sum(1 for v in l_map.values() if v)
            saved_at = sess.get("updated_at")

        row = dict(item)
        row.update(
            {
                "status": status,
                "latest_scaled": latest_scaled,
                "best_scaled": best_score_map.get(eid, latest_scaled),
                "passed": latest_passed,
                "attempt_count": attempt_counts.get(eid, 1 if latest else 0),
                "saved_at": saved_at,
                "answered_count": answered_cnt,
            }
        )
        enriched.append(row)
    return enriched


def _compute_kpi(prog: dict[str, Any], catalog: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if catalog is None:
        catalog = _build_enriched_catalog(prog)

    latest_results = prog.get("latest_results") or {}
    completed_scaled = [
        _extract_scaled(r)
        for r in latest_results.values()
        if isinstance(r, dict) and _extract_scaled(r)
    ]

    totals = [int(sc.get("total", 0)) for sc in completed_scaled]
    r_scores = [int(sc.get("reading", 0)) for sc in completed_scaled]
    w_scores = [int(sc.get("writing", 0)) for sc in completed_scaled]
    l_scores = [int(sc.get("listening", 0)) for sc in completed_scaled]

    avg_scaled = round(sum(totals) / len(totals), 1) if totals else None
    best_scaled = max(totals) if totals else None
    avg_r = round(sum(r_scores) / len(r_scores), 1) if r_scores else None
    avg_w = round(sum(w_scores) / len(w_scores), 1) if w_scores else None
    avg_l = round(sum(l_scores) / len(l_scores), 1) if l_scores else None
    pass_count = sum(1 for sc in completed_scaled if sc.get("passed"))

    mistakes = prog.get("mistakes") or []
    unresolved_mistakes = sum(1 for m in mistakes if not m.get("resolved"))
    vocab_prog = prog.get("vocab_progress") or {}
    mastered_vocab = sum(1 for v in vocab_prog.values() if isinstance(v, dict) and v.get("status") == "mastered")

    streak = prog.get("streak") or {}
    total_exams = len(catalog)

    return {
        "completed_exams_count": len(completed_scaled),
        "total_exams_count": total_exams,
        "in_progress_count": len(prog.get("sessions") or {}),
        "avg_scaled": avg_scaled,
        "best_scaled": best_scaled,
        "avg_reading_scaled": avg_r,
        "avg_writing_scaled": avg_w,
        "avg_listening_scaled": avg_l,
        "pass_count": pass_count,
        "pass_rate_pct": round((pass_count / len(completed_scaled)) * 100, 1) if completed_scaled else 0.0,
        "streak_current": int(streak.get("current", 0)),
        "streak_best": int(streak.get("best", 0)),
        "unresolved_mistakes_count": unresolved_mistakes,
        "total_mistakes_count": len(mistakes),
        "mastered_vocab_count": mastered_vocab,
    }


def _merge_mistakes(prog: dict[str, Any], new_mistakes: list[dict[str, Any]]) -> None:
    existing_list = prog.setdefault("mistakes", [])
    by_id: dict[str, dict[str, Any]] = {
        str(m.get("mistake_id")): m for m in existing_list if isinstance(m, dict) and m.get("mistake_id")
    }
    now = _now_iso()
    for m in new_mistakes:
        mid = str(m.get("mistake_id", ""))
        if not mid:
            continue
        if mid in by_id:
            entry = by_id[mid]
            entry.update(m)
            entry["resolved"] = False
            entry["resolved_at"] = None
            entry["updated_at"] = now
            entry["miss_count"] = int(entry.get("miss_count", 1)) + 1
        else:
            entry = dict(m)
            entry["resolved"] = False
            entry["resolved_at"] = None
            entry["created_at"] = now
            entry["updated_at"] = now
            entry["miss_count"] = 1
            existing_list.insert(0, entry)
            by_id[mid] = entry

    if len(existing_list) > 2000:
        del existing_list[2000:]


# ---------------------------------------------------------------------------
# HTTP Request Handler
# ---------------------------------------------------------------------------

class MockStudioHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        if args and str(args[1]).startswith(("4", "5")):
            sys.stderr.write(f"[HTTP] {self.address_string()} - {format % args}\n")

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: Any) -> None:
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, payload, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 10 * 1024 * 1024:
            raise ValueError("リクエストサイズが大きすぎます。")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSONオブジェクト形式で送信してください。")
        return parsed

    # ------------------------------ Security Guards ------------------------

    def _require_authorized(self) -> bool:
        guard = _get_license_guard()
        if PROTECTED_MODE and not guard.is_authorized():
            status = guard.get_status(refresh=False)
            self._send_json(
                403,
                {
                    "ok": False,
                    "error": status.get("message") or "ライセンス認証が必要です。",
                    "license_locked": True,
                    "license": status,
                },
            )
            return False
        return True

    def _block_in_protected_mode(self) -> bool:
        _get_license_guard()
        if PROTECTED_MODE:
            self._send_json(
                403,
                {
                    "ok": False,
                    "error": "配布保護モードでは印刷用Word出力・一括書き出し・音声ファイル保存は無効化されています。",
                    "protected_blocked": True,
                },
            )
            return True
        return False

    # ------------------------------ Routing --------------------------------

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._handle_health()
            elif path == "/api/info":
                self._handle_info()
            elif path == "/api/bootstrap":
                self._handle_bootstrap()
            elif path == "/api/license/status":
                self._handle_license_status()
            elif path == "/api/license/log":
                self._handle_license_log()
            elif path == "/api/exams":
                if not self._require_authorized():
                    return
                self._handle_list_exams()
            elif path.startswith("/api/exams/"):
                if not self._require_authorized():
                    return
                exam_id = urllib.parse.unquote(path[len("/api/exams/"):]).strip("/")
                self._handle_get_exam(exam_id)
            elif path == "/api/analysis":
                if not self._require_authorized():
                    return
                self._handle_get_analysis()
            elif path == "/api/vocab":
                if not self._require_authorized():
                    return
                self._handle_get_vocab()
            elif path == "/api/progress":
                if not self._require_authorized():
                    return
                self._handle_get_progress()
            elif path == "/api/mistakes":
                if not self._require_authorized():
                    return
                self._handle_get_mistakes()
            elif path == "/api/tts/status":
                if not self._require_authorized():
                    return
                self._handle_tts_status()
            elif path.startswith("/api/tts/listening-full/"):
                if self._block_in_protected_mode():
                    return
                if not self._require_authorized():
                    return
                exam_id = urllib.parse.unquote(path[len("/api/tts/listening-full/"):]).strip("/")
                self._handle_tts_listening_full(exam_id, query)
            elif path in ("/api/export/docx-all", "/api/docx/all"):
                if self._block_in_protected_mode():
                    return
                if not self._require_authorized():
                    return
                self._handle_export_docx_all(query)
            elif path.startswith("/api/export/docx/"):
                if self._block_in_protected_mode():
                    return
                if not self._require_authorized():
                    return
                exam_id = urllib.parse.unquote(path[len("/api/export/docx/"):]).strip("/")
                self._handle_export_docx(exam_id, query)
            elif path.startswith("/api/docx/"):
                if self._block_in_protected_mode():
                    return
                if not self._require_authorized():
                    return
                exam_id = urllib.parse.unquote(path[len("/api/docx/"):]).strip("/")
                self._handle_export_docx(exam_id, query)
            elif path.startswith("/api/"):
                self._send_json(404, {"ok": False, "error": f"Unknown API endpoint: {path}"})
            else:
                self._serve_static(path)
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": f"Invalid JSON body: {exc}"})
            return

        try:
            if path == "/api/license/activate":
                self._handle_license_activate(body)
            elif path == "/api/license/deactivate":
                self._handle_license_deactivate()
            elif path == "/api/license/issue":
                self._handle_license_issue(body)
            elif path == "/api/license/verify":
                self._handle_license_verify(body)
            elif path == "/api/license/rotate-secret":
                self._handle_license_rotate_secret()
            elif path == "/api/save-session":
                if not self._require_authorized():
                    return
                self._handle_save_session(body)
            elif path == "/api/grade":
                if not self._require_authorized():
                    return
                self._handle_grade(body)
            elif path in ("/api/grade-writing", "/api/writing/diagnose"):
                if not self._require_authorized():
                    return
                self._handle_grade_writing(body)
            elif path == "/api/mistakes/resolve":
                if not self._require_authorized():
                    return
                self._handle_mistakes_resolve(body)
            elif path == "/api/vocab/progress":
                if not self._require_authorized():
                    return
                self._handle_vocab_progress(body)
            elif path == "/api/settings":
                if not self._require_authorized():
                    return
                self._handle_settings(body)
            elif path == "/api/tts/speak":
                if not self._require_authorized():
                    return
                self._handle_tts_speak(body)
            elif path == "/api/tts/listening-item":
                if not self._require_authorized():
                    return
                self._handle_tts_listening_item(body)
            elif path == "/api/tts/clear-cache":
                if not self._require_authorized():
                    return
                self._handle_tts_clear_cache()
            else:
                self._send_json(404, {"ok": False, "error": f"Unknown API endpoint: {path}"})
        except ValueError as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})
        except RuntimeError as exc:
            self._send_json(503, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    # ------------------------------ License Handlers -----------------------

    def _handle_license_status(self) -> None:
        guard = _get_license_guard()
        with LICENSE_LOCK:
            status = guard.get_status(refresh=True)
        self._send_json(200, {"ok": True, "license": status})

    def _handle_license_activate(self, body: dict[str, Any]) -> None:
        guard = _get_license_guard()
        key_str = str(body.get("key") or "").strip()
        if not key_str:
            self._send_json(400, {"ok": False, "error": "ライセンスキーを入力してください。"})
            return
        try:
            with LICENSE_LOCK:
                status = guard.activate(key_str)
            self._send_json(200, {"ok": True, "license": status})
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})

    def _handle_license_deactivate(self) -> None:
        guard = _get_license_guard()
        with LICENSE_LOCK:
            status = guard.deactivate()
        self._send_json(200, {"ok": True, "license": status})

    def _handle_license_issue(self, body: dict[str, Any]) -> None:
        _get_license_guard()
        if PROTECTED_MODE or IS_FROZEN:
            self._send_json(
                403,
                {"ok": False, "error": "配布保護モードではライセンス発行機能は利用できません。"},
            )
            return

        licensee = str(body.get("licensee") or body.get("name") or "").strip() or "Licensed User"
        plan = str(body.get("plan") or "student").strip() or "student"

        raw_expires = body.get("expires_at") if "expires_at" in body else body.get("expiresAt")
        expires_at = str(raw_expires or "").strip() or None
        if expires_at is not None:
            try:
                datetime.datetime.strptime(expires_at, "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError("有効期限は YYYY-MM-DD 形式で指定してください。") from exc

        raw_trial = body.get("trial_days") if "trial_days" in body else body.get("trialDays")
        trial_days: int | None = None
        if raw_trial not in (None, ""):
            try:
                trial_days = int(raw_trial)
            except (TypeError, ValueError) as exc:
                raise ValueError("初回起動からの有効日数は整数で指定してください。") from exc
            if trial_days < 1:
                raise ValueError("初回起動からの有効日数は1以上の整数で指定してください。")

        raw_mid = body.get("machine_id") if "machine_id" in body else body.get("machineId")
        machine_id = str(raw_mid or "").strip().upper() or None

        if "bind_first_pc" in body:
            bind_first_pc = bool(body["bind_first_pc"])
        elif "bindFirstPc" in body:
            bind_first_pc = bool(body["bindFirstPc"])
        else:
            bind_first_pc = True

        raw_max_l = body.get("max_launches") if "max_launches" in body else body.get("maxLaunches")
        max_launches: int | None = None
        if raw_max_l not in (None, ""):
            try:
                max_launches = int(raw_max_l)
            except (TypeError, ValueError) as exc:
                raise ValueError("起動回数上限は整数で指定してください。") from exc
            if max_launches < 1:
                raise ValueError("起動回数上限は1以上の整数で指定してください。")

        watermark = bool(body.get("watermark", True))
        note = str(body.get("note") or "").strip()

        key_str, payload = create_license_key(
            licensee=licensee,
            plan=plan,
            expires_at=expires_at,
            trial_days=trial_days,
            machine_id=machine_id,
            bind_first_pc=bind_first_pc,
            max_launches=max_launches,
            watermark=watermark,
            note=note,
        )

        with LICENSE_LOCK:
            try:
                from admin_tools.license_manager import LOG_FILE, log_issued

                Path(LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
                log_issued(key_str, payload)
            except Exception:
                log_path = _resolve_issued_log_path()
                log_path.parent.mkdir(parents=True, exist_ok=True)
                rec = {
                    "issued_at_iso": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "payload": payload,
                    "key": key_str,
                }
                with log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

        self._send_json(200, {"ok": True, "key": key_str, "payload": payload})

    def _handle_license_verify(self, body: dict[str, Any]) -> None:
        _get_license_guard()
        if PROTECTED_MODE or IS_FROZEN:
            self._send_json(
                403,
                {"ok": False, "error": "配布保護モードではライセンス検証ツールは利用できません。"},
            )
            return

        key_str = str(body.get("key") or "").strip()
        if not key_str:
            self._send_json(400, {"ok": False, "error": "検証するライセンスキーを入力してください。"})
            return

        try:
            payload = verify_license_key_signature(key_str)
            self._send_json(200, {"ok": True, "payload": payload})
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})

    def _handle_license_log(self) -> None:
        _get_license_guard()
        if PROTECTED_MODE or IS_FROZEN:
            self._send_json(
                403,
                {"ok": False, "error": "配布保護モードでは発行履歴は利用できません。"},
            )
            return

        log_path = _resolve_issued_log_path()
        items: list[dict[str, Any]] = []
        if log_path.exists():
            try:
                lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                for ln in reversed(lines[-50:]):
                    try:
                        rec = json.loads(ln)
                        if isinstance(rec, dict):
                            items.append(rec)
                    except Exception:
                        continue
            except Exception:
                items = []

        self._send_json(200, {"ok": True, "items": items})

    def _handle_license_rotate_secret(self) -> None:
        global LICENSE_GUARD
        _get_license_guard()
        if PROTECTED_MODE or IS_FROZEN:
            self._send_json(
                403,
                {"ok": False, "error": "配布保護モードまたは単体実行ファイルでは秘密鍵のローテーションは利用できません。"},
            )
            return

        with LICENSE_LOCK:
            from admin_tools.license_manager import rotate_secret_in_config

            new_secret = rotate_secret_in_config()
            LICENSE_GUARD = LicenseGuard(USER_DATA_DIR, protected_mode=PROTECTED_MODE)
            status = LICENSE_GUARD.get_status(refresh=True)

        self._send_json(
            200,
            {
                "ok": True,
                "secret_preview": new_secret[:14] + "...",
                "license": status,
            },
        )

    # ------------------------------ GET Handlers ---------------------------

    def _handle_health(self) -> None:
        self._send_json(
            200,
            {
                "ok": True,
                "status": "ok",
                "app": APP_NAME_EN,
                "name": APP_NAME_JA,
                "version": APP_VERSION,
                "port": DEFAULT_PORT,
            },
        )

    def _handle_info(self) -> None:
        self._send_json(200, {"ok": True, "app": _app_info_payload(include_fonts=True)})

    def _handle_bootstrap(self) -> None:
        guard = _get_license_guard()
        with LICENSE_LOCK:
            license_status = guard.get_status(refresh=True)

        if PROTECTED_MODE and not license_status.get("authorized"):
            self._send_json(
                200,
                {
                    "ok": True,
                    "locked": True,
                    "app": _app_info_payload(include_fonts=False),
                    "exams": [],
                    "kpi": {},
                    "progress": {
                        "settings": _default_progress()["settings"],
                        "streak": {"current": 0, "best": 0, "last_study_date": None},
                        "daily_activity": {},
                        "vocab_progress": {},
                        "attempts_count": 0,
                    },
                    "mistakes": [],
                    "tts_status": {"ok": True, "neural_available": False, "ja_voices": [], "en_voices": []},
                    "analysis_summary": None,
                    "license": license_status,
                },
            )
            return

        prog = load_progress()
        catalog = _build_enriched_catalog(prog)
        kpi = _compute_kpi(prog, catalog)
        tts = get_tts_status(TTS_CACHE_DIR)
        analysis = get_analysis(DATA_DIR)

        analysis_summary = {
            "available": bool(analysis.get("available", False)),
            "sessions": [s.get("session") for s in (analysis.get("sessions") or []) if isinstance(s, dict)],
            "takeaways_count": len(analysis.get("key_takeaways_ja") or []),
        }

        self._send_json(
            200,
            {
                "ok": True,
                "app": _app_info_payload(include_fonts=True),
                "exams": catalog,
                "kpi": kpi,
                "progress": {
                    "settings": prog["settings"],
                    "streak": prog["streak"],
                    "daily_activity": prog["daily_activity"],
                    "vocab_progress": prog["vocab_progress"],
                    "attempts_count": len(prog.get("attempts") or []),
                },
                "mistakes": prog.get("mistakes") or [],
                "tts_status": tts,
                "analysis_summary": analysis_summary,
                "license": license_status,
            },
        )

    def _handle_list_exams(self) -> None:
        prog = load_progress()
        catalog = _build_enriched_catalog(prog)
        self._send_json(200, {"ok": True, "total": len(catalog), "exams": catalog})

    def _handle_get_exam(self, exam_id: str) -> None:
        exam = get_exam(exam_id, DATA_DIR)
        if exam is None:
            self._send_json(404, {"ok": False, "error": f"模試 '{exam_id}' が見つかりません。"})
            return
        prog = load_progress()
        session = (prog.get("sessions") or {}).get(exam_id)
        latest_result = (prog.get("latest_results") or {}).get(exam_id)
        self._send_json(
            200,
            {
                "ok": True,
                "exam": exam,
                "session": session,
                "latest_result": latest_result,
            },
        )

    def _handle_get_analysis(self) -> None:
        data = get_analysis(DATA_DIR)
        self._send_json(200, {"ok": True, **data})

    def _handle_get_vocab(self) -> None:
        deck = build_vocab_deck(DATA_DIR)
        prog = load_progress()
        self._send_json(
            200,
            {
                "ok": True,
                "total": len(deck),
                "deck": deck,
                "vocab_progress": prog.get("vocab_progress") or {},
            },
        )

    def _handle_get_progress(self) -> None:
        prog = load_progress()
        kpi = _compute_kpi(prog)
        self._send_json(
            200,
            {
                "ok": True,
                "kpi": kpi,
                "progress": {
                    "settings": prog["settings"],
                    "streak": prog["streak"],
                    "daily_activity": prog["daily_activity"],
                    "vocab_progress": prog["vocab_progress"],
                    "attempts": prog.get("attempts") or [],
                    "attempts_count": len(prog.get("attempts") or []),
                },
            },
        )

    def _handle_get_mistakes(self) -> None:
        prog = load_progress()
        mistakes = prog.get("mistakes") or []
        self._send_json(
            200,
            {
                "ok": True,
                "total": len(mistakes),
                "unresolved": sum(1 for m in mistakes if not m.get("resolved")),
                "mistakes": mistakes,
            },
        )

    def _handle_tts_status(self) -> None:
        self._send_json(200, get_tts_status(TTS_CACHE_DIR))

    def _handle_tts_listening_full(self, exam_id: str, query: dict[str, list[str]]) -> None:
        exam = get_exam(exam_id, DATA_DIR)
        if exam is None:
            self._send_json(404, {"ok": False, "error": f"模試 '{exam_id}' が見つかりません。"})
            return

        prog = load_progress()
        settings = prog["settings"]
        try:
            rate = float((query.get("rate") or [settings.get("speech_rate", 1.0)])[0])
        except (ValueError, TypeError):
            rate = 1.0
        try:
            pause = float((query.get("pause") or [10.0])[0])
        except (ValueError, TypeError):
            pause = 10.0

        voice_prefs = _voice_prefs_from_settings(settings)
        try:
            mp3_bytes = synthesize_full_listening_mp3(
                exam=exam,
                voice_prefs=voice_prefs,
                rate=rate,
                pause_seconds=pause,
                cache_dir=TTS_CACHE_DIR,
            )
        except RuntimeError as exc:
            self._send_json(503, {"ok": False, "error": str(exc)})
            return

        enum = int(exam.get("exam_number", 1))
        fn_utf8 = f"大学中級レベル英語_第{enum:02d}回_リスニング全29問.mp3"
        fn_ascii = f"English_B2C1_{exam_id}_Listening_Full.mp3"
        headers = {"Cache-Control": "private, max-age=3600"}
        if (query.get("download") or ["0"])[0] in ("1", "true", "yes"):
            headers["Content-Disposition"] = _content_disposition_attachment(fn_utf8, fn_ascii)
        self._send_bytes(200, mp3_bytes, MP3_MIME, headers)

    def _handle_export_docx(self, exam_id: str, query: dict[str, list[str]]) -> None:
        exam = get_exam(exam_id, DATA_DIR)
        if exam is None:
            self._send_json(404, {"ok": False, "error": f"模試 '{exam_id}' が見つかりません。"})
            return

        prog = load_progress()
        settings = prog["settings"]
        export_type = (query.get("type") or ["question"])[0].strip().lower()
        if export_type not in ("question", "answer", "sheet"):
            export_type = "question"

        font_key = (query.get("font") or [settings.get("docx_font", DEFAULT_FONT_KEY)])[0].strip()
        if font_key not in _VALID_DOCX_FONTS:
            font_key = DEFAULT_FONT_KEY

        orientation = (query.get("orientation") or [settings.get("docx_orientation", DEFAULT_ORIENTATION)])[0].strip().lower()
        if orientation not in ("portrait", "landscape"):
            orientation = DEFAULT_ORIENTATION

        docx_bytes = generate_exam_docx(
            exam=exam,
            export_type=export_type,
            font_key=font_key,
            orientation=orientation,
        )
        enum = int(exam.get("exam_number", 1))
        type_ja = {"question": "問題冊子_A3二段", "answer": "解答解説原稿_A3二段", "sheet": "マークシート解答用紙"}[export_type]
        fn_utf8 = f"大学中級レベル英語_第{enum:02d}回_{type_ja}.docx"
        fn_ascii = f"English_B2C1_{exam_id}_{export_type}_A3.docx"
        self._send_bytes(
            200,
            docx_bytes,
            DOCX_MIME,
            {
                "Content-Disposition": _content_disposition_attachment(fn_utf8, fn_ascii),
                "Cache-Control": "no-store",
            },
        )

    def _handle_export_docx_all(self, query: dict[str, list[str]]) -> None:
        exams = load_all_exams(DATA_DIR)
        if not exams:
            self._send_json(404, {"ok": False, "error": "出力可能な模試データがありません。"})
            return

        prog = load_progress()
        settings = prog["settings"]
        export_type = (query.get("type") or ["question"])[0].strip().lower()
        if export_type not in ("question", "answer", "sheet"):
            export_type = "question"

        font_key = (query.get("font") or [settings.get("docx_font", DEFAULT_FONT_KEY)])[0].strip()
        if font_key not in _VALID_DOCX_FONTS:
            font_key = DEFAULT_FONT_KEY

        orientation = (query.get("orientation") or [settings.get("docx_orientation", DEFAULT_ORIENTATION)])[0].strip().lower()
        if orientation not in ("portrait", "landscape"):
            orientation = DEFAULT_ORIENTATION

        zip_bytes = export_all_exams_zip(
            exams=exams,
            export_type=export_type,
            font_key=font_key,
            orientation=orientation,
        )
        type_ja = {"question": "問題冊子", "answer": "解答解説", "sheet": "マークシート"}[export_type]
        fn_utf8 = f"大学中級レベル英語_全{len(exams)}回_{type_ja}_A3二段Word一括.zip"
        fn_ascii = f"English_B2C1_All{len(exams)}_{export_type}_A3_DOCX.zip"
        self._send_bytes(
            200,
            zip_bytes,
            ZIP_MIME,
            {
                "Content-Disposition": _content_disposition_attachment(fn_utf8, fn_ascii),
                "Cache-Control": "no-store",
            },
        )

    # ------------------------------ POST Handlers --------------------------

    def _handle_save_session(self, body: dict[str, Any]) -> None:
        exam_id = str(body.get("exam_id") or "").strip()
        if not exam_id:
            raise ValueError("exam_id が必要です。")

        raw_writing = body.get("writing") if isinstance(body.get("writing"), dict) else {}
        saved_at = _now_iso()
        session_record = {
            "exam_id": exam_id,
            "mode": body.get("mode") if body.get("mode") in ("exam", "practice") else "exam",
            "reading": body.get("reading") if isinstance(body.get("reading"), dict) else {},
            "listening": body.get("listening") if isinstance(body.get("listening"), dict) else {},
            "writing": {
                "summary": str(raw_writing.get("summary") or ""),
                "essay": str(raw_writing.get("essay") or ""),
            },
            "bookmarks": body.get("bookmarks") if isinstance(body.get("bookmarks"), list) else [],
            "current_section": str(body.get("current_section") or "part1"),
            "timer": body.get("timer") if isinstance(body.get("timer"), dict) else {},
            "updated_at": saved_at,
        }

        with PROGRESS_LOCK:
            prog = load_progress()
            prog.setdefault("sessions", {})[exam_id] = session_record
            _touch_streak(prog, increment=1)
            save_progress(prog)

        self._send_json(200, {"ok": True, "exam_id": exam_id, "saved_at": saved_at})

    def _handle_grade(self, body: dict[str, Any]) -> None:
        exam_id = str(body.get("exam_id") or "").strip()
        if not exam_id:
            raise ValueError("exam_id が必要です。")
        exam = get_exam(exam_id, DATA_DIR)
        if exam is None:
            self._send_json(404, {"ok": False, "error": f"模試 '{exam_id}' が見つかりません。"})
            return

        submission = body.get("submission") if isinstance(body.get("submission"), dict) else body
        result = grade_exam(exam, submission)
        submitted_at = _now_iso()
        result["submitted_at"] = submitted_at
        result["mode"] = body.get("mode", "exam")

        scaled_obj = _extract_scaled(result)
        if scaled_obj:
            result.setdefault("scaled", scaled_obj)
            result.setdefault("scaled_scores", scaled_obj)

        attempt_record = {
            "attempt_id": f"att_{uuid.uuid4().hex[:10]}",
            "exam_id": exam_id,
            "exam_number": exam.get("exam_number"),
            "title": exam.get("title", exam_id),
            "mode": result["mode"],
            "submitted_at": submitted_at,
            "scaled": scaled_obj,
            "reading_correct": result["reading"]["correct"],
            "reading_total": result["reading"]["total"],
            "listening_correct": result["listening"]["correct"],
            "listening_total": result["listening"]["total"],
            "writing_score": result["writing"]["score"],
            "writing_max": result["writing"]["max"],
        }

        with PROGRESS_LOCK:
            prog = load_progress()
            prog.setdefault("attempts", []).insert(0, attempt_record)
            if len(prog["attempts"]) > 500:
                del prog["attempts"][500:]
            prog.setdefault("latest_results", {})[exam_id] = result
            (prog.get("sessions") or {}).pop(exam_id, None)
            _merge_mistakes(prog, result.get("mistakes") or [])
            _touch_streak(prog, increment=5)
            save_progress(prog)
            kpi = _compute_kpi(prog)
            mistakes = prog.get("mistakes") or []

        self._send_json(
            200,
            {
                "ok": True,
                "result": result,
                "attempt": attempt_record,
                "kpi": kpi,
                "mistakes": mistakes,
            },
        )

    def _handle_grade_writing(self, body: dict[str, Any]) -> None:
        exam_id = str(body.get("exam_id") or "").strip()
        task = str(body.get("task") or "").strip().lower()
        text = str(body.get("text") or "")
        self_scores = body.get("self_scores") if isinstance(body.get("self_scores"), dict) else None

        if task not in ("summary", "essay"):
            raise ValueError("task は 'summary' または 'essay' を指定してください。")

        spec: dict[str, Any] = {}
        if exam_id:
            exam = get_exam(exam_id, DATA_DIR)
            if exam and isinstance(exam.get("writing"), dict):
                spec = exam["writing"].get(task) or {}

        if task == "summary":
            analysis = analyze_writing_summary(spec, text, self_scores=self_scores)
        else:
            analysis = analyze_writing_essay(spec, text, self_scores=self_scores)

        self._send_json(200, {"ok": True, "analysis": analysis})

    def _handle_mistakes_resolve(self, body: dict[str, Any]) -> None:
        mistake_id = str(body.get("mistake_id") or "").strip()
        if not mistake_id:
            raise ValueError("mistake_id が必要です。")
        resolved = bool(body.get("resolved", True))

        with PROGRESS_LOCK:
            prog = load_progress()
            found = False
            for m in prog.get("mistakes") or []:
                if isinstance(m, dict) and str(m.get("mistake_id")) == mistake_id:
                    m["resolved"] = resolved
                    m["resolved_at"] = _now_iso() if resolved else None
                    m["retry_count"] = int(m.get("retry_count", 0)) + 1
                    found = True
                    break
            if not found:
                self._send_json(404, {"ok": False, "error": f"mistake_id '{mistake_id}' が見つかりません。"})
                return
            _touch_streak(prog, increment=1)
            save_progress(prog)
            mistakes = prog.get("mistakes") or []
            kpi = _compute_kpi(prog)

        self._send_json(200, {"ok": True, "mistakes": mistakes, "kpi": kpi})

    def _handle_vocab_progress(self, body: dict[str, Any]) -> None:
        vocab_id = str(body.get("vocab_id") or "").strip()
        if not vocab_id:
            raise ValueError("vocab_id が必要です。")
        status = str(body.get("status") or "learning").strip().lower()
        if status not in ("new", "learning", "mastered"):
            status = "learning"
        is_correct = body.get("correct")

        with PROGRESS_LOCK:
            prog = load_progress()
            vp = prog.setdefault("vocab_progress", {})
            rec = vp.get(vocab_id) or {"status": "new", "attempts": 0, "correct": 0}
            rec["status"] = status
            rec["attempts"] = int(rec.get("attempts", 0)) + 1
            if is_correct:
                rec["correct"] = int(rec.get("correct", 0)) + 1
            rec["updated_at"] = _now_iso()
            vp[vocab_id] = rec
            _touch_streak(prog, increment=1)
            save_progress(prog)
            kpi = _compute_kpi(prog)

        self._send_json(200, {"ok": True, "vocab_id": vocab_id, "record": rec, "kpi": kpi})

    def _handle_settings(self, body: dict[str, Any]) -> None:
        with PROGRESS_LOCK:
            prog = load_progress()
            s = prog["settings"]

            if "target_exam_date" in body and isinstance(body["target_exam_date"], str):
                raw_date = body["target_exam_date"].strip()
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
                    s["target_exam_date"] = raw_date

            if "student_name" in body and isinstance(body["student_name"], str):
                s["student_name"] = body["student_name"].strip()[:40]

            if "theme" in body and body["theme"] in ("light", "dark", "high-contrast"):
                s["theme"] = body["theme"]

            if "font_size" in body and body["font_size"] in ("std", "lg", "xl"):
                s["font_size"] = body["font_size"]

            if "voice_engine" in body and body["voice_engine"] in ("auto", "neural", "browser"):
                s["voice_engine"] = body["voice_engine"]

            for vkey in ("en_female_voice", "en_male_voice", "en_narrator_voice"):
                if vkey in body and str(body[vkey]) in _VALID_EN_VOICES:
                    s[vkey] = str(body[vkey])

            if "ja_voice" in body and str(body["ja_voice"]) in _VALID_JA_VOICES:
                s["ja_voice"] = str(body["ja_voice"])

            if "speech_rate" in body:
                try:
                    s["speech_rate"] = round(max(0.5, min(2.0, float(body["speech_rate"]))), 2)
                except (ValueError, TypeError):
                    pass

            if "ja_speech_rate" in body:
                try:
                    s["ja_speech_rate"] = round(max(0.5, min(2.0, float(body["ja_speech_rate"]))), 2)
                except (ValueError, TypeError):
                    pass

            if "click_to_read" in body:
                s["click_to_read"] = bool(body["click_to_read"])

            if "bilingual_speech" in body:
                s["bilingual_speech"] = bool(body["bilingual_speech"])

            if "docx_font" in body and str(body["docx_font"]) in _VALID_DOCX_FONTS:
                s["docx_font"] = str(body["docx_font"])

            if "docx_orientation" in body and body["docx_orientation"] in ("portrait", "landscape"):
                s["docx_orientation"] = body["docx_orientation"]

            save_progress(prog)
            saved_settings = dict(s)

        self._send_json(200, {"ok": True, "settings": saved_settings})

    def _handle_tts_speak(self, body: dict[str, Any]) -> None:
        text = str(body.get("text") or "").strip()
        if not text:
            raise ValueError("読み上げるテキストが空です。")

        prog = load_progress()
        settings = prog["settings"]
        lang = str(body.get("lang") or "en").strip().lower()
        bilingual = bool(body.get("bilingual", False))

        if bilingual and lang.startswith("ja"):
            voice_prefs = _voice_prefs_from_settings(
                settings,
                {
                    "ja": body.get("ja_voice") or body.get("voice"),
                    "female": body.get("en_voice"),
                },
            )
            rate_ja = float(body.get("ja_rate") or body.get("rate") or settings.get("ja_speech_rate", 1.05))
            rate_en = float(body.get("en_rate") or settings.get("speech_rate", 1.0))
            mp3_bytes = synthesize_bilingual_mp3(
                text=text,
                voice_prefs=voice_prefs,
                rate_ja=rate_ja,
                rate_en=rate_en,
                cache_dir=TTS_CACHE_DIR,
            )
        else:
            default_voice = settings["ja_voice"] if lang.startswith("ja") else settings["en_female_voice"]
            voice = str(body.get("voice") or default_voice)
            rate = float(body.get("rate") or (settings["ja_speech_rate"] if lang.startswith("ja") else settings["speech_rate"]))
            mp3_bytes = synthesize_utterance(
                text=text,
                lang="ja" if lang.startswith("ja") else "en",
                voice=voice,
                rate=rate,
                cache_dir=TTS_CACHE_DIR,
            )

        self._send_bytes(200, mp3_bytes, MP3_MIME, {"Cache-Control": "private, max-age=3600"})

    def _handle_tts_listening_item(self, body: dict[str, Any]) -> None:
        exam_id = str(body.get("exam_id") or "").strip()
        part = int(body.get("part") or 1)
        if part not in (1, 2, 3):
            part = 1
        number = int(body.get("number") or 0)
        label = str(body.get("label") or "").strip().upper()
        question_only = bool(body.get("question_only", False))
        rate = float(body.get("rate") or 1.0)
        pause_seconds = float(body.get("pause_seconds") if body.get("pause_seconds") is not None else 1.0)
        preread_seconds = float(body.get("preread_seconds") if body.get("preread_seconds") is not None else 0.0)

        item = body.get("item") if isinstance(body.get("item"), dict) else None
        if item is None:
            exam = get_exam(exam_id, DATA_DIR)
            if exam is None:
                self._send_json(404, {"ok": False, "error": f"模試 '{exam_id}' が見つかりません。"})
                return
            listening = exam.get("listening") or {}
            if part == 2:
                passages = listening.get("part2") or []
                matched_psg = None
                matched_q = None
                for psg in passages:
                    if not isinstance(psg, dict):
                        continue
                    plab = str(psg.get("label", "")).strip().upper()
                    qs = psg.get("questions") or []
                    if label and plab == label:
                        matched_psg = psg
                        if number > 0:
                            matched_q = next((q for q in qs if int(q.get("number", 0)) == number), None)
                        break
                    if number > 0:
                        qhit = next((q for q in qs if int(q.get("number", 0)) == number), None)
                        if qhit is not None:
                            matched_psg = psg
                            matched_q = qhit
                            break
                        if int(psg.get("number", 0)) == number:
                            matched_psg = psg
                            break
                if matched_psg is None:
                    self._send_json(
                        404,
                        {"ok": False, "error": f"リスニング第2部 (label={label or '-'}, No.{number or '-'}) が見つかりません。"},
                    )
                    return
                if question_only and matched_q is not None:
                    item = {"number": matched_q.get("number"), "question": matched_q.get("question", "")}
                else:
                    item = matched_psg
            else:
                lp_key = "part3" if part == 3 else "part1"
                items = listening.get(lp_key) or []
                item = next((x for x in items if isinstance(x, dict) and int(x.get("number", 0)) == number), None)
                if item is None:
                    self._send_json(404, {"ok": False, "error": f"リスニング第{part}部 No.{number} が見つかりません。"})
                    return

        prog = load_progress()
        voice_prefs = _voice_prefs_from_settings(prog["settings"], body.get("voice_prefs"))
        mp3_bytes = synthesize_listening_item(
            item=item,
            part=part,
            voice_prefs=voice_prefs,
            rate=rate,
            pause_seconds=pause_seconds,
            cache_dir=TTS_CACHE_DIR,
            preread_seconds=preread_seconds,
        )
        self._send_bytes(200, mp3_bytes, MP3_MIME, {"Cache-Control": "private, max-age=3600"})

    def _handle_tts_clear_cache(self) -> None:
        removed = clear_tts_cache(TTS_CACHE_DIR)
        self._send_json(200, {"ok": True, "removed": removed})

    # ------------------------------ Static Serving -------------------------

    def _serve_static(self, req_path: str) -> None:
        _get_license_guard()
        rel_path = urllib.parse.unquote(req_path).lstrip("/")
        if not rel_path or rel_path.endswith("/"):
            rel_path = f"{rel_path}index.html"
        if ".." in Path(rel_path).parts or "\\" in rel_path:
            self._send_json(403, {"ok": False, "error": "Forbidden"})
            return

        cache_ctrl = (
            "no-store, no-cache, must-revalidate"
            if PROTECTED_MODE
            else "no-cache"
        )

        # Serve static assets directly from encrypted RAM vault when loaded
        if ASSET_VAULT is not None and getattr(ASSET_VAULT, "loaded", False):
            vault_key = f"web/{rel_path}"
            data = ASSET_VAULT.get(vault_key)
            chosen_name = rel_path
            if data is None and "." not in Path(rel_path).name:
                data = ASSET_VAULT.get("web/index.html")
                chosen_name = "index.html"
            if data is None:
                self._send_json(404, {"ok": False, "error": f"File not found: {req_path}"})
                return

            ctype, _ = mimetypes.guess_type(chosen_name)
            ctype = ctype or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
                ctype = f"{ctype}; charset=utf-8"

            self._send_bytes(200, data, ctype, {"Cache-Control": cache_ctrl})
            return

        target = (WEB_DIR / rel_path).resolve()
        try:
            web_root = WEB_DIR.resolve()
            if not target.is_relative_to(web_root):
                self._send_json(403, {"ok": False, "error": "Forbidden"})
                return
        except Exception:
            self._send_json(403, {"ok": False, "error": "Forbidden"})
            return

        if target.is_dir():
            target = target / "index.html"

        if not target.exists() or not target.is_file():
            if "." not in Path(rel_path).name and (WEB_DIR / "index.html").exists():
                target = (WEB_DIR / "index.html").resolve()
            else:
                self._send_json(404, {"ok": False, "error": f"File not found: {req_path}"})
                return

        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype = f"{ctype}; charset=utf-8"

        self._send_bytes(200, target.read_bytes(), ctype, {"Cache-Control": cache_ctrl})


# ---------------------------------------------------------------------------
# Port Selection & CLI Entrypoint
# ---------------------------------------------------------------------------

class _StudioHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = (os.name != "nt")


def pick_port(start_port: int = DEFAULT_PORT, host: str = "127.0.0.1", strict: bool = False) -> int:
    """Find an available TCP port starting from `start_port` (Windows-safe)."""
    max_tries = 1 if strict else 50
    for offset in range(max_tries):
        port = start_port + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.15)
            if probe.connect_ex((host, port)) == 0:
                continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name != "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            elif hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"ポート {start_port} 付近に空きが見つかりませんでした。")


def create_server(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    strict_port: bool = False,
    protected_override: bool | None = None,
) -> tuple[ThreadingHTTPServer, int]:
    if LICENSE_GUARD is None or protected_override is not None:
        init_runtime(protected_override=protected_override)
    else:
        ensure_dirs()
    chosen_port = pick_port(port, host=host, strict=strict_port)
    server = _StudioHTTPServer((host, chosen_port), MockStudioHandler)
    return server, chosen_port


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"{APP_NAME_EN} ({APP_NAME_JA}) ローカルサーバー"
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"待ち受けポート (既定: {DEFAULT_PORT})")
    parser.add_argument("--host", default="127.0.0.1", help="待ち受けホスト (既定: 127.0.0.1)")
    parser.add_argument("--strict-port", action="store_true", help="指定ポートが使用中ならエラー終了する")
    parser.add_argument("--no-browser", action="store_true", help="起動時にブラウザを自動で開かない")
    parser.add_argument(
        "--protected",
        action="store_true",
        help="配布保護モード（ライセンス認証必須・コピー防止・再配布封印）で起動する",
    )
    args = parser.parse_args()

    init_runtime(protected_override=True if args.protected else None)
    guard = _get_license_guard()
    lic = guard.get_status(refresh=False)
    exams_loaded = list_exams_summary(DATA_DIR) if (not PROTECTED_MODE or lic.get("authorized")) else []
    server, port = create_server(host=args.host, port=args.port, strict_port=args.strict_port)
    url = f"http://{args.host}:{port}/"

    mode_badge = "[🔐 配布保護モード]" if PROTECTED_MODE else "[🐍 開発・管理者モード]"
    exec_mode = "単体 .exe (暗号化Vault)" if IS_FROZEN else (
        "Pythonローカル実行 (暗号化Vault)" if (ASSET_VAULT and ASSET_VAULT.loaded) else "Pythonローカル実行"
    )

    print("=" * 74)
    print(f"  {APP_NAME_EN} v{APP_VERSION}  {mode_badge}")
    print(f"  {APP_NAME_JA}")
    print("=" * 74)
    print(f"  URL            : {url}")
    print(f"  実行形式       : {exec_mode}")
    print(f"  端末ID         : {lic.get('machineId', '-')}")
    print(f"  ライセンス状態 : {lic.get('message', '-')}")
    if not PROTECTED_MODE or lic.get("authorized"):
        print(f"  収録模擬試験   : {len(exams_loaded)} 回")
    print(f"  音声エンジン   : {'✨ AIニューラル音声 (edge-tts 利用可能)' if is_neural_available() else '🔊 ブラウザ標準ネイティブ音声 (edge-tts 任意導入)'}")
    print(f"  学習データ保存 : {PROGRESS_FILE}")
    print("  終了するには Ctrl+C を押してください。")
    print("=" * 74)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nサーバーを終了しました。大学中級レベル英語の一次模擬試験合格に向けて頑張りましょう！")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
