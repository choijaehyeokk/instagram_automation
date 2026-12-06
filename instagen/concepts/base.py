"""컨셉 플러그인 인터페이스.

새 컨셉 추가 방법:
  1. instagen/concepts/<이름>/ 폴더를 만들고 Concept를 상속한 클래스를 작성
  2. generate()는 글/이미지 소재를 만들어 JSON으로 저장 (posts.json)
  3. render()는 JSON을 읽어 최종 PNG와 캡션 txt를 만든다
  4. instagen/concepts/__init__.py 의 REGISTRY에 등록
생성(generate)과 렌더링(render)이 분리되어 있어서, 중간에 posts.json을 직접 고친 뒤 render만 다시 돌릴 수 있다.
"""
from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from pathlib import Path

from instagen.core.models import Post
from instagen.core.storage import run_dir


class Concept(ABC):
    name: str = ""
    description: str = ""

    def __init__(self, date: str | None = None, sample: bool = False):
        self.date = date
        self.sample = sample
        self.dir: Path = run_dir(self.name, date)

    # CLI 확장 (컨셉별 하위 명령 추가)
    @classmethod
    def add_arguments(cls, sub: argparse._SubParsersAction) -> None:  # noqa: SLF001
        pass

    @abstractmethod
    def generate(self, **opts) -> list[Post]:
        """소재 수집 + 글 작성 + 이미지 확보 → posts.json 저장"""

    @abstractmethod
    def render(self, **opts) -> list[Path]:
        """posts.json → PNG + 캡션 텍스트"""

    def run(self, **opts) -> list[Path]:
        self.generate(**opts)
        return self.render(**opts)
