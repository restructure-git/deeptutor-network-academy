---
title: スタックされたPR
order: 7
tags: [github-basics, stacked-pr]
status: draft
source_note: 実例は deeptutor-network-academy リポジトリの実際のPR依存関係(PR #2 base:master, PR #3 base:PR#2のブランチ, PR #4 base:PR#3のブランチ)から引用
---

# 7. スタックされたPR

## この章のゴール

- 「スタックされたPR」とは何かを説明できる
- なぜ、まだマージされていないブランチの上に、さらに新しいブランチを重ねることがあるのかを理解できる
- 実例をもとに、3段階に積み重なったPRの依存関係を説明できる

## ソクラテス式導入

Q. まだ完成していない土台の上に、次の工事を進めることは、無謀でしょうか？
　それとも、状況によっては合理的な選択でしょうか？

（利用者に考えさせてから、次に進む）

## 図解

```
master
  │
  └─ feature/content-package-export （PR #2: base=master）
        │
        └─ feature/content-package-v2 （PR #3: base=feature/content-package-export）
              │
              └─ feature/security-beginner-book （PR #4: base=feature/content-package-v2）
```

```mermaid
graph LR
  master[master]
  export["feature/content-package-export (PR #2)"]
  v2["feature/content-package-v2 (PR #3)"]
  book["feature/security-beginner-book (PR #4)"]
  master --> export
  export --> v2
  v2 --> book
```

## 本文解説（なぜそうなるのか）

「スタックされたPR」とは、あるPRのbaseブランチが、まだマージされていない別のPRのブランチである状態のことです。つまり、PRが積み木のように何段にも積み重なっている状態を指します。

なぜこのようなことをするのでしょうか。理由は、「まだマージされていない機能に依存する、次の作業をすぐに始めたい」場合があるからです。実際に `deeptutor-network-academy` リポジトリでは、次のような3段階のスタックが実際に存在しています。

PR #2 (`feature/content-package-export` → `master`) は、content-packageというデータ形式をv1として最初に追加する提案です。このPR #2がまだマージされていない段階で、それをさらに拡張するPR #3 (`feature/content-package-v2` → `feature/content-package-export`) が作られました。これは、v2の機能がv1のコードに依存しているため、v1のマージを待たずに開発を進めるための判断です。さらにそのPR #3の上に、実際にこの機能を使った書籍を追加するPR #4 (`feature/security-beginner-book` → `feature/content-package-v2`) が積み重なっています。

このスタック構造の注意点は、もし一番下のPR #2の内容が大きく変更されたり、却下されたりした場合、その上に積み重なっているPR #3・PR #4にも影響が及ぶ、という点です。スタックされたPRは、開発を並行して進められる一方で、下の層が変わると上の層にも影響するという依存関係を抱えることになります。

## よくある誤解

「PRは必ずmasterからだけ作られる」というのはよくある誤解です。実例で見たように、PRのbaseは必ずしもmasterである必要はなく、まだマージされていない別のPRのブランチをbaseにすることもできます。

## 理解度チェック

**○×問題**
1. Pull Requestのbaseブランチは、必ずmaster(本流)でなければならない。（　）

**四択問題**
2. スタックされたPRを作る主な理由として最も適切なものはどれか。
   a. リポジトリの容量を節約するため
   b. まだマージされていない機能に依存する作業を、マージを待たずに進めるため
   c. コミットメッセージを省略できるようにするため
   d. レビューを不要にするため

**記述問題**
3. 3段階にスタックされたPRの一番下(PR #2)の内容が大きく変わった場合、上の層(PR #3・PR #4)にどんな影響がありうるか説明せよ。

## 解答例

1. ×（まだマージされていない別のPRのブランチをbaseにすることもできる）
2. b
3. 解答例: PR #3・PR #4は、PR #2のブランチの内容を土台にして作られているため、PR #2の内容が大きく変わると、その上に積み重なっているPR #3・PR #4にも影響が及び、場合によっては作り直しが必要になることがある。
