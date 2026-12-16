"""LLM과 네트워크를 가짜로 바꿔 계정 → 자동/주제/수동 생성 → 카드뉴스 렌더 → 저장 흐름을 검증한다.  실행: python -m pytest -q"""
from __future__ import annotations

import importlib

import pytest
from PIL import Image
from pathlib import Path

from instagen.core.llm import extract_json
from instagen.core.models import ImageAsset

SLIDES = [{"title": f"포인트 {i}", "body": "내용 문장입니다. 두 번째 문장.", "image_query": "Seoul"} for i in range(1, 5)]


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('설명 {"a": [1, 2]} 끝') == {"a": [1, 2]}


@pytest.fixture()
def A(tmp_path, monkeypatch):
    acc = importlib.import_module("instagen.accounts")
    monkeypatch.setattr(acc, "WORKSPACE", tmp_path)
    return acc


class FakeLLM:
    calls: list = []

    def __init__(self, *a, **k):
        pass

    def json(self, system, user, **kw):
        FakeLLM.calls.append(system)
        text = user if isinstance(user, str) else " ".join(b.get("text", "") for b in user)
        if "이슈도 순으로" in text:
            return {"issues": [{"rank": i, "title": f"이슈 {i}", "category": "경제", "why": "", "item_ids": [i]}
                               for i in range(1, 4)]}
        if "Type:" in text:
            lines = ["알람을 끈 건 너다", "지쳤다 그래도 한다", "피곤하다는 말 오늘 몇 번 했냐",
                     "아무도 안 볼 때 하는 것", "시작해야 준비가 된다", "남들보다 느리다 멈춘 적은 없다"]
            return {"candidates": [{"headline": h, "keyword": "규율", "caption": "본문",
                                    "hashtags": ["#자기계발"], "image_query": "lion"} for h in lines]}
        return {"type": "stoic", "headline": "테스트 자막\n두 번째 줄", "subline": "보조", "category": "경제",
                "caption": "리드 문장", "hashtags": ["#오늘의뉴스"], "image_queries": ["Seoul"], "image_query": "lion",
                "sources": [], "detected": "읽은 내용", "slides": SLIDES}


@pytest.fixture()
def fake(monkeypatch):
    monkeypatch.setattr("instagen.core.llm.LLM", FakeLLM)
    for mod in ("instagen.concepts.news_magazine", "instagen.concepts.mindset"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m.wikimedia, "search", lambda q, limit=3: [])
        if hasattr(m, "stock"):
            monkeypatch.setattr(m.stock, "pexels", lambda q, limit=5: [])
            monkeypatch.setattr(m.stock, "unsplash", lambda q, limit=5: [])
    news = importlib.import_module("instagen.concepts.news_magazine")
    items = [{"id": i, "title": f"기사 {i}", "summary": "요약", "url": f"https://x/{i}", "publisher": "언론",
              "feed": "f", "published": ""} for i in range(1, 21)]
    monkeypatch.setattr(news.collector, "collect", lambda date=None, categories=None: (items, []))
    monkeypatch.setattr(news.openverse, "search", lambda q, limit=3: [])
    monkeypatch.setattr(news.stock, "pexels", lambda q, limit=3: [])
    monkeypatch.setattr(news.stock, "unsplash", lambda q, limit=3: [])


def test_news_auto_card_news(A, fake):
    from instagen.concepts import concept_for

    acc = A.first_of("news")
    acc.options["count"] = 3
    acc.style["copy_tone"] = "[제목] 짧게 [본문] 이모지 활용"
    c = concept_for(acc)
    c.run()
    posts = c.load()
    assert len(posts) == 3 and posts[0].slide_count == 4
    assert all(p.exists() for p in c.card_paths(posts[0]))
    assert Image.open(c.card_path(posts[0], 3)).size == (1080, 1350)
    assert "이모지 활용" in FakeLLM.calls[-1] and "총 4장" in FakeLLM.calls[-1]
    dest = c.export(["02", "01"], reels=True)
    assert sorted(x.name for x in (dest / "01").iterdir()) == ["1.png", "2.png", "3.png", "4.png", "caption.txt", "reel.mp4"]


def test_news_resume_after_crash(A, fake, monkeypatch):
    from instagen.concepts import concept_for

    acc = A.first_of("news")
    acc.options["count"] = 3
    c = concept_for(acc)
    real = FakeLLM.json
    n = {"post": 0}

    def flaky(self, system, user, **kw):
        text = user if isinstance(user, str) else " ".join(b.get("text", "") for b in user)
        if "이슈도 순으로" not in text:
            n["post"] += 1
            if n["post"] == 3:
                raise KeyboardInterrupt  # 화면 새로고침처럼 중간에 끊김
        return real(self, system, user, **kw)

    monkeypatch.setattr(FakeLLM, "json", flaky)
    with pytest.raises(KeyboardInterrupt):
        c.run()
    assert len(c.load()) == 2  # 끊기기 전 결과는 저장돼 있음
    issues, done = c.pending()
    assert len(issues) == 3 and done == 2
    monkeypatch.setattr(FakeLLM, "json", real)
    FakeLLM.calls.clear()
    c.write(issues)
    assert len(c.load()) == 3 and len(FakeLLM.calls) == 1  # 남은 1개만 새로 작성


def test_news_cover_always_gets_photo(A, fake, monkeypatch, tmp_path):
    """키워드와 정확히 맞는 사진이 없어도 넓힌 검색어로 비슷한 사진을 넣는다 (단색 표지 X)."""
    from instagen.concepts import concept_for
    from instagen.core.models import ImageAsset

    m = importlib.import_module("instagen.concepts.news_magazine")
    asked = []

    def search(q, limit=6):
        asked.append(q)
        if q == "stock market":  # 분야 기본 검색어에서만 결과가 나옴
            return [ImageAsset(url="https://img/x.jpg", page_url="https://img/x", title="trading floor", source="openverse")]
        return []

    monkeypatch.setattr(m.openverse, "search", search)
    pic = tmp_path / "x.jpg"
    Image.new("RGB", (1200, 1500), (10, 80, 160)).save(pic)
    monkeypatch.setattr(m, "download", lambda a, d, n: ImageAsset(path=str(pic), source=a.source, url=a.url))
    acc = A.first_of("news")
    c = concept_for(acc)
    from instagen.core.models import Post
    post = Post(id="01", concept="news", caption="c", headline="금리 동결", category="경제",
                image_query="Bank of Korea rate freeze")
    c._attach_cover(post)
    assert post.image.path == str(pic) and not post.extra.get("auto_solid")
    assert "stock market" in asked and "비슷한 사진" in post.extra["image_note"]


