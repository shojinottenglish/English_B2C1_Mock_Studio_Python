"""
English B2-C1 Mock Studio — Native-like EN/JA Neural TTS & Multi-Speaker Listening MP3 Service
==============================================================================================
- Pure Python 3.10+ stdlib importable (zero mandatory pip dependencies; `edge_tts` is lazy-imported).
- 7 Japanese neural voices + 10 English neural voices (US/UK/AU + latest Multilingual Neural).
- Multi-speaker listening MP3 synthesis (Narrator + alternating Male/Female dialogue voices,
  Passage A-F monologues with 2 questions each, and Part 3 Real-Life announcements with pre-read pause
  via pure-Python valid silent MP3 frames — NO ffmpeg!).
- Full-exam 3-part 29-question listening MP3 builder:
  Part 1 (No.1-12 dialogues) + Part 2 (Passages A-F, No.13-24) + Part 3 (Real-Life No.25-29) + Outro.
- Bilingual Japanese/English text segmentation (`parse_bilingual_segments`) for click-to-read.
- Thread-safe SHA-256 disk caching (up to 12,000 MP3 files).
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Voice Catalog Constants
# ---------------------------------------------------------------------------

DEFAULT_JA_VOICE_ID = "ja-JP-NanamiNeural"
DEFAULT_EN_FEMALE_VOICE_ID = "en-US-AvaMultilingualNeural"
DEFAULT_EN_MALE_VOICE_ID = "en-US-AndrewMultilingualNeural"
DEFAULT_EN_NARRATOR_VOICE_ID = "en-US-BrianMultilingualNeural"
DEFAULT_EN_VOICE_ID = DEFAULT_EN_FEMALE_VOICE_ID

MAX_CACHE_FILES = 12000
_CACHE_LOCK = threading.RLock()

NEURAL_JA_VOICES: list[dict[str, Any]] = [
    {
        "id": "ja-JP-NanamiNeural",
        "lang": "ja-JP",
        "name": "ナナミ",
        "label": "ナナミ（女性・やさしく明瞭・おすすめ）",
        "gender": "female",
        "persona": "gentle",
        "description": "やさしく明瞭で聞き取りやすい標準の日本語解説ボイス",
        "recommended": True,
    },
    {
        "id": "ja-JP-KeitaNeural",
        "lang": "ja-JP",
        "name": "ケイタ",
        "label": "ケイタ（男性・落ち着いた先生）",
        "gender": "male",
        "persona": "calm",
        "description": "落ち着いたトーンで丁寧に解説する男性ボイス",
        "recommended": False,
    },
    {
        "id": "ja-JP-AoiNeural",
        "lang": "ja-JP",
        "name": "アオイ",
        "label": "アオイ（女性・明るくハキハキ）",
        "gender": "female",
        "persona": "bright",
        "description": "明るくテンポよく聞き取れる女性ボイス",
        "recommended": False,
    },
    {
        "id": "ja-JP-DaichiNeural",
        "lang": "ja-JP",
        "name": "ダイチ",
        "label": "ダイチ（男性・はっきり丁寧）",
        "gender": "male",
        "persona": "clear",
        "description": "一音一音が明瞭でポイント解説に向く男性ボイス",
        "recommended": False,
    },
    {
        "id": "ja-JP-MayuNeural",
        "lang": "ja-JP",
        "name": "マユ",
        "label": "マユ（女性・穏やかでやわらかい）",
        "gender": "female",
        "persona": "gentle",
        "description": "長時間の模試復習でも耳が疲れにくい女性ボイス",
        "recommended": False,
    },
    {
        "id": "ja-JP-NaokiNeural",
        "lang": "ja-JP",
        "name": "ナオキ",
        "label": "ナオキ（男性・ニュース解説風）",
        "gender": "male",
        "persona": "clear",
        "description": "安定したリズムで聴きやすい男性ボイス",
        "recommended": False,
    },
    {
        "id": "ja-JP-ShioriNeural",
        "lang": "ja-JP",
        "name": "シオリ",
        "label": "シオリ（女性・親しみやすい）",
        "gender": "female",
        "persona": "bright",
        "description": "親しみやすく自然な抑揚の女性ボイス",
        "recommended": False,
    },
]

NEURAL_EN_VOICES: list[dict[str, Any]] = [
    {
        "id": "en-US-AvaMultilingualNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Ava Multilingual (US)",
        "label": "Ava（米国・最新マルチリンガル女性・標準女性）",
        "gender": "female",
        "role": "female",
        "persona": "natural",
        "description": "極めて人間らしい抑揚を持つ最新世代アメリカ英語・女性ボイス",
        "recommended": True,
    },
    {
        "id": "en-US-AndrewMultilingualNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Andrew Multilingual (US)",
        "label": "Andrew（米国・最新マルチリンガル男性・標準男性）",
        "gender": "male",
        "role": "male",
        "persona": "natural",
        "description": "極めて自然で聞き取りやすい最新世代アメリカ英語・男性ボイス",
        "recommended": True,
    },
    {
        "id": "en-US-BrianMultilingualNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Brian Multilingual (US)",
        "label": "Brian（米国・最新マルチリンガル男性・標準ナレーター）",
        "gender": "male",
        "role": "narrator",
        "persona": "clear",
        "description": "リスニング試験の問題番号・質問読み上げに最適な落ち着いたナレーターボイス",
        "recommended": True,
    },
    {
        "id": "en-US-JennyNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Jenny (US)",
        "label": "Jenny（米国・女性・明瞭でクリア）",
        "gender": "female",
        "role": "female",
        "persona": "clear",
        "description": "クリアで標準的なアメリカ英語の女性ボイス",
        "recommended": False,
    },
    {
        "id": "en-US-GuyNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Guy (US)",
        "label": "Guy（米国・男性・落ち着いた発音）",
        "gender": "male",
        "role": "male",
        "persona": "calm",
        "description": "ニュースや講義形式のモノローグにも合う米国男性ボイス",
        "recommended": False,
    },
    {
        "id": "en-US-AriaNeural",
        "lang": "en-US",
        "accent": "US",
        "name": "Aria (US)",
        "label": "Aria（米国・女性・表情豊か）",
        "gender": "female",
        "role": "female",
        "persona": "expressive",
        "description": "対話文の感情表現が自然な米国女性ボイス",
        "recommended": False,
    },
    {
        "id": "en-GB-SoniaNeural",
        "lang": "en-GB",
        "accent": "UK",
        "name": "Sonia (UK)",
        "label": "Sonia（英国・女性・上品でクリア）",
        "gender": "female",
        "role": "female",
        "persona": "clear",
        "description": "イギリス英語リスニング対策にも最適な女性ボイス",
        "recommended": False,
    },
    {
        "id": "en-GB-RyanNeural",
        "lang": "en-GB",
        "accent": "UK",
        "name": "Ryan (UK)",
        "label": "Ryan（英国・男性・明瞭）",
        "gender": "male",
        "role": "male",
        "persona": "calm",
        "description": "聞き取りやすく落ち着いたイギリス英語の男性ボイス",
        "recommended": False,
    },
    {
        "id": "en-AU-NatashaNeural",
        "lang": "en-AU",
        "accent": "AU",
        "name": "Natasha (AU)",
        "label": "Natasha（豪州・女性・自然）",
        "gender": "female",
        "role": "female",
        "persona": "bright",
        "description": "オーストラリア英語の自然な響きを持つ女性ボイス",
        "recommended": False,
    },
    {
        "id": "en-AU-WilliamNeural",
        "lang": "en-AU",
        "accent": "AU",
        "name": "William (AU)",
        "label": "William（豪州・男性・明瞭）",
        "gender": "male",
        "role": "male",
        "persona": "clear",
        "description": "明瞭で親しみやすいオーストラリア英語の男性ボイス",
        "recommended": False,
    },
]

_VALID_JA_VOICE_IDS: frozenset[str] = frozenset(v["id"] for v in NEURAL_JA_VOICES)
_VALID_EN_VOICE_IDS: frozenset[str] = frozenset(v["id"] for v in NEURAL_EN_VOICES)


# ---------------------------------------------------------------------------
# Bilingual Speech Text Segmentation (Self-Contained)
# ---------------------------------------------------------------------------

_CIRCLED_NUM_MAP: dict[str, str] = {
    "①": "1", "②": "2", "③": "3", "④": "4", "⑤": "5",
    "⑥": "6", "⑦": "7", "⑧": "8", "⑨": "9", "⑩": "10",
}

_RE_HAS_JA = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
_RE_HAS_LATIN = re.compile(r"[A-Za-z]")
_RE_HAS_SPEAKABLE = re.compile(r"[A-Za-z0-9\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
_RE_EMOJI = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0000FE0E\U0000FE0F\U0000200D★☆♪♫※◆◇■□●▲△▼▽▶▷►▸◄◂・•]+"
)
_RE_SAY_TAG = re.compile(r"\[\[say:([^\]]+)\]\]")
_RE_BACKTICK = re.compile(r"`([^`]+)`")
_RE_BLANK_PARENS = re.compile(r"(?:\([\s　_＿]*\)|（[\s　_＿]*）)")
_RE_BLANK_UNDERSCORES = re.compile(r"_{2,}|＿{2,}")

_EN_WORD = r"(?:[A-Za-z]+(?:['’\-][A-Za-z]+)*)"
_EN_TRAILING = r"(?:(?:-[A-Za-z]+)|(?:\d+(?::\d+)?)|(?:[A-Za-z]+(?:['’\-][A-Za-z]+)*))"
_RE_INLINE_ENGLISH = re.compile(
    rf"""
    (?<![A-Za-z0-9])
    (?:
        {_EN_WORD}(?:(?:[,\s]+|[,\s]*/[,\s]*|\s+){_EN_TRAILING})+(?:[.?!]+)?
      | [A-Za-z]+['’\-][A-Za-z]+(?:['’\-][A-Za-z]+)*(?:[.?!]+)?
      | (?:[A-Za-z]{{2,}}|I)(?:[.?!]+)?
    )
    (?![A-Za-z0-9])
    """,
    re.VERBOSE,
)

_JA_GRAMMAR_TOKENS: dict[str, str] = {
    "be動詞": "ビー動詞",
    "ing": "アイエヌジー",
    "-ing": "アイエヌジー",
    "ing形": "アイエヌジー形",
    "-ing形": "アイエヌジー形",
    "ed": "イーディー",
    "-ed": "イーディー",
    "ed形": "イーディー形",
    "p.p.": "過去分詞",
    "pp": "過去分詞",
    "sv": "エスブイ",
    "svc": "エスブイシー",
    "svo": "エスブイオー",
    "svoo": "エスブイオーオー",
    "svoc": "エスブイオーシー",
    "cefr": "セファール",
}


def _strip_markdown(text: str) -> str:
    s = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"^\s*#{1,6}\s+", "", s, flags=re.M)
    s = re.sub(r"^\s*[-・•]\s+", "", s, flags=re.M)
    for _ in range(3):
        s2 = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s2 = re.sub(r"__([^_]+)__", r"\1", s2)
        s2 = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", s2)
        if s2 == s:
            break
        s = s2
    return s


def _normalize_ja_grammar(text: str) -> str:
    s = text
    s = re.sub(r"(?<![A-Za-z])be\s*動詞", "ビー動詞", s, flags=re.I)
    s = re.sub(r"(?<![A-Za-z])p\.p\.(?![A-Za-z])", "過去分詞", s, flags=re.I)
    s = re.sub(r"(?<![A-Za-z])-?ing\s*形", "アイエヌジー形", s, flags=re.I)
    s = re.sub(r"(?<![A-Za-z])-?ed\s*形", "イーディー形", s, flags=re.I)
    s = re.sub(r"\bCEFR\b", "セファール", s)
    s = re.sub(r"\bSVOC\b", "エスブイオーシー", s)
    s = re.sub(r"\bSVOO\b", "エスブイオーオー", s)
    s = re.sub(r"\bSVO\b", "エスブイオー", s)
    s = re.sub(r"\bSVC\b", "エスブイシー", s)
    s = re.sub(r"\bSV\b", "エスブイ", s)
    return s


def _clean_ja_segment(text: str) -> str:
    s = _RE_EMOJI.sub(" ", text)
    for sym, num in _CIRCLED_NUM_MAP.items():
        s = s.replace(sym, f"{num}番、")
    s = re.sub(r"\s*(?:→|⇒)\s*", "、", s)
    s = re.sub(r"\s*↔\s*", " と ", s)
    s = re.sub(r"[×✕✖]\s*", "バツ、", s)
    s = re.sub(r"[○◯◎]\s*", "マル、", s)
    s = re.sub(r"\s*[＝=]\s*", " は ", s)
    s = _RE_BLANK_PARENS.sub(" かっこ ", s)
    s = _RE_BLANK_UNDERSCORES.sub(" かっこ ", s)
    s = re.sub(r"(\d+)\s*[〜～~]\s*(\d+)", r"\1から\2", s)
    s = re.sub(r"([「『（(])\s*[〜～~]+\s*", r"\1", s)
    s = re.sub(r"\s*[〜～~]+\s*([」』）)。、！？.?!])", r"\1", s)
    s = re.sub(r"\s*[〜～~]+\s*", "、", s)
    s = re.sub(r"\s*[／/]\s*", "、", s)
    s = re.sub(r"[：:]\s*", "、", s)
    s = re.sub(r"[（(]\s*[）)]", "", s)
    s = re.sub(r"[「『]\s*[」』]", "", s)
    s = re.sub(r"^\s*[。、,.!?：:／/・）)\]]+\s*", "", s)
    s = re.sub(r"[、,]\s*([。！？])", r"\1", s)
    s = re.sub(r"[、,]{2,}", "、", s)
    s = re.sub(r"\n+", "。", s)
    s = re.sub(r"([。！？])。", r"\1", s)
    s = re.sub(r"。{2,}", "。", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def _clean_en_segment(text: str) -> str:
    s = str(text or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = _RE_EMOJI.sub(" ", s)
    s = _RE_BLANK_PARENS.sub(" blank ", s)
    s = _RE_BLANK_UNDERSCORES.sub(" blank ", s)
    s = re.sub(r"\s*/\s*", ", ", s)
    s = re.sub(r"[〜～~]+", " ", s)
    s = re.sub(r"\.{3,}", " ", s)
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(" ,;:/")


def _split_ja_sentences(text: str, max_len: int = 120) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_len:
        return [cleaned]
    parts = [p.strip() for p in re.findall(r"[^。！？]+[。！？]?", cleaned) if p.strip()]
    out: list[str] = []
    buf = ""
    for p in parts:
        if buf and len(buf) + len(p) > max_len:
            out.append(buf)
            buf = p
        else:
            buf = (buf + p) if buf else p
    if buf:
        out.append(buf)
    return out or [cleaned]


def prepare_japanese_speech(text: str) -> str:
    raw = _strip_markdown(text)
    if not raw.strip():
        return ""
    s = _RE_SAY_TAG.sub(r"\1", raw)
    s = _RE_BACKTICK.sub(
        lambda m: _JA_GRAMMAR_TOKENS.get(m.group(1).strip().lower(), m.group(1).strip()), s
    )
    s = _normalize_ja_grammar(s)
    return _clean_ja_segment(s)


def parse_bilingual_segments(text: str, bilingual: bool = True) -> list[dict[str, str]]:
    """
    Split Japanese explanation text containing embedded English words/phrases into
    ordered `[{"lang": "ja"|"en", "text": "..."}]` segments for native bilingual reading.
    """
    raw = _strip_markdown(text)
    if not raw.strip():
        return []

    if not bilingual:
        ja = prepare_japanese_speech(raw)
        return [{"lang": "ja", "text": s} for s in _split_ja_sentences(ja)] if ja else []

    s = _RE_SAY_TAG.sub(lambda m: f"`{m.group(1).strip()}`", raw)
    tokens: list[tuple[str, str]] = []
    pos = 0
    for m in _RE_BACKTICK.finditer(s):
        if m.start() > pos:
            tokens.append(("prose", s[pos : m.start()]))
        inner = m.group(1).strip()
        low = inner.lower()
        if not inner or not _RE_HAS_SPEAKABLE.search(inner):
            pass
        elif low in _JA_GRAMMAR_TOKENS:
            tokens.append(("ja", _JA_GRAMMAR_TOKENS[low]))
        elif _RE_HAS_LATIN.search(inner) and not _RE_HAS_JA.search(inner):
            tokens.append(("en", inner))
        else:
            tokens.append(("prose", inner))
        pos = m.end()
    if pos < len(s):
        tokens.append(("prose", s[pos:]))

    raw_segments: list[dict[str, str]] = []
    for kind, chunk in tokens:
        if kind in ("en", "ja"):
            raw_segments.append({"lang": kind, "text": chunk})
        else:
            norm = _normalize_ja_grammar(chunk)
            p = 0
            for m in _RE_INLINE_ENGLISH.finditer(norm):
                if m.start() > p:
                    raw_segments.append({"lang": "ja", "text": norm[p : m.start()]})
                en_chunk = m.group(0).strip()
                if en_chunk:
                    raw_segments.append({"lang": "en", "text": en_chunk})
                p = m.end()
            if p < len(norm):
                raw_segments.append({"lang": "ja", "text": norm[p:]})

    merged: list[dict[str, str]] = []
    had_sep = False
    for seg in raw_segments:
        lang = seg["lang"]
        raw_chunk = seg["text"]
        cleaned = _clean_en_segment(raw_chunk) if lang == "en" else _clean_ja_segment(raw_chunk)
        if not cleaned or not _RE_HAS_SPEAKABLE.search(cleaned):
            if raw_chunk.strip():
                had_sep = True
            continue
        if merged and merged[-1]["lang"] == lang:
            prev = merged[-1]["text"]
            if lang == "en":
                joiner = ", " if (had_sep and not re.search(r"[,.;:!?]$", prev)) else " "
                merged[-1]["text"] = re.sub(r"\s+", " ", f"{prev}{joiner}{cleaned}").strip()
            else:
                joiner = "、" if (had_sep and not re.search(r"[、。！？「『（(]$", prev)) else ""
                merged[-1]["text"] = f"{prev}{joiner}{cleaned}"
        else:
            merged.append({"lang": lang, "text": cleaned})
        had_sep = False

    final_segments: list[dict[str, str]] = []
    for seg in merged:
        if seg["lang"] == "ja":
            for part in _split_ja_sentences(seg["text"]):
                if _RE_HAS_SPEAKABLE.search(part):
                    final_segments.append({"lang": "ja", "text": part})
        elif _RE_HAS_SPEAKABLE.search(seg["text"]):
            final_segments.append(seg)
    return final_segments


# ---------------------------------------------------------------------------
# Pure-Python MP3 Frame Helpers & Silent MP3 Generator (NO ffmpeg needed!)
# ---------------------------------------------------------------------------

_MPEG1_L3_BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
_MPEG2_L3_BITRATES = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)
_MPEG_SAMPLE_RATES = {
    3: (44100, 48000, 32000),  # MPEG-1
    2: (22050, 24000, 16000),  # MPEG-2
    0: (11025, 12000, 8000),   # MPEG-2.5
}

# Default edge-tts audio format: MPEG-2 Layer III, 24 kHz, 48 kbps, Mono
_DEFAULT_SILENT_FRAME_HEADER = b"\xff\xf3\x64\xc4"
_DEFAULT_SILENT_FRAME = _DEFAULT_SILENT_FRAME_HEADER + (b"\x00" * 140)
_DEFAULT_SILENT_FRAME_DURATION = 576.0 / 24000.0


def strip_mp3_tags(mp3_bytes: bytes) -> bytes:
    """Strip leading ID3v2 header and trailing ID3v1 tag so MP3 streams concatenate cleanly."""
    data = mp3_bytes
    if len(data) >= 10 and data[:3] == b"ID3":
        size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        offset = 10 + size
        if data[5] & 0x10:
            offset += 10
        if offset < len(data):
            data = data[offset:]

    if len(data) >= 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


def _inspect_first_mp3_frame(mp3_bytes: bytes) -> tuple[bytes, float] | None:
    """
    Inspect the first valid MPEG Layer III frame header in `mp3_bytes` and build a
    matching single zero-payload silent MP3 frame and its duration in seconds.
    """
    data = strip_mp3_tags(mp3_bytes)
    limit = min(len(data) - 4, 4096)
    for i in range(max(0, limit)):
        b0, b1, b2, b3 = data[i], data[i + 1], data[i + 2], data[i + 3]
        if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
            continue
        version = (b1 >> 3) & 0x03
        layer = (b1 >> 1) & 0x03
        br_idx = (b2 >> 4) & 0x0F
        sr_idx = (b2 >> 2) & 0x03
        if version == 1 or layer != 1 or br_idx in (0, 15) or sr_idx == 3:
            continue
        sr_table = _MPEG_SAMPLE_RATES.get(version)
        if not sr_table:
            continue
        sample_rate = sr_table[sr_idx]
        bitrate_kbps = _MPEG1_L3_BITRATES[br_idx] if version == 3 else _MPEG2_L3_BITRATES[br_idx]
        if bitrate_kbps <= 0:
            continue
        bitrate = bitrate_kbps * 1000
        samples_per_frame = 1152 if version == 3 else 576
        coeff = 144 if version == 3 else 72
        frame_size = (coeff * bitrate) // sample_rate
        if frame_size <= 4:
            continue
        clean_b1 = (b1 & 0xFE) | 0x01
        clean_b2 = b2 & 0xFD
        header = bytes((0xFF, clean_b1, clean_b2, b3))
        frame = header + (b"\x00" * (frame_size - 4))
        duration = samples_per_frame / float(sample_rate)
        return frame, duration
    return None


def generate_silence_mp3(seconds: float, reference_mp3: bytes | None = None) -> bytes:
    """
    Generate valid silent MP3 frames of approximately `seconds` duration using pure Python.
    """
    sec = max(0.0, min(30.0, float(seconds)))
    if sec <= 0.0:
        return b""

    frame = _DEFAULT_SILENT_FRAME
    frame_dur = _DEFAULT_SILENT_FRAME_DURATION
    if reference_mp3:
        inspected = _inspect_first_mp3_frame(reference_mp3)
        if inspected is not None:
            frame, frame_dur = inspected

    count = max(1, int(round(sec / frame_dur)))
    return frame * count


# ---------------------------------------------------------------------------
# Engine Availability & Cache Utilities
# ---------------------------------------------------------------------------

def is_neural_available() -> bool:
    """Return True if optional `edge_tts` package is installed and importable."""
    try:
        return importlib.util.find_spec("edge_tts") is not None
    except Exception:
        return False


def _count_cache_files(cache_dir: Path | str | None) -> int:
    if cache_dir is None:
        return 0
    try:
        p = Path(cache_dir)
        if not p.exists() or not p.is_dir():
            return 0
        return sum(1 for f in p.iterdir() if f.is_file() and f.suffix == ".mp3")
    except Exception:
        return 0


def get_tts_status(cache_dir: Path | str | None = None) -> dict[str, Any]:
    """Return TTS engine availability, JA (7) & EN (10) neural voice catalog, and cache stats."""
    return {
        "ok": True,
        "neural_available": is_neural_available(),
        "default_ja_voice": DEFAULT_JA_VOICE_ID,
        "default_en_voice": DEFAULT_EN_VOICE_ID,
        "default_en_female_voice": DEFAULT_EN_FEMALE_VOICE_ID,
        "default_en_male_voice": DEFAULT_EN_MALE_VOICE_ID,
        "default_en_narrator_voice": DEFAULT_EN_NARRATOR_VOICE_ID,
        "ja_voices": [dict(v) for v in NEURAL_JA_VOICES],
        "en_voices": [dict(v) for v in NEURAL_EN_VOICES],
        "cache_files": _count_cache_files(cache_dir),
        "max_cache_files": MAX_CACHE_FILES,
    }


def clear_tts_cache(cache_dir: Path | str | None) -> int:
    """Delete cached `.mp3` files in `cache_dir` and return number of removed files."""
    if cache_dir is None:
        return 0
    cdir = Path(cache_dir)
    removed = 0
    with _CACHE_LOCK:
        if not cdir.exists() or not cdir.is_dir():
            return 0
        for f in list(cdir.iterdir()):
            if f.is_file() and f.suffix == ".mp3":
                try:
                    f.unlink()
                    removed += 1
                except OSError:
                    pass
    return removed


def _prune_cache_if_needed(cache_dir: Path) -> None:
    try:
        mp3s = [f for f in cache_dir.iterdir() if f.is_file() and f.suffix == ".mp3"]
        if len(mp3s) <= MAX_CACHE_FILES:
            return
        mp3s.sort(key=lambda f: f.stat().st_mtime)
        for old_f in mp3s[: len(mp3s) - MAX_CACHE_FILES]:
            try:
                old_f.unlink()
            except OSError:
                pass
    except Exception:
        pass


def _read_cache(cache_dir: Path | str | None, key: str) -> bytes | None:
    if cache_dir is None:
        return None
    cpath = Path(cache_dir) / f"{key}.mp3"
    with _CACHE_LOCK:
        if cpath.exists() and cpath.stat().st_size > 0:
            return cpath.read_bytes()
    return None


def _write_cache(cache_dir: Path | str | None, key: str, audio_bytes: bytes) -> None:
    if cache_dir is None or not audio_bytes:
        return
    cdir = Path(cache_dir)
    cpath = cdir / f"{key}.mp3"
    with _CACHE_LOCK:
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            tmp = cdir / f".tts_{os.getpid()}_{uuid.uuid4().hex[:6]}.tmp"
            tmp.write_bytes(audio_bytes)
            os.replace(tmp, cpath)
            _prune_cache_if_needed(cdir)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Normalization & Synthesis Core
# ---------------------------------------------------------------------------

def _normalize_lang(lang: str | None) -> str:
    raw = str(lang or "en").strip().lower()
    return "ja" if raw.startswith("ja") else "en"


def _normalize_voice(voice: str | None, lang: str, fallback: str | None = None) -> str:
    v = str(voice or "").strip()
    if lang == "ja":
        return v if v in _VALID_JA_VOICE_IDS else (fallback or DEFAULT_JA_VOICE_ID)
    return v if v in _VALID_EN_VOICE_IDS else (fallback or DEFAULT_EN_VOICE_ID)


def _clamp_rate(rate: float | int | str | None) -> float:
    try:
        val = float(rate) if rate is not None else 1.0
    except (TypeError, ValueError):
        val = 1.0
    return round(max(0.5, min(2.0, val)), 2)


def _clamp_pitch(pitch: float | int | str | None) -> float:
    try:
        val = float(pitch) if pitch is not None else 1.0
    except (TypeError, ValueError):
        val = 1.0
    return round(max(0.7, min(1.3, val)), 2)


def _format_edge_rate(rate: float) -> str:
    pct = max(-50, min(100, int(round((rate - 1.0) * 100))))
    return f"{pct:+d}%"


def _format_edge_pitch(pitch: float) -> str:
    hz = max(-25, min(25, int(round((pitch - 1.0) * 50))))
    return f"{hz:+d}Hz"


def _prepare_spoken_text(text: str, lang: str) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    if lang == "en":
        cleaned = _RE_SAY_TAG.sub(r"\1", raw)
        cleaned = _clean_en_segment(cleaned)
        return cleaned
    return prepare_japanese_speech(raw)


def _resolve_voice_prefs(voice_prefs: dict[str, Any] | None) -> dict[str, str]:
    prefs = voice_prefs if isinstance(voice_prefs, dict) else {}
    female = _normalize_voice(
        prefs.get("female") or prefs.get("female_voice") or prefs.get("en_female_voice") or prefs.get("en_voice"),
        "en",
        DEFAULT_EN_FEMALE_VOICE_ID,
    )
    male = _normalize_voice(
        prefs.get("male") or prefs.get("male_voice") or prefs.get("en_male_voice"),
        "en",
        DEFAULT_EN_MALE_VOICE_ID,
    )
    narrator = _normalize_voice(
        prefs.get("narrator") or prefs.get("narrator_voice") or prefs.get("en_narrator_voice"),
        "en",
        DEFAULT_EN_NARRATOR_VOICE_ID,
    )
    ja = _normalize_voice(
        prefs.get("ja") or prefs.get("ja_voice"),
        "ja",
        DEFAULT_JA_VOICE_ID,
    )
    return {
        "female": female,
        "male": male,
        "narrator": narrator,
        "ja": ja,
    }


def _normalize_listening_part(part: int | str) -> int:
    raw = str(part or "1").strip().lower()
    if raw in ("3", "part3", "listening_part3", "p3"):
        return 3
    if raw in ("2", "part2", "listening_part2", "p2"):
        return 2
    return 1


def _pick_gender_voice(speaker_or_gender: Any, voices: dict[str, str]) -> str:
    s = str(speaker_or_gender or "female").strip().upper()
    if s.startswith("M") and not s.startswith("MS"):
        return voices["male"]
    return voices["female"]


async def _edge_tts_collect_mp3(
    spoken: str,
    voice: str,
    rate_str: str,
    pitch_str: str,
    timeout_sec: float = 15.0,
) -> bytes:
    import edge_tts  # type: ignore

    async def _once() -> bytes:
        communicate = edge_tts.Communicate(
            text=spoken,
            voice=voice,
            rate=rate_str,
            pitch=pitch_str,
        )
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                chunks.append(chunk["data"])
        audio = b"".join(chunks)
        if not audio:
            raise RuntimeError("ニューラル音声の合成結果が空でした。")
        return audio

    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            return await asyncio.wait_for(_once(), timeout=timeout_sec)
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.25)
    raise RuntimeError(
        f"ニューラル音声の合成に失敗しました（ネットワーク接続をご確認ください）: {last_exc}"
    ) from last_exc


def _utterance_cache_key(
    norm_lang: str,
    spoken: str,
    norm_voice: str,
    norm_rate: float,
    norm_pitch: float,
) -> str:
    return hashlib.sha256(
        f"utt|{norm_lang}|{spoken}|{norm_voice}|{norm_rate:.2f}|{norm_pitch:.2f}".encode("utf-8")
    ).hexdigest()


async def _synthesize_batch_async(
    items: list[tuple[str, str, str, float, float]],
    cache_dir: Path | str | None,
    max_concurrency: int = 8,
) -> dict[str, bytes]:
    """
    Concurrently synthesize all uncached utterances in a single event loop
    with bounded concurrency and request deduplication.
    """
    results: dict[str, bytes] = {}
    pending: dict[str, tuple[str, str, str, str]] = {}

    for norm_lang, spoken, norm_voice, norm_rate, norm_pitch in items:
        if not spoken:
            continue
        ck = _utterance_cache_key(norm_lang, spoken, norm_voice, norm_rate, norm_pitch)
        if ck in results or ck in pending:
            continue
        cached = _read_cache(cache_dir, ck)
        if cached is not None:
            results[ck] = cached
            continue
        pending[ck] = (
            spoken,
            norm_voice,
            _format_edge_rate(norm_rate),
            _format_edge_pitch(norm_pitch),
        )

    if not pending:
        return results

    if not is_neural_available():
        raise RuntimeError(
            "edge-tts が未導入です。setup_neural_voice_windows.bat または setup_neural_voice_mac.command を実行するか、"
            "ブラウザ標準音声をご利用ください。"
        )

    sem = asyncio.Semaphore(max(1, int(max_concurrency)))

    async def _worker(ck: str, params: tuple[str, str, str, str]) -> tuple[str, bytes]:
        spoken, norm_voice, rate_str, pitch_str = params
        async with sem:
            audio = await _edge_tts_collect_mp3(spoken, norm_voice, rate_str, pitch_str)
            _write_cache(cache_dir, ck, audio)
            return ck, audio

    pairs = await asyncio.gather(*(_worker(ck, p) for ck, p in pending.items()))
    for ck, audio in pairs:
        results[ck] = audio
    return results


def _run_batch_synthesis(
    items: list[tuple[str, str, str, float, float]],
    cache_dir: Path | str | None,
    max_concurrency: int = 8,
) -> dict[str, bytes]:
    try:
        return asyncio.run(
            _synthesize_batch_async(items, cache_dir=cache_dir, max_concurrency=max_concurrency)
        )
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"ニューラル音声の合成に失敗しました（ネットワーク接続をご確認ください）: {exc}"
        ) from exc


def synthesize_utterance(
    text: str,
    lang: str = "en",
    voice: str | None = None,
    rate: float = 1.0,
    cache_dir: Path | str | None = None,
    pitch: float = 1.0,
) -> bytes:
    """
    Synthesize a single English or Japanese utterance to cached MP3 bytes via optional `edge-tts`.
    Cache hits return immediately even offline or without `edge-tts`.
    """
    norm_lang = _normalize_lang(lang)
    spoken = _prepare_spoken_text(text, norm_lang)
    if not spoken:
        raise ValueError("読み上げるテキストが空です。")

    norm_voice = _normalize_voice(voice, norm_lang)
    norm_rate = _clamp_rate(rate)
    norm_pitch = _clamp_pitch(pitch)

    cache_key = _utterance_cache_key(norm_lang, spoken, norm_voice, norm_rate, norm_pitch)
    cached = _read_cache(cache_dir, cache_key)
    if cached is not None:
        return cached

    if not is_neural_available():
        raise RuntimeError(
            "edge-tts が未導入です。setup_neural_voice_windows.bat または setup_neural_voice_mac.command を実行するか、"
            "ブラウザ標準音声をご利用ください。"
        )

    rate_str = _format_edge_rate(norm_rate)
    pitch_str = _format_edge_pitch(norm_pitch)
    try:
        audio = asyncio.run(_edge_tts_collect_mp3(spoken, norm_voice, rate_str, pitch_str))
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"ニューラル音声の合成に失敗しました（ネットワーク接続をご確認ください）: {exc}"
        ) from exc

    _write_cache(cache_dir, cache_key, audio)
    return audio


# Convenience alias
synthesize_mp3 = synthesize_utterance


def synthesize_bilingual_mp3(
    text: str,
    voice_prefs: dict[str, Any] | None = None,
    rate_ja: float = 1.0,
    rate_en: float = 1.0,
    cache_dir: Path | str | None = None,
) -> bytes:
    """Synthesize Japanese explanation text with embedded English phrases into one seamless MP3 (parallel)."""
    segments = parse_bilingual_segments(text, bilingual=True)
    if not segments:
        raise ValueError("読み上げるテキストが空です。")

    voices = _resolve_voice_prefs(voice_prefs)
    r_ja = _clamp_rate(rate_ja)
    r_en = _clamp_rate(rate_en)

    key_payload = json.dumps(
        {"t": "bi", "segs": segments, "v": [voices["ja"], voices["female"]], "r": [r_ja, r_en]},
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = hashlib.sha256(key_payload.encode("utf-8")).hexdigest()
    cached = _read_cache(cache_dir, cache_key)
    if cached is not None:
        return cached

    batch_specs: list[tuple[str, str, str, float, float]] = []
    ordered_keys: list[str] = []
    for seg in segments:
        norm_lang = _normalize_lang(seg["lang"])
        spoken = _prepare_spoken_text(seg["text"], norm_lang)
        if not spoken:
            continue
        v = _normalize_voice(voices["ja"] if norm_lang == "ja" else voices["female"], norm_lang)
        r = r_ja if norm_lang == "ja" else r_en
        batch_specs.append((norm_lang, spoken, v, r, 1.0))
        ordered_keys.append(_utterance_cache_key(norm_lang, spoken, v, r, 1.0))

    audio_map = _run_batch_synthesis(batch_specs, cache_dir=cache_dir, max_concurrency=8)

    parts: list[bytes] = []
    ref_mp3: bytes | None = None
    for idx, ck in enumerate(ordered_keys):
        raw_audio = audio_map[ck]
        stripped = strip_mp3_tags(raw_audio)
        if ref_mp3 is None:
            ref_mp3 = stripped
        if idx > 0:
            parts.append(generate_silence_mp3(0.18, reference_mp3=ref_mp3))
        parts.append(stripped)

    merged = b"".join(parts)
    _write_cache(cache_dir, cache_key, merged)
    return merged


def _build_listening_item_plan(
    item: dict[str, Any],
    part_num: int,
    voices: dict[str, str],
    pause_sec: float,
    preread_sec: float = 0.0,
) -> list[tuple[Any, ...]]:
    """
    Build the ordered audio assembly plan for a CEFR B2-C1 listening unit:
    - Part 1 (No.1-12 dialogues):
      Narrator "Number X." -> M/W dialogue turns -> pause -> Narrator "Question. <question>" -> `pause_sec`.
    - Part 2 (Passages A-F, 2 Qs each, No.13-24):
      * Passage object with `questions` list:
        Narrator "Passage A." -> speaker reads `passage` once -> pause ->
        Narrator "Number 13. <q1>" -> pause -> Narrator "Number 14. <q2>" -> `pause_sec`.
      * Single-question fallback object (flat):
        Narrator "Number X." -> optional passage -> Narrator "Question. <question>" -> `pause_sec`.
    - Part 3 (Real-Life No.25-29):
      Narrator "Number X." -> optional pre-read cue & silence (`preread_sec`) for printed Situation/Question ->
      speaker reads `announcement` -> pause -> Narrator "Question. <question>" -> `pause_sec`.
    """
    plan: list[tuple[Any, ...]] = []

    if part_num == 1:
        qnum = item.get("number", 1)
        plan.append(("speech", f"Number {qnum}.", voices["narrator"]))
        plan.append(("pause", 0.45))

        dialogue = item.get("dialogue") or []
        if not dialogue:
            raise ValueError(f"リスニング第1部 No.{qnum} の対話テキストが空です。")
        for idx, turn in enumerate(dialogue):
            if not isinstance(turn, dict):
                continue
            txt = str(turn.get("text", "")).strip()
            if not txt:
                continue
            v = _pick_gender_voice(turn.get("speaker", "Woman"), voices)
            if idx > 0:
                plan.append(("pause", 0.30))
            plan.append(("speech", txt, v))
        plan.append(("pause", 0.55))

        question = str(item.get("question", "")).strip()
        if question:
            plan.append(("speech", f"Question. {question}", voices["narrator"]))
        if pause_sec > 0:
            plan.append(("pause", pause_sec))
        return plan

    if part_num == 2:
        nested_qs = item.get("questions")
        if isinstance(nested_qs, list) and nested_qs:
            plabel = str(item.get("label", "")).strip()
            passage = str(item.get("passage", "")).strip()
            if not passage:
                raise ValueError(f"リスニング第2部 Passage {plabel or '?'} のパッセージが空です。")
            intro_txt = f"Passage {plabel}." if plabel else "Listen to the following passage."
            plan.append(("speech", intro_txt, voices["narrator"]))
            plan.append(("pause", 0.50))

            v = _pick_gender_voice(item.get("speaker_gender", "female"), voices)
            plan.append(("speech", passage, v))
            plan.append(("pause", 0.70))

            between_q_pause = pause_sec if pause_sec > 0 else 0.85
            for q_idx, q in enumerate(nested_qs):
                if not isinstance(q, dict):
                    continue
                qnum = q.get("number", "")
                qtext = str(q.get("question", "")).strip()
                if qtext:
                    prefix = f"Number {qnum}. " if qnum != "" else "Question. "
                    plan.append(("speech", f"{prefix}{qtext}", voices["narrator"]))
                if q_idx < len(nested_qs) - 1:
                    plan.append(("pause", between_q_pause))
                elif pause_sec > 0:
                    plan.append(("pause", pause_sec))
            return plan

        # Single question replay or flat fallback
        qnum = item.get("number", 13)
        plan.append(("speech", f"Number {qnum}.", voices["narrator"]))
        plan.append(("pause", 0.45))
        passage = str(item.get("passage", "")).strip()
        if passage:
            v = _pick_gender_voice(item.get("speaker_gender", "female"), voices)
            plan.append(("speech", passage, v))
            plan.append(("pause", 0.65))
        question = str(item.get("question", "")).strip()
        if question:
            plan.append(("speech", f"Question. {question}", voices["narrator"]))
        if pause_sec > 0:
            plan.append(("pause", pause_sec))
        return plan

    # Part 3: Real-Life (No.25-29)
    qnum = item.get("number", 25)
    plan.append(("speech", f"Number {qnum}.", voices["narrator"]))
    plan.append(("pause", 0.45))

    if preread_sec > 0:
        plan.append(("speech", "Read the situation and the question.", voices["narrator"]))
        plan.append(("pause", preread_sec))

    announcement = str(item.get("announcement", "") or item.get("passage", "")).strip()
    if not announcement:
        raise ValueError(f"リスニング第3部 No.{qnum} のアナウンス本文が空です。")
    v = _pick_gender_voice(item.get("speaker_gender", "female"), voices)
    plan.append(("speech", announcement, v))
    plan.append(("pause", 0.65))

    question = str(item.get("question", "")).strip()
    if question:
        plan.append(("speech", f"Question. {question}", voices["narrator"]))
    if pause_sec > 0:
        plan.append(("pause", pause_sec))
    return plan


def _assemble_plan_mp3(
    plan: list[tuple[Any, ...]],
    norm_rate: float,
    audio_map: dict[str, bytes],
) -> bytes:
    audio_chunks: list[bytes] = []
    ref_mp3: bytes | None = None
    for step in plan:
        if step[0] == "speech":
            _, txt, voice_id = step
            spoken = _prepare_spoken_text(txt, "en")
            if not spoken:
                continue
            ck = _utterance_cache_key("en", spoken, _normalize_voice(voice_id, "en"), norm_rate, 1.0)
            clean_seg = strip_mp3_tags(audio_map[ck])
            if ref_mp3 is None:
                ref_mp3 = clean_seg
            audio_chunks.append(clean_seg)
        else:
            _, dur = step
            audio_chunks.append(generate_silence_mp3(float(dur), reference_mp3=ref_mp3))
    return b"".join(audio_chunks)


def synthesize_listening_item(
    item: dict[str, Any],
    part: int | str = 1,
    voice_prefs: dict[str, Any] | None = None,
    rate: float = 1.0,
    pause_seconds: float = 1.0,
    cache_dir: Path | str | None = None,
    preread_seconds: float = 0.0,
) -> bytes:
    """
    Synthesize a multi-speaker CEFR B2-C1 listening unit MP3 in ONE parallel wave:
    - Part 1 (No.1-12): Narrator "Number X." -> M/W dialogue -> Narrator "Question. ..." -> silence.
    - Part 2 (Passages A-F, No.13-24): Narrator "Passage A." -> monologue spoken once ->
      Narrator reads Q1 & Q2 -> silence.
    - Part 3 (Real-Life No.25-29): Narrator "Number X." -> optional pre-read pause ->
      announcement -> Narrator "Question. ..." -> silence.
    """
    if not isinstance(item, dict):
        raise ValueError("リスニング問題データが不正です。")

    part_num = _normalize_listening_part(part)
    voices = _resolve_voice_prefs(voice_prefs)
    norm_rate = _clamp_rate(rate)
    pause_sec = round(max(0.0, min(15.0, float(pause_seconds))), 2)
    preread_sec = round(max(0.0, min(15.0, float(preread_seconds))), 2)

    plan = _build_listening_item_plan(item, part_num, voices, pause_sec, preread_sec=preread_sec)

    key_payload = json.dumps(
        {"t": "litem_b2c1", "part": part_num, "rate": norm_rate, "plan": plan},
        ensure_ascii=False,
    )
    cache_key = hashlib.sha256(key_payload.encode("utf-8")).hexdigest()
    cached = _read_cache(cache_dir, cache_key)
    if cached is not None:
        return cached

    if not is_neural_available():
        raise RuntimeError(
            "edge-tts が未導入です。setup_neural_voice_windows.bat または setup_neural_voice_mac.command を実行するか、"
            "ブラウザ標準音声をご利用ください。"
        )

    batch_specs: list[tuple[str, str, str, float, float]] = []
    for step in plan:
        if step[0] == "speech":
            _, txt, voice_id = step
            spoken = _prepare_spoken_text(txt, "en")
            if spoken:
                batch_specs.append(("en", spoken, _normalize_voice(voice_id, "en"), norm_rate, 1.0))

    audio_map = _run_batch_synthesis(batch_specs, cache_dir=cache_dir, max_concurrency=8)
    merged = _assemble_plan_mp3(plan, norm_rate, audio_map)
    _write_cache(cache_dir, cache_key, merged)
    return merged


def synthesize_full_listening_mp3(
    exam: dict[str, Any],
    voice_prefs: dict[str, Any] | None = None,
    rate: float = 1.0,
    pause_seconds: float = 10.0,
    cache_dir: Path | str | None = None,
    part3_preread_seconds: float = 10.0,
) -> bytes:
    """
    Build a complete 3-part 29-question CEFR B2-C1 listening MP3 in ONE parallel batch wave:
    Opening + Part 1 (No.1-12) + Part 2 (Passages A-F, No.13-24) + Part 3 (Real-Life No.25-29) + Outro.
    """
    if not isinstance(exam, dict):
        raise ValueError("模試データが不正です。")

    exam_id = str(exam.get("exam_id", "exam"))
    voices = _resolve_voice_prefs(voice_prefs)
    norm_rate = _clamp_rate(rate)
    pause_sec = round(max(0.5, min(15.0, float(pause_seconds))), 2)
    preread_sec = round(max(0.0, min(15.0, float(part3_preread_seconds))), 2)

    listening = exam.get("listening") or {}
    part1 = listening.get("part1") or []
    part2 = listening.get("part2") or []
    part3 = listening.get("part3") or []
    if not part1 and not part2 and not part3:
        raise ValueError("この模試にはリスニング問題が含まれていません。")

    full_key_payload = json.dumps(
        {
            "t": "lfull_b2c1",
            "exam_id": exam_id,
            "voices": voices,
            "rate": norm_rate,
            "pause": pause_sec,
            "preread": preread_sec,
            "p1_count": len(part1),
            "p2_count": len(part2),
            "p3_count": len(part3),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = hashlib.sha256(full_key_payload.encode("utf-8")).hexdigest()
    cached = _read_cache(cache_dir, cache_key)
    if cached is not None:
        return cached

    if not is_neural_available():
        raise RuntimeError(
            "edge-tts が未導入のため一括MP3を作成できません。setup_neural_voice_windows.bat または setup_neural_voice_mac.command を実行してください。"
        )

    p1_intro = (
        "University Intermediate Level English Mock Test, Listening Section. Part 1. "
        "You will hear a dialogue followed by a question. Choose the best answer."
    )
    p2_intro = (
        "Part 2. You will hear a passage followed by two questions. "
        "Choose the best answer for each question."
    )
    p3_intro = (
        "Part 3. Real-Life Listening. Read the situation and the question printed in your booklet. "
        "You will have ten seconds before each announcement begins."
    )
    outro = "This is the end of the listening test."

    all_plans: list[tuple[int, dict[str, Any], list[tuple[Any, ...]]]] = []
    batch_specs: list[tuple[str, str, str, float, float]] = [
        ("en", _prepare_spoken_text(outro, "en"), voices["narrator"], norm_rate, 1.0),
    ]
    if part1:
        batch_specs.append(("en", _prepare_spoken_text(p1_intro, "en"), voices["narrator"], norm_rate, 1.0))
    if part2:
        batch_specs.append(("en", _prepare_spoken_text(p2_intro, "en"), voices["narrator"], norm_rate, 1.0))
    if part3:
        batch_specs.append(("en", _prepare_spoken_text(p3_intro, "en"), voices["narrator"], norm_rate, 1.0))

    for pnum, items_list, item_preread in (
        (1, part1, 0.0),
        (2, part2, 0.0),
        (3, part3, preread_sec),
    ):
        for item in items_list:
            if not isinstance(item, dict):
                continue
            plan = _build_listening_item_plan(
                item, pnum, voices, pause_sec, preread_sec=item_preread
            )
            all_plans.append((pnum, item, plan))
            for step in plan:
                if step[0] == "speech":
                    _, txt, voice_id = step
                    spoken = _prepare_spoken_text(txt, "en")
                    if spoken:
                        batch_specs.append(("en", spoken, _normalize_voice(voice_id, "en"), norm_rate, 1.0))

    audio_map = _run_batch_synthesis(batch_specs, cache_dir=cache_dir, max_concurrency=8)

    chunks: list[bytes] = []
    ref_mp3: bytes | None = None

    def _append_narrator(text: str, pause_after: float) -> None:
        nonlocal ref_mp3
        spoken = _prepare_spoken_text(text, "en")
        ck = _utterance_cache_key("en", spoken, voices["narrator"], norm_rate, 1.0)
        clean = strip_mp3_tags(audio_map[ck])
        if ref_mp3 is None:
            ref_mp3 = clean
        chunks.append(clean)
        if pause_after > 0:
            chunks.append(generate_silence_mp3(pause_after, reference_mp3=ref_mp3))

    intros = {1: p1_intro, 2: p2_intro, 3: p3_intro}
    announced_parts: set[int] = set()

    for pnum, _item, plan in all_plans:
        if pnum not in announced_parts:
            _append_narrator(intros[pnum], 1.5)
            announced_parts.add(pnum)
        item_mp3 = _assemble_plan_mp3(plan, norm_rate, audio_map)
        if ref_mp3 is None and item_mp3:
            ref_mp3 = item_mp3
        chunks.append(item_mp3)

    _append_narrator(outro, 0.5)
    merged = b"".join(chunks)
    _write_cache(cache_dir, cache_key, merged)
    return merged
