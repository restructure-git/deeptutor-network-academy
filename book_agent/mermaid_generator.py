"""Renders an IllustrationSpec's elements/relationships into Mermaid syntax
(or, for the ``comparison`` type, a plain Markdown table -- Mermaid has no
good native way to show a beginner-friendly two-column comparison).

Everything here is deterministic and offline: it works from the
``elements``/``relationships`` already present on the spec (either authored
in outline.yaml, or filled in by an LLM step upstream). No network calls
happen in this module. A broken/unknown spec always degrades to a minimal
valid diagram rather than failing the whole build -- see ``generate_mermaid``.
"""

from __future__ import annotations

import re

from book_agent.models import VALID_ILLUSTRATION_TYPES, IllustrationSpec

_NODE_ID_SAFE_RE = re.compile(r"[^0-9A-Za-z_]")
_LABEL_STRIP_RE = re.compile(r'["\[\]{}|`]')


def _safe_node_id(raw: str, fallback: str) -> str:
    cleaned = _NODE_ID_SAFE_RE.sub("_", raw or fallback).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"n_{cleaned}"
    return cleaned


def _safe_label(raw: str, max_len: int) -> str:
    label = _LABEL_STRIP_RE.sub("", (raw or "").replace("\n", " ")).strip()
    if not label:
        label = "(no label)"
    if len(label) > max_len:
        label = label[: max_len - 1] + "…"
    return label


def _style_settings(style: dict) -> dict:
    return (style or {}).get("style", {}) or {}


def _direction(style: dict) -> str:
    return "LR" if _style_settings(style).get("prefer_left_to_right", True) else "TD"


def _elements_with_ids(spec: IllustrationSpec, max_len: int) -> list[tuple[str, str]]:
    """Returns [(node_id, label), ...] preserving order, deduplicating ids."""
    result = []
    used_ids: set[str] = set()
    for i, el in enumerate(spec.elements):
        raw_id = el.get("id") or el.get("label") or f"n{i}"
        node_id = _safe_node_id(raw_id, f"n{i}")
        while node_id in used_ids:
            node_id = f"{node_id}_{i}"
        used_ids.add(node_id)
        label = _safe_label(el.get("label", raw_id), max_len)
        result.append((node_id, label))
    return result


def render_flow_or_concept_map(spec: IllustrationSpec, style: dict, *, direction: str | None = None) -> str:
    max_len = _style_settings(style).get("maximum_label_length", 24)
    direction = direction or _direction(style)
    nodes = _elements_with_ids(spec, max_len)
    if not nodes:
        return f"graph {direction}\n  A[{_safe_label(spec.title or spec.purpose or spec.section_title, max_len)}]"

    id_by_index = [node_id for node_id, _ in nodes]
    lines = [f"graph {direction}"]
    for node_id, label in nodes:
        lines.append(f"  {node_id}[{label}]")

    if spec.relationships:
        for rel in spec.relationships:
            frm = _safe_node_id(rel.get("from", ""), id_by_index[0])
            to = _safe_node_id(rel.get("to", ""), id_by_index[-1])
            label = rel.get("label")
            if label:
                lines.append(f"  {frm} -->|{_safe_label(label, max_len)}| {to}")
            else:
                lines.append(f"  {frm} --> {to}")
    else:
        # No explicit edges: chain the elements in declared order so the
        # diagram is still meaningful (used by simple 'flow' visuals).
        for a, b in zip(id_by_index, id_by_index[1:]):
            lines.append(f"  {a} --> {b}")

    return "\n".join(lines)


def render_sequence(spec: IllustrationSpec, style: dict) -> str:
    max_len = _style_settings(style).get("maximum_label_length", 24)
    nodes = _elements_with_ids(spec, max_len)
    lines = ["sequenceDiagram"]
    for node_id, label in nodes:
        lines.append(f"  participant {node_id} as {label}")
    for rel in spec.relationships:
        frm = _safe_node_id(rel.get("from", ""), nodes[0][0] if nodes else "A")
        to = _safe_node_id(rel.get("to", ""), nodes[-1][0] if nodes else "B")
        label = _safe_label(rel.get("label", ""), max_len) or "-"
        lines.append(f"  {frm}->>{to}: {label}")
    if len(lines) == 1:
        lines.append("  Note over " + (nodes[0][0] if nodes else "A") + ": (詳細未定義)")
    return "\n".join(lines)