def test_topic_and_manual(A, fake, tmp_path):
    from instagen.concepts import concept_for

    acc = A.first_of("mindset")
    acc.options["slides"] = 3
    acc.options["language"] = "English"
    up = tmp_path / "shot.png"
    Image.new("RGB", (600, 800), (90, 90, 90)).save(up)
    c = concept_for(acc, batch_dir=acc.new_batch_dir("manual"))
    c.manual([up], use_upload_as_background=True)
    c.topic("새벽 루틴")
    c.render()
    posts = c.load()
    assert [p.id for p in posts] == ["01", "02"]
    assert posts[0].image.path == str(up) and posts[0].extra["detected"] == "읽은 내용"
    assert posts[1].slide_count == 3  # 계정 설정 3장으로 잘림
    assert "English" in FakeLLM.calls[-1]


def test_mindset_auto_single(A, fake):
    from instagen.concepts import concept_for

    acc = A.first_of("mindset")
    acc.options.update(per_type=2, types=["discipline", "stoic"])
    c = concept_for(acc)
    c.run()
    assert len(c.load()) == 4
    assert c.export(["01", "03"]).exists()


def test_credit_line():
    a = ImageAsset(source="wikimedia", author="Kim", license="CC BY-SA 4.0")
    assert a.credit_line() == "사진: Kim / CC BY-SA 4.0 / Wikimedia Commons"


def test_collector_keeps_only_run_date(monkeypatch):
    from instagen.concepts.news_magazine import collector

    rss = """<?xml version="1.0"?><rss><channel>
    <item><title>오늘 기사 - 언론A</title><link>https://a/1</link><pubDate>Sun, 06 Dec 2026 01:00:00 GMT</pubDate></item>
    <item><title>어제 기사 - 언론B</title><link>https://a/2</link><pubDate>Sat, 05 Dec 2026 10:00:00 GMT</pubDate></item>
    <item><title>KST 자정 직후 - 언론C</title><link>https://a/3</link><pubDate>Sat, 05 Dec 2026 15:30:00 GMT</pubDate></item>
    <item><title>날짜 없음 - 언론D</title><link>https://a/4</link></item>
    </channel></rss>"""

    class R:
        content = rss.encode()

        def raise_for_status(self):
            pass

    monkeypatch.setattr(collector, "FEEDS", [("테스트", "https://feed", None)])
    monkeypatch.setattr(collector.requests, "get", lambda *a, **k: R())
    items, failed = collector.collect(date="2026-12-06")
    assert [i["title"] for i in items] == ["오늘 기사", "KST 자정 직후"] and not failed


def test_old_news_style_upgrades_to_sense(tmp_path, monkeypatch):
    from instagen import accounts as A

    monkeypatch.setattr(A, "WORKSPACE", tmp_path)
    acc = A.create("NowAry.", "news", "@nowary.news", aid="old")
    acc.style = {"layout": "news_caption", "accent": "#FFD400", "logo_path": "/x/logo.png"}
    acc.save()
    up = A.load("old")
    assert up.spec.layout == "sense" and up.style["logo_path"] == "/x/logo.png"
    assert "font_title" in A.load("old").style


def test_collector_categories(monkeypatch):
    from instagen.concepts.news_magazine import collector

    assert collector.normalize(["전체", "정치"]) == []
    assert collector.normalize(["시사", "경제"]) == ["정치", "사회", "국제", "경제"]
    called = []

    class R:
        content = b"<rss><channel></channel></rss>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(collector.requests, "get", lambda url, **k: called.append(url) or R())
    collector.collect(date="2026-12-06", categories=["스포츠"])
    names = {n for n, u, c in collector.FEEDS if u in called}
    assert names and all(c in (None, "스포츠") for n, u, c in collector.FEEDS if n in names)


def test_reel_timing(tmp_path):
    from PIL import Image

    from instagen.core.reels import FPS, make_reel

    cards = []
    for i in range(3):
        p = tmp_path / f"{i}.png"
        Image.new("RGB", (1080, 1350), (i * 60, 0, 0)).save(p)
        cards.append(p)
    out = make_reel(cards, tmp_path / "r.mp4")
    import imageio_ffmpeg

    n, _ = imageio_ffmpeg.count_frames_and_secs(str(out))
    assert n == int(3.0 * FPS) + 2 * int(4.0 * FPS)  # 표지 3초(움직임) + 카드 4초씩


def test_mindset_black_reel_set(A):
    import zipfile

    import imageio_ffmpeg

    from instagen.concepts import concept_for

    acc = A.first_of("mindset")
    c = concept_for(acc, sample=True)
    posts = c.reel_set(10)
    c.render()
    assert len(posts) == 10 and all(p.slide_count == 1 for p in posts)
    assert c.style_for(posts[0]).merged(**posts[0].extra["style_override"]).layout == "black"
    z = c.reels_zip([posts[0].id, posts[1].id], log=lambda m: None)
    assert len(zipfile.ZipFile(z).namelist()) == 4
    assert imageio_ffmpeg.count_frames_and_secs(str(c.reel_path(posts[0])))[1] == 6.0


def test_caption_never_ends_with_question():
    from instagen.concepts.base import Concept

    assert Concept.no_question_ending("핵심이다.\n\n여러분 생각은 어떠세요?") == "핵심이다."
    assert Concept.no_question_ending("핵심이다.\n\n공유해볼까요? 💬") == "핵심이다."
    assert Concept.no_question_ending("핵심이다.\n\n필요한 날 다시 보려면 저장.") == "핵심이다."


