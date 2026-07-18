from pathlib import Path

import yaml

from book_agent.book_builder import build_book
from book_agent.content_package_exporter import (
    build_claims,
    build_concepts,
    build_manifest,
    build_package_chapter,
    build_visual_specs,
    validate_content_package,
)
from book_agent.models import ClaimEntry, ContentPackageManifest, PackageChapter, VisualSpecEntry
from book_agent.project_loader import load_project


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_build_book_assemble_mode_still_produces_expected_markdown_files(mini_project_dir: Path):
    """Guards against a regression in the untouched assemble pipeline."""
    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="assemble")

    assert result.error_count == 0
    assert result.chapters_reused == 2
    assert (build_dir / "book.md").exists()
    assert (build_dir / "glossary.md").exists()


def test_build_book_writes_content_package(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="assemble")

    package_dir = build_dir / "content-package"
    assert (package_dir / "manifest.yaml").exists()
    assert (package_dir / "glossary.yaml").exists()
    assert (package_dir / "concepts.yaml").exists()
    assert (package_dir / "claims.yaml").exists()
    assert (package_dir / "visual-specs.yaml").exists()
    assert (package_dir / "chapters" / "chapter-01.yaml").exists()
    assert (package_dir / "chapters" / "chapter-02.yaml").exists()
    assert result.error_count == 0
    assert not any("content-package" in w for w in result.warnings)


def test_content_package_files_are_included_in_build_report(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="assemble")
    package_outputs = [f for f in result.output_files if "content-package" in f]
    assert len(package_outputs) == 7  # manifest + glossary + concepts + claims + visuals + 2 chapters


