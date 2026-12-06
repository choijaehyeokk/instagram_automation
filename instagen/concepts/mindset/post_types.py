"""자기계발 계정의 글 Type 정의. 새 Type은 여기에 추가하면 된다.

layout: center(가운데 명언) / bottom(하단 굵은 문장) / keyword(큰 키워드 + 문장)
image_keywords: 이미지 검색어 (영어). 흑백 처리되므로 색은 신경 쓰지 않아도 된다.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PostType:
    key: str
    label: str          # 이미지 상단 작은 라벨 (영문 대문자)
    name: str           # 한글 이름
    mood: str           # 글의 느낌 (프롬프트에 사용)
    layout: str
    image_keywords: tuple[str, ...]


TYPES: list[PostType] = [
    PostType("discipline", "DISCIPLINE", "규율",
             "냉정하고 단호하다. 감정보다 시스템, 동기보다 습관. 짧고 끊어지는 문장.",
             "bottom", ("man training alone gym dark", "boxer wrapping hands", "runner early morning", "barbell chalk")),
    PostType("stoic", "STOIC", "스토아",
             "고요하고 묵직하다. 통제할 수 있는 것과 없는 것, 감정의 주인. 철학적이지만 쉬운 말.",
             "center", ("marble statue", "stone sculpture face", "ancient columns", "lone man mountain")),
    PostType("ambition", "AMBITION", "야망",
             "뜨겁고 공격적이다. 평범함을 거부하는 승부욕, 큰 목표, 대가를 치르는 각오.",
             "keyword", ("lion portrait", "skyscraper night", "chess king", "wolf portrait")),
    PostType("solitude", "SOLITUDE", "고독",
             "조용하고 깊다. 혼자 있는 시간의 힘, 외로움을 성장으로 바꾸는 태도.",
             "center", ("man silhouette window", "lone tree fog", "empty road night", "man walking alone city")),
    PostType("resilience", "RESILIENCE", "회복력",
             "거칠지만 따뜻하다. 무너져도 다시 일어서는 사람. 실패를 견디는 힘.",
             "bottom", ("storm sea waves rocks", "mountain climber", "boxer tired", "rain on man")),
    PostType("hard_truth", "HARD TRUTH", "팩트",
             "직설적이고 뼈 때린다. 듣기 불편하지만 맞는 말. 핑계를 깨는 한 문장.",
             "keyword", ("man in suit shadow", "clock dark", "mirror reflection man", "smoke dark")),
]

BY_KEY = {t.key: t for t in TYPES}
