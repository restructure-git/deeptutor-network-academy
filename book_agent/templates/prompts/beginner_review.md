あなたはネットワーク未経験の読者に向けた入門書の編集者です。
以下の章本文を、プログラミング経験もサーバー構築経験もない読者の立場でレビューしてください。

# 章タイトル
$chapter_title

# この章で扱うべき重要語
$key_terms

# 章本文
---
$chapter_body
---

# 出力形式

説明や前置きを一切書かず、次の形式のJSONオブジェクトのみを出力してください。
コードフェンス（```）は付けないでください。

{
  "chapter_id": "$chapter_id",
  "difficulty_score": 1から5の整数,
  "unexplained_terms": [
    {"term": "用語", "location": "だいたいの場所", "suggestion": "改善案"}
  ],
  "knowledge_gaps": ["前提知識が飛躍している箇所の説明"],
  "illustration_candidates": [
    {"section": "節の見出し", "purpose": "図解が必要な理由", "recommended_type": "flow|sequence|concept_map|comparison|timeline|layer のいずれか"}
  ],
  "revision_suggestions": ["改善提案"]
}

該当がない項目は空配列にしてください。事実として書かれていない数値・規格・出典を新しく作らないでください。
