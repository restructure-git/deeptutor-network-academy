"""Turns the raw list of ChapterPlan (as loaded from outline.yaml) into the
final, validated build order.

Chapters are primarily ordered by ``number``, but prerequisites are checked
so a chapter never ends up before something it depends on — this catches
outline-authoring mistakes (e.g. chapter 3 listing chapter 5 as a
prerequisite) that plain numeric sorting would silently hide.
"""

from __future__ import annotations

from book_agent.models import ChapterPlan


class OutlineOrderError(Exception):
    pass


def build_chapter_sequence(chapters: list[ChapterPlan]) -> list[ChapterPlan]:
    ordered = sorted(chapters, key=lambda c: c.number)
    position = {c.id: i for i, c in enumerate(ordered)}

    problems = []
    for chapter in ordered:
        for prereq in chapter.prerequisites:
            if prereq not in position:
                problems.append(f"{chapter.id}: 未知の前提章 '{prereq}'")
                continue
            if position[prereq] > position[chapter.id]:
                problems.append(
                    f"{chapter.id} (第{chapter.number}章) は前提章 '{prereq}' より前に配置されています"
                )
    if problems:
        raise OutlineOrderError("; ".join(problems))

    return ordered
