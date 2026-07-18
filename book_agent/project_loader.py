"""Ties book.yaml/outline.yaml/glossary.yaml together and validates them
against the actual knowledge directory on disk.

``config.py`` raises on structurally broken YAML (missing required keys).
This module additionally checks *cross-file* consistency (e.g. an outline
chapter referencing a source file that doesn't exist) and reports it as a
list of strings rather than raising, so ``book_agent validate`` can show the
user everything wrong in one pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from book_agent import config
from book_agent.knowledge_loader import KnowledgeDocument, load_knowledge_directory
from book_agent.models import BookProject, ChapterPlan, GlossaryTerm


@dataclass
class LoadedProject:
    project: BookProject
    chapters: list[ChapterPlan]
    glossary: list[GlossaryTerm]
    illustration_style: dict
    knowledge_docs: dict[str, KnowledgeDocument]


def load_project(project_dir: Path) -> LoadedProject:
    """Loads everything with no validation beyond config.py's required-field
    checks. Use ``validate_project`` first if you want a full issue list."""
    project = config.load_book_project(project_dir)
    chapters = config.load_outline(project_dir)
    glossary = config.load_glossary(project_dir)
    style = config.load_illustration_style(project_dir)
    knowledge_dir = project.repo_root / project.source.knowledge_directory
    knowledge_docs = load_knowledge_directory(knowledge_dir)
    return LoadedProject(
        project=project,
        chapters=chapters,
        glossary=glossary,
        illustration_style=style,
        knowledge_docs=knowledge_docs,
    )


def validate_project(project_dir: Path) -> list[str]:
    """Returns a list of human-readable problems. Empty list == valid.

    Never raises for expected problems (missing files, unknown source_files,
    duplicate/missing chapter numbers) — those are exactly what this
    function is for. Only truly malformed YAML propagates as an exception.
    """
    project_dir = Path(project_dir)
    issues: list[str] = []

    try:
        project = config.load_book_project(project_dir)
    except config.ProjectConfigError as exc:
        return list(exc.issues)

    try:
        chapters = config.load_outline(project_dir)
    except config.ProjectConfigError as exc:
        issues.extend(exc.issues)
        chapters = []

    try:
        glossary = config.load_glossary(project_dir)
    except config.ProjectConfigError as exc:
        issues.extend(exc.issues)
        glossary = []

    knowledge_dir = project.repo_root / project.source.knowledge_directory
    if not knowledge_dir.is_dir():
        issues.append(f"教材ディレクトリが見つかりません: {knowledge_dir}")
        knowledge_docs: dict[str, KnowledgeDocument] = {}
    else:
        knowledge_docs = load_knowledge_directory(knowledge_dir)
        if not knowledge_docs:
            issues.append(f"教材ディレクトリに *.md が1件もありません: {knowledge_dir}")

    if not chapters:
        issues.append("outline.yaml に章が1件も定義されていません")

    seen_numbers: dict[int, str] = {}
    seen_ids: set[str] = set()
    for chapter in chapters:
        if chapter.number in seen_numbers:
            issues.append(
                f"章番号 {chapter.number} が重複しています "
                f"({seen_numbers[chapter.number]} / {chapter.id})"
            )
        else:
            seen_numbers[chapter.number] = chapter.id

        if chapter.id in seen_ids:
            issues.append(f"章ID '{chapter.id}' が重複しています")
        seen_ids.add(chapter.id)

        if not chapter.source_files:
            issues.append(f"{chapter.id}: source_files が空です")
        for src in chapter.source_files:
            if src not in knowledge_docs:
                issues.append(f"{chapter.id}: 教材ファイルが見つかりません: {src}")

        for prereq in chapter.prerequisites:
            if prereq not in {c.id for c in chapters}:
                issues.append(f"{chapter.id}: 存在しない前提章を参照しています: {prereq}")

    numbers_sorted = sorted(seen_numbers)
    expected = list(range(1, len(numbers_sorted) + 1))
    if numbers_sorted != expected:
        issues.append(
            f"章番号が1から連番になっていません: {numbers_sorted} (期待値: {expected})"
        )

    glossary_terms = {g.term for g in glossary}
    for chapter in chapters:
        for term in chapter.key_terms:
            if glossary and term not in glossary_terms:
                issues.append(f"{chapter.id}: 用語集に無い重要語です: {term}")

    return issues
