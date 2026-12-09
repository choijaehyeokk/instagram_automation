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


# '전체'로 뽑을 때 딱딱한 분야가 몰리지 않게: 분야별 최대 개수와, 후보가 있으면 꼭 넣을 분야
HARD = {"정치": 2, "사회": 2, "국제": 2}
LIGHT = ["경제", "IT·과학", "생활·문화", "연예", "스포츠"]


def balance(issues: list[dict], count: int, categories: list[str] | None = None) -> list[dict]:
    """이슈도 순 후보 → 분야를 고르게 섞어 count개. 원래 이슈도 순서는 최대한 유지한다."""
    import math

    cats = normalize(categories)
    if len(cats) == 1:
        return issues[:count]
    if cats:  # 여러 분야를 골랐으면 고르게
        cap = {c: math.ceil(count / len(cats)) + 1 for c in cats}
        must = list(cats)
    else:
        cap = {c: HARD.get(c, 3) for c in CATEGORIES}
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
