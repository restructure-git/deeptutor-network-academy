# 開発計画と進捗（初心者向け図解書籍制作エージェント）

実装指示書のPhase 1〜8に対応。詳細な設計判断は `docs/architecture.md` を参照。

| Phase | 内容 | 状態 |
| --- | --- | --- |
| 1 | 調査と安全確認 | 完了。`knowledge/` `data/` `patches/` は未変更、DeepTutor/Ollamaはこの開発環境に未インストールであることを確認済み |
| 2 | プロジェクト設定（book.yaml/outline.yaml/glossary.yaml/illustration_style.yaml + ローダー + バリデーション） | 完了 |
| 3 | assembleモード（教材読み込み→章組み立て→一冊のMarkdown→上書き防止→ビルドレポート） | 完了 |
| 4 | 初心者レビュー（静的チェック＋MockLLM構造化レビュー＋Ollama接続抽象化） | 完了 |
| 5 | 図解（仕様→Mermaid生成→図番号→キャプション→代替テキスト→章への挿入） | 完了 |
| 6 | 全体チェック（用語揺れ・章番号・図番号・Mermaid構文・レポート） | 完了（機械的チェックのみ。LLM補助チェックは未実装、下記「今後」参照） |
| 7 | generateモード（Ollamaによる章生成・エラー処理・既存原稿保護） | 完了。ただし本開発環境にOllamaがインストールされていないため、`--llm mock` でのパイプライン疎通確認のみ実施し、実際のOllama応答での動作確認は未実施 |
| 8 | テストと文書（pytest・README・architecture・新規テーマ作成手順） | 完了 |

## 既知の制約・今後の課題

- **本開発環境ではOllamaが未インストール**のため、`generate` モードは
  `MockLLMClient` でパイプライン全体の疎通のみ確認した。実際の `qwen2.5:14b` を
  使った生成品質・所要時間は未検証。Ollamaが使える環境で
  `python -m book_agent build --project projects/network-beginner --mode generate`
  を実行して確認すること。
- **consistency_checker.py はLLM補助チェック（章同士の矛盾検出、意味的な重複検出）を
  実装していない**。機械的に検出できるもの（章番号・見出し階層・図番号重複・
  Mermaid構文・用語集の別名drift等）のみ。将来、`beginner_reviewer.py` と同様の
  `LLMClient` 抽象を使って追加できる設計にはなっている。
- **画像生成AI・PDF/EPUB出力・Web検索・GUI等は未実装**（指示書のスコープ外）。
  `IllustrationRenderer` に相当する抽象は現状Mermaid専用の関数群
  （`mermaid_generator.py`）のみで、将来SVG/画像レンダラーを追加する場合は
  `generate_mermaid` と同じ入出力契約（`IllustrationSpec -> IllustrationSpec`、
  例外を投げず `status` で失敗を表現する）に合わせて追加すること。
- **章本文の事実確認は自動化されていない**。assembleモードは既存教材をそのまま
  使うため元の正確性に依存し、generateモードはLLMの出力を鵜呑みにせず
  人間のレビューを前提とする。
