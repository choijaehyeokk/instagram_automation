"""컨셉 공통 데이터 모델. 생성 단계는 이 모델을 JSON으로 저장하고, 렌더링 단계는 JSON을 읽어 이미지를 만든다."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ImageAsset:
    """게시물에 쓰는 이미지와 저작권 정보."""

    path: str = ""            # 로컬 파일 경로 (다운로드 후)
    url: str = ""             # 원본 URL
    page_url: str = ""        # 출처 페이지
    source: str = ""          # wikimedia / pexels / unsplash / local / placeholder
    license: str = ""         # CC BY-SA 4.0, Pexels License ...
    author: str = ""
    query: str = ""           # 검색에 사용한 키워드
    title: str = ""           # 사진 제목·설명 (기사와 관련 있는지 점수 매길 때 사용)

    def credit_line(self) -> str:
        if self.source in ("", "placeholder"):
            return ""
        parts = [p for p in (self.author, self.license, _SOURCE_LABEL.get(self.source, self.source)) if p]
        return ("사진: " + " / ".join(parts)) if parts else ""


_SOURCE_LABEL = {
    "wikimedia": "Wikimedia Commons",
    "pexels": "Pexels",
    "unsplash": "Unsplash",
    "pixabay": "Pixabay",
    "openverse": "Openverse",
    "public": "",
    "press": "",
    "local": "",
}


@dataclass
class Slide:
    """카드뉴스의 내용 카드 한 장 (표지는 Post 자체)."""

    title: str = ""
    body: str = ""
    kind: str = "body"                  # body / outro / (센스 레이아웃) summary·chart·story·compare·closer
    image_query: str = ""
    image: ImageAsset = field(default_factory=ImageAsset)
    data: dict[str, Any] = field(default_factory=dict)   # 센스 레이아웃 카드의 구조 데이터 (표·단계·비교 등)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Slide":
        d = dict(d)
        d["image"] = ImageAsset(**(d.get("image") or {}))
        return cls(**d)


@dataclass
class Post:
    """하나의 인스타그램 게시물 산출물."""

    id: str
    concept: str
    headline: str                       # 이미지에 들어가는 메인 문구(요약 자막 / 명언)
    caption: str                        # 본문
    subline: str = ""                   # 이미지 보조 문구
    category: str = ""                  # 뉴스 분야 or 자기계발 Type
    hashtags: list[str] = field(default_factory=list)
    image_query: str = ""               # 이미지 검색 키워드 (영문 권장)
    image: ImageAsset = field(default_factory=ImageAsset)
    sources: list[dict[str, str]] = field(default_factory=list)  # 참고 기사 [{title,url,publisher}]
    extra: dict[str, Any] = field(default_factory=dict)
    slides: list[Slide] = field(default_factory=list)  # 표지 뒤에 붙는 카드들 (없으면 1장짜리 게시물)

    @property
    def slide_count(self) -> int:
        return 1 + len(self.slides)

    def full_caption(self, share: str = "") -> str:
        """본문 + (공유·댓글 한 줄) + 사진 출처 + 해시태그(최대 5개 — 인스타그램 제한)."""
        from instagen.core.growth import cap_hashtags, place_line

        tags = " ".join(cap_hashtags(self.hashtags))
        parts = [place_line(self.caption.strip(), self.concept, share)]
        credit = self.image.credit_line()
        if credit:
            parts.append(credit)
        if tags:
            parts.append(tags)
        return "\n\n".join(parts)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Post":
        d = dict(d)
        d["image"] = ImageAsset(**(d.get("image") or {}))
        d["slides"] = [Slide.from_dict(x) for x in d.get("slides") or []]
        return cls(**d)


def save_posts(path: Path, posts: list[Post], meta: dict[str, Any] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"meta": meta or {}, "posts": [asdict(p) for p in posts]}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_posts(path: Path) -> tuple[list[Post], dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Post.from_dict(p) for p in data["posts"]], data.get("meta", {})


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
