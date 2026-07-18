# book_agent アーキテクチャ

## 全体像

`book_agent` は、既存の DeepTutor プロジェクト（本リポジトリの `knowledge/` `data/` `patches/`）
とは独立した Python パッケージとして追加されている。DeepTutor 本体（pip パッケージ）は import せず、
Markdown/YAML ファイルの読み書きと、Ollama への HTTP 呼び出しだけで完結する。

```mermaid
flowchart LR
    A[book.yaml] --> B[Project Loader]
    OL[outline.yaml] --> B
    GL[glossary.yaml] --> B
    ST[illustration_style.yaml] --> B
    C[knowledge/network/*.md] --> D[Knowledge Loader]
    B --> E[Book Builder]
    D --> E
    E --> RV[Beginner Reviewer]
    RV -->|LLMClient経由・任意| LLM[Ollama / Mock]
    RV --> IP[Illustration Planner]
    IP --> MG[Mermaid Generator]
    MG --> CB[Chapter Builder]
    CB -->|generateモードのみ| LLM
    CB --> CC[Consistency Checker]
    CC --> OUT[book.md / glossary.md / illustration-index.md / build-report.json]
```

## 既存DeepTutor部分（変更しない）

- `knowledge/network/*.md` -- 17章教材。フロントマター (`title/order/tags/status`) と、
  ゴール→ソクラテス式導入→図解→本文解説→よくある誤解→理解度チェック→解答例→AI開発ではここで使う、
  という共通構成を持つ。`book_agent` はこれを読み取り専用データとして扱う。
- `data/user/settings/` -- DeepTutor自体の設定（Ollamaのモデルカタログ等）。`book_agent` の
  `generation.model` / `generation.base_url` は、ここで設定済みの Ollama プロファイルと
  同じ値をデフォルトにしているだけで、このファイルを読み書きすることはない。
- `data/user/workspace/book/` -- DeepTutorのBookEngineが生成したJSON形式の書籍
  （`manifest.json` + `pages/*.json`）。`book_agent` の出力（Markdown）とはフォーマットも
  置き場所（`outputs/`）も別であり、一切参照・上書きしない。
- `patches/` -- インストール済みDeepTutor本体への言語対応パッチ。`book_agent` は
  DeepTutorのPythonパッケージ自体をimportしないため、このパッチの有無に依存しない。

## 新しい book_agent 部分

| モジュール | 役割 |
| --- | --- |
| `config.py` | `book.yaml`/`outline.yaml`/`glossary.yaml`/`illustration_style.yaml` をパースし、dataclass へ変換 |
| `project_loader.py` | 上記に加え、知識ベースとの突き合わせ（存在しないsource_files等）を検証 |
| `knowledge_loader.py` | `knowledge/network/*.md` のフロントマター＋セクション分割読み込み（読み取り専用） |
| `outline_builder.py` | 章番号・前提章の整合性を検証し、ビルド順を確定 |
| `llm/` | `LLMClient` 抽象 + `OllamaClient`（HTTP, stdlib実装）+ `MockLLMClient`（テスト用） |
| `beginner_reviewer.py` | 静的チェック（LLM不要）＋ LLMによる構造化レビュー（任意） |
| `illustration_planner.py` | outline.yamlの`planned_visuals`とレビュー結果から`IllustrationSpec`を作成 |
| `mermaid_generator.py` | `IllustrationSpec`をMermaid（または比較表はMarkdown表）へ決定的に変換 |
| `chapter_builder.py` | assemble/generateの2モードで章Markdownを組み立て |
| `consistency_checker.py` | 本全体の機械的整合性チェック（章番号・見出し階層・図番号・Mermaid構文等） |
| `book_builder.py` | 上記すべてを統括し、`outputs/<project>/builds/<id>/` へ書き出し |
| `cli.py` / `__main__.py` | `python -m book_agent validate|build` |

## 依存関係

標準ライブラリ + PyYAML のみ（`requirements.txt`）。テストには pytest を追加する
（`requirements-dev.txt`）。Jinja2は使わず、`prompts.py` が `string.Template`
（`$name` 形式のプレースホルダ）で `templates/*.j2` および `templates/prompts/*.md` を
レンダリングする。テンプレートの中身自体はJinja構文ではないが、将来Jinja2へ移行する場合に
差し替えやすいよう `.j2` という拡張子とディレクトリ配置だけは合わせてある。

## データフロー（1章あたり）

1. `outline.yaml` の該当章 (`ChapterPlan`) から `source_files` を読む
2. `knowledge_loader` が該当Markdownをフロントマター＋セクションに分解
3. （任意）`beginner_reviewer` が静的チェック＋LLMレビューを行い `BeginnerReview` を作る
4. `illustration_planner` が `planned_visuals` と `BeginnerReview.illustration_candidates` から
   `IllustrationSpec` の一覧を作る（重複・上限チェック込み）
5. `mermaid_generator` が各 `IllustrationSpec` をMermaid（またはcomparisonならMarkdown表）へ変換。
   失敗しても `status="fallback"/"error"` を記録するだけで、ビルド全体は止まらない
6. `chapter_builder` が assemble（教材本文を再利用）または generate（LLMで書き直し）で
   章Markdownを組み立て、図を挿入し、章末まとめと重要語ブロックを追加
7. 全章がそろったところで `consistency_checker` が本全体の整合性をチェック
8. `book_builder` が `book.md`／`glossary.md`／`illustration-index.md`／`build-report.json`
   を `outputs/<project>/builds/<build-id>/` に書き出し、`--overwrite` または初回のみ
   `outputs/<project>/latest/` を更新する

## ビルド出力

`outputs/<project-id>/builds/<build-id>/` は毎回新規作成され、上書きされない。
`latest/` はシンボリックリンクではなく単純なコピー（Windowsでのシンボリックリンクは
権限設定が必要で壊れやすいため）。`--overwrite` を指定しない限り、既に `latest/` が
存在する場合は更新されず、警告としてビルドレポートに記録される。
