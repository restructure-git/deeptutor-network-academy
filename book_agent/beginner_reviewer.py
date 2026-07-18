"""Checks a chapter draft for the ways beginners actually get lost:
unexplained jargon, sentences that run on too long, a missing wrap-up, a
figure without alt text, and so on.

Two layers, run independently so review never silently disappears just
because Ollama isn't running:

- ``static_review``: regex/heuristic checks, no LLM required.
- ``llm_review``: asks the configured LLMClient for a structured JSON
  review; returns ``None`` (not an exception) if the model can't be
  reached or returns unparsable JSON, so callers can fall back to
  static-only review.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from book_agent import prompts
from book_agent.llm.base import LLMClient, LLMError, parse_json_response
from book_agent.models import (
    BeginnerReview,
    ChapterPlan,
    IllustrationCandidate,
    StaticIssue,
    UnexplainedTerm,
)

MAX_SENTENCE_CHARS = 120
SUMMARY_HEADING_KEYWORDS = ("まとめ", "要点", "振り返り")


def _split_sentences(body: str) -> list[str]:
    # Strip fenced code blocks (mermaid, etc.) first: they aren't prose and
    # commonly contain long lines that aren't "sentences".
    without_code = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
    # Japanese sentences typically end in 。 -- split on that plus newlines.
    raw = re.split(r"[。\n]", without_code)
    return [s.strip() for s in raw if s.strip()]


def _has_heading(body: str) -> bool:
    return bool(re.search(r"^#{1,6}\s+\S", body, re.MULTILINE))


def _has_summary_section(body: str) -> bool:
    headings = re.findall(r"^#{1,6}\s+(.*)$", body, re.MULTILINE)
    return any(any(kw in h for kw in SUMMARY_HEADING_KEYWORDS) for h in headings)


def _mermaid_fences_balanced(body: str) -> bool:
    opens = len(re.findall(r"```mermaid", body))
    total_fences = len(re.findall(r"```", body))
    # Each fenced block needs an opening ``` and closing ```; mermaid opens
    # are a subset of all opens, so total fences must be even and >= 2*opens.
    return total_fences % 2 == 0 and total_fences >= 2 * opens


def _figures_missing_alt_text(body: str) -> list[str]:
    missing = []
    for match in re.finditer(r"<figure[^>]*id=\"([^\"]+)\"[\s\S]*?</figure>", body):
        block = match.group(0)
        if "alt=" not in block and "<figcaption>" not in block:
            missing.append(match.group(1))
    return missing


def static_review(body: str, chapter: ChapterPlan) -> list[StaticIssue]:
    issues: list[StaticIssue] = []

    for sentence in _split_sentences(body):
        if len(sentence) > MAX_SENTENCE_CHARS:
            location = sentence[:30] + "…"
            issues.append(
                StaticIssue(
                    category="long_sentence",
                    message=f"一文が{len(sentence)}文字あります（目安{MAX_SENTENCE_CHARS}文字以内）",
                    location=location,
                )
            )

    if not _has_heading(body):
        issues.append(StaticIssue(category="missing_heading", message="見出しが1つもありません"))

    if not _has_summary_section(body):
        issues.append(
            StaticIssue(category="missing_summary", message="章末に「まとめ/要点」に相当する見出しがありません")
        )

    for term in chapter.key_terms:
        if term not in body:
            issues.append(
                StaticIssue(
                    category="missing_key_term",
                    message=f"重要語 '{term}' が本文中に見当たりません",
                    location=term,
                )
            )

    if not _mermaid_fences_balanced(body):
        issues.append(
            StaticIssue(category="unbalanced_mermaid_fence", message="Mermaidコードブロックの閉じ忘れの可能性があります")
        )

    for fig_id in _figures_missing_alt_text(body):
        issues.append(
            StaticIssue(
                category="missing_alt_text",
                message="図に代替テキスト（altまたはfigcaption）がありません",
                location=fig_id,
            )
        )

    return issues


def llm_review(
    body: str,
    chapter: ChapterPlan,
    llm_client: LLMClient,
    *,
    log_dir: Optional[Path] = None,
) -> Optional[BeginnerReview]:
    prompt = prompts.render(
        "prompts/beginner_review.md",
        chapter_id=chapter.id,
        chapter_title=chapter.title,
        key_terms="、".join(chapter.key_terms) if chapter.key_terms else "（指定なし）",
        chapter_body=body,
    )
    try:
        raw = llm_client.generate(prompt)
    except LLMError:
        return None

    parsed = parse_json_response(raw, log_dir=log_dir, log_name=f"beginner_review-{chapter.id}")
    if parsed is None:
        return None

    unexplained = [
        UnexplainedTerm(
            term=item.get("term", ""),
            location=item.get("location", ""),
            suggestion=item.get("suggestion", ""),
        )
        for item in parsed.get("unexplained_terms", []) or []
        if isinstance(item, dict)
    ]
    candidates = [
        IllustrationCandidate(
            section=item.get("section", ""),
            purpose=item.get("purpose", ""),
            recommended_type=item.get("recommended_type", "flow"),
        )
        for item in parsed.get("illustration_candidates", []) or []
        if isinstance(item, dict)
    ]

    return BeginnerReview(
        chapter_id=chapter.id,
        difficulty_score=int(parsed.get("difficulty_score", 0) or 0),
        unexplained_terms=unexplained,
        knowledge_gaps=list(parsed.get("knowledge_gaps", []) or []),
        illustration_candidates=candidates,
        revision_suggestions=list(parsed.get("revision_suggestions", []) or []),
        used_llm=True,
    )


def review_chapter(
    body: str,
    chapter: ChapterPlan,
    llm_client: Optional[LLMClient] = None,
    *,
    log_dir: Optional[Path] = None,
) -> BeginnerReview:
    """Runs static checks unconditionally; adds the LLM's structured review
    on top when a client is given and it succeeds."""
    static_issues = static_review(body, chapter)

    review: Optional[BeginnerReview] = None
    if llm_client is not None:
        review = llm_review(body, chapter, llm_client, log_dir=log_dir)

    if review is None:
        review = BeginnerReview(chapter_id=chapter.id, used_llm=False)

    review.static_issues = static_issues
    return review
