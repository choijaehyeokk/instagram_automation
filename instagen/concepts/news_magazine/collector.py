"""오늘의 한국 뉴스 헤드라인 수집 (RSS). 피드 목록은 FEEDS를 수정해 바꿀 수 있다."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

import feedparser
import requests

from instagen.core.images import UA

# 뉴스 분야 (화면에서 여러 개 골라 그 분야에서만 이슈를 뽑는다. 비우면 전체)
CATEGORIES: list[str] = ["정치", "경제", "사회", "국제", "IT·과학", "생활·문화", "연예", "스포츠"]
# '시사'는 정치·사회·국제를 묶은 말로 받는다
ALIASES: dict[str, list[str]] = {"시사": ["정치", "사회", "국제"]}

_G = "https://news.google.com/rss/headlines/section/topic/{}?hl=ko&gl=KR&ceid=KR:ko"
# (피드 이름, URL, 분야) — 분야가 None이면 종합 피드 (어떤 분야를 골라도 함께 본다)
FEEDS: list[tuple[str, str, str | None]] = [
    # 여러 언론사를 모아 주는 피드 (기사마다 실제 언론사 이름이 붙어 옴)
    ("Google 뉴스 주요", "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko", None),
    ("Google 뉴스 국내", _G.format("NATION"), "사회"),
    ("Google 뉴스 세계", _G.format("WORLD"), "국제"),
    ("Google 뉴스 경제", _G.format("BUSINESS"), "경제"),
    ("Google 뉴스 과학기술", _G.format("TECHNOLOGY"), "IT·과학"),
    ("Google 뉴스 과학", _G.format("SCIENCE"), "IT·과학"),
    ("Google 뉴스 건강", _G.format("HEALTH"), "생활·문화"),
    ("Google 뉴스 엔터", _G.format("ENTERTAINMENT"), "연예"),
    ("Google 뉴스 스포츠", _G.format("SPORTS"), "스포츠"),
    # 언론사 직접 피드 (한 곳에 몰리지 않게 매체마다 1~3개만)
    ("연합뉴스", "https://www.yna.co.kr/rss/news.xml", None),
    ("연합뉴스 경제", "https://www.yna.co.kr/rss/economy.xml", "경제"),
    ("뉴시스", "https://newsis.com/RSS/sokbo.xml", None),
    ("한겨레", "https://www.hani.co.kr/rss/", None),
    ("경향신문", "https://www.khan.co.kr/rss/rssdata/total_news.xml", None),
    ("동아일보", "https://rss.donga.com/total.xml", None),
    ("동아일보 스포츠", "https://rss.donga.com/sports.xml", "스포츠"),
    ("조선일보", "https://www.chosun.com/arc/outboundfeeds/rss/?outputType=xml", None),
    ("한국경제", "https://www.hankyung.com/feed/all-news", "경제"),
    ("한국경제 IT", "https://www.hankyung.com/feed/it", "IT·과학"),
    ("한국경제 연예", "https://www.hankyung.com/feed/entertainment", "연예"),
    ("매일경제", "https://www.mk.co.kr/rss/30000001/", "경제"),
    ("SBS 뉴스", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=01", "정치"),
    ("SBS 사회", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=03", "사회"),
    ("SBS 생활문화", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=07", "생활·문화"),
    ("JTBC", "https://fs.jtbc.co.kr/RSS/newsflash.xml", None),
    ("전자신문", "https://rss.etnews.com/Section901.xml", "IT·과학"),
    ("ZDNet Korea", "https://feeds.feedburner.com/zdkorea", "IT·과학"),
    ("정책브리핑", "https://www.korea.kr/rss/policy.xml", "정치"),
]


def normalize(categories: list[str] | None) -> list[str]:
    """화면에서 고른 분야 → 내부 분야 목록. '전체'나 빈 목록이면 []."""
    out: list[str] = []
    for c in categories or []:
        if c == "전체":
            return []
        for x in ALIASES.get(c, [c]):
            if x in CATEGORIES and x not in out:
                out.append(x)
    return out


_TAG = re.compile(r"<[^>]+>")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s or ""))).strip()


KST = timezone(timedelta(hours=9))


def collect(date: str | None = None, per_feed: int = 60,
            categories: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """실행한 날짜(KST, YYYY-MM-DD)에 발행된 기사만 모은다. 발행 시각이 없는 기사는 제외.

    categories를 주면 그 분야 피드 + 종합 피드만 본다. 같은 사건을 다룬 매체 수(coverage)를 함께 센다.
    """
    date = date or datetime.now(KST).strftime("%Y-%m-%d")
    cats = normalize(categories)
    items: list[dict] = []
    by_key: dict[str, dict] = {}
    failed: list[str] = []
    for feed_name, url, feed_cat in FEEDS:
        if cats and feed_cat is not None and feed_cat not in cats:
            continue
        try:
            resp = requests.get(url, headers={"User-Agent": UA}, timeout=20)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except requests.RequestException:
            failed.append(feed_name)
            continue
        for e in parsed.entries[:per_feed]:
            title = _clean(e.get("title", ""))
            if not title:
                continue
            publisher = _clean((e.get("source") or {}).get("title", "")) if isinstance(e.get("source"), dict) else ""
            if " - " in title and not publisher:
                title, publisher = title.rsplit(" - ", 1)
            elif publisher and title.endswith(f" - {publisher}"):
                title = title[: -len(publisher) - 3]
            key = re.sub(r"\W", "", title)[:40]
            if key in by_key:
                by_key[key]["coverage"] += 1
                continue
            stamp = e.get("published_parsed") or e.get("updated_parsed")
            if not stamp:
                continue
            published = datetime(*stamp[:6], tzinfo=timezone.utc).astimezone(KST)
            if published.strftime("%Y-%m-%d") != date:
                continue
            item = {
                "id": len(items) + 1,
                "title": title,
                "summary": _clean(e.get("summary", ""))[:300],
                "url": e.get("link", ""),
                "publisher": publisher or feed_name,
                "feed": feed_name,
                "published": published.isoformat() if published else "",
                "category": feed_cat or "",
                "coverage": 1,
            }
            by_key[key] = item
            items.append(item)
    return items, failed


# ---------- 도파민(훅) 점수 ----------
# 20~40대가 피드에서 손가락을 멈추는 소재: 내 돈·내 일상·셀럽·기록·반전·신기한 것.
# 사실 여부와 무관하게 '소재'만 본다 — 사실성은 프롬프트(목록 밖 사실 금지, 의혹은 의혹으로)가 지킨다.
HOOK_WORDS: dict[str, int] = {
    # 내 지갑·내 삶 (가장 강함)
    "월급": 3, "연봉": 3, "성과급": 3, "보너스": 2, "집값": 3, "전세": 3, "월세": 3, "청약": 3, "아파트": 2,
    "로또": 3, "복권": 2, "환급": 3, "지원금": 3, "공짜": 2, "무료": 2, "할인": 2, "최저임금": 3, "세금": 2,
    "연말정산": 3, "가격": 2, "인상": 2, "인하": 2, "물가": 2, "비트코인": 3, "코인": 2, "주가": 2, "상한가": 3,
    "급등": 3, "폭등": 3, "폭락": 3, "급락": 3, "억원": 2, "조원": 2, "억 원": 2, "조 원": 2, "부자": 2,
    "퇴사": 3, "이직": 2, "취업": 2, "채용": 2, "주4일": 3, "주 4일": 3, "4.5일": 3, "휴가": 2, "연휴": 2,
    "출산": 2, "결혼": 2, "이혼": 2, "다이어트": 2, "수면": 2, "커피": 2, "편의점": 2, "배달": 2, "치킨": 2,
    # 기록·최초·반전·신기함
    "역대": 3, "최초": 3, "사상 최": 3, "신기록": 3, "기록": 2, "1위": 2, "세계 최": 3, "처음": 2, "반전": 3,
    "깜짝": 2, "충격": 2, "논란": 2, "발칵": 3, "난리": 2, "품절": 3, "오픈런": 3, "대란": 3, "줄서": 2,
    "화제": 2, "인기": 1, "밈": 3, "챌린지": 2, "바이럴": 3, "역주행": 3, "몰래": 2, "비밀": 2, "알고보니": 3,
    "무슨 일": 3, "이색": 3, "정체": 2, "포착": 2, "유성우": 3, "별똥별": 3, "오로라": 3, "생체": 2, "드론": 1,
    "먹통": 3, "오류": 2, "장애": 1, "폭설": 2, "한파": 2, "역대 최장": 3, "이게 다": 2, "돌파": 2,
    "외계": 3, "우주": 2, "AI": 2, "인공지능": 2, "로봇": 2, "챗GPT": 3, "ChatGPT": 3, "자율주행": 2,
    # 셀럽·콘텐츠·스포츠 스타
    "아이돌": 2, "BTS": 3, "방탄": 3, "블랙핑크": 3, "뉴진스": 3, "넷플릭스": 3, "드라마": 2, "영화": 1,
    "흥행": 2, "열애": 3, "결별": 3, "컴백": 2, "손흥민": 3, "이강인": 3, "김민재": 3, "오타니": 3,
    "이정후": 3, "김혜성": 2, "우승": 2, "이적": 2, "MVP": 2, "올림픽": 2, "월드컵": 2,
    # 소비·테크 신제품
    "아이폰": 3, "갤럭시": 2, "애플": 2, "테슬라": 2, "삼성": 1, "출시": 2, "신제품": 2, "게임": 2,
}
# 피드에서 바로 넘기는 소재: 행정·의례·딱딱한 절차
DRY_WORDS: dict[str, int] = {
    "간담회": 3, "협약": 3, "MOU": 3, "업무협약": 3, "개최": 2, "시상": 2, "축사": 3, "기념식": 3, "위촉": 3,
    "임명": 2, "인사": 1, "회의": 2, "협의회": 3, "워크숍": 3, "세미나": 3, "포럼": 2, "설명회": 2, "방문": 2,
    "점검": 2, "당부": 3, "촉구": 2, "브리핑": 2, "부고": 3, "인사말": 3, "결의": 2, "의결": 1, "국정감사": 1,
    "논평": 3, "성명": 2, "기자회견": 1, "공청회": 3, "보도자료": 3, "캠페인": 2,
}
# 도파민은 원하지만 넘으면 안 되는 선: 비극을 소비하는 소재는 점수를 깎는다 (중대한 사건이면 LLM이 따로 판단)
GRIM_WORDS: dict[str, int] = {"숨진": 3, "사망": 2, "살해": 3, "시신": 4, "참사": 2, "자살": 5, "투신": 5,
                              "성폭행": 4, "학대": 3, "추락사": 4}
_SINCE = re.compile(r"\d+\s*(년|주|개월|시즌)\s*만")   # 'N년 만에' 류: 오랜만의 일 = 뉴스 가치
_NUM = re.compile(r"\d[\d,.]*\s*(%|배|억|조|만|위|년 만|살|세|원|달러)")


def hook_score(item: dict) -> int:
    """기사 제목·요약으로 '오잉?' 지수를 대략 매긴다 (0~10). LLM에 힌트로 주고, 후보를 앞쪽에 세우는 데 쓴다."""
    title = item.get("title", "")
    text = f"{title} {item.get('summary', '')[:120]}"
    score = 0
    score += min(6, sum(w for k, w in HOOK_WORDS.items() if k in text))
    score += 1 if _NUM.search(title) else 0            # 숫자가 제목에 있으면 한 번 더 본다
    score += 2 if _SINCE.search(title) else 0
    score += 1 if ("?" in title or "왜" in title) else 0
    score += {"연예": 2, "스포츠": 1, "생활·문화": 1, "IT·과학": 1, "경제": 1}.get(item.get("category", ""), 0)
    score -= min(4, sum(w for k, w in DRY_WORDS.items() if k in title))
    score -= min(5, sum(w for k, w in GRIM_WORDS.items() if k in title))
    return max(0, min(10, score))


def hot_order(items: list[dict]) -> list[dict]:
    """보도량(coverage)과 훅 점수를 함께 본 순서. 많이 보도된 큰 이슈를 놓치지 않으면서 '오잉?' 기사를 앞으로."""
    for it in items:
        it["hook"] = hook_score(it)
    return sorted(items, key=lambda it: -(min(it.get("coverage", 1), 6) * 1.5 + it["hook"]))


# '전체'로 뽑을 때 딱딱한 분야가 몰리지 않게: 분야별 최대 개수와, 후보가 있으면 꼭 넣을 분야
HARD = {"정치": 2, "사회": 2, "국제": 2}
HARD_HOT = {"정치": 1, "사회": 2, "국제": 2}   # 도파민 모드: 정치는 1개까지
LIGHT = ["경제", "IT·과학", "생활·문화", "연예", "스포츠"]


def balance(issues: list[dict], count: int, categories: list[str] | None = None,
            hot: bool = False) -> list[dict]:
    """이슈도 순 후보 → 분야를 고르게 섞어 count개. 원래 이슈도 순서는 최대한 유지한다."""
    import math

    cats = normalize(categories)
    if len(cats) == 1:
        return issues[:count]
    if cats:  # 여러 분야를 골랐으면 고르게
        cap = {c: math.ceil(count / len(cats)) + 1 for c in cats}
        must = list(cats)
    else:
        cap = {c: (HARD_HOT if hot else HARD).get(c, 3) for c in CATEGORIES}
        must = list(LIGHT)
    chosen: list[dict] = []
    for c in must:  # 분야마다 가장 이슈도 높은 것 하나씩 먼저
        top = next((i for i in issues if i.get("category") == c and i not in chosen), None)
        if top and len(chosen) < count:
            chosen.append(top)
    for i in issues:  # 나머지는 이슈도 순, 분야별 최대 개수 안에서
        if len(chosen) >= count:
            break
        c = i.get("category", "")
        if i in chosen or sum(1 for x in chosen if x.get("category") == c) >= cap.get(c, 3):
            continue
        chosen.append(i)
    for i in issues:  # 그래도 모자라면 제한 없이 채움
        if len(chosen) >= count:
            break
        if i not in chosen:
            chosen.append(i)
    chosen.sort(key=issues.index)
    for n, i in enumerate(chosen, 1):
        i["rank"] = n
    return chosen


def _by_publisher(items: list[dict]) -> list[dict]:
    """순서를 최대한 지키면서 언론사를 번갈아 섞는다 (한 매체 기사가 줄줄이 붙지 않게)."""
    by: dict[str, list[dict]] = {}
    for it in items:
        by.setdefault(it.get("publisher") or "", []).append(it)
    out: list[dict] = []
    while any(by.values()):
        for k in list(by):
            if by[k]:
                out.append(by[k].pop(0))
    return out


def spread(items: list[dict], limit: int, per_publisher: int = 0) -> list[dict]:
    """보도 많은 순을 유지하면서 분야별·언론사별로 번갈아 뽑아 limit개.
    per_publisher: 한 언론사 기사 최대 개수 (0이면 limit의 20%)."""
    cap = per_publisher or max(10, limit // 5)
    used: dict[str, int] = {}
    by: dict[str, list[dict]] = {}
    for it in items:
        by.setdefault(it.get("category") or "종합", []).append(it)
    by = {k: _by_publisher(v) for k, v in by.items()}
    out: list[dict] = []
    while len(out) < limit and any(by.values()):
        for k in list(by):
            while by[k]:
                it = by[k].pop(0)
                pub = it.get("publisher") or ""
                if used.get(pub, 0) >= cap:
                    continue
                used[pub] = used.get(pub, 0) + 1
                out.append(it)
                break
            if len(out) >= limit:
                break
    return out


def vary_sources(issues: list[dict]) -> None:
    """이슈마다 대표 기사(맨 앞)를 정할 때, 앞 이슈들에서 덜 쓴 언론사 기사를 앞으로 보낸다."""
    used: dict[str, int] = {}
    for iss in issues:
        items = iss.get("items") or []
        if not items:
            continue
        items.sort(key=lambda it: used.get(it.get("publisher", ""), 0))
        pub = items[0].get("publisher", "")
        used[pub] = used.get(pub, 0) + 1


def publisher_mix(issues: list[dict]) -> dict[str, int]:
    mix: dict[str, int] = {}
    for iss in issues:
        for it in (iss.get("items") or [])[:1]:
            mix[it.get("publisher", "")] = mix.get(it.get("publisher", ""), 0) + 1
    return mix
