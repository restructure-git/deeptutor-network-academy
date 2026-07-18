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
- 動画・SNS・プレゼン等での再利用を想定した構造化データ一式（`content-package/`）を
  自動生成する（下記「Content Package」参照）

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
│  ├─ illustrations/specs/*.yaml
│  └─ content-package/           # 下記「Content Package」参照
└─ latest/               # 最新ビルドのコピー（--overwrite か初回のみ更新）
```

## Content Package

`book.md`/`chapters/*.md` は「読む」ためのMarkdownだが、`content-package/` は
「動画・SNS・プレゼンなど別のメディアへ再利用する」ための構造化データ（YAML）。
`assemble`/`generate` どちらのモードでビルドしても、既存の出力に加えて自動生成される
（書籍生成そのものの挙動は変更していない）。

```text
content-package/
├─ manifest.yaml          # project/version/generated_at/language/chapters一覧
├─ glossary.yaml          # 用語集（glossary.mdと同じデータをYAMLで）
├─ concepts.yaml          # 教材全体の重要概念一覧（用語集の用語名を集約）
├─ claims.yaml            # 本文解説セクションを文単位に分割した「主張」一覧
├─ visual-specs.yaml      # 図解の一覧（id/種類/章/キャプション/状態）
└─ chapters/
   ├─ chapter-01.yaml     # 章ごとの構造化データ（下記参照）
   └─ ...
```

各章のYAMLは、知識ベースの原文（`knowledge/network/*.md`）が既に持っている
`##`見出し単位のセクション構造をそのまま使う。LLMは呼ばない（`generate`モードで
本文が書き換わっていても、content-packageは常に元の知識ベースの構造から作られる）。

```yaml
id: chapter-01
title: インターネットの向こう側
learning_goal:        # 「この章のゴール」セクションの箇条書き
  - ...
core_message: ...     # outline.yamlのpurpose(章の一文要約)をそのまま使用
sections:
  - id: explanation    # goal/intro/diagram/explanation/misconceptions/quiz/answers/ai_dev
    title: 本文解説（なぜそうなるのか）
    explanation: ...
    key_terms: [...]          # この章のkey_termsのうち、このセクション本文に登場するもの
    misconceptions: [...]     # id=misconceptionsのセクションのみ、段落単位で分割
    visual_refs: [...]        # id=diagramのセクションのみ、この章の図解ID一覧
summary:
  - ...
```

**既知の制約（ヒューリスティック）**:
`core_message`はoutline.yamlの`purpose`をそのまま転用しており、独立した要約生成は
行っていない。`claims.yaml`は「本文解説セクションを句点(。)で文単位に分割したもの」
であり、文単位の事実検証（fact-checking）は行っていない――どの文がどの教材ファイル
由来かを追跡可能にすることが目的。

```powershell
.venv\Scripts\python.exe -m book_agent build --project projects/network-beginner --mode assemble
# outputs/network-beginner/latest/content-package/ に生成される
```

## Content Package v2

`content-package/` の全ファイルに `schema_version: 2` 相当の新フィールドが
追加された。目的は video-script-prototype（`beginner-content-studio`）を作る
過程で判明した「動画/SNS/スライド生成に足りないメタデータ」を埋めること。
**v1のフィールドは名前・型・意味とも一切変更していない** ため、`beginner-content-studio`
を含む既存のv1利用側は無改修のまま動作し続ける（`dict.get(...)`で未知キーを
無視する読み方をしていれば影響を受けない）。

**manifest.yamlの構造について（開発指示書との意図的な差分）**:
指示書の例では `project: {id, language}` のようなネスト構造が示されていたが、
実際にはネストせず、`project`/`language`/`version`/`chapters` はv1のまま
トップレベルのフラットな文字列として維持し、新フィールドは同じ階層に
兄弟として追加した。理由は `beginner-content-studio` の
`PackageManifest.from_dict()` が `project` を `str(data.get("project", ""))`
としてv1形式前提で読んでおり、ネスト化すると同リポジトリを壊すため。
互換性を壊さない形でのフィールド追加を優先した、意図的な設計判断。

```yaml
# manifest.yaml
project: mini-network       # v1のまま（フラット文字列）
version: 1                  # v1のまま
generated_at: ...
language: ja                # v1のまま
chapters: [chapter-01, ...] # v1のまま
schema_version: 2                      # 新規: パッケージ形式のバージョン番号
target_audience: テスト用の読者          # 新規: book.yamlのaudience.descriptionから
reading_level: beginner                # 新規: book.yamlのaudience.reading_levelから
default_learning_time_minutes: 10      # 新規: 章のデフォルト学習時間(分)
```

| ファイル | 追加フィールド | 由来・用途 |
| --- | --- | --- |
| `manifest.yaml` | `schema_version` | パッケージ形式のバージョン番号。validatorが2であることを検査する。 |
| | `target_audience`, `reading_level` | book.yamlの`audience.description`/`audience.reading_level`を転用（新規データではない）。動画/SNS向けに難易度を伝える。 |
| | `default_learning_time_minutes` | 章のデフォルト学習時間(分)。book.yaml/outline.yamlに実データが無いため固定値10分。将来値が用意され次第置き換え可能。 |
| `chapters/*.yaml` | `target_audience`, `reading_level`, `estimated_learning_time_minutes` | 章ごとの上書き機構がoutline.yamlに無いため、常にmanifestのデフォルト値を継承する。 |
| | `prerequisite` | 新規データではなく、outline.yamlの既存`prerequisites`（章の前提章ID）をそのまま転用。 |
| | `difficulty`（将来用） | データソースが無いため常に`null`。将来モデルが用意され次第埋める。 |
| `sections`（章内） | `estimated_duration`（将来用） | セクション単位の所要時間データソースが無いため常に`null`。 |
| `claims.yaml` | `chapter_id`, `section_id` | どの章・セクションの文かを追跡可能にする（`本文解説`セクション由来）。 |
| | `verification_status` | 常に`"unverified"`。本エクスポーターはファクトチェックを行わないため、`"verified"`を設定することは無い――将来のResearch Agent用に予約された値。 |
| `visual-specs.yaml` | `chapter_id`, `section_id` | `chapter`（v1・互換維持のため残置）と同じ値を`chapter_id`にも設定。`section_id`は「図解」セクションを持つ章なら`"diagram"`、無ければ空文字。 |
| | `purpose` | 図の目的。既存の`IllustrationSpec.purpose`（無ければ`title`にフォールバック）。 |
| | `caption` | キャプションが無い図は空文字ではなく **YAML `null`** を出力する（存在しないキャプションを捏造しない）。 |
| | `visual_notes`（将来用） | データソースが無いため常に`null`。 |

**Validatorの追加検査項目**（`validate_content_package()`、
`book_agent.content_package_exporter`）:

- `manifest.schema_version` が2であること
- `claims.yaml`の`chapter_id`が実在する章IDを参照していること
- `visual-specs.yaml`の`chapter_id`（無ければ`chapter`）が実在する章IDを参照していること
- `estimated_learning_time_minutes`/`default_learning_time_minutes`が負の値でないこと
- `reading_level`が空文字でないこと

検出結果は既存の`ConsistencyIssue`型で返され、`build_book()`が
`BuildResult.errors`/`.warnings`に自動マージする（`consistency_checker.check_book()`
と同じ扱い）。

**v1データの移行（欠損フィールドの扱い）**:
v1形式の`content-package`を読み直す/再生成する場合、新フィールドが存在しない
状態からは「エラーにする」のではなく「`null`または manifest のデフォルト値で
補う」方針を取っている。実装上は全ての新フィールドがdataclassの
デフォルト値付きキーワード引数のため、v1相当の呼び出し（新フィールドを渡さない）
でも例外を起こさず、上記の既定値（空文字/`null`/`10`分/`"unverified"`など）で
自動的に埋まる。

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

- 本開発環境にはOllama・`deeptutor`パッケージ共にインストールされていないため、
  generateモードの実際のOllama応答による動作確認は未実施（`--llm mock`での疎通確認のみ）。
  詳細は [`docs/development-plan.md`](docs/development-plan.md) を参照。
- consistency_checker.py は機械的に検出できる問題のみを対象とし、
  章同士の意味的な矛盾検出は未実装。

## 将来の拡張

- `IllustrationRenderer` インターフェース（`mermaid_generator.generate_mermaid` と
  同じ契約）を実装すれば、SVGや画像生成AIによるレンダラーを追加できる
- `projects/mcp-beginner/` `projects/python-beginner/` `projects/math-beauty/` など、
  知識ベースとプロジェクト設定を差し替えるだけで別分野に展開できる
  （`docs/book-project-format.md` 参照）
