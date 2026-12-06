"""명령줄 진입점.

  python -m instagen list
  python -m instagen news run
  python -m instagen mindset generate --per-type 3
  python -m instagen mindset select 01,04,07,10,13

공통 옵션: --date YYYY-MM-DD (산출물 폴더 날짜), --sample (API 키·네트워크 없이 샘플 데이터로 디자인 확인)
"""
from __future__ import annotations

import argparse
import sys

from instagen.concepts import REGISTRY


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="instagen", description="인스타그램 게시물 산출물 생성기")
    parser.add_argument("--date", default=None, help="산출물 날짜 폴더 (기본: 오늘, KST)")
    parser.add_argument("--sample", action="store_true", help="API 없이 샘플 데이터로 실행")
    sub = parser.add_subparsers(dest="concept", required=True)
    sub.add_parser("list", help="사용 가능한 컨셉 보기")
    for name, cls in REGISTRY.items():
        p = sub.add_parser(name, help=cls.description)
        cls.add_arguments(p.add_subparsers(dest="action", required=True))
    return parser


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔 한글
    args = build_parser().parse_args(argv)
    if args.concept == "list":
        for name, cls in REGISTRY.items():
            print(f"{name:10s} {cls.description}")
        return

    from instagen.core.llm import LLMError

    concept = REGISTRY[args.concept](date=args.date, sample=args.sample)
    opts = {k: v for k, v in vars(args).items() if k not in {"concept", "action", "date", "sample"}}
    action = args.action.replace("-", "_")
    if action == "types":
        from instagen.concepts.mindset.post_types import TYPES

        for t in TYPES:
            print(f"{t.key:12s} {t.name:5s} [{t.layout}] {t.mood}")
        return
    try:
        getattr(concept, action)(**opts)
    except LLMError as e:
        raise SystemExit(f"오류: {e}")


if __name__ == "__main__":
    main()
