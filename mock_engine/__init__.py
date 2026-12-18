"""
English B2-C1 Mock Studio — Core Engine Package (`mock_engine`)
===============================================================
Clean re-exports of:
- Exam Loader & Validator (`exam_loader`)
- Auto-Grading, Writing Analyzer & 3-Skill Scaled Score Estimator (`grading_engine`)
- EN/JA Multi-Speaker Parallel Neural TTS & Bilingual Speech (`tts_service`)
- Pure-Python OOXML A3 2-Column 2-Page UD-Font Word Exporter (`docx_exporter`)
"""
from __future__ import annotations

from .docx_exporter import (
    DEFAULT_FONT_KEY,
    DEFAULT_ORIENTATION,
    UD_FONT_CATALOG,
    estimate_exam_layout_metrics,
    export_all_exams_zip,
    export_exam_docx,
    generate_exam_docx,
    get_font_catalog,
    resolve_ud_font_name,
    select_auto_fit_profile,
)
from .exam_loader import (
    DEFAULT_DATA_DIR,
    VALID_PART1_CATEGORIES,
    build_vocab_deck,
    get_analysis,
    get_exam,
    list_exams_summary,
    load_all_exams,
    reload_all,
    set_asset_vault,
    validate_exam_dict,
)
from .grading_engine import (
    CATEGORY_LABELS_JA,
    MAX_SKILL_SCALED,
    MAX_TOTAL_SCALED,
    PASS_SCALED_THRESHOLD,
    analyze_writing_essay,
    analyze_writing_summary,
    count_english_words,
    estimate_scaled_score,
    grade_exam,
    raw_ratio_to_skill_scaled,
)
from .tts_service import (
    DEFAULT_EN_FEMALE_VOICE_ID,
    DEFAULT_EN_MALE_VOICE_ID,
    DEFAULT_EN_NARRATOR_VOICE_ID,
    DEFAULT_EN_VOICE_ID,
    DEFAULT_JA_VOICE_ID,
    MAX_CACHE_FILES,
    NEURAL_EN_VOICES,
    NEURAL_JA_VOICES,
    clear_tts_cache,
    generate_silence_mp3,
    get_tts_status,
    is_neural_available,
    parse_bilingual_segments,
    prepare_japanese_speech,
    strip_mp3_tags,
    synthesize_bilingual_mp3,
    synthesize_full_listening_mp3,
    synthesize_listening_item,
    synthesize_mp3,
    synthesize_utterance,
)

__all__ = [
    # exam_loader
    "DEFAULT_DATA_DIR",
    "VALID_PART1_CATEGORIES",
    "build_vocab_deck",
    "get_analysis",
    "get_exam",
    "list_exams_summary",
    "load_all_exams",
    "reload_all",
    "set_asset_vault",
    "validate_exam_dict",
    # grading_engine
    "CATEGORY_LABELS_JA",
    "MAX_SKILL_SCALED",
    "MAX_TOTAL_SCALED",
    "PASS_SCALED_THRESHOLD",
    "analyze_writing_essay",
    "analyze_writing_summary",
    "count_english_words",
    "estimate_scaled_score",
    "grade_exam",
    "raw_ratio_to_skill_scaled",
    # tts_service
    "DEFAULT_EN_FEMALE_VOICE_ID",
    "DEFAULT_EN_MALE_VOICE_ID",
    "DEFAULT_EN_NARRATOR_VOICE_ID",
    "DEFAULT_EN_VOICE_ID",
    "DEFAULT_JA_VOICE_ID",
    "MAX_CACHE_FILES",
    "NEURAL_EN_VOICES",
    "NEURAL_JA_VOICES",
    "clear_tts_cache",
    "generate_silence_mp3",
    "get_tts_status",
    "is_neural_available",
    "parse_bilingual_segments",
    "prepare_japanese_speech",
    "strip_mp3_tags",
    "synthesize_bilingual_mp3",
    "synthesize_full_listening_mp3",
    "synthesize_listening_item",
    "synthesize_mp3",
    "synthesize_utterance",
    # docx_exporter
    "DEFAULT_FONT_KEY",
    "DEFAULT_ORIENTATION",
    "UD_FONT_CATALOG",
    "estimate_exam_layout_metrics",
    "export_all_exams_zip",
    "export_exam_docx",
    "generate_exam_docx",
    "get_font_catalog",
    "resolve_ud_font_name",
    "select_auto_fit_profile",
]