def test_news_photo_relevance_and_no_reuse(A, fake, monkeypatch):
    import importlib

    from instagen.concepts import concept_for
    from instagen.core.models import ImageAsset, Post

    news = importlib.import_module("instagen.concepts.news_magazine")
    pool = [ImageAsset(url=f"https://img/{i}.jpg", page_url=f"https://commons/{i}", source="wikimedia",
                       title=t) for i, t in enumerate(["Random cat", "Bank of Korea headquarters", "Bank of Korea night"])]
    monkeypatch.setattr(news.wikimedia, "search", lambda q, limit=6: list(pool))
    monkeypatch.setattr(news.wikimedia, "entity_image", lambda name: None)

    def fake_dl(asset, d, name):
        asset.path = str(d / f"{name}.jpg")
        return asset

    monkeypatch.setattr(news, "download", fake_dl)
    acc = A.first_of("news")
    c = concept_for(acc)

    def mk(pid):
        return Post(id=pid, concept="news", headline="h", caption="c", image_query="Bank of Korea headquarters",
                    extra={"image_entities": ["Bank of Korea"]})

    p1, p2, p3 = mk("01"), mk("02"), mk("03")
    for p in (p1, p2, p3):
        c._attach_cover(p)
    assert p1.image.title == "Bank of Korea headquarters"   # 키워드가 가장 많이 맞는 사진
    assert p2.image.title == "Bank of Korea night"          # 이미 쓴 사진은 다시 안 씀
    assert p3.image.title == "Random cat" and not p3.extra.get("auto_solid")  # 맞는 게 없어도 단색 대신 남은 사진


def test_news_category_balance():
    from instagen.concepts.news_magazine.collector import balance

    cands = [{"title": f"정치{i}", "category": "정치"} for i in range(6)] + \
            [{"title": f"사회{i}", "category": "사회"} for i in range(4)] + \
            [{"title": "경제", "category": "경제"}, {"title": "연예", "category": "연예"},
             {"title": "스포츠", "category": "스포츠"}, {"title": "IT", "category": "IT·과학"}]
    out = balance(cands, 10)
    cats = [i["category"] for i in out]
    assert len(out) == 10 and cats.count("정치") <= 4
    assert {"경제", "연예", "스포츠", "IT·과학"} <= set(cats)
    assert balance(cands, 3, ["스포츠"])[0]["category"] in ("정치", "스포츠")  # 단일 분야는 그대로


@pytest.mark.parametrize("concept,cards,secs", [("factual", 2, None), ("quiz", 12, 3 + 5 * (5 + 3.5) + 4),
                                                 ("timeattack", 3, None)])
def test_spec_accounts_sample(A, concept, cards, secs):
    import imageio_ffmpeg

    from instagen.concepts import concept_for

    acc = A.first_of(concept)
    assert acc.spec.logo_path.endswith(f"{concept}.png")
    c = concept_for(acc, sample=True)
    posts = c.auto()
    c.render()
    assert posts
    for p in posts:
        paths = c.card_paths(p)
        assert len(paths) == cards and all(x.exists() for x in paths)
        # 이미지는 피드 4:5 그대로, 릴스는 같은 캔버스를 9:16 세이프존 안에 붙인다
        assert all(Image.open(x).size == (1080, 1350) for x in paths)
        assert not p.caption.rstrip().endswith("?")
    p = posts[-1]
    if concept == "factual":
        from instagen.concepts.factual import duration

        secs = duration(p.extra["spec"])
    c.make_reel(p)
    assert c.reel_fresh(p)
    dur = imageio_ffmpeg.count_frames_and_secs(str(c.reel_path(p)))[1]
    reader = imageio_ffmpeg.read_frames(str(c.reel_path(p)))
    assert next(reader)["size"] == (1080, 1920)
    reader.close()
    if concept == "timeattack":
        from instagen.concepts.timeattack import level_of

        secs = 2.5 + level_of(p.extra["spec"])[1] + 5.0
    assert abs(dur - secs) < 0.2


def test_spec_samples_are_consistent():
    import json

    from instagen.concepts.spec_base import SAMPLES

    for q in json.load(open(SAMPLES / "quiz.json"))["posts"][0]["spec"]["questions"]:
        assert not q["choices"] or q["answer"] in q["choices"]
    for p in json.load(open(SAMPLES / "factual.json"))["posts"]:
        assert p["spec"]["source"]
    levels = [p["spec"]["level"] for p in json.load(open(SAMPLES / "timeattack.json"))["posts"]]
    assert levels == ["EASY", "NORMAL", "HARD", "EXTREME"]


def test_spec_edit_roundtrip(A):
    from instagen.concepts import concept_for

    c = concept_for(A.first_of("factual"), sample=True)
    p = c.auto()[0]
    text = c.spec_json(p).replace("591", "600")
    c.set_spec(p, text)
    assert p.extra["spec"]["items"][0]["value"] == 600


def test_mindset_auto_is_one_api_call_and_skips_repeats(A, fake):
    from instagen.concepts import concept_for

    acc = A.first_of("mindset")
    acc.options.update(per_type=2, types=["discipline", "stoic"], quote_share=0)   # 자체 문장만 (반복 거르기 확인)
    FakeLLM.calls.clear()
    c = concept_for(acc)
    c.auto()
    assert len(FakeLLM.calls) == 1 and len(c.load()) == 4
    c2 = concept_for(acc)   # 같은 문장이 또 나오면 이전 배치와 겹치는 것은 빠진다
    c2.auto()
    heads = {p.headline for p in c.load()}
    assert not heads & {p.headline for p in c2.load()}


def test_drop_similar_text(A):
    from instagen.concepts import concept_for

    c = concept_for(A.first_of("mindset"), sample=True)
    out = c.drop_similar_text(["알람을 끈 건 너다.", "완전히 새로운 문장 하나", "알람을 끈 건, 너다"], ["알람을 끈 건 너다"])
    assert out == ["완전히 새로운 문장 하나"]


def test_image_source_429_is_skipped(monkeypatch):
    import requests

    from instagen.core import images

    calls = []

    @images.guard("테스트")
    def search(q, limit=3):
        calls.append(q)
        resp = requests.Response()
        resp.status_code = 429
        raise requests.HTTPError(response=resp)

    with pytest.raises(RuntimeError):
        search("a")
    assert search("b") == [] and calls == ["a"]   # 두 번째부터는 요청하지 않음
    images._BLOCKED.clear()


