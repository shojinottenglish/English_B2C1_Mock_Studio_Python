"""
English B2-C1 Mock Studio — Auto-Grading, Writing Analyzer & 3-Skill Scaled Score Estimator
===========================================================================================
- Grades Reading (31 Qs: Part 1 [18], Part 2 [2 passages x 3 = 6], Part 3 [3A:3 + 3B:4 = 7])
  with per-part and Part 1 category breakdown.
- Grades Listening (29 Qs: Part 1 [12 dialogues, No.1-12], Part 2 [6 passages A-F x 2 = 12, No.13-24],
  Part 3 [5 Real-Life items, No.25-29]) with per-part breakdown.
- Analyzes Writing Part 4 (Summary, 60-70 words) & Part 5 (Opinion Essay, 120-150 words, 4 POINTS pick 2):
  * Exact exam word count & status
  * Discourse markers & essay/summary structure detection (including 4-paragraph structure check)
  * Source verbatim copy-ratio (5+ word chunk) detector for Summary
  * Key-point keyword coverage across all 3 paragraphs for Summary
  * Clear stance, 2 distinct reasons, 4-paragraph layout, conclusion & 4 POINTS (2+ required) check for Essay
  * Estimated 4-criterion writing rubric (Content / Structure / Vocabulary / Grammar, 0-4 each, max 16)
  * Optional user self-score integration
  * Specific, actionable Japanese feedback (`strengths`, `improvements`)
- Estimates CEFR B2-C1 3-Skill Scaled Score (Reading 750 / Listening 750 / Writing 750,
  Total 2250, Pass Threshold 1792) with a realistic non-linear IRT-style curve (~70% -> ~600/skill -> ~1800).
- Collects wrong answers for the Mistake Notebook.
- Pure Python 3.10+ standard library only.
"""
from __future__ import annotations

import re
from typing import Any

MAX_SKILL_SCALED = 750
MAX_TOTAL_SCALED = 2250
PASS_SCALED_THRESHOLD = 1792

CATEGORY_LABELS_JA: dict[str, str] = {
    "vocab_verb": "動詞",
    "vocab_noun": "名詞",
    "vocab_adj_adv": "形容詞・副詞",
    "idiom": "熟語・句動詞",
    "grammar": "文法・語法",
}

# Realistic CEFR B2-C1 3-skill scaled score curve (raw ratio 0..1 -> skill scaled score 0..750).
# ~70% raw across all 3 skills -> 600 x 3 = 1800 (pass benchmark = 1792); 100% -> 750 x 3 = 2250.
_SCALED_CURVE_POINTS: tuple[tuple[float, float], ...] = (
    (0.00, 0.0),
    (0.05, 195.0),
    (0.10, 285.0),
    (0.20, 395.0),
    (0.30, 468.0),
    (0.40, 518.0),
    (0.50, 552.0),
    (0.60, 578.0),
    (0.65, 589.0),
    (0.68, 596.0),
    (0.70, 600.0),
    (0.75, 618.0),
    (0.80, 640.0),
    (0.85, 665.0),
    (0.90, 692.0),
    (0.95, 721.0),
    (1.00, 750.0),
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "while",
        "of", "in", "on", "at", "to", "for", "from", "with", "by", "about", "as",
        "into", "like", "through", "after", "over", "between", "out", "against",
        "during", "without", "before", "under", "around", "among", "is", "am", "are",
        "was", "were", "be", "been", "being", "have", "has", "had", "do", "does",
        "did", "will", "would", "shall", "should", "can", "could", "may", "might",
        "must", "that", "this", "these", "those", "it", "its", "they", "them",
        "their", "he", "him", "his", "she", "her", "we", "us", "our", "you", "your",
        "i", "me", "my", "there", "here", "not", "no", "so", "very", "more", "most",
        "some", "any", "many", "much", "such", "also", "too", "than", "only", "just",
        "even", "other", "another", "each", "all", "both", "few", "people",
        "thing", "things", "way", "ways", "make", "makes", "made", "get", "gets",
        "use", "used", "using", "because", "however", "therefore", "although", "though",
    }
)

_DISCOURSE_MARKERS: list[tuple[str, str]] = [
    ("first", r"\b(?:first|firstly|first of all|to begin with|for one thing|initially)\b"),
    ("second", r"\b(?:second|secondly|in addition|furthermore|moreover|another reason|besides|additionally)\b"),
    ("however", r"\b(?:however|on the other hand|nevertheless|in contrast|nonetheless|conversely|yet)\b"),
    ("although", r"\b(?:although|even though|though|while|despite|whereas|in spite of)\b"),
    ("therefore", r"\b(?:therefore|as a result|consequently|thus|hence|that is why|for these reasons)\b"),
    ("also", r"\b(?:also|too|as well)\b"),
    ("for_example", r"\b(?:for example|for instance|such as|specifically)\b"),
    ("in_conclusion", r"\b(?:in conclusion|to sum up|to conclude|overall|in summary|ultimately)\b"),
    ("nowadays", r"\b(?:nowadays|today|recently|in recent years|these days|increasingly)\b"),
]

_STANCE_PATTERN = re.compile(
    r"\b(?:"
    r"i\s+(?:strongly\s+|firmly\s+)?(?:agree|disagree|think|believe|support|oppose|contend|argue)"
    r"|i\s+(?:do\s+not|don't)\s+(?:agree|think|believe|support)"
    r"|i\s+am\s+(?:in\s+favor\s+of|against|convinced)"
    r"|in\s+my\s+(?:opinion|view)"
    r"|from\s+my\s+(?:point\s+of\s+view|perspective)"
    r"|yes\s*,|no\s*,"
    r")\b",
    re.I,
)

_REASON1_PATTERN = re.compile(
    r"\b(?:first(?:ly)?|first\s+of\s+all|to\s+begin\s+with|one\s+(?:major\s+|key\s+)?reason|for\s+one\s+thing|primarily)\b",
    re.I,
)

_REASON2_PATTERN = re.compile(
    r"\b(?:second(?:ly)?|in\s+addition|furthermore|moreover|another\s+(?:major\s+|important\s+)?reason|besides|additionally|next\s*,|also\s*,)\b",
    re.I,
)

_CONCLUSION_PATTERN = re.compile(
    r"\b(?:in\s+conclusion|for\s+these\s+reasons|to\s+sum\s+up|to\s+conclude|therefore|overall|thus|hence|ultimately|in\s+summary|that\s+is\s+why)\b",
    re.I,
)

