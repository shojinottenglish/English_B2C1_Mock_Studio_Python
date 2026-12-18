#!/usr/bin/env python3
"""Strict schema, word-count, answer-distribution, and trademark validator for English B2-C1 Mock Studio exams."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FORBIDDEN_TERMS = [
    "英検",
    "Eiken",
    "EIKEN",
    "eiken",
    "日本英語検定協会",
    "準1級",
    "準１級",
    "CSE",
]


def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", text or ""))


def check_trademarks(text: str, path: str, errors: list[str]) -> None:
    for term in FORBIDDEN_TERMS:
        if term in text:
            errors.append(f"{path}: forbidden trademark term found: {term!r}")


def validate_exam_file(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except Exception as exc:
        return [f"{path.name}: failed to parse JSON: {exc}"]

    check_trademarks(raw, path.name, errors)

    m = re.match(r"exam_(\d{2})\.json$", path.name)
    if not m:
        errors.append(f"{path.name}: filename must match exam_NN.json")
        expected_num = None
    else:
        expected_num = int(m.group(1))

    if expected_num is not None:
        if data.get("exam_id") != f"exam_{expected_num:02d}":
            errors.append(f"{path.name}: exam_id mismatch ({data.get('exam_id')})")
        if data.get("exam_number") != expected_num:
            errors.append(f"{path.name}: exam_number mismatch ({data.get('exam_number')})")
        expected_diff = "標準" if expected_num <= 11 else ("やや難" if expected_num <= 21 else "本番実戦")
        if data.get("difficulty") != expected_diff:
            errors.append(f"{path.name}: difficulty must be {expected_diff!r}, got {data.get('difficulty')!r}")

    et = data.get("estimated_time") or {}
    if et.get("written_minutes") != 90 or et.get("listening_minutes") != 29:
        errors.append(f"{path.name}: estimated_time must be written=90, listening=29 (got {et})")

    # --- Reading ---
    reading = data.get("reading") or {}
    p1 = reading.get("part1") or []
    if len(p1) != 18:
        errors.append(f"{path.name}: reading.part1 must have 18 items, got {len(p1)}")
    for idx, q in enumerate(p1, 1):
        if q.get("number") != idx:
            errors.append(f"{path.name}: R.part1[{idx}] number={q.get('number')}")
        if "(   )" not in (q.get("prompt") or "") and "(  )" not in (q.get("prompt") or ""):
            errors.append(f"{path.name}: R.part1 Q{idx} missing blank '(   )'")
        choices = q.get("choices") or []
        if len(choices) != 4 or len(set(choices)) != 4:
            errors.append(f"{path.name}: R.part1 Q{idx} must have 4 unique choices")
        if q.get("answer") not in (1, 2, 3, 4):
            errors.append(f"{path.name}: R.part1 Q{idx} invalid answer {q.get('answer')}")
        for fld in ("translation", "explanation", "category"):
            if not str(q.get(fld) or "").strip():
                errors.append(f"{path.name}: R.part1 Q{idx} missing {fld}")
        if not isinstance(q.get("key_vocab"), list) or len(q["key_vocab"]) < 1:
            errors.append(f"{path.name}: R.part1 Q{idx} missing key_vocab")

    p2 = reading.get("part2") or []
    if len(p2) != 2:
        errors.append(f"{path.name}: reading.part2 must have 2 passages, got {len(p2)}")
    expected_p2_num = 19
    for pi, psg in enumerate(p2):
        expected_label = "2A" if pi == 0 else "2B"
        if psg.get("label") != expected_label:
            errors.append(f"{path.name}: R.part2[{pi}] label={psg.get('label')} expected {expected_label}")
        paras = psg.get("paragraphs") or []
        trans = psg.get("paragraph_translations") or []
        if len(paras) != 3 or len(trans) != 3:
            errors.append(f"{path.name}: R.part2 {expected_label} must have 3 paragraphs & 3 translations")
        full_text = "\n".join(paras)
        qs = psg.get("questions") or []
        if len(qs) != 3:
            errors.append(f"{path.name}: R.part2 {expected_label} must have 3 questions")
        for q in qs:
            if q.get("number") != expected_p2_num:
                errors.append(f"{path.name}: R.part2 question number {q.get('number')} expected {expected_p2_num}")
            if f"( {expected_p2_num} )" not in full_text and f"({expected_p2_num})" not in full_text:
                errors.append(f"{path.name}: R.part2 {expected_label} text missing blank marker '( {expected_p2_num} )'")
            if len(q.get("choices") or []) != 4 or len(q.get("choices_ja") or []) != 4:
                errors.append(f"{path.name}: R.part2 Q{expected_p2_num} must have 4 choices & choices_ja")
            if q.get("answer") not in (1, 2, 3, 4):
                errors.append(f"{path.name}: R.part2 Q{expected_p2_num} invalid answer")
            expected_p2_num += 1

    p3 = reading.get("part3") or []
    if len(p3) != 2:
        errors.append(f"{path.name}: reading.part3 must have 2 passages, got {len(p3)}")
    expected_p3_counts = [("3A", 3), ("3B", 4)]
    expected_p3_num = 25
    for pi, psg in enumerate(p3):
        if pi >= len(expected_p3_counts):
            break
        expected_label, exp_q_cnt = expected_p3_counts[pi]
        if psg.get("label") != expected_label:
            errors.append(f"{path.name}: R.part3[{pi}] label={psg.get('label')} expected {expected_label}")
        paras = psg.get("paragraphs") or []
        trans = psg.get("paragraph_translations") or []
        if len(paras) < 3 or len(paras) != len(trans):
            errors.append(f"{path.name}: R.part3 {expected_label} paragraphs/translations mismatch")
        qs = psg.get("questions") or []
        if len(qs) != exp_q_cnt:
            errors.append(f"{path.name}: R.part3 {expected_label} must have {exp_q_cnt} questions, got {len(qs)}")
        for q in qs:
            if q.get("number") != expected_p3_num:
                errors.append(f"{path.name}: R.part3 question number {q.get('number')} expected {expected_p3_num}")
            if len(q.get("choices") or []) != 4 or len(q.get("choices_ja") or []) != 4:
                errors.append(f"{path.name}: R.part3 Q{expected_p3_num} must have 4 choices & choices_ja")
            if q.get("answer") not in (1, 2, 3, 4):
                errors.append(f"{path.name}: R.part3 Q{expected_p3_num} invalid answer")
            for fld in ("question", "question_ja", "evidence", "explanation"):
                if not str(q.get(fld) or "").strip():
                    errors.append(f"{path.name}: R.part3 Q{expected_p3_num} missing {fld}")
            expected_p3_num += 1

    # --- Writing ---
    writing = data.get("writing") or {}
    summary = writing.get("summary") or {}
    if summary.get("word_limit") != {"min": 60, "max": 70}:
        errors.append(f"{path.name}: summary word_limit must be 60-70")
    if len(summary.get("source_paragraphs") or []) != 3 or len(summary.get("source_translations") or []) != 3:
        errors.append(f"{path.name}: summary must have 3 source_paragraphs & 3 source_translations")
    if len(summary.get("key_points") or []) != 3:
        errors.append(f"{path.name}: summary must have 3 key_points")
    sw = count_words(summary.get("model_answer") or "")
    if not (58 <= sw <= 72):
        errors.append(f"{path.name}: summary model_answer word count {sw} outside 58-72 (target 60-70)")

    essay = writing.get("essay") or {}
    if essay.get("word_limit") != {"min": 120, "max": 150}:
        errors.append(f"{path.name}: essay word_limit must be 120-150")
    if len(essay.get("points") or []) != 4:
        errors.append(f"{path.name}: essay must have 4 POINTS, got {len(essay.get('points') or [])}")
    aw = count_words(essay.get("model_answer_agree") or "")
    dw = count_words(essay.get("model_answer_disagree") or "")
    if not (118 <= aw <= 155):
        errors.append(f"{path.name}: essay model_answer_agree word count {aw} outside 118-155 (target 120-150)")
    if not (118 <= dw <= 155):
        errors.append(f"{path.name}: essay model_answer_disagree word count {dw} outside 118-155 (target 120-150)")

    # --- Listening ---
    listening = data.get("listening") or {}
    lp1 = listening.get("part1") or []
    if len(lp1) != 12:
        errors.append(f"{path.name}: listening.part1 must have 12 items, got {len(lp1)}")
    for idx, q in enumerate(lp1, 1):
        if q.get("number") != idx:
            errors.append(f"{path.name}: L.part1[{idx}] number={q.get('number')}")
        if len(q.get("dialogue") or []) < 4:
            errors.append(f"{path.name}: L.part1 Q{idx} dialogue must have >=4 turns")
        if len(q.get("choices") or []) != 4 or len(q.get("choices_ja") or []) != 4:
            errors.append(f"{path.name}: L.part1 Q{idx} must have 4 choices & choices_ja")
        if q.get("answer") not in (1, 2, 3, 4):
            errors.append(f"{path.name}: L.part1 Q{idx} invalid answer")

    lp2 = listening.get("part2") or []
    if len(lp2) != 6:
        errors.append(f"{path.name}: listening.part2 must have 6 passages, got {len(lp2)}")
    expected_l2_num = 13
    expected_labels = ["A", "B", "C", "D", "E", "F"]
    for pi, psg in enumerate(lp2):
        if pi < len(expected_labels) and psg.get("label") != expected_labels[pi]:
            errors.append(f"{path.name}: L.part2[{pi}] label={psg.get('label')} expected {expected_labels[pi]}")
        if not str(psg.get("passage") or "").strip() or not str(psg.get("passage_ja") or "").strip():
            errors.append(f"{path.name}: L.part2[{pi}] missing passage or passage_ja")
        qs = psg.get("questions") or []
        if len(qs) != 2:
            errors.append(f"{path.name}: L.part2[{pi}] must have 2 questions, got {len(qs)}")
        for q in qs:
            if q.get("number") != expected_l2_num:
                errors.append(f"{path.name}: L.part2 Q number {q.get('number')} expected {expected_l2_num}")
            if len(q.get("choices") or []) != 4 or len(q.get("choices_ja") or []) != 4:
                errors.append(f"{path.name}: L.part2 Q{expected_l2_num} must have 4 choices & choices_ja")
            if q.get("answer") not in (1, 2, 3, 4):
                errors.append(f"{path.name}: L.part2 Q{expected_l2_num} invalid answer")
            expected_l2_num += 1

    lp3 = listening.get("part3") or []
    if len(lp3) != 5:
        errors.append(f"{path.name}: listening.part3 must have 5 Real-Life items, got {len(lp3)}")
    for idx, q in enumerate(lp3, 25):
        if q.get("number") != idx:
            errors.append(f"{path.name}: L.part3 number={q.get('number')} expected {idx}")
        for fld in ("situation", "situation_ja", "question", "question_ja", "announcement", "announcement_ja", "explanation"):
            if not str(q.get(fld) or "").strip():
                errors.append(f"{path.name}: L.part3 Q{idx} missing {fld}")
        if len(q.get("choices") or []) != 4 or len(q.get("choices_ja") or []) != 4:
            errors.append(f"{path.name}: L.part3 Q{idx} must have 4 choices & choices_ja")
        if q.get("answer") not in (1, 2, 3, 4):
            errors.append(f"{path.name}: L.part3 Q{idx} invalid answer")

    return errors


def main(argv: list[str]) -> int:
    targets = [Path(a) for a in argv[1:]] if len(argv) > 1 else sorted(
        Path("/home/antigravity/shojinottenglish/English_B2C1_Mock_Studio_Python/data/exams").glob("exam_*.json")
    )
    if not targets:
        print("No exam files found to validate.")
        return 1
    total_err = 0
    seen_p1_prompts: set[str] = set()
    for path in targets:
        errs = validate_exam_file(path)
        if not errs:
            d = json.loads(path.read_text(encoding="utf-8"))
            for q in d["reading"]["part1"]:
                p = q["prompt"].strip().lower()
                if p in seen_p1_prompts:
                    errs.append(f"{path.name}: duplicate R.part1 prompt across exams: {p[:60]}")
                seen_p1_prompts.add(p)
        if errs:
            for e in errs:
                print(f"[FAIL] {e}")
            total_err += len(errs)
        else:
            print(f"[OK] {path.name}")
    print(f"\nValidated {len(targets)} file(s), {total_err} error(s).")
    return 1 if total_err else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
