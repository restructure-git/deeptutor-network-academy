"""Exports a structured "content package" alongside the usual Markdown book.

Where ``book.md``/``chapters/*.md`` are meant for reading, this package is
meant for *reuse*: a video/slide/social-post generator can walk
``manifest.yaml`` -> ``chapters/*.yaml`` without re-parsing Markdown or
re-deriving what a chapter's key terms or misconceptions are.

Everything here is derived deterministically from data the rest of
book_agent already computed for this build (``ChapterPlan``,
``KnowledgeDocument`` sections, ``IllustrationSpec``, ``GlossaryTerm``) --
no LLM call, no new parsing of ``book.md`` itself. This module does not
change assemble/generate/validate behavior; it only reads their outputs.

## Schema v2

Adds (see docs/content-package-v2 in README): ``schema_version: 2`` on the
manifest; ``target_audience``/``reading_level``/
``estimated_learning_time_minutes`` on the manifest and every chapter;
``chapter_id``/``section_id``/``verification_status`` on every claim;
``chapter_id``/``section_id``/``purpose`` on every visual-spec, plus
``caption: null`` instead of ``""`` when a figure has none.

Every v1 field name and shape is unchanged (``version``, ``project``,
``language``, ``chapters`` on the manifest; ``chapter`` -- not
``chapter_id`` -- on visual-specs; ``id``/``text``/``source`` on claims).
v1 consumers that read fields with ``dict.get(...)`` and ignore unknown
keys -- which is how ``beginner-content-studio`` reads this package --
keep working unmodified against v2 output. See README "Content Package v2"
for the full list and the reasoning behind each addition.

Several derivations are heuristic rather than exact, and are documented
here rather than pretended to be more precise than they are:

- ``core_message`` is the chapter's ``purpose`` from outline.yaml (the
  closest existing single-sentence summary of "what this chapter is
  about" -- there is no separate "core message" authored anywhere).
- ``claims.yaml`` is one entry per sentence (split on "。") of each
  chapter's explanation section, with ``verification_status`` always
  ``"unverified"`` -- this exporter never marks a claim verified; that is
  reserved for a future Research Agent.
- ``target_audience``/``reading_level`` are read from book.yaml's existing
  ``audience.description``/``audience.reading_level`` (real config, not
  invented) and currently apply uniformly to every chapter -- outline.yaml
  has no per-chapter override field yet.
- ``estimated_learning_time_minutes``/``default_learning_time_minutes``
  have no existing source in book.yaml/outline.yaml; both default to a
  fixed constant (see ``_DEFAULT_LEARNING_TIME_MINUTES``) until a real one
  is authored somewhere.
- ``prerequisite`` on a chapter reuses ``ChapterPlan.prerequisites``
  (outline.yaml's real prerequisite chapter ids) -- not a placeholder.
- ``difficulty``/``visual_notes``/``estimated_duration`` have no data
  source at all yet; they exist on the models (per dev instructions
  section 9) and are always ``None``.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict
from pathlib import Path

import yaml

from book_agent.chapter_builder import _auto_summary
from book_agent.knowledge_loader import KnowledgeDocument, resolve_chapter_sources
from book_agent.models import (
    BookProject,
    ChapterPlan,
    ClaimEntry,
    ConsistencyIssue,
    ContentPackageManifest,
    GlossaryTerm,
    IllustrationSpec,
    PackageChapter,
    PackageSection,
    VisualSpecEntry,
)

# Ordered (id, keyword) rules: the first rule whose keyword is a substring of
# the section heading wins. Substring (not equality) so this matches both the
# real knowledge base ("本文解説（なぜそうなるのか）") and the shorter
# headings used in test fixtures ("本文解説").
_SECTION_ID_RULES: tuple[tuple[str, str], ...] = (
    ("goal", "この章のゴール"),
    ("intro", "ソクラテス式導入"),
    ("diagram", "図解"),
    ("explanation", "本文解説"),
    ("misconceptions", "よくある誤解"),
    ("quiz", "理解度チェック"),
    ("answers", "解答例"),
    ("ai_dev", "AI開発ではここで使う"),
)

_MISCONCEPTIONS_KEYWORD = "よくある誤解"
_DIAGRAM_KEYWORD = "図解"
_EXPLANATION_KEYWORD = "本文解説"

# No existing config field carries this yet (see module docstring) -- one
# fixed default until book.yaml/outline.yaml grow a real one.
_DEFAULT_LEARNING_TIME_MINUTES = 10


def _section_id(heading: str, fallback_index: int) -> str:
    for section_id, keyword in _SECTION_ID_RULES:
        if keyword in heading:
            return section_id
    return f"section-{fallback_index:02d}"


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def _split_sentences(text: str) -> list[str]:
    """Splits on Japanese full stops, keeping the punctuation. Deliberately
    naive (see module docstring) -- not a general sentence tokenizer."""
    stripped = text.strip()
    if not stripped:
        return []
    parts = re.split(r"(?<=。)", stripped)
    return [p.strip() for p in parts if p.strip()]


def _parse_bullet_list(text: str) -> list[str]:
    items = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- ") or stripped.startswith("* "):
            items.append(stripped[2:].strip())
    return items


def build_package_chapter(
    chapter: ChapterPlan,
    knowledge_docs: dict[str, KnowledgeDocument],
    illustrations: list[IllustrationSpec],
    *,
    target_audience: str = "",
    reading_level: str = "",
    estimated_learning_time_minutes: int = _DEFAULT_LEARNING_TIME_MINUTES,
) -> PackageChapter:
    """Builds one chapter's structured record from its source knowledge
    document(s) -- the same ``##``-level sections ``assemble_chapter`` reads,
    not the rendered ``book.md``.

    ``target_audience``/``reading_level``/``estimated_learning_time_minutes``
    are the manifest-wide defaults (no per-chapter override exists yet --
    outline.yaml has no such field)."""
    sources, _missing = resolve_chapter_sources(chapter.source_files, knowledge_docs)
    chapter_illustration_ids = [spec.id for spec in illustrations if spec.chapter_id == chapter.id]

    learning_goal: list[str] = []
    sections: list[PackageSection] = []
    section_index = 0

    for doc in sources:
        for doc_section in doc.sections:
            if not doc_section.heading:
                continue
            section_index += 1
            section_id = _section_id(doc_section.heading, section_index)

            if section_id == "goal":
                learning_goal.extend(_parse_bullet_list(doc_section.body))

            key_terms = [term for term in chapter.key_terms if term in doc_section.body]
            misconceptions = (
                _split_paragraphs(doc_section.body) if _MISCONCEPTIONS_KEYWORD in doc_section.heading else []
            )
            visual_refs = list(chapter_illustration_ids) if _DIAGRAM_KEYWORD in doc_section.heading else []

            sections.append(
                PackageSection(
                    id=section_id,
                    title=doc_section.heading,
                    explanation=doc_section.body,
                    key_terms=key_terms,
                    misconceptions=misconceptions,
                    visual_refs=visual_refs,
                )
            )

    return PackageChapter(
        id=chapter.id,
        title=chapter.title,
        learning_goal=learning_goal,
        core_message=chapter.purpose,
        sections=sections,
        summary=_parse_bullet_list(_auto_summary(chapter)),
        target_audience=target_audience,
        reading_level=reading_level,
        estimated_learning_time_minutes=estimated_learning_time_minutes,
        prerequisite=list(chapter.prerequisites),
    )


def build_claims(
    chapters: list[ChapterPlan],
    knowledge_docs: dict[str, KnowledgeDocument],
    knowledge_directory: str,
) -> list[ClaimEntry]:
    """One ``ClaimEntry`` per sentence of each chapter's explanation section
    (see module docstring for why this is a heuristic, not fact-checking).
    ``verification_status`` is always ``"unverified"``."""
    claims: list[ClaimEntry] = []
    counter = 0
    for chapter in chapters:
        sources, _missing = resolve_chapter_sources(chapter.source_files, knowledge_docs)
        for doc in sources:
            source_path = f"{knowledge_directory}/{doc.filename}"
            for doc_section in doc.sections:
                if _EXPLANATION_KEYWORD not in doc_section.heading:
                    continue
                section_id = _section_id(doc_section.heading, 1)
                for sentence in _split_sentences(doc_section.body):
                    counter += 1
                    claims.append(
                        ClaimEntry(
                            id=f"claim-{counter:03d}",
                            text=sentence,
                            source=source_path,
                            chapter_id=chapter.id,
                            section_id=section_id,
                            verification_status="unverified",
                        )
                    )
    return claims


def build_visual_specs(
    illustrations: list[IllustrationSpec],
    chapters: list[ChapterPlan],
    knowledge_docs: dict[str, KnowledgeDocument],
) -> list[VisualSpecEntry]:
    """``section_id`` is derived the same way ``build_package_chapter``
    attaches ``visual_refs`` to a section: a chapter's figures belong to its
    "図解"-keyword section if it has one. Every chapter currently has at
    most one such section, so this is a per-chapter, not per-figure, lookup."""
    chapters_with_diagram_section: set[str] = set()
    for chapter in chapters:
        sources, _missing = resolve_chapter_sources(chapter.source_files, knowledge_docs)
        if any(_DIAGRAM_KEYWORD in section.heading for doc in sources for section in doc.sections):
            chapters_with_diagram_section.add(chapter.id)

    entries: list[VisualSpecEntry] = []
    for spec in illustrations:
        section_id = "diagram" if spec.chapter_id in chapters_with_diagram_section else ""
        entries.append(
            VisualSpecEntry(
                id=spec.id,
                type=spec.type,
                chapter=spec.chapter_id,
                caption=spec.caption or None,
                status=spec.status,
                chapter_id=spec.chapter_id,
                section_id=section_id,
                purpose=spec.purpose or spec.title,
            )
        )
    return entries


def build_concepts(glossary: list[GlossaryTerm]) -> list[str]:
    return sorted({term.term for term in glossary})


def build_manifest(
    project: BookProject,
    chapters: list[ChapterPlan],
    *,
    generated_at: str | None = None,
) -> ContentPackageManifest:
    ordered = sorted(chapters, key=lambda c: c.number)
    return ContentPackageManifest(
        project=project.metadata.id,
        version=1,
        generated_at=generated_at or time.strftime("%Y-%m-%dT%H:%M:%S"),
        language=project.metadata.language,
        chapters=[c.id for c in ordered],
        schema_version=2,
        target_audience=project.audience.description or project.audience.reading_level,
        reading_level=project.audience.reading_level,
        default_learning_time_minutes=_DEFAULT_LEARNING_TIME_MINUTES,
    )


def validate_content_package(
    manifest: ContentPackageManifest,
    package_chapters: list[PackageChapter],
    claims: list[ClaimEntry],
    visuals: list[VisualSpecEntry],
) -> list[ConsistencyIssue]:
    """content-package-v2 dev instructions section 12. Returns
    ``ConsistencyIssue`` (the same type ``consistency_checker.check_book``
    uses) so callers can merge these into ``BuildResult`` the same way."""
    issues: list[ConsistencyIssue] = []

    if manifest.schema_version != 2:
        issues.append(
            ConsistencyIssue(
                "error", "schema_version", f"manifest.schema_version が2ではありません: {manifest.schema_version}"
            )
        )

    chapter_ids = {c.id for c in package_chapters}

    for claim in claims:
        if claim.chapter_id and claim.chapter_id not in chapter_ids:
            issues.append(
                ConsistencyIssue(
                    "error", "claim_chapter_ref", f"chapter_id '{claim.chapter_id}' が存在しません", location=claim.id
                )
            )

    for visual in visuals:
        ref = visual.chapter_id or visual.chapter
        if ref and ref not in chapter_ids:
            issues.append(
                ConsistencyIssue("error", "visual_chapter_ref", f"chapter_id '{ref}' が存在しません", location=visual.id)
            )

    if manifest.default_learning_time_minutes < 0:
        issues.append(
            ConsistencyIssue("error", "learning_time", "manifest.default_learning_time_minutes が負の値です")
        )
    if not manifest.reading_level.strip():
        issues.append(ConsistencyIssue("warning", "reading_level", "manifest.reading_level が空です"))

    for chapter in package_chapters:
        if chapter.estimated_learning_time_minutes < 0:
            issues.append(
                ConsistencyIssue(
                    "error", "learning_time", "estimated_learning_time_minutes が負の値です", location=chapter.id
                )
            )
        if not chapter.reading_level.strip():
            issues.append(ConsistencyIssue("warning", "reading_level", "reading_level が空です", location=chapter.id))

    return issues


def _dump_yaml(data: object, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def export_content_package(
    *,
    project: BookProject,
    chapters: list[ChapterPlan],
    knowledge_docs: dict[str, KnowledgeDocument],
    glossary: list[GlossaryTerm],
    illustrations: list[IllustrationSpec],
    build_dir: Path,
    generated_at: str | None = None,
) -> tuple[list[Path], list[ConsistencyIssue]]:
    """Writes ``build_dir/content-package/`` and returns
    ``(files_written, validation_issues)``. ``files_written`` paths are
    absolute (relative to nothing in particular -- callers relativize as
    needed, same convention as ``book_builder.build_book``'s
    ``result.output_files``)."""
    package_dir = build_dir / "content-package"
    chapters_dir = package_dir / "chapters"

    manifest = build_manifest(project, chapters, generated_at=generated_at)
    concepts = build_concepts(glossary)
    claims = build_claims(chapters, knowledge_docs, project.source.knowledge_directory)
    visuals = build_visual_specs(illustrations, chapters, knowledge_docs)
    package_chapters = [
        build_package_chapter(
            chapter,
            knowledge_docs,
            illustrations,
            target_audience=manifest.target_audience,
            reading_level=manifest.reading_level,
            estimated_learning_time_minutes=manifest.default_learning_time_minutes,
        )
        for chapter in chapters
    ]

    written: list[Path] = []

    manifest_path = package_dir / "manifest.yaml"
    _dump_yaml(asdict(manifest), manifest_path)
    written.append(manifest_path)

    glossary_path = package_dir / "glossary.yaml"
    _dump_yaml({"terms": [asdict(term) for term in glossary]}, glossary_path)
    written.append(glossary_path)

    concepts_path = package_dir / "concepts.yaml"
    _dump_yaml({"concepts": concepts}, concepts_path)
    written.append(concepts_path)

    claims_path = package_dir / "claims.yaml"
    _dump_yaml({"claims": [asdict(claim) for claim in claims]}, claims_path)
    written.append(claims_path)

    visuals_path = package_dir / "visual-specs.yaml"
    _dump_yaml({"visuals": [asdict(v) for v in visuals]}, visuals_path)
    written.append(visuals_path)

    for package_chapter in package_chapters:
        chapter_path = chapters_dir / f"{package_chapter.id}.yaml"
        _dump_yaml(asdict(package_chapter), chapter_path)
        written.append(chapter_path)

    issues = validate_content_package(manifest, package_chapters, claims, visuals)
    return written, issues
