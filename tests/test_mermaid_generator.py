from book_agent.mermaid_generator import generate_mermaid, validate_mermaid
from book_agent.models import IllustrationSpec

STYLE = {"style": {"prefer_left_to_right": True, "maximum_label_length": 24}}


def _spec(**overrides) -> IllustrationSpec:
    base = dict(
        id="fig-ch01-01",
        chapter_id="chapter-01",
        section_title="テスト",
        purpose="テスト用の図",
        type="flow",
        title="テスト図",
        caption="図1-1 テスト",
        alt_text="テスト図の説明",
        elements=[{"id": "a", "label": "概念A"}, {"id": "b", "label": "概念B"}],
        relationships=[],
    )
    base.update(overrides)
    return IllustrationSpec(**base)


def test_generate_mermaid_flow_chains_elements_without_relationships():
    spec = generate_mermaid(_spec(type="flow"), STYLE)
    assert spec.status == "rendered"
    assert spec.mermaid_code.startswith("graph LR")
    assert "-->" in spec.mermaid_code


def test_generate_mermaid_sequence_uses_relationships():
    spec = generate_mermaid(
        _spec(
            type="sequence",
            relationships=[{"from": "a", "to": "b", "label": "問い合わせ"}],
        ),
        STYLE,
    )
    assert spec.status == "rendered"
    assert spec.mermaid_code.startswith("sequenceDiagram")
    assert "->>" in spec.mermaid_code


def test_generate_mermaid_comparison_renders_markdown_table_not_mermaid():
    spec = generate_mermaid(
        _spec(
            type="comparison",
            columns=["A案", "B案"],
            elements=[{"aspect": "コスト", "a": "高い", "b": "低い"}],
        ),
        STYLE,
    )
    assert spec.status == "rendered"
    assert "```" not in spec.mermaid_code
    assert "| A案 | B案 |" in spec.mermaid_code


def test_generate_mermaid_layer_renders_top_down_chain():
    spec = generate_mermaid(_spec(type="layer"), STYLE)
    assert spec.mermaid_code.startswith("graph TD")


def test_generate_mermaid_unknown_type_falls_back_safely():
    spec = generate_mermaid(_spec(type="mindmap"), STYLE)
    assert spec.type == "mindmap"  # original recorded, but rendering used flow rules
    assert spec.status in ("rendered", "fallback")
    assert spec.mermaid_code  # never empty -- build must not fail


def test_generate_mermaid_empty_elements_still_produces_valid_diagram():
    spec = generate_mermaid(_spec(elements=[], relationships=[]), STYLE)
    assert spec.mermaid_code
    assert not validate_mermaid(spec.mermaid_code)


def test_validate_mermaid_flags_empty_code():
    assert validate_mermaid("") != []


def test_validate_mermaid_flags_unbalanced_brackets():
    issues = validate_mermaid("graph LR\n  A[foo --> B")
    assert issues


def test_generate_mermaid_never_raises_on_malformed_spec():
    broken = _spec(elements=[{"id": None, "label": None}], relationships=[{"from": None, "to": None}])
    spec = generate_mermaid(broken, STYLE)
    assert spec.status in ("rendered", "fallback", "error")
