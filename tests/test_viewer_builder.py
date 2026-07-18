from pathlib import Path

from book_agent.viewer_builder import (
    build_viewer,
    build_viewer_html,
    markdown_to_html,
    parse_book_markdown,
)

SAMPLE_BOOK_MD = """# サンプル本
副題テスト

## 目次

1. 一章目
2. 二章目

---

# 第1章 一章目

## 一章目

本文の段落です。

```mermaid
graph LR
  A[開始] --> B[終了]
```

<figure id="fig-ch01-01" aria-label="テスト図">

```mermaid
graph LR
  A[開始] --> B[終了]
```

<figcaption>図1-1 テスト図</figcaption>

</figure>

- 箇条書き1
- 箇条書き2

---

# 第2章 二章目

比較表があります。

| 観点 | A | B |
| --- | --- | --- |
| 速度 | 速い | 遅い |

---

## 用語集

| 用語 | 説明 |
| --- | --- |
| API | プログラム同士の窓口 |

## 図解一覧

| 図ID | 種類 |
| --- | --- |
| fig-ch01-01 | flow |
"""


def test_parse_book_markdown_splits_title_and_chapters():
    parsed = parse_book_markdown(SAMPLE_BOOK_MD)
    assert parsed.title == "サンプル本"
    assert parsed.subtitle == "副題テスト"
    assert [c.number for c in parsed.chapters] == [1, 2]
    assert parsed.chapters[0].title == "一章目"
    assert "箇条書き1" in parsed.chapters[0].body_md
    assert "比較表" in parsed.chapters[1].body_md


def test_parse_book_markdown_extracts_glossary_and_illustration_index():
    parsed = parse_book_markdown(SAMPLE_BOOK_MD)
    assert "API" in parsed.glossary_md
    assert "fig-ch01-01" in parsed.illustration_index_md


def test_markdown_to_html_renders_headings_lists_and_bold():
    html_out = markdown_to_html("## 見出し\n\n- **太字**の項目\n- 通常の項目\n")
    assert "<h4>見出し</h4>" in html_out
    assert "<strong>太字</strong>" in html_out
    assert "<ul>" in html_out and "</ul>" in html_out


def test_markdown_to_html_renders_table():
    html_out = markdown_to_html("| a | b |\n| --- | --- |\n| 1 | 2 |\n")
    assert "<table>" in html_out
    assert "<th>a</th>" in html_out
    assert "<td>1</td>" in html_out


def test_markdown_to_html_renders_mermaid_block_as_div_not_pre():
    html_out = markdown_to_html("```mermaid\ngraph LR\n  A --> B\n```\n")
    assert '<div class="mermaid">' in html_out
    assert "graph LR" in html_out


def test_markdown_to_html_passes_through_figure_html_unescaped():
    html_out = markdown_to_html('<figure id="fig-1">\n\n本文\n\n</figure>\n')
    assert '<figure id="fig-1">' in html_out
    assert "</figure>" in html_out


def test_markdown_to_html_strips_horizontal_rule():
    html_out = markdown_to_html("本文1\n\n---\n\n本文2\n")
    assert "---" not in html_out
    assert "本文1" in html_out and "本文2" in html_out


def test_build_viewer_html_contains_all_chapters_and_appendices():
    parsed = parse_book_markdown(SAMPLE_BOOK_MD)
    html_out = build_viewer_html(parsed)
    assert html_out.count('<article class="chapter"') == 4  # 2 chapters + glossary + illustration index
    assert "一章目" in html_out
    assert "二章目" in html_out
    assert "用語集" in html_out
    assert "図解一覧" in html_out


def test_build_viewer_writes_self_contained_html_file(tmp_path: Path):
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    (build_dir / "book.md").write_text(SAMPLE_BOOK_MD, encoding="utf-8")

    output_path = build_viewer(build_dir)

    assert output_path == build_dir / "viewer.html"
    assert output_path.exists()
    content = output_path.read_text(encoding="utf-8")
    assert "<title>サンプル本</title>" in content
    assert "<script>" in content


def test_build_viewer_raises_when_book_md_missing(tmp_path: Path):
    build_dir = tmp_path / "empty-build"
    build_dir.mkdir()
    try:
        build_viewer(build_dir)
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass
