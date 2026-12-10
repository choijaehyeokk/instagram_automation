"""조회수(도달)를 위한 공통 규칙 — 모든 계정의 캡션과 업로드 계획에 적용.

근거 (2026년 인스타그램):
- 릴스 추천의 큰 신호는 시청 시간, 도달 대비 좋아요, DM 공유. 공유·댓글이 나올 장치가 없으면 처음 시험 집단(100~150명)에서 멈춘다.
- 해시태그는 게시물당 5개까지만 쓸 수 있다(2025.12~). 대신 캡션 첫 줄의 핵심어가 검색·추천에 쓰인다.
- 같은 계정에서 여러 편을 몇 분 안에 몰아 올리면 서로 시험 집단을 나눠 먹는다 → 하루 2~3편을 시간 간격을 두고.
"""
from __future__ import annotations

import re
import zlib
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from instagen.core.models import Post

MAX_HASHTAGS = 5

# 계정 성격별 공유·댓글 한 줄. 저장·팔로우 구걸, 질문으로 끝내는 '여러분의 생각은?'류는 쓰지 않는다.
SHARE_LINES: dict[str, list[str]] = {
    "news": [
        "이 소식 알아야 할 사람이 떠오르면 보내주세요.",
        "주변에 이 얘기 궁금해할 사람에게 공유해 주세요.",
        "내 지갑·내 일과 관련 있는 친구에게 보내두세요.",
    ],
    "factual": [
        "이 숫자에 놀랄 친구에게 보내보세요.",
        "이 얘기 하던 친구에게 보내주세요.",
        "예상과 달랐다면 친구에게도 맞혀보라고 보내보세요.",
    ],
    "timeattack": [
        "정답을 먼저 댓글로 남기고, 아래 풀이로 확인하세요.",
        "몇 초 걸렸는지 댓글로 남기고 친구에게도 보내보세요.",
        "풀었다면 정답을 댓글로. 친구는 몇 초 걸리는지 보내보세요.",
    ],
    "quiz": [
        "몇 문제 맞혔는지 댓글로 남겨주세요.",
        "친구에게 보내서 누가 더 많이 맞히는지 겨뤄보세요.",
    ],
    "mindset": [
        "이 말이 필요한 사람에게 보내주세요.",
        "오늘 이 문장이 필요한 한 사람에게 보내라.",
    ],
}

# 정답을 공개하는 퀴즈형 계정: 정답 줄 바로 위에 댓글 유도 + 스포일러 여백을 둔다
ANSWER_FIRST = {"timeattack", "quiz"}
_ANSWER = re.compile(r"^\s*(\[?정답\]?\s*[:：]|정답은|A\s*[.:：])")

# 기본 글꼴(Pretendard·SUIT 등)에 한자가 없어 표지에 □로 깨진다 → 기사 제목의 약어 한자를 한글로
HANJA = {
    "美": "미국", "中": "중국", "日": "일본", "北": "북한", "南": "남한", "韓": "한국", "英": "영국", "佛": "프랑스",
    "獨": "독일", "露": "러시아", "印": "인도", "伊": "이탈리아", "加": "캐나다", "濠": "호주", "與": "여당", "野": "야당",
    "靑": "청와대", "尹": "윤석열", "李": "이재명", "文": "문재인", "朴": "박근혜", "故": "고", "前": "전", "現": "현",
    "新": "신", "反": "반", "親": "친", "對": "대", "比": "대비", "株": "주식", "億": "억", "兆": "조", "高": "고", "低": "저",
    "女": "여", "男": "남", "軍": "군", "檢": "검찰", "警": "경찰", "法": "법원", "院": "원", "黨": "당", "社": "사",
    "車": "차", "銀": "은행", "大": "대", "小": "소", "上": "상", "下": "하", "半": "반", "全": "전", "初": "첫", "核": "핵",
}
_HANJA_RE = re.compile(r"[一-鿿㐀-䶿豈-﫿]")


