from book_agent.beginner_reviewer import review_chapter, static_review
from book_agent.llm.base import parse_json_response
from book_agent.llm.mock_client import MockLLMClient
from book_agent.models import ChapterPlan

CHAPTER = ChapterPlan(
    id="chapter-01",
    number=1,
    title="テスト章",
    purpose="テスト",
    source_files=["01_a.md"],
    key_terms=["概念A", "概念B"],
)


def test_static_review_flags_missing_heading_and_summary():
    body = "見出しのない本文です。概念Aと概念Bについて説明します。"
    issues = static_review(body, CHAPTER)
    categories = {i.category for i in issues}
    assert "missing_heading" in categories
    assert "missing_summary" in categories


def test_static_review_flags_missing_key_term():
    body = "## 導入\n\n概念Aだけ説明します。\n\n## まとめ\n\n以上です。"
    issues = static_review(body, CHAPTER)
    missing_term_issues = [i for i in issues if i.category == "missing_key_term"]
    assert any(i.location == "概念B" for i in missing_term_issues)


def test_static_review_flags_long_sentence():
    long_sentence = "あ" * 150
    body = f"## 導入\n\n{long_sentence}。概念A、概念B。\n\n## まとめ\n\nおわり。"
    issues = static_review(body, CHAPTER)
    assert any(i.category == "long_sentence" for i in issues)


def test_static_review_flags_unbalanced_mermaid_fence():
    body = "## 図解\n\n```mermaid\ngraph LR\nA-->B\n\n## まとめ\n\nおわり。"
    issues = static_review(body, CHAPTER)
    assert any(i.category == "unbalanced_mermaid_fence" for i in issues)


def test_static_review_passes_clean_chapter():
    body = (
        "## 導入\n\n概念Aと概念Bについて短く説明します。\n\n"
        "## まとめ\n\n概念Aと概念Bの関係を振り返りました。"
    )
    issues = static_review(body, CHAPTER)
    categories = {i.category for i in issues}
    assert "missing_heading" not in categories
    assert "missing_summary" not in categories
    assert "missing_key_term" not in categories


def test_llm_review_parses_structured_json():
    response = (
        '{"chapter_id": "chapter-01", "difficulty_score": 3, '
        '"unexplained_terms": [{"term": "概念A", "location": "導入", "suggestion": "比喩を追加"}], '
        '"knowledge_gaps": [], "illustration_candidates": '
        '[{"section": "導入", "purpose": "関係を見せる", "recommended_type": "flow"}], '
        '"revision_suggestions": []}'
    )
    llm = MockLLMClient(default_response=response)
    review = review_chapter("## 導入\n\n本文\n\n## まとめ\n\nおわり", CHAPTER, llm)
    assert review.used_llm is True
    assert review.difficulty_score == 3
    assert review.unexplained_terms[0].term == "概念A"
    assert review.illustration_candidates[0].recommended_type == "flow"


def test_llm_review_falls_back_to_static_only_on_bad_json():
    llm = MockLLMClient(default_response="not json at all { broken")
    review = review_chapter("本文だけ", CHAPTER, llm)
    assert review.used_llm is False
    assert isinstance(review.static_issues, list)


def test_parse_json_response_handles_code_fence():
    text = '```json\n{"a": 1}\n```'
    parsed = parse_json_response(text)
    assert parsed == {"a": 1}


def test_parse_json_response_returns_none_and_logs(tmp_path):
    log_dir = tmp_path / "logs"
    parsed = parse_json_response("this is not json", log_dir=log_dir)
    assert parsed is None
    assert list(log_dir.glob("*.txt"))
