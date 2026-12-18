"""
English B2-C1 Mock Studio — Pure-Python OOXML (.docx) A3 2-Column 2-Page Auto-Fit Exporter
==========================================================================================
- Zero external dependencies (Python 3.10+ stdlib `zipfile` + clean WordprocessingML XML).
- Generates Microsoft Word & LibreOffice compatible `.docx` files on A3 paper with 2-column layout:
  * `orientation="portrait"` (default): A3縦 297×420 mm (16838×23811 twips)
  * `orientation="landscape"`: A3横 420×297 mm (23811×16838 twips)
  * 2-column layout: `<w:cols w:num="2" w:space="425" w:sep="1"/>`
- Universal Design (UD) fonts applied across styles (`docDefaults`, `Normal`) AND every run:
  * `biz_udpgothic` (default): `BIZ UDPGothic`
  * `ud_kyokasho`: `UD デジタル 教科書体 NK-R`
  * `biz_udgothic`: `BIZ UDGothic`
- Auto-Fit 2-Page Sizing Algorithm:
  * Measures actual character widths (CJK wide vs Latin proportional) and line wrapping across
    4 columns (2 pages × 2 columns), selecting the largest readable font size (8.5pt → 5.0pt)
    that fits the ENTIRE mock exam cleanly in 2 pages (= 1 duplex A3 sheet!).
- Export Types:
  * `type="question"`: Complete Exam Booklet (Reading 1–31, Writing 4–5 [60–70w / 120–150w + 4 POINTS],
    Listening Part 1 [1–12], Part 2 [Passages A–F, 13–24], Part 3 [Real-Life 25–29 with printed Situation & Question])
  * `type="answer"`: Answer Summary Table + Full Explanations, Translations, Models & Listening Scripts
  * `type="sheet"`: Printable 1-page A3 Mark Sheet (R 1–31 + L 1–29 bubbles + Summary 60–70w & Essay 120–150w Boxes + Score Box 2250/1792)
- Batch export: `export_all_exams_zip(...)` -> ZIP bytes containing all mock exam `.docx` files.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import io
import math
import re
from typing import Any
from xml.sax.saxutils import escape as _xml_escape
import zipfile

# ---------------------------------------------------------------------------
# Constants: Paper Geometry & UD Font Catalog
# ---------------------------------------------------------------------------

A3_PORTRAIT_W = 16838   # 297 mm in twips
A3_PORTRAIT_H = 23811   # 420 mm in twips
A3_LANDSCAPE_W = 23811  # 420 mm in twips
A3_LANDSCAPE_H = 16838  # 297 mm in twips
COL_SPACE_TWIPS = 425   # ~7.5 mm gutter between the 2 columns

DEFAULT_FONT_KEY = "biz_udpgothic"
DEFAULT_ORIENTATION = "portrait"

UD_FONT_CATALOG: dict[str, dict[str, str]] = {
    "biz_udpgothic": {
        "key": "biz_udpgothic",
        "name": "BIZ UDPGothic",
        "label": "BIZ UDPゴシック（標準・UDプロポーショナル）",
    },
    "ud_kyokasho": {
        "key": "ud_kyokasho",
        "name": "UD デジタル 教科書体 NK-R",
        "label": "UD デジタル 教科書体 NK-R（学習・教科書向け）",
    },
    "biz_udgothic": {
        "key": "biz_udgothic",
        "name": "BIZ UDGothic",
        "label": "BIZ UDゴシック（等幅・整列重視）",
    },
}

_RE_INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class LayoutProfile:
    body_pt: float
    line_pt: float
    heading_pt: float
    heading_line_pt: float
    margin_tb_twips: int
    margin_lr_twips: int
    space_after_pt: float
    q_gap_pt: float
    writing_lines_summary: int
    writing_lines_essay: int


# Candidate profiles ordered from largest (most spacious) to most compact
_QUESTION_PROFILES: tuple[LayoutProfile, ...] = (
    LayoutProfile(8.5, 10.4, 9.5, 11.8, 567, 567, 2.2, 2.8, 7, 12),
    LayoutProfile(8.0, 9.7,  9.0, 11.0, 510, 540, 1.8, 2.4, 7, 11),
    LayoutProfile(7.5, 9.0,  8.5, 10.4, 480, 510, 1.5, 2.0, 6, 10),
    LayoutProfile(7.0, 8.4,  8.0, 9.8,  454, 480, 1.2, 1.6, 6, 10),
    LayoutProfile(6.5, 7.8,  7.5, 9.2,  454, 454, 1.0, 1.3, 5, 9),
    LayoutProfile(6.0, 7.2,  7.0, 8.6,  425, 454, 0.8, 1.0, 5, 8),
    LayoutProfile(5.5, 6.6,  6.5, 8.0,  397, 425, 0.5, 0.8, 4, 7),
    LayoutProfile(5.0, 6.0,  6.0, 7.4,  369, 397, 0.4, 0.6, 4, 6),
)

_ANSWER_PROFILES: tuple[LayoutProfile, ...] = (
    LayoutProfile(7.5, 9.0,  8.5, 10.4, 480, 510, 1.4, 1.8, 0, 0),
    LayoutProfile(7.0, 8.4,  8.0, 9.8,  454, 480, 1.1, 1.5, 0, 0),
    LayoutProfile(6.5, 7.8,  7.5, 9.0,  454, 454, 0.9, 1.2, 0, 0),
    LayoutProfile(6.0, 7.2,  7.0, 8.4,  425, 454, 0.7, 0.9, 0, 0),
)


# ---------------------------------------------------------------------------
# Public Catalog Helpers
# ---------------------------------------------------------------------------

def get_font_catalog() -> list[dict[str, str]]:
    """Return available UD font presets for Word `.docx` export."""
    return [dict(v) for v in UD_FONT_CATALOG.values()]


def resolve_ud_font_name(font_key: str | None) -> str:
    key = str(font_key or DEFAULT_FONT_KEY).strip()
    if key in UD_FONT_CATALOG:
        return UD_FONT_CATALOG[key]["name"]
    low = key.lower()
    if "kyokasho" in low or "教科書" in key:
        return UD_FONT_CATALOG["ud_kyokasho"]["name"]
    if "udgothic" in low and "udp" not in low:
        return UD_FONT_CATALOG["biz_udgothic"]["name"]
    return UD_FONT_CATALOG[DEFAULT_FONT_KEY]["name"]


def _resolve_orientation(orientation: str | None) -> tuple[str, int, int]:
    ori = str(orientation or DEFAULT_ORIENTATION).strip().lower()
    if ori == "landscape":
        return "landscape", A3_LANDSCAPE_W, A3_LANDSCAPE_H
    return "portrait", A3_PORTRAIT_W, A3_PORTRAIT_H


# ---------------------------------------------------------------------------
# Low-level XML Builders
# ---------------------------------------------------------------------------

def _x(text: Any) -> str:
    cleaned = _RE_INVALID_XML_CHARS.sub("", str(text if text is not None else ""))
    return _xml_escape(cleaned, {'"': "&quot;", "'": "&apos;"})


def _pt_to_halfpt(pt: float) -> int:
    return max(8, int(round(pt * 2)))


def _pt_to_twips(pt: float) -> int:
    return max(0, int(round(pt * 20)))


def _rfonts_xml(font_name: str) -> str:
    ef = _x(font_name)
    return f'<w:rFonts w:ascii="{ef}" w:hAnsi="{ef}" w:eastAsia="{ef}" w:cs="{ef}"/>'


def _run_xml(
    text: str,
    font_name: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    color: str | None = None,
    underline: bool = False,
    shading: str | None = None,
) -> str:
    sz = _pt_to_halfpt(size_pt)
    rpr_parts = [_rfonts_xml(font_name)]
    if bold:
        rpr_parts.append("<w:b/><w:bCs/>")
    if italic:
        rpr_parts.append("<w:i/><w:iCs/>")
    if color:
        rpr_parts.append(f'<w:color w:val="{_x(color)}"/>')
    rpr_parts.append(f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>')
    if underline:
        rpr_parts.append('<w:u w:val="single"/>')
    if shading:
        rpr_parts.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{_x(shading)}"/>')

    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    content_parts: list[str] = []
    for idx, line in enumerate(lines):
        if idx > 0:
            content_parts.append("<w:br/>")
        content_parts.append(f'<w:t xml:space="preserve">{_x(line)}</w:t>')
    return f"<w:r><w:rPr>{''.join(rpr_parts)}</w:rPr>{''.join(content_parts)}</w:r>"


def _para_xml(
    runs_xml: str,
    line_pt: float,
    space_before_pt: float = 0.0,
    space_after_pt: float = 1.0,
    align: str | None = None,
    keep_next: bool = False,
    keep_lines: bool = False,
    page_break_before: bool = False,
    left_indent_twips: int = 0,
    hanging_twips: int = 0,
    first_line_twips: int = 0,
    shading_fill: str | None = None,
    border_bottom: tuple[str, int] | None = None,
    border_box: tuple[str, int] | None = None,
    border_left: tuple[str, int] | None = None,
) -> str:
    ppr: list[str] = []
    if keep_next:
        ppr.append("<w:keepNext/>")
    if keep_lines:
        ppr.append("<w:keepLines/>")
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")

    bdr_parts: list[str] = []
    if border_box:
        col, sz = border_box
        for side in ("top", "left", "bottom", "right"):
            bdr_parts.append(
                f'<w:{side} w:val="single" w:sz="{sz}" w:space="3" w:color="{_x(col)}"/>'
            )
    else:
        if border_left:
            col, sz = border_left
            bdr_parts.append(
                f'<w:left w:val="single" w:sz="{sz}" w:space="4" w:color="{_x(col)}"/>'
            )
        if border_bottom:
            col, sz = border_bottom
            bdr_parts.append(
                f'<w:bottom w:val="single" w:sz="{sz}" w:space="2" w:color="{_x(col)}"/>'
            )
    if bdr_parts:
        ppr.append(f"<w:pBdr>{''.join(bdr_parts)}</w:pBdr>")

    if shading_fill:
        ppr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{_x(shading_fill)}"/>')

    ppr.append(
        f'<w:spacing w:before="{_pt_to_twips(space_before_pt)}" '
        f'w:after="{_pt_to_twips(space_after_pt)}" '
        f'w:line="{_pt_to_twips(line_pt)}" w:lineRule="exact"/>'
    )

    ind_attrs: list[str] = []
    if left_indent_twips > 0:
        ind_attrs.append(f'w:left="{left_indent_twips}"')
    if hanging_twips > 0:
        ind_attrs.append(f'w:hanging="{hanging_twips}"')
    elif first_line_twips > 0:
        ind_attrs.append(f'w:firstLine="{first_line_twips}"')
    if ind_attrs:
        ppr.append(f"<w:ind {' '.join(ind_attrs)}/>")

    if align:
        ppr.append(f'<w:jc w:val="{_x(align)}"/>')

    return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{runs_xml}</w:p>"


def _section_banner_xml(title: str, subtitle: str, font_name: str, prof: LayoutProfile) -> str:
    runs = _run_xml(f"■ {title}", font_name, prof.heading_pt, bold=True, color="FFFFFF")
    if subtitle:
        runs += _run_xml(f"  {subtitle}", font_name, max(5.5, prof.body_pt - 0.5), color="E2E8F0")
    return _para_xml(
        runs,
        line_pt=prof.heading_line_pt + 1.5,
        space_before_pt=3.0,
        space_after_pt=prof.space_after_pt + 0.8,
        keep_next=True,
        shading_fill="1E3A5F",
    )


def _sub_header_xml(text: str, font_name: str, prof: LayoutProfile) -> str:
    runs = _run_xml(text, font_name, prof.body_pt + 0.5, bold=True, color="1E3A5F")
    return _para_xml(
        runs,
        line_pt=prof.line_pt + 1.0,
        space_before_pt=2.2,
        space_after_pt=prof.space_after_pt,
        keep_next=True,
        shading_fill="EDF2F7",
        border_left=("1E3A5F", 16),
    )


def _ruled_lines_xml(count: int, font_name: str, line_height_pt: float) -> str:
    parts: list[str] = []
    for _ in range(count):
        parts.append(
            _para_xml(
                _run_xml(" ", font_name, 7.0),
                line_pt=line_height_pt,
                space_before_pt=0.0,
                space_after_pt=1.0,
                border_bottom=("94A3B8", 4),
            )
        )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Visual Width & Line Estimation for Auto-Fit Algorithm
# ---------------------------------------------------------------------------

def _visual_width_pt(text: str, font_pt: float) -> float:
    """Estimate rendered width in pt distinguishing CJK wide glyphs vs Latin proportional glyphs."""
    w = 0.0
    for ch in str(text or ""):
        code = ord(ch)
        if code > 0x2E7F:
            w += 1.02 * font_pt
        elif ch in "ilIjtf.,;:'!| ":
            w += 0.34 * font_pt
        elif ch in "mwMW@#%&":
            w += 0.74 * font_pt
        else:
            w += 0.53 * font_pt
    return w


def _estimate_wrapped_lines(text: str, font_pt: float, usable_width_pt: float) -> int:
    if usable_width_pt <= 20:
        return 1
    total = 0
    for raw_line in str(text or "").split("\n"):
        if not raw_line.strip():
            total += 1
            continue
        vis = _visual_width_pt(raw_line, font_pt)
        total += max(1, int(math.ceil(vis / (usable_width_pt * 0.94))))
    return max(1, total)


def _format_choices_lines(choices: list[str], font_pt: float, col_width_pt: float) -> list[str]:
    """Smartly pack 4 choices into 1 line, 2 lines (2x2), or 4 lines depending on choice width."""
    items = [f"{i + 1} {str(c).strip()}" for i, c in enumerate(choices[:4])]
    if len(items) < 4:
        return items

    single_line = "   ".join(items)
    if _visual_width_pt(single_line, font_pt) <= col_width_pt * 0.90:
        return [single_line]

    row1 = f"{items[0]}    {items[1]}"
    row2 = f"{items[2]}    {items[3]}"
    max_row = max(_visual_width_pt(row1, font_pt), _visual_width_pt(row2, font_pt))
    if max_row <= col_width_pt * 0.90:
        return [row1, row2]

    return items


def _estimate_question_booklet_height_pt(
    exam: dict[str, Any],
    prof: LayoutProfile,
    col_width_pt: float,
) -> float:
    """Estimate total vertical height in pt across all content in the Question Booklet."""
    h = 0.0
    reading = exam.get("reading") or {}
    writing = exam.get("writing") or {}
    listening = exam.get("listening") or {}

    def add_p(text: str, font_pt: float | None = None, line_pt: float | None = None, extra: float = 0.0, indent_pt: float = 0.0) -> None:
        nonlocal h
        fpt = font_pt or prof.body_pt
        lpt = line_pt or prof.line_pt
        lines = _estimate_wrapped_lines(text, fpt, max(40.0, col_width_pt - indent_pt))
        h += lines * lpt + prof.space_after_pt + extra

    # Title block
    h += 28.0

    # Reading Part 1 (18 Qs)
    h += prof.heading_line_pt + 6.0
    for q in reading.get("part1") or []:
        add_p(f"({q.get('number')}) {q.get('prompt', '')}", extra=0.3)
        for line in _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 8.0):
            add_p(line, indent_pt=8.0)
        h += prof.q_gap_pt * 0.6

    # Reading Part 2 (2A, 2B: 6 Qs)
    h += prof.heading_line_pt + 6.0
    for passage in reading.get("part2") or []:
        h += prof.line_pt + 5.0
        for p in passage.get("paragraphs") or []:
            add_p(str(p))
        for q in passage.get("questions") or []:
            choices = q.get("choices") or []
            choice_lines = _format_choices_lines(choices, prof.body_pt, col_width_pt - 24.0)
            if choice_lines:
                add_p(f"({q.get('number')}) {choice_lines[0]}")
                for cl in choice_lines[1:]:
                    add_p(cl, indent_pt=14.0)

    # Reading Part 3 (3A: 3 Qs, 3B: 4 Qs)
    h += prof.heading_line_pt + 6.0
    for passage in reading.get("part3") or []:
        h += prof.line_pt + 5.0
        for p in passage.get("paragraphs") or []:
            add_p(str(p))
        for q in passage.get("questions") or []:
            add_p(f"({q.get('number')}) {q.get('question', '')}", extra=0.2)
            for cl in _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 8.0):
                add_p(cl, indent_pt=8.0)
            h += prof.q_gap_pt * 0.4

    # Writing Part 4 Summary (60-70w)
    summary = writing.get("summary") or {}
    if summary:
        h += prof.heading_line_pt + 6.0
        add_p(summary.get("instruction_ja", ""), font_pt=prof.body_pt - 0.3)
        for p in summary.get("source_paragraphs") or []:
            add_p(str(p), indent_pt=6.0)
        h += prof.writing_lines_summary * (prof.line_pt + 3.0) + 4.0

    # Writing Part 5 Essay (120-150w, 4 POINTS)
    essay = writing.get("essay") or {}
    if essay:
        h += prof.heading_line_pt + 6.0
        add_p(essay.get("instruction_ja", ""), font_pt=prof.body_pt - 0.3)
        add_p(f"TOPIC: {essay.get('topic', '')}", indent_pt=6.0, extra=2.0)
        add_p("POINTS: " + " / ".join(essay.get("points") or []), indent_pt=6.0, extra=2.0)
        h += prof.writing_lines_essay * (prof.line_pt + 3.0) + 4.0

    # Listening Part 1 (12 Qs)
    lp1 = listening.get("part1") or []
    if lp1:
        h += prof.heading_line_pt + 6.0
        for item in lp1:
            clines = _format_choices_lines(item.get("choices") or [], prof.body_pt, col_width_pt - 22.0)
            add_p(f"No.{item.get('number')}  {clines[0]}" if clines else f"No.{item.get('number')}")
            for cl in clines[1:]:
                add_p(cl, indent_pt=18.0)
            h += prof.q_gap_pt * 0.3

    # Listening Part 2 (Passages A-F x 2 Qs = 12 Qs)
    lp2 = listening.get("part2") or []
    if lp2:
        h += prof.heading_line_pt + 6.0
        for psg in lp2:
            h += prof.line_pt + 3.0
            qs = psg.get("questions") if isinstance(psg.get("questions"), list) else [psg]
            for q in qs:
                clines = _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 22.0)
                add_p(f"No.{q.get('number')}  {clines[0]}" if clines else f"No.{q.get('number')}")
                for cl in clines[1:]:
                    add_p(cl, indent_pt=18.0)
                h += prof.q_gap_pt * 0.25

    # Listening Part 3 (5 Real-Life items: Situation + Question + 4 choices)
    lp3 = listening.get("part3") or []
    if lp3:
        h += prof.heading_line_pt + 6.0
        for item in lp3:
            add_p(f"No.{item.get('number')} Situation: {item.get('situation', '')}", extra=0.5)
            add_p(f"Question: {item.get('question', '')}", indent_pt=6.0)
            for cl in _format_choices_lines(item.get("choices") or [], prof.body_pt, col_width_pt - 10.0):
                add_p(cl, indent_pt=10.0)
            h += prof.q_gap_pt * 0.45

    return h


def select_auto_fit_profile(
    exam: dict[str, Any],
    export_type: str = "question",
    orientation: str = DEFAULT_ORIENTATION,
) -> tuple[LayoutProfile, dict[str, Any]]:
    """
    Select the largest readable LayoutProfile that fits the exam within 2 pages (4 columns on A3)
    for `question`, or optimal compact layout for `answer`.
    """
    ori, page_w, page_h = _resolve_orientation(orientation)

    if export_type == "answer":
        prof = _ANSWER_PROFILES[2] if ori == "portrait" else _ANSWER_PROFILES[3]
        col_w_pt = ((page_w - 2 * prof.margin_lr_twips - COL_SPACE_TWIPS) / 2.0) / 20.0
        col_h_pt = (page_h - 2 * prof.margin_tb_twips) / 20.0
        return prof, {
            "orientation": ori,
            "body_pt": prof.body_pt,
            "line_pt": prof.line_pt,
            "col_width_pt": round(col_w_pt, 1),
            "col_height_pt": round(col_h_pt, 1),
            "target_pages": 2,
        }

    chosen = _QUESTION_PROFILES[-1]
    best_metrics: dict[str, Any] = {}
    for prof in _QUESTION_PROFILES:
        col_w_pt = ((page_w - 2 * prof.margin_lr_twips - COL_SPACE_TWIPS) / 2.0) / 20.0
        col_h_pt = (page_h - 2 * prof.margin_tb_twips) / 20.0
        budget_pt = col_h_pt * 4.0 * 0.90
        est_h = _estimate_question_booklet_height_pt(exam, prof, col_w_pt)
        est_pages = est_h / (col_h_pt * 2.0) if col_h_pt > 0 else 2.0
        metrics = {
            "orientation": ori,
            "body_pt": prof.body_pt,
            "line_pt": prof.line_pt,
            "col_width_pt": round(col_w_pt, 1),
            "col_height_pt": round(col_h_pt, 1),
            "estimated_height_pt": round(est_h, 1),
            "budget_2page_pt": round(budget_pt, 1),
            "estimated_pages": round(est_pages, 2),
            "fits_2_pages": est_h <= budget_pt,
        }
        chosen = prof
        best_metrics = metrics
        if est_h <= budget_pt:
            break

    return chosen, best_metrics


def estimate_exam_layout_metrics(
    exam: dict[str, Any],
    export_type: str = "question",
    orientation: str = DEFAULT_ORIENTATION,
) -> dict[str, Any]:
    """Return auto-fit layout calculation details (font size, estimated pages, column metrics)."""
    _, metrics = select_auto_fit_profile(exam, export_type=export_type, orientation=orientation)
    return metrics


# ---------------------------------------------------------------------------
# Document Body Builders: Question / Answer / Mark Sheet
# ---------------------------------------------------------------------------

def _build_question_body(
    exam: dict[str, Any],
    font_name: str,
    prof: LayoutProfile,
    col_width_pt: float,
) -> str:
    blocks: list[str] = []
    title = str(exam.get("title", "大学中級レベル英語 模擬試験"))
    theme = str(exam.get("theme_tag", ""))
    diff = str(exam.get("difficulty", "標準"))
    est_time = exam.get("estimated_time") or {}
    w_min = est_time.get("written_minutes", 90)
    l_min = est_time.get("listening_minutes", 29)

    # Top Title Banner
    blocks.append(
        _para_xml(
            _run_xml(f"{title}  【問題冊子】", font_name, prof.heading_pt + 2.0, bold=True, color="0F172A"),
            line_pt=prof.heading_line_pt + 3.0,
            space_before_pt=0.0,
            space_after_pt=1.5,
            border_bottom=("1E3A5F", 12),
        )
    )
    meta_line = f"テーマ: {theme} ／ 難易度: {diff} ／ 目安時間: 筆記{w_min}分・リスニング約{l_min}分 ／ 氏名: ________________________"
    blocks.append(
        _para_xml(
            _run_xml(meta_line, font_name, max(5.5, prof.body_pt - 0.5), color="334155"),
            line_pt=prof.line_pt,
            space_before_pt=1.0,
            space_after_pt=2.5,
        )
    )

    reading = exam.get("reading") or {}
    writing = exam.get("writing") or {}
    listening = exam.get("listening") or {}

    # ---- Reading Part 1 (1–18) ----
    part1 = reading.get("part1") or []
    if part1:
        blocks.append(
            _section_banner_xml("大問1 短文の語句空所補充（1〜18）", "最も適切なものを1〜4から選びなさい。", font_name, prof)
        )
        for q in part1:
            qnum = q.get("number", "")
            prompt = str(q.get("prompt", "")).strip()
            blocks.append(
                _para_xml(
                    _run_xml(f"({qnum}) ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                    + _run_xml(prompt, font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_before_pt=0.4,
                    space_after_pt=0.4,
                    keep_next=True,
                )
            )
            clines = _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 10.0)
            for idx, cl in enumerate(clines):
                is_last = idx == len(clines) - 1
                blocks.append(
                    _para_xml(
                        _run_xml(cl, font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_before_pt=0.0,
                        space_after_pt=prof.q_gap_pt * 0.65 if is_last else 0.2,
                        left_indent_twips=140,
                    )
                )

    # ---- Reading Part 2 (19–24: 2A & 2B) ----
    part2 = reading.get("part2") or []
    if part2:
        blocks.append(
            _section_banner_xml("大問2 長文の語句空所補充（19〜24）", "空所に入る最も適切な語句を選びなさい。", font_name, prof)
        )
        for passage in part2:
            plabel = passage.get("label", "2")
            ptitle = passage.get("title", "")
            blocks.append(_sub_header_xml(f"[{plabel}] {ptitle}", font_name, prof))
            for para in passage.get("paragraphs") or []:
                blocks.append(
                    _para_xml(
                        _run_xml(str(para).strip(), font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_before_pt=0.3,
                        space_after_pt=prof.space_after_pt,
                        first_line_twips=140,
                    )
                )
            for q in passage.get("questions") or []:
                qnum = q.get("number", "")
                clines = _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 22.0)
                if clines:
                    blocks.append(
                        _para_xml(
                            _run_xml(f"({qnum}) ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                            + _run_xml(clines[0], font_name, prof.body_pt),
                            line_pt=prof.line_pt,
                            space_before_pt=0.3,
                            space_after_pt=0.4 if len(clines) > 1 else prof.q_gap_pt * 0.5,
                            keep_next=len(clines) > 1,
                        )
                    )
                    for idx, cl in enumerate(clines[1:]):
                        is_last = idx == len(clines) - 2
                        blocks.append(
                            _para_xml(
                                _run_xml(cl, font_name, prof.body_pt),
                                line_pt=prof.line_pt,
                                space_before_pt=0.0,
                                space_after_pt=prof.q_gap_pt * 0.5 if is_last else 0.2,
                                left_indent_twips=260,
                            )
                        )

    # ---- Reading Part 3 (25–31: 3A[3] & 3B[4]) ----
    part3 = reading.get("part3") or []
    if part3:
        blocks.append(
            _section_banner_xml("大問3 長文の内容一致選択（25〜31）", "本文の内容に最も合うものを選びなさい。", font_name, prof)
        )
        for passage in part3:
            plabel = passage.get("label", "3")
            ptitle = passage.get("title", "")
            blocks.append(_sub_header_xml(f"[{plabel}] {ptitle}", font_name, prof))

            for para in passage.get("paragraphs") or []:
                blocks.append(
                    _para_xml(
                        _run_xml(str(para).strip(), font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_before_pt=0.3,
                        space_after_pt=prof.space_after_pt,
                        first_line_twips=140,
                    )
                )

            for q in passage.get("questions") or []:
                qnum = q.get("number", "")
                qtext = str(q.get("question", "")).strip()
                blocks.append(
                    _para_xml(
                        _run_xml(f"({qnum}) ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                        + _run_xml(qtext, font_name, prof.body_pt, bold=True),
                        line_pt=prof.line_pt,
                        space_before_pt=0.6,
                        space_after_pt=0.3,
                        keep_next=True,
                    )
                )
                clines = _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 10.0)
                for idx, cl in enumerate(clines):
                    is_last = idx == len(clines) - 1
                    blocks.append(
                        _para_xml(
                            _run_xml(cl, font_name, prof.body_pt),
                            line_pt=prof.line_pt,
                            space_before_pt=0.0,
                            space_after_pt=prof.q_gap_pt * 0.55 if is_last else 0.2,
                            left_indent_twips=140,
                        )
                    )

    # ---- Writing Part 4 (Summary, 60–70 words) ----
    summary = writing.get("summary") or {}
    if summary:
        blocks.append(
            _section_banner_xml("大問4 ライティング：英文要約（目安60〜70語）", "できる限り自分の言葉で要約しなさい。", font_name, prof)
        )
        instr = str(summary.get("instruction_ja") or summary.get("instruction_en") or "")
        if instr:
            blocks.append(
                _para_xml(
                    _run_xml(instr, font_name, max(5.0, prof.body_pt - 0.3), color="334155"),
                    line_pt=prof.line_pt,
                    space_before_pt=0.4,
                    space_after_pt=1.0,
                )
            )
        src_paras = summary.get("source_paragraphs") or []
        if src_paras:
            combined_src = "\n".join(str(p).strip() for p in src_paras)
            blocks.append(
                _para_xml(
                    _run_xml(combined_src, font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_before_pt=0.5,
                    space_after_pt=1.5,
                    shading_fill="F8FAFC",
                    border_box=("94A3B8", 4),
                )
            )
        blocks.append(_ruled_lines_xml(prof.writing_lines_summary, font_name, prof.line_pt + 2.5))

    # ---- Writing Part 5 (Opinion Essay, 120–150 words, 4 POINTS pick 2) ----
    essay = writing.get("essay") or {}
    if essay:
        blocks.append(
            _section_banner_xml("大問5 ライティング：意見論述（目安120〜150語）", "4つのPOINTSから2つを使い、序論・本論・結論で構成しなさい。", font_name, prof)
        )
        instr = str(essay.get("instruction_ja") or essay.get("instruction_en") or "")
        if instr:
            blocks.append(
                _para_xml(
                    _run_xml(instr, font_name, max(5.0, prof.body_pt - 0.3), color="334155"),
                    line_pt=prof.line_pt,
                    space_before_pt=0.4,
                    space_after_pt=1.0,
                )
            )
        topic = str(essay.get("topic", "")).strip()
        pts = "  /  ".join(str(p) for p in (essay.get("points") or []))
        box_runs = (
            _run_xml("TOPIC: ", font_name, prof.body_pt, bold=True, color="1E3A5F")
            + _run_xml(topic + "\n", font_name, prof.body_pt, bold=True)
            + _run_xml("POINTS (Use TWO): ", font_name, prof.body_pt, bold=True, color="1E3A5F")
            + _run_xml(pts, font_name, prof.body_pt)
        )
        blocks.append(
            _para_xml(
                box_runs,
                line_pt=prof.line_pt,
                space_before_pt=0.5,
                space_after_pt=1.5,
                shading_fill="F8FAFC",
                border_box=("94A3B8", 4),
            )
        )
        blocks.append(_ruled_lines_xml(prof.writing_lines_essay, font_name, prof.line_pt + 2.5))

    # ---- Listening Part 1 (No.1–12 Dialogues) ----
    lp1 = listening.get("part1") or []
    if lp1:
        blocks.append(
            _section_banner_xml("リスニング 第1部（No.1〜12）", "対話と質問を聞いて1〜4から選びなさい。", font_name, prof)
        )
        for item in lp1:
            qnum = item.get("number", "")
            clines = _format_choices_lines(item.get("choices") or [], prof.body_pt, col_width_pt - 24.0)
            if clines:
                blocks.append(
                    _para_xml(
                        _run_xml(f"No.{qnum} ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                        + _run_xml(clines[0], font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_before_pt=0.3,
                        space_after_pt=0.2 if len(clines) > 1 else prof.q_gap_pt * 0.45,
                        keep_next=len(clines) > 1,
                    )
                )
                for idx, cl in enumerate(clines[1:]):
                    is_last = idx == len(clines) - 2
                    blocks.append(
                        _para_xml(
                            _run_xml(cl, font_name, prof.body_pt),
                            line_pt=prof.line_pt,
                            space_before_pt=0.0,
                            space_after_pt=prof.q_gap_pt * 0.45 if is_last else 0.15,
                            left_indent_twips=300,
                        )
                    )

    # ---- Listening Part 2 (Passages A–F, No.13–24, 2 Qs each) ----
    lp2 = listening.get("part2") or []
    if lp2:
        blocks.append(
            _section_banner_xml("リスニング 第2部（No.13〜24：パッセージ A〜F・各2問）", "パッセージと2つの質問を聞いて1〜4から選びなさい。", font_name, prof)
        )
        for psg in lp2:
            if not isinstance(psg, dict):
                continue
            plabel = str(psg.get("label", ""))
            qs = psg.get("questions") if isinstance(psg.get("questions"), list) else [psg]
            qnums = [str(q.get("number", "")) for q in qs if isinstance(q, dict)]
            qrange = f"No.{qnums[0]}–{qnums[-1]}" if len(qnums) >= 2 else (f"No.{qnums[0]}" if qnums else "")
            if plabel:
                blocks.append(_sub_header_xml(f"[Passage {plabel}] ({qrange})", font_name, prof))
            for q in qs:
                if not isinstance(q, dict):
                    continue
                qnum = q.get("number", "")
                clines = _format_choices_lines(q.get("choices") or [], prof.body_pt, col_width_pt - 24.0)
                if clines:
                    blocks.append(
                        _para_xml(
                            _run_xml(f"No.{qnum} ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                            + _run_xml(clines[0], font_name, prof.body_pt),
                            line_pt=prof.line_pt,
                            space_before_pt=0.25,
                            space_after_pt=0.2 if len(clines) > 1 else prof.q_gap_pt * 0.4,
                            keep_next=len(clines) > 1,
                        )
                    )
                    for idx, cl in enumerate(clines[1:]):
                        is_last = idx == len(clines) - 2
                        blocks.append(
                            _para_xml(
                                _run_xml(cl, font_name, prof.body_pt),
                                line_pt=prof.line_pt,
                                space_before_pt=0.0,
                                space_after_pt=prof.q_gap_pt * 0.4 if is_last else 0.15,
                                left_indent_twips=300,
                            )
                        )

    # ---- Listening Part 3 (No.25–29 Real-Life: Printed Situation + Question + 4 Choices) ----
    lp3 = listening.get("part3") or []
    if lp3:
        blocks.append(
            _section_banner_xml("リスニング 第3部（No.25〜29：Real-Life 形式）", "状況（Situation）と質問を読み、放送を聞いて1〜4から選びなさい。", font_name, prof)
        )
        for item in lp3:
            if not isinstance(item, dict):
                continue
            qnum = item.get("number", "")
            situation = str(item.get("situation", "")).strip()
            question = str(item.get("question", "")).strip()
            sit_runs = (
                _run_xml(f"No.{qnum}  Situation: ", font_name, prof.body_pt, bold=True, color="0F766E")
                + _run_xml(situation + "\n", font_name, prof.body_pt)
                + _run_xml("Question: ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(question, font_name, prof.body_pt, bold=True)
            )
            blocks.append(
                _para_xml(
                    sit_runs,
                    line_pt=prof.line_pt,
                    space_before_pt=0.6,
                    space_after_pt=0.4,
                    keep_next=True,
                    shading_fill="F0FDFA",
                    border_box=("99F6E4", 4),
                )
            )
            clines = _format_choices_lines(item.get("choices") or [], prof.body_pt, col_width_pt - 12.0)
            for idx, cl in enumerate(clines):
                is_last = idx == len(clines) - 1
                blocks.append(
                    _para_xml(
                        _run_xml(cl, font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_before_pt=0.0,
                        space_after_pt=prof.q_gap_pt * 0.6 if is_last else 0.15,
                        left_indent_twips=160,
                    )
                )

    return "".join(blocks)


def _simple_grid_table_xml(
    rows: list[list[str]],
    col_widths_twips: list[int],
    font_name: str,
    font_pt: float,
    header_row: bool = True,
    center_cols: set[int] | None = None,
) -> str:
    center_set = center_cols or set()
    total_w = sum(col_widths_twips)
    grid_cols = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths_twips)

    tr_xmls: list[str] = []
    for r_idx, row in enumerate(rows):
        is_hdr = header_row and r_idx == 0
        tcs: list[str] = []
        for c_idx, cell_text in enumerate(row):
            w = col_widths_twips[c_idx] if c_idx < len(col_widths_twips) else col_widths_twips[-1]
            fill = "1E3A5F" if is_hdr else ("F8FAFC" if r_idx % 2 == 0 else "FFFFFF")
            txt_color = "FFFFFF" if is_hdr else "0F172A"
            align = "center" if (is_hdr or c_idx in center_set) else "left"
            p = _para_xml(
                _run_xml(cell_text, font_name, font_pt, bold=is_hdr, color=txt_color),
                line_pt=font_pt * 1.25,
                space_before_pt=0.5,
                space_after_pt=0.5,
                align=align,
            )
            tcs.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>'
                f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>'
                f'<w:vAlign w:val="center"/></w:tcPr>{p}</w:tc>'
            )
        tr_xmls.append(f"<w:tr>{''.join(tcs)}</w:tr>")

    return (
        f"<w:tbl>"
        f'<w:tblPr><w:tblW w:w="{total_w}" w:type="dxa"/>'
        f"<w:tblBorders>"
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f"</w:tblBorders>"
        f'<w:tblLayout w:type="fixed"/>'
        f'<w:tblCellMar><w:top w:w="25" w:type="dxa"/><w:bottom w:w="25" w:type="dxa"/>'
        f'<w:left w:w="50" w:type="dxa"/><w:right w:w="50" w:type="dxa"/></w:tblCellMar>'
        f"</w:tblPr>"
        f"<w:tblGrid>{grid_cols}</w:tblGrid>"
        f"{''.join(tr_xmls)}"
        f"</w:tbl>"
    )


def _build_answer_body(
    exam: dict[str, Any],
    font_name: str,
    prof: LayoutProfile,
    col_width_twips: int,
) -> str:
    blocks: list[str] = []
    title = str(exam.get("title", "大学中級レベル英語 模擬試験"))
    reading = exam.get("reading") or {}
    writing = exam.get("writing") or {}
    listening = exam.get("listening") or {}

    blocks.append(
        _para_xml(
            _run_xml(f"{title}  【解答・詳細解説・リスニング原稿】", font_name, prof.heading_pt + 1.5, bold=True, color="0F172A"),
            line_pt=prof.heading_line_pt + 2.5,
            space_before_pt=0.0,
            space_after_pt=2.0,
            border_bottom=("1E3A5F", 12),
        )
    )

    # Compact Answer Summary Table (Reading 1–31 & Listening 1–29)
    r_answers: list[tuple[int, int]] = []
    for q in reading.get("part1") or []:
        r_answers.append((int(q.get("number", 0)), int(q.get("answer", 0))))
    for p in reading.get("part2") or []:
        for q in p.get("questions") or []:
            r_answers.append((int(q.get("number", 0)), int(q.get("answer", 0))))
    for p in reading.get("part3") or []:
        for q in p.get("questions") or []:
            r_answers.append((int(q.get("number", 0)), int(q.get("answer", 0))))

    l_answers: list[tuple[int, int]] = []
    for item in listening.get("part1") or []:
        l_answers.append((int(item.get("number", 0)), int(item.get("answer", 0))))
    for psg in listening.get("part2") or []:
        qs = psg.get("questions") if isinstance(psg.get("questions"), list) else [psg]
        for q in qs:
            l_answers.append((int(q.get("number", 0)), int(q.get("answer", 0))))
    for item in listening.get("part3") or []:
        l_answers.append((int(item.get("number", 0)), int(item.get("answer", 0))))

    def _chunk_ans_str(pairs: list[tuple[int, int]], start: int, end: int) -> str:
        return "  ".join(f"({n}){a}" for n, a in pairs if start <= n <= end)

    blocks.append(_section_banner_xml("正答一覧（リーディング31問・リスニング29問）", "", font_name, prof))
    summary_rows = [
        ["セクション", "正答"],
        ["R 大問1 (1-18)", _chunk_ans_str(r_answers, 1, 18)],
        ["R 大問2 (19-24)", _chunk_ans_str(r_answers, 19, 24)],
        ["R 大問3 (25-31)", _chunk_ans_str(r_answers, 25, 31)],
        ["L 第1部 (1-12)", _chunk_ans_str(l_answers, 1, 12)],
        ["L 第2部 (13-24)", _chunk_ans_str(l_answers, 13, 24)],
        ["L 第3部 (25-29)", _chunk_ans_str(l_answers, 25, 29)],
    ]
    w0 = int(col_width_twips * 0.25)
    w1 = col_width_twips - w0
    blocks.append(
        _simple_grid_table_xml(summary_rows, [w0, w1], font_name, max(5.5, prof.body_pt - 0.3), header_row=True)
    )

    # ---- Reading Part 1 Explanations ----
    blocks.append(_section_banner_xml("大問1 解答・全訳・解説（1〜18）", "", font_name, prof))
    for q in reading.get("part1") or []:
        qnum = q.get("number")
        ans = q.get("answer", 1)
        choices = q.get("choices") or []
        ans_txt = choices[ans - 1] if isinstance(ans, int) and 1 <= ans <= len(choices) else ""
        kv_list = q.get("key_vocab") or []
        kv_str = " / ".join(f"{k.get('en')}: {k.get('ja')}" for k in kv_list if isinstance(k, dict))
        runs = (
            _run_xml(f"({qnum}) 正解 {ans}: {ans_txt}  ", font_name, prof.body_pt, bold=True, color="1E3A5F")
            + _run_xml(f"【訳】{q.get('translation', '')} ", font_name, prof.body_pt, color="334155")
            + _run_xml(f"【解説】{q.get('explanation', '')}", font_name, prof.body_pt)
        )
        if kv_str:
            runs += _run_xml(f" 〔語句: {kv_str}〕", font_name, max(5.0, prof.body_pt - 0.4), color="475569")
        blocks.append(
            _para_xml(runs, line_pt=prof.line_pt, space_before_pt=0.4, space_after_pt=prof.space_after_pt)
        )

    # ---- Reading Part 2 Explanations & Translations ----
    blocks.append(_section_banner_xml("大問2 長文空所補充 全訳・解説（19〜24）", "", font_name, prof))
    for passage in reading.get("part2") or []:
        blocks.append(_sub_header_xml(f"[{passage.get('label')}] {passage.get('title')}", font_name, prof))
        for idx, tr in enumerate(passage.get("paragraph_translations") or [], start=1):
            blocks.append(
                _para_xml(
                    _run_xml(f"【第{idx}段落訳】", font_name, prof.body_pt, bold=True, color="475569")
                    + _run_xml(str(tr), font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=0.6,
                )
            )
        for q in passage.get("questions") or []:
            qnum = q.get("number")
            ans = q.get("answer", 1)
            choices = q.get("choices") or []
            ans_txt = choices[ans - 1] if isinstance(ans, int) and 1 <= ans <= len(choices) else ""
            blocks.append(
                _para_xml(
                    _run_xml(f"({qnum}) 正解 {ans}: {ans_txt}  ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                    + _run_xml(str(q.get("explanation", "")), font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=prof.space_after_pt,
                )
            )

    # ---- Reading Part 3 Explanations & Translations ----
    blocks.append(_section_banner_xml("大問3 長文内容一致 全訳・根拠・解説（25〜31）", "", font_name, prof))
    for passage in reading.get("part3") or []:
        blocks.append(_sub_header_xml(f"[{passage.get('label')}] {passage.get('title')}", font_name, prof))
        trans_all = " ".join(str(t).strip() for t in (passage.get("paragraph_translations") or []))
        if trans_all:
            blocks.append(
                _para_xml(
                    _run_xml("【本文全訳】", font_name, prof.body_pt, bold=True, color="475569")
                    + _run_xml(trans_all, font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=0.8,
                )
            )
        for q in passage.get("questions") or []:
            qnum = q.get("number")
            ans = q.get("answer", 1)
            choices = q.get("choices") or []
            ans_txt = choices[ans - 1] if isinstance(ans, int) and 1 <= ans <= len(choices) else ""
            ev = str(q.get("evidence", "")).strip()
            runs = (
                _run_xml(f"({qnum}) 正解 {ans}: {ans_txt}  ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(str(q.get("explanation", "")), font_name, prof.body_pt)
            )
            if ev:
                runs += _run_xml(f' 〔根拠: "{ev}"〕', font_name, max(5.0, prof.body_pt - 0.3), italic=True, color="0F766E")
            blocks.append(
                _para_xml(runs, line_pt=prof.line_pt, space_after_pt=prof.space_after_pt)
            )

    # ---- Writing Part 4 & 5 Models & Explanations ----
    summary = writing.get("summary") or {}
    if summary:
        blocks.append(_section_banner_xml("大問4 英文要約 模範解答・ポイント（60〜70語）", "", font_name, prof))
        src_tr = " ".join(str(t).strip() for t in (summary.get("source_translations") or []))
        if src_tr:
            blocks.append(
                _para_xml(
                    _run_xml("【課題文全訳】", font_name, prof.body_pt, bold=True, color="475569")
                    + _run_xml(src_tr, font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=0.8,
                )
            )
        blocks.append(
            _para_xml(
                _run_xml("【模範解答】\n", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(str(summary.get("model_answer", "")), font_name, prof.body_pt, bold=True),
                line_pt=prof.line_pt,
                space_after_pt=0.8,
                shading_fill="F0FDF4",
                border_box=("86EFAC", 4),
            )
        )
        blocks.append(
            _para_xml(
                _run_xml("【模範解答訳】", font_name, prof.body_pt, bold=True, color="334155")
                + _run_xml(str(summary.get("model_answer_ja", "")) + " ", font_name, prof.body_pt)
                + _run_xml("【解説】", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(str(summary.get("explanation", "")), font_name, prof.body_pt),
                line_pt=prof.line_pt,
                space_after_pt=1.0,
            )
        )

    essay = writing.get("essay") or {}
    if essay:
        blocks.append(_section_banner_xml("大問5 意見論述 模範解答（120〜150語・賛成／反対）", "", font_name, prof))
        for label, key_en, key_ja, fill in (
            ("【賛成モデル（Agree）】", "model_answer_agree", "model_answer_agree_ja", "EFF6FF"),
            ("【反対モデル（Disagree）】", "model_answer_disagree", "model_answer_disagree_ja", "FFF7ED"),
        ):
            blocks.append(
                _para_xml(
                    _run_xml(label + "\n", font_name, prof.body_pt, bold=True, color="1E3A5F")
                    + _run_xml(str(essay.get(key_en, "")), font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=0.6,
                    shading_fill=fill,
                    border_box=("CBD5E1", 4),
                )
            )
            if essay.get(key_ja):
                blocks.append(
                    _para_xml(
                        _run_xml("訳: ", font_name, prof.body_pt, bold=True, color="475569")
                        + _run_xml(str(essay.get(key_ja, "")), font_name, prof.body_pt),
                        line_pt=prof.line_pt,
                        space_after_pt=0.8,
                    )
                )
        if essay.get("explanation"):
            blocks.append(
                _para_xml(
                    _run_xml("【構成と語彙の解説】", font_name, prof.body_pt, bold=True, color="1E3A5F")
                    + _run_xml(str(essay.get("explanation", "")), font_name, prof.body_pt),
                    line_pt=prof.line_pt,
                    space_after_pt=1.0,
                )
            )

    # ---- Listening Part 1 Scripts & Explanations (No.1–12) ----
    lp1 = listening.get("part1") or []
    if lp1:
        blocks.append(_section_banner_xml("リスニング 第1部 スクリプト・全訳・解説（No.1〜12）", "", font_name, prof))
        for item in lp1:
            qnum = item.get("number")
            ans = item.get("answer", 1)
            dlg_lines = " / ".join(
                f"{t.get('speaker')}: {t.get('text')}" for t in (item.get("dialogue") or []) if isinstance(t, dict)
            )
            dlg_ja = " / ".join(
                f"{t.get('speaker')}: {t.get('ja')}" for t in (item.get("dialogue") or []) if isinstance(t, dict) and t.get("ja")
            )
            runs = (
                _run_xml(f"No.{qnum} 正解 {ans}  ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(f"{dlg_lines}  Q: {item.get('question', '')}\n", font_name, prof.body_pt)
                + _run_xml(f"【訳】{dlg_ja} Q: {item.get('question_ja', '')} ", font_name, max(5.0, prof.body_pt - 0.3), color="334155")
                + _run_xml(f"【解説】{item.get('explanation', '')}", font_name, prof.body_pt)
            )
            blocks.append(_para_xml(runs, line_pt=prof.line_pt, space_after_pt=prof.space_after_pt))

    # ---- Listening Part 2 Scripts & Explanations (Passages A–F, No.13–24) ----
    lp2 = listening.get("part2") or []
    if lp2:
        blocks.append(_section_banner_xml("リスニング 第2部 スクリプト・全訳・解説（パッセージ A〜F / No.13〜24）", "", font_name, prof))
        for psg in lp2:
            if not isinstance(psg, dict):
                continue
            plabel = str(psg.get("label", ""))
            ptitle = str(psg.get("title", ""))
            blocks.append(_sub_header_xml(f"[Passage {plabel}] {ptitle}", font_name, prof))
            psg_runs = (
                _run_xml("【放送文】", font_name, prof.body_pt, bold=True, color="1E3A5F")
                + _run_xml(f"{psg.get('passage', '')}\n", font_name, prof.body_pt)
                + _run_xml("【全訳】", font_name, max(5.0, prof.body_pt - 0.3), bold=True, color="475569")
                + _run_xml(str(psg.get("passage_ja", "")), font_name, max(5.0, prof.body_pt - 0.3), color="334155")
            )
            blocks.append(_para_xml(psg_runs, line_pt=prof.line_pt, space_after_pt=0.6))

            qs = psg.get("questions") if isinstance(psg.get("questions"), list) else [psg]
            for q in qs:
                if not isinstance(q, dict):
                    continue
                qnum = q.get("number")
                ans = q.get("answer", 1)
                runs = (
                    _run_xml(f"No.{qnum} 正解 {ans}  ", font_name, prof.body_pt, bold=True, color="1E3A5F")
                    + _run_xml(f"Q: {q.get('question', '')} ", font_name, prof.body_pt)
                    + _run_xml(f"（{q.get('question_ja', '')}） ", font_name, max(5.0, prof.body_pt - 0.3), color="334155")
                    + _run_xml(f"【解説】{q.get('explanation', '')}", font_name, prof.body_pt)
                )
                blocks.append(_para_xml(runs, line_pt=prof.line_pt, space_after_pt=prof.space_after_pt))

    # ---- Listening Part 3 Scripts & Explanations (Real-Life No.25–29) ----
    lp3 = listening.get("part3") or []
    if lp3:
        blocks.append(_section_banner_xml("リスニング 第3部 Real-Life 原稿・全訳・解説（No.25〜29）", "", font_name, prof))
        for item in lp3:
            if not isinstance(item, dict):
                continue
            qnum = item.get("number")
            ans = item.get("answer", 1)
            runs = (
                _run_xml(f"No.{qnum} 正解 {ans}  ", font_name, prof.body_pt, bold=True, color="0F766E")
                + _run_xml(f"Situation: {item.get('situation', '')} / Q: {item.get('question', '')}\n", font_name, prof.body_pt, bold=True)
                + _run_xml(f"【放送】{item.get('announcement', '')}\n", font_name, prof.body_pt)
                + _run_xml(f"【状況訳】{item.get('situation_ja', '')} 【放送訳】{item.get('announcement_ja', '')} ", font_name, max(5.0, prof.body_pt - 0.3), color="334155")
                + _run_xml(f"【解説】{item.get('explanation', '')}", font_name, prof.body_pt)
            )
            blocks.append(_para_xml(runs, line_pt=prof.line_pt, space_after_pt=prof.space_after_pt))

    return "".join(blocks)


def _build_mark_sheet_body(
    exam: dict[str, Any],
    font_name: str,
    col_width_twips: int,
) -> str:
    """
    Build a crisp 1-page A3 2-column Printable Mark Sheet:
    - Left column: Reading 1–31 bubbles + Listening 1–29 bubbles (Part 1: 1–12, Part 2: 13–24, Part 3: 25–29)
    - Right column: Score Summary Box (2250 / Pass 1792) + Summary (60–70w) & Essay (120–150w) Answer Boxes
    """
    blocks: list[str] = []
    title = str(exam.get("title", "大学中級レベル英語 模擬試験"))

    blocks.append(
        _para_xml(
            _run_xml(f"{title}  【解答用紙・マークシート】", font_name, 11.5, bold=True, color="0F172A"),
            line_pt=14.5,
            space_before_pt=0.0,
            space_after_pt=2.5,
            border_bottom=("1E3A5F", 16),
        )
    )
    blocks.append(
        _para_xml(
            _run_xml("氏名: ______________________   受験日: 202__年 ___月 ___日", font_name, 8.5, color="1E293B"),
            line_pt=11.0,
            space_before_pt=1.5,
            space_after_pt=3.0,
        )
    )

    # Reading 1–31 Mark Table (16 rows x 2 pairs)
    blocks.append(
        _para_xml(
            _run_xml("■ リーディング解答欄（1〜31）  ※選んだ番号を塗りつぶしてください", font_name, 8.5, bold=True, color="FFFFFF"),
            line_pt=11.5,
            space_before_pt=2.0,
            space_after_pt=2.0,
            shading_fill="1E3A5F",
        )
    )
    r_rows: list[list[str]] = [["問題", "解答マーク", "問題", "解答マーク"]]
    for i in range(16):
        left_n = i + 1
        right_n = i + 17
        l_label = f"({left_n})"
        l_bub = "①   ②   ③   ④"
        if right_n <= 31:
            r_label = f"({right_n})"
            r_bub = "①   ②   ③   ④"
        else:
            r_label = "—"
            r_bub = ""
        r_rows.append([l_label, l_bub, r_label, r_bub])

    w_num = int(col_width_twips * 0.16)
    w_bub = (col_width_twips - 2 * w_num) // 2
    blocks.append(
        _simple_grid_table_xml(
            r_rows, [w_num, w_bub, w_num, w_bub], font_name, 8.0, header_row=True, center_cols={0, 1, 2, 3}
        )
    )

    # Listening 1–29 Mark Table (15 rows x 2 pairs: Left No.1-15 [P1 1-12, P2 13-15], Right No.16-29 [P2 16-24, P3 25-29])
    blocks.append(
        _para_xml(
            _run_xml("■ リスニング解答欄（第1部 1〜12 ／ 第2部 13〜24 ／ 第3部 25〜29）", font_name, 8.5, bold=True, color="FFFFFF"),
            line_pt=11.5,
            space_before_pt=5.0,
            space_after_pt=2.0,
            shading_fill="0F766E",
        )
    )

    def _l_tag(n: int) -> str:
        if n <= 12:
            return f"P1 No.{n}"
        if n <= 24:
            return f"P2 No.{n}"
        return f"P3 No.{n}"

    l_rows: list[list[str]] = [["問題", "解答マーク", "問題", "解答マーク"]]
    for i in range(15):
        left_n = i + 1
        right_n = i + 16
        l_label = _l_tag(left_n)
        l_bub = "①   ②   ③   ④"
        if right_n <= 29:
            r_label = _l_tag(right_n)
            r_bub = "①   ②   ③   ④"
        else:
            r_label = "—"
            r_bub = ""
        l_rows.append([l_label, l_bub, r_label, r_bub])

    blocks.append(
        _simple_grid_table_xml(
            l_rows, [w_num, w_bub, w_num, w_bub], font_name, 7.8, header_row=True, center_cols={0, 1, 2, 3}
        )
    )

    # Column break -> Right column for Writing Answer Boxes & Score Summary
    blocks.append('<w:p><w:r><w:br w:type="column"/></w:r></w:p>')

    # Score Summary Box
    blocks.append(
        _para_xml(
            _run_xml("■ 採点・3技能換算スコア記録欄（合格目安：1792 / 2250）", font_name, 8.5, bold=True, color="FFFFFF"),
            line_pt=11.5,
            space_before_pt=0.0,
            space_after_pt=2.0,
            shading_fill="1E3A5F",
        )
    )
    score_rows = [
        ["Reading ( /31)", "Listening ( /29)", "Writing ( /32)", "3技能換算 ( /2250)"],
        ["     / 31 問", "     / 29 問", "     / 32 点", "       / 2250"],
    ]
    sw = col_width_twips // 4
    blocks.append(
        _simple_grid_table_xml(
            score_rows, [sw, sw, sw, col_width_twips - 3 * sw], font_name, 8.0, header_row=True, center_cols={0, 1, 2, 3}
        )
    )

    # Writing Part 4 Answer Box (Summary 60–70 words)
    blocks.append(
        _para_xml(
            _run_xml("■ 大問4 ライティング：英文要約 解答欄（目安 60〜70語）", font_name, 8.5, bold=True, color="FFFFFF"),
            line_pt=11.5,
            space_before_pt=6.0,
            space_after_pt=2.0,
            shading_fill="1E3A5F",
        )
    )
    blocks.append(_ruled_lines_xml(9, font_name, 15.5))
    blocks.append(
        _para_xml(
            _run_xml("語数カウント: ______ 語  ｜  自己評価（各0〜4点）: 内容[   ] 構成[   ] 語彙[   ] 文法[   ] 計[    /16]", font_name, 7.5, color="334155"),
            line_pt=10.0,
            space_before_pt=1.5,
            space_after_pt=4.0,
        )
    )

    # Writing Part 5 Answer Box (Essay 120–150 words, 4 POINTS pick 2)
    blocks.append(
        _para_xml(
            _run_xml("■ 大問5 ライティング：意見論述 解答欄（目安 120〜150語・POINTS 4つから2つ使用）", font_name, 8.5, bold=True, color="FFFFFF"),
            line_pt=11.5,
            space_before_pt=4.0,
            space_after_pt=2.0,
            shading_fill="1E3A5F",
        )
    )
    blocks.append(_ruled_lines_xml(16, font_name, 15.5))
    blocks.append(
        _para_xml(
            _run_xml("語数カウント: ______ 語  ｜  自己評価（各0〜4点）: 内容[   ] 構成[   ] 語彙[   ] 文法[   ] 計[    /16]", font_name, 7.5, color="334155"),
            line_pt=10.0,
            space_before_pt=1.5,
            space_after_pt=2.0,
        )
    )

    return "".join(blocks)


# ---------------------------------------------------------------------------
# OOXML Package Assembly
# ---------------------------------------------------------------------------

def _content_types_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )


def _root_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )


def _document_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        "</Relationships>"
    )


def _styles_xml(font_name: str, default_pt: float) -> str:
    sz = _pt_to_halfpt(default_pt)
    rf = _rfonts_xml(font_name)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:docDefaults>"
        f"<w:rPrDefault><w:rPr>{rf}<w:sz w:val=\"{sz}\"/><w:szCs w:val=\"{sz}\"/><w:lang w:val=\"en-US\" w:eastAsia=\"ja-JP\"/></w:rPr></w:rPrDefault>"
        '<w:pPrDefault><w:pPr><w:spacing w:after="40" w:line="200" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        "</w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/>'
        f"<w:rPr>{rf}<w:sz w:val=\"{sz}\"/><w:szCs w:val=\"{sz}\"/></w:rPr>"
        "</w:style>"
        "</w:styles>"
    )


def _settings_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:zoom w:percent="100"/>'
        '<w:autoHyphenation w:val="0"/>'
        '<w:defaultTabStop w:val="420"/>'
        '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
        "</w:settings>"
    )


def _footer_xml(label: str, font_name: str) -> str:
    rf = _rfonts_xml(font_name)
    rpr = f'<w:rPr>{rf}<w:color w:val="64748B"/><w:sz w:val="14"/><w:szCs w:val="14"/></w:rPr>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
        f'<w:r>{rpr}<w:t xml:space="preserve">{_x(label)}  —  </w:t></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r>{rpr}<w:t>1</w:t></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>'
        f'<w:r>{rpr}<w:t xml:space="preserve"> / </w:t></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rpr}<w:instrText xml:space="preserve"> NUMPAGES </w:instrText></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r>{rpr}<w:t>2</w:t></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>'
        "</w:p></w:ftr>"
    )


def _core_props_xml(title: str) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{_x(title)}</dc:title>"
        "<dc:creator>English B2-C1 Mock Studio</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        "</cp:coreProperties>"
    )


def _app_props_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>English B2-C1 Mock Studio</Application>"
        "</Properties>"
    )


def _document_xml(
    body_inner_xml: str,
    page_w: int,
    page_h: int,
    orientation: str,
    margin_tb: int,
    margin_lr: int,
) -> str:
    orient_attr = ' w:orient="landscape"' if orientation == "landscape" else ""
    sect_pr = (
        "<w:sectPr>"
        '<w:footerReference w:type="default" r:id="rId3"/>'
        f'<w:pgSz w:w="{page_w}" w:h="{page_h}"{orient_attr}/>'
        f'<w:pgMar w:top="{margin_tb}" w:right="{margin_lr}" w:bottom="{margin_tb}" '
        f'w:left="{margin_lr}" w:header="240" w:footer="240" w:gutter="0"/>'
        f'<w:cols w:num="2" w:space="{COL_SPACE_TWIPS}" w:sep="1"/>'
        "</w:sectPr>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<w:body>{body_inner_xml}{sect_pr}</w:body>"
        "</w:document>"
    )


# ---------------------------------------------------------------------------
# Public Export Functions
# ---------------------------------------------------------------------------

def generate_exam_docx(
    exam: dict[str, Any],
    export_type: str = "question",
    font_key: str = DEFAULT_FONT_KEY,
    orientation: str = DEFAULT_ORIENTATION,
) -> bytes:
    """
    Generate a complete, Microsoft Word compatible A3 2-column UD-font `.docx` binary.

    Args:
        exam: Canonical CEFR B2-C1 exam dictionary.
        export_type: "question" | "answer" | "sheet".
        font_key: "biz_udpgothic" | "ud_kyokasho" | "biz_udgothic" (or direct UD font name).
        orientation: "portrait" (A3縦 297×420mm) | "landscape" (A3横 420×297mm).
    """
    etype = str(export_type or "question").strip().lower()
    if etype not in ("question", "answer", "sheet"):
        etype = "question"

    font_name = resolve_ud_font_name(font_key)
    ori, page_w, page_h = _resolve_orientation(orientation)
    exam_title = str(exam.get("title", exam.get("exam_id", "大学中級レベル英語 模擬試験")))

    if etype == "sheet":
        margin_tb = 480
        margin_lr = 510
        col_w_twips = (page_w - 2 * margin_lr - COL_SPACE_TWIPS) // 2
        body_xml = _build_mark_sheet_body(exam, font_name, col_w_twips)
        default_pt = 8.0
        footer_label = f"{exam_title}（マークシート・解答用紙 / A3・{font_name}）"
    elif etype == "answer":
        prof, _ = select_auto_fit_profile(exam, export_type="answer", orientation=ori)
        margin_tb = prof.margin_tb_twips
        margin_lr = prof.margin_lr_twips
        col_w_twips = (page_w - 2 * margin_lr - COL_SPACE_TWIPS) // 2
        body_xml = _build_answer_body(exam, font_name, prof, col_w_twips)
        default_pt = prof.body_pt
        footer_label = f"{exam_title}（解答・解説・リスニング原稿 / A3二段・{font_name}）"
    else:
        prof, _ = select_auto_fit_profile(exam, export_type="question", orientation=ori)
        margin_tb = prof.margin_tb_twips
        margin_lr = prof.margin_lr_twips
        col_w_pt = ((page_w - 2 * margin_lr - COL_SPACE_TWIPS) / 2.0) / 20.0
        body_xml = _build_question_body(exam, font_name, prof, col_w_pt)
        default_pt = prof.body_pt
        footer_label = f"{exam_title}（問題冊子 / A3二段・2ページ設計・{font_name}）"

    doc_xml = _document_xml(body_xml, page_w, page_h, ori, margin_tb, margin_lr)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types_xml().encode("utf-8"))
        zf.writestr("_rels/.rels", _root_rels_xml().encode("utf-8"))
        zf.writestr("docProps/core.xml", _core_props_xml(exam_title).encode("utf-8"))
        zf.writestr("docProps/app.xml", _app_props_xml().encode("utf-8"))
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
        zf.writestr("word/_rels/document.xml.rels", _document_rels_xml().encode("utf-8"))
        zf.writestr("word/styles.xml", _styles_xml(font_name, default_pt).encode("utf-8"))
        zf.writestr("word/settings.xml", _settings_xml().encode("utf-8"))
        zf.writestr("word/footer1.xml", _footer_xml(footer_label, font_name).encode("utf-8"))

    return buf.getvalue()


# Convenience alias
export_exam_docx = generate_exam_docx


def export_all_exams_zip(
    exams: list[dict[str, Any]],
    export_type: str = "question",
    font_key: str = DEFAULT_FONT_KEY,
    orientation: str = DEFAULT_ORIENTATION,
) -> bytes:
    """Export all provided exams as A3 2-column `.docx` files bundled into a single ZIP archive."""
    etype = str(export_type or "question").strip().lower()
    if etype not in ("question", "answer", "sheet"):
        etype = "question"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, exam in enumerate(exams, start=1):
            num = int(exam.get("exam_number", idx)) if str(exam.get("exam_number", "")).isdigit() else idx
            docx_bytes = generate_exam_docx(
                exam,
                export_type=etype,
                font_key=font_key,
                orientation=orientation,
            )
            filename = f"English_B2C1_Mock_{num:02d}_{etype}.docx"
            zf.writestr(filename, docx_bytes)
    return buf.getvalue()
