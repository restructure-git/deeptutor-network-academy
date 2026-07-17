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
