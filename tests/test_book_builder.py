import hashlib
from pathlib import Path

from book_agent.book_builder import build_book
from book_agent.llm.mock_client import MockLLMClient
from book_agent.project_loader import load_project


def _hash_dir(path: Path) -> dict[str, str]:
    return {
        str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(path.rglob("*.md"))
    }


def test_build_book_assemble_mode_produces_expected_files(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="assemble")

    assert result.error_count == 0
    assert result.chapters_reused == 2
    assert result.chapters_generated == 0
    assert (build_dir / "book.md").exists()
    assert (build_dir / "glossary.md").exists()
    assert (build_dir / "illustration-index.md").exists()
    assert (build_dir / "chapters" / "01-01.md").exists()
    assert (build_dir / "chapters" / "02-02.md").exists()

    book_text = (build_dir / "book.md").read_text(encoding="utf-8")
    assert "概念A" in book_text
    assert "```mermaid" in book_text  # chapter 1's flow figure


def test_build_book_includes_at_least_two_mermaid_figures(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="assemble")
    assert result.illustration_count >= 2


def test_build_book_writes_valid_utf8_japanese(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    _, build_dir = build_book(loaded, mode="assemble")
    text = (build_dir / "book.md").read_text(encoding="utf-8")
    assert "概念Bと概念Cの関係" in text


def test_build_book_generate_mode_with_mock_llm(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    llm = MockLLMClient(default_response="生成されたテスト本文です。概念Aと概念Bを説明します。")
    result, build_dir = build_book(loaded, mode="generate", llm_client=llm)
    assert result.chapters_generated == 2
    assert result.chapters_reused == 0
    assert result.error_count == 0


def test_build_book_never_modifies_knowledge_source(mini_project_dir: Path):
    knowledge_dir = mini_project_dir.parent.parent / "knowledge" / "mini"
    before = _hash_dir(knowledge_dir)

    loaded = load_project(mini_project_dir)
    build_book(loaded, mode="assemble")

    after = _hash_dir(knowledge_dir)
    assert before == after


def test_build_book_does_not_overwrite_latest_without_flag(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result1, build_dir1 = build_book(loaded, mode="assemble", overwrite=True)
    latest_dir = build_dir1.parent.parent / "latest"
    first_report = (latest_dir / "build-report.json").read_text(encoding="utf-8")

    result2, build_dir2 = build_book(loaded, mode="assemble", overwrite=False)
    assert build_dir2 != build_dir1  # a new, distinct build directory was still created
    second_latest_report = (latest_dir / "build-report.json").read_text(encoding="utf-8")
    assert first_report == second_latest_report  # latest/ untouched
    assert any("更新しませんでした" in w for w in result2.warnings)


def test_build_book_overwrite_flag_refreshes_latest(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    result1, build_dir1 = build_book(loaded, mode="assemble", overwrite=True)
    result2, build_dir2 = build_book(loaded, mode="assemble", overwrite=True)
    latest_dir = build_dir2.parent.parent / "latest"
    latest_report = (latest_dir / "build-report.json").read_text(encoding="utf-8")
    assert result2.build_id in latest_report


def test_build_book_records_per_chapter_error_without_failing_whole_build(mini_project_dir: Path):
    loaded = load_project(mini_project_dir)
    # Point chapter 2 at a source file that doesn't exist -- this must be
    # recorded as an error in the build report, not raise out of build_book.
    loaded.chapters[1].source_files = ["does_not_exist.md"]

    result, build_dir = build_book(loaded, mode="assemble")

    assert result.error_count >= 1
    assert any("does_not_exist.md" in e for e in result.errors)
    # Chapter 1 still built successfully.
    assert (build_dir / "chapters" / "01-01.md").exists()
    assert not (build_dir / "chapters" / "02-02.md").exists()


def test_build_book_generate_mode_falls_back_to_assemble_on_llm_failure(mini_project_dir: Path):
    from book_agent.llm.base import LLMConnectionError
    from book_agent.llm.base import LLMClient as _LLMClient

    class AlwaysFailingClient(_LLMClient):
        def generate(self, prompt, *, system_prompt=None):
            raise LLMConnectionError("no server")

    loaded = load_project(mini_project_dir)
    result, build_dir = build_book(loaded, mode="generate", llm_client=AlwaysFailingClient())

    # Both chapters should still exist (assembled instead of generated).
    assert (build_dir / "chapters" / "01-01.md").exists()
    assert (build_dir / "chapters" / "02-02.md").exists()
    assert result.chapters_reused == 2
    assert any("フォールバック" in w for w in result.warnings)
