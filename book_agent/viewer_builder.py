"""Builds a single self-contained HTML viewer from a book_agent build directory.

Reads ``book.md`` (title/subtitle/chapters/glossary/illustration index),
converts the Markdown subset this project actually produces (headings,
lists, bold/inline-code, tables, fenced code, and the ``<figure>``/
``<figcaption>`` HTML already embedded around each diagram) to HTML, and
renders Mermaid code blocks client-side using a vendored copy of mermaid.js
(``book_agent/assets/vendor/mermaid.min.js``). The output is one HTML file
with everything inlined -- no network calls, no external CDN, no Claude
Artifacts dependency. It works by double-clicking it open in any browser.

This is intentionally a small hand-written Markdown subset parser, not a
general Markdown engine: ``mermaid_generator.py`` only ever emits
``graph LR/TD`` and ``sequenceDiagram`` blocks (or, for comparisons, a plain
table), and chapter prose only ever uses the handful of constructs the
templates in ``templates/*.j2`` and ``chapter_builder.py`` produce. Anything
outside that subset still renders (as an escaped paragraph) rather than
crashing the build.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

_VENDOR_MERMAID_PATH = Path(__file__).parent / "assets" / "vendor" / "mermaid.min.js"

_CHAPTER_HEADING_RE = re.compile(r"^#\s*第(\d+)章\s*(.*)$")
_FIGURE_OPEN_RE = re.compile(r"^<figure\b")
_FIGCAPTION_RE = re.compile(r"^<figcaption>.*</figcaption>$")
_FIGURE_CLOSE_RE = re.compile(r"^</figure>$")


@dataclass
class ParsedChapter:
    number: int
    title: str
    body_md: str


@dataclass
class ParsedBook:
    title: str
    subtitle: str
    chapters: list[ParsedChapter] = field(default_factory=list)
    glossary_md: str = ""
    illustration_index_md: str = ""


def parse_book_markdown(text: str) -> ParsedBook:
    """Splits book.md into title/subtitle/chapters/glossary/illustration-index.

    Chapters are delimited by ``# 第N章 ...`` headings (one per chapter, as
    emitted by ``templates/chapter.md.j2``). The trailing ``## 用語集`` and
    ``## 図解一覧`` sections (from ``templates/book.md.j2``) are kept as raw
    Markdown and converted the same way as chapter bodies.
    """
    lines = text.replace("\r\n", "\n").split("\n")

    title = ""
    subtitle = ""
    for line in lines:
        stripped = line.strip()
        if not title:
            if stripped.startswith("# "):
                title = stripped[2:].strip()
            continue
        if not subtitle:
            if stripped.startswith("#"):
                break
            if stripped:
                subtitle = stripped
                break

    chapter_starts: list[tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        m = _CHAPTER_HEADING_RE.match(line.strip())
        if m:
            chapter_starts.append((idx, int(m.group(1)), m.group(2).strip()))

    def _find(heading: str) -> int:
        for idx, line in enumerate(lines):
            if line.strip() == heading:
                return idx
        return len(lines)

    glossary_idx = _find("## 用語集")
    illustration_idx = _find("## 図解一覧")
    trailer_start = min(glossary_idx, illustration_idx)

    chapters: list[ParsedChapter] = []
    for pos, (start_idx, number, ch_title) in enumerate(chapter_starts):
        end_idx = chapter_starts[pos + 1][0] if pos + 1 < len(chapter_starts) else trailer_start
        body = "\n".join(lines[start_idx + 1 : end_idx]).strip()
        chapters.append(ParsedChapter(number=number, title=ch_title, body_md=body))

    glossary_md = ""
    if glossary_idx < len(lines):
        end = illustration_idx if illustration_idx > glossary_idx else len(lines)
        glossary_md = "\n".join(lines[glossary_idx + 1 : end]).strip()

    illustration_index_md = ""
    if illustration_idx < len(lines):
        illustration_index_md = "\n".join(lines[illustration_idx + 1 :]).strip()

    return ParsedBook(
        title=title,
        subtitle=subtitle,
        chapters=chapters,
        glossary_md=glossary_md,
        illustration_index_md=illustration_index_md,
    )


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _inline(text: str) -> str:
    text = _esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def _render_table(rows: list[str]) -> str:
    cells = [
        [c.strip() for c in row.strip().strip("|").split("|")]
        for row in rows
        if not re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$", row.strip())
    ]
    if not cells:
        return ""
    header, *body = cells
    out = ["<table>", "<thead><tr>"]
    out += [f"<th>{_inline(c)}</th>" for c in header]
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def markdown_to_html(text: str) -> str:
    if not text.strip():
        return ""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    list_buf: list[str] = []
    list_type: str | None = None
    table_buf: list[str] = []

    def flush_para() -> None:
        if para:
            joined = " ".join(l.strip() for l in para if l.strip())
            if joined:
                out.append(f"<p>{_inline(joined)}</p>")
            para.clear()

    def flush_list() -> None:
        nonlocal list_type
        if list_buf:
            tag = "ol" if list_type == "ol" else "ul"
            items = "".join(f"<li>{_inline(t)}</li>" for t in list_buf)
            out.append(f"<{tag}>{items}</{tag}>")
            list_buf.clear()
            list_type = None

    def flush_table() -> None:
        if table_buf:
            out.append(_render_table(table_buf))
            table_buf.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if _FIGURE_OPEN_RE.match(stripped) or _FIGCAPTION_RE.match(stripped) or _FIGURE_CLOSE_RE.match(stripped):
            flush_para()
            flush_list()
            flush_table()
            out.append(stripped)
            i += 1
            continue

        if re.match(r"^-{3,}$", stripped):
            flush_para()
            flush_list()
            flush_table()
            i += 1
            continue

        if stripped.startswith("```"):
            flush_para()
            flush_list()
            flush_table()
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code = "\n".join(code_lines)
            if lang == "mermaid":
                out.append(f'<div class="mermaid">{_esc(code)}</div>')
            else:
                out.append(f"<pre><code>{_esc(code)}</code></pre>")
            continue

        heading_m = re.match(r"^(#{1,6})\s+(.*)", stripped)
        if heading_m:
            flush_para()
            flush_list()
            flush_table()
            level = min(len(heading_m.group(1)) + 2, 6)
            out.append(f"<h{level}>{_inline(heading_m.group(2))}</h{level}>")
            i += 1
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            flush_para()
            flush_list()
            table_buf.append(stripped)
            i += 1
            continue
        if table_buf:
            flush_table()

        bullet_m = re.match(r"^[-*]\s+(.*)", stripped)
        num_m = re.match(r"^\d+\.\s+(.*)", stripped)
        if bullet_m:
            flush_para()
            if list_type != "ul":
                flush_list()
            list_type = "ul"
            list_buf.append(bullet_m.group(1))
            i += 1
            continue
        if num_m:
            flush_para()
            if list_type != "ol":
                flush_list()
            list_type = "ol"
            list_buf.append(num_m.group(1))
            i += 1
            continue

        if not stripped:
            flush_para()
            flush_list()
            flush_table()
            i += 1
            continue

        flush_list()
        flush_table()
        para.append(line)
        i += 1

    flush_para()
    flush_list()
    flush_table()
    return "\n".join(out)


_HEAD_CSS = """
:root {
  --bg: #eef2f5; --surface: #ffffff; --surface-2: #f5f8f9;
  --ink: #16202b; --ink-muted: #56677a; --ink-faint: #8695a6;
  --border: #d7dee5; --border-strong: #c2ccd6;
  --accent: #0b7d78; --accent-strong: #075e5a; --accent-soft: #dff2f0; --accent-soft-border: #b9e0dc;
  --mono: ui-monospace, "Cascadia Mono", "SFMono-Regular", Consolas, monospace;
  --sans: "Hiragino Sans", "Yu Gothic Medium", "Noto Sans JP", "Segoe UI", -apple-system, sans-serif;
}
@media (prefers-color-scheme: dark) {
  :root { --bg:#0d141c; --surface:#141d28; --surface-2:#182230; --ink:#e7edf3; --ink-muted:#97a7b8; --ink-faint:#63768a;
    --border:#263341; --border-strong:#34445690; --accent:#49d6c9; --accent-strong:#7fe9de; --accent-soft:#123230; --accent-soft-border:#1c4b47; }
}
:root[data-theme="dark"] { --bg:#0d141c; --surface:#141d28; --surface-2:#182230; --ink:#e7edf3; --ink-muted:#97a7b8; --ink-faint:#63768a;
  --border:#263341; --border-strong:#34445690; --accent:#49d6c9; --accent-strong:#7fe9de; --accent-soft:#123230; --accent-soft-border:#1c4b47; }
:root[data-theme="light"] { --bg:#eef2f5; --surface:#ffffff; --surface-2:#f5f8f9; --ink:#16202b; --ink-muted:#56677a; --ink-faint:#8695a6;
  --border:#d7dee5; --border-strong:#c2ccd6; --accent:#0b7d78; --accent-strong:#075e5a; --accent-soft:#dff2f0; --accent-soft-border:#b9e0dc; }

* { box-sizing: border-box; }
html, body { margin:0; padding:0; }
body { background:var(--bg); color:var(--ink); font-family:var(--sans); line-height:1.8; }
.app { display:flex; align-items:flex-start; min-height:100vh; }
.toc { width:280px; flex:0 0 280px; background:var(--surface); border-right:1px solid var(--border); height:100vh; position:sticky; top:0; overflow-y:auto; padding:26px 16px 40px; }
.toc-eyebrow { font-family:var(--mono); font-size:11px; letter-spacing:.12em; color:var(--accent-strong); font-weight:600; }
.toc-title { font-size:19px; font-weight:700; margin:10px 0 4px; }
.toc-subtitle { font-size:12.5px; color:var(--ink-faint); padding-bottom:16px; border-bottom:1px solid var(--border); margin-bottom:14px; }
.toc-item { display:flex; gap:8px; width:100%; text-align:left; background:transparent; border:none; border-radius:8px; padding:7px 9px; font:inherit; color:var(--ink-muted); cursor:pointer; }
.toc-item:hover { background:var(--surface-2); color:var(--ink); }
.toc-item.active { background:var(--accent-soft); color:var(--ink); box-shadow:inset 2px 0 0 var(--accent); }
.toc-item .num { font-family:var(--mono); font-size:11.5px; color:var(--accent-strong); flex:0 0 auto; }
.toc-item .label { font-size:13.5px; }
.mobile-overlay { display:none; position:fixed; inset:0; background:rgba(10,14,18,.45); z-index:15; }
.nav-toggle { display:none; background:var(--surface-2); border:1px solid var(--border); color:var(--ink); border-radius:8px; font-size:16px; width:34px; height:34px; cursor:pointer; }
.reader { flex:1 1 auto; min-width:0; }
.reader-topbar { position:sticky; top:0; z-index:10; display:flex; align-items:center; gap:12px; padding:12px 24px; background:color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter:blur(6px); border-bottom:1px solid var(--border); }
.topbar-title { font-size:13.5px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; flex:1 1 auto; }
.topbar-progress { font-family:var(--mono); font-size:11.5px; color:var(--ink-faint); }
.reader-inner { max-width:740px; margin:0 auto; padding:40px 26px 110px; }
.chapter { display:none; }
.chapter.active { display:block; }
.chapter h1 { font-size:24px; margin:0 0 26px; padding-bottom:18px; border-bottom:2px solid var(--border-strong); }
.chapter h2 { font-size:19px; margin:28px 0 10px; }
.chapter h3 { font-size:16px; margin:20px 0 8px; color:var(--ink); }
.chapter p { margin:0 0 12px; }
.chapter ul, .chapter ol { margin:0 0 14px; padding-left:1.3em; }
.chapter li { margin-bottom:4px; }
.chapter pre { background:var(--surface-2); border:1px solid var(--border); border-radius:10px; padding:14px 16px; overflow-x:auto; font-family:var(--mono); font-size:12.5px; }
.chapter code { font-family:var(--mono); font-size:.92em; background:var(--surface-2); border:1px solid var(--border); border-radius:4px; padding:1px 6px; }
.chapter pre code { background:none; border:none; padding:0; }
.chapter table { border-collapse:collapse; width:100%; margin:0 0 16px; font-size:13.5px; }
.chapter th, .chapter td { border:1px solid var(--border); padding:7px 10px; text-align:left; }
.chapter th { background:var(--surface-2); }
figure { margin:16px 0; background:var(--surface-2); border:1px solid var(--border); border-radius:10px; padding:16px; }
figure .mermaid { background:var(--surface); border-radius:8px; padding:10px; display:flex; justify-content:center; }
figcaption { font-size:12.5px; color:var(--ink-faint); margin-top:8px; text-align:center; }
.chapter-pager { display:flex; align-items:center; justify-content:space-between; margin-top:40px; padding-top:18px; border-top:1px solid var(--border); }
.pager-btn { font:inherit; font-size:12.5px; background:var(--surface-2); border:1px solid var(--border-strong); color:var(--ink); padding:8px 13px; border-radius:8px; cursor:pointer; }
.pager-btn:hover { background:var(--accent-soft); }
.pager-btn:disabled { opacity:.35; cursor:default; }
@media (max-width:820px) {
  .toc { position:fixed; inset:0 auto 0 0; transform:translateX(-100%); transition:transform .2s ease; }
  body.nav-open .toc { transform:translateX(0); }
  body.nav-open .mobile-overlay { display:block; }
  .nav-toggle { display:inline-flex; align-items:center; justify-content:center; }
  .reader-inner { padding:28px 18px 90px; }
}
"""

_SCRIPT_TEMPLATE = """
(function () {
  var chapters = Array.prototype.slice.call(document.querySelectorAll('.chapter'));
  var tocItems = Array.prototype.slice.call(document.querySelectorAll('.toc-item'));
  var topbarTitle = document.getElementById('topbarTitle');
  var topbarProgress = document.getElementById('topbarProgress');
  var body = document.body;
  var overlay = document.getElementById('mobileOverlay');
  var navToggle = document.getElementById('navToggle');
  var order = chapters.map(function (c) { return c.id; });

  function closeMobileNav() { body.classList.remove('nav-open'); }

  function showChapter(id) {
    var found = false;
    chapters.forEach(function (ch) {
      var active = ch.id === id;
      ch.classList.toggle('active', active);
      if (active) found = true;
    });
    if (!found) return;
    tocItems.forEach(function (btn) { btn.classList.toggle('active', btn.dataset.target === id); });
    var idx = order.indexOf(id);
    topbarTitle.textContent = chapters[idx].dataset.title;
    topbarProgress.textContent = (idx + 1) + ' / ' + order.length;
    history.replaceState(null, '', '#' + id);
    window.scrollTo({ top: 0, behavior: 'auto' });
    closeMobileNav();
  }

  tocItems.forEach(function (btn) { btn.addEventListener('click', function () { showChapter(btn.dataset.target); }); });
  document.querySelectorAll('[data-next]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var idx = order.indexOf(btn.closest('.chapter').id);
      showChapter(order[Math.min(idx + 1, order.length - 1)]);
    });
  });
  document.querySelectorAll('[data-prev]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var idx = order.indexOf(btn.closest('.chapter').id);
      showChapter(order[Math.max(idx - 1, 0)]);
    });
  });
  navToggle.addEventListener('click', function () { body.classList.toggle('nav-open'); });
  overlay.addEventListener('click', closeMobileNav);

  if (window.mermaid) {
    var prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    mermaid.initialize({ startOnLoad: true, theme: prefersDark ? 'dark' : 'default', securityLevel: 'strict' });
  }

  var initial = (location.hash || '').replace('#', '');
  showChapter(order.indexOf(initial) !== -1 ? initial : order[0]);
})();
"""


def _chapter_id(number: int) -> str:
    return f"ch{number:02d}"


def build_viewer_html(parsed: ParsedBook) -> str:
    toc_items = []
    articles = []

    for ch in parsed.chapters:
        cid = _chapter_id(ch.number)
        toc_items.append(
            f'<button type="button" class="toc-item" data-target="{cid}">'
            f'<span class="num">{ch.number:02d}</span><span class="label">{_esc(ch.title)}</span></button>'
        )
        body_html = markdown_to_html(ch.body_md)
        articles.append(
            f'<article class="chapter" id="{cid}" data-title="{_esc(ch.title)}">'
            f"<h1>第{ch.number}章 {_esc(ch.title)}</h1>"
            f"{body_html}"
            f'<nav class="chapter-pager">'
            f'<button type="button" class="pager-btn" data-prev>&larr; 前へ</button>'
            f'<button type="button" class="pager-btn" data-next>次へ &rarr;</button>'
            f"</nav>"
            f"</article>"
        )

    trailer_sections = []
    if parsed.glossary_md:
        trailer_sections.append(("用語集", parsed.glossary_md))
    if parsed.illustration_index_md:
        trailer_sections.append(("図解一覧", parsed.illustration_index_md))

    for label, md in trailer_sections:
        cid = f"appendix-{label}"
        toc_items.append(
            f'<button type="button" class="toc-item" data-target="{cid}">'
            f'<span class="num">&#8213;</span><span class="label">{_esc(label)}</span></button>'
        )
        articles.append(
            f'<article class="chapter" id="{cid}" data-title="{_esc(label)}">'
            f"<h1>{_esc(label)}</h1>"
            f"{markdown_to_html(md)}"
            f"</article>"
        )

    mermaid_js = ""
    if _VENDOR_MERMAID_PATH.exists():
        mermaid_js = _VENDOR_MERMAID_PATH.read_text(encoding="utf-8")

    subtitle_html = f'<div class="toc-subtitle">{_esc(parsed.subtitle)}</div>' if parsed.subtitle else ""

    return f"""<title>{_esc(parsed.title)}</title>
