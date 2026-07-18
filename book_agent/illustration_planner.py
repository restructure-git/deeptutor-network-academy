"""Decides which figures a chapter should have and turns them into
IllustrationSpec objects (content not yet rendered to Mermaid -- see
mermaid_generator.py for that step).

Two sources of candidates:

1. ``chapter.planned_visuals`` from outline.yaml -- authored ahead of time,
   already carries the elements/relationships needed to render
   deterministically. Always included.
2. ``review.illustration_candidates`` -- suggested by beginner_reviewer's
   (optional) LLM pass. Only added if it doesn't duplicate a
   planned_visuals concept and the chapter is still under
   ``max_illustrations_per_chapter``. These candidates rarely carry
   elements/relationships, so mermaid_generator renders them as a
   single-node fallback -- good enough to flag "a figure was wanted here"
   without inventing content the review didn't provide.
"""

from __future__ import annotations

from book_agent.models import (
    VALID_ILLUSTRATION_TYPES,
    BeginnerReview,
    ChapterPlan,
    IllustrationSpec,
    PlannedVisual,
)

DEFAULT_MAX_PER_CHAPTER = 3


def _normalize(text: str) -> str:
    return "".join((text or "").split()).lower()


def _spec_from_planned_visual(chapter: ChapterPlan, visual: PlannedVisual, index: int) -> IllustrationSpec:
    fig_id = f"fig-ch{chapter.number:02d}-{index:02d}"
    fig_type = visual.type if visual.type in VALID_ILLUSTRATION_TYPES else "flow"
    title = visual.title or visual.concept or chapter.title
    caption = visual.caption or f"図{chapter.number}-{index} {title}"
    return IllustrationSpec(
        id=fig_id,
        chapter_id=chapter.id,
        section_title=visual.title or visual.concept,
        purpose=visual.concept or visual.title,
        type=fig_type,
        title=title,
        caption=caption,
        alt_text=f"{title}を示す図。詳細は本文とキャプションを参照。",
        elements=list(visual.elements),
        relationships=list(visual.relationships),
        columns=visual.columns,
        source_claims=[chapter.id],
        status="planned",
    )


def plan_illustrations(
    chapter: ChapterPlan,
    review: BeginnerReview | None,
    *,
    max_per_chapter: int = DEFAULT_MAX_PER_CHAPTER,
) -> list[IllustrationSpec]:
    specs: list[IllustrationSpec] = []
    seen_keys: set[str] = set()
    index = 1

    for visual in chapter.planned_visuals:
        if index > max_per_chapter:
            break
        spec = _spec_from_planned_visual(chapter, visual, index)
        specs.append(spec)
        seen_keys.add(_normalize(spec.purpose or spec.section_title))
        index += 1

    if review is not None:
        for candidate in review.illustration_candidates:
            if index > max_per_chapter:
                break
            key = _normalize(candidate.section or candidate.purpose)
            if not key or key in seen_keys:
                continue
            fig_type = (
                candidate.recommended_type
                if candidate.recommended_type in VALID_ILLUSTRATION_TYPES
                else "flow"
            )
            fig_id = f"fig-ch{chapter.number:02d}-{index:02d}"
            title = candidate.section or chapter.title
            specs.append(
                IllustrationSpec(
                    id=fig_id,
                    chapter_id=chapter.id,
                    section_title=candidate.section,
                    purpose=candidate.purpose,
                    type=fig_type,
                    title=title,
                    caption=f"図{chapter.number}-{index} {title}",
                    alt_text=f"{title}を示す図。詳細は本文とキャプションを参照。",
                    elements=[],
                    relationships=[],
                    source_claims=[chapter.id, "beginner_reviewer_candidate"],
                    status="planned",
                )
            )
            seen_keys.add(key)
            index += 1

    return specs