_CONTRAST_PATTERN = re.compile(
    r"\b(?:however|on\s+the\s+other\s+hand|although|even\s+though|though|while|whereas|but|yet|despite|in\s+spite\s+of|nevertheless|nonetheless|in\s+contrast|conversely|still)\b",
    re.I,
)

_COMMON_GRAMMAR_ISSUES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bi\s+am\s+(?:agree|disagree)\b", re.I), "「I am agree/disagree」は「I agree / I disagree」に修正しましょう。"),
    (re.compile(r"\b(?:can|could|will|would|should|must|may|might)\s+to\s+[a-z]+\b", re.I), "助動詞（can/should/willなど）の後ろに to は不要です（例: can mitigate）。"),
    (re.compile(r"\b(?:didn't|did\s+not|doesn't|does\s+not|don't|do\s+not)\s+(?:went|did|had|made|took|gave|came|saw|ate|became|began|bought|brought|felt|found|kept|knew|left|paid|put|ran|said|sent|spent|thought|told|understood|wrote)\b", re.I), "助動詞 do/does/did の後ろは動詞の原形を使います。"),
    (re.compile(r"\bthere\s+(?:have|has)\b", re.I), "「〜がある」は there have ではなく there is / there are を使います。"),
    (re.compile(r"\b([a-z]{2,})\s+\1\b", re.I), "同じ単語が連続して重複している箇所があります（例: the the）。"),
    (re.compile(r"\b(?:because|although|though)\b[^.!?]{3,60}\b(?:so|but)\b", re.I), "英語では because と so、although と but を1文の中で同時に使わないよう注意しましょう。"),
    (re.compile(r"\ba\s+(?:[aeiou][a-z]{2,})\b", re.I), "母音で始まる語の前では冠詞 a ではなく an を使う箇所がないか確認しましょう（university/useful等を除く）。"),
]

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*")


# ---------------------------------------------------------------------------
# Word Counting & Normalization Helpers
# ---------------------------------------------------------------------------

def count_english_words(text: str) -> int:
    """Count English words using standard exam counting rules."""
    if not text:
        return 0
    return len(_WORD_RE.findall(str(text)))


def _tokenize_lower(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in _WORD_RE.findall(str(text or ""))]


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", str(text or "").strip())
    if not cleaned:
        return []
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if s.strip()]
    return parts


def _split_paragraphs(text: str) -> list[str]:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return []
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", raw) if b.strip()]
    if len(blocks) <= 1 and "\n" in raw:
        lines = [ln.strip() for ln in raw.split("\n") if ln.strip()]
        if len(lines) >= 2:
            return lines
    return blocks


def _normalize_choice_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if 1 <= val <= 4 else None
    s = str(val).strip()
    if s.isdigit():
        n = int(s)
        return n if 1 <= n <= 4 else None
    return None


def _lookup_answer_map(ans_map: dict[Any, Any] | None, qnum: int, prefix: str = "") -> int | None:
    if not isinstance(ans_map, dict):
        return None
    candidates: list[Any] = [qnum, str(qnum)]
    if prefix:
        candidates.extend([f"{prefix}{qnum}", f"{prefix.lower()}{qnum}", f"{prefix}_{qnum}"])
    for k in candidates:
        if k in ans_map:
            return _normalize_choice_int(ans_map[k])
    return None


def _normalize_self_rubric(raw: dict[str, Any] | None) -> dict[str, int] | None:
    if not isinstance(raw, dict):
        return None
    keys = ("content", "structure", "vocabulary", "grammar")
    out: dict[str, int] = {}
    found_any = False
    for k in keys:
        if k in raw and raw[k] is not None and raw[k] != "":
            try:
                val = int(raw[k])
            except (TypeError, ValueError):
                return None
            out[k] = max(0, min(4, val))
            found_any = True
        else:
            return None
    if not found_any:
        return None
    out["total"] = sum(out[k] for k in keys)
    out["max"] = 16
    return out


# ---------------------------------------------------------------------------
# 3-Skill Scaled Score Curve (Reading 750 / Listening 750 / Writing 750 -> 2250, Pass 1792)
# ---------------------------------------------------------------------------

def raw_ratio_to_skill_scaled(ratio: float) -> int:
    """Map a skill raw score ratio (0.0..1.0) to an estimated CEFR B2-C1 skill scaled score (0..750)."""
    r = max(0.0, min(1.0, float(ratio)))
    if r <= 0.0:
        return 0
    if r >= 1.0:
        return MAX_SKILL_SCALED

    for i in range(len(_SCALED_CURVE_POINTS) - 1):
        x0, y0 = _SCALED_CURVE_POINTS[i]
        x1, y1 = _SCALED_CURVE_POINTS[i + 1]
        if x0 <= r <= x1:
            t = (r - x0) / (x1 - x0) if x1 > x0 else 0.0
            return int(round(y0 + t * (y1 - y0)))
    return MAX_SKILL_SCALED


