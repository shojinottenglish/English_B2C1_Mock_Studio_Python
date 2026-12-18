#!/usr/bin/env python3
"""
English B2-C1 Mock Studio (大学中級レベル英語 一次模擬試験スタジオ)
Comprehensive Automated QA Test Suite (Python 3.10+ stdlib unittest only)
=========================================================================
Run:
    python3 tests/test_all.py
    python3 -m unittest -v tests/test_all.py
"""
from __future__ import annotations

import asyncio
from collections import Counter
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app as studio_app  # noqa: E402
from mock_engine import docx_exporter, exam_loader, grading_engine, tts_service  # noqa: E402
from security import asset_vault, crypto_box, license_guard  # noqa: E402

# Construct forbidden trademark patterns without embedding literal third-party names in source
_FORBIDDEN_TRADEMARKS: tuple[tuple[str, str, bool], ...] = (
    ("ja_exam_brand", "\u82f1\u691c", False),
    ("en_exam_brand", "ei" + "ken", True),
    ("score_brand", "c" + "se", True),
    ("org_name", "\u65e5\u672c\u82f1\u8a9e\u691c\u5b9a\u5354\u4f1a", False),
    ("grade_pre1", "\u6e961\u7d1a", False),
    ("grade_pre1_fw", "\u6e96\uff11\u7d1a", False),
    ("grade_2", "2\u7d1a", False),
)

_EXPECTED_BAT_FILES: tuple[str, ...] = (
    "start_windows.bat",
    "setup_neural_voice_windows.bat",
    "2_test_protected_mode.bat",
    "3_license_manager.bat",
    "4_build_exe_windows.bat",
)


def _http_request(
    base_url: str,
    path: str,
    method: str = "GET",
    json_body: dict | None = None,
) -> tuple[int, dict[str, str], bytes]:
    url = f"{base_url}{path}"
    data = None
    headers = {}
    if json_body is not None:
        data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def _validate_docx_bytes(
    docx_bytes: bytes,
    expected_w: int,
    expected_h: int,
    expected_font: str | None = None,
    expect_landscape: bool = False,
) -> tuple[str, str]:
    """Validate OOXML ZIP structure, XML well-formedness, A3 geometry, 2-column layout, and UD font."""
    required_parts = (
        "[Content_Types].xml",
        "_rels/.rels",
        "word/document.xml",
        "word/styles.xml",
        "word/settings.xml",
        "word/footer1.xml",
        "word/_rels/document.xml.rels",
        "docProps/core.xml",
        "docProps/app.xml",
    )
    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
        names = set(zf.namelist())
        for part in required_parts:
            if part not in names:
                raise AssertionError(f"Missing OOXML part: {part}")
        for name in names:
            raw = zf.read(name)
            ET.fromstring(raw)  # must be strictly well-formed XML
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        styles_xml = zf.read("word/styles.xml").decode("utf-8")

    if f'w:w="{expected_w}"' not in doc_xml or f'w:h="{expected_h}"' not in doc_xml:
        raise AssertionError(f"Expected A3 pgSz {expected_w}x{expected_h} not found in document.xml")
    if expect_landscape and 'w:orient="landscape"' not in doc_xml:
        raise AssertionError('Expected w:orient="landscape" not found in document.xml')
    if 'w:cols w:num="2"' not in doc_xml:
        raise AssertionError('Expected 2-column layout w:cols w:num="2" not found in document.xml')
    if expected_font:
        if expected_font not in styles_xml:
            raise AssertionError(f"Expected UD font '{expected_font}' missing from word/styles.xml")
        if expected_font not in doc_xml:
            raise AssertionError(f"Expected UD font '{expected_font}' missing from word/document.xml")
    return doc_xml, styles_xml


# ===========================================================================
# 1. All 30 Exams Schema, Deep Content Quality, Trademarks, Vocab & Analysis
# ===========================================================================

class TestExamCatalogAndQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        exam_loader.set_asset_vault(None)
        cls.exams = exam_loader.load_all_exams(force_reload=True)

    def test_load_all_30_exams_and_zero_schema_errors(self) -> None:
        self.assertEqual(len(self.exams), 30, "Must load exactly 30 mock exams")
        nums = [ex.get("exam_number") for ex in self.exams]
        self.assertEqual(nums, list(range(1, 31)))
        ids = [ex.get("exam_id") for ex in self.exams]
        self.assertEqual(ids, [f"exam_{i:02d}" for i in range(1, 31)])

        all_errors: list[str] = []
        for ex in self.exams:
            errs = exam_loader.validate_exam_dict(ex)
            all_errors.extend(errs)
        self.assertEqual(all_errors, [], f"Schema validation errors: {all_errors[:10]}")

        summaries = exam_loader.list_exams_summary(force_reload=True)
        self.assertEqual(len(summaries), 30)
        for sm in summaries:
            self.assertEqual(sm["reading_count"], 31)
            self.assertEqual(sm["listening_count"], 29)
            self.assertEqual(sm["writing_count"], 2)
            self.assertEqual(sm["written_minutes"], 90)
            self.assertEqual(sm["listening_minutes"], 29)

    def test_deep_content_quality_all_30_exams(self) -> None:
        r_dist: Counter[int] = Counter()
        l_dist: Counter[int] = Counter()

        for ex in self.exams:
            eid = ex["exam_id"]
            et = ex["estimated_time"]
            self.assertEqual(et["written_minutes"], 90, f"{eid} written_minutes must be 90")
            self.assertEqual(et["listening_minutes"], 29, f"{eid} listening_minutes must be 29")

            # ---- Reading: 31 Qs total (Part 1: 18, Part 2: 2x3=6, Part 3: 3+4=7) ----
            reading = ex["reading"]
            p1 = reading["part1"]
            p2 = reading["part2"]
            p3 = reading["part3"]

            self.assertEqual(len(p1), 18, f"{eid} R-Part1 must have 18 Qs")
            self.assertEqual([q["number"] for q in p1], list(range(1, 19)))
            for q in p1:
                self.assertEqual(len(q["choices"]), 4)
                self.assertEqual(len(set(q["choices"])), 4, f"{eid} R-Part1 Q{q['number']} duplicate choices")
                self.assertIn(q["answer"], (1, 2, 3, 4))
                r_dist[q["answer"]] += 1

            self.assertEqual(len(p2), 2, f"{eid} R-Part2 must have 2 passages (2A, 2B)")
            p2_nums: list[int] = []
            for idx, psg in enumerate(p2):
                expected_label = "2A" if idx == 0 else "2B"
                self.assertEqual(psg.get("label"), expected_label)
                self.assertEqual(len(psg["paragraphs"]), 3)
                self.assertEqual(len(psg["paragraph_translations"]), 3)
                joined = "\n".join(psg["paragraphs"])
                self.assertEqual(len(psg["questions"]), 3)
                for q in psg["questions"]:
                    qnum = q["number"]
                    p2_nums.append(qnum)
                    self.assertRegex(joined, rf"\(\s*{qnum}\s*\)", f"{eid} R-{expected_label} missing ({qnum})")
                    self.assertEqual(len(q["choices"]), 4)
                    self.assertIn(q["answer"], (1, 2, 3, 4))
                    r_dist[q["answer"]] += 1
            self.assertEqual(p2_nums, [19, 20, 21, 22, 23, 24])

            self.assertEqual(len(p3), 2, f"{eid} R-Part3 must have 2 passages (3A, 3B)")
            p3a, p3b = p3[0], p3[1]
            self.assertEqual(p3a.get("label"), "3A")
            self.assertEqual(p3b.get("label"), "3B")
            self.assertEqual([q["number"] for q in p3a["questions"]], [25, 26, 27])
            self.assertEqual([q["number"] for q in p3b["questions"]], [28, 29, 30, 31])
            for passage in (p3a, p3b):
                self.assertGreaterEqual(len(passage["paragraphs"]), 3)
                self.assertEqual(len(passage["paragraphs"]), len(passage["paragraph_translations"]))
                for q in passage["questions"]:
                    self.assertEqual(len(q["choices"]), 4)
                    self.assertIn(q["answer"], (1, 2, 3, 4))
                    self.assertTrue(str(q.get("evidence", "")).strip())
                    r_dist[q["answer"]] += 1

            total_r = len(p1) + len(p2_nums) + len(p3a["questions"]) + len(p3b["questions"])
            self.assertEqual(total_r, 31, f"{eid} total Reading Qs must be 31")

            # ---- Listening: 29 Qs total (Part 1: 12, Part 2: 6 passages A-F x 2 = 12, Part 3: 5 Real-Life) ----
            listening = ex["listening"]
            lp1 = listening["part1"]
            lp2 = listening["part2"]
            lp3 = listening["part3"]
            self.assertEqual(len(lp1), 12, f"{eid} L-Part1 must have 12 Qs")
            self.assertEqual([q["number"] for q in lp1], list(range(1, 13)))
            for q in lp1:
                self.assertGreaterEqual(len(q["dialogue"]), 4)
                self.assertEqual(len(q["choices"]), 4)
                self.assertIn(q["answer"], (1, 2, 3, 4))
                l_dist[q["answer"]] += 1

            self.assertEqual(len(lp2), 6, f"{eid} L-Part2 must have 6 passages (A-F)")
            self.assertEqual([p.get("label") for p in lp2], ["A", "B", "C", "D", "E", "F"])
            lp2_nums: list[int] = []
            for psg in lp2:
                self.assertTrue(str(psg.get("passage", "")).strip())
                self.assertEqual(len(psg["questions"]), 2)
                for q in psg["questions"]:
                    lp2_nums.append(q["number"])
                    self.assertEqual(len(q["choices"]), 4)
                    self.assertIn(q["answer"], (1, 2, 3, 4))
                    l_dist[q["answer"]] += 1
            self.assertEqual(lp2_nums, list(range(13, 25)))

            self.assertEqual(len(lp3), 5, f"{eid} L-Part3 must have 5 Real-Life items")
            self.assertEqual([q["number"] for q in lp3], list(range(25, 30)))
            for q in lp3:
                self.assertTrue(str(q.get("situation", "")).strip())
                self.assertTrue(str(q.get("question", "")).strip())
                self.assertTrue(str(q.get("announcement", "")).strip())
                self.assertEqual(len(q["choices"]), 4)
                self.assertIn(q["answer"], (1, 2, 3, 4))
                l_dist[q["answer"]] += 1

            # ---- Writing: Part 4 Summary (60-70w) & Part 5 Essay (120-150w, 4 POINTS) ----
            summary = ex["writing"]["summary"]
            self.assertEqual(summary.get("word_limit"), {"min": 60, "max": 70})
            self.assertEqual(len(summary["source_paragraphs"]), 3)
            self.assertEqual(len(summary["key_points"]), 3)
            sum_wc = grading_engine.count_english_words(summary["model_answer"])
            self.assertTrue(
                58 <= sum_wc <= 72,
                f"{eid} Part 4 Summary model_answer word count {sum_wc} outside 58-72 (target 60-70)",
            )

            essay = ex["writing"]["essay"]
            self.assertEqual(essay.get("word_limit"), {"min": 120, "max": 150})
            self.assertEqual(len(essay["points"]), 4, f"{eid} Essay must have 4 POINTS")
            for field in ("model_answer_agree", "model_answer_disagree"):
                txt = essay[field]
                wc = grading_engine.count_english_words(txt)
                self.assertTrue(
                    118 <= wc <= 155,
                    f"{eid} Part 5 Essay {field} word count {wc} outside 118-155 (target 120-150)",
                )

        # ---- Balanced Answer Distribution Across All 30 Exams ----
        self.assertEqual(sum(r_dist.values()), 31 * 30)
        for choice in (1, 2, 3, 4):
            ratio = r_dist[choice] / (31 * 30)
            self.assertTrue(0.20 <= ratio <= 0.30, f"Reading answer {choice} imbalanced: {r_dist}")

        self.assertEqual(sum(l_dist.values()), 29 * 30)
        for choice in (1, 2, 3, 4):
            ratio = l_dist[choice] / (29 * 30)
            self.assertTrue(0.20 <= ratio <= 0.30, f"Listening answer {choice} imbalanced: {l_dist}")

    def test_zero_forbidden_third_party_trademarks(self) -> None:
        files_to_scan: list[Path] = []
        files_to_scan.extend(sorted((PROJECT_ROOT / "data" / "exams").glob("exam_*.json")))
        files_to_scan.append(PROJECT_ROOT / "data" / "past_exam_analysis.json")
        files_to_scan.extend(sorted(p for p in (PROJECT_ROOT / "web").glob("*") if p.is_file()))
        files_to_scan.append(PROJECT_ROOT / "app.py")
        files_to_scan.extend(sorted((PROJECT_ROOT / "mock_engine").glob("*.py")))
        files_to_scan.extend(sorted((PROJECT_ROOT / "security").glob("*.py")))
        files_to_scan.extend(sorted((PROJECT_ROOT / "admin_tools").glob("*.py")))
        files_to_scan.append(PROJECT_ROOT / "README.md")
        files_to_scan.append(PROJECT_ROOT / "管理者マニュアル.html")
        files_to_scan.extend(PROJECT_ROOT / name for name in _EXPECTED_BAT_FILES)

        self.assertGreaterEqual(len(files_to_scan), 45)
        violations: list[str] = []
        for path in files_to_scan:
            self.assertTrue(path.exists(), f"Expected file missing for trademark scan: {path}")
            content = path.read_text(encoding="utf-8", errors="replace")
            for label, term, ascii_case_insensitive in _FORBIDDEN_TRADEMARKS:
                if ascii_case_insensitive:
                    if re.search(re.escape(term), content, re.IGNORECASE):
                        violations.append(f"{path.relative_to(PROJECT_ROOT)} matched forbidden token [{label}]")
                else:
                    if term in content:
                        violations.append(f"{path.relative_to(PROJECT_ROOT)} matched forbidden token [{label}]")

        self.assertEqual(violations, [], f"Forbidden third-party trademarks found: {violations}")

    def test_vocab_deck_and_past_exam_analysis(self) -> None:
        deck = exam_loader.build_vocab_deck(force_reload=True)
        self.assertGreaterEqual(len(deck), 1500, "Deduplicated B2-C1 vocab deck should have >= 1500 items")
        seen_keys: set[str] = set()
        for item in deck:
            key = re.sub(r"\s+", " ", item["en"].strip()).lower()
            self.assertNotIn(key, seen_keys, f"Duplicate vocab entry: {item['en']}")
            seen_keys.add(key)
            self.assertTrue(item["id"].startswith("v_"))
            self.assertTrue(item["ja"].strip())
            self.assertGreaterEqual(item["frequency"], 1)
            self.assertGreaterEqual(len(item["exam_refs"]), 1)

        analysis = exam_loader.get_analysis(force_reload=True)
        self.assertTrue(analysis.get("available"))
        sessions = {s.get("session") for s in analysis.get("sessions") or [] if isinstance(s, dict)}
        self.assertEqual(sessions, {"2026-2", "2026-1", "2025-3"})


