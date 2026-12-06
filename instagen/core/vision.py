"""이미지를 Claude에 보내기 위한 도우미 + 레퍼런스 스타일 분석."""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from instagen.core.template import LAYOUTS, TREATMENTS, StyleSpec


def image_block(path: Path | str, max_side: int = 1400) -> dict[str, Any]:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(buf.getvalue()).decode()}}


ANALYZE_SYSTEM = f"""당신은 인스타그램 카드뉴스/명언 계정의 아트 디렉터입니다.
작업자가 '이런 느낌으로 만들고 싶다'며 다른 계정의 게시물 캡쳐를 여러 장 보냅니다.
공통된 디자인 특징과 글 톤을 읽어서, 우리 템플릿 엔진의 설정값으로 바꿔주세요.
특정 계정의 로고·문구·사진을 그대로 베끼는 게 아니라 '느낌'(배치, 색감, 글자 크기, 톤)만 가져옵니다.

설정값 규칙:
- layout: {", ".join(f"{k}({v})" for k, v in LAYOUTS.items())} 중 하나
- treatment: {", ".join(f"{k}({v})" for k, v in TREATMENTS.items())} 중 하나
- brightness: noir일 때 결과 평균 밝기 30~90 (어두울수록 작게). 아니면 0
- overlay: 사진 위 검정 덮개 0~0.7
- bottom_shade: 하단 그라데이션 유무
- accent / text_color / sub_color: #RRGGBB
- headline_size: 메인 문장 최대 글자 크기 48~110 (1080px 폭 기준)
- headline_max_lines: 1~5
- font: bold(고딕) 또는 serif(명조)
- align: left 또는 center
- show_category(분야 태그), show_label(상단 영문 라벨), show_index(01/10), show_date, show_credit: true/false
- margin: 좌우 여백 48~120
- notes: 공통 디자인 특징 요약 3~5줄 (한국어)
- copy_tone: 글(자막·본문)의 말투·길이·구성 특징 3~5줄 (한국어). 이후 글 생성 지침으로 쓰인다.
- image_subjects: 자주 쓰인 사진 소재를 영어 검색어 3~8개

반드시 JSON만 출력: {{"layout": "...", "treatment": "...", ..., "image_subjects": ["..."]}}"""


def analyze_references(paths: list[Path], concept: str, llm=None) -> StyleSpec:
    from instagen.core.llm import LLM

    llm = llm or LLM()
    content: list[dict[str, Any]] = []
    for i, p in enumerate(paths[:12], 1):
        content.append({"type": "text", "text": f"레퍼런스 {i}"})
        content.append(image_block(p))
    kind = "한국 뉴스 매거진(실사진 기반)" if concept == "news" else "자기계발/동기부여 명언 계정(검정 톤, 남성적)"
    content.append({"type": "text", "text": f"우리 계정 컨셉: {kind}\n위 레퍼런스들의 공통된 느낌을 설정값 JSON으로 주세요."})
    data = llm.json(ANALYZE_SYSTEM, content, max_tokens=8000)
    return StyleSpec.from_dict(data)