def render_layer_or_timeline(spec: IllustrationSpec, style: dict) -> str:
    # Rendered as a top-to-bottom flowchart chain rather than Mermaid's
    # native `timeline` block: flowchart syntax is supported by every
    # Mermaid version and every common Markdown-to-HTML pipeline, whereas
    # `timeline` needs a fairly recent Mermaid and is easy to get wrong.
    max_len = _style_settings(style).get("maximum_label_length", 24)
    nodes = _elements_with_ids(spec, max_len)
    if not nodes:
        return f"graph TD\n  A[{_safe_label(spec.title or spec.purpose, max_len)}]"
    lines = ["graph TD"]
    for node_id, label in nodes:
        lines.append(f"  {node_id}[{label}]")
    for (a, _), (b, _) in zip(nodes, nodes[1:]):
        lines.append(f"  {a} --> {b}")
    return "\n".join(lines)


def render_comparison_table(spec: IllustrationSpec) -> str:
    columns = spec.columns or ["A", "B"]
    header = f"| 観点 | {columns[0]} | {columns[1]} |"
    divider = "| --- | --- | --- |"
    rows = [header, divider]
    for el in spec.elements:
        aspect = (el.get("aspect", "") or "").replace("|", "/")
        a = (el.get("a", "") or "").replace("|", "/")
        b = (el.get("b", "") or "").replace("|", "/")
        rows.append(f"| {aspect} | {a} | {b} |")
    if len(rows) == 2:
        rows.append(f"| (未定義) | - | - |")
    return "\n".join(rows)


_BLOCK_KEYWORDS = ("graph ", "flowchart ", "sequenceDiagram")


def validate_mermaid(code: str) -> list[str]:
    """Lightweight structural check -- this repo has no `mmdc`/npm toolchain
    available, so this is a heuristic, not a full Mermaid grammar parser.
    Catches the mistakes generation code here could plausibly make."""
    issues = []
    stripped = code.strip()
    if not stripped:
        issues.append("Mermaidコードが空です")
        return issues
    if not any(stripped.startswith(kw) for kw in _BLOCK_KEYWORDS):
        issues.append("既知の図種キーワード(graph/flowchart/sequenceDiagram)で始まっていません")
    if stripped.count("[") != stripped.count("]"):
        issues.append("角括弧の数が一致していません")
    if stripped.count("(") != stripped.count(")"):
        issues.append("丸括弧の数が一致していません")
    if "  \n" not in code and len(stripped.splitlines()) < 2:
        issues.append("ノード定義が1行もありません")
    return issues


def generate_mermaid(spec: IllustrationSpec, style: dict) -> IllustrationSpec:
    """Fills in ``spec.mermaid_code`` (or, for comparison, a Markdown table)
    and ``spec.status``. Never raises: an unsupported/broken spec becomes a
    minimal fallback diagram with ``status='fallback'`` so one bad figure
    never fails the whole book build."""
    spec_type = spec.type if spec.type in VALID_ILLUSTRATION_TYPES else "flow"

    try:
        if spec_type == "comparison":
            code = render_comparison_table(spec)
        elif spec_type == "sequence":
            code = render_sequence(spec, style)
        elif spec_type in ("layer", "timeline"):
            code = render_layer_or_timeline(spec, style)
        elif spec_type in ("flow", "concept_map"):
            code = render_flow_or_concept_map(spec, style)
        else:  # pragma: no cover - guarded by VALID_ILLUSTRATION_TYPES above
            code = render_flow_or_concept_map(spec, style)

        if spec_type != "comparison":
            issues = validate_mermaid(code)
            if issues:
                spec.mermaid_code = code
                spec.status = "fallback"
                spec.source_claims = spec.source_claims + [f"validation_warning: {i}" for i in issues]
                return spec

        spec.mermaid_code = code
        spec.status = "rendered"
        if spec_type != spec.type:
            spec.status = "fallback"
    except Exception as exc:  # noqa: BLE001 - deliberate: a bad spec must not abort the build
        spec.mermaid_code = ""
        spec.status = "error"
        spec.source_claims = spec.source_claims + [f"generation_error: {exc}"]

    return spec