def test_mindset_always_finds_a_photo(A, fake, monkeypatch, tmp_path):
    """첫 검색어가 안 되면 다른 검색어·소스로, 그래도 안 되면 사진 보관함에서라도 넣는다."""
    from instagen.concepts import concept_for
    from instagen.concepts import mindset as M
    from instagen.core.models import ImageAsset, Post

    photo = tmp_path / "p.jpg"
    Image.new("RGB", (900, 1200), "gray").save(photo)

    def fake_search(q, limit=5):
        if q != "empty desk":
            return []
        return [ImageAsset(url=f"https://x/{q}.jpg", source="openverse", license="CC BY", query=q)]

    def fake_download(asset, dest, name):
        dest.mkdir(parents=True, exist_ok=True)
        out = dest / f"{name}.jpg"
        out.write_bytes(photo.read_bytes())
        asset.path = str(out)
        return asset

    monkeypatch.setattr(M.openverse, "search", fake_search)
    monkeypatch.setattr(M, "download", fake_download)
    monkeypatch.setattr(M, "POOL", tmp_path / "none")
    c = concept_for(A.first_of("mindset"))
    p = Post(id="01", concept="mindset", headline="지쳤다", caption="", category="discipline", image_query="clock ticking dark | empty desk")
    c._attach_cover(p)
    assert p.image.path and p.image.query == "empty desk"
    monkeypatch.setattr(M.openverse, "search", lambda q, limit=5: [])   # 이제 아무 데서도 못 찾음
    p2 = Post(id="02", concept="mindset", headline="그래도 한다", caption="", category="discipline", image_query="x")
    c._attach_cover(p2)
    assert p2.image.path and "image_library" in p2.image.path


def test_timeattack_iq_test(A):
    import imageio_ffmpeg

    from instagen.concepts import concept_for

    c = concept_for(A.first_of("timeattack"), sample=True)
    p = c.iq_test(135, 3)[0]
    c.render_one(p)
    assert c.is_iq(p) and len(c.card_paths(p)) == 2 * 3 + 2
    assert all(x.exists() for x in c.card_paths(p))
    c.make_reel(p)
    dur = imageio_ffmpeg.count_frames_and_secs(str(c.reel_path(p)))[1]
    assert abs(dur - (3 + 3 * (30 + 5) + 5)) < 0.2


def test_quiz_rounds_and_question_count(A):
    from instagen.concepts import concept_for

    acc = A.first_of("quiz")
    acc.options.update(round_start=12)
    acc.save()
    c = concept_for(acc)
    asked = []

    def fake_posts(user, web):
        asked.append(user)
        return [{"title": f"t{k}", "caption": "본문", "spec": {"questions": [
            {"field": "역사", "level": "기초", "q": ["임진왜란 때 거북선을 만든 장수", "광합성이 일어나는 세포 소기관", "수요가 늘면 가격은 어떻게 되나",
                    "삼권분립을 주장한 프랑스 사상가", "피타고라스 정리의 직각삼각형 빗변", "DNA 이중나선 구조를 밝힌 해"][k * 3 + i], "choices": [], "answer": "a",
             "explain": "e"} for i in range(3)]}} for k in range(2)]

    c._llm_posts = fake_posts
    posts = c.auto(count=2, questions=3)
    assert "정확히 3문항" in asked[0]
    assert [p.extra["spec"]["round"] for p in posts] == [12, 13]
    assert all(len(p.extra["spec"]["questions"]) == 3 for p in posts)
    assert A.load(acc.id).options["round_start"] == 14
    assert len(c.card_paths(posts[0])) == 2 * 3 + 2


def test_factual_curiosity_cover():
    """궁금증 설정: 표지 헤드라인의 결과 숫자만 네모로, 질문형 헤드라인은 그대로."""
    from instagen.concepts.factual import mask_words, render

    spec = {"type": "versus", "hook": "같은 월급쟁이,\n*306만 원* 차이", "items": [{"label": "a", "value": 1}, {"label": "b", "value": 2}]}
    assert mask_words(spec) == {"306만 원"}
    assert mask_words({"hook": "*50대* 가구,\n자산 *7억* 육박"}) == {"7억"}
    assert mask_words({"hook": "한 회사 *20년*,\n월급은 *얼마*?"}) == set()
    assert mask_words({"hook": "*A*와 *B*", "hook_mask": ["A"]}) == {"A"}
    a = render(spec, "@x", hook_only=True)
    b = render(spec, "@x", hook_only=True, curiosity=True)
    assert a.size == b.size == (1080, 1350) and a.tobytes() != b.tobytes()


def test_llm_salvage_and_retry_cache(tmp_path):
    from instagen.core import llm

    cut = '{"candidates": [{"headline": "a"}, {"headline": "b"}, {"headline": "c", "cap'
    assert llm.salvage_json(cut) == {"candidates": [{"headline": "a"}, {"headline": "b"}]}
    llm.set_cache_dir(tmp_path)
    llm.job_start()
    key = llm._cache_key("m", "x")
    llm._cache_put(key, {"ok": 1})
    llm._JOB_KEYS.append(key)
    assert llm._cache_get(key) == {"ok": 1}      # 실패한 작업의 응답은 남아 있어 재시도 때 재사용
    llm.job_done()
    assert llm._cache_get(key) is None           # 성공하면 지워서 다음엔 새로 작성
    llm.set_cache_dir(None)


def test_spec_count_topup(A, monkeypatch):
    """10개를 요청했는데 API가 적게 주면 남은 개수만 다시 요청해서 정확히 10개를 만든다."""
    from instagen.concepts import concept_for
    from instagen.concepts.spec_base import SpecConcept

    acc = A.first_of("factual")
    c = concept_for(acc)
    asked, k = [], [0]

    def fake(self, user, web_search):
        n = int(user.split("데이터 릴스 ")[1].split("개")[0])
        asked.append(n)
        out = []
        for _ in range(min(n, 3)):  # 한 번에 최대 3개만 줌
            k[0] += 1
            words = ["커피", "자동차", "출산율", "아파트", "반도체", "여행", "라면", "야구", "전기요금", "고양이", "우주", "치킨", "독서"]
            out.append({"title": f"{words[k[0] % len(words)]} 통계 {chr(65 + k[0])}", "caption": "c", "spec": {"type": "bars", "items": []}})
        return out

    monkeypatch.setattr(SpecConcept, "_llm_posts", fake)
    c.chunk = 4
    posts = c.auto(count=10)
    assert len(posts) == 10 and max(asked) <= c.chunk and len(asked) <= 5