def estimate_scaled_score(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """
    Compute estimated CEFR B2-C1 3-skill scaled scores (max 750 x 3 = 2250, pass 1792) and pass band.

    Supports both calling conventions:
    - `estimate_scaled_score(reading_ratio, writing_ratio, listening_ratio)`
    - `estimate_scaled_score(reading_correct=..., reading_total=..., listening_correct=..., listening_total=..., writing_score=..., writing_max=32)`
    """
    if (
        len(args) == 3
        and not kwargs
        and all(isinstance(a, (int, float)) and 0.0 <= float(a) <= 1.0 for a in args)
    ):
        r_ratio = float(args[0])
        w_ratio = float(args[1])
        l_ratio = float(args[2])
    else:
        if len(args) >= 5:
            reading_correct = int(args[0])
            reading_total = int(args[1])
            listening_correct = int(args[2])
            listening_total = int(args[3])
            writing_score = int(args[4])
            writing_max = int(args[5]) if len(args) >= 6 else int(kwargs.get("writing_max", 32))
        else:
            reading_correct = int(kwargs.get("reading_correct", 0))
            reading_total = int(kwargs.get("reading_total", 31))
            listening_correct = int(kwargs.get("listening_correct", 0))
            listening_total = int(kwargs.get("listening_total", 29))
            writing_score = int(kwargs.get("writing_score", 0))
            writing_max = int(kwargs.get("writing_max", 32))

        r_ratio = (reading_correct / reading_total) if reading_total > 0 else 0.0
        l_ratio = (listening_correct / listening_total) if listening_total > 0 else 0.0
        w_ratio = (writing_score / writing_max) if writing_max > 0 else 0.0

    r_scaled = raw_ratio_to_skill_scaled(r_ratio)
    l_scaled = raw_ratio_to_skill_scaled(l_ratio)
    w_scaled = raw_ratio_to_skill_scaled(w_ratio)
    total_scaled = r_scaled + l_scaled + w_scaled
    passed = total_scaled >= PASS_SCALED_THRESHOLD
    gap = total_scaled - PASS_SCALED_THRESHOLD

    if total_scaled >= 1830:
        pass_band = "合格圏"
        band_comment = (
            "一次模擬試験の合格基準目安（1792点）を安定して上回る大学中級レベル（CEFR B2–C1）の実力です！"
            "弱点パートを仕上げて本番で高得点を狙いましょう。"
        )
    elif total_scaled >= 1760:
        pass_band = "ボーダー付近"
        band_comment = (
            "合格ライン（1792点）のすぐ近くです。要約（60〜70語）とエッセイ（120〜150語・4観点中2点使用）の精度向上と"
            "大問1の語彙強化で確実に突破できます。"
        )
    elif total_scaled >= 1660:
        pass_band = "あと一歩"
        band_comment = (
            "基礎力は十分に育っています。間違い直しノートでB2–C1頻出語彙・長文の根拠箇所・リスニングPart 2/3の聞き取りを積み上げましょう。"
        )
    else:
        pass_band = "基礎強化推奨"
        band_comment = (
            "まずは大問1の大学中級語彙・句動詞と、ライティングの定型構成（要約3要素60〜70語・エッセイ4段落120〜150語）から固めましょう。"
        )

    return {
        "reading": r_scaled,
        "listening": l_scaled,
        "writing": w_scaled,
        "total": total_scaled,
        "max_skill": MAX_SKILL_SCALED,
        "max_total": MAX_TOTAL_SCALED,
        "pass_threshold": PASS_SCALED_THRESHOLD,
        "passed": passed,
        "gap_to_pass": gap,
        "pass_band": pass_band,
        "band_comment": band_comment,
        "label_ja": "換算スコア",
        "raw_ratios": {
            "reading": round(r_ratio, 4),
            "listening": round(l_ratio, 4),
            "writing": round(w_ratio, 4),
        },
    }


# ---------------------------------------------------------------------------
# Writing Analysis Helpers
# ---------------------------------------------------------------------------

def _detect_discourse_markers(text: str) -> list[str]:
    found: list[str] = []
    for label, pattern in _DISCOURSE_MARKERS:
        if re.search(pattern, text, re.I):
            found.append(label)
    return found


def _detect_verbatim_copy_chunks(
    source_paragraphs: list[str],
    student_text: str,
    min_chunk_words: int = 5,
) -> tuple[float, list[str]]:
    """
    Detect verbatim n-gram chunks (default 5+ consecutive words) copied directly from source.
    Returns (copy_ratio, list_of_copied_phrases).
    """
    student_tokens = _tokenize_lower(student_text)
    if len(student_tokens) < min_chunk_words:
        return 0.0, []

    source_ngrams: set[tuple[str, ...]] = set()
    for para in source_paragraphs:
        ptokens = _tokenize_lower(para)
        for i in range(max(0, len(ptokens) - min_chunk_words + 1)):
            source_ngrams.add(tuple(ptokens[i : i + min_chunk_words]))

    if not source_ngrams:
        return 0.0, []

    copied_mask = [False] * len(student_tokens)
    for i in range(len(student_tokens) - min_chunk_words + 1):
        gram = tuple(student_tokens[i : i + min_chunk_words])
        if gram in source_ngrams:
            for j in range(i, i + min_chunk_words):
                copied_mask[j] = True

    copied_chunks: list[str] = []
    i = 0
    n = len(student_tokens)
    while i < n:
        if copied_mask[i]:
            start = i
            while i < n and copied_mask[i]:
                i += 1
            if i - start >= min_chunk_words:
                phrase = " ".join(student_tokens[start:i])
                if phrase not in copied_chunks:
                    copied_chunks.append(phrase)
        else:
            i += 1

    copy_ratio = sum(1 for flag in copied_mask if flag) / len(student_tokens)
    return copy_ratio, copied_chunks


def _keyword_matches(keyword: str, student_text_lower: str, student_tokens: list[str]) -> bool:
    kw = str(keyword or "").strip().lower()
    if not kw:
        return False
    if " " in kw:
        if kw in student_text_lower:
            return True
        # Also allow matching individual significant words inside a multi-word point phrase
        sub_words = [w for w in _tokenize_lower(kw) if len(w) >= 4 and w not in _STOPWORDS]
        return any(_keyword_matches(sw, student_text_lower, student_tokens) for sw in sub_words)
    if kw in student_tokens:
        return True
    # Soft stem match for inflections & derivations (e.g. economic/economy, environmental/environment)
    if len(kw) >= 5:
        stem = kw
        for suffix in ("ical", "ally", "tion", "sion", "ment", "ness", "able", "ible", "ing", "ed", "es", "al", "ic", "ly", "s", "e", "y"):
            if stem.endswith(suffix) and len(stem) - len(suffix) >= 4:
                stem = stem[: -len(suffix)]
                break
        stem = stem[: max(4, min(len(stem), 6))] if len(stem) >= 7 else stem
        return any(tok.startswith(stem) for tok in student_tokens)
    return False


def _evaluate_grammar_mechanics(text: str, sentences: list[str], tokens: list[str]) -> tuple[int, list[str]]:
    """Heuristic grammar & mechanics score (0..4) + specific Japanese hints."""
    if not tokens:
        return 0, []

    hints: list[str] = []
    penalties = 0.0

    uncap = sum(1 for s in sentences if s and s[0].isalpha() and not s[0].isupper())
    if uncap > 0:
        penalties += 0.5
        hints.append("文頭のアルファベットは大文字で書き始めましょう。")

    stripped = text.strip()
    if stripped and stripped[-1] not in ".!?":
        penalties += 0.4
        hints.append("文末にピリオド（.）をつけ忘れていないか確認しましょう。")

    for pat, msg in _COMMON_GRAMMAR_ISSUES:
        m = pat.search(text)
        if m:
            if "母音で始まる語" in msg:
                matched_text = m.group(0).lower()
                if re.search(r"\ba\s+(?:uni|use|usu|eur|one)", matched_text):
                    continue
            penalties += 0.65
            hints.append(msg)

    if sentences:
        avg_len = len(tokens) / len(sentences)
        if avg_len > 36:
            penalties += 0.6
            hints.append("1文がやや長すぎます。適切に文を区切ると論理と文法の正確さが高まります。")
        elif avg_len < 6 and len(tokens) >= 30:
            penalties += 0.5
            hints.append("短い単文が続いています。関係詞・分詞構文・although/while などの複文を取り入れると大学中級レベル（CEFR B2–C1）らしい表現になります。")

    base = 4.0 if len(tokens) >= 45 else (3.0 if len(tokens) >= 25 else 2.0)
    score = max(1, min(4, int(round(base - penalties))))
    return score, hints[:3]


def _word_count_status(wc: int, min_w: int, max_w: int) -> str:
    if wc == 0:
        return "未入力"
    if min_w <= wc <= max_w:
        return "ちょうど良い"
    if wc < min_w:
        return "やや短い"
    return "やや長い"


# ---------------------------------------------------------------------------
# Public Writing Analyzers (B2-C1: Summary 60-70w & Essay 120-150w)
# ---------------------------------------------------------------------------

def analyze_writing_summary(
    summary_spec: dict[str, Any],
    text: str,
    self_scores: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Analyze a Writing Part 4 (Summary, 60-70 words) response:
    - 3-paragraph key point coverage
    - 5+ word verbatim copy detector
    - 4-criterion rubric (content, structure, vocabulary, grammar, 0-4 each = max 16)
    """
    spec = summary_spec or {}
    raw_text = str(text or "").strip()
    wlimit = spec.get("word_limit") or {"min": 60, "max": 70}
    min_w = int(wlimit.get("min", 60))
    max_w = int(wlimit.get("max", 70))

    wc = count_english_words(raw_text)
    status = _word_count_status(wc, min_w, max_w)
    tokens = _tokenize_lower(raw_text)
    sentences = _split_sentences(raw_text)
    markers = _detect_discourse_markers(raw_text)
    source_paragraphs = [str(p) for p in (spec.get("source_paragraphs") or [])]

    copy_ratio, copied_chunks = _detect_verbatim_copy_chunks(
        source_paragraphs, raw_text, min_chunk_words=5
    )

    # Check key_points coverage across all 3 paragraphs (supports `keywords` and legacy `keywords_en`)
    key_points = spec.get("key_points") or []
    student_lower = raw_text.lower()
    coverage_items: list[dict[str, Any]] = []
    covered_count = 0

    for idx, kp in enumerate(key_points):
        if not isinstance(kp, dict):
            continue
        point_ja = str(kp.get("point_ja") or f"第{idx + 1}段落の要点")
        raw_kws = kp.get("keywords") or kp.get("keywords_en") or []
        kws = [str(k).strip() for k in raw_kws if str(k).strip()]
        matched = [kw for kw in kws if _keyword_matches(kw, student_lower, tokens)]

        # Secondary check: content-word overlap with corresponding source paragraph (in case of paraphrasing)
        para_overlap = 0
        if idx < len(source_paragraphs):
            p_content = {
                w for w in _tokenize_lower(source_paragraphs[idx])
                if len(w) >= 4 and w not in _STOPWORDS
            }
            s_content = {w for w in tokens if len(w) >= 4 and w not in _STOPWORDS}
            para_overlap = len(p_content & s_content)

        is_covered = bool(matched) or para_overlap >= 2
        if is_covered:
            covered_count += 1
        coverage_items.append(
            {
                "index": idx + 1,
                "paragraph": int(kp.get("paragraph", idx + 1)),
                "point_ja": point_ja,
                "keywords": kws,
                "keywords_en": kws,
                "matched_keywords": matched,
                "covered": is_covered,
            }
        )

    total_points = len(coverage_items)
    has_contrast = bool(_CONTRAST_PATTERN.search(raw_text))

    strengths: list[str] = []
    improvements: list[str] = []

    if wc == 0:
        est_rubric = {"content": 0, "structure": 0, "vocabulary": 0, "grammar": 0, "total": 0, "max": 16}
        improvements.append(
            f"要約文が未入力です。3つの段落の要点（背景・メリット／主張・課題／懸念）を自分の言葉で言い換え、{min_w}〜{max_w}語でまとめてみましょう。"
        )
    else:
        # Word count feedback
        if status == "ちょうど良い":
            strengths.append(f"語数が {wc} 語で、目安（{min_w}〜{max_w}語）にぴったり収まっています。")
        elif status == "やや短い":
            diff = min_w - wc
            improvements.append(f"語数が {wc} 語で目安（{min_w}〜{max_w}語）より {diff} 語ほど短めです。抜けた段落の要点を補足しましょう。")
        else:
            diff = wc - max_w
            improvements.append(f"語数が {wc} 語で目安（{min_w}〜{max_w}語）より {diff} 語ほど長めです。具体例を省き、抽象度の高い語で簡潔に言い換えましょう。")

        # Coverage feedback
        if total_points > 0:
            if covered_count == total_points:
                strengths.append(f"全{total_points}段落の要点（導入・利点・課題）を漏れなくカバーできています。")
            else:
                missing_labels = [
                    f"第{item['index']}段落（{item['point_ja']}）"
                    for item in coverage_items
                    if not item["covered"]
                ]
                improvements.append(
                    "次の段落の要点が十分に反映されていない可能性があります: " + " / ".join(missing_labels)
                )

        # Paraphrasing / Copy ratio feedback
        if copied_chunks:
            sample = " / ".join(f'"{c}"' for c in copied_chunks[:2])
            improvements.append(
                f"本文と5語以上そのまま一致する箇所があります（{sample}）。要約問題では同義語への言い換えや構文変換（パラフレーズ）が必須です。"
            )
        elif wc >= 40:
            strengths.append("本文からの5語以上の丸写しを避け、自分の言葉で的確にパラフレーズできています。")

        # Structure & contrast markers feedback
        if has_contrast:
            strengths.append("However / On the other hand / Although などの対比表現を使い、利点と課題の転換が明確です。")
        else:
            improvements.append("第2段落（利点・賛成論）と第3段落（課題・反論）のつなぎに However, や Nonetheless, などの逆接表現を入れましょう。")

        if 3 <= len(sentences) <= 5:
            strengths.append(f"{len(sentences)}文のバランスの良い構成で論理展開が読み取りやすい要約です。")
        elif len(sentences) <= 2:
            improvements.append("文数が少なめです。3〜4文に分けて「背景→利点→しかし課題」の論理構成を明確にしましょう。")

        # Estimate 4-criterion writing rubric (0..4 each)
        # 1) Content
        cov_ratio = (covered_count / total_points) if total_points > 0 else 0.5
        if wc < 25:
            c_score = 1
        else:
            c_score = 1 + int(round(cov_ratio * 3))
            if wc < min_w - 15 or wc > max_w + 20:
                c_score = max(1, c_score - 1)
            if copy_ratio >= 0.45:
                c_score = max(1, c_score - 1)
        c_score = max(1, min(4, c_score))

        # 2) Structure
        s_score = 2
        if 3 <= len(sentences) <= 5:
            s_score += 1
        if has_contrast or len(markers) >= 2:
            s_score += 1
        if wc < min_w - 15 or wc > max_w + 18:
            s_score = max(1, s_score - 1)
        s_score = max(1, min(4, s_score))

        # 3) Vocabulary
        content_words = [w for w in tokens if w not in _STOPWORDS and len(w) >= 4]
        unique_content = len(set(content_words))
        v_score = 2
        if unique_content >= 18:
            v_score += 1
        if unique_content >= 26 and copy_ratio < 0.15:
            v_score += 1
        if copy_ratio >= 0.35:
            v_score = max(1, v_score - 1)
        if wc < 35:
            v_score = min(v_score, 2)
        v_score = max(1, min(4, v_score))

        # 4) Grammar
        g_score, g_hints = _evaluate_grammar_mechanics(raw_text, sentences, tokens)
        improvements.extend(g_hints)

        est_rubric = {
            "content": c_score,
            "structure": s_score,
            "vocabulary": v_score,
            "grammar": g_score,
            "total": c_score + s_score + v_score + g_score,
            "max": 16,
        }

    norm_self = _normalize_self_rubric(self_scores)
    effective = norm_self if norm_self is not None else est_rubric

    return {
        "task": "summary",
        "text": raw_text,
        "word_count": wc,
        "word_limit": {"min": min_w, "max": max_w},
        "word_status": status,
        "sentence_count": len(sentences),
        "discourse_markers_found": markers,
        "has_contrast_marker": has_contrast,
        "copy_ratio": round(copy_ratio, 3),
        "copy_ratio_pct": round(copy_ratio * 100, 1),
        "copied_chunks": copied_chunks[:5],
        "key_point_coverage": coverage_items,
        "covered_points": covered_count,
        "total_points": total_points,
        "estimated_rubric": est_rubric,
        "self_rubric": norm_self,
        "effective_rubric": effective,
        "strengths": strengths,
        "improvements": improvements,
    }


def analyze_writing_essay(
    essay_spec: dict[str, Any],
    text: str,
    self_scores: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Analyze a Writing Part 5 (Opinion Essay, 120-150 words, 4 POINTS pick 2) response:
    - Target 120-150 words
    - Checks 4 POINTS (expects at least 2 used)
    - Checks 4-paragraph structure (Intro + Body 1 + Body 2 + Conclusion)
    - Discourse markers & 4-criterion rubric (0-4 each = max 16)
    """
    spec = essay_spec or {}
    raw_text = str(text or "").strip()
    wlimit = spec.get("word_limit") or {"min": 120, "max": 150}
    min_w = int(wlimit.get("min", 120))
    max_w = int(wlimit.get("max", 150))

    wc = count_english_words(raw_text)
    status = _word_count_status(wc, min_w, max_w)
    tokens = _tokenize_lower(raw_text)
    sentences = _split_sentences(raw_text)
    paragraphs = _split_paragraphs(raw_text)
    paragraph_count = len(paragraphs)
    markers = _detect_discourse_markers(raw_text)

    has_stance = bool(_STANCE_PATTERN.search(raw_text))
    has_reason1 = bool(_REASON1_PATTERN.search(raw_text))
    has_reason2 = bool(_REASON2_PATTERN.search(raw_text))
    has_conclusion = bool(_CONCLUSION_PATTERN.search(raw_text)) or (
        len(sentences) >= 5 and bool(_STANCE_PATTERN.search(sentences[-1]))
    )
    has_4_paragraphs = paragraph_count >= 4

    points = [str(p).strip() for p in (spec.get("points") or []) if str(p).strip()]
    student_lower = raw_text.lower()
    points_detail: list[dict[str, Any]] = []
    points_used: list[str] = []
    for p in points:
        matched = _keyword_matches(p.lower(), student_lower, tokens)
        points_detail.append({"point": p, "matched": matched})
        if matched:
            points_used.append(p)
    points_required = 2 if len(points) >= 2 else len(points)

    strengths: list[str] = []
    improvements: list[str] = []

    if wc == 0:
        est_rubric = {"content": 0, "structure": 0, "vocabulary": 0, "grammar": 0, "total": 0, "max": 16}
        improvements.append(
            f"エッセイが未入力です。4つのPOINTSから2つを選び、「序論→本論1（理由1）→本論2（理由2）→結論」の4段落・{min_w}〜{max_w}語で書いてみましょう。"
        )
    else:
        # Word count feedback
        if status == "ちょうど良い":
            strengths.append(f"語数が {wc} 語で、目安（{min_w}〜{max_w}語）にきれいに収まっています。")
        elif status == "やや短い":
            diff = min_w - wc
            improvements.append(f"語数が {wc} 語で目安（{min_w}〜{max_w}語）より {diff} 語不足しています。各本論段落に具体的な根拠・影響・具体例（For instance, ...）を補強しましょう。")
        else:
            diff = wc - max_w
            improvements.append(f"語数が {wc} 語で目安（{min_w}〜{max_w}語）より {diff} 語長めです。重複表現を削り、120〜150語に引き締めましょう。")

        # 4 POINTS check (expects 2+ used)
        if points:
            if len(points_used) >= points_required:
                strengths.append(
                    f"指定された4つのPOINTSのうち {len(points_used)} つ（{', '.join(points_used)}）を論拠に取り入れられています。"
                )
            elif len(points_used) == 1:
                improvements.append(
                    f"POINTSの反映が1つ（{points_used[0]}）のみ検出されました。条件どおり4つのPOINTSから「2つ」を明確に議論に組み込みましょう。"
                )
            else:
                improvements.append(
                    f"4つのPOINTS（{', '.join(points)}）のうち2つを選び、それぞれの観点に触れながら2つの本論段落を展開しましょう。"
                )

        # 4-paragraph structure check
        if has_4_paragraphs:
            strengths.append(f"序論・本論1・本論2・結論の {paragraph_count} 段落構成で、読みやすく整理されています。")
        else:
            improvements.append(
                f"現在の段落数は {paragraph_count} 段落です。改行を入れて「序論・本論1・本論2・結論」の4段落構成にすると構成評価が安定します。"
            )

        # Stance
        if has_stance:
            strengths.append("冒頭で自分の立場（賛成／反対・主張）を明確に示せています。")
        else:
            improvements.append("「I firmly agree that ...」や「I believe ...」のように、序論で自分の立場を明確に宣言しましょう。")

        # Two reasons
        if has_reason1 and has_reason2:
            strengths.append("First / Second・Furthermore などの談話標識で2つの論拠が明確に区別されています。")
        elif has_reason1 or has_reason2:
            improvements.append("2つの理由を明確に分けるため、本論1に First, / To begin with,、本論2に Second, / Furthermore, / In addition, を使い分けましょう。")
        else:
            improvements.append("本論1と本論2の冒頭に First, / Second, や Moreover, などの談話標識（Discourse Markers）を入れると論理構造が一目で伝わります。")

        # Conclusion
        if has_conclusion:
            strengths.append("結論段落（In conclusion / Therefore / For these reasons など）で主張をしっかり締めくくれています。")
        else:
            improvements.append("最終段落に「In conclusion, ... / For these reasons, I believe ...」などの結論を加えましょう。")

        # Estimate 4-criterion writing rubric (0..4 each)
        # 1) Content
        c_score = 1.0
        if has_stance:
            c_score += 0.7
        if len(points_used) >= 2:
            c_score += 1.0
        elif len(points_used) == 1:
            c_score += 0.5
        if has_reason1 and has_reason2:
            c_score += 0.6
        elif has_reason1 or has_reason2 or len(sentences) >= 6:
            c_score += 0.3
        if wc >= min_w - 15:
            c_score += 0.7
        c_final = max(1, min(4, int(round(c_score))))
        if wc < 60:
            c_final = min(c_final, 2)

        # 2) Structure
        s_score = 1
        if has_stance:
            s_score += 1
        if (has_reason1 and has_reason2) or has_4_paragraphs:
            s_score += 1
        if has_conclusion and (has_4_paragraphs or (has_reason1 and has_reason2)):
            s_score += 1
        if len(sentences) < 5:
            s_score = min(s_score, 2)
        s_final = max(1, min(4, s_score))

        # 3) Vocabulary
        content_words = [w for w in tokens if w not in _STOPWORDS and len(w) >= 4]
        unique_content = len(set(content_words))
        v_score = 2
        if unique_content >= 30:
            v_score += 1
        if unique_content >= 44 and len(markers) >= 3:
            v_score += 1
        if wc < 70:
            v_score = min(v_score, 2)
        v_final = max(1, min(4, v_score))

        # 4) Grammar
        g_final, g_hints = _evaluate_grammar_mechanics(raw_text, sentences, tokens)
        improvements.extend(g_hints)

        est_rubric = {
            "content": c_final,
            "structure": s_final,
            "vocabulary": v_final,
            "grammar": g_final,
            "total": c_final + s_final + v_final + g_final,
            "max": 16,
        }

    norm_self = _normalize_self_rubric(self_scores)
    effective = norm_self if norm_self is not None else est_rubric

    return {
        "task": "essay",
        "text": raw_text,
        "word_count": wc,
        "word_limit": {"min": min_w, "max": max_w},
        "word_status": status,
        "sentence_count": len(sentences),
        "paragraph_count": paragraph_count,
        "has_4_paragraphs": has_4_paragraphs,
        "discourse_markers_found": markers,
        "has_stance": has_stance,
        "has_reason1": has_reason1,
        "has_reason2": has_reason2,
        "has_conclusion": has_conclusion,
        "points_referenced": points_used,
        "points_used": points_used,
        "matched_points": points_used,
        "points_detail": points_detail,
        "points_used_count": len(points_used),
        "points_required": points_required,
        "points_total": len(points),
        "estimated_rubric": est_rubric,
        "self_rubric": norm_self,
        "effective_rubric": effective,
        "strengths": strengths,
        "improvements": improvements,
    }


# ---------------------------------------------------------------------------
# Full Exam Grading (Reading 31 + Listening 29 + Writing 2)
# ---------------------------------------------------------------------------

def grade_exam(exam: dict[str, Any], submission: dict[str, Any]) -> dict[str, Any]:
    """
    Grade a complete CEFR B2-C1 mock exam submission.

    Expected `submission` shape (all fields optional/graceful):
    {
      "reading_answers": {"1": 1, ...},     # also accepts "reading"
      "listening_answers": {"1": 2, ...},   # also accepts "listening"
      "writing_summary": "...",             # also accepts writing.summary / summary_text
      "writing_essay": "...",               # also accepts writing.essay / essay_text
      "writing_self_scores": {              # optional user self-assessment (0..4 each)
          "summary": {"content": 3, "structure": 3, "vocabulary": 3, "grammar": 3},
          "essay":   {"content": 3, "structure": 3, "vocabulary": 3, "grammar": 3}
      }
    }
    """
    sub = submission or {}
    exam_id = str(exam.get("exam_id", ""))
    exam_title = str(exam.get("title", exam_id))

    r_ans_map = sub.get("reading_answers")
    if not isinstance(r_ans_map, dict):
        r_ans_map = sub.get("reading") if isinstance(sub.get("reading"), dict) else {}

    l_ans_map = sub.get("listening_answers")
    if not isinstance(l_ans_map, dict):
        l_ans_map = sub.get("listening") if isinstance(sub.get("listening"), dict) else {}

    writing_sub = sub.get("writing") if isinstance(sub.get("writing"), dict) else {}
    summary_text = str(
        sub.get("writing_summary")
        if sub.get("writing_summary") is not None
        else (sub.get("summary_text") if sub.get("summary_text") is not None else writing_sub.get("summary", ""))
    )
    essay_text = str(
        sub.get("writing_essay")
        if sub.get("writing_essay") is not None
        else (sub.get("essay_text") if sub.get("essay_text") is not None else writing_sub.get("essay", ""))
    )

    self_scores_root = sub.get("writing_self_scores") or sub.get("self_scores") or {}
    summary_self = self_scores_root.get("summary") if isinstance(self_scores_root, dict) else None
    essay_self = self_scores_root.get("essay") if isinstance(self_scores_root, dict) else None

    mistakes: list[dict[str, Any]] = []

    # ---- Reading Grading (31 Qs: Part 1 [18], Part 2 [6], Part 3 [7]) ----
    reading = exam.get("reading") or {}
    r_items: list[dict[str, Any]] = []
    part1_stats = {"correct": 0, "total": 0}
    part2_stats = {"correct": 0, "total": 0}
    part3_stats = {"correct": 0, "total": 0}
    category_stats: dict[str, dict[str, Any]] = {
        cat: {"category": cat, "label_ja": label, "correct": 0, "total": 0}
        for cat, label in CATEGORY_LABELS_JA.items()
    }

    # Part 1 (1-18)
    for q in reading.get("part1") or []:
        if not isinstance(q, dict):
            continue
        qnum = int(q.get("number", 0))
        correct_ans = int(q.get("answer", 0))
        user_ans = _lookup_answer_map(r_ans_map, qnum, prefix="R")
        is_correct = user_ans == correct_ans
        cat = str(q.get("category") or "vocab_noun")

        part1_stats["total"] += 1
        if is_correct:
            part1_stats["correct"] += 1

        if cat not in category_stats:
            category_stats[cat] = {
                "category": cat,
                "label_ja": CATEGORY_LABELS_JA.get(cat, cat),
                "correct": 0,
                "total": 0,
            }
        category_stats[cat]["total"] += 1
        if is_correct:
            category_stats[cat]["correct"] += 1

        r_items.append(
            {
                "part": "part1",
                "number": qnum,
                "category": cat,
                "user_answer": user_ans,
                "correct_answer": correct_ans,
                "is_correct": is_correct,
            }
        )
        if not is_correct:
            mistakes.append(
                {
                    "mistake_id": f"{exam_id}_R_{qnum}",
                    "exam_id": exam_id,
                    "exam_title": exam_title,
                    "section": "reading",
                    "part": "part1",
                    "part_label": "大問1（短文語句空所補充）",
                    "number": qnum,
                    "category": cat,
                    "prompt": q.get("prompt", ""),
                    "choices": q.get("choices") or [],
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "unanswered": user_ans is None,
                    "translation": q.get("translation", ""),
                    "explanation": q.get("explanation", ""),
                    "key_vocab": q.get("key_vocab") or [],
                }
            )

    # Part 2 (19-24: 2A + 2B)
    for passage in reading.get("part2") or []:
        if not isinstance(passage, dict):
            continue
        plabel = str(passage.get("label", "2"))
        ptitle = str(passage.get("title", ""))
        for q in passage.get("questions") or []:
            if not isinstance(q, dict):
                continue
            qnum = int(q.get("number", 0))
            correct_ans = int(q.get("answer", 0))
            user_ans = _lookup_answer_map(r_ans_map, qnum, prefix="R")
            is_correct = user_ans == correct_ans

            part2_stats["total"] += 1
            if is_correct:
                part2_stats["correct"] += 1

            r_items.append(
                {
                    "part": "part2",
                    "subpart": plabel,
                    "number": qnum,
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "is_correct": is_correct,
                }
            )
            if not is_correct:
                mistakes.append(
                    {
                        "mistake_id": f"{exam_id}_R_{qnum}",
                        "exam_id": exam_id,
                        "exam_title": exam_title,
                        "section": "reading",
                        "part": "part2",
                        "part_label": f"大問{plabel}（長文語句空所補充）",
                        "number": qnum,
                        "category": "reading_part2",
                        "prompt": f"[{ptitle}] 空所 ({qnum}) に入る最も適切な語句",
                        "choices": q.get("choices") or [],
                        "user_answer": user_ans,
                        "correct_answer": correct_ans,
                        "unanswered": user_ans is None,
                        "translation": "",
                        "explanation": q.get("explanation", ""),
                        "key_vocab": q.get("key_vocab") or [],
                    }
                )

    # Part 3 (25-31: 3A[3] + 3B[4])
    for passage in reading.get("part3") or []:
        if not isinstance(passage, dict):
            continue
        plabel = str(passage.get("label", "3"))
        ptitle = str(passage.get("title", ""))
        for q in passage.get("questions") or []:
            if not isinstance(q, dict):
                continue
            qnum = int(q.get("number", 0))
            correct_ans = int(q.get("answer", 0))
            user_ans = _lookup_answer_map(r_ans_map, qnum, prefix="R")
            is_correct = user_ans == correct_ans

            part3_stats["total"] += 1
            if is_correct:
                part3_stats["correct"] += 1

            r_items.append(
                {
                    "part": "part3",
                    "subpart": plabel,
                    "number": qnum,
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "is_correct": is_correct,
                }
            )
            if not is_correct:
                mistakes.append(
                    {
                        "mistake_id": f"{exam_id}_R_{qnum}",
                        "exam_id": exam_id,
                        "exam_title": exam_title,
                        "section": "reading",
                        "part": "part3",
                        "part_label": f"大問{plabel}（長文内容一致選択）",
                        "number": qnum,
                        "category": "reading_part3",
                        "prompt": f"[{ptitle}] {q.get('question', '')}",
                        "choices": q.get("choices") or [],
                        "user_answer": user_ans,
                        "correct_answer": correct_ans,
                        "unanswered": user_ans is None,
                        "translation": q.get("question_ja", ""),
                        "explanation": q.get("explanation", ""),
                        "evidence": q.get("evidence", ""),
                        "key_vocab": q.get("key_vocab") or [],
                    }
                )

    reading_correct = part1_stats["correct"] + part2_stats["correct"] + part3_stats["correct"]
    reading_total = part1_stats["total"] + part2_stats["total"] + part3_stats["total"]

    for stat in (part1_stats, part2_stats, part3_stats):
        stat["accuracy_pct"] = round(
            (stat["correct"] / stat["total"] * 100.0) if stat["total"] > 0 else 0.0, 1
        )
    active_categories = [c for c in category_stats.values() if c["total"] > 0]
    for cstat in active_categories:
        cstat["accuracy_pct"] = round(
            (cstat["correct"] / cstat["total"] * 100.0) if cstat["total"] > 0 else 0.0, 1
        )

    # ---- Listening Grading (29 Qs: Part 1 [12], Part 2 [6 passages x 2 = 12], Part 3 [5 Real-Life]) ----
    listening = exam.get("listening") or {}
    l_items: list[dict[str, Any]] = []
    lp1_stats = {"correct": 0, "total": 0}
    lp2_stats = {"correct": 0, "total": 0}
    lp3_stats = {"correct": 0, "total": 0}

    # Part 1: 12 dialogues (No.1-12)
    for item in listening.get("part1") or []:
        if not isinstance(item, dict):
            continue
        qnum = int(item.get("number", 0))
        correct_ans = int(item.get("answer", 0))
        user_ans = _lookup_answer_map(l_ans_map, qnum, prefix="L")
        is_correct = user_ans == correct_ans

        lp1_stats["total"] += 1
        if is_correct:
            lp1_stats["correct"] += 1

        l_items.append(
            {
                "part": "part1",
                "number": qnum,
                "user_answer": user_ans,
                "correct_answer": correct_ans,
                "is_correct": is_correct,
            }
        )
        if not is_correct:
            mistakes.append(
                {
                    "mistake_id": f"{exam_id}_L_{qnum}",
                    "exam_id": exam_id,
                    "exam_title": exam_title,
                    "section": "listening",
                    "part": "listening_part1",
                    "part_label": "リスニング第1部（対話文）",
                    "number": qnum,
                    "category": "listening_part1",
                    "prompt": item.get("question", ""),
                    "choices": item.get("choices") or [],
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "unanswered": user_ans is None,
                    "translation": item.get("question_ja", ""),
                    "explanation": item.get("explanation", ""),
                    "key_vocab": item.get("key_vocab") or [],
                }
            )

    # Part 2: 6 passages A-F x 2 Qs = 12 items (No.13-24) — flatten psg["questions"] cleanly
    for psg in listening.get("part2") or []:
        if not isinstance(psg, dict):
            continue
        plabel = str(psg.get("label", ""))
        ptitle = str(psg.get("title", ""))
        nested_qs = psg.get("questions")
        q_list = nested_qs if isinstance(nested_qs, list) else [psg]

        for q in q_list:
            if not isinstance(q, dict):
                continue
            qnum = int(q.get("number", 0))
            correct_ans = int(q.get("answer", 0))
            user_ans = _lookup_answer_map(l_ans_map, qnum, prefix="L")
            is_correct = user_ans == correct_ans

            lp2_stats["total"] += 1
            if is_correct:
                lp2_stats["correct"] += 1

            l_items.append(
                {
                    "part": "part2",
                    "passage_label": plabel,
                    "number": qnum,
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "is_correct": is_correct,
                }
            )
            if not is_correct:
                p_prefix = f"[Passage {plabel}: {ptitle}] " if plabel and ptitle else (f"[Passage {plabel}] " if plabel else "")
                mistakes.append(
                    {
                        "mistake_id": f"{exam_id}_L_{qnum}",
                        "exam_id": exam_id,
                        "exam_title": exam_title,
                        "section": "listening",
                        "part": "listening_part2",
                        "part_label": f"リスニング第2部（パッセージ {plabel}）" if plabel else "リスニング第2部（パッセージ）",
                        "passage_label": plabel,
                        "number": qnum,
                        "category": "listening_part2",
                        "prompt": f"{p_prefix}{q.get('question', '')}",
                        "choices": q.get("choices") or [],
                        "user_answer": user_ans,
                        "correct_answer": correct_ans,
                        "unanswered": user_ans is None,
                        "translation": q.get("question_ja", ""),
                        "explanation": q.get("explanation", ""),
                        "key_vocab": q.get("key_vocab") or [],
                    }
                )

    # Part 3: 5 Real-Life items (No.25-29)
    for item in listening.get("part3") or []:
        if not isinstance(item, dict):
            continue
        qnum = int(item.get("number", 0))
        correct_ans = int(item.get("answer", 0))
        user_ans = _lookup_answer_map(l_ans_map, qnum, prefix="L")
        is_correct = user_ans == correct_ans

        lp3_stats["total"] += 1
        if is_correct:
            lp3_stats["correct"] += 1

        l_items.append(
            {
                "part": "part3",
                "number": qnum,
                "user_answer": user_ans,
                "correct_answer": correct_ans,
                "is_correct": is_correct,
            }
        )
        if not is_correct:
            sit = str(item.get("situation", "")).strip()
            qtxt = str(item.get("question", "")).strip()
            prompt_str = f"Situation: {sit} / Question: {qtxt}" if sit else qtxt
            sit_ja = str(item.get("situation_ja", "")).strip()
            qja = str(item.get("question_ja", "")).strip()
            trans_str = f"【状況】{sit_ja} 【質問】{qja}" if sit_ja else qja
            mistakes.append(
                {
                    "mistake_id": f"{exam_id}_L_{qnum}",
                    "exam_id": exam_id,
                    "exam_title": exam_title,
                    "section": "listening",
                    "part": "listening_part3",
                    "part_label": "リスニング第3部（Real-Life）",
                    "number": qnum,
                    "category": "listening_part3",
                    "prompt": prompt_str,
                    "choices": item.get("choices") or [],
                    "user_answer": user_ans,
                    "correct_answer": correct_ans,
                    "unanswered": user_ans is None,
                    "translation": trans_str,
                    "explanation": item.get("explanation", ""),
                    "key_vocab": item.get("key_vocab") or [],
                }
            )

    listening_correct = lp1_stats["correct"] + lp2_stats["correct"] + lp3_stats["correct"]
    listening_total = lp1_stats["total"] + lp2_stats["total"] + lp3_stats["total"]
    for stat in (lp1_stats, lp2_stats, lp3_stats):
        stat["accuracy_pct"] = round(
            (stat["correct"] / stat["total"] * 100.0) if stat["total"] > 0 else 0.0, 1
        )

    # ---- Writing Analysis (Part 4 Summary 60-70w + Part 5 Essay 120-150w) ----
    writing = exam.get("writing") or {}
    summary_result = analyze_writing_summary(writing.get("summary") or {}, summary_text, summary_self)
    essay_result = analyze_writing_essay(writing.get("essay") or {}, essay_text, essay_self)

    writing_score = (
        int(summary_result["effective_rubric"]["total"])
        + int(essay_result["effective_rubric"]["total"])
    )
    writing_max = 32

    # ---- 3-Skill Scaled Score Estimation (750 x 3 = 2250, Pass 1792) ----
    scaled = estimate_scaled_score(
        reading_correct=reading_correct,
        reading_total=reading_total,
        listening_correct=listening_correct,
        listening_total=listening_total,
        writing_score=writing_score,
        writing_max=writing_max,
    )

    return {
        "exam_id": exam_id,
        "exam_title": exam_title,
        "reading": {
            "correct": reading_correct,
            "total": reading_total,
            "accuracy_pct": round(
                (reading_correct / reading_total * 100.0) if reading_total > 0 else 0.0, 1
            ),
            "parts": {
                "part1": part1_stats,
                "part2": part2_stats,
                "part3": part3_stats,
            },
            "categories": active_categories if active_categories else list(category_stats.values()),
            "items": r_items,
        },
        "listening": {
            "correct": listening_correct,
            "total": listening_total,
            "accuracy_pct": round(
                (listening_correct / listening_total * 100.0) if listening_total > 0 else 0.0, 1
            ),
            "parts": {
                "part1": lp1_stats,
                "part2": lp2_stats,
                "part3": lp3_stats,
            },
            "items": l_items,
        },
        "writing": {
            "score": writing_score,
            "max": writing_max,
            "accuracy_pct": round((writing_score / writing_max * 100.0) if writing_max > 0 else 0.0, 1),
            "summary": summary_result,
            "essay": essay_result,
        },
        "scaled": scaled,
        "scaled_scores": scaled,
        "mistakes": mistakes,
        "mistake_count": len(mistakes),
    }