# ===========================================================================
# 2. Grading Engine, Writing Analyzers & 3-Skill Scaled Score Estimator
# ===========================================================================

class TestGradingEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        exam_loader.set_asset_vault(None)
        cls.exam1 = exam_loader.get_exam("exam_01")
        assert cls.exam1 is not None

    def _collect_correct_maps(self, exam: dict) -> tuple[dict[str, int], dict[str, int]]:
        r_map: dict[str, int] = {}
        reading = exam["reading"]
        for q in reading["part1"]:
            r_map[str(q["number"])] = q["answer"]
        for p in reading["part2"]:
            for q in p["questions"]:
                r_map[str(q["number"])] = q["answer"]
        for p in reading["part3"]:
            for q in p["questions"]:
                r_map[str(q["number"])] = q["answer"]

        l_map: dict[str, int] = {}
        listening = exam["listening"]
        for item in listening["part1"]:
            l_map[str(item["number"])] = item["answer"]
        for psg in listening["part2"]:
            for q in psg["questions"]:
                l_map[str(q["number"])] = q["answer"]
        for item in listening["part3"]:
            l_map[str(item["number"])] = item["answer"]
        return r_map, l_map

    def test_scaled_score_curve_perfect_zero_borderline(self) -> None:
        perfect = grading_engine.estimate_scaled_score(1.0, 1.0, 1.0)
        self.assertEqual(perfect["reading"], 750)
        self.assertEqual(perfect["writing"], 750)
        self.assertEqual(perfect["listening"], 750)
        self.assertEqual(perfect["total"], 2250)
        self.assertEqual(perfect["pass_threshold"], 1792)
        self.assertTrue(perfect["passed"])

        zero = grading_engine.estimate_scaled_score(0.0, 0.0, 0.0)
        self.assertEqual(zero["total"], 0)
        self.assertFalse(zero["passed"])

        at_70 = grading_engine.estimate_scaled_score(0.70, 0.70, 0.70)
        self.assertEqual(at_70["reading"], 600)
        self.assertEqual(at_70["writing"], 600)
        self.assertEqual(at_70["listening"], 600)
        self.assertEqual(at_70["total"], 1800)
        self.assertTrue(at_70["passed"])
        self.assertEqual(at_70["pass_band"], "ボーダー付近")

        below = grading_engine.estimate_scaled_score(0.65, 0.65, 0.65)
        self.assertLess(below["total"], 1792)
        self.assertFalse(below["passed"])

    def test_grade_exam_perfect_zero_borderline(self) -> None:
        r_correct, l_correct = self._collect_correct_maps(self.exam1)
        summary_model = self.exam1["writing"]["summary"]["model_answer"]
        essay_model = self.exam1["writing"]["essay"]["model_answer_agree"]

        # Perfect (self_scores 4/4/4/4 -> exact 32/32 writing -> 2250/2250)
        perf_res = grading_engine.grade_exam(
            self.exam1,
            {
                "reading_answers": r_correct,
                "listening_answers": l_correct,
                "writing_summary": summary_model,
                "writing_essay": essay_model,
                "writing_self_scores": {
                    "summary": {"content": 4, "structure": 4, "vocabulary": 4, "grammar": 4},
                    "essay": {"content": 4, "structure": 4, "vocabulary": 4, "grammar": 4},
                },
            },
        )
        self.assertEqual(perf_res["reading"]["correct"], 31)
        self.assertEqual(perf_res["reading"]["total"], 31)
        self.assertEqual(perf_res["listening"]["correct"], 29)
        self.assertEqual(perf_res["listening"]["total"], 29)
        self.assertEqual(perf_res["listening"]["parts"]["part1"]["total"], 12)
        self.assertEqual(perf_res["listening"]["parts"]["part2"]["total"], 12)
        self.assertEqual(perf_res["listening"]["parts"]["part3"]["total"], 5)
        self.assertEqual(perf_res["writing"]["score"], 32)
        self.assertEqual(perf_res["scaled"]["total"], 2250)
        self.assertEqual(perf_res["scaled_scores"]["total"], 2250)
        self.assertEqual(perf_res["mistake_count"], 0)

        # Zero submission -> 0 scaled score & 60 mistakes (31 R + 29 L)
        zero_res = grading_engine.grade_exam(self.exam1, {})
        self.assertEqual(zero_res["reading"]["correct"], 0)
        self.assertEqual(zero_res["listening"]["correct"], 0)
        self.assertEqual(zero_res["writing"]["score"], 0)
        self.assertEqual(zero_res["scaled"]["total"], 0)
        self.assertEqual(zero_res["mistake_count"], 60)

        # Borderline (~70% across all 3 skills -> ~1800)
        r_partial = {k: v for i, (k, v) in enumerate(r_correct.items()) if i < 22}  # 22/31 = 71.0%
        l_partial = {k: v for i, (k, v) in enumerate(l_correct.items()) if i < 20}  # 20/29 = 69.0%
        border_res = grading_engine.grade_exam(
            self.exam1,
            {
                "reading_answers": r_partial,
                "listening_answers": l_partial,
                "writing_summary": summary_model,
                "writing_essay": essay_model,
                "writing_self_scores": {
                    "summary": {"content": 3, "structure": 3, "vocabulary": 3, "grammar": 2},  # 11/16
                    "essay": {"content": 3, "structure": 3, "vocabulary": 3, "grammar": 2},    # 11/16 -> 22/32 = 68.75%
                },
            },
        )
        self.assertTrue(1780 <= border_res["scaled"]["total"] <= 1825, border_res["scaled"])

    def test_writing_summary_coverage_and_copy_detection(self) -> None:
        summary_spec = self.exam1["writing"]["summary"]

        ok_res = grading_engine.analyze_writing_summary(summary_spec, summary_spec["model_answer"])
        self.assertEqual(ok_res["word_limit"], {"min": 60, "max": 70})
        self.assertGreaterEqual(ok_res["covered_points"], 2)
        self.assertEqual(ok_res["copied_chunks"], [])
        self.assertGreaterEqual(ok_res["estimated_rubric"]["total"], 12)

        # Verbatim copy of first source paragraph must trigger 5+ word copy detector
        src_p1 = summary_spec["source_paragraphs"][0]
        copied_res = grading_engine.analyze_writing_summary(summary_spec, src_p1)
        self.assertGreaterEqual(len(copied_res["copied_chunks"]), 1)
        self.assertTrue(any("5語以上" in m for m in copied_res["improvements"]))

    def test_writing_essay_four_points_and_four_paragraphs(self) -> None:
        essay_spec = self.exam1["writing"]["essay"]

        for mkey in ("model_answer_agree", "model_answer_disagree"):
            mres = grading_engine.analyze_writing_essay(essay_spec, essay_spec[mkey])
            self.assertEqual(mres["word_limit"], {"min": 120, "max": 150})
            self.assertEqual(mres["points_total"], 4)
            self.assertEqual(mres["points_required"], 2)
            self.assertTrue(mres["has_4_paragraphs"], f"{mkey} should have 4 paragraphs")
            self.assertTrue(mres["has_stance"])
            self.assertGreaterEqual(mres["estimated_rubric"]["total"], 12)

        weak_essay = (
            "Modern cities face various challenges every year. Many residents travel daily by bus or train "
            "and visit local shops on weekends. Different communities adopt different schedules throughout the year."
        )
        weak_res = grading_engine.analyze_writing_essay(essay_spec, weak_essay)
        self.assertFalse(weak_res["has_stance"])
        self.assertFalse(weak_res["has_4_paragraphs"])
        self.assertTrue(any("立場" in m for m in weak_res["improvements"]))
        self.assertTrue(any("4段落" in m for m in weak_res["improvements"]))


