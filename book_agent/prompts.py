"""Loads prompt/document templates from ``book_agent/templates/`` and
renders them with ``string.Template`` (``$name`` placeholders).

Jinja2 is deliberately not used: this repo has no prior Python
dependencies installed, and ``$name`` substitution is enough for these
templates while avoiding a dependency neither DeepTutor nor the rest of
book_agent needs.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

TEMPLATES_DIR = Path(__file__).parent / "templates"


def render(relative_path: str, **kwargs: str) -> str:
    path = TEMPLATES_DIR / relative_path
    text = path.read_text(encoding="utf-8")
    return Template(text).safe_substitute(**kwargs)
