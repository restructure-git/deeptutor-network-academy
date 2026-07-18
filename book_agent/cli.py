"""``python -m book_agent <command> ...``

Two commands for now: ``validate`` (config + cross-reference checks only,
no build) and ``build`` (runs the full pipeline). Kept as plain argparse --
no extra CLI framework dependency for two subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from book_agent.book_builder import BuildAbortedError, build_book
from book_agent.llm.mock_client import MockLLMClient
from book_agent.llm.ollama_client import OllamaClient
from book_agent.project_loader import LoadedProject, load_project, validate_project
from book_agent.viewer_builder import build_viewer


def _cmd_validate(args: argparse.Namespace) -> int:
    project_dir = Path(args.project)
    issues = validate_project(project_dir)
    if issues:
        print(f"[NG] {len(issues)} 件の問題が見つかりました:")
        for issue in issues:
            print(f"  - {issue}")
        return 1
    print("[OK] プロジェクト設定は妥当です。")
    return 0


def _make_llm_client(loaded: LoadedProject, backend: str):
    generation = loaded.project.generation
    if backend == "mock":
        return MockLLMClient()
    return OllamaClient(
        model=generation.model,
        base_url=generation.base_url,
        temperature=generation.temperature,
        timeout_seconds=generation.timeout_seconds,
    )


def _cmd_build(args: argparse.Namespace) -> int:
    project_dir = Path(args.project)
    issues = validate_project(project_dir)
    if issues:
        print(f"[NG] ビルド前検証で {len(issues)} 件の問題が見つかりました:")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    loaded = load_project(project_dir)

    llm_client = None
    if args.mode == "generate" or args.review_with_llm:
        try:
            llm_client = _make_llm_client(loaded, args.llm)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user directly
            print(f"[NG] LLMクライアントの初期化に失敗しました: {exc}")
            return 1

    try:
        result, build_dir = build_book(
            loaded,
            mode=args.mode,
            overwrite=args.overwrite,
            llm_client=llm_client,
            review_with_llm=args.review_with_llm,
        )
    except BuildAbortedError as exc:
        print(f"[NG] ビルドを中止しました: {exc}")
        return 1

    print(f"[OK] ビルド完了: {build_dir}")
    print(f"  生成章数: {result.chapters_generated} / 再利用章数: {result.chapters_reused}")
    print(f"  図解数: {result.illustration_count}")
    print(f"  警告: {result.warning_count} / エラー: {result.error_count}")
    if result.warnings:
        print("  主な警告:")
        for w in result.warnings[:10]:
            print(f"    - {w}")
    if result.errors:
        print("  主なエラー:")
        for e in result.errors[:10]:
            print(f"    - {e}")
    return 0 if result.error_count == 0 else 2


def _cmd_view(args: argparse.Namespace) -> int:
    project_dir = Path(args.project)
    issues = validate_project(project_dir)
    if issues:
        print(f"[NG] プロジェクト設定に {len(issues)} 件の問題が見つかりました:")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    loaded = load_project(project_dir)
    output_root = loaded.project.repo_root / loaded.project.output.directory
    build_dir = output_root / args.build if args.build != "latest" else output_root / "latest"

    if not build_dir.exists():
        print(f"[NG] ビルドディレクトリが見つかりません: {build_dir}")
        return 1

    try:
        output_path = build_viewer(build_dir, Path(args.output) if args.output else None)
    except FileNotFoundError as exc:
        print(f"[NG] {exc}")
        return 1

    print(f"[OK] ビューアを作成しました: {output_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m book_agent", description="初心者向け図解書籍制作エージェント")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="プロジェクト設定を検証する")
    validate_parser.add_argument("--project", required=True, help="例: projects/network-beginner")
    validate_parser.set_defaults(func=_cmd_validate)

    build_parser_ = subparsers.add_parser("build", help="書籍をビルドする")
    build_parser_.add_argument("--project", required=True, help="例: projects/network-beginner")
    build_parser_.add_argument("--mode", choices=["assemble", "generate"], default="assemble")
    build_parser_.add_argument("--overwrite", action="store_true", help="outputs/.../latest/ を上書きする")
    build_parser_.add_argument(
        "--review-with-llm", action="store_true", help="初心者レビューでLLM(Ollama)による構造化レビューも行う"
    )
    build_parser_.add_argument(
        "--llm", choices=["ollama", "mock"], default="ollama", help="generateモード/レビューで使うLLMバックエンド"
    )
    build_parser_.set_defaults(func=_cmd_build)

    view_parser = subparsers.add_parser("view", help="ビルド済みの本から自己完結型HTMLビューアを作る")
    view_parser.add_argument("--project", required=True, help="例: projects/network-beginner")
    view_parser.add_argument("--build", default="latest", help="outputs/<id>/ 以下のビルドディレクトリ名 (既定: latest)")
    view_parser.add_argument("--output", default=None, help="出力先HTMLパス (既定: <ビルドディレクトリ>/viewer.html)")
    view_parser.set_defaults(func=_cmd_view)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