def test_mindset_total(A, fake):
    from instagen.concepts import concept_for

    acc = A.first_of("mindset")
    c = concept_for(acc)
    posts = c.auto(total=2)
    assert len(posts) == 2


def test_factual_story_scenes():
    """3막 구성: 상식 깨기·지도·타임라인·카운트다운 샘플이 15초 이상, 장면이 모두 그려진다."""
    import json
    from pathlib import Path

    from instagen.concepts import factual as F

    posts = json.load(open(Path(F.__file__).parents[2] / "samples" / "factual.json"))["posts"]
    stories = {p["spec"].get("story") for p in posts}
    assert {"myth", "map", "timeline", "countdown"} <= stories
    for p in posts[:4]:
        spec = p["spec"]
        sc = F.build_scenes(spec, "@x", "")
        assert sum(s for s, _ in sc) >= F.STORY_MIN_SEC
        assert abs(F.duration(spec) - sum(s for s, _ in sc)) < 1e-6
        for _, fn in sc:
            assert fn(0.5).size == (1080, 1920)


def test_factual_tree_chart():
    from instagen.concepts import factual as F

    spec = {"type": "tree", "hook": "구조", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B", "parent": "a", "edge": "20%"},
                                                     {"id": "c", "label": "C", "parent": "b", "edge": "5%"}]}
    assert F.steps_of(spec) == 3
    for k in range(4):
        assert F.render(spec, "@x", shown=k, p=0.5).size == (1080, 1350)


def test_factual_icons(tmp_path, monkeypatch):
    from instagen.concepts import factual as F
    from instagen.core import images
    from instagen.core.images import icons

    def fake_dl(asset, d, name):
        p = d / f"{name}.png"
        Image.new("RGB", (320, 213), (200, 30, 30)).save(p)
        asset.path = str(p)
        return asset

    monkeypatch.setattr(icons, "download", fake_dl)
    path = icons.fetch("flag:kr", tmp_path)
    assert path and Path(path).exists()
    assert icons.fetch("flag:kr", tmp_path) == path          # 캐시
    assert icons.fetch("없음", tmp_path) is None
    spec = {"type": "table", "hook": "*테스트*", "items": [{"label": "한국", "value": 3, "icon": "flag:kr", "icon_path": path},
                                                       {"label": "미국", "value": 2, "icon": "flag:us"}]}
    for kw in ({}, {"hook_only": True}):
        assert F.render(spec, "@x", **kw).size == (1080, 1350)
    spec["type"] = "bars"
    assert F.render(spec, "@x").size == (1080, 1350)


def test_mindset_reel_pick_lines():
    from instagen.concepts.mindset import pick_lines

    data = {"candidates": [
        {"line": "핑계는 많았다.\n결과는 없었다.", "impact": 5, "clear": 5, "cringe": 1},
        {"line": "한계를 부숴라.", "impact": 5, "clear": 5, "cringe": 1},          # 금지어
        {"line": "별이 되기 위해\n어둠을 견뎌라.", "impact": 4, "clear": 3, "cringe": 2},  # 금지어(별이)
        {"line": "멈춤이 곧 후퇴다.", "impact": 3, "clear": 2, "cringe": 2},       # 이해 어려움
        {"line": "기분은 사정이고,\n할 일은 의무다.", "impact": 5, "clear": 5, "cringe": 1},
        {"line": "지금 편한 거,\n나중에 다 갚는다.", "impact": 4, "clear": 5, "cringe": 1},
    ]}
    out = pick_lines(data, 2)
    assert out == ["핑계는 많았다.\n결과는 없었다.", "기분은 사정이고,\n할 일은 의무다."]   # 점수순으로 고르되 원래 순서 유지
    assert pick_lines({"lines": ["힘내자", "할 일은 의무다"]}, 5) == ["할 일은 의무다"]
    # 릴스는 '포기하지 않는 남자' 주제만: 돈 이야기·응원 문구는 뺀다
    assert pick_lines({"lines": ["월급만큼만\n일했다", "포기하지 마라", "고작 이 정도에,\n퍼질 거냐?"]}, 5) == ["고작 이 정도에,\n퍼질 거냐?"]


def test_mindset_quotes_from_library_only(A, fake):
    """명언형은 라이브러리 문장·출처로 덮어쓰고, 라이브러리에 없는 인용은 뺀다. 출처는 캡션 끝에 붙는다."""
    import random

    from instagen.concepts import concept_for
    from instagen.concepts.mindset.post_types import BY_KEY
    from instagen.concepts.mindset.quotes import LIBRARY, Quote

    acc = A.first_of("mindset")
    acc.options.update(quote_share=0.5, quote_kinds=["film"])
    c = concept_for(acc)
    picked = c.pick_quotes([BY_KEY["resilience"], BY_KEY["hard_truth"]], {"resilience": 2, "hard_truth": 2}, [], random.Random(1))
    qs = [q for v in picked.values() for q in v]
    assert len(qs) == 2 and all(q.kind == "film" for q in qs)
    rocky = next(q for q in LIBRARY if q.work == "록키 발보아")
    out = c.apply_quote({"quote_id": "Q1", "headline": "살짝 바꾼 문장", "caption": "본문"}, {"Q1": rocky})
    assert out["headline"] == rocky.ko and out["author"] == "록키 · 영화 〈록키 발보아〉"
    assert out["caption"].endswith("— 영화 〈록키 발보아〉(2006) 중 록키의 대사")
    assert c.apply_quote({"form": "quote", "headline": "지어낸 명언", "author": "누군가", "caption": ""}, {}) is None
    assert c.apply_quote({"form": "split", "headline": "지쳤다\n그래도 한다", "caption": ""}, {})["headline"] == "지쳤다\n그래도 한다"
    assert all(isinstance(q, Quote) and q.types and len(q.ko.split("\n")) <= 2 for q in LIBRARY)
