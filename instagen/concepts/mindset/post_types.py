"""자기계발 계정의 글 Type 정의. 새 Type은 여기에 추가하면 된다.

layout: cinema(흑백 사진 + 가운데 명조 문장, 명언형) / split(위·아래 두 장면, 한 줄씩 반전형)
        (예전 레이아웃 center / bottom / keyword 도 계속 쓸 수 있다)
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
             "냉정하고 단호하다. 미루기·핑계·습관·시간 관리. 동기보다 시스템. 짧고 끊어지는 문장.",
             "split", ("alarm clock dark morning", "desk lamp late night", "man walking city dawn", "notebook pen dark", "barbell chalk hands")),
    PostType("stoic", "STOIC", "스토아",
             "고요하고 묵직하다. 통제할 수 있는 것과 없는 것, 남의 시선, 분노와 불안을 다루는 법. 철학적이지만 쉬운 말.",
             "cinema", ("marble statue", "man sitting alone dark room", "lone man mountain fog", "calm sea dark", "rain window night")),
    PostType("ambition", "AMBITION", "야망",
             "조용히 뜨겁다. 일·커리어·돈에 대한 진짜 욕심, 남과의 비교 대신 내 기준, 대가를 치르는 각오. 허세 없이.",
             "split", ("office window city night", "subway window reflection", "chess king piece", "city skyline dark", "man walking crosswalk")),
    PostType("solitude", "SOLITUDE", "고독",
             "조용하고 깊다. 혼자 있는 시간, 멀어진 관계, 연락·이별·친구, 외로움을 견디는 태도.",
             "cinema", ("man silhouette window", "empty road night", "phone on table dark", "empty chair", "two coffee cups")),
    PostType("resilience", "RESILIENCE", "회복력",
             "거칠지만 따뜻하다. 실패·퇴사·탈락 뒤 다시 시작하는 사람, 부모와 가족, 버텨 온 날들.",
             "split", ("man running rain night", "old hands holding", "home window night", "stairs climbing dark", "sunrise road")),
    PostType("hard_truth", "HARD TRUTH", "팩트",
             "직설적이고 뼈 때린다. SNS 비교, 소비, 말과 행동의 차이, 스스로에게 하는 거짓말. 듣기 불편하지만 맞는 말.",
             "cinema", ("mirror reflection man dark", "phone screen dark face", "clock dark", "wallet empty table", "man head in hands")),
]

BY_KEY = {t.key: t for t in TYPES}
