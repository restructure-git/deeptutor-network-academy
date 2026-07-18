"""Builds one chapter's final Markdown, in one of two modes:

- ``assemble`` (default, safe): reuses the existing knowledge-base Markdown
  almost verbatim -- it was already written with a beginner in mind
  (Socratic intro, common misconceptions, etc.) -- and adds generated
  figures, an auto-summary, and a glossary block on top.
- ``generate``: asks the configured LLMClient to rewrite the chapter body
  from the same source material. Falls back to nothing silently -- a
  failure here is raised as ``ChapterGenerationError`` so the caller
  (book_builder) can record it in the build report and, per the "never
  fail the whole build over one chapter" rule, skip just that chapter.

Neither mode ever writes into ``knowledge/network/`` -- only the in-memory
``KnowledgeDocument`` objects are read.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from book_agent import prompts
from book_agent.knowledge_loader import KnowledgeDocument, resolve_chapter_sources
from book_agent.llm.base import LLMClient, LLMError
from book_agent.models import (
    BookProject,
    ChapterDraft,
    ChapterPlan,
    GlossaryTerm,
    IllustrationSpec,
)


class ChapterGenerationError(Exception):
    def __init__(self, chapter_id: str, message: str):
        self.chapter_id = chapter_id
        super().__init__(f"{chapter_id}: {message}")


def _strip_code_fences(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def figure_to_markdown(spec: IllustrationSpec) -> str:
    if spec.type == "comparison":
        body = spec.mermaid_code
    else:
        body = f"```mermaid\n{spec.mermaid_code}\n```"

    reading_note = f"上の図は、{spec.purpose or spec.title}を表しています。" if spec.purpose or spec.title else ""

    return (
        f'<figure id="{spec.id}" aria-label="{spec.alt_text}">\n\n'
        f"{body}\n\n"
        f"<figcaption>{spec.caption}</figcaption>\n\n"
        f"</figure>\n\n"
        f"{reading_note}"
    ).rstrip() + "\n"


def _insert_figures_after_section(body: str, figures_markdown: str, anchor_keywords: tuple[str, ...] = ("図解",)) -> str:
    if not figures_markdown.strip():
        return body

    lines = body.split("\n")
    heading_indices = [i for i, l in enumerate(lines) if l.startswith("## ")]

    anchor_idx = None
    for idx in heading_indices:
        if any(kw in lines[idx] for kw in anchor_keywords):
            anchor_idx = idx
            break

    if anchor_idx is None:
        # No dedicated "図解" section: insert after the first section
        # (usually "この章のゴール") so figures land early, not buried.
        insert_at = heading_indices[1] if len(heading_indices) > 1 else len(lines)
    else:
        # Insert right before the *next* heading after the anchor section.
        later = [i for i in heading_indices if i > anchor_idx]
        insert_at = later[0] if later else len(lines)

    before = "\n".join(lines[:insert_at]).rstrip("\n")
    after = "\n".join(lines[insert_at:]).lstrip("\n")
    return f"{before}\n\n{figures_markdown}\n{after}".strip() + "\n"


def _glossary_block(chapter: ChapterPlan, glossary_by_term: dict[str, GlossaryTerm]) -> str:
    if not chapter.key_terms:
        return "（この章に登録された重要語はありません）"
    lines = []
    for term in chapter.key_terms:
        entry = glossary_by_term.get(term)
        if entry:
            lines.append(f"- **{term}**: {entry.short_definition}")
        else:
            lines.append(f"- **{term}**")
    return "\n".join(lines)


def _auto_summary(chapter: ChapterPlan) -> str:
    lines = [f"- {q}" for q in chapter.key_questions]
    if chapter.purpose:
        lines.append(f"- この章のゴール: {chapter.purpose}")
    if not lines:
        lines.append("- （要点は本文を参照してください）")
    return "\n".join(lines)


def assemble_chapter(
    chapter: ChapterPlan,
    knowledge_docs: dict[str, KnowledgeDocument],
    illustrations: list[IllustrationSpec],
    glossary_by_term: dict[str, GlossaryTerm],
) -> ChapterDraft:
    sources, missing = resolve_chapter_sources(chapter.source_files, knowledge_docs)
    if missing:
        raise ChapterGenerationError(chapter.id, f"教材ファイルが見つかりません: {missing}")

    has_generated_figures = bool(illustrations)

    body_parts = []
    for doc in sources:
        # Drop the document's own "# N. Title" H1 line (first, heading-less
        # section) -- the book supplies its own H1 via the template so
        # numbering stays consistent across assemble/generate modes.
        for section in doc.sections:
            if not section.heading:
                continue
            section_body = section.body
            if "図解" in section.heading and has_generated_figures:
                # The source's raw ascii-art/mermaid diagram is superseded
                # by our own captioned <figure> block inserted just below
                # this section (see _insert_figures_after_section) -- keep
                # both and every "同じ図の重複" consistency check flags it.
                section_body = _strip_code_fences(section_body).strip()
            if section_body:
                body_parts.append(f"## {section.heading}\n\n{section_body}")
            elif "図解" in section.heading:
                body_parts.append(f"## {section.heading}")
    body = "\n\n".join(body_parts)

    figures_markdown = "\n\n".join(figure_to_markdown(spec) for spec in illustrations)
    body = _insert_figures_after_section(body, figures_markdown)

    chapter_markdown = prompts.render(
        "chapter.md.j2",
        chapter_number=str(chapter.number),
        chapter_title=chapter.title,
        body=body,
        summary=_auto_summary(chapter),
        glossary_block=_glossary_block(chapter, glossary_by_term),
    )

    return ChapterDraft(
        chapter_id=chapter.id,
        title=chapter.title,
        body_markdown=chapter_markdown,
        mode="assemble",
        source_files_used=chapter.source_files,
        word_count=len(chapter_markdown),
        reused=True,
    )


def generate_chapter(
    chapter: ChapterPlan,
    knowledge_docs: dict[str, KnowledgeDocument],
    illustrations: list[IllustrationSpec],
    glossary_by_term: dict[str, GlossaryTerm],
    llm_client: LLMClient,
    project: BookProject,
) -> ChapterDraft:
    sources, missing = resolve_chapter_sources(chapter.source_files, knowledge_docs)
    if missing:
        raise ChapterGenerationError(chapter.id, f"教材ファイルが見つかりません: {missing}")

    source_text = "\n\n".join(doc.body for doc in sources)

    prompt = prompts.render(
        "prompts/chapter_generate.md",
        audience_description=project.audience.description,
        assumed_knowledge="、".join(project.audience.assumed_knowledge) or "（特になし）",
        not_assumed="、".join(project.audience.not_assumed) or "（特になし）",
        writing_style="\n".join(f"- {s}" for s in project.writing.style),
        writing_forbidden="\n".join(f"- {s}" for s in project.writing.forbidden),
        chapter_title=chapter.title,
        chapter_purpose=chapter.purpose,
        key_terms="、".join(chapter.key_terms) or "（指定なし）",
        source_text=source_text,
    )

    try:
        generated_body = llm_client.generate(prompt)
    except LLMError as exc:
        raise ChapterGenerationError(chapter.id, f"生成に失敗しました: {exc}") from exc

    if not generated_body.strip():
        raise ChapterGenerationError(chapter.id, "LLMが空の応答を返しました")

    figures_markdown = "\n\n".join(figure_to_markdown(spec) for spec in illustrations)
    body = generated_body.strip()
    if figures_markdown.strip():
        body = f"{body}\n\n{figures_markdown}"

    chapter_markdown = prompts.render(
        "chapter.md.j2",
        chapter_number=str(chapter.number),
        chapter_title=chapter.title,
        body=body,
        summary=_auto_summary(chapter),
        glossary_block=_glossary_block(chapter, glossary_by_term),
    )

    return ChapterDraft(
        chapter_id=chapter.id,
        title=chapter.title,
        body_markdown=chapter_markdown,
        mode="generate",
        source_files_used=chapter.source_files,
        word_count=len(chapter_markdown),
        reused=False,
    )


def build_chapter(
    chapter: ChapterPlan,
    knowledge_docs: dict[str, KnowledgeDocument],
    illustrations: list[IllustrationSpec],
    glossary_by_term: dict[str, GlossaryTerm],
    *,
    mode: str,
    project: BookProject,
    llm_client: Optional[LLMClient] = None,
) -> ChapterDraft:
    if mode == "generate":
        if llm_client is None:
            raise ChapterGenerationError(chapter.id, "generateモードにはLLMClientが必要です")
        return generate_chapter(chapter, knowledge_docs, illustrations, glossary_by_term, llm_client, project)
    return assemble_chapter(chapter, knowledge_docs, illustrations, glossary_by_term)