def hanja_to_hangul(text: str) -> str:
    """기사 제목식 약어 한자(美·中·與 …)를 한글로. 모르는 한자는 지운다(□로 깨지는 것보다 낫다)."""
    if not text or not _HANJA_RE.search(text):
        return text
    out = "".join(HANJA.get(ch, ch) for ch in text)
    out = _HANJA_RE.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out)


def cap_hashtags(tags: list[str], n: int = MAX_HASHTAGS) -> list[str]:
    """앞에서부터(작성 순서 = 중요도) 중복 없이 n개."""
    seen, out = set(), []
    for t in tags or []:
        t = t.strip()
        if not t:
            continue
        t = t if t.startswith("#") else f"#{t}"
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
        if len(out) >= n:
            break
    return out


def share_line(concept: str, post_id: str = "", enabled: bool = True) -> str:
    if not enabled:
        return ""
    lines = SHARE_LINES.get(concept) or []
    if not lines:
        return ""
    return lines[zlib.crc32((post_id or "").encode()) % len(lines)]


def place_line(caption: str, concept: str, line: str) -> str:
    """퀴즈형은 정답 줄 바로 위(정답을 보기 전에 댓글부터), 나머지는 본문 끝에."""
    if not line:
        return caption
    body = (caption or "").rstrip()
    if concept in ANSWER_FIRST:
        lines = body.split("\n")
        for i, ln in enumerate(lines):
            if _ANSWER.search(ln):
                before = "\n".join(lines[:i]).rstrip()
                after = "\n".join(lines[i:]).lstrip()
                return f"{before}\n\n💬 {line}\n.\n.\n.\n{after}" if before else f"💬 {line}\n.\n.\n.\n{after}"
    return f"{body}\n\n{line}" if body else line


# ---------- 업로드 시간표 ----------
# 출근길 · 점심 · 퇴근 후. 같은 계정은 최소 3시간 간격.
DEFAULT_SLOTS = {
    "news": ["07:30", "12:10", "21:00"],
    "factual": ["12:30", "21:30"],
    "timeattack": ["12:20", "22:00"],
    "quiz": ["12:20", "21:40"],
    "mindset": ["06:30", "12:40", "22:30"],
}


def slots_for(concept: str, options: dict | None = None) -> list[str]:
    s = (options or {}).get("slots")
    if isinstance(s, str):
        s = [x.strip() for x in s.split(",") if x.strip()]
    return list(s or DEFAULT_SLOTS.get(concept, ["12:30", "21:00"]))


def schedule(n: int, concept: str, options: dict | None = None, now: datetime | None = None) -> list[datetime]:
    """게시물 n개를 '다음 빈 시간'부터 하루 슬롯에 하나씩 나눠 배치 (한 번에 몰아 올리지 않기)."""
    from instagen.core.storage import KST

    now = now or datetime.now(KST)
    times = sorted(datetime.strptime(t, "%H:%M").time() for t in slots_for(concept, options))
    out: list[datetime] = []
    day = now.date()
    while len(out) < n:
        for t in times:
            at = datetime.combine(day, t, tzinfo=now.tzinfo)
            if at >= now + timedelta(minutes=20) and len(out) < n:
                out.append(at)
        day += timedelta(days=1)
    return out


def schedule_text(posts: list["Post"], concept: str, options: dict | None = None, now: datetime | None = None) -> str:
    wd = "월화수목금토일"
    rows = ["업로드 시간표 (인스타그램 앱의 '예약' 기능으로 이 시간에 하나씩)",
            "한 번에 몰아 올리면 서로 노출을 나눠 먹습니다. 올린 뒤 30분 안에 고정 댓글을 하나 달아 주세요.", ""]
    for i, (p, at) in enumerate(zip(posts, schedule(len(posts), concept, options, now)), 1):
        title = hanja_to_hangul((p.headline or p.extra.get("title", "") or "").replace("\n", " ").replace("*", ""))
        rows.append(f"{i:02d}  {at:%m/%d}({wd[at.weekday()]}) {at:%H:%M}  {title[:40]}")
    return "\n".join(rows) + "\n"