# ===========================================================================
# 3. Parallel TTS Service (Status, Bilingual Parsing, Silent MP3 & Mocked Parallel)
# ===========================================================================

class TestTTSService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        exam_loader.set_asset_vault(None)
        cls.exam1 = exam_loader.get_exam("exam_01")
        assert cls.exam1 is not None

    def test_tts_status_and_voice_catalogs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            status = tts_service.get_tts_status(tmp)
            self.assertTrue(status["ok"])
            self.assertEqual(len(status["ja_voices"]), 7)
            self.assertEqual(len(status["en_voices"]), 10)
            self.assertEqual(status["default_ja_voice"], "ja-JP-NanamiNeural")
            self.assertEqual(status["default_en_female_voice"], "en-US-AvaMultilingualNeural")
            self.assertEqual(status["default_en_male_voice"], "en-US-AndrewMultilingualNeural")
            self.assertEqual(status["default_en_narrator_voice"], "en-US-BrianMultilingualNeural")
            self.assertEqual(status["cache_files"], 0)

    def test_parse_bilingual_segments(self) -> None:
        text = "空所には `phase out`（段階的に廃止する）が入ります。be動詞の後ろに SVO は続きません。"
        segs = tts_service.parse_bilingual_segments(text, bilingual=True)
        langs = [s["lang"] for s in segs]
        self.assertIn("ja", langs)
        self.assertIn("en", langs)
        en_texts = [s["text"] for s in segs if s["lang"] == "en"]
        self.assertTrue(any("phase out" in t for t in en_texts))
        ja_joined = "".join(s["text"] for s in segs if s["lang"] == "ja")
        self.assertIn("ビー動詞", ja_joined)
        self.assertIn("エスブイオー", ja_joined)

        mono = tts_service.parse_bilingual_segments(text, bilingual=False)
        self.assertTrue(all(s["lang"] == "ja" for s in mono))

    def test_silent_mp3_frames_and_tag_stripping(self) -> None:
        silence = tts_service.generate_silence_mp3(0.5)
        self.assertGreater(len(silence), 0)
        self.assertEqual(len(silence) % 144, 0)
        self.assertTrue(silence.startswith(b"\xff\xf3\x64\xc4"))

        id3v2 = b"ID3\x03\x00\x00\x00\x00\x00\x04ABCD"
        frame = b"\xff\xf3\x64\xc4" + (b"\x11" * 140)
        id3v1 = b"TAG" + (b"\x00" * 125)
        stripped = tts_service.strip_mp3_tags(id3v2 + frame + id3v1)
        self.assertEqual(stripped, frame)
        self.assertEqual(tts_service.generate_silence_mp3(0.0), b"")

    def test_mocked_parallel_listening_parts_and_full_mp3(self) -> None:
        fake_frame = b"\xff\xf3\x64\xc4" + (b"\x55" * 140)
        calls: list[tuple[str, str]] = []
        active_now = 0
        peak_concurrency = 0

        async def _fake_edge_tts_slow(spoken: str, voice: str, rate_str: str, pitch_str: str, timeout_sec: float = 15.0) -> bytes:
            nonlocal active_now, peak_concurrency
            active_now += 1
            peak_concurrency = max(peak_concurrency, active_now)
            calls.append((spoken, voice))
            await asyncio.sleep(0.05)
            active_now -= 1
            return fake_frame

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            with (
                mock.patch.object(tts_service, "is_neural_available", return_value=True),
                mock.patch.object(tts_service, "_edge_tts_collect_mp3", side_effect=_fake_edge_tts_slow),
            ):
                # Part 1 (No.1 dialogue): verifies concurrent speedup & narrator/dialogue turns
                item_p1 = self.exam1["listening"]["part1"][0]
                t0 = time.monotonic()
                mp3_p1 = tts_service.synthesize_listening_item(
                    item_p1, part=1, rate=1.0, pause_seconds=0.5, cache_dir=cache_dir
                )
                elapsed = time.monotonic() - t0

                self.assertGreater(len(mp3_p1), len(fake_frame) * 3)
                self.assertTrue(mp3_p1.startswith(b"\xff\xf3"))
                spoken_texts = [c[0] for c in calls]
                self.assertTrue(any(t.startswith("Number 1") for t in spoken_texts))
                self.assertTrue(any(t.startswith("Question.") for t in spoken_texts))
                self.assertGreaterEqual(peak_concurrency, 3, "Part 1 synthesis must run concurrently")
                self.assertLess(elapsed, 0.25, f"Parallel synthesis too slow: {elapsed:.3f}s")

                # Cache hit check
                calls_before = len(calls)
                mp3_p1_cached = tts_service.synthesize_listening_item(
                    item_p1, part=1, rate=1.0, pause_seconds=0.5, cache_dir=cache_dir
                )
                self.assertEqual(mp3_p1_cached, mp3_p1)
                self.assertEqual(len(calls), calls_before)

                # Part 2 (Passage A, No.13-14): Passage spoken once + both questions
                calls.clear()
                psg_p2 = self.exam1["listening"]["part2"][0]
                mp3_p2 = tts_service.synthesize_listening_item(
                    psg_p2, part=2, rate=1.0, pause_seconds=0.5, cache_dir=cache_dir
                )
                self.assertGreater(len(mp3_p2), len(fake_frame) * 3)
                p2_spoken = [c[0] for c in calls]
                self.assertTrue(any("Passage A" in s for s in p2_spoken))
                self.assertTrue(any("Number 13" in s for s in p2_spoken))
                self.assertTrue(any("Number 14" in s for s in p2_spoken))

                # Part 3 (Real-Life No.25): announcement + Question + optional pre-read pause
                calls.clear()
                item_p3 = self.exam1["listening"]["part3"][0]
                mp3_p3 = tts_service.synthesize_listening_item(
                    item_p3, part=3, rate=1.0, pause_seconds=0.5, preread_seconds=2.0, cache_dir=cache_dir
                )
                self.assertGreater(len(mp3_p3), len(fake_frame) * 2)
                p3_spoken = [c[0] for c in calls]
                self.assertTrue(any("Number 25" in s for s in p3_spoken))
                self.assertTrue(any("Read the situation" in s for s in p3_spoken))
                self.assertTrue(any(s.startswith("Question.") for s in p3_spoken))

            # Full 29-question listening MP3 in ONE parallel wave
            fast_calls: list[str] = []

            async def _fake_edge_tts_fast(spoken: str, voice: str, rate_str: str, pitch_str: str, timeout_sec: float = 15.0) -> bytes:
                fast_calls.append(spoken)
                return fake_frame

            with (
                mock.patch.object(tts_service, "is_neural_available", return_value=True),
                mock.patch.object(tts_service, "_edge_tts_collect_mp3", side_effect=_fake_edge_tts_fast),
            ):
                full_mp3 = tts_service.synthesize_full_listening_mp3(
                    self.exam1, rate=1.0, pause_seconds=1.0, part3_preread_seconds=1.0, cache_dir=cache_dir
                )
                self.assertGreater(len(full_mp3), len(fake_frame) * 29)
                self.assertTrue(full_mp3.startswith(b"\xff\xf3"))
                self.assertTrue(any("Part 1." in s for s in fast_calls))
                self.assertTrue(any("Part 2." in s for s in fast_calls))
                self.assertTrue(any("Part 3." in s for s in fast_calls))
                self.assertTrue(any("Passage F" in s for s in fast_calls))
                self.assertTrue(any("Number 29" in s for s in fast_calls))


