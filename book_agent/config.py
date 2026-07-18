"""Loads and validates a book project's YAML configuration files.

A project directory (e.g. ``projects/network-beginner``) is expected to
contain ``book.yaml`` and, optionally, ``outline.yaml``, ``glossary.yaml``
and ``illustration_style.yaml``. Nothing here touches ``knowledge/`` or
``data/`` — those belong to the existing DeepTutor project.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from book_agent.models import (
    AudienceProfile,
    BookMetadata,
    BookProject,
    ChapterPlan,
    GenerationConfig,
    GlossaryTerm,
    OutputConfig,
    PlannedVisual,
    PurposeSpec,
    SourceConfig,
    WritingPolicy,
)


class ProjectConfigError(Exception):
    """Raised for missing files or missing required fields.

    Carries a list of human-readable problems so callers (CLI ``validate``)
    can print everything wrong at once instead of failing on the first
    issue.
    """

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("; ".join(issues))


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ProjectConfigError([f"設定ファイルが見つかりません: {path}"])
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ProjectConfigError([f"{path} はYAMLのマッピングである必要があります"])
    return data


def find_repo_root(project_dir: Path) -> Path:
    """Repo root is the parent of the ``projects/`` directory holding this project."""
    for parent in [project_dir, *project_dir.parents]:
        if parent.name == "projects":
            return parent.parent
    # Fallback: two levels up from the project dir (projects/<id>/..)
    return project_dir.parent.parent


def load_book_project(project_dir: Path) -> BookProject:
    project_dir = Path(project_dir)
    issues: list[str] = []
    data = _read_yaml(project_dir / "book.yaml")

    book = data.get("book", {})
    for required in ("id", "title"):
        if not book.get(required):
            issues.append(f"book.{required} が未設定です")

    audience_raw = data.get("audience", {})
    writing_raw = data.get("writing", {})
    purpose_raw = data.get("purpose", {})
    source_raw = data.get("source", {})
    generation_raw = data.get("generation", {})
    output_raw = data.get("output", {})

    if issues:
        raise ProjectConfigError(issues)

    metadata = BookMetadata(
        id=book["id"],
        title=book["title"],
        subtitle=book.get("subtitle", ""),
        language=book.get("language", "ja"),
        version=str(book.get("version", "0.1.0")),
    )
    audience = AudienceProfile(
        description=audience_raw.get("description", ""),
        assumed_knowledge=list(audience_raw.get("assumed_knowledge", []) or []),
        not_assumed=list(audience_raw.get("not_assumed", []) or []),
        reading_level=audience_raw.get("reading_level", "beginner"),
    )
    writing = WritingPolicy(
        tone=writing_raw.get("tone", ""),
        style=list(writing_raw.get("style", []) or []),
        forbidden=list(writing_raw.get("forbidden", []) or []),
    )
    purpose = PurposeSpec(
        primary=purpose_raw.get("primary", ""),
        outcome=list(purpose_raw.get("outcome", []) or []),
    )
    source = SourceConfig(
        knowledge_directory=source_raw.get("knowledge_directory", "knowledge/network"),
        source_policy=source_raw.get("source_policy", "local_only"),
    )
    generation = GenerationConfig(
        llm_provider=generation_raw.get("llm_provider", "ollama"),
        model=generation_raw.get("model", "qwen2.5:14b"),
        temperature=float(generation_raw.get("temperature", 0.3)),
        allow_mock=bool(generation_raw.get("allow_mock", True)),
        overwrite_existing=bool(generation_raw.get("overwrite_existing", False)),
        base_url=generation_raw.get("base_url", "http://localhost:11434/v1"),
        timeout_seconds=int(generation_raw.get("timeout_seconds", 180)),
    )
    output = OutputConfig(
        directory=output_raw.get("directory", f"outputs/{metadata.id}"),
        formats=list(output_raw.get("formats", ["markdown"]) or ["markdown"]),
        include_table_of_contents=bool(output_raw.get("include_table_of_contents", True)),
        include_glossary=bool(output_raw.get("include_glossary", True)),
        include_illustration_index=bool(output_raw.get("include_illustration_index", True)),
    )

    repo_root = find_repo_root(project_dir)

    return BookProject(
        metadata=metadata,
        audience=audience,
        writing=writing,
        purpose=purpose,
        source=source,
        generation=generation,
        output=output,
        project_dir=project_dir,
        repo_root=repo_root,
    )


def _visual_from_dict(raw: dict[str, Any]) -> PlannedVisual:
    return PlannedVisual(
        type=raw.get("type", "flow"),
        concept=raw.get("concept", ""),
        title=raw.get("title", ""),
        caption=raw.get("caption", ""),
        elements=list(raw.get("elements", []) or []),
        relationships=list(raw.get("relationships", []) or []),
        columns=raw.get("columns"),
    )


def load_outline(project_dir: Path) -> list[ChapterPlan]:
    path = Path(project_dir) / "outline.yaml"
    data = _read_yaml(path)
    chapters_raw = data.get("chapters", []) or []
    chapters: list[ChapterPlan] = []
    issues: list[str] = []
    for i, raw in enumerate(chapters_raw):
        if not raw.get("id") or raw.get("number") is None or not raw.get("title"):
            issues.append(f"outline.yaml の {i} 番目の章に id/number/title が不足しています")
            continue
        chapters.append(
            ChapterPlan(
                id=raw["id"],
                number=int(raw["number"]),
                title=raw["title"],
                purpose=raw.get("purpose", ""),
                source_files=list(raw.get("source_files", []) or []),
                prerequisites=list(raw.get("prerequisites", []) or []),
                key_questions=list(raw.get("key_questions", []) or []),
                key_terms=list(raw.get("key_terms", []) or []),
                planned_visuals=[_visual_from_dict(v) for v in raw.get("planned_visuals", []) or []],
                target_words=int(raw.get("target_words", 2000)),
            )
        )
    if issues:
        raise ProjectConfigError(issues)
    return chapters


def load_glossary(project_dir: Path) -> list[GlossaryTerm]:
    path = Path(project_dir) / "glossary.yaml"
    if not path.exists():
        return []
    data = _read_yaml(path)
    terms_raw = data.get("terms", []) or []
    terms = []
    for raw in terms_raw:
        terms.append(
            GlossaryTerm(
                term=raw.get("term", ""),
                reading=raw.get("reading", ""),
                short_definition=raw.get("short_definition", ""),
                first_chapter=raw.get("first_chapter", ""),
                aliases=list(raw.get("aliases", []) or []),
                avoid=list(raw.get("avoid", []) or []),
            )
        )
    return terms


def load_illustration_style(project_dir: Path) -> dict[str, Any]:
    path = Path(project_dir) / "illustration_style.yaml"
    if not path.exists():
        return {"style": {}, "beginner_rules": []}
    return _read_yaml(path)


def config_hash(project_dir: Path) -> str:
    """Stable hash of all YAML config files, stored in the build report."""
    h = hashlib.sha256()
    for name in ("book.yaml", "outline.yaml", "glossary.yaml", "illustration_style.yaml"):
        path = Path(project_dir) / name
        if path.exists():
            h.update(name.encode("utf-8"))
            h.update(path.read_bytes())
    return h.hexdigest()[:16]
