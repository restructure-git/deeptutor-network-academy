"""Whole-book checks that only make sense once every chapter has been
built: numbering, duplicate figures, dangling figure references, glossary
drift, and so on.

Split, as the spec asks, into what can be checked mechanically (this
module, always runs) versus what would need an LLM's judgment (chapter-to-
chapter contradictions, genuinely paraphrased duplication) -- the latter is
intentionally *not* implemented yet; see docs/architecture.md for why.

Never mutates a chapter's body to "fix" something -- every finding is
reported as a ``ConsistencyIssue`` for a human (or a future auto-fix step)
to act on.
"""

from __future__ import annotations

import re
from collections import Counter

from book_agent.mermaid_generator import validate_mermaid
from book_agent.models import ChapterDraft, ChapterPlan, ConsistencyIssue, GlossaryTerm, IllustrationSpec

_FIGURE_REF_RE = re.compile(r"図(\d+)-(\d+)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)
_MIN_CHAPTER_CHARS = 80


def _check_chapter_numbering(chapter_plans: list[ChapterPlan]) -> list[ConsistencyIssue]:
    issues = []
    numbers = [c.number for c in chapter_plans]
    counts = Counter(numbers)
    for number, count in counts.items():
        if count > 1:
            issues.append(
                ConsistencyIssue("error", "duplicate_chapter_number", f"章番号 {number} が {count} 回使われています")
            )
    expected = list(range(1, len(chapter_plans) + 1))
    if sorted(numbers) != expected:
        issues.append(
            ConsistencyIssue(
                "error",
                "missing_chapter_number",
                f"章番号が連番ではありません: {sorted(numbers)} (期待値: {expected})",
            )
        )
    return issues


def _check_heading_hierarchy(chapters: list[ChapterDraft]) -> list[ConsistencyIssue]:
    issues = []
    for chapter in chapters:
        h1_count = len(re.findall(r"^#\s+\S", chapter.body_markdown, re.MULTILINE))
        if h1_count != 1:
            issues.append(
                ConsistencyIssue(
                    "warning",
                    "heading_hierarchy",
                    f"H1見出しが{h1_count}個あります（1個であるべき）",
                    location=chapter.chapter_id,
                )
            )
        prev_level = 1
        for match in _HEADING_RE.finditer(chapter.body_markdown):
            level = len(match.group(1))
            if level - prev_level > 1:
                issues.append(
                    ConsistencyIssue(
                        "warning",
                        "heading_hierarchy",
                        f"見出しレベルが飛んでいます (h{prev_level} -> h{level}): {match.group(2)[:30]}",
                        location=chapter.chapter_id,
                    )
                )
            prev_level = level
    return issues


def _check_empty_chapters(chapters: list[ChapterDraft]) -> list[ConsistencyIssue]:
    issues = []
    for chapter in chapters:
        content_chars = len(re.sub(r"\s|#|-", "", chapter.body_markdown))
        if content_chars < _MIN_CHAPTER_CHARS:
            issues.append(
                ConsistencyIssue("error", "empty_chapter", "章の本文がほぼ空です", location=chapter.chapter_id)
            )
    return issues


def _check_encoding_anomalies(chapters: list[ChapterDraft]) -> list[ConsistencyIssue]:
    issues = []
    for chapter in chapters:
        if "�" in chapter.body_markdown:
            issues.append(
                ConsistencyIssue(
                    "error", "encoding_anomaly", "文字化け（U+FFFD置換文字）を検出しました", location=chapter.chapter_id
                )
            )
    return issues


def _check_figures(chapters: list[ChapterDraft], illustrations: list[IllustrationSpec]) -> list[ConsistencyIssue]:
    issues = []

    id_counts = Counter(spec.id for spec in illustrations)
    for fig_id, count in id_counts.items():
        if count > 1:
            issues.append(ConsistencyIssue("error", "duplicate_figure_id", f"図ID '{fig_id}' が重複しています"))

    caption_counts = Counter((spec.chapter_id, spec.caption) for spec in illustrations)
    mermaid_counts = Counter(
        spec.mermaid_code.strip() for spec in illustrations if spec.mermaid_code.strip()
    )
    for code, count in mermaid_counts.items():
        if count > 1:
            issues.append(ConsistencyIssue("warning", "duplicate_figure_content", "内容が同一の図が複数あります"))

    known_captions = {spec.caption for spec in illustrations}
    for chapter in chapters:
        for match in _FIGURE_REF_RE.finditer(chapter.body_markdown):
            ref = match.group(0)
            if not any(ref in caption for caption in known_captions):
                issues.append(
                    ConsistencyIssue(
                        "warning",
                        "dangling_figure_reference",
                        f"本文が存在しない図を参照している可能性があります: {ref}",
                        location=chapter.chapter_id,
                    )
                )

    for spec in illustrations:
        if spec.status == "error":
            issues.append(
                ConsistencyIssue("error", "invalid_mermaid", f"図の生成に失敗しました: {spec.id}", location=spec.chapter_id)
            )
        elif spec.status == "fallback" and spec.type != "comparison":
            problems = validate_mermaid(spec.mermaid_code)
            if problems:
                issues.append(
                    ConsistencyIssue(
                        "warning",
                        "invalid_mermaid",
                        f"Mermaid構文の問題: {'; '.join(problems)}",
                        location=spec.id,
                    )
                )

    return issues


def _check_glossary_alias_drift(chapters: list[ChapterDraft], glossary: list[GlossaryTerm]) -> list[ConsistencyIssue]:
    issues = []
    full_text_by_chapter = {c.chapter_id: c.body_markdown for c in chapters}
    for term in glossary:
        for alias in term.aliases:
            for chapter_id, text in full_text_by_chapter.items():
                if alias in text and term.term not in text:
                    issues.append(
                        ConsistencyIssue(
                            "warning",
                            "term_alias_drift",
                            f"別名 '{alias}' は使われていますが正式な用語 '{term.term}' が本文に見当たりません",
                            location=chapter_id,
                        )
                    )
    return issues


def check_book(
    chapters: list[ChapterDraft],
    chapter_plans: list[ChapterPlan],
    illustrations: list[IllustrationSpec],
    glossary: list[GlossaryTerm],
) -> list[ConsistencyIssue]:
    issues: list[ConsistencyIssue] = []
    issues += _check_chapter_numbering(chapter_plans)
    issues += _check_heading_hierarchy(chapters)
    issues += _check_empty_chapters(chapters)
    issues += _check_encoding_anomalies(chapters)
    issues += _check_figures(chapters, illustrations)
    issues += _check_glossary_alias_drift(chapters, glossary)
    return issues
