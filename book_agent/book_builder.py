"""Top-level orchestrator: project config -> chapters -> figures -> one
book.md, plus a build report. This is what ``book_agent build`` calls.

Output layout (see docs/book-project-format.md):

    outputs/<project-id>/
      builds/<build-id>/   -- every run, never overwritten
      latest/               -- a plain copy of the most recent build
                               (no symlink: those are fragile on Windows)

``latest/`` is only refreshed when it doesn't exist yet or ``overwrite=True``
is passed -- otherwise a build still runs and lands in ``builds/<id>/``, but
existing manuscripts under ``latest/`` are left untouched.
"""

from __future__ import annotations

import logging
import secrets
import shutil
import time
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from book_agent import prompts
from book_agent.beginner_reviewer import review_chapter
from book_agent.chapter_builder import ChapterGenerationError, build_chapter
from book_agent.config import config_hash
from book_agent.consistency_checker import check_book
from book_agent.content_package_exporter import export_content_package
from book_agent.illustration_planner import plan_illustrations
from book_agent.llm.base import LLMClient
from book_agent.mermaid_generator import generate_mermaid
from book_agent.models import BuildResult, ChapterDraft, IllustrationSpec
from book_agent.outline_builder import build_chapter_sequence
from book_agent.project_loader import LoadedProject

logger = logging.getLogger("book_agent.book_builder")


class BuildAbortedError(Exception):
    """Raised only for problems that make the whole build meaningless
    (e.g. no knowledge files at all) -- per-chapter failures never raise
    this; they're recorded in the BuildResult instead."""


def _new_build_id() -> str:
    # A trailing random suffix (not just a timestamp) keeps build directories
    # distinct even when two builds start within the same second, which
    # happens routinely in tests and can happen in real re-runs too.
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"


def _glossary_markdown(loaded: LoadedProject) -> str:
    if not loaded.glossary:
        return "（用語集は定義されていません）"
    lines = ["| 用語 | 読み | 説明 | 初出章 |", "| --- | --- | --- | --- |"]
    for term in sorted(loaded.glossary, key=lambda t: t.term):
        lines.append(f"| {term.term} | {term.reading} | {term.short_definition} | {term.first_chapter} |")
    return "\n".join(lines)


def _illustration_index_markdown(illustrations: list[IllustrationSpec]) -> str:
    if not illustrations:
        return "（図はありません）"
    lines = ["| 図ID | 章 | 種類 | キャプション | 状態 |", "| --- | --- | --- | --- | --- |"]
    for spec in illustrations:
        lines.append(f"| {spec.id} | {spec.chapter_id} | {spec.type} | {spec.caption} | {spec.status} |")
    return "\n".join(lines)


def _table_of_contents(chapters: list[ChapterDraft], chapter_plans_by_id: dict) -> str:
    lines = []
    for chapter in chapters:
        plan = chapter_plans_by_id.get(chapter.chapter_id)
        number = plan.number if plan else "?"
        lines.append(f"{number}. {chapter.title}")
    return "\n".join(lines)


