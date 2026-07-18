from pathlib import Path

from book_agent.knowledge_loader import (
    KnowledgeLoadError,
    load_knowledge_directory,
    parse_knowledge_file,
    resolve_chapter_sources,
)


def test_parse_knowledge_file_frontmatter(fixture_repo: Path):
    path = fixture_repo / "knowledge" / "mini" / "01_a.md"
    doc = parse_knowledge_file(path)
    assert doc.title == "たとえ話その1"
    assert doc.order == 1
    assert doc.tags == ["demo"]
    assert doc.status == "reviewed"
    assert "概念A" in doc.body


def test_parse_knowledge_file_splits_sections(fixture_repo: Path):
    path = fixture_repo / "knowledge" / "mini" / "01_a.md"
    doc = parse_knowledge_file(path)
    headings = [s.heading for s in doc.sections if s.heading]
    assert "この章のゴール" in headings
    assert "図解" in headings
    assert "本文解説" in headings
    assert "よくある誤解" in headings


def test_load_knowledge_directory(fixture_repo: Path):
    docs = load_knowledge_directory(fixture_repo / "knowledge" / "mini")
    assert set(docs) == {"01_a.md", "02_b.md"}
    assert docs["01_a.md"].order == 1


def test_load_knowledge_directory_missing_dir_raises(tmp_path: Path):
    try:
        load_knowledge_directory(tmp_path / "does-not-exist")
        assert False, "expected KnowledgeLoadError"
    except KnowledgeLoadError:
        pass


def test_resolve_chapter_sources_reports_missing(fixture_repo: Path):
    docs = load_knowledge_directory(fixture_repo / "knowledge" / "mini")
    found, missing = resolve_chapter_sources(["01_a.md", "no_such_file.md"], docs)
    assert len(found) == 1
    assert missing == ["no_such_file.md"]


def test_parsing_never_writes_to_source_file(fixture_repo: Path):
    path = fixture_repo / "knowledge" / "mini" / "01_a.md"
    before = path.read_bytes()
    parse_knowledge_file(path)
    load_knowledge_directory(path.parent)
    after = path.read_bytes()
    assert before == after


def test_utf8_japanese_survives_roundtrip(fixture_repo: Path):
    path = fixture_repo / "knowledge" / "mini" / "01_a.md"
    doc = parse_knowledge_file(path)
    assert "概念Aと概念Bの関係を説明します" in doc.body
