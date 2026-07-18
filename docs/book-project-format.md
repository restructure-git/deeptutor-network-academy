# 新しい書籍プロジェクトを追加する方法

`projects/network-beginner/` は「ネットワーク × 初心者」という1つの実証版に過ぎない。
`book_agent` のパイプライン自体（`book_agent/*.py`）は特定分野に依存していないため、
以下の4ファイルと知識ベースを用意するだけで、別分野の入門書を同じ仕組みで作れる。

```text
projects/
├─ network-beginner/   # 実証版（本リポジトリに含まれる）
├─ mcp-beginner/        # 将来追加する例
├─ python-beginner/     # 将来追加する例
└─ math-beauty/         # 将来追加する例
```

## 手順

1. **知識ベースを用意する**
   `knowledge/<分野>/*.md` に、各ファイルが以下を満たすMarkdownを置く。
   - フロントマター: `title` / `order` / `tags` / `status`
   - 本文は `##` レベルの見出しでセクション分割されていること
     （`book_agent.knowledge_loader` は `##` 以上をセクション境界として扱う）
   - 既存の17章教材（`knowledge/network/`）と同じ「ゴール→導入→本文→誤解→確認問題」
     という構成である必要はないが、`## 図解`という見出しがあると、そこに生成した図が
     自動的に挿入される（`chapter_builder._insert_figures_after_section`）

2. **プロジェクトディレクトリを作る**
   `projects/<新プロジェクトID>/` に以下4ファイルを作成する。

   - `book.yaml` -- `book.id` / `title` / `source.knowledge_directory` /
     `output.directory` を新しい分野に合わせて変更する。`generation.model` は
     `data/user/settings/model_catalog.json` に設定済みのOllamaモデルに合わせる。
   - `outline.yaml` -- 章ごとに `id` / `number` / `title` / `source_files` /
     `key_terms` / `planned_visuals` を定義する。`number` は1から連番、
     `prerequisites` は自分より前の章のIDのみを指定できる
     （`outline_builder.build_chapter_sequence` が検証する）。
   - `glossary.yaml` -- 各章の `key_terms` に登場する用語をすべて登録する
     （`project_loader.validate_project` が用語集との不一致を警告する）。
   - `illustration_style.yaml` -- 図解の密度・最大ノード数などのスタイル。
     分野が変わっても基本的にはそのままで良い。

3. **検証する**

   ```powershell
   python -m book_agent validate --project projects/<新プロジェクトID>
   ```

4. **ビルドする**

   ```powershell
   python -m book_agent build --project projects/<新プロジェクトID> --mode assemble
   ```

## `planned_visuals` の書き方

`mermaid_generator.py` は `elements` / `relationships` から決定的に図を組み立てるため、
Ollamaが動いていなくても図が出力される。type ごとの目安:

| type | elements | relationships | 出力形式 |
| --- | --- | --- | --- |
| `flow` | `[{id, label}, ...]` （順序が経路になる） | 省略可（省略時は順に鎖状に接続） | Mermaid `graph` |
| `sequence` | 参加者 `[{id, label}, ...]` | `[{from, to, label}, ...]`（時系列順） | Mermaid `sequenceDiagram` |
| `concept_map` | ノード `[{id, label}, ...]` | `[{from, to, label}, ...]` | Mermaid `graph` |
| `layer` | 上から下の順で `[{id, label}, ...]` | 不要 | Mermaid `graph TD`（積み重ね） |
| `timeline` | 時系列順で `[{id, label}, ...]` | 不要 | Mermaid `graph TD`（時系列の鎖） |
| `comparison` | `[{aspect, a, b}, ...]` | 不要（`columns` に2列の見出し） | Markdown表（Mermaidではない） |

未知の `type` を指定した場合は自動的に `flow` として扱われ、ビルドが失敗することはない。

## 用語集とレビューの再利用

`beginner_reviewer.py` / `illustration_planner.py` / `mermaid_generator.py` /
`consistency_checker.py` は分野に関する語彙をハードコードしていないため、
`glossary.yaml` と `outline.yaml` を差し替えるだけでそのまま別分野に使える。
