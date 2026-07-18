"""Dataclass models shared across book_agent.

Plain ``dataclasses`` are used instead of pydantic: this repository has no
existing Python dependencies installed (DeepTutor itself is not importable
here), so we keep the new book_agent layer on the standard library plus
PyYAML only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Project configuration (book.yaml)
# ---------------------------------------------------------------------------


@dataclass
class BookMetadata:
    id: str
    title: str
    subtitle: str = ""
    language: str = "ja"
    version: str = "0.1.0"


@dataclass
class AudienceProfile:
    description: str = ""
    assumed_knowledge: list[str] = field(default_factory=list)
    not_assumed: list[str] = field(default_factory=list)
    reading_level: str = "beginner"


@dataclass
class WritingPolicy:
    tone: str = ""
    style: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)


@dataclass
class PurposeSpec:
    primary: str = ""
    outcome: list[str] = field(default_factory=list)


@dataclass
class SourceConfig:
    knowledge_directory: str = "knowledge/network"
    source_policy: str = "local_only"


@dataclass
class GenerationConfig:
    llm_provider: str = "ollama"
    model: str = "qwen2.5:14b"
    temperature: float = 0.3
    allow_mock: bool = True
    overwrite_existing: bool = False
    base_url: str = "http://localhost:11434/v1"
    timeout_seconds: int = 180


@dataclass
class OutputConfig:
    directory: str = "outputs/network-beginner"
    formats: list[str] = field(default_factory=lambda: ["markdown"])
    include_table_of_contents: bool = True
    include_glossary: bool = True
    include_illustration_index: bool = True


@dataclass
class BookProject:
    metadata: BookMetadata
    audience: AudienceProfile
    writing: WritingPolicy
    purpose: PurposeSpec
    source: SourceConfig
    generation: GenerationConfig
    output: OutputConfig
    project_dir: Path
    repo_root: Path


# ---------------------------------------------------------------------------
# Outline (outline.yaml)
# ---------------------------------------------------------------------------


@dataclass
class PlannedVisual:
    type: str
    concept: str = ""
    title: str = ""
    caption: str = ""
    elements: list[dict[str, str]] = field(default_factory=list)
    relationships: list[dict[str, str]] = field(default_factory=list)
    columns: Optional[list[str]] = None


@dataclass
class ChapterPlan:
    id: str
    number: int
    title: str
    purpose: str = ""
    source_files: list[str] = field(default_factory=list)
    prerequisites: list[str] = field(default_factory=list)
    key_questions: list[str] = field(default_factory=list)
    key_terms: list[str] = field(default_factory=list)
    planned_visuals: list[PlannedVisual] = field(default_factory=list)
    target_words: int = 2000


# ---------------------------------------------------------------------------
# Chapter build artifacts
# ---------------------------------------------------------------------------


@dataclass
class ChapterDraft:
    chapter_id: str
    title: str
    body_markdown: str
    mode: str  # "assemble" | "generate"
    source_files_used: list[str] = field(default_factory=list)
    word_count: int = 0
    reused: bool = False


@dataclass
class UnexplainedTerm:
    term: str
    location: str = ""
    suggestion: str = ""


@dataclass
class IllustrationCandidate:
    section: str
    purpose: str
    recommended_type: str = "flow"


@dataclass
class StaticIssue:
    category: str
    message: str
    location: str = ""


@dataclass
class BeginnerReview:
    chapter_id: str
    difficulty_score: int = 0
    unexplained_terms: list[UnexplainedTerm] = field(default_factory=list)
    knowledge_gaps: list[str] = field(default_factory=list)
    illustration_candidates: list[IllustrationCandidate] = field(default_factory=list)
    revision_suggestions: list[str] = field(default_factory=list)
    static_issues: list[StaticIssue] = field(default_factory=list)
    used_llm: bool = False


VALID_ILLUSTRATION_TYPES = {
    "flow",
    "sequence",
    "concept_map",
    "comparison",
    "timeline",
    "layer",
}


@dataclass
class IllustrationSpec:
    id: str
    chapter_id: str
    section_title: str
    purpose: str
    type: str
    title: str = ""
    caption: str = ""
    alt_text: str = ""
    elements: list[dict[str, str]] = field(default_factory=list)
    relationships: list[dict[str, str]] = field(default_factory=list)
    columns: Optional[list[str]] = None
    mermaid_code: str = ""
    source_claims: list[str] = field(default_factory=list)
    status: str = "planned"  # planned | rendered | fallback | error


@dataclass
class GlossaryTerm:
    term: str
    reading: str = ""
    short_definition: str = ""
    first_chapter: str = ""
    aliases: list[str] = field(default_factory=list)
    avoid: list[str] = field(default_factory=list)


@dataclass
class ConsistencyIssue:
    severity: str  # "error" | "warning"
    category: str
    message: str
    location: str = ""


# ---------------------------------------------------------------------------
# Content package (structured export for reuse outside book_agent -- video,
# social media, slides, etc. See content_package_exporter.py.)
# ---------------------------------------------------------------------------


@dataclass
class PackageSection:
    id: str
    title: str
    explanation: str
    key_terms: list[str] = field(default_factory=list)
    misconceptions: list[str] = field(default_factory=list)
    visual_refs: list[str] = field(default_factory=list)
    # v2 (optional, section 9): reserved for a future per-section duration
    # estimate. No existing data source populates this yet -- always None
    # until one exists; present so downstream consumers can start reading
    # the key without an "unless" clause.
    estimated_duration: Optional[int] = None


@dataclass
class PackageChapter:
    id: str
    title: str
    learning_goal: list[str] = field(default_factory=list)
    core_message: str = ""
    sections: list[PackageSection] = field(default_factory=list)
    summary: list[str] = field(default_factory=list)
    # v2 additions (content-package-v2 dev instructions section 6). Fall
    # back to the manifest's project-wide defaults -- outline.yaml has no
    # per-chapter override mechanism for these yet.
    target_audience: str = ""
    reading_level: str = ""
    estimated_learning_time_minutes: int = 10
    # v2 optional (section 9): `prerequisite` reuses real data that already
    # existed on ChapterPlan (outline.yaml's own prerequisite chapter ids)
    # -- not a placeholder. `difficulty` has no existing source and stays
    # None until one exists.
    prerequisite: list[str] = field(default_factory=list)
    difficulty: Optional[str] = None


@dataclass
class ClaimEntry:
    id: str
    text: str
    source: str
    # v2 additions (section 7): which chapter/section this claim's sentence
    # was split from, plus a fact-checking status that is deliberately never
    # set to "verified" by this exporter -- see build_claims' docstring.
    chapter_id: str = ""
    section_id: str = ""
    verification_status: str = "unverified"


@dataclass
class VisualSpecEntry:
    id: str
    type: str
    chapter: str  # kept for v1 (beginner-content-studio) compatibility
    caption: Optional[str] = None
    status: str = ""
    # v2 additions (section 8). `chapter_id` duplicates `chapter` under the
    # name the v2 spec asks for; both are populated with the same value.
    chapter_id: str = ""
    section_id: str = ""
    purpose: str = ""
    # v2 optional (section 9): no existing source data; always None until
    # some future planning step can fill it in.
    visual_notes: Optional[str] = None


@dataclass
class ContentPackageManifest:
    project: str
    version: int
    generated_at: str
    language: str
    chapters: list[str] = field(default_factory=list)
    # v2 (content-package-v2 dev instructions sections 4-5). `schema_version`
    # is the new package-format version marker; `version` (above) is
    # unchanged and keeps its v1 meaning so v1 consumers checking it still
    # see what they expect.
    schema_version: int = 2
    target_audience: str = ""
    reading_level: str = ""
    default_learning_time_minutes: int = 10


@dataclass
class BuildResult:
    build_id: str
    started_at: str
    finished_at: str = ""
    project_id: str = ""
    mode: str = "assemble"
    model: str = ""
    chapters_generated: int = 0
    chapters_reused: int = 0
    illustration_count: int = 0
    warning_count: int = 0
    error_count: int = 0
    input_files: list[str] = field(default_factory=list)
    output_files: list[str] = field(default_factory=list)
    config_hash: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        return asdict(self)
