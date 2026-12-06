"""명령줄 진입점 (화면 없이 쓸 때). 보통은 `python -m instagen app` 으로 화면을 띄워 쓴다.

  python -m instagen app                                  # 작업 화면 실행 (브라우저)
  python -m instagen accounts                             # 계정 목록
  python -m instagen auto --account 한국-기사              # 자동 생성 + 카드 렌더링
  python -m instagen manual --account 동기부여 a.png b.png  # 수동 생성 (이미지/캡쳐 → 우리 템플릿)
  python -m instagen analyze --account 동기부여             # references/ 캡쳐 분석 → 스타일 반영
  python -m instagen export --account 동기부여 --batch <배치폴더명> 01,04,07,10,13
  (--sample: API 키 없이 샘플 데이터로 디자인 확인)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from instagen import accounts as acc_mod
from instagen.concepts import concept_for


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="instagen", description="인스타그램 게시물 산출물 생성기")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("app", help="작업 화면 실행")
    sub.add_parser("accounts", help="계정 목록")
    r = sub.add_parser("reels", help="배치의 릴스를 새 설정으로 다시 만들고 ZIP으로 묶기 (API 사용 안 함)")
    r.add_argument("--account", required=True)
    r.add_argument("--batch", default="", help="배치 폴더 이름 (비우면 가장 최근)")
    r.add_argument("--ids", default="", help="예: 01,03 (비우면 전체)")
    f = sub.add_parser("fonts", help="카드뉴스용 무료 폰트 내려받기 / 목록")
    f.add_argument("--list", action="store_true", help="목록과 설치 여부만 표시")
    f.add_argument("keys", nargs="*", help="받을 폰트 키 (비우면 전체)")

    a = sub.add_parser("auto", help="자동 생성")
    a.add_argument("--account", required=True)
    a.add_argument("--sample", action="store_true")

    m = sub.add_parser("manual", help="수동 생성: 이미지/캡쳐 → 우리 템플릿")
    m.add_argument("--account", required=True)
    m.add_argument("images", nargs="+")
    m.add_argument("--use-bg", action="store_true", help="올린 이미지를 배경 사진으로 사용 (사용 권한이 있을 때만)")
    m.add_argument("--note", default="")

    n = sub.add_parser("analyze", help="레퍼런스 캡쳐 분석 → 계정 스타일 저장")
    n.add_argument("--account", required=True)

    e = sub.add_parser("export", help="배치에서 골라 저장")
    e.add_argument("--account", required=True)
    e.add_argument("--batch", required=True)
    e.add_argument("ids")
    return p


def _account(key: str) -> acc_mod.Account:
    for a in acc_mod.list_accounts():
        if key in (a.id, a.name):
            return a
    raise SystemExit(f"계정을 찾을 수 없습니다: {key}  (python -m instagen accounts 로 확인)")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    from instagen.core.llm import LLMError

    try:
        if args.cmd == "app":
            app = Path(__file__).with_name("app.py")
            subprocess.run([sys.executable, "-m", "streamlit", "run", str(app)], check=False)
        elif args.cmd == "accounts":
            for a in acc_mod.list_accounts():
                print(f"{a.id:16s} {a.name:10s} [{a.concept}] {a.handle}  레퍼런스 {len(a.references())}장")
        elif args.cmd == "reels":
            acc = _account(args.account)
            batches = sorted(acc.batches())
            if not batches:
                raise SystemExit("생성된 배치가 없습니다.")
            b = acc.batches_dir / args.batch if args.batch else batches[-1]
            c = concept_for(acc, batch_dir=b)
            ids = [f"{int(x):02d}" for x in args.ids.split(",") if x.strip()] or None
            out = c.reels_zip(ids)
            print(f"✓ {b.name} 릴스 {len(ids or c.load())}개 ZIP → {out}")
        elif args.cmd == "fonts":
            from instagen.core import fonts
            from instagen.core.font_catalog import CATALOG

            if args.list:
                for k, c in CATALOG.items():
                    mark = "✓" if fonts.installed(k) else " "
                    print(f"{mark} {k:14s} {c['category']:4s} {c['label']}")
            else:
                done = fonts.download(args.keys or None)
                print(f"✓ 설치된 폰트 {len(done)}종 → {fonts.FONT_DIR}")
        elif args.cmd == "auto":
            c = concept_for(_account(args.account), sample=args.sample)
            outs = c.run()
            print(f"✓ {len(outs)}장 → {c.dir / 'cards'}")
        elif args.cmd == "manual":
            acc = _account(args.account)
            c = concept_for(acc, batch_dir=acc.new_batch_dir("manual"))
            c.manual([Path(x) for x in args.images], use_upload_as_background=args.use_bg, note=args.note)
            outs = c.render()
            print(f"✓ {len(outs)}장 → {c.dir / 'cards'}")
        elif args.cmd == "analyze":
            from instagen.core.vision import analyze_references

            acc = _account(args.account)
            refs = acc.references()
            if not refs:
                raise SystemExit(f"{acc.ref_dir} 에 캡쳐 이미지를 넣어주세요.")
            spec = analyze_references(refs, acc.concept)
            acc.style = spec.to_dict()
            acc.save()
            print(spec.notes)
        elif args.cmd == "export":
            acc = _account(args.account)
            c = concept_for(acc, batch_dir=acc.batches_dir / args.batch)
            dest = c.export([f"{int(x):02d}" for x in args.ids.split(",")])
            print(f"✓ 저장 → {dest}")
    except LLMError as e:
        raise SystemExit(f"오류: {e}")


if __name__ == "__main__":
    main()
