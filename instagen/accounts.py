"""계정 관리. 계정마다 컨셉(news / mindset)과 디자인 스타일, 레퍼런스 캡쳐를 가진다.

workspace/accounts/<계정id>/
  account.json         계정 설정 + 스타일
  references/          유사 게시글 캡쳐
  batches/<배치id>/    생성 결과 (posts.json, cards/*.png, images/)
  saved/<배치id>/      저장(확정)한 게시물: 1.png + 1_caption.txt ...
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from instagen.config import ROOT, settings
from instagen.core.storage import KST
from instagen.core.template import MINDSET_DEFAULT, NEWS_DEFAULT, StyleSpec

WORKSPACE = Path(__import__("os").getenv("WORKSPACE_DIR") or ROOT / "workspace")

CONCEPTS = {"news": "한국 기사 매거진", "mindset": "자기계발 / 동기부여",
            "factual": "데이터 시각화 (factual.)", "quiz": "상식 퀴즈 (상식평가원)", "timeattack": "두뇌 타임어택"}
PROFILE_DIR = ROOT / "assets" / "profiles"   # 기본 로고 (새 계정 만들 때 자동 연결)


@dataclass
class Account:
    id: str
    name: str
    concept: str                       # news / mindset
    handle: str = ""
    style: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)   # news: count / mindset: per_type, pick, types, vary_layout
    created: str = ""

    # ---- 경로 ----
    @property
    def dir(self) -> Path:
        return WORKSPACE / "accounts" / self.id

    @property
    def ref_dir(self) -> Path:
        return self.dir / "references"

    @property
    def batches_dir(self) -> Path:
        return self.dir / "batches"

    @property
    def saved_dir(self) -> Path:
        return self.dir / "saved"

    @property
    def spec(self) -> StyleSpec:
        return StyleSpec.from_dict(self.style)

    def references(self) -> list[Path]:
        if not self.ref_dir.exists():
            return []
        return sorted(p for p in self.ref_dir.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))

    def batches(self) -> list[Path]:
        if not self.batches_dir.exists():
            return []
        return sorted((p for p in self.batches_dir.iterdir() if (p / "posts.json").exists()), reverse=True)

    def new_batch_dir(self, kind: str) -> Path:
        stamp = datetime.now(KST).strftime("%Y-%m-%d_%H%M%S")
        d = self.batches_dir / f"{stamp}_{kind}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "account.json").write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def default_style(concept: str) -> dict[str, Any]:
    if concept in ("factual", "quiz", "timeattack"):
        logo = PROFILE_DIR / f"{concept}.png"
        return StyleSpec(layout="trend", logo_path=str(logo) if logo.exists() else "").to_dict()
    return (NEWS_DEFAULT if concept == "news" else MINDSET_DEFAULT).to_dict()


def default_options(concept: str) -> dict[str, Any]:
    if concept == "news":
        return {"count": 10, "hours": 30, "web_search": settings.news_use_web_search, "slides": 4, "language": "한국어", "press_images": False, "categories": [],
                "pick": "hot"}   # pick: hot = 도파민(흥미) 우선 / issue = 이슈도(보도량) 우선
    if concept == "factual":
        return {"count": 3, "language": "한국어", "curiosity": True}
    if concept == "quiz":
        return {"count": 1, "round_start": 1, "language": "한국어"}
    if concept == "timeattack":
        return {"count": 4, "levels": [], "language": "한국어", "bg": "minimal"}
    return {"per_type": 3, "pick": 5, "types": [], "vary_layout": True, "slides": 1, "language": "한국어",
            "quote_share": 1.0, "tone": MINDSET_TONE}


MINDSET_TONE = "masculine-v1"   # BECOMING 상남자 톤. 바뀌면 예전에 저장된 명언 비율을 새 기본값으로 한 번 올린다.


def slugify(name: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z가-힣_-]+", "-", name.strip()).strip("-").lower()
    return s or "account"


def create(name: str, concept: str, handle: str = "", aid: str = "") -> Account:
    if concept not in CONCEPTS:
        raise ValueError(f"알 수 없는 컨셉: {concept}")
    base = aid or slugify(name)
    aid, n = base, 2
    while (WORKSPACE / "accounts" / aid).exists():
        aid, n = f"{base}-{n}", n + 1
    acc = Account(id=aid, name=name, concept=concept, handle=handle or "@" + aid,
                  style=default_style(concept), options=default_options(concept),
                  created=datetime.now(KST).isoformat(timespec="seconds"))
    acc.save()
    return acc


def load(aid: str) -> Account:
    data = json.loads((WORKSPACE / "accounts" / aid / "account.json").read_text(encoding="utf-8"))
    acc = Account(**data)
    saved_tone = acc.options.get("tone")
    acc.options = {**default_options(acc.concept), **acc.options}
    if acc.concept == "mindset" and saved_tone != MINDSET_TONE:
        # 예전 화면에서 저장된 명언 비율(기본 30%)이 남아 있으면 자체 문장이 섞여 나온다 → 명언·명대사 100%로 한 번 맞춘다
        acc.options.update(quote_share=1.0, tone=MINDSET_TONE)
        acc.save()
    old_handle = {"@factual.kr": "@factual.data", "@sangsik.lab": "@sangsik.test"}.get(acc.handle)
    if old_handle:  # 처음 넣었던 임시 계정명 → 확정 계정명
        acc.handle = old_handle
        acc.save()
    if _upgrade_style(acc) | _to_sense(acc):
        acc.save()
    return acc


def _to_sense(acc: Account) -> bool:
    """뉴스 계정의 트렌드형 카드를 센스 카드뉴스로 한 번 옮긴다 (나중에 화면에서 트렌드로 되돌리면 그대로 둔다)."""
    if acc.concept != "news" or acc.options.get("sense_migrated") or acc.style.get("layout") != "trend":
        return False
    acc.style = {**acc.style, "layout": "sense"}
    acc.options["sense_migrated"] = True
    return True


_KEEP_ON_UPGRADE = ("logo_path", "copy_tone", "notes", "image_subjects")


def _upgrade_style(acc: Account) -> bool:
    """예전 버전에서 만든 계정을 새 기본 템플릿(뉴스: 트렌드, 동기부여: 시네마)으로 한 번 옮긴다.

    font_title 키가 없으면 예전 버전 스타일이다. 로고·작성 예시는 그대로 둔다.
    """
    if "font_title" in acc.style:
        return False
    old = {"news": ("news_caption", "photo_bottom"), "mindset": ("bottom", "center", "keyword")}.get(acc.concept, ())
    if acc.style.get("layout", old[0] if old else "") not in old:
        return False
    keep = {k: acc.style[k] for k in _KEEP_ON_UPGRADE if acc.style.get(k)}
    acc.style = {**default_style(acc.concept), **keep}
    return True


def list_accounts() -> list[Account]:
    root = WORKSPACE / "accounts"
    if not root.exists() or not any(root.glob("*/account.json")):
        ensure_defaults()
    elif not (root / ".new3").exists():
        ensure_new()
        (root / ".new3").write_text("1")
    return [load(p.parent.name) for p in sorted(root.glob("*/account.json"))]


def ensure_defaults() -> None:
    """처음 실행 시 기본 계정 2개 생성."""
    root = WORKSPACE / "accounts"
    if root.exists() and any(root.glob("*/account.json")):
        return
    create("NowAry 뉴스", "news", settings.brand_news, aid="nowary-news")
    create("BECOMING 동기부여", "mindset", settings.brand_mindset, aid="becoming")
    ensure_new()


NEW_ACCOUNTS = [("factual.", "factual", "@factual.data", "factual"), ("상식평가원", "quiz", "@sangsik.test", "sangsik"),
                ("TIME ATTACK", "timeattack", "@timeattack.iq", "timeattack")]


def ensure_new() -> None:
    """데이터·퀴즈·타임어택 계정이 없으면 한 번 만든다 (계정명은 설정에서 바꾸면 됨)."""
    root = WORKSPACE / "accounts"
    have = {json.loads(p.read_text(encoding="utf-8")).get("concept") for p in root.glob("*/account.json")}
    for name, concept, handle, aid in NEW_ACCOUNTS:
        if concept not in have and not (root / aid).exists():
            create(name, concept, handle, aid=aid)


def first_of(concept: str) -> Account:
    for a in list_accounts():
        if a.concept == concept:
            return a
    return create(CONCEPTS[concept], concept)