def test_manifest_lists_chapters_in_number_order(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    manifest = build_manifest(loaded.project, loaded.chapters, generated_at="2026-01-01T00:00:00")
    assert manifest.project == "mini-network"
    assert manifest.language == "ja"
    assert manifest.chapters == ["chapter-01", "chapter-02"]


def test_build_package_chapter_extracts_learning_goal_and_core_message(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-01")
    package_chapter = build_package_chapter(chapter, loaded.knowledge_docs, illustrations=[])

    assert package_chapter.learning_goal == ["概念Aと概念Bの関係を理解する"]
    assert package_chapter.core_message == chapter.purpose
    assert package_chapter.summary  # auto-summary reused, never empty


def test_build_package_chapter_extracts_misconceptions_and_key_terms(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-02")
    package_chapter = build_package_chapter(chapter, loaded.knowledge_docs, illustrations=[])

    misconceptions_section = next(s for s in package_chapter.sections if s.id == "misconceptions")
    assert misconceptions_section.misconceptions
    assert "概念Bと無関係" in misconceptions_section.misconceptions[0]

    explanation_section = next(s for s in package_chapter.sections if s.id == "explanation")
    assert "概念B" in explanation_section.key_terms
    assert "概念C" in explanation_section.key_terms


def test_build_package_chapter_attaches_visual_refs_to_diagram_section(mini_project_dir: Path):
    from book_agent.illustration_planner import plan_illustrations
    from book_agent.mermaid_generator import generate_mermaid

    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-01")

    specs = plan_illustrations(chapter, review=None)
    specs = [generate_mermaid(s, loaded.illustration_style) for s in specs]
    package_chapter = build_package_chapter(chapter, loaded.knowledge_docs, specs)

    diagram_section = next(s for s in package_chapter.sections if s.id == "diagram")
    assert diagram_section.visual_refs == [spec.id for spec in specs]


def test_build_claims_splits_sentences_and_records_source_file(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    claims = build_claims(loaded.chapters, loaded.knowledge_docs, loaded.project.source.knowledge_directory)

    assert len(claims) >= 4
    assert all(c.text.endswith("。") for c in claims)
    assert all(c.id.startswith("claim-") for c in claims)
    assert claims[0].source == "knowledge/mini/01_a.md"
    # ids are unique and sequential
    assert [c.id for c in claims] == [f"claim-{i:03d}" for i in range(1, len(claims) + 1)]


def test_build_concepts_returns_sorted_unique_glossary_terms(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    concepts = build_concepts(loaded.glossary)
    assert concepts == sorted({t.term for t in loaded.glossary})


def test_build_visual_specs_maps_illustration_fields(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    _result, build_dir = build_book(loaded, mode="assemble")
    visuals = _load_yaml(build_dir / "content-package" / "visual-specs.yaml")["visuals"]
    assert any(v["id"] == "fig-ch01-01" and v["chapter"] == "chapter-01" for v in visuals)


def test_content_package_yaml_files_all_parse_as_valid_yaml(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    _result, build_dir = build_book(loaded, mode="assemble")
    package_dir = build_dir / "content-package"

    for path in package_dir.rglob("*.yaml"):
        data = _load_yaml(path)
        assert data is not None


def test_content_package_survives_a_per_chapter_build_error(mini_project_dir: Path):
    """Consistent with the rest of book_builder: a single bad chapter must
    not take down the content-package export for the chapters that did
    succeed."""
    loaded = load_project(mini_project_dir)
    loaded.chapters[1].source_files = ["does_not_exist.md"]

    result, build_dir = build_book(loaded, mode="assemble")

    assert result.error_count >= 1
    package_dir = build_dir / "content-package"
    assert (package_dir / "manifest.yaml").exists()
    assert (package_dir / "chapters" / "chapter-01.yaml").exists()


def test_build_book_never_modifies_knowledge_source_with_content_package_enabled(mini_project_dir: Path):
    import hashlib

    knowledge_dir = mini_project_dir.parent.parent / "knowledge" / "mini"
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in knowledge_dir.glob("*.md")}

    loaded = load_project(mini_project_dir)
    build_book(loaded, mode="assemble")

    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in knowledge_dir.glob("*.md")}
    assert before == after


# ---------------------------------------------------------------------------
# Schema v2
# ---------------------------------------------------------------------------


def test_manifest_has_schema_version_2(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    manifest = build_manifest(loaded.project, loaded.chapters, generated_at="2026-01-01T00:00:00")
    assert manifest.schema_version == 2


def test_manifest_v1_fields_are_unchanged(mini_project_dir: Path):
    """v1 consumers (beginner-content-studio) read project/version/language/
    chapters as before -- these must keep their v1 shape and values."""
    loaded = load_project(mini_project_dir)
    manifest = build_manifest(loaded.project, loaded.chapters, generated_at="2026-01-01T00:00:00")
    assert manifest.project == "mini-network"
    assert manifest.version == 1
    assert manifest.language == "ja"
    assert manifest.chapters == ["chapter-01", "chapter-02"]


def test_manifest_includes_target_audience_and_reading_level_from_book_yaml(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    manifest = build_manifest(loaded.project, loaded.chapters)
    # tests/fixtures/repo/projects/mini-network/book.yaml: audience.description
    # = "テスト用の読者", audience.reading_level = "beginner"
    assert manifest.target_audience == "テスト用の読者"
    assert manifest.reading_level == "beginner"
    assert manifest.default_learning_time_minutes == 10


def test_package_chapter_includes_v2_metadata_fields(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-01")

    package_chapter = build_package_chapter(
        chapter, loaded.knowledge_docs, illustrations=[],
        target_audience="テスト用の読者", reading_level="beginner", estimated_learning_time_minutes=15,
    )

    assert package_chapter.target_audience == "テスト用の読者"
    assert package_chapter.reading_level == "beginner"
    assert package_chapter.estimated_learning_time_minutes == 15
    assert package_chapter.difficulty is None


def test_package_chapter_prerequisite_reuses_outline_prerequisites(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-02")  # outline.yaml: prerequisites: [chapter-01]

    package_chapter = build_package_chapter(chapter, loaded.knowledge_docs, illustrations=[])

    assert package_chapter.prerequisite == ["chapter-01"]


def test_package_section_estimated_duration_is_none(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-01")
    package_chapter = build_package_chapter(chapter, loaded.knowledge_docs, illustrations=[])
    assert all(section.estimated_duration is None for section in package_chapter.sections)


def test_build_claims_includes_chapter_id_and_section_id(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    claims = build_claims(loaded.chapters, loaded.knowledge_docs, loaded.project.source.knowledge_directory)

    assert all(c.chapter_id for c in claims)
    assert all(c.section_id == "explanation" for c in claims)
    assert any(c.chapter_id == "chapter-01" for c in claims)
    assert any(c.chapter_id == "chapter-02" for c in claims)


def test_build_claims_verification_status_is_always_unverified(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    claims = build_claims(loaded.chapters, loaded.knowledge_docs, loaded.project.source.knowledge_directory)
    assert all(c.verification_status == "unverified" for c in claims)


def test_claim_v1_fields_are_unchanged(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    claims = build_claims(loaded.chapters, loaded.knowledge_docs, loaded.project.source.knowledge_directory)
    assert claims[0].id == "claim-001"
    assert claims[0].source == "knowledge/mini/01_a.md"
    assert claims[0].text.endswith("。")


def test_build_visual_specs_includes_purpose_chapter_id_and_section_id(mini_project_dir: Path):
    from book_agent.illustration_planner import plan_illustrations
    from book_agent.mermaid_generator import generate_mermaid

    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-01")
    specs = [generate_mermaid(s, loaded.illustration_style) for s in plan_illustrations(chapter, review=None)]

    visuals = build_visual_specs(specs, loaded.chapters, loaded.knowledge_docs)

    assert visuals[0].chapter_id == "chapter-01"
    assert visuals[0].section_id == "diagram"  # chapter-01's fixture has a "図解" heading
    assert visuals[0].purpose  # non-empty: falls back to spec.title when spec.purpose is unset
    assert visuals[0].chapter == visuals[0].chapter_id  # v1 field kept in sync with the v2 one


def test_build_visual_specs_caption_is_null_when_empty(mini_project_dir: Path):
    from book_agent.models import IllustrationSpec

    loaded = load_project(mini_project_dir)
    spec = IllustrationSpec(
        id="fig-x", chapter_id="chapter-01", section_title="x", purpose="p", type="flow", caption="",
    )
    visuals = build_visual_specs([spec], loaded.chapters, loaded.knowledge_docs)
    assert visuals[0].caption is None


def test_build_visual_specs_section_id_empty_when_chapter_has_no_diagram_section(mini_project_dir: Path):
    from book_agent.illustration_planner import plan_illustrations
    from book_agent.mermaid_generator import generate_mermaid

    loaded = load_project(mini_project_dir)
    chapter = next(c for c in loaded.chapters if c.id == "chapter-02")  # fixture has no "図解" heading
    specs = [generate_mermaid(s, loaded.illustration_style) for s in plan_illustrations(chapter, review=None)]

    visuals = build_visual_specs(specs, loaded.chapters, loaded.knowledge_docs)

    assert visuals[0].section_id == ""


def test_v2_content_package_round_trips_through_real_build(mini_project_dir: Path):
    """End-to-end: the actual files on disk carry the v2 fields, not just
    the in-memory dataclasses."""
    loaded = load_project(mini_project_dir)
    _result, build_dir = build_book(loaded, mode="assemble")
    package_dir = build_dir / "content-package"

    manifest = _load_yaml(package_dir / "manifest.yaml")
    assert manifest["schema_version"] == 2
    assert manifest["reading_level"] == "beginner"

    chapter = _load_yaml(package_dir / "chapters" / "chapter-01.yaml")
    assert chapter["reading_level"] == "beginner"
    assert chapter["estimated_learning_time_minutes"] == 10

    claims = _load_yaml(package_dir / "claims.yaml")["claims"]
    assert claims[0]["chapter_id"] == "chapter-01"
    assert claims[0]["verification_status"] == "unverified"


# ---------------------------------------------------------------------------
# validate_content_package
# ---------------------------------------------------------------------------


def _valid_manifest(**overrides) -> ContentPackageManifest:
    base = dict(
        project="p", version=1, generated_at="2026-01-01T00:00:00", language="ja", chapters=["chapter-01"],
        schema_version=2, target_audience="beginner", reading_level="beginner", default_learning_time_minutes=10,
    )
    base.update(overrides)
    return ContentPackageManifest(**base)


def _valid_chapter(**overrides) -> PackageChapter:
    base = dict(
        id="chapter-01", title="t", reading_level="beginner", estimated_learning_time_minutes=10,
    )
    base.update(overrides)
    return PackageChapter(**base)


def test_validate_content_package_passes_for_valid_data():
    manifest = _valid_manifest()
    chapters = [_valid_chapter()]
    claims = [ClaimEntry(id="claim-001", text="t", source="s", chapter_id="chapter-01")]
    visuals = [VisualSpecEntry(id="fig-1", type="flow", chapter="chapter-01", chapter_id="chapter-01")]

    assert validate_content_package(manifest, chapters, claims, visuals) == []


def test_validate_content_package_detects_wrong_schema_version():
    manifest = _valid_manifest(schema_version=1)
    issues = validate_content_package(manifest, [_valid_chapter()], [], [])
    assert any(i.category == "schema_version" for i in issues)


def test_validate_content_package_detects_dangling_claim_chapter_ref():
    manifest = _valid_manifest()
    claims = [ClaimEntry(id="claim-001", text="t", source="s", chapter_id="chapter-99")]
    issues = validate_content_package(manifest, [_valid_chapter()], claims, [])
    assert any(i.category == "claim_chapter_ref" for i in issues)


def test_validate_content_package_detects_dangling_visual_chapter_ref():
    manifest = _valid_manifest()
    visuals = [VisualSpecEntry(id="fig-1", type="flow", chapter="chapter-99", chapter_id="chapter-99")]
    issues = validate_content_package(manifest, [_valid_chapter()], [], visuals)
    assert any(i.category == "visual_chapter_ref" for i in issues)


def test_validate_content_package_detects_negative_manifest_learning_time():
    manifest = _valid_manifest(default_learning_time_minutes=-5)
    issues = validate_content_package(manifest, [_valid_chapter()], [], [])
    assert any(i.category == "learning_time" for i in issues)


def test_validate_content_package_detects_negative_chapter_learning_time():
    manifest = _valid_manifest()
    chapters = [_valid_chapter(estimated_learning_time_minutes=-1)]
    issues = validate_content_package(manifest, chapters, [], [])
    assert any(i.category == "learning_time" and i.location == "chapter-01" for i in issues)


def test_validate_content_package_detects_empty_reading_level():
    manifest = _valid_manifest(reading_level="")
    chapters = [_valid_chapter(reading_level="")]
    issues = validate_content_package(manifest, chapters, [], [])
    reading_level_issues = [i for i in issues if i.category == "reading_level"]
    assert len(reading_level_issues) == 2  # one for the manifest, one for the chapter


def test_export_content_package_issues_are_merged_into_build_result(mini_project_dir: Path):
    """Integration: a genuinely valid mini-network build has zero
    content-package validation issues by the time build_book returns."""
    loaded = load_project(mini_project_dir)
    result, _build_dir = build_book(loaded, mode="assemble")
    assert not any("content-package" in w for w in result.warnings)
    assert not any("content-package" in e for e in result.errors)