def test_mindset_masculine_filter_and_library():
    """에겐 말투(위로·감성·에세이)는 거르고, 상남자 단어(칼·링·전장)는 통과. 라이브러리는 출처·맥락·사진 단서를 가진다."""
    from instagen.concepts.mindset import QUOTE_SHARE, is_clean
    from instagen.concepts.mindset.quotes import LIBRARY

    for soft in ("괜찮아, 천천히 가도 돼", "오늘은 점심 메뉴 하나 보내 본다", "수고했어 오늘도", "할 말이 없어진 것 같다"):
        assert not is_clean(soft), soft
    for hard in ("칼을 뽑았으면\n무라도 썰어라", "맞을 각오 없으면\n링에 오르지 마라", "지옥 같은 하루도\n끝은 난다"):
        assert is_clean(hard), hard
    assert QUOTE_SHARE == 1.0
    assert len(LIBRARY) >= 80 and len({q.key for q in LIBRARY}) == len(LIBRARY)
    for q in LIBRARY:
        assert q.scene or q.wiki or q.photo, q.key                    # 출처에 맞는 사진 단서
        if q.kind in ("film", "drama", "comic", "book"):
            assert q.work and q.scene and not q.wiki, q.key           # 작품 스틸컷은 받지 않고 장면 사진으로
    assert {"film", "comic", "drama", "modern", "classic"} <= {q.kind for q in LIBRARY}


def test_mindset_old_account_gets_quotes_only(A, fake):
    """예전 화면에서 명언 비율 30%가 저장된 계정도 불러오면 100%로 올라가고,
    AI가 명언 자리에 자기 문장을 써도 빼고 지정 명언으로 채운다 (실제 앱과 같은 경로: accounts.load → concept.auto)."""
    import json

    from instagen.concepts import concept_for
    from instagen.concepts.mindset.quotes import BY_TEXT

    acc = A.first_of("mindset")
    path = acc.dir / "account.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["options"].update(quote_share=0.3, slides=6)
    data["options"].pop("tone", None)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    acc = A.load(acc.id)
    assert acc.options["quote_share"] == 1.0
    posts = concept_for(acc).auto(total=5)
    assert len(posts) == 5 and all(p.extra.get("quote_ref") in BY_TEXT for p in posts)
    assert all(p.headline == BY_TEXT[p.extra["quote_ref"]].ko for p in posts)


def test_mindset_carousel_story_closes():
    """장수에 맞춘 이야기 흐름, 마지막 장은 질문·'넌 어떤가'로 끝나지 않는다."""
    from instagen.concepts.mindset import finish_slides, story_plan
    from instagen.core.models import Slide

    for n in range(2, 11):
        plan = story_plan(n)
        assert len(plan) == n and plan[-1].startswith("마무리")
    def s():
        return [Slide(title="84일 동안 한 마리도 못 잡았다"), Slide(title="넌 어떤가?")]
    assert finish_slides(s(), "오늘 다시 바다로 나간다.")[-1].title == "오늘 다시 바다로 나간다."
    assert len(finish_slides(s(), "너라면?")) == 1           # 대체 문장도 질문이면 그 장을 뺀다
    ok = [Slide(title="그래도 그는 다시 나갔다"), Slide(title="끝까지 간다.")]
    assert finish_slides(list(ok), "")[-1].title == "끝까지 간다."


def test_mindset_quote_image_matches_source(A, fake, tmp_path, monkeypatch):
    """명언형: ① sources/<작품명> 폴더 이미지 ② 인물은 위키 자유 라이선스 사진 ③ 작품은 장면 검색어."""
    import instagen.concepts.mindset as M
    from instagen.concepts import concept_for
    from instagen.core.models import ImageAsset, Post
    from PIL import Image

    c = concept_for(A.first_of("mindset"))
    monkeypatch.setattr(M, "SOURCES_DIR", tmp_path / "sources")
    from instagen.concepts.mindset.quotes import LIBRARY
    rocky = next(q for q in LIBRARY if q.work == "록키 발보아")
    ali = next(q for q in LIBRARY if q.by == "무하마드 알리")

    def post_for(q):
        return Post(id="01", concept="mindset", headline=q.ko, caption="", category=q.types[0],
                    extra={"quote_ref": q.key, "form": "quote", "author": q.credit()})

    # ③ 작품 대사: 스틸컷 대신 작품에 맞는 장면 검색어로
    seen = []
    monkeypatch.setattr(c, "_hunt", lambda post, query, name, salt=0: seen.append(query) or None)
    p = post_for(rocky)
    c._attach_cover(p)
    assert seen and seen[0] == rocky.scene and "boxing" in seen[0]

    # ① 직접 넣은 공식 이미지가 있으면 그게 먼저
    d = tmp_path / "sources" / rocky.folder
    d.mkdir(parents=True)
    Image.new("RGB", (40, 40)).save(d / "still.jpg")
    p = post_for(rocky)
    c._attach_cover(p)
    assert p.image.path.endswith("still.jpg") and p.extra["source_photo"]

    # ② 실존 인물: 위키백과 대표 사진(자유 라이선스) → 다운로드
    got = ImageAsset(url="https://upload.wikimedia.org/x.jpg", source="wikimedia", license="Public domain", author="LOC")
    monkeypatch.setattr(M.wikimedia, "entity_image", lambda name: got if name == "무하마드 알리" else None)
    monkeypatch.setattr(M, "download", lambda a, d, n: ImageAsset(**{**a.__dict__, "path": str(tmp_path / "ali.jpg")}))
    p = post_for(ali)
    c._attach_cover(p)
    assert p.image.license == "Public domain" and p.extra["source_photo"]
    assert "Public domain" in p.full_caption()


