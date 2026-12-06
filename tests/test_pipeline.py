"""LLM과 네트워크를 가짜로 바꿔 전체 파이프라인(수집→작성→렌더, 후보→선택)을 검증한다. 실행: python -m pytest -q"""
from __future__ import annotations

import importlib

import pytest

from instagen.core.llm import extract_json
from instagen.core.models import ImageAsset


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('설명 {"a": [1, 2]} 끝') == {"a": [1, 2]}


@pytest.fixture()
def out(tmp_path, monkeypatch):
    import instagen.config as cfg

    monkeypatch.setattr(cfg.settings.__class__, "output_dir", tmp_path, raising=False)
    object.__setattr__(cfg.settings, "output_dir", tmp_path)
    return tmp_path


class FakeLLM:
    def __init__(self, *a, **k):
        pass

    def json(self, system, user, **kw):
        if "메인 이슈" in user:
            return {"issues": [{"rank": i, "title": f"이슈 {i}", "category": "경제", "why": "", "item_ids": [i]}
                               for i in range(1, 11)]}
        if "게시물 1개" in user:
            return {"headline": "테스트 자막\n두 번째 줄", "subline": "보조", "category": "경제", "caption": "리드 문장",
                    "hashtags": ["#오늘의뉴스"], "image_queries": ["Seoul"], "sources": []}
        return {"candidates": [{"headline": "문장 하나\n문장 둘", "keyword": "규율", "subline": "", "author": "",
                                "caption": "본문", "hashtags": ["#자기계발"], "image_query": "lion"}] * 2}


def test_news_full_pipeline(out, monkeypatch):
    news = importlib.import_module("instagen.concepts.news_magazine")
    monkeypatch.setattr("instagen.core.llm.LLM", FakeLLM)
    items = [{"id": i, "title": f"기사 {i}", "summary": "요약", "url": f"https://x/{i}", "publisher": "언론",
              "feed": "f", "published": ""} for i in range(1, 21)]
    monkeypatch.setattr(news.collector, "collect", lambda hours=30: (items, []))
    monkeypatch.setattr(news.wikimedia, "search", lambda q, limit=3: [])
    c = news.NewsMagazineConcept(date="2026-01-01")
    outs = c.run(count=10)
    assert len(outs) == 10
    assert (c.dir / "01_caption.txt").read_text(encoding="utf-8").startswith("리드 문장")
    assert "실사진 필요" in (c.dir / "report.md").read_text(encoding="utf-8")


def test_mindset_generate_and_select(out, monkeypatch):
    mind = importlib.import_module("instagen.concepts.mindset")
    monkeypatch.setattr("instagen.core.llm.LLM", FakeLLM)
    monkeypatch.setattr(mind, "POOL", out / "nopool")
    monkeypatch.setattr(mind, "HISTORY", out / "hist.json")
    for name in ("pexels", "unsplash"):
        monkeypatch.setattr(mind.stock, name, lambda q, limit=5: [])
    monkeypatch.setattr(mind.wikimedia, "search", lambda q, limit=5: [])
    c = mind.MindsetConcept(date="2026-01-01")
    posts = c.generate(per_type=2)
    assert len(posts) == 12
    assert (c.dir / "contact_sheet.png").exists()
    finals = c.select("1,3,5,7,9")
    assert [p.name for p in finals] == ["1.png", "2.png", "3.png", "4.png", "5.png"]


def test_credit_line():
    a = ImageAsset(source="wikimedia", author="Kim", license="CC BY-SA 4.0")
    assert a.credit_line() == "사진: Kim / CC BY-SA 4.0 / Wikimedia Commons"
