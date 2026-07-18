from pathlib import Path

from book_agent import config
from book_agent.outline_builder import OutlineOrderError, build_chapter_sequence
from book_agent.project_loader import load_project, validate_project


def test_load_book_project_success(mini_project_dir: Path):
    issues = validate_project(mini_project_dir)
    assert issues == []


def test_load_project_reads_all_pieces(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    assert loaded.project.metadata.id == "mini-network"
    assert len(loaded.chapters) == 2
    assert len(loaded.glossary) == 3
    assert set(loaded.knowledge_docs) == {"01_a.md", "02_b.md"}


def test_validate_project_missing_book_yaml(tmp_path: Path):
    empty_dir = tmp_path / "no-such-project"
    empty_dir.mkdir()
    issues = validate_project(empty_dir)
    assert issues
    assert any("book.yaml" in i or "見つかりません" in i for i in issues)


def test_validate_project_detects_missing_source_file(mini_project_dir: Path):
    outline_path = mini_project_dir / "outline.yaml"
    text = outline_path.read_text(encoding="utf-8")
    text = text.replace("01_a.md", "99_does_not_exist.md")
    outline_path.write_text(text, encoding="utf-8")

    issues = validate_project(mini_project_dir)
    assert any("99_does_not_exist.md" in i for i in issues)


def test_validate_project_detects_duplicate_chapter_number(mini_project_dir: Path):
    outline_path = mini_project_dir / "outline.yaml"
    text = outline_path.read_text(encoding="utf-8")
    text = text.replace("number: 2", "number: 1", 1)
    outline_path.write_text(text, encoding="utf-8")

    issues = validate_project(mini_project_dir)
    assert any("重複" in i for i in issues)


def test_build_chapter_sequence_orders_by_number(mini_project_dir: Path):
    chapters = config.load_outline(mini_project_dir)
    ordered = build_chapter_sequence(chapters)
    assert [c.number for c in ordered] == [1, 2]


def test_build_chapter_sequence_rejects_out_of_order_prerequisite(mini_project_dir: Path):
    chapters = config.load_outline(mini_project_dir)
    # Make chapter 1 depend on chapter 2, which comes after it.
    chapters[0].prerequisites = ["chapter-02"]
    try:
        build_chapter_sequence(chapters)
        assert False, "expected OutlineOrderError"
    except OutlineOrderError:
        pass


def test_windows_style_project_path_loads(mini_project_dir: Path):
    windows_style = Path(str(mini_project_dir).replace("/", "\\"))
    issues = validate_project(windows_style)
    assert issues == []
