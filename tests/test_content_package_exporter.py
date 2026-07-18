from pathlib import Path

import yaml

from book_agent.book_builder import build_book
from book_agent.content_package_exporter import (
    build_claims,
    build_concepts,
    build_manifest,
    build_package_chapter,
    build_visual_specs,
)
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
