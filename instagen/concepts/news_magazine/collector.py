"""오늘의 한국 뉴스 헤드라인 수집 (RSS). 피드 목록은 FEEDS를 수정해 바꿀 수 있다."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

import feedparser
import requests

from instagen.core.images import UA

FEEDS: list[tuple[str, str]] = [
    ("Google 뉴스 주요", "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"),
    ("Google 뉴스 국내", "https://news.google.com/rss/headlines/section/topic/NATION?hl=ko&gl=KR&ceid=KR:ko"),
    ("Google 뉴스 경제", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko"),
    ("Google 뉴스 과학기술", "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=ko&gl=KR&ceid=KR:ko"),
    ("Google 뉴스 엔터", "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=ko&gl=KR&ceid=KR:ko"),
    ("Google 뉴스 스포츠", "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=ko&gl=KR&ceid=KR:ko"),
    ("연합뉴스 최신", "https://www.yna.co.kr/rss/news.xml"),
    ("연합뉴스 정치", "https://www.yna.co.kr/rss/politics.xml"),
    ("연합뉴스 경제", "https://www.yna.co.kr/rss/economy.xml"),
    ("연합뉴스 사회", "https://www.yna.co.kr/rss/society.xml"),
    ("연합뉴스 국제", "https://www.yna.co.kr/rss/international.xml"),
    ("연합뉴스 문화", "https://www.yna.co.kr/rss/culture.xml"),
    ("연합뉴스 연예", "https://www.yna.co.kr/rss/entertainment.xml"),
    ("연합뉴스 스포츠", "https://www.yna.co.kr/rss/sports.xml"),
    ("정책브리핑", "https://www.korea.kr/rss/policy.xml"),
]

_TAG = re.compile(r"<[^>]+>")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s or ""))).strip()


KST = timezone(timedelta(hours=9))


def collect(date: str | None = None, per_feed: int = 60) -> tuple[list[dict], list[str]]:
    """실행한 날짜(KST, YYYY-MM-DD)에 발행된 기사만 모은다. 발행 시각이 없는 기사는 제외."""
    date = date or datetime.now(KST).strftime("%Y-%m-%d")
    items: list[dict] = []
    seen: set[str] = set()
    failed: list[str] = []
    for feed_name, url in FEEDS:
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
            if key in seen:
                continue
            stamp = e.get("published_parsed") or e.get("updated_parsed")
            if not stamp:
                continue
            published = datetime(*stamp[:6], tzinfo=timezone.utc).astimezone(KST)
            if published.strftime("%Y-%m-%d") != date:
                continue
            seen.add(key)
            items.append({
                "id": len(items) + 1,
                "title": title,
                "summary": _clean(e.get("summary", ""))[:300],
                "url": e.get("link", ""),
                "publisher": publisher or feed_name,
                "feed": feed_name,
                "published": published.isoformat() if published else "",
            })
    return items, failed