<style>{_HEAD_CSS}</style>
<div class="mobile-overlay" id="mobileOverlay"></div>
<div class="app">
  <nav class="toc" aria-label="目次">
    <div class="toc-eyebrow">BOOK_AGENT VIEWER</div>
    <div class="toc-title">{_esc(parsed.title)}</div>
    {subtitle_html}
    {"".join(toc_items)}
  </nav>
  <main class="reader">
    <div class="reader-topbar">
      <button type="button" class="nav-toggle" id="navToggle" aria-label="目次を開く">&#9776;</button>
      <span class="topbar-title" id="topbarTitle"></span>
      <span class="topbar-progress" id="topbarProgress"></span>
    </div>
    <div class="reader-inner">
      {"".join(articles)}
    </div>
  </main>
</div>
<script>{mermaid_js}</script>
<script>{_SCRIPT_TEMPLATE}</script>
"""


def build_viewer(build_dir: Path, output_path: Path | None = None) -> Path:
    """Reads ``build_dir/book.md`` and writes a self-contained viewer HTML file.

    Defaults to ``build_dir/viewer.html`` when ``output_path`` is omitted.
    """
    book_md_path = build_dir / "book.md"
    if not book_md_path.exists():
        raise FileNotFoundError(f"book.md not found in {build_dir}")

    parsed = parse_book_markdown(book_md_path.read_text(encoding="utf-8"))
    html_out = build_viewer_html(parsed)

    target = output_path or (build_dir / "viewer.html")
    target.write_text(html_out, encoding="utf-8")
    return target
