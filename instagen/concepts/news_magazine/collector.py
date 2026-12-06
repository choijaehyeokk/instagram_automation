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
    ("정책브리핑", "https://www.korea.kr/rss/policy.xml"),
]

_TAG = re.compile(r"<[^>]+>")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s or ""))).strip()


def collect(hours: int = 30, per_feed: int = 40) -> tuple[list[dict], list[str]]:
    """최근 hours 시간 내 기사 목록과 실패한 피드 이름을 돌려준다."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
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
            published = None
            if e.get("published_parsed"):
                published = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
                if published < since:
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