def test_timeattack_visual_kinds_checked_and_drawn():
    import json

    from instagen.concepts.spec_base import SAMPLES
    from instagen.concepts.timeattack import TimeAttackConcept, level_of, prep, problem, puzzles

    posts = json.load(open(SAMPLES / "timeattack_visual.json"))["posts"]
    kinds = {p["spec"]["kind"] for p in posts}
    assert kinds == set(puzzles.NEW_KINDS)
    want = {"cubes": "17개", "matrix": "C", "spot": "5행 4열", "count": "18개", "flash": "52", "calc": "507",
            "rule": "31", "matchstick": "9-7=2"}
    for p in posts:
        sp = prep(p["spec"])
        assert sp["answer"] == want[sp["kind"]]
        for reveal in (False, True):
            assert problem(sp, "@t", "", reveal=reveal).size == (1080, 1350)
    flash = next(p["spec"] for p in posts if p["spec"]["kind"] == "flash")
    assert level_of(flash)[1] == 12          # 7개 × 1.2초 + 생각할 3초
    cubes = next(p["spec"] for p in posts if p["spec"]["kind"] == "cubes")
    tick = TimeAttackConcept._problem_scenes(None, cubes, "@t", "")[0][1]
    assert tick(0.0).size == (1080, 1920) and tick(0.0).tobytes() != tick(0.5).tobytes()   # 회전


def test_timeattack_rejects_bad_puzzles(A):
    from instagen.concepts import concept_for
    from instagen.concepts.timeattack import puzzles

    assert [m[0] for m in puzzles.matchstick_moves("5+7=2")] == ["9-7=2"]
    assert puzzles.count_figure({"figure": "squares", "n": 3, "m": 3}) == 14
    bad = [{"title": "답 여러 개", "spec": {"kind": "matchstick", "equation": "6+4=4"}},
           {"title": "규칙 틀림", "spec": {"kind": "rule", "lines": ["1 ◆ 1 = 3", "2 ◆ 2 = 9", "3 ◆ 3 = ?"], "formula": "a+b"}},
           {"title": "보기 중복", "spec": {"kind": "matrix", "cells": [{"shape": "circle"}] * 9,
                                         "options": [{"shape": "circle"}, {"shape": "circle"}, {"shape": "square"}]}},
           {"title": "멀쩡한 문제", "spec": {"kind": "calc", "expr": "12 × 5"}}]
    c = concept_for(A.first_of("timeattack"), sample=True)
    assert [d["title"] for d in c.filter_items(bad, [])] == ["멀쩡한 문제"]

def test_factual_matchup_score_and_render():
    from instagen.concepts import factual as F

    spec = {"type": "matchup", "hook": "A vs B", "source": "테스트",
            "sides": [{"label": "A"}, {"label": "B"}],
            "rows": [{"label": "골", "values": [10, 20]}, {"label": "도움", "values": [7, 3]},
                     {"label": "실점", "values": [1.5, 2.5], "lower_better": True}, {"label": "출전", "values": [5, 5]}]}
    assert F.matchup_score(spec) == (2, 1)
    assert F.steps_of(spec) == 4
    assert F.render(spec, "h").size[0] == 1080
    assert F.render(spec, "h", shown=2, p=0.5).size[0] == 1080


def test_factual_scope_rule(A):
    from instagen.concepts import concept_for

    acc = A.first_of("factual")
    acc.options["scope"] = "narrow"
    c = concept_for(acc, sample=True)
    assert "좁은 범위" in c.prompt_vars(1, "")["scope_rule"]
    acc.options["scope"] = "mix"
    assert "scope_rule" in concept_for(acc, sample=True).prompt_vars(1, "")


def test_factual_photo_cover(tmp_path):
    from PIL import Image

    from instagen.concepts import factual as F

    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    Image.new("RGB", (800, 1000), "red").save(a)
    Image.new("RGB", (800, 1000), "blue").save(b)
    spec = {"type": "matchup", "hook": "A vs B", "source": "테스트",
            "sides": [{"label": "A", "photo_path": str(a)}, {"label": "B", "photo_path": str(b)}],
            "rows": [{"label": "골", "values": [1, 2]}], "photo_credits": ["사진: x / CC BY 4.0 / Wikimedia Commons"]}
    assert F.photo_pair(spec)
    img = F.render(spec, "h", hook_only=True)
    assert img.getpixel((200, 300))[0] > 200 and img.getpixel((880, 300))[2] > 200   # 왼쪽 빨강, 오른쪽 파랑
    one = {"type": "table", "hook": "x", "source": "s", "items": [], "cover_photo_path": str(a)}
    assert F.has_cover_photo(one) and F.render(one, "h", hook_only=True).getpixel((540, 300))[0] > 200
# ---------- 조회수 공통 규칙 (growth) ----------
def test_growth_hashtags_capped_and_share_line():
    from instagen.core.growth import cap_hashtags, place_line, share_line
    from instagen.core.models import Post

    assert cap_hashtags(["a", "#b", "#B", "c", "d", "e", "f", "g"]) == ["#a", "#b", "#c", "#d", "#e"]
    p = Post(id="01", concept="news", headline="h", caption="본문입니다.", hashtags=[f"#t{i}" for i in range(12)])
    cap = p.full_caption(share=share_line("news", "01"))
    assert cap.count("#") == 5
    assert share_line("news", "01") in cap and cap.index(share_line("news", "01")) < cap.index("#t0")
    assert share_line("news", "01", enabled=False) == ""
    # 퀴즈형: 정답 줄 위에 댓글 유도 + 여백
    q = place_line("[문제] ?\n\n정답: 41\n풀이", "timeattack", "정답을 댓글로")
    assert q.index("정답을 댓글로") < q.index("정답: 41")


def test_growth_hanja_and_schedule():
    from datetime import datetime

    from instagen.core.growth import hanja_to_hangul, schedule
    from instagen.core.storage import KST

    assert hanja_to_hangul("삼성전자, 美 냉각기업") == "삼성전자, 미국 냉각기업"
    assert hanja_to_hangul("與野 합의") == "여당야당 합의"
    assert hanja_to_hangul("한글만") == "한글만"
    now = datetime(2026, 12, 10, 20, 0, tzinfo=KST)
    at = schedule(5, "news", {}, now)
    assert at[0] == datetime(2026, 12, 10, 21, 0, tzinfo=KST)
    assert len({a.date() for a in at}) >= 2 and all(b > a for a, b in zip(at, at[1:]))
    assert min((b - a).total_seconds() for a, b in zip(at, at[1:])) >= 3 * 3600