# ===========================================================================
# 4. DOCX Exporter: All 90 Files, A3 Geometry, 2-Col, 3 UD Fonts, Auto-Fit & ZIP
# ===========================================================================

class TestDocxExporter(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        exam_loader.set_asset_vault(None)
        cls.exams = exam_loader.load_all_exams(force_reload=True)

    def test_all_90_docx_ooxml_a3_2col_and_fits_2_pages(self) -> None:
        self.assertEqual(len(self.exams), 30)
        generated_count = 0
        for ex in self.exams:
            eid = ex["exam_id"]
            for ori in ("portrait", "landscape"):
                metrics = docx_exporter.estimate_exam_layout_metrics(ex, export_type="question", orientation=ori)
                self.assertTrue(
                    metrics["fits_2_pages"],
                    f"{eid} (question/{ori}) failed fits_2_pages: {metrics}",
                )

            for etype in ("question", "answer", "sheet"):
                data = docx_exporter.generate_exam_docx(
                    ex,
                    export_type=etype,
                    font_key="biz_udpgothic",
                    orientation="portrait",
                )
                doc_xml, _ = _validate_docx_bytes(
                    data,
                    expected_w=16838,
                    expected_h=23811,
                    expected_font="BIZ UDPGothic",
                    expect_landscape=False,
                )
                if etype == "question":
                    self.assertIn("Passage A", doc_xml)
                    self.assertIn("Real-Life", doc_xml)
                elif etype == "sheet":
                    self.assertIn("1792 / 2250", doc_xml)
                    self.assertIn("60〜70語", doc_xml)
                    self.assertIn("120〜150語", doc_xml)
                generated_count += 1

        self.assertEqual(generated_count, 90)

    def test_all_3_ud_fonts_and_a3_landscape(self) -> None:
        ex1 = self.exams[0]
        font_expectations = [
            ("biz_udpgothic", "BIZ UDPGothic"),
            ("ud_kyokasho", "UD デジタル 教科書体 NK-R"),
            ("biz_udgothic", "BIZ UDGothic"),
        ]
        for font_key, font_name in font_expectations:
            portrait_bytes = docx_exporter.generate_exam_docx(
                ex1, export_type="question", font_key=font_key, orientation="portrait"
            )
            _validate_docx_bytes(
                portrait_bytes,
                expected_w=16838,
                expected_h=23811,
                expected_font=font_name,
                expect_landscape=False,
            )

            landscape_bytes = docx_exporter.generate_exam_docx(
                ex1, export_type="question", font_key=font_key, orientation="landscape"
            )
            _validate_docx_bytes(
                landscape_bytes,
                expected_w=23811,
                expected_h=16838,
                expected_font=font_name,
                expect_landscape=True,
            )

    def test_batch_30_file_zip_export(self) -> None:
        zip_bytes = docx_exporter.export_all_exams_zip(
            self.exams,
            export_type="question",
            font_key="biz_udpgothic",
            orientation="portrait",
        )
        expected_names = [f"English_B2C1_Mock_{i:02d}_question.docx" for i in range(1, 31)]
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            self.assertEqual(names, expected_names)
            for sample_name in (expected_names[0], expected_names[-1]):
                _validate_docx_bytes(
                    zf.read(sample_name),
                    expected_w=16838,
                    expected_h=23811,
                    expected_font="BIZ UDPGothic",
                )


# ===========================================================================
# 5. Offline EB21 License Kit, assets.eb2 RAM Vault, Protected 403 & BAT Files
# ===========================================================================

class TestSecurityAndDistributionKit(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.anchor_file = self.tmp_dir / "os_anchor" / ".anchor_test.dat"
        self._anchor_patcher = mock.patch.object(
            license_guard, "_get_os_anchor_path", return_value=self.anchor_file
        )
        self._anchor_patcher.start()

    def tearDown(self) -> None:
        exam_loader.set_asset_vault(None)
        self._anchor_patcher.stop()
        self._tmp.cleanup()

    def test_eb21_signing_and_tamper_detection(self) -> None:
        secret = "UNIT-TEST-EB21-SECRET-KEY-999"
        key, payload = license_guard.create_license_key(
            licensee="テスト受講者",
            plan="student",
            expires_at="2099-12-31",
            secret=secret,
        )
        self.assertTrue(key.startswith("EB21."))
        verified = license_guard.verify_license_key_signature(key, secret=secret)
        self.assertEqual(verified["license_id"], payload["license_id"])
        self.assertEqual(verified["licensee"], "テスト受講者")

        # Tamper signature
        parts = key.split(".")
        bad_sig_char = "A" if parts[2][0] != "A" else "B"
        tampered_sig = f"{parts[0]}.{parts[1]}.{bad_sig_char}{parts[2][1:]}"
        with self.assertRaises(ValueError):
            license_guard.verify_license_key_signature(tampered_sig, secret=secret)

        # Tamper payload
        bad_p_char = "A" if parts[1][0] != "A" else "B"
        tampered_payload = f"{parts[0]}.{bad_p_char}{parts[1][1:]}.{parts[2]}"
        with self.assertRaises(ValueError):
            license_guard.verify_license_key_signature(tampered_payload, secret=secret)

        # Wrong secret
        with self.assertRaises(ValueError):
            license_guard.verify_license_key_signature(key, secret="WRONG-SECRET")

    def test_fixed_trial_build_expiry_launch_limit_and_hardware_lock(self) -> None:
        secret = "UNIT-TEST-SECRET-LIFECYCLE"
        udir = self.tmp_dir / "ud_lifecycle"

        # 1) Fixed expiry in the past
        past_key, _ = license_guard.create_license_key(
            licensee="Expired User", expires_at="2020-01-01", secret=secret
        )
        guard = license_guard.LicenseGuard(udir, protected_mode=True, secret=secret)
        self.assertEqual(guard.get_status()["reasonCode"], "NOT_ACTIVATED")
        self.assertFalse(guard.is_authorized())
        with self.assertRaises(ValueError):
            guard.activate(past_key)
        self.assertEqual(guard.get_status()["reasonCode"], "EXPIRED")

        # 2) Trial expiry
        udir_trial = self.tmp_dir / "ud_trial"
        self.anchor_file = self.tmp_dir / "os_anchor_trial" / ".anchor.dat"
        with mock.patch.object(license_guard, "_get_os_anchor_path", return_value=self.anchor_file):
            trial_key, trial_payload = license_guard.create_license_key(
                licensee="Trial User", plan="trial", trial_days=5, secret=secret
            )
            g_trial = license_guard.LicenseGuard(udir_trial, protected_mode=True, secret=secret)
            st = g_trial.activate(trial_key)
            self.assertTrue(st["authorized"])
            self.assertEqual(st["reasonCode"], "OK")

            old_ts = int(time.time()) - 10 * 86400
            vault_data, _ = g_trial._read_encrypted(g_trial.vault_path, license_guard.LICENSE_CONTEXT)
            assert vault_data is not None
            vault_data["first_activated_utc"] = old_ts
            g_trial._write_encrypted(g_trial.vault_path, vault_data, license_guard.LICENSE_CONTEXT)

            anchor_data, _ = g_trial._read_encrypted(g_trial.anchor_path, license_guard.ANCHOR_CONTEXT)
            assert anchor_data is not None
            anchor_data["licenses"][trial_payload["license_id"]]["first_activated_utc"] = old_ts
            g_trial._write_encrypted(g_trial.anchor_path, anchor_data, license_guard.ANCHOR_CONTEXT)

            g_trial_recheck = license_guard.LicenseGuard(udir_trial, protected_mode=True, secret=secret)
            self.assertFalse(g_trial_recheck.is_authorized())
            self.assertEqual(g_trial_recheck.get_status()["reasonCode"], "EXPIRED")

        # 3) Build-wide expiry
        udir_build = self.tmp_dir / "ud_build"
        g_build = license_guard.LicenseGuard(
            udir_build, protected_mode=True, secret=secret, build_expires_at="2020-06-30"
        )
        self.assertFalse(g_build.is_authorized())
        self.assertEqual(g_build.get_status()["reasonCode"], "BUILD_EXPIRED")
        valid_key, _ = license_guard.create_license_key(
            licensee="Good User", expires_at="2099-12-31", secret=secret
        )
        with self.assertRaises(ValueError):
            g_build.activate(valid_key)

        # 4) Launch limit (max_launches=2)
        udir_launches = self.tmp_dir / "ud_launches"
        anchor_launches = self.tmp_dir / "os_anchor_launches" / ".anchor.dat"
        with mock.patch.object(license_guard, "_get_os_anchor_path", return_value=anchor_launches):
            lim_key, _ = license_guard.create_license_key(
                licensee="Limited User", max_launches=2, secret=secret
            )
            g1 = license_guard.LicenseGuard(udir_launches, protected_mode=True, secret=secret)
            st1 = g1.activate(lim_key)
            self.assertTrue(st1["authorized"])
            self.assertEqual(st1["launchesUsed"], 1)
            self.assertEqual(st1["launchesRemaining"], 1)

            g2 = license_guard.LicenseGuard(udir_launches, protected_mode=True, secret=secret)
            self.assertTrue(g2.is_authorized())
            self.assertEqual(g2.get_status()["launchesUsed"], 2)
            self.assertEqual(g2.get_status()["launchesRemaining"], 0)

            g3 = license_guard.LicenseGuard(udir_launches, protected_mode=True, secret=secret)
            self.assertFalse(g3.is_authorized())
            self.assertEqual(g3.get_status()["reasonCode"], "LAUNCH_LIMIT_EXCEEDED")

        # 5) Hardware lock mismatch
        udir_hw = self.tmp_dir / "ud_hw"
        other_pc_key, _ = license_guard.create_license_key(
            licensee="Other PC", machine_id="PC-DEAD-BEEF-9999", secret=secret
        )
        g_hw = license_guard.LicenseGuard(udir_hw, protected_mode=True, secret=secret)
        with self.assertRaises(ValueError):
            g_hw.activate(other_pc_key)

    def test_dual_anchor_clock_rollback_and_copied_vault_detection(self) -> None:
        secret = "UNIT-TEST-SECRET-TAMPER"

        udir_clk = self.tmp_dir / "ud_clock"
        anchor_clk = self.tmp_dir / "os_anchor_clock" / ".anchor.dat"
        with mock.patch.object(license_guard, "_get_os_anchor_path", return_value=anchor_clk):
            key, payload = license_guard.create_license_key(
                licensee="Clock Test", expires_at="2099-12-31", secret=secret
            )
            g = license_guard.LicenseGuard(udir_clk, protected_mode=True, secret=secret)
            self.assertTrue(g.activate(key)["authorized"])

            future_ts = int(time.time()) + 10800
            anchor_data, _ = g._read_encrypted(g.anchor_path, license_guard.ANCHOR_CONTEXT)
            assert anchor_data is not None
            anchor_data["global_last_seen_utc"] = future_ts
            anchor_data["licenses"][payload["license_id"]]["last_seen_utc"] = future_ts
            g._write_encrypted(g.anchor_path, anchor_data, license_guard.ANCHOR_CONTEXT)

            g_rolled = license_guard.LicenseGuard(udir_clk, protected_mode=True, secret=secret)
            self.assertFalse(g_rolled.is_authorized())
            self.assertEqual(g_rolled.get_status()["reasonCode"], "CLOCK_ROLLBACK")

        udir_copy = self.tmp_dir / "ud_copy"
        udir_copy.mkdir(parents=True, exist_ok=True)
        other_machine_secret = f"{secret}|MACHINE|PC-AAAA-BBBB-CCCC|{license_guard.build_config.APP_BUILD_ID}"
        copied_blob = crypto_box.seal_json(
            {"key": "EB21.fake.fake", "bound_machine_id": "PC-AAAA-BBBB-CCCC"},
            other_machine_secret,
            context=license_guard.LICENSE_CONTEXT,
        )
        (udir_copy / license_guard.LICENSE_FILENAME).write_bytes(copied_blob)

        anchor_copy = self.tmp_dir / "os_anchor_copy" / ".anchor.dat"
        with mock.patch.object(license_guard, "_get_os_anchor_path", return_value=anchor_copy):
            g_copy = license_guard.LicenseGuard(udir_copy, protected_mode=True, secret=secret)
            self.assertFalse(g_copy.is_authorized())
            self.assertEqual(g_copy.get_status()["reasonCode"], "COPIED_OR_TAMPERED")

    def test_assets_eb2_ram_only_vault_30_exams(self) -> None:
        self.assertEqual(asset_vault.VAULT_FILENAME, "assets.eb2")
        vault_secret = "VAULT-TEST-SECRET-2026"
        vault_path = self.tmp_dir / asset_vault.VAULT_FILENAME
        file_count, enc_size, packed_paths = asset_vault.pack_assets_to_vault(
            PROJECT_ROOT, vault_path, secret=vault_secret
        )
        self.assertGreaterEqual(file_count, 34)  # 30 exams + analysis + 3 web files
        self.assertGreater(enc_size, 10000)
        self.assertIn("web/index.html", packed_paths)
        self.assertIn("data/past_exam_analysis.json", packed_paths)
        self.assertIn("data/exams/exam_01.json", packed_paths)
        self.assertIn("data/exams/exam_30.json", packed_paths)
        self.assertFalse(any(p.startswith(("user_data/", "admin_tools/", "tests/", "docs/")) for p in packed_paths))

        with self.assertRaises(ValueError):
            asset_vault.AssetVault(vault_path, secret="WRONG-VAULT-SECRET")

        vault = asset_vault.AssetVault(vault_path, secret=vault_secret)
        self.assertTrue(vault.loaded)
        exam_loader.set_asset_vault(vault)
        try:
            nonexistent_dir = self.tmp_dir / "does_not_exist_on_disk"
            ram_exams = exam_loader.load_all_exams(data_dir=nonexistent_dir, force_reload=True)
            self.assertEqual(len(ram_exams), 30)
            self.assertEqual([e["exam_number"] for e in ram_exams], list(range(1, 31)))
            ram_analysis = exam_loader.get_analysis(data_dir=nonexistent_dir, force_reload=True)
            self.assertTrue(ram_analysis.get("available"))
        finally:
            exam_loader.set_asset_vault(None)

    def test_protected_mode_http_403_gating(self) -> None:
        udir = self.tmp_dir / "ud_http_protected"
        anchor_http = self.tmp_dir / "os_anchor_http" / ".anchor.dat"

        orig_user_data = studio_app.USER_DATA_DIR
        orig_progress = studio_app.PROGRESS_FILE
        orig_tts_cache = studio_app.TTS_CACHE_DIR
        orig_vault = studio_app.ASSET_VAULT
        orig_guard = studio_app.LICENSE_GUARD
        orig_protected = studio_app.PROTECTED_MODE

        server = None
        thread = None
        try:
            studio_app.USER_DATA_DIR = udir
            studio_app.PROGRESS_FILE = udir / "progress.json"
            studio_app.TTS_CACHE_DIR = udir / "tts_cache"
            studio_app.ASSET_VAULT = None
            exam_loader.set_asset_vault(None)

            with mock.patch.object(license_guard, "_get_os_anchor_path", return_value=anchor_http):
                studio_app.init_runtime(protected_override=True)
                server = studio_app._StudioHTTPServer(("127.0.0.1", 0), studio_app.MockStudioHandler)
                port = server.server_address[1]
                base_url = f"http://127.0.0.1:{port}"
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()

                code, _, body = _http_request(base_url, "/api/bootstrap")
                self.assertEqual(code, 200)
                boot = json.loads(body.decode("utf-8"))
                self.assertTrue(boot.get("locked"))
                self.assertEqual(boot.get("exams"), [])

                for locked_get in (
                    "/api/exams/exam_01",
                    "/api/analysis",
                    "/api/vocab",
                    "/api/export/docx/exam_01",
                    "/api/export/docx-all",
                    "/api/tts/listening-full/exam_01",
                    "/api/license/log",
                ):
                    code, _, _ = _http_request(base_url, locked_get)
                    self.assertEqual(code, 403, f"Protected locked GET {locked_get} must return 403")

                for locked_post in ("/api/license/issue", "/api/license/verify", "/api/license/rotate-secret"):
                    code, _, _ = _http_request(base_url, locked_post, method="POST", json_body={"licensee": "X"})
                    self.assertEqual(code, 403, f"Protected POST {locked_post} must return 403")

                # Activate valid EB21 key -> exams unlock (200), but exports & key-issuer STAY 403
                valid_key, _ = license_guard.create_license_key(
                    licensee="Authorized Student", expires_at="2099-12-31"
                )
                code, _, body = _http_request(
                    base_url, "/api/license/activate", method="POST", json_body={"key": valid_key}
                )
                self.assertEqual(code, 200, body.decode("utf-8"))
                act = json.loads(body.decode("utf-8"))
                self.assertTrue(act["ok"])
                self.assertTrue(act["license"]["authorized"])

                code, _, _ = _http_request(base_url, "/api/exams/exam_01")
                self.assertEqual(code, 200, "Authorized protected mode should serve exam_01")

                for still_blocked in (
                    "/api/export/docx/exam_01",
                    "/api/export/docx-all",
                    "/api/tts/listening-full/exam_01",
                ):
                    code, _, _ = _http_request(base_url, still_blocked)
                    self.assertEqual(code, 403, f"Redistribution endpoint {still_blocked} must remain 403")

                code, _, _ = _http_request(
                    base_url, "/api/license/issue", method="POST", json_body={"licensee": "Blocked"}
                )
                self.assertEqual(code, 403, "Key issuer must remain 403 in protected mode")
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
            if thread is not None:
                thread.join(timeout=3)
            studio_app.USER_DATA_DIR = orig_user_data
            studio_app.PROGRESS_FILE = orig_progress
            studio_app.TTS_CACHE_DIR = orig_tts_cache
            studio_app.ASSET_VAULT = orig_vault
            studio_app.LICENSE_GUARD = orig_guard
            studio_app.PROTECTED_MODE = orig_protected
            exam_loader.set_asset_vault(orig_vault)

    def test_all_5_bat_files_ascii_crlf_and_py_cmd(self) -> None:
        for name in _EXPECTED_BAT_FILES:
            bat_path = PROJECT_ROOT / name
            self.assertTrue(bat_path.exists(), f"Missing .bat file: {name}")
            raw = bat_path.read_bytes()
            non_ascii = [b for b in raw if b > 127]
            self.assertEqual(non_ascii, [], f"{name} must be 100% pure ASCII")
            self.assertIn(b"\r\n", raw, f"{name} must use CRLF line endings")
            bare_lf = raw.count(b"\n") - raw.count(b"\r\n")
            self.assertEqual(bare_lf, 0, f"{name} has {bare_lf} bare LF line endings (must be strictly CRLF)")
            self.assertIn(b"%PY_CMD%", raw, f"{name} must invoke Python via %PY_CMD%")


# ===========================================================================
# 6. Live HTTP Server Integration Test (Dev Mode, Isolated Temp user_data)
# ===========================================================================

class TestLiveHTTPServerDevMode(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.udir = self.tmp_dir / "user_data"
        self.anchor_file = self.tmp_dir / "os_anchor_dev" / ".anchor.dat"

        self._orig_user_data = studio_app.USER_DATA_DIR
        self._orig_progress = studio_app.PROGRESS_FILE
        self._orig_tts_cache = studio_app.TTS_CACHE_DIR
        self._orig_vault = studio_app.ASSET_VAULT
        self._orig_guard = studio_app.LICENSE_GUARD
        self._orig_protected = studio_app.PROTECTED_MODE

        self._anchor_patcher = mock.patch.object(
            license_guard, "_get_os_anchor_path", return_value=self.anchor_file
        )
        self._anchor_patcher.start()

        studio_app.USER_DATA_DIR = self.udir
        studio_app.PROGRESS_FILE = self.udir / "progress.json"
        studio_app.TTS_CACHE_DIR = self.udir / "tts_cache"
        studio_app.ASSET_VAULT = None
        exam_loader.set_asset_vault(None)
        studio_app.init_runtime(protected_override=False)

        self.server = studio_app._StudioHTTPServer(("127.0.0.1", 0), studio_app.MockStudioHandler)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        studio_app.USER_DATA_DIR = self._orig_user_data
        studio_app.PROGRESS_FILE = self._orig_progress
        studio_app.TTS_CACHE_DIR = self._orig_tts_cache
        studio_app.ASSET_VAULT = self._orig_vault
        studio_app.LICENSE_GUARD = self._orig_guard
        studio_app.PROTECTED_MODE = self._orig_protected
        exam_loader.set_asset_vault(self._orig_vault)
        self._anchor_patcher.stop()
        self._tmp.cleanup()

    def test_full_dev_mode_http_flow(self) -> None:
        self.assertEqual(studio_app.DEFAULT_PORT, 8795)

        # 0) Health & Info endpoints
        code, _, body = _http_request(self.base_url, "/api/health")
        self.assertEqual(code, 200)
        health = json.loads(body.decode("utf-8"))
        self.assertTrue(health["ok"])
        self.assertEqual(health["port"], 8795)

        code, _, body = _http_request(self.base_url, "/api/info")
        self.assertEqual(code, 200)
        info = json.loads(body.decode("utf-8"))
        self.assertEqual(info["app"]["max_total_score"], 2250)
        self.assertEqual(info["app"]["target_pass_score"], 1792)

        # 1) Static UI files
        code, _, body = _http_request(self.base_url, "/")
        self.assertEqual(code, 200)
        html = body.decode("utf-8")
        self.assertIn("大学中級レベル英語 一次模擬試験スタジオ", html)

        for static_path in ("/styles.css", "/app.js"):
            code, _, body = _http_request(self.base_url, static_path)
            self.assertEqual(code, 200, f"Static asset {static_path} failed")
            self.assertGreater(len(body), 500)

        # 2) Bootstrap
        code, _, body = _http_request(self.base_url, "/api/bootstrap")
        self.assertEqual(code, 200)
        boot = json.loads(body.decode("utf-8"))
        self.assertTrue(boot["ok"])
        self.assertEqual(len(boot["exams"]), 30)
        self.assertEqual(boot["app"]["target_pass_score"], 1792)
        self.assertEqual(boot["app"]["max_total_score"], 2250)
        self.assertEqual(boot["app"]["max_skill_score"], 750)
        self.assertFalse(boot["app"]["protected_mode"])
        self.assertEqual(len(boot["app"]["docx_fonts"]), 3)

        # 3) Fetch exams list, single exam, analysis, vocab, progress, tts status
        code, _, body = _http_request(self.base_url, "/api/exams")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body.decode("utf-8"))["total"], 30)

        code, _, body = _http_request(self.base_url, "/api/exams/exam_01")
        self.assertEqual(code, 200)
        exam_resp = json.loads(body.decode("utf-8"))
        self.assertEqual(exam_resp["exam"]["exam_id"], "exam_01")

        code, _, body = _http_request(self.base_url, "/api/analysis")
        self.assertEqual(code, 200)
        ana = json.loads(body.decode("utf-8"))
        self.assertEqual({s["session"] for s in ana["sessions"]}, {"2026-2", "2026-1", "2025-3"})

        code, _, body = _http_request(self.base_url, "/api/vocab")
        self.assertEqual(code, 200)
        vocab_resp = json.loads(body.decode("utf-8"))
        self.assertGreaterEqual(vocab_resp["total"], 1500)
        first_vocab_id = vocab_resp["deck"][0]["id"]

        code, _, body = _http_request(self.base_url, "/api/progress")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body.decode("utf-8"))["ok"])

        code, _, body = _http_request(self.base_url, "/api/tts/status")
        self.assertEqual(code, 200)
        tts_resp = json.loads(body.decode("utf-8"))
        self.assertEqual(len(tts_resp["ja_voices"]), 7)
        self.assertEqual(len(tts_resp["en_voices"]), 10)

        # 4) Update settings
        code, _, body = _http_request(
            self.base_url,
            "/api/settings",
            method="POST",
            json_body={
                "student_name": "テスト花子",
                "theme": "dark",
                "docx_font": "ud_kyokasho",
                "speech_rate": 0.9,
            },
        )
        self.assertEqual(code, 200)
        s_resp = json.loads(body.decode("utf-8"))
        self.assertEqual(s_resp["settings"]["student_name"], "テスト花子")
        self.assertEqual(s_resp["settings"]["docx_font"], "ud_kyokasho")

        # 5) Save draft session & verify persistence
        code, _, body = _http_request(
            self.base_url,
            "/api/save-session",
            method="POST",
            json_body={
                "exam_id": "exam_01",
                "mode": "exam",
                "reading": {"1": 1, "2": 2},
                "listening": {"1": 1},
                "writing": {"summary": "Draft summary text", "essay": "Draft essay text"},
                "current_section": "part1",
            },
        )
        self.assertEqual(code, 200)
        code, _, body = _http_request(self.base_url, "/api/exams/exam_01")
        self.assertEqual(json.loads(body.decode("utf-8"))["session"]["writing"]["summary"], "Draft summary text")

        # 6) Real-time writing analyzer endpoints (/api/grade-writing & /api/writing/diagnose)
        summary_model = exam_resp["exam"]["writing"]["summary"]["model_answer"]
        essay_model = exam_resp["exam"]["writing"]["essay"]["model_answer_agree"]
        code, _, body = _http_request(
            self.base_url,
            "/api/grade-writing",
            method="POST",
            json_body={"exam_id": "exam_01", "task": "summary", "text": summary_model},
        )
        self.assertEqual(code, 200)
        gw = json.loads(body.decode("utf-8"))
        self.assertEqual(gw["analysis"]["word_limit"], {"min": 60, "max": 70})

        code, _, body = _http_request(
            self.base_url,
            "/api/writing/diagnose",
            method="POST",
            json_body={"exam_id": "exam_01", "task": "essay", "text": essay_model},
        )
        self.assertEqual(code, 200)
        wd = json.loads(body.decode("utf-8"))
        self.assertTrue(wd["analysis"]["has_4_paragraphs"])

        # 7) Full exam grading -> populates 58 mistakes (60 total - 2 correct) & clears draft session
        code, _, body = _http_request(
            self.base_url,
            "/api/grade",
            method="POST",
            json_body={
                "exam_id": "exam_01",
                "reading_answers": {"1": exam_resp["exam"]["reading"]["part1"][0]["answer"]},
                "listening_answers": {"1": exam_resp["exam"]["listening"]["part1"][0]["answer"]},
                "writing_summary": summary_model,
                "writing_essay": essay_model,
            },
        )
        self.assertEqual(code, 200)
        graded = json.loads(body.decode("utf-8"))
        self.assertTrue(graded["ok"])
        self.assertEqual(graded["result"]["reading"]["correct"], 1)
        self.assertEqual(graded["result"]["listening"]["correct"], 1)
        self.assertEqual(graded["result"]["mistake_count"], 58)

        # Resolve one mistake
        code, _, body = _http_request(self.base_url, "/api/mistakes")
        self.assertEqual(code, 200)
        mistakes_data = json.loads(body.decode("utf-8"))
        self.assertEqual(mistakes_data["unresolved"], 58)
        target_mid = mistakes_data["mistakes"][0]["mistake_id"]

        code, _, body = _http_request(
            self.base_url,
            "/api/mistakes/resolve",
            method="POST",
            json_body={"mistake_id": target_mid, "resolved": True},
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body.decode("utf-8"))["kpi"]["unresolved_mistakes_count"], 57)

        # 8) Vocab progress update
        code, _, body = _http_request(
            self.base_url,
            "/api/vocab/progress",
            method="POST",
            json_body={"vocab_id": first_vocab_id, "status": "mastered", "correct": True},
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body.decode("utf-8"))["kpi"]["mastered_vocab_count"], 1)

        # 9) Single DOCX export & 30-file batch ZIP export
        code, headers, body = _http_request(
            self.base_url, "/api/export/docx/exam_01?type=question&font=ud_kyokasho&orientation=portrait"
        )
        self.assertEqual(code, 200)
        self.assertIn("wordprocessingml.document", headers.get("Content-Type", ""))
        _validate_docx_bytes(
            body, expected_w=16838, expected_h=23811, expected_font="UD デジタル 教科書体 NK-R"
        )

        code, headers, body = _http_request(self.base_url, "/api/export/docx-all?type=sheet")
        self.assertEqual(code, 200)
        self.assertIn("application/zip", headers.get("Content-Type", ""))
        with zipfile.ZipFile(io.BytesIO(body), "r") as zf:
            self.assertEqual(len(zf.namelist()), 30)


if __name__ == "__main__":
    unittest.main(verbosity=2)
