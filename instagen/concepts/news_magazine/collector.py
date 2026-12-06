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
    ("Google 뉴스 주요", "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko", None),
    ("연합뉴스 최신", "https://www.yna.co.kr/rss/news.xml", None),
    ("Google 뉴스 국내", _G.format("NATION"), "사회"),
    ("Google 뉴스 세계", _G.format("WORLD"), "국제"),
    ("Google 뉴스 경제", _G.format("BUSINESS"), "경제"),
    ("Google 뉴스 과학기술", _G.format("TECHNOLOGY"), "IT·과학"),
    ("Google 뉴스 과학", _G.format("SCIENCE"), "IT·과학"),
    ("Google 뉴스 건강", _G.format("HEALTH"), "생활·문화"),
    ("Google 뉴스 엔터", _G.format("ENTERTAINMENT"), "연예"),
    ("Google 뉴스 스포츠", _G.format("SPORTS"), "스포츠"),
    ("연합뉴스 정치", "https://www.yna.co.kr/rss/politics.xml", "정치"),
    ("연합뉴스 북한", "https://www.yna.co.kr/rss/northkorea.xml", "정치"),
    ("연합뉴스 경제", "https://www.yna.co.kr/rss/economy.xml", "경제"),
    ("연합뉴스 마켓", "https://www.yna.co.kr/rss/market.xml", "경제"),
    ("연합뉴스 산업", "https://www.yna.co.kr/rss/industry.xml", "IT·과학"),
    ("연합뉴스 사회", "https://www.yna.co.kr/rss/society.xml", "사회"),
    ("연합뉴스 지역", "https://www.yna.co.kr/rss/local.xml", "사회"),
    ("연합뉴스 국제", "https://www.yna.co.kr/rss/international.xml", "국제"),
    ("연합뉴스 문화", "https://www.yna.co.kr/rss/culture.xml", "생활·문화"),
    ("연합뉴스 건강", "https://www.yna.co.kr/rss/health.xml", "생활·문화"),
    ("연합뉴스 연예", "https://www.yna.co.kr/rss/entertainment.xml", "연예"),
    ("연합뉴스 스포츠", "https://www.yna.co.kr/rss/sports.xml", "스포츠"),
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