def test_news_reel_cover_moves(tmp_path):
    import imageio_ffmpeg
    import numpy as np
    from PIL import Image

    from instagen.core.reels import make_reel

    cards = []
    for i, col in enumerate([(200, 30, 30), (30, 30, 200)]):
        im = Image.new("RGB", (1080, 1350), col)
        for x in range(0, 1080, 60):  # 무늬가 있어야 확대가 프레임 차이로 보인다
            im.paste((255, 255, 255), (x, 0, x + 6, 1350))
        p = tmp_path / f"{i}.png"
        im.save(p)
        cards.append(p)
    out = make_reel(cards, tmp_path / "r.mp4", durs=[1.0, 1.0])
    reader = imageio_ffmpeg.read_frames(str(out))
    meta = next(reader)
    frames = [np.frombuffer(f, dtype=np.uint8) for _, f in zip(range(20), reader)]
    assert meta["size"] == (1080, 1920)
    assert np.abs(frames[0].astype(int) - frames[15].astype(int)).mean() > 0.5  # 표지가 정지 화면이 아니다


def test_posted_history_lowers_similar(A, tmp_path):
    from instagen import accounts
    from instagen.core import posted

    acc = accounts.create("기록테스트", "factual")
    posted.add(acc, ["한국 여권 188곳, 미국보다 8곳 더", "대기업 월급은 중소기업의 2배"], "manual")
    hist = posted.history(acc, sync=False)
    assert len(hist) == 2
    items = ["대기업 월급, 중소기업의 몇 배일까", "세계에서 커피를 가장 많이 마시는 나라", "한국 여권 파워 188곳"]
    ranked = posted.rank_by_novelty(items, lambda x: x, hist)
    assert ranked[0] == "세계에서 커피를 가장 많이 마시는 나라"
    assert set(ranked[1:]) == {items[0], items[2]}
    assert posted.similarity("손흥민 vs 케인 득점", "스타벅스 vs 메가커피 매출") < posted.SIMILAR
    assert posted.similarity("매너가 사람을 만든다", "아무도 모르는 밤이, 모두가 아는 나를 만든다") < posted.SIMILAR
    assert posted.similarity("안세영 57연승 질주, 시즌 12승", "안세영, 왕중왕전 첫판 완승 시즌 12승 정조준") >= posted.SIMILAR
    assert "이미 올린" in posted.prompt_block(hist)


SENSE = {"headline": "1월엔 반토막,\n12월엔 *8억*", "subline": "연봉 롤러코스터", "caption": "리드", "sticker": "연봉 신기록",
         "cover_points": [{"label": "1억", "value": 1}, {"label": "5억", "value": 5}, {"label": "8억", "value": 8}],
         "slides": [
             {"kind": "summary", "title": "기록을\n*깼다*", "rows": [{"q": "무슨 일?", "a": "8억 계약"}] * 3, "image_query": "stadium"},
             {"kind": "chart", "title": "*롤러코스터*", "type": "bar", "image_query": "baseball",
              "items": [{"label": "2025", "value": 5, "display": "5억", "note": "+400%"},
                        {"label": "2026", "value": 2.5, "display": "2.5억", "note": "-50%"},
                        {"label": "2027", "value": 8, "display": "8억", "highlight": True}]},
             {"kind": "chart", "title": "*350개*", "type": "count", "count": 350, "note": "(환산)"},
             {"kind": "chart", "title": "전후", "type": "before_after",
              "items": [{"label": "전", "value": 104.4, "display": "104.4톤"}, {"label": "후", "value": 104.75, "display": "104.75톤"}]},
             {"kind": "story", "title": "다친 1년", "style": "timeline",
              "steps": [{"tag": "2025", "head": "부상", "body": "30경기", "tone": "bad"}, {"tag": "2026", "head": "45홈런", "body": "홈런왕"}]},
             {"kind": "story", "title": "흐름", "style": "flow", "steps": [{"head": "생산", "body": "수출 예정"}] * 3},
             {"kind": "compare", "title": "*1위*", "left": {"name": "A", "sub": "2022", "value": "7.5억"},
              "right": {"name": "B", "sub": "2027", "value": "8억", "highlight": True, "badge": "NEW"}, "note": "보충"},
             {"kind": "closer", "title": "다쳐서 깎인 연봉,\n*홈런 45개*로 갚았다", "body": "1년 만에 5억5000만 원 인상"},
         ]}


@pytest.mark.parametrize("total", [1, 3, 4, 9])
def test_news_sense_cards_follow_slide_setting(A, total, tmp_path):
    """센스 카드뉴스: 설정한 장수(표지 포함)대로 카드가 만들어지고, 넘치면 중간을 줄이되 마지막 한 줄은 남긴다."""
    from instagen.concepts import concept_for
    from instagen.concepts.news_magazine import prompts

    acc = A.first_of("news")
    assert acc.spec.layout == "sense"
    acc.options["slides"] = total
    c = concept_for(acc)
    assert (f"총 {total}장" in c.copy_tone_hint()) == (total > 1)
    post = c._post_from("01", SENSE, "스포츠", [{"publisher": "스포츠경향"}], {})
    assert post.slide_count == total
    if total >= 3:
        assert post.slides[0].kind == "summary" and post.slides[-1].kind == "closer"
    assert post.extra["sticker"] == "연봉 신기록" and len(post.extra["cover_points"]) == 3
    c.save([post])
    c.render()
    assert all(Image.open(p).size == (1080, 1350) for p in c.card_paths(post))
    assert "총 9장" in prompts.sense_cards(9) and "summary → closer" in prompts.sense_cards(3)


def test_sense_renders_every_card_kind(A, tmp_path):
    from instagen.concepts import concept_for

    acc = A.first_of("news")
    acc.options["slides"] = 9
    c = concept_for(acc)
    post = c._post_from("01", SENSE, "스포츠", [], {})
    assert [s.kind for s in post.slides] == ["summary", "chart", "chart", "chart", "story", "story", "compare", "closer"]
    c.save([post])
    c.render()
    assert len([p for p in c.card_paths(post) if p.exists()]) == 9
