"""
English B2-C1 Mock Studio — Exam Loader, Schema Validator & Vocabulary Deck Builder
===================================================================================
- Loads all `data/exams/exam_*.json` sorted by `exam_number` with thread-safe caching & reload support.
- Supports RAM-only loading from an encrypted `AssetVault` in frozen `.exe` builds.
- Loads `data/past_exam_analysis.json`.
- Builds a deduplicated CEFR B2-C1 vocabulary & idiom deck across all loaded exams
  (Reading Part 1/2/3, Writing Summary/Essay useful expressions, Listening Part 1/2/3).
- Validates any exam dict strictly against `docs/PRE1_SCHEMA_SPEC.md`:
  * Reading: 31 questions (Part 1: 18, Part 2: 2 passages x 3 = 6, Part 3: 3A[3] + 3B[4] = 7)
  * Writing: 2 tasks (Summary 60-70w, Essay 120-150w with 4 POINTS)
  * Listening: 29 questions (Part 1: 12 dialogues, Part 2: 6 passages A-F x 2 = 12, Part 3: 5 Real-Life)
- Pure Python 3.10+ standard library only (zero external dependencies).
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"

VALID_PART1_CATEGORIES: frozenset[str] = frozenset(
    {"vocab_verb", "vocab_noun", "vocab_adj_adv", "idiom", "grammar"}
)

CATEGORY_POS_FALLBACK: dict[str, str] = {
    "vocab_verb": "動詞",
    "vocab_noun": "名詞",
    "vocab_adj_adv": "形容詞・副詞",
    "idiom": "熟語・句動詞",
    "grammar": "文法・語法",
    "reading": "長文重要語",
    "listening": "リスニング重要語",
    "writing_expr": "ライティング表現",
}

_CACHE_LOCK = threading.RLock()
_ASSET_VAULT: Any = None
_VAULT_EXAMS_SENTINEL = Path("__asset_vault__/data/exams")
_VAULT_ANALYSIS_SENTINEL = Path("__asset_vault__/data/past_exam_analysis.json")
_EXAMS_CACHE_DIR: Path | None = None
_EXAMS_CACHE_MTIME_SIG: tuple[tuple[str, int, int], ...] | None = None
_EXAMS_CACHE: list[dict[str, Any]] | None = None
_EXAMS_BY_ID: dict[str, dict[str, Any]] | None = None
_ANALYSIS_CACHE_PATH: Path | None = None
_ANALYSIS_CACHE_MTIME: int | None = None
_ANALYSIS_CACHE: dict[str, Any] | None = None
_VOCAB_CACHE_SIG: tuple[tuple[str, int, int], ...] | None = None
_VOCAB_CACHE: list[dict[str, Any]] | None = None


def _clear_caches_locked() -> None:
    """Clear all in-memory caches (caller must hold `_CACHE_LOCK`)."""
    global _EXAMS_CACHE_DIR, _EXAMS_CACHE_MTIME_SIG, _EXAMS_CACHE, _EXAMS_BY_ID
    global _ANALYSIS_CACHE_PATH, _ANALYSIS_CACHE_MTIME, _ANALYSIS_CACHE
    global _VOCAB_CACHE_SIG, _VOCAB_CACHE

    _EXAMS_CACHE_DIR = None
    _EXAMS_CACHE_MTIME_SIG = None
    _EXAMS_CACHE = None
    _EXAMS_BY_ID = None
    _ANALYSIS_CACHE_PATH = None
    _ANALYSIS_CACHE_MTIME = None
    _ANALYSIS_CACHE = None
    _VOCAB_CACHE_SIG = None
    _VOCAB_CACHE = None


def _vault_is_active() -> bool:
    return _ASSET_VAULT is not None and bool(getattr(_ASSET_VAULT, "loaded", False))


def _list_vault_exam_paths() -> list[str]:
    if not _vault_is_active():
        return []
    entries = _ASSET_VAULT.list_prefix("data/exams/")
    matched = []
    for entry in entries:
        norm = str(entry).replace("\\", "/")
        fname = norm.rsplit("/", 1)[-1]
        if fname.startswith("exam_") and fname.endswith(".json"):
            matched.append(norm)
    matched.sort()
    return matched


def _vault_exams_signature(entries: list[str]) -> tuple[tuple[str, int, int], ...]:
    vid = id(_ASSET_VAULT)
    return tuple((entry, vid, 0) for entry in entries)


def set_asset_vault(vault: Any | None) -> None:
    """Register (or clear) an in-memory encrypted AssetVault for RAM-only data loading."""
    global _ASSET_VAULT
    with _CACHE_LOCK:
        if _ASSET_VAULT is not vault:
            _ASSET_VAULT = vault
            _clear_caches_locked()


def _resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    if data_dir is None:
        return DEFAULT_DATA_DIR
    return Path(data_dir)


def _scan_exam_files(exams_dir: Path) -> list[Path]:
    if not exams_dir.exists() or not exams_dir.is_dir():
        return []
    return sorted(exams_dir.glob("exam_*.json"))


def _files_signature(files: list[Path]) -> tuple[tuple[str, int, int], ...]:
    sig: list[tuple[str, int, int]] = []
    for f in files:
        try:
            st = f.stat()
            sig.append((f.name, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return tuple(sig)


def _count_listening_part2_questions(lp2: Any) -> int:
    """Count total questions in Listening Part 2 (supports passage-grouped or flat lists)."""
    if not isinstance(lp2, list):
        return 0
    total = 0
    for entry in lp2:
        if not isinstance(entry, dict):
            continue
        qs = entry.get("questions")
        if isinstance(qs, list):
            total += len(qs)
        else:
            total += 1
    return total


def reload_all(data_dir: Path | str | None = None) -> dict[str, Any]:
    """Clear in-memory caches and immediately reload exams, analysis, and vocab deck."""
    with _CACHE_LOCK:
        _clear_caches_locked()

    exams = load_all_exams(data_dir=data_dir, force_reload=True)
    vocab = build_vocab_deck(data_dir=data_dir, force_reload=True)
    analysis = get_analysis(data_dir=data_dir, force_reload=True)
    return {
        "exams_loaded": len(exams),
        "vocab_count": len(vocab),
        "analysis_available": bool(analysis and analysis.get("available", True)),
    }


def load_all_exams(
    data_dir: Path | str | None = None,
    force_reload: bool = False,
) -> list[dict[str, Any]]:
    """
    Load all `data/exams/exam_*.json` sorted by `exam_number`.
    Uses in-memory encrypted AssetVault when active; otherwise reads from disk
    and automatically detects file additions or modifications.
    """
    global _EXAMS_CACHE_DIR, _EXAMS_CACHE_MTIME_SIG, _EXAMS_CACHE, _EXAMS_BY_ID

    with _CACHE_LOCK:
        if _vault_is_active():
            vault_entries = _list_vault_exam_paths()
            sig = _vault_exams_signature(vault_entries)
            if (
                not force_reload
                and _EXAMS_CACHE is not None
                and _EXAMS_CACHE_DIR == _VAULT_EXAMS_SENTINEL
                and _EXAMS_CACHE_MTIME_SIG == sig
            ):
                return _EXAMS_CACHE

            loaded: list[dict[str, Any]] = []
            for entry in vault_entries:
                try:
                    raw_bytes = _ASSET_VAULT.get(entry)
                    if not raw_bytes:
                        continue
                    raw = json.loads(raw_bytes.decode("utf-8"))
                    if isinstance(raw, dict) and raw.get("exam_id"):
                        loaded.append(raw)
                except Exception:
                    continue

            loaded.sort(
                key=lambda ex: (
                    int(ex.get("exam_number", 9999))
                    if str(ex.get("exam_number", "")).isdigit()
                    else 9999,
                    str(ex.get("exam_id", "")),
                )
            )

            by_id: dict[str, dict[str, Any]] = {}
            for ex in loaded:
                eid = str(ex.get("exam_id", "")).strip()
                if eid:
                    by_id[eid] = ex

            _EXAMS_CACHE_DIR = _VAULT_EXAMS_SENTINEL
            _EXAMS_CACHE_MTIME_SIG = sig
            _EXAMS_CACHE = loaded
            _EXAMS_BY_ID = by_id
            return loaded

    ddir = _resolve_data_dir(data_dir).resolve()
    exams_dir = ddir / "exams"
    files = _scan_exam_files(exams_dir)
    sig = _files_signature(files)

    with _CACHE_LOCK:
        if (
            not force_reload
            and _EXAMS_CACHE is not None
            and _EXAMS_CACHE_DIR == ddir
            and _EXAMS_CACHE_MTIME_SIG == sig
        ):
            return _EXAMS_CACHE

        loaded = []
        for path in files:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and raw.get("exam_id"):
                    loaded.append(raw)
            except Exception:
                # Skip partially written or malformed files gracefully so the server stays up
                continue

        loaded.sort(
            key=lambda ex: (
                int(ex.get("exam_number", 9999))
                if str(ex.get("exam_number", "")).isdigit()
                else 9999,
                str(ex.get("exam_id", "")),
            )
        )

        by_id = {}
        for ex in loaded:
            eid = str(ex.get("exam_id", "")).strip()
            if eid:
                by_id[eid] = ex

        _EXAMS_CACHE_DIR = ddir
        _EXAMS_CACHE_MTIME_SIG = sig
        _EXAMS_CACHE = loaded
        _EXAMS_BY_ID = by_id
        return loaded


def get_exam(
    exam_id: str | int,
    data_dir: Path | str | None = None,
    force_reload: bool = False,
) -> dict[str, Any] | None:
    """Return a deep copy of a single exam dict by `exam_id` (e.g. 'exam_01' or 1)."""
    load_all_exams(data_dir=data_dir, force_reload=force_reload)
    key = str(exam_id).strip()
    if key.isdigit():
        key = f"exam_{int(key):02d}"

    with _CACHE_LOCK:
        if not _EXAMS_BY_ID:
            return None
        ex = _EXAMS_BY_ID.get(key)
        if ex is None and not key.startswith("exam_"):
            alt = f"exam_{key}"
            ex = _EXAMS_BY_ID.get(alt)
        return copy.deepcopy(ex) if ex is not None else None


def list_exams_summary(
    data_dir: Path | str | None = None,
    force_reload: bool = False,
) -> list[dict[str, Any]]:
    """Return lightweight catalog summary metadata for all loaded CEFR B2-C1 mock exams."""
    exams = load_all_exams(data_dir=data_dir, force_reload=force_reload)
    summaries: list[dict[str, Any]] = []

    for ex in exams:
        reading = ex.get("reading") or {}
        part1 = reading.get("part1") or []
        part2 = reading.get("part2") or []
        part3 = reading.get("part3") or []
        part2_q = sum(len((p or {}).get("questions") or []) for p in part2 if isinstance(p, dict))
        part3_q = sum(len((p or {}).get("questions") or []) for p in part3 if isinstance(p, dict))
        reading_count = len(part1) + part2_q + part3_q

        writing = ex.get("writing") or {}
        summary_spec = writing.get("summary") or {}
        essay_spec = writing.get("essay") or {}
        writing_count = (1 if summary_spec else 0) + (1 if essay_spec else 0)

        listening = ex.get("listening") or {}
        lp1 = listening.get("part1") or []
        lp2 = listening.get("part2") or []
        lp3 = listening.get("part3") or []
        lp2_q = _count_listening_part2_questions(lp2)
        listening_count = len(lp1) + lp2_q + len(lp3)

        est_time = ex.get("estimated_time") or {}
        written_minutes = int(est_time.get("written_minutes", 90))
        listening_minutes = int(est_time.get("listening_minutes", 29))

        reading_titles = [
            str(p.get("title", "")).strip()
            for p in (*part2, *part3)
            if isinstance(p, dict) and p.get("title")
        ]

        summaries.append(
            {
                "exam_id": ex.get("exam_id", ""),
                "exam_number": ex.get("exam_number", 0),
                "title": ex.get("title", ""),
                "theme_tag": ex.get("theme_tag", ""),
                "difficulty": ex.get("difficulty", "標準"),
                "estimated_time": {
                    "written_minutes": written_minutes,
                    "listening_minutes": listening_minutes,
                },
                "written_minutes": written_minutes,
                "listening_minutes": listening_minutes,
                "reading_count": reading_count,
                "listening_count": listening_count,
                "writing_count": writing_count,
                "counts": {
                    "reading": reading_count,
                    "reading_part1": len(part1),
                    "reading_part2": part2_q,
                    "reading_part3": part3_q,
                    "writing": writing_count,
                    "listening": listening_count,
                    "listening_part1": len(lp1),
                    "listening_part2": lp2_q,
                    "listening_part2_passages": len(lp2),
                    "listening_part3": len(lp3),
                },
                "reading_titles": reading_titles,
                "essay_topic": essay_spec.get("topic", ""),
                "essay_topic_ja": essay_spec.get("topic_ja", ""),
                "essay_points": essay_spec.get("points") or [],
                "summary_preview": (
                    (summary_spec.get("source_paragraphs") or [""])[0][:120]
                    if summary_spec.get("source_paragraphs")
                    else ""
                ),
            }
        )

    return summaries


def get_analysis(
    data_dir: Path | str | None = None,
    force_reload: bool = False,
) -> dict[str, Any]:
    """Load `data/past_exam_analysis.json` from RAM AssetVault (if active) or disk with caching."""
    global _ANALYSIS_CACHE_PATH, _ANALYSIS_CACHE_MTIME, _ANALYSIS_CACHE

    with _CACHE_LOCK:
        if _vault_is_active():
            vault_sig = id(_ASSET_VAULT)
            if (
                not force_reload
                and _ANALYSIS_CACHE is not None
                and _ANALYSIS_CACHE_PATH == _VAULT_ANALYSIS_SENTINEL
                and _ANALYSIS_CACHE_MTIME == vault_sig
            ):
                return copy.deepcopy(_ANALYSIS_CACHE)

            raw_bytes = _ASSET_VAULT.get("data/past_exam_analysis.json")
            if raw_bytes is None:
                return {
                    "available": False,
                    "message": "past_exam_analysis.json が見つかりません。",
                }
            try:
                data = json.loads(raw_bytes.decode("utf-8"))
                if isinstance(data, dict):
                    data.setdefault("available", True)
                    _ANALYSIS_CACHE_PATH = _VAULT_ANALYSIS_SENTINEL
                    _ANALYSIS_CACHE_MTIME = vault_sig
                    _ANALYSIS_CACHE = data
                    return copy.deepcopy(data)
            except Exception as exc:
                return {
                    "available": False,
                    "message": f"past_exam_analysis.json の読み込みに失敗しました: {exc}",
                }
            return {"available": False, "message": "past_exam_analysis.json の形式が不正です。"}

    ddir = _resolve_data_dir(data_dir).resolve()
    path = ddir / "past_exam_analysis.json"

    with _CACHE_LOCK:
        if not path.exists():
            return {
                "available": False,
                "message": "past_exam_analysis.json が見つかりません。",
            }
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = -1

        if (
            not force_reload
            and _ANALYSIS_CACHE is not None
            and _ANALYSIS_CACHE_PATH == path
            and _ANALYSIS_CACHE_MTIME == mtime
        ):
            return copy.deepcopy(_ANALYSIS_CACHE)

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("available", True)
                _ANALYSIS_CACHE_PATH = path
                _ANALYSIS_CACHE_MTIME = mtime
                _ANALYSIS_CACHE = data
                return copy.deepcopy(data)
        except Exception as exc:
            return {
                "available": False,
                "message": f"past_exam_analysis.json の読み込みに失敗しました: {exc}",
            }

    return {"available": False, "message": "past_exam_analysis.json の形式が不正です。"}


def _norm_vocab_key(en: str) -> str:
    s = re.sub(r"\s+", " ", str(en or "").strip())
    return s.lower()


def _vocab_item_id(norm_en: str) -> str:
    digest = hashlib.sha1(norm_en.encode("utf-8")).hexdigest()[:10]
    return f"v_{digest}"


def build_vocab_deck(
    data_dir: Path | str | None = None,
    force_reload: bool = False,
) -> list[dict[str, Any]]:
    """
    Build a deduplicated CEFR B2-C1 vocabulary & idiom deck extracted from all loaded exams:
    - Reading Part 1, Part 2, Part 3 (`key_vocab`)
    - Writing Summary & Essay (`useful_expressions`)
    - Listening Part 1 (`key_vocab`), Part 2 (both passage-level and nested `questions[].key_vocab`),
      and Part 3 (`key_vocab`)
    """
    global _VOCAB_CACHE_SIG, _VOCAB_CACHE

    exams = load_all_exams(data_dir=data_dir, force_reload=force_reload)
    with _CACHE_LOCK:
        if _vault_is_active():
            sig = _vault_exams_signature(_list_vault_exam_paths())
        else:
            ddir = _resolve_data_dir(data_dir).resolve()
            sig = _files_signature(_scan_exam_files(ddir / "exams"))

        if not force_reload and _VOCAB_CACHE is not None and _VOCAB_CACHE_SIG == sig:
            return copy.deepcopy(_VOCAB_CACHE)

        entries: dict[str, dict[str, Any]] = {}

        def _add_term(
            en_raw: str,
            ja_raw: str,
            pos_raw: str,
            category: str,
            section: str,
            exam_id: str,
            example_en: str = "",
            example_ja: str = "",
        ) -> None:
            en = re.sub(r"\s+", " ", str(en_raw or "").strip())
            ja = str(ja_raw or "").strip()
            if not en or not ja:
                return
            norm = _norm_vocab_key(en)
            pos = str(pos_raw or "").strip() or CATEGORY_POS_FALLBACK.get(category, "語句")

            existing = entries.get(norm)
            if existing is None:
                entries[norm] = {
                    "id": _vocab_item_id(norm),
                    "en": en,
                    "ja": ja,
                    "pos": pos,
                    "category": category,
                    "section": section,
                    "exam_refs": [exam_id] if exam_id else [],
                    "occurrences": 1,
                    "example_en": example_en.strip(),
                    "example_ja": example_ja.strip(),
                }
            else:
                existing["occurrences"] += 1
                if exam_id and exam_id not in existing["exam_refs"]:
                    existing["exam_refs"].append(exam_id)
                # Prefer specific Part 1 categories over generic reading/listening labels
                if existing["category"] in ("reading", "listening") and category in VALID_PART1_CATEGORIES:
                    existing["category"] = category
                if existing["pos"] in ("語句", "長文重要語", "リスニング重要語") and pos not in (
                    "語句",
                    "長文重要語",
                    "リスニング重要語",
                ):
                    existing["pos"] = pos
                if not existing["example_en"] and example_en.strip():
                    existing["example_en"] = example_en.strip()
                    existing["example_ja"] = example_ja.strip()

        for ex in exams:
            exam_id = str(ex.get("exam_id", ""))
            reading = ex.get("reading") or {}

            # Reading Part 1 (18 Qs)
            for q in reading.get("part1") or []:
                if not isinstance(q, dict):
                    continue
                cat = str(q.get("category") or "vocab_noun")
                prompt_en = str(q.get("prompt") or "")
                trans_ja = str(q.get("translation") or "")
                choices = q.get("choices") or []
                ans_idx = q.get("answer")
                filled_en = prompt_en
                if isinstance(ans_idx, int) and 1 <= ans_idx <= len(choices):
                    filled_en = re.sub(r"\(\s*\)", str(choices[ans_idx - 1]), prompt_en, count=1)
                for kv in q.get("key_vocab") or []:
                    if isinstance(kv, dict):
                        _add_term(
                            kv.get("en", ""),
                            kv.get("ja", ""),
                            kv.get("pos", ""),
                            cat,
                            "reading",
                            exam_id,
                            filled_en,
                            trans_ja,
                        )

            # Reading Part 2 (2 passages x 3 Qs)
            for passage in reading.get("part2") or []:
                if not isinstance(passage, dict):
                    continue
                for q in passage.get("questions") or []:
                    if not isinstance(q, dict):
                        continue
                    for kv in q.get("key_vocab") or []:
                        if isinstance(kv, dict):
                            _add_term(
                                kv.get("en", ""),
                                kv.get("ja", ""),
                                kv.get("pos", ""),
                                "reading",
                                "reading",
                                exam_id,
                            )

            # Reading Part 3 (2 passages: 3A + 3B)
            for passage in reading.get("part3") or []:
                if not isinstance(passage, dict):
                    continue
                for q in passage.get("questions") or []:
                    if not isinstance(q, dict):
                        continue
                    ev = str(q.get("evidence") or "")
                    for kv in q.get("key_vocab") or []:
                        if isinstance(kv, dict):
                            _add_term(
                                kv.get("en", ""),
                                kv.get("ja", ""),
                                kv.get("pos", ""),
                                "reading",
                                "reading",
                                exam_id,
                                ev,
                                "",
                            )

            # Listening Part 1 (12 dialogues)
            listening = ex.get("listening") or {}
            for item in listening.get("part1") or []:
                if not isinstance(item, dict):
                    continue
                for kv in item.get("key_vocab") or []:
                    if isinstance(kv, dict):
                        _add_term(
                            kv.get("en", ""),
                            kv.get("ja", ""),
                            kv.get("pos", ""),
                            "listening",
                            "listening",
                            exam_id,
                        )

            # Listening Part 2 (6 passages A-F, each containing nested `questions`)
            for psg in listening.get("part2") or []:
                if not isinstance(psg, dict):
                    continue
                for kv in psg.get("key_vocab") or []:
                    if isinstance(kv, dict):
                        _add_term(
                            kv.get("en", ""),
                            kv.get("ja", ""),
                            kv.get("pos", ""),
                            "listening",
                            "listening",
                            exam_id,
                        )
                for q in psg.get("questions") or []:
                    if not isinstance(q, dict):
                        continue
                    for kv in q.get("key_vocab") or []:
                        if isinstance(kv, dict):
                            _add_term(
                                kv.get("en", ""),
                                kv.get("ja", ""),
                                kv.get("pos", ""),
                                "listening",
                                "listening",
                                exam_id,
                            )

            # Listening Part 3 (5 Real-Life items)
            for item in listening.get("part3") or []:
                if not isinstance(item, dict):
                    continue
                for kv in item.get("key_vocab") or []:
                    if isinstance(kv, dict):
                        _add_term(
                            kv.get("en", ""),
                            kv.get("ja", ""),
                            kv.get("pos", ""),
                            "listening",
                            "listening",
                            exam_id,
                        )

            # Writing useful expressions
            writing = ex.get("writing") or {}
            for w_key in ("summary", "essay"):
                spec = writing.get(w_key) or {}
                if not isinstance(spec, dict):
                    continue
                for expr in spec.get("useful_expressions") or []:
                    if isinstance(expr, dict):
                        _add_term(
                            expr.get("en", ""),
                            expr.get("ja", ""),
                            "表現",
                            "writing_expr",
                            "writing",
                            exam_id,
                        )

        deck = list(entries.values())
        for item in deck:
            item["exam_refs"].sort()
            item["frequency"] = len(item["exam_refs"])

        deck.sort(key=lambda d: (-d["frequency"], -d["occurrences"], d["category"], d["en"].lower()))
        _VOCAB_CACHE_SIG = sig
        _VOCAB_CACHE = deck
        return copy.deepcopy(deck)


def _count_words_simple(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*", str(text or "")))


def validate_exam_dict(exam: dict[str, Any]) -> list[str]:
    """
    Validate an exam dict against `docs/PRE1_SCHEMA_SPEC.md`.
    Returns a list of human-readable error strings (empty list == valid).
    """
    errors: list[str] = []
    if not isinstance(exam, dict):
        return ["Exam root must be a JSON object (dict)."]

    eid = str(exam.get("exam_id", "<unknown>"))
    prefix = f"[{eid}]"

    # Top-level fields
    for field in ("exam_id", "exam_number", "title", "theme_tag", "difficulty", "estimated_time"):
        if field not in exam or exam[field] in (None, ""):
            errors.append(f"{prefix} Missing required top-level field: {field}")

    if not isinstance(exam.get("exam_number"), int) or exam["exam_number"] < 1:
        errors.append(f"{prefix} exam_number must be a positive integer.")

    et = exam.get("estimated_time")
    if isinstance(et, dict):
        if et.get("written_minutes") != 90 or et.get("listening_minutes") != 29:
            errors.append(
                f"{prefix} estimated_time must be written_minutes=90, listening_minutes=29 (got {et})."
            )

    # Reading section (31 questions total)
    reading = exam.get("reading")
    if not isinstance(reading, dict):
        errors.append(f"{prefix} Missing or invalid 'reading' object.")
    else:
        # Part 1: 18 questions (1..18)
        part1 = reading.get("part1")
        if not isinstance(part1, list):
            errors.append(f"{prefix} reading.part1 must be a list.")
        else:
            if len(part1) != 18:
                errors.append(f"{prefix} reading.part1 must have 18 questions (got {len(part1)}).")
            expected_nums = list(range(1, 19))
            actual_nums = [q.get("number") for q in part1 if isinstance(q, dict)]
            if actual_nums != expected_nums:
                errors.append(
                    f"{prefix} reading.part1 numbers must be 1..18 in order (got {actual_nums})."
                )
            for idx, q in enumerate(part1, start=1):
                if not isinstance(q, dict):
                    errors.append(f"{prefix} reading.part1[{idx}] is not a dict.")
                    continue
                qnum = q.get("number", idx)
                cat = q.get("category")
                if cat not in VALID_PART1_CATEGORIES:
                    errors.append(f"{prefix} R-Part1 Q{qnum}: invalid category '{cat}'.")
                if not str(q.get("prompt", "")).strip():
                    errors.append(f"{prefix} R-Part1 Q{qnum}: empty prompt.")
                choices = q.get("choices")
                if (
                    not isinstance(choices, list)
                    or len(choices) != 4
                    or any(not str(c).strip() for c in choices)
                    or len(set(str(c).strip() for c in choices)) != 4
                ):
                    errors.append(f"{prefix} R-Part1 Q{qnum}: must have 4 unique non-empty choices.")
                ans = q.get("answer")
                if not isinstance(ans, int) or not (1 <= ans <= 4):
                    errors.append(f"{prefix} R-Part1 Q{qnum}: answer must be integer 1..4 (got {ans}).")
                if not str(q.get("explanation", "")).strip():
                    errors.append(f"{prefix} R-Part1 Q{qnum}: missing explanation.")
                if not str(q.get("translation", "")).strip():
                    errors.append(f"{prefix} R-Part1 Q{qnum}: missing translation.")

        # Part 2: 2 passages (2A: 19..21, 2B: 22..24)
        part2 = reading.get("part2")
        if not isinstance(part2, list) or len(part2) != 2:
            errors.append(
                f"{prefix} reading.part2 must be a list of 2 passages "
                f"(got {len(part2) if isinstance(part2, list) else type(part2).__name__})."
            )
        else:
            p2_nums: list[Any] = []
            for idx, passage in enumerate(part2):
                if not isinstance(passage, dict):
                    errors.append(f"{prefix} reading.part2[{idx}] is not a dict.")
                    continue
                plabel = passage.get("label", f"part2[{idx}]")
                paras = passage.get("paragraphs")
                trans = passage.get("paragraph_translations")
                if not isinstance(paras, list) or len(paras) != 3:
                    errors.append(f"{prefix} R-{plabel}: must have 3 paragraphs.")
                if not isinstance(trans, list) or (isinstance(paras, list) and len(trans) != len(paras)):
                    errors.append(f"{prefix} R-{plabel}: paragraph_translations count mismatch.")
                qs = passage.get("questions")
                if not isinstance(qs, list) or len(qs) != 3:
                    errors.append(f"{prefix} R-{plabel}: must have 3 questions.")
                else:
                    for q in qs:
                        if not isinstance(q, dict):
                            errors.append(f"{prefix} R-{plabel}: invalid question entry.")
                            continue
                        p2_nums.append(q.get("number"))
                        choices = q.get("choices")
                        if not isinstance(choices, list) or len(choices) != 4:
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: must have 4 choices.")
                        ans = q.get("answer")
                        if not isinstance(ans, int) or not (1 <= ans <= 4):
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: answer must be 1..4.")
                        if not str(q.get("explanation", "")).strip():
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: missing explanation.")
            if p2_nums != [19, 20, 21, 22, 23, 24]:
                errors.append(f"{prefix} reading.part2 question numbers must be 19..24 (got {p2_nums}).")

        # Part 3: 2 passages (3A: 3 Qs 25..27, 3B: 4 Qs 28..31)
        part3 = reading.get("part3")
        if not isinstance(part3, list) or len(part3) != 2:
            errors.append(f"{prefix} reading.part3 must be a list of 2 passages.")
        else:
            p3_nums: list[Any] = []
            expected_q_counts = [3, 4]
            for idx, passage in enumerate(part3):
                if not isinstance(passage, dict):
                    errors.append(f"{prefix} reading.part3[{idx}] is not a dict.")
                    continue
                plabel = passage.get("label", f"part3[{idx}]")
                paras = passage.get("paragraphs")
                trans = passage.get("paragraph_translations")
                if not isinstance(paras, list) or len(paras) < 3:
                    errors.append(f"{prefix} R-{plabel}: must have at least 3 paragraphs.")
                if not isinstance(trans, list) or (isinstance(paras, list) and len(trans) != len(paras)):
                    errors.append(f"{prefix} R-{plabel}: paragraph_translations count mismatch.")
                qs = passage.get("questions")
                if not isinstance(qs, list) or len(qs) != expected_q_counts[idx]:
                    errors.append(
                        f"{prefix} R-{plabel}: expected {expected_q_counts[idx]} questions "
                        f"(got {len(qs) if isinstance(qs, list) else 0})."
                    )
                else:
                    for q in qs:
                        if not isinstance(q, dict):
                            errors.append(f"{prefix} R-{plabel}: invalid question entry.")
                            continue
                        p3_nums.append(q.get("number"))
                        if not str(q.get("question", "")).strip():
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: missing question text.")
                        choices = q.get("choices")
                        if not isinstance(choices, list) or len(choices) != 4:
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: must have 4 choices.")
                        ans = q.get("answer")
                        if not isinstance(ans, int) or not (1 <= ans <= 4):
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: answer must be 1..4.")
                        if not str(q.get("explanation", "")).strip():
                            errors.append(f"{prefix} R-{plabel} Q{q.get('number')}: missing explanation.")
            if p3_nums != [25, 26, 27, 28, 29, 30, 31]:
                errors.append(f"{prefix} reading.part3 question numbers must be 25..31 (got {p3_nums}).")

    # Writing section (2 tasks)
    writing = exam.get("writing")
    if not isinstance(writing, dict):
        errors.append(f"{prefix} Missing or invalid 'writing' object.")
    else:
        summary = writing.get("summary")
        if not isinstance(summary, dict):
            errors.append(f"{prefix} writing.summary missing.")
        else:
            sp = summary.get("source_paragraphs")
            st = summary.get("source_translations")
            kp = summary.get("key_points")
            if not isinstance(sp, list) or len(sp) != 3:
                errors.append(f"{prefix} writing.summary.source_paragraphs must have 3 paragraphs.")
            if not isinstance(st, list) or (isinstance(sp, list) and len(st) != len(sp)):
                errors.append(f"{prefix} writing.summary.source_translations count mismatch.")
            if not isinstance(kp, list) or len(kp) < 3:
                errors.append(f"{prefix} writing.summary.key_points must have at least 3 points.")
            ma = str(summary.get("model_answer", "")).strip()
            if not ma:
                errors.append(f"{prefix} writing.summary.model_answer is empty.")
            else:
                wc = _count_words_simple(ma)
                if not (58 <= wc <= 72):
                    errors.append(
                        f"{prefix} writing.summary.model_answer word count {wc} is out of expected range (60-70)."
                    )

        essay = writing.get("essay")
        if not isinstance(essay, dict):
            errors.append(f"{prefix} writing.essay missing.")
        else:
            if not str(essay.get("topic", "")).strip():
                errors.append(f"{prefix} writing.essay.topic is empty.")
            pts = essay.get("points")
            if not isinstance(pts, list) or len(pts) != 4:
                errors.append(f"{prefix} writing.essay.points must have 4 items.")
            for mfield in ("model_answer_agree", "model_answer_disagree"):
                txt = str(essay.get(mfield, "")).strip()
                if not txt:
                    errors.append(f"{prefix} writing.essay.{mfield} is empty.")
                else:
                    wc = _count_words_simple(txt)
                    if not (118 <= wc <= 155):
                        errors.append(
                            f"{prefix} writing.essay.{mfield} word count {wc} is out of expected range (120-150)."
                        )

    # Listening section (29 questions total across 3 parts)
    listening = exam.get("listening")
    if not isinstance(listening, dict):
        errors.append(f"{prefix} Missing or invalid 'listening' object.")
    else:
        # Part 1: 12 dialogues (1..12)
        lp1 = listening.get("part1")
        if not isinstance(lp1, list) or len(lp1) != 12:
            errors.append(
                f"{prefix} listening.part1 must have 12 questions (got {len(lp1) if isinstance(lp1, list) else 0})."
            )
        else:
            nums = [q.get("number") for q in lp1 if isinstance(q, dict)]
            if nums != list(range(1, 13)):
                errors.append(f"{prefix} listening.part1 numbers must be 1..12 (got {nums}).")
            for idx, q in enumerate(lp1, start=1):
                if not isinstance(q, dict):
                    errors.append(f"{prefix} listening.part1[{idx}] is not a dict.")
                    continue
                qnum = q.get("number", idx)
                dlg = q.get("dialogue")
                if not isinstance(dlg, list) or len(dlg) < 2:
                    errors.append(f"{prefix} L-Part1 Q{qnum}: dialogue must have >= 2 turns.")
                if not str(q.get("question", "")).strip():
                    errors.append(f"{prefix} L-Part1 Q{qnum}: missing question.")
                choices = q.get("choices")
                if not isinstance(choices, list) or len(choices) != 4:
                    errors.append(f"{prefix} L-Part1 Q{qnum}: must have 4 choices.")
                ans = q.get("answer")
                if not isinstance(ans, int) or not (1 <= ans <= 4):
                    errors.append(f"{prefix} L-Part1 Q{qnum}: answer must be 1..4.")
                if not str(q.get("explanation", "")).strip():
                    errors.append(f"{prefix} L-Part1 Q{qnum}: missing explanation.")

        # Part 2: 6 passages A-F x 2 questions = 12 questions (13..24)
        lp2 = listening.get("part2")
        if not isinstance(lp2, list) or len(lp2) != 6:
            errors.append(
                f"{prefix} listening.part2 must have 6 passages (got {len(lp2) if isinstance(lp2, list) else 0})."
            )
        else:
            expected_labels = ["A", "B", "C", "D", "E", "F"]
            l2_nums: list[Any] = []
            for idx, psg in enumerate(lp2):
                if not isinstance(psg, dict):
                    errors.append(f"{prefix} listening.part2[{idx}] is not a dict.")
                    continue
                plabel = psg.get("label", f"part2[{idx}]")
                if idx < len(expected_labels) and psg.get("label") != expected_labels[idx]:
                    errors.append(
                        f"{prefix} L-Part2[{idx}]: expected label {expected_labels[idx]} (got {plabel})."
                    )
                if not str(psg.get("passage", "")).strip():
                    errors.append(f"{prefix} L-Part2 Passage {plabel}: missing passage.")
                qs = psg.get("questions")
                if not isinstance(qs, list) or len(qs) != 2:
                    errors.append(f"{prefix} L-Part2 Passage {plabel}: must have 2 questions.")
                else:
                    for q in qs:
                        if not isinstance(q, dict):
                            errors.append(f"{prefix} L-Part2 Passage {plabel}: invalid question entry.")
                            continue
                        qnum = q.get("number")
                        l2_nums.append(qnum)
                        if not str(q.get("question", "")).strip():
                            errors.append(f"{prefix} L-Part2 Q{qnum}: missing question.")
                        choices = q.get("choices")
                        if not isinstance(choices, list) or len(choices) != 4:
                            errors.append(f"{prefix} L-Part2 Q{qnum}: must have 4 choices.")
                        ans = q.get("answer")
                        if not isinstance(ans, int) or not (1 <= ans <= 4):
                            errors.append(f"{prefix} L-Part2 Q{qnum}: answer must be 1..4.")
                        if not str(q.get("explanation", "")).strip():
                            errors.append(f"{prefix} L-Part2 Q{qnum}: missing explanation.")
            if l2_nums != list(range(13, 25)):
                errors.append(f"{prefix} listening.part2 question numbers must be 13..24 (got {l2_nums}).")

        # Part 3: 5 Real-Life items (25..29)
        lp3 = listening.get("part3")
        if not isinstance(lp3, list) or len(lp3) != 5:
            errors.append(
                f"{prefix} listening.part3 must have 5 Real-Life items "
                f"(got {len(lp3) if isinstance(lp3, list) else 0})."
            )
        else:
            nums = [q.get("number") for q in lp3 if isinstance(q, dict)]
            if nums != list(range(25, 30)):
                errors.append(f"{prefix} listening.part3 numbers must be 25..29 (got {nums}).")
            for idx, q in enumerate(lp3, start=25):
                if not isinstance(q, dict):
                    errors.append(f"{prefix} listening.part3[{idx}] is not a dict.")
                    continue
                qnum = q.get("number", idx)
                for fld in ("situation", "question", "announcement", "explanation"):
                    if not str(q.get(fld, "")).strip():
                        errors.append(f"{prefix} L-Part3 Q{qnum}: missing {fld}.")
                choices = q.get("choices")
                if not isinstance(choices, list) or len(choices) != 4:
                    errors.append(f"{prefix} L-Part3 Q{qnum}: must have 4 choices.")
                ans = q.get("answer")
                if not isinstance(ans, int) or not (1 <= ans <= 4):
                    errors.append(f"{prefix} L-Part3 Q{qnum}: answer must be 1..4.")

    return errors
