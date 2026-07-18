from book_agent.illustration_planner import plan_illustrations
from book_agent.models import (
    BeginnerReview,
    ChapterPlan,
    IllustrationCandidate,
    PlannedVisual,
)

CHAPTER = ChapterPlan(
    id="chapter-03",
    number=3,
    title="テスト章",
    source_files=["03_x.md"],
    planned_visuals=[
        PlannedVisual(
            type="sequence",
            concept="DNSの問い合わせ",
            title="DNSの問い合わせ",
            elements=[{"id": "a", "label": "利用者"}, {"id": "b", "label": "DNS"}],
            relationships=[{"from": "a", "to": "b", "label": "問い合わせ"}],
        )
    ],
)


def test_plan_illustrations_uses_outline_visuals():
    specs = plan_illustrations(CHAPTER, review=None)
    assert len(specs) == 1
    assert specs[0].id == "fig-ch03-01"
    assert specs[0].type == "sequence"
    assert specs[0].chapter_id == "chapter-03"


def test_plan_illustrations_adds_llm_candidate_when_not_duplicate():
    review = BeginnerReview(
        chapter_id="chapter-03",
        illustration_candidates=[
            IllustrationCandidate(section="別の節", purpose="別の関係を見せる", recommended_type="concept_map")
        ],
    )
    specs = plan_illustrations(CHAPTER, review=review)
    assert len(specs) == 2
    assert specs[1].id == "fig-ch03-02"
    assert specs[1].type == "concept_map"


def test_plan_illustrations_skips_duplicate_llm_candidate():
    review = BeginnerReview(
        chapter_id="chapter-03",
        illustration_candidates=[
            IllustrationCandidate(section="DNSの問い合わせ", purpose="DNSの問い合わせ", recommended_type="flow")
        ],
    )
    specs = plan_illustrations(CHAPTER, review=review)
    assert len(specs) == 1  # duplicate of the outline visual, not added


def test_plan_illustrations_caps_at_max_per_chapter():
    review = BeginnerReview(
        chapter_id="chapter-03",
        illustration_candidates=[
            IllustrationCandidate(section=f"節{i}", purpose=f"目的{i}", recommended_type="flow") for i in range(5)
        ],
    )
    specs = plan_illustrations(CHAPTER, review=review, max_per_chapter=2)
    assert len(specs) == 2


def test_plan_illustrations_normalizes_unknown_type():
    chapter = ChapterPlan(
        id="chapter-09",
        number=9,
        title="未対応形式のテスト",
        source_files=["09_x.md"],
        planned_visuals=[PlannedVisual(type="mindmap", concept="未対応の図種")],
    )
    specs = plan_illustrations(chapter, review=None)
    assert specs[0].type == "flow"


def test_figure_ids_unique_within_chapter():
    review = BeginnerReview(
        chapter_id="chapter-03",
        illustration_candidates=[
            IllustrationCandidate(section="別の節A", purpose="A", recommended_type="flow"),
            IllustrationCandidate(section="別の節B", purpose="B", recommended_type="flow"),
        ],
    )
    specs = plan_illustrations(CHAPTER, review=review, max_per_chapter=5)
    ids = [s.id for s in specs]
    assert len(ids) == len(set(ids))
