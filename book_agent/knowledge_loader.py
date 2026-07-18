"""Reads the existing 17-chapter knowledge base as plain files.

Never writes to ``knowledge/``. Parses the ``---`` YAML frontmatter each
chapter already has (title/order/tags/status) plus the Markdown body, split
into ``##``-level sections so downstream code (beginner_reviewer,
illustration_planner) can reason about individual sections without a full
Markdown parser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?\n)---\s*\n?", re.DOTALL)


@dataclass
class KnowledgeSection:
    heading: str
    level: int
    body: str


@dataclass
class KnowledgeDocument:
    path: Path
    filename: str
    title: str
    order: int
    tags: list[str]
    status: str
    body: str  # markdown after frontmatter, verbatim
    sections: list[KnowledgeSection] = field(default_factory=list)


class KnowledgeLoadError(Exception):
    pass


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw_meta = match.group(1)
    meta = yaml.safe_load(raw_meta) or {}
    body = text[match.end() :]
    return meta, body


def _split_sections(body: str) -> list[KnowledgeSection]:
    """Split on '## ' headings (h2). The intro before the first '##' is
    kept as a section with an empty heading so no content is dropped."""
    lines = body.split("\n")
    sections: list[KnowledgeSection] = []
    current_heading = ""
    current_level = 0
    current_lines: list[str] = []

    def flush():
        if current_lines and any(l.strip() for l in current_lines):
            sections.append(
                KnowledgeSection(
                    heading=current_heading,
                    level=current_level,
                    body="\n".join(current_lines).strip("\n"),
                )
            )

    heading_re = re.compile(r"^(#{1,6})\s+(.*)$")
    for line in lines:
        m = heading_re.match(line)
        if m and len(m.group(1)) >= 2:  # h2+ starts a new section
            flush()
            current_level = len(m.group(1))
            current_heading = m.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)
    flush()
    return sections


def parse_knowledge_file(path: Path) -> KnowledgeDocument:
    text = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(text)
    return KnowledgeDocument(
        path=path,
        filename=path.name,
        title=str(meta.get("title", path.stem)),
        order=int(meta.get("order", 0) or 0),
        tags=list(meta.get("tags", []) or []),
        status=str(meta.get("status", "")),
        body=body,
        sections=_split_sections(body),
    )


def load_knowledge_directory(directory: Path) -> dict[str, KnowledgeDocument]:
    """Returns {filename: KnowledgeDocument} for every *.md file, sorted by
    filename for a deterministic iteration order elsewhere."""
    directory = Path(directory)
    if not directory.is_dir():
        raise KnowledgeLoadError(f"教材ディレクトリが見つかりません: {directory}")
    docs: dict[str, KnowledgeDocument] = {}
    for path in sorted(directory.glob("*.md")):
        docs[path.name] = parse_knowledge_file(path)
    return docs


def resolve_chapter_sources(
    source_files: list[str], docs: dict[str, KnowledgeDocument]
) -> tuple[list[KnowledgeDocument], list[str]]:
    """Returns (found_documents, missing_filenames)."""
    found = []
    missing = []
    for name in source_files:
        doc = docs.get(name)
        if doc is None:
            missing.append(name)
        else:
            found.append(doc)
    return found, missing
