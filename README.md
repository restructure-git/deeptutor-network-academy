# DeepTutor Network Academy

HKUDS/DeepTutor (PyPI `deeptutor` v1.5.1) をベースにした、ネットワーク基礎を学ぶ教材プロジェクト。
AI開発・MCP開発に必要なネットワーク知識の理解が目的（資格試験対策ではない）。

## 構成

- `knowledge/network/` — 17章分のMarkdown教材（ソクラテス式導入・よくある誤解・解答例つき）
- `data/user/settings/` — DeepTutorの設定（言語: ja、LLM/embedding: ローカルOllama）
- `data/user/workspace/book/` — BookEngineが自動執筆したBook（英語版・日本語版）
- `patches/` — インストール済みDeepTutor本体への修正パッチ（多言語対応バグ修正）。詳細は `patches/README.md` 参照

## セットアップ（別マシンで動かす場合）

このリポジトリにはコードと設定のみが入っています。以下は別途必要です。

1. Python 3.12 の venv を作成し `pip install deeptutor==1.5.1`
2. `patches/README.md` の手順でパッチを再適用
3. LLM/embeddingを動かすには [Ollama](https://ollama.com) をインストールし、
   `ollama pull qwen2.5:14b`（約9GB）と `ollama pull nomic-embed-text` を実行
   - GPUなし/非力な環境では `qwen2.5:14b` は重い可能性あり。その場合はより軽量なモデルへの切り替えを検討
4. `deeptutor start` で起動（`data/user/settings/model_catalog.json` にOllamaの設定済み）
5. RAG用ナレッジベースの再構築: `deeptutor kb create network --docs-dir knowledge/network`
   （`data/knowledge_bases/` はgit管理外のため、初回はこのコマンドが必要）

## 既知の制約

- Windows日本語ロケール(cp932)だとdeeptutor CLIがUnicodeEncodeErrorで落ちることがある。
  実行前に `$env:PYTHONUTF8="1"; $env:PYTHONIOENCODING="utf-8"` を設定すること。

---

# book_agent — 初心者向け図解書籍制作エージェント

`knowledge/network/` の教材を使って、初心者向けの図解入りネットワーク入門書を
Markdownで自動生成するローカルパイプライン。DeepTutor本体（上記のBookEngine等）とは
独立したレイヤーとして `book_agent/` に追加されており、DeepTutorの内部APIは
importしない（Markdown/YAMLファイルの読み書きと、任意でOllamaへのHTTP呼び出しのみ）。
設計の詳細は [`docs/architecture.md`](docs/architecture.md) を参照。

## 現在できること

- `projects/network-beginner/` の設定（企画・章構成・用語集・図解スタイル）を検証する
- 既存17章教材をそのまま活かして一冊のMarkdown書籍に組み立てる（**assembleモード**）
- 章ごとにMermaid図（フロー・シーケンス・階層・比較表など6種類）を自動挿入する
- 静的チェック（一文の長さ・見出し・章末まとめ・重要語の出現・Mermaid構文など）で
  初心者がつまずきそうな箇所を検出する
- Ollamaが動いていれば、教材を根拠にLLMで章本文を書き直す（**generateモード**）
- Ollamaが無くても `MockLLMClient` で全パイプラインをテスト・デモできる
- ビルドごとに `build-report.json`（章数・図解数・警告/エラー数など）を出力する
- 用語集(`glossary.md`)と図解一覧(`illustration-index.md`)を自動生成する
- `book.md` から、Mermaid.jsを埋め込んだ自己完結型HTMLビューアを生成する（**viewモード**）

## 現在できないこと

- PDF/EPUB出力、画像生成AIによる挿絵、Web検索、GUI、自動引用生成（意図的にスコープ外。
  詳細は `docs/development-plan.md` を参照）
- 章同士の意味的な矛盾検出（機械的チェックのみ実装。LLM補助チェックは未実装）
- 生成した文章・図の事実確認の自動化（人間のレビューを前提とする）

## 必要環境

- Python 3.12（本リポジトリの `knowledge/` `data/` と共通）
- PyYAML（`requirements.txt`）。テストには pytest も必要（`requirements-dev.txt`）
- generateモードを使う場合のみ [Ollama](https://ollama.com)。assembleモードとテストは
  Ollama無しで完結する

## セットアップ

```powershell
$env:PYTHONUTF8="1"
$env:PYTHONIOENCODING="utf-8"

python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Ollamaの準備（generateモードを使う場合のみ）

再ダウンロードを避けるため、まず `ollama list` で既に入っているか確認すること。

```powershell
ollama list
# qwen2.5:14b が無ければ:
ollama serve
ollama pull qwen2.5:14b
```

`projects/network-beginner/book.yaml` の `generation.model` / `generation.base_url` は
`data/user/settings/model_catalog.json` のOllamaプロファイルに合わせてある。
非力な環境では `book.yaml` の `model` をより軽量なモデル（例: `qwen3.5:9b`）に変更すること。

## 設定方法

`projects/network-beginner/` の4ファイルがプロジェクト全体を定義する。

- `book.yaml` — 書籍のタイトル・想定読者・文体方針・出力先
- `outline.yaml` — 章構成（章ごとの目的・前提章・重要語・図解計画）
- `glossary.yaml` — 用語集
- `illustration_style.yaml` — 図解のスタイル（1図あたりの最大ノード数など）

新しい分野の書籍を追加する手順は
[`docs/book-project-format.md`](docs/book-project-format.md) を参照。

## assembleモード（デフォルト・安全）

既存教材をほぼそのまま使い、図解と章末まとめだけを自動生成で追加する。Ollama不要。

```powershell
.venv\Scripts\python.exe -m book_agent validate --project projects/network-beginner
.venv\Scripts\python.exe -m book_agent build --project projects/network-beginner --mode assemble
```

## generateモード

Ollamaで教材を根拠に章本文を書き直す。`--llm mock` を付けると、Ollama無しで
パイプライン全体の疎通だけを確認できる。

```powershell
.venv\Scripts\python.exe -m book_agent build --project projects/network-beginner --mode generate
# Ollama無しでの疎通確認:
.venv\Scripts\python.exe -m book_agent build --project projects/network-beginner --mode generate --llm mock
```

PowerShellスクリプト版（`.venv` を自動検出）:

```powershell
.\scripts\build_book.ps1 -Mode assemble
.\scripts\check_environment.ps1
```

## 出力先

```text
outputs/network-beginner/
├─ builds/<build-id>/   # 実行ごとに新規作成。上書きされない
│  ├─ book.md
│  ├─ glossary.md
│  ├─ illustration-index.md
│  ├─ build-report.json
│  ├─ chapters/*.md
│  └─ illustrations/specs/*.yaml
└─ latest/               # 最新ビルドのコピー（--overwrite か初回のみ更新）
```

## ビューア（viewモード）

`book.md` をブラウザでそのまま開いても、Mermaid図はコードのまま表示される
（GitHub/VS Code/Obsidian等のMermaid対応ビューアでのみ図として見える）。
`view` コマンドは、どのビルドからでも1つの自己完結型HTMLファイルを生成する。
Mermaid.js（`book_agent/assets/vendor/mermaid.min.js`）を埋め込み済みなので、
ネット接続なしでどのブラウザでも図が正しく描画される。

```powershell
.venv\Scripts\python.exe -m book_agent view --project projects/network-beginner
# 既定は outputs/network-beginner/latest/ を読み、同じフォルダに viewer.html を書き出す
```

`--build <build-id>` で特定のビルドを、`--output <path>` で出力先を指定できる。

## テスト方法

Ollama・DeepTutor共に不要。すべて `MockLLMClient` とテスト用の最小フィクスチャ
（`tests/fixtures/`）で完結する。

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## 既存DeepTutorとの役割分担

| | DeepTutor本体 | book_agent |
| --- | --- | --- |
| RAG検索・ナレッジベース管理 | ○（`deeptutor kb create` 等） | 使わない（ファイルを直接読む） |
| BookEngineによる自動執筆 | ○（`data/user/workspace/book/`、JSON形式） | 別レイヤー（Markdown形式、`outputs/`） |
| 対話UI | ○（`deeptutor start`） | 無し（CLIのみ） |
| 初心者向け図解書籍の組み立て | 無し | ○ |

両者は完全に独立しており、どちらかが無くても他方の動作に影響しない。

## 既知の制約

- generateモードは実機のOllama（qwen2.5:14b）で検証済み（2026-07-18、17章すべて生成成功・
  警告/エラー0件）。詳細は [`docs/development-plan.md`](docs/development-plan.md) を参照。
- consistency_checker.py は機械的に検出できる問題のみを対象とし、
  章同士の意味的な矛盾検出は未実装。

## 将来の拡張

- `IllustrationRenderer` インターフェース（`mermaid_generator.generate_mermaid` と
  同じ契約）を実装すれば、SVGや画像生成AIによるレンダラーを追加できる
- `projects/mcp-beginner/` `projects/python-beginner/` `projects/math-beauty/` など、
  知識ベースとプロジェクト設定を差し替えるだけで別分野に展開できる
  （`docs/book-project-format.md` 参照）