def build_book(
    loaded: LoadedProject,
    *,
    mode: str = "assemble",
    overwrite: bool = False,
    llm_client: Optional[LLMClient] = None,
    review_with_llm: bool = False,
) -> tuple[BuildResult, Path]:
    project = loaded.project
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
    build_id = _new_build_id()
    result = BuildResult(
        build_id=build_id,
        started_at=started_at,
        project_id=project.metadata.id,
        mode=mode,
        model=project.generation.model if mode == "generate" else "",
        config_hash=config_hash(project.project_dir),
    )

    if not loaded.knowledge_docs:
        raise BuildAbortedError("教材ファイルが1件もありません。ビルドを中止します。")

    try:
        chapter_plans = build_chapter_sequence(loaded.chapters)
    except Exception as exc:  # noqa: BLE001 - outline ordering errors are user-facing
        raise BuildAbortedError(f"章構成の検証に失敗しました: {exc}") from exc

    output_root = project.repo_root / project.output.directory
    build_dir = output_root / "builds" / build_id
    chapters_dir = build_dir / "chapters"
    illustrations_dir = build_dir / "illustrations"
    specs_dir = illustrations_dir / "specs"
    logs_dir = build_dir / "logs"
    for d in (chapters_dir, specs_dir, logs_dir):
        d.mkdir(parents=True, exist_ok=True)

    glossary_by_term = {t.term: t for t in loaded.glossary}

    drafts: list[ChapterDraft] = []
    all_illustrations: list[IllustrationSpec] = []
    style = loaded.illustration_style

    for plan in chapter_plans:
        result.input_files.extend(f"{project.source.knowledge_directory}/{s}" for s in plan.source_files)

        review = None
        if review_with_llm and llm_client is not None:
            body_for_review = "\n\n".join(
                loaded.knowledge_docs[s].body for s in plan.source_files if s in loaded.knowledge_docs
            )
            review = review_chapter(body_for_review, plan, llm_client, log_dir=logs_dir)
            result.warning_count += len(review.static_issues)

        specs = plan_illustrations(plan, review)
        specs = [generate_mermaid(spec, style) for spec in specs]
        for spec in specs:
            if spec.status == "error":
                result.error_count += 1
            elif spec.status == "fallback":
                result.warning_count += 1
        all_illustrations.extend(specs)

        try:
            draft = build_chapter(
                plan,
                loaded.knowledge_docs,
                specs,
                glossary_by_term,
                mode=mode,
                project=project,
                llm_client=llm_client,
            )
        except ChapterGenerationError as exc:
            result.errors.append(str(exc))
            result.error_count += 1
            logger.error("章の生成に失敗しました: %s", exc)
            if mode == "generate":
                # Never leave a chapter out of the book silently: fall back
                # to assemble for this one chapter and say so in the report.
                try:
                    draft = build_chapter(
                        plan, loaded.knowledge_docs, specs, glossary_by_term,
                        mode="assemble", project=project, llm_client=None,
                    )
                    result.warnings.append(f"{plan.id}: generateモードが失敗したためassembleにフォールバックしました")
                    result.warning_count += 1
                except ChapterGenerationError as exc2:
                    result.errors.append(str(exc2))
                    result.error_count += 1
                    continue
            else:
                continue

        drafts.append(draft)
        if draft.reused:
            result.chapters_reused += 1
        else:
            result.chapters_generated += 1

        chapter_path = chapters_dir / f"{plan.number:02d}-{plan.id.replace('chapter-', '')}.md"
        chapter_path.write_text(draft.body_markdown, encoding="utf-8")
        result.output_files.append(str(chapter_path.relative_to(output_root)))

    result.illustration_count = len(all_illustrations)

    consistency_issues = check_book(drafts, chapter_plans, all_illustrations, loaded.glossary)
    for issue in consistency_issues:
        if issue.severity == "error":
            result.error_count += 1
            result.errors.append(f"[{issue.category}] {issue.message} ({issue.location})")
        else:
            result.warning_count += 1
            result.warnings.append(f"[{issue.category}] {issue.message} ({issue.location})")

    chapter_plans_by_id = {c.id: c for c in chapter_plans}
    book_markdown = prompts.render(
        "book.md.j2",
        book_title=project.metadata.title,
        book_subtitle=project.metadata.subtitle,
        table_of_contents=(
            "## 目次\n\n" + _table_of_contents(drafts, chapter_plans_by_id)
            if project.output.include_table_of_contents
            else ""
        ),
        chapters="\n\n---\n\n".join(d.body_markdown for d in drafts),
        glossary_section=(
            "## 用語集\n\n" + _glossary_markdown(loaded) if project.output.include_glossary else ""
        ),
        illustration_index_section=(
            "## 図解一覧\n\n" + _illustration_index_markdown(all_illustrations)
            if project.output.include_illustration_index
            else ""
        ),
    )

    book_path = build_dir / "book.md"
    book_path.write_text(book_markdown, encoding="utf-8")
    result.output_files.append(str(book_path.relative_to(output_root)))

    glossary_path = build_dir / "glossary.md"
    glossary_path.write_text(_glossary_markdown(loaded), encoding="utf-8")
    result.output_files.append(str(glossary_path.relative_to(output_root)))

    illustration_index_path = build_dir / "illustration-index.md"
    illustration_index_path.write_text(_illustration_index_markdown(all_illustrations), encoding="utf-8")
    result.output_files.append(str(illustration_index_path.relative_to(output_root)))

    for spec in all_illustrations:
        spec_path = specs_dir / f"{spec.id}.yaml"
        _write_illustration_spec(spec_path, spec)
        result.output_files.append(str(spec_path.relative_to(output_root)))

    try:
        package_files, package_issues = export_content_package(
            project=project,
            chapters=chapter_plans,
            knowledge_docs=loaded.knowledge_docs,
            glossary=loaded.glossary,
            illustrations=all_illustrations,
            build_dir=build_dir,
            generated_at=started_at,
        )
        result.output_files.extend(str(p.relative_to(output_root)) for p in package_files)
        for issue in package_issues:
            if issue.severity == "error":
                result.error_count += 1
                result.errors.append(f"[content-package:{issue.category}] {issue.message} ({issue.location})")
            else:
                result.warning_count += 1
                result.warnings.append(f"[content-package:{issue.category}] {issue.message} ({issue.location})")
    except Exception as exc:  # noqa: BLE001 - a content-package bug must not fail the whole build
        result.warnings.append(f"content-package の生成に失敗しました: {exc}")
        result.warning_count += 1
        logger.error("content-package の生成に失敗しました", exc_info=True)

    result.finished_at = time.strftime("%Y-%m-%dT%H:%M:%S")

    report_path = build_dir / "build-report.json"
    report_path.write_text(_json_dumps(result.to_dict()), encoding="utf-8")
    result.output_files.append(str(report_path.relative_to(output_root)))

    latest_dir = output_root / "latest"
    if overwrite or not latest_dir.exists():
        if latest_dir.exists():
            shutil.rmtree(latest_dir)
        shutil.copytree(build_dir, latest_dir)
    else:
        result.warnings.append(
            f"outputs/{project.metadata.id}/latest/ は既に存在するため更新しませんでした "
            f"(--overwrite を指定すると更新されます)。新しいビルドは {build_dir} にあります。"
        )

    return result, build_dir


def _write_illustration_spec(path: Path, spec: IllustrationSpec) -> None:
    import yaml

    path.write_text(
        yaml.safe_dump(asdict(spec), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def _json_dumps(data) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2)
