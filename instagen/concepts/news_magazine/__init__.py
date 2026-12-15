"""컨셉: 오늘의 대한민국 10대 이슈 인스타그램 매거진 (실사진 + 요약 자막 + 두괄식 본문)."""
from __future__ import annotations

import re

from pathlib import Path

from instagen.concepts.base import Concept
from instagen.concepts.news_magazine import collector, prompts
from instagen.config import ROOT, settings
from instagen.core.images import download, interest, ogimage, openverse, stock, wikimedia
from instagen.core.images.local import pick_from_pool
from instagen.core.images.local import find_numbered
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json
from instagen.core.storage import today_kst

SAMPLES = ROOT / "instagen" / "samples"

# 사진을 끝내 못 찾았을 때 분야별 기본 검색어 (영어)
CATEGORY_QUERIES = {
    "경제": ["stock market", "money finance", "business district", "korean won currency"],
    "정치": ["national assembly korea", "parliament", "government building", "voting election"],
    "사회": ["city street people", "seoul street", "crowd commuters", "public office"],
    "국제": ["world map globe", "united nations", "international flags", "diplomacy meeting"],
    "IT": ["technology computer", "semiconductor chip", "smartphone", "data center"],
    "과학": ["science laboratory", "research scientist", "space telescope", "technology"],
    "문화": ["concert stage", "museum exhibition", "movie theater", "art gallery"],
    "연예": ["concert stage lights", "k-pop concert", "red carpet", "movie theater"],
    "스포츠": ["stadium", "football match", "baseball stadium", "sports athlete"],
    "생활": ["family home", "supermarket", "daily life street", "apartment"],
    "건강": ["hospital", "doctor medical", "healthy food", "medicine"],
    "날씨": ["weather sky clouds", "rain umbrella", "snow city", "sunny sky"],
    "교육": ["classroom", "students studying", "university campus", "school"],
    "부동산": ["apartment buildings", "real estate", "city skyline", "housing"],
}
FALLBACK_QUERIES = ["seoul city skyline", "newspaper", "korea city", "city night"]
POOL = ROOT / "assets" / "news"  # 여기에 넣어 둔 사진은 최후 예비용 (분야 폴더도 가능: assets/news/경제/)


def clear_auto_solid(post: Post) -> None:
    """사진을 못 찾아 자동으로 단색 표지로 바꿨던 설정을 되돌린다 (사진이 생겼을 때)."""
    post.extra.pop("image_note", None)
    if post.extra.pop("auto_solid", None):
        over = dict(post.extra.get("style_override") or {})
        over.pop("bg_mode", None)
        post.extra["style_override"] = over


SENSE_ORDER = ("summary", "chart", "story", "compare", "closer")


def sense_slides(data: dict, limit: int, log=print) -> list:
    """센스 카드 JSON → Slide 5장. title/body에는 글자만 따로 넣어 캡션·릴스 길이 계산·예전 화면에서도 쓰이게."""
    from instagen.core.models import Slide

    out = []
    for x in data.get("slides") or []:
        if not isinstance(x, dict):
            continue
        kind = x.get("kind") if x.get("kind") in SENSE_ORDER else "story"
        d = {k: v for k, v in x.items() if k not in ("kind", "title", "body", "image_query")}
        if kind == "summary":
            body = " / ".join(f"{r.get('q', '')} {r.get('a', '')}" for r in d.get("rows") or [] if isinstance(r, dict))
        elif kind == "chart":
            body = ", ".join(f"{i.get('label', '')} {i.get('display', i.get('value', ''))}"
                             for i in d.get("items") or [] if isinstance(i, dict)) or str(d.get("count", ""))
            body = (body + ". " + str(d.get("note", ""))).strip(". ")
        elif kind == "story":
            body = " → ".join(str(st.get("head", "")) for st in d.get("steps") or [] if isinstance(st, dict))
        elif kind == "compare":
            l, r = d.get("left") or {}, d.get("right") or {}
            body = f"{l.get('name', '')} {l.get('value', '')} vs {r.get('name', '')} {r.get('value', '')}. {d.get('note', '')}".strip()
        else:
            body = str(x.get("body", ""))
        out.append(Slide(title=str(x.get("title", "")), body=body, kind=kind, data=d,
                         image_query="" if kind == "closer" else str(x.get("image_query", ""))))
    if len(out) > limit and limit >= 2 and out[-1].kind == "closer":   # 넘치면 마지막 한 줄은 살리고 중간을 줄인다
        out = out[:limit - 1] + [out[-1]]
    if len(out) < limit:
        log(f"⚠️ 내용 카드가 {len(out)}장만 나왔습니다 (설정 {limit}장).")
    return out[:limit]


class NewsMagazineConcept(Concept):
    name = "news"
    description = "오늘의 대한민국 10대 이슈 매거진 (실사진 + 요약 자막 + 두괄식 본문)"

    # ---------- 자동 생성 ----------
    def auto(self, count: int | None = None, web_search: bool | None = None,
             categories: list[str] | None = None, **_) -> list[Post]:
        o = self.account.options
        cats = o.get("categories", []) if categories is None else categories
        issues = self.collect(count or o.get("count", 10), categories=cats)
        return self.write(issues, o.get("web_search", True) if web_search is None else web_search)

    def collect(self, count: int = 10, categories: list[str] | None = None, **_) -> list[dict]:
        """실행한 날짜(KST)에 발행된 기사만 모아 주요 이슈를 고른다. categories를 주면 그 분야에서만."""
        cats = collector.normalize(categories)
        if self.sample:
            issues = load_json(SAMPLES / "news_issues.json")["issues"]
            if cats:
                issues = [i for i in issues if i.get("category") in cats] or issues
        else:
            from instagen.core.llm import LLM

            items, failed = collector.collect(date=today_kst(), categories=cats)
            if failed:
                self.log(f"수집 실패한 피드: {', '.join(failed)}")
            if len(items) < count:
                raise RuntimeError(f"오늘({today_kst()}) 발행된 기사가 {len(items)}건뿐입니다. "
                                   "이른 시간이면 조금 뒤에 다시 실행하거나, 네트워크/피드를 확인하세요.")
            scope = "·".join(cats) if cats else "전체"
            n_pub = len({it.get("publisher") for it in items})
            self.log(f"{today_kst()} 발행 기사 {len(items)}건 · 언론사 {n_pub}곳 수집 ({scope}) → 이슈 {count}개 선정 중…")
            hot = self.account.options.get("pick", "hot") == "hot"
            if hot:   # 보도량 + '오잉?' 훅 점수 순 → 도파민 도는 기사가 앞쪽 후보에 들어가게
                items = collector.hot_order(items)
            else:
                items.sort(key=lambda it: -it.get("coverage", 1))
            lines = "\n".join(
                f"[{it['id']}] ({it['publisher']}{', ' + it['category'] if it.get('category') else ''}"
                f"{', 보도 ' + str(it['coverage']) + '곳' if it.get('coverage', 1) > 1 else ''}"
                f"{', 훅 ' + str(it['hook']) if hot else ''}) "
                f"{it['title']} | {it['summary'][:120]}" for it in collector.spread(items, 400))
            scope_rule = (f"선택 분야: {', '.join(cats)}. 이 분야에 해당하는 이슈만 고르고, category는 이 중 하나로 적는다. "
                          + ("분야별 개수는 맞추지 말고 흥미(도파민)와 이슈도를 함께 보고 고른다." if hot else
                             "분야별 개수는 맞추지 말고 이슈도(여러 매체 보도, 파급력) 순으로 고른다.")
                          if cats else "분야: 전체. 정치·사회에 치우치지 않게 경제, IT·과학, 생활·문화, 연예, 스포츠 이슈도 "
                          f"적절히 섞는다 (정치 최대 {1 if hot else 2}개, 사회·국제는 각각 최대 2개). "
                          f"같은 분야 안에서는 {'흥미·이슈도' if hot else '이슈도'} 순. "
                          f"category는 다음 중 하나: {', '.join(collector.CATEGORIES)}.")
            from instagen.core import posted

            hist = posted.history(self.account, log=self.log)
            recent = self._recent_issues()
            result = LLM(light=True).json(prompts.SELECT_SYSTEM if hot else prompts.SELECT_SYSTEM_ISSUE,
                                          prompts.SELECT_USER.format(
                date=today_kst(), count=len(items), items=lines, n=count + 8, scope=scope_rule,
                order="흥미·이슈도" if hot else "이슈도",
                recent=("\n".join(f"- {r}" for r in recent[:60]) or "- (없음)") + posted.prompt_block(hist, 40)))
            by_id = {it["id"]: it for it in items}
            issues = []
            for iss in result["issues"]:
                iss["items"] = [by_id[i] for i in iss.get("item_ids", []) if i in by_id]
                issues.append(iss)
            fresh = self.drop_similar_text([i.get("title", "") for i in issues], recent, threshold=0.8)
            issues = [i for i in issues if i.get("title", "") in fresh] or issues
            # 이미 올린 게시물과 같은·비슷한 이슈는 뒤로 (새 소식이 먼저 뽑히게)
            issues = posted.rank_by_novelty(issues, lambda i: i.get("title", ""), hist, self.log)
            issues = collector.balance(issues, count, cats, hot=hot)
            mix = {}
            for iss in issues:
                mix[iss.get("category", "")] = mix.get(iss.get("category", ""), 0) + 1
            self.log("분야 배분: " + ", ".join(f"{k} {v}" for k, v in mix.items()))
            collector.vary_sources(issues)
            pubs = collector.publisher_mix(issues)
            self.log(f"대표 기사 언론사 {len(pubs)}곳: " + ", ".join(f"{k} {v}" for k, v in pubs.items()))
            save_json(self.dir / "raw_items.json", items)
        save_json(self.dir / "issues.json", {"date": today_kst(), "issues": issues})
        for iss in issues:
            hook = f"  — {iss['hook']}" if iss.get("hook") else ""
            self.log(f"{iss['rank']:>2}. [{iss.get('category', '')}] {iss['title']}{hook}")
        return issues

    def _recent_issues(self) -> list[str]:
        """최근 배치(약 3일치)에서 고른 이슈 제목과 게시물 제목."""
        out: list[str] = []
        for b in [x for x in self.account.batches() if x != self.dir][:6]:
            try:
                if (b / "issues.json").exists():
                    out += [i.get("title", "") for i in load_json(b / "issues.json").get("issues", [])]
                out += [p.get("headline", "").replace("*", "").replace("\n", " ") for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        return list(dict.fromkeys(x for x in out if x))

    def write(self, issues: list[dict], web_search: bool = True) -> list[Post]:
        """이슈마다 본문 작성. 한 건 끝날 때마다 바로 저장 → 중간에 끊겨도 쓴 만큼은 남고, '이어서 만들기'로 나머지만 작성."""
        if self.sample:
            posts, _ = load_posts(SAMPLES / "news_posts.json")
            cats = {i.get("category") for i in issues}
            posts = [p for p in posts if p.category in cats] or posts
            for p in posts:
                self.attach_photo(p)
            self.save(posts)
            return posts
        from instagen.core.llm import LLM, LLMError

        llm = LLM(effort=settings.claude_effort_news)
        done = {p.id: p for p in (self.load() if self.posts_path.exists() else [])}
        posts: list[Post] = []
        failed: list[str] = []
        for iss in issues:
            pid = f"{iss['rank']:02d}"
            if pid in done:
                posts.append(done[pid])
                continue
            self.log(f"{pid} 작성 중: {iss['title']}")
            items_txt = "\n".join(
                f"- ({it['publisher']}) {it['title']}\n  {it['summary']}\n  {it['url']}" for it in iss.get("items", [])
            ) or "- (관련 기사 정보 없음: 웹 검색으로 확인)"
            try:
                data = llm.json(prompts.WRITE_SYSTEM + self.copy_tone_hint(), prompts.WRITE_USER.format(
                    date=today_kst(), rank=iss["rank"], category=iss.get("category", ""), title=iss["title"],
                    hook=(f"독자가 궁금해할 포인트: {iss['hook']} — 헤드라인이 이 궁금증을 건드리되 답은 사실로만.\n"
                          if iss.get("hook") else ""),
                    items=items_txt), web_search=web_search)
                srcs = data.get("sources") or [{"title": it["title"], "url": it["url"], "publisher": it["publisher"]}
                                               for it in iss.get("items", [])]
                links = [{"url": it["url"], "publisher": it["publisher"]} for it in iss.get("items", [])]
                post = self._post_from(pid, data, iss.get("category", ""), srcs,
                                       {"issue_title": iss["title"], "links": links})
            except LLMError as e:
                if "인증" in str(e) or "한도" in str(e) or "연결" in str(e):
                    raise LLMError(f"{e}\n지금까지 {len(posts)}개는 저장됐어요. '이어서 만들기'로 나머지만 작성할 수 있어요.") from e
                self.log(f"⚠️ {pid} 작성 실패 (건너뜀): {e}")
                failed.append(pid)
                continue
            except Exception as e:  # noqa: BLE001  응답 모양이 이상해도 나머지는 계속
                self.log(f"⚠️ {pid} 작성 실패 (건너뜀): {type(e).__name__}: {e}")
                failed.append(pid)
                continue
            try:
                self.attach_photo(post)
            except Exception as e:  # noqa: BLE001  사진 실패는 사진 없이 저장
                self.log(f"⚠️ {pid} 사진 찾기 실패 (나중에 사진만 다시 찾기 가능): {e}")
            posts.append(post)
            self.save(posts)   # 한 건마다 저장
        self.save(posts)
        if failed:
            self.log(f"⚠️ {len(failed)}개({', '.join(failed)})는 작성하지 못했어요. '이어서 만들기'로 그것만 다시 작성할 수 있어요.")
        return posts

    def pending(self) -> tuple[list[dict], int]:
        """이 배치에서 아직 안 쓴 이슈 (issues.json 기준). (이슈 목록, 완료 개수)"""
        f = self.dir / "issues.json"
        if not f.exists():
            return [], 0
        issues = load_json(f).get("issues", [])
        done = {p.id for p in self.load()} if self.posts_path.exists() else set()
        return issues, sum(1 for i in issues if f"{i['rank']:02d}" in done)

    # ---------- 수동 생성 ----------
    def manual(self, uploads: list[Path], use_upload_as_background: bool = False, note: str = "",
               combine: bool = False, start: int = 1, **_) -> list[Post]:
        from instagen.core.llm import LLM
        from instagen.core.vision import image_block

        llm = LLM(effort=settings.claude_effort_news)
        posts = []
        web = self.account.options.get("web_search", True)
        for i, group in enumerate(([list(uploads)] if combine else [[u] for u in uploads]), start):
            up = group[0]
            pid = f"{i:02d}"
            self.log(f"{pid} 이미지 분석 중: {', '.join(g.name for g in group)}")
            content = [*map(image_block, group), {"type": "text", "text": prompts.MANUAL_USER.format(
                date=today_kst(), note=note or "(없음)")}]
            data = llm.json(prompts.WRITE_SYSTEM + self.copy_tone_hint(), content, web_search=web)
            post = self._post_from(pid, data, data.get("category", ""), data.get("sources") or [],
                                   {"detected": data.get("detected", ""), "uploads": [str(g) for g in group]})
            if use_upload_as_background:
                post.image = ImageAsset(path=str(up), source="local", author="작업자 제공")
            else:
                self.attach_photo(post)
            posts.append(post)
        if start > 1:
            posts = self.load() + posts
        self.save(posts)
        return posts

    # ---------- 주제로 1세트 ----------
    def topic(self, topic: str, note: str = "", **_) -> list[Post]:
        from instagen.core.llm import LLM

        self.log(f"주제 카드뉴스 작성 중: {topic}")
        data = LLM(effort=settings.claude_effort_news).json(prompts.WRITE_SYSTEM + self.copy_tone_hint(), prompts.TOPIC_USER.format(
            date=today_kst(), topic=topic, note=note or "(없음)"), web_search=self.account.options.get("web_search", True))
        posts = self.load()
        post = self._post_from(f"{len(posts) + 1:02d}", data, "", data.get("sources") or [], {"topic": topic})
        self.attach_photo(post)
        posts.append(post)
        self.save(posts)
        return posts

    # ---------- 공통 ----------
    @property
    def sense(self) -> bool:
        """계정 스타일이 '센스 카드뉴스'(6장 구성)인지."""
        return (self.account.style or {}).get("layout") == "sense"

    def copy_tone_hint(self, slides: bool = True) -> str:
        if not self.sense:
            return super().copy_tone_hint(slides)
        n = int(self.account.options.get("slides", 6))
        base = super().copy_tone_hint(slides=False)
        return base + ("\n\n" + prompts.sense_cards(n) if n > 1 else "")

    def slides_from(self, data: dict) -> list:
        if not self.sense:
            return super().slides_from(data)
        return sense_slides(data, max(0, int(self.account.options.get("slides", 6)) - 1), self.log)

    def _post_from(self, pid: str, data: dict, category: str, sources: list, extra: dict) -> Post:
        if self.sense:
            extra = {**extra, "sticker": str(data.get("sticker", ""))[:20],
                     "cover_points": [p for p in data.get("cover_points") or [] if isinstance(p, dict)][:5]}
        return Post(id=pid, concept=self.name, headline=data["headline"], subline=data.get("subline", ""),
                    caption=self.no_question_ending(data["caption"]), category=data.get("category") or category,
                    hashtags=data.get("hashtags", []), image_query=" | ".join(data.get("image_queries", [])),
                    sources=sources, extra={**extra, "image_entities": [str(x) for x in data.get("image_entities", [])][:4]},
                    slides=self.slides_from(data))

    def attach_photo(self, post: Post) -> None:
        """표지·내용 카드에 기사와 사실적으로 맞는 사진을 넣는다. (계정 전체에서 한 번 쓴 사진은 다시 쓰지 않음)
        ① photos/NN.jpg (직접 넣은 사진) ② 정책브리핑 등 공공누리 보도자료 대표사진
        ③ 기사 속 인물·기관·장소의 위키백과 대표사진 (Commons 자유 라이선스)
        ④ Wikimedia · Openverse · Pexels · Unsplash 검색 결과 중 기사 키워드와 맞는 사진 (점수순)
        ⑤ (옵션) 언론사 기사 대표사진 ⑥ 검색어를 넓혀 비슷한 사진 ⑦ 예비 사진 폴더 ⑧ 접속 불가일 때만 단색"""
        self._attach_cover(post)
        if self.sample:
            return
        for n, sl in enumerate(post.slides, 2):
            if sl.image.path or not sl.image_query:
                continue
            manual = find_numbered(self.dir / "photos", f"{post.id}_{n}")
            if manual:
                sl.image = manual
                continue
            kw = self._keywords(post, extra=sl.image_query)
            best = (self._best([sl.image_query], kw, quick=True)
                    or self._best([sl.image_query, *sl.image_query.split()[:2]], kw, need_match=False))
            if best:
                sl.image = self._take(best, f"{post.id}_{n}") or sl.image

    # ---- 사진 고르기 ----
    @property
    def used_path(self) -> Path:
        return self.account.dir / "used_images.json"

    def _used(self) -> set[str]:
        if not hasattr(self, "_used_cache"):
            if self.used_path.exists():
                self._used_cache = set(load_json(self.used_path))
            else:  # 처음이면 지금까지 만든 배치들에서 쓴 사진을 모아 시작 (어제 쓴 사진도 피하게)
                used = set()
                for b in self.account.batches():
                    if b == self.dir:
                        continue
                    for p in load_posts(b / "posts.json")[0]:
                        for a in [p.image] + [s.image for s in p.slides]:
                            if a.source not in ("", "placeholder", "local") and (a.page_url or a.url):
                                used.add(self._key(a))
                self._used_cache = used
        return self._used_cache

    @staticmethod
    def _key(a: ImageAsset) -> str:
        return (a.page_url or a.url).split("?")[0]

    def _take(self, asset: ImageAsset, name: str) -> ImageAsset | None:
        """내려받고 '사용함'으로 기록 (다음 배치에서 같은 사진을 다시 안 쓰게)."""
        try:
            got = download(asset, self.dir / "images", name)
        except Exception as e:  # noqa: BLE001
            self.log(f"다운로드 실패: {e}")
            return None
        used = self._used()
        used.add(self._key(asset))
        save_json(self.used_path, sorted(used)[-3000:])
        return got

    @staticmethod
    def _keywords(post: Post, extra: str = "") -> list[str]:
        words = list((post.extra or {}).get("image_entities") or [])
        text = " ".join([post.image_query, extra] + words)
        stop = {"the", "of", "and", "in", "on", "a", "an", "for", "with", "korea", "korean", "south", "seoul",
                "photo", "city", "building", "people", "press", "conference"}
        toks = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}|[가-힣]{2,}", text)} - stop
        return sorted(toks)

    @staticmethod
    def _score(asset: ImageAsset, keywords: list[str]) -> int:
        hay = f"{asset.title} {asset.page_url}".lower().replace("_", " ")
        return sum(1 for k in keywords if k in hay)

    def _best(self, queries: list[str], keywords: list[str], quick: bool = False,
              need_match: bool = True, extra: list[ImageAsset] | None = None) -> ImageAsset | None:
        """여러 소스에서 후보를 모아, 안 쓴 사진 중 기사 키워드와 많이 겹치고 눈길을 끄는 사진을 고른다.
        1차: 키워드 점수(구체적인 검색어일수록 가산) → 2차: 상위 후보 5장의 색감·대비·피사체 디테일로 다시 순위."""
        sources = [("Wikimedia", wikimedia.search), ("Openverse", openverse.search)]
        if not quick:
            sources += [("Pexels", stock.pexels), ("Pixabay", stock.pixabay), ("Unsplash", stock.unsplash)]
        used, seen = self._used(), set()
        cands: list[tuple[int, ImageAsset]] = []
        for a in extra or []:
            k = self._key(a)
            if k not in used and k not in seen:
                seen.add(k)
                cands.append((self._score(a, keywords) * 10 + 5, a))
        for rank, q in enumerate(queries):
            for name, fn in sources:
                try:
                    found = fn(q, limit=6)
                except Exception as e:  # noqa: BLE001
                    self.log(f"{name} 검색 실패({q}): {e}")
                    continue
                for a in found:
                    k = self._key(a)
                    if k in used or k in seen:
                        continue
                    seen.add(k)
                    if not (self._score(a, keywords) or not need_match):
                        continue
                    # 앞쪽 검색어(훅 장면·구체적 장면)에서 나온 사진에 가산점
                    cands.append((self._score(a, keywords) * 10 + (len(queries) - rank) * 2, a))
            top = max((c[0] for c in cands), default=0)
            if top >= 20 and len(cands) >= 3 or (not need_match and cands):  # 충분히 맞는 후보가 모이면 그만
                break
        if not cands:
            return None
        cands.sort(key=lambda c: -c[0])
        short = cands[:5] if not quick else cands[:3]
        best_score = short[0][0]
        # 키워드가 가장 잘 맞는 사진보다 10점(키워드 1개) 넘게 뒤처지는 사진은 눈길을 끌어도 제외
        pool = [(s, a) for s, a in short if s >= best_score - 10]
        return max(pool, key=lambda c: c[0] + interest(c[1]) * 15)[1]

    def _attach_cover(self, post: Post) -> None:
        manual = find_numbered(self.dir / "photos", post.id)
        if manual:
            post.image = manual
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        used = self._used()
        links = post.extra.get("links") or []
        # ② 공공누리 보도자료 사진 (정책브리핑 등) — 기사 자체의 사진이라 가장 정확
        for ln in links:
            if ogimage.is_public(ln.get("url", "")):
                asset = ogimage.fetch(ln["url"], ln.get("publisher", ""))
                if asset and self._key(asset) not in used and self._set_cover(post, asset, "보도자료 사진"):
                    return
        # ③④ 기사 속 인물·기관·장소의 위키백과 대표사진 + 검색 결과(훅 장면 우선) 중
        #     기사 키워드와 맞고 가장 눈길을 끄는 사진
        ents = []
        for ent in (post.extra or {}).get("image_entities") or []:
            try:
                asset = wikimedia.entity_image(ent)
            except Exception as e:  # noqa: BLE001
                self.log(f"위키백과 사진 검색 실패({ent}): {e}")
                continue
            if asset:
                ents.append(asset)
        queries = [q.strip() for q in post.image_query.split("|") if q.strip()]
        best = self._best(queries, self._keywords(post), extra=ents)
        if best and self._set_cover(post, best, "검색 사진"):
            return
        # ⑤ 언론사 대표사진 (계정 옵션으로 켠 경우만)
        if self.account.options.get("press_images"):
            for ln in links:
                asset = ogimage.fetch(ln.get("url", ""), ln.get("publisher", ""))
                if asset and self._key(asset) not in used and self._set_cover(post, asset, "기사 대표사진"):
                    return
        # ⑥ 검색어를 넓혀 가며 비슷한 사진 (키워드 하나씩 → 분야 기본 검색어 → 일반 뉴스 사진)
        for how, qs, need in self._wider(post):
            best = self._best(qs, self._keywords(post), need_match=need)
            if best and self._set_cover(post, best, how):
                post.extra["image_note"] = "정확히 맞는 사진이 없어 비슷한 사진을 넣었어요. 바꾸려면 편집에서 사진을 올려 주세요."
                return
        # ⑦ 예비 사진 폴더 (assets/news/)
        local = pick_from_pool(POOL / self._cat(post), post.id + post.headline) or pick_from_pool(POOL, post.id + post.headline)
        if local:
            post.image = local
            clear_auto_solid(post)
            post.extra["image_note"] = "맞는 사진을 못 찾아 예비 사진을 넣었어요. 바꾸려면 편집에서 사진을 올려 주세요."
            return
        # ⑧ 사진 사이트에 아예 접속이 안 될 때만 단색 표지
        post.image = ImageAsset(source="placeholder", query=post.image_query)
        over = dict(post.extra.get("style_override") or {})
        over["bg_mode"] = "solid"
        post.extra["style_override"] = over
        post.extra["auto_solid"] = True
        post.extra["image_note"] = "사진 사이트에 연결되지 않아 단색 표지로 만들었어요. 인터넷·API 키를 확인하거나 편집에서 사진을 올려 주세요."
        self.log(f"{post.id}: 사진 사이트 검색 결과가 전혀 없어 단색 표지로 만들었습니다 (인터넷·API 키 확인).")

    @staticmethod
    def _cat(post: Post) -> str:
        cat = (post.category or "").strip()
        for k in CATEGORY_QUERIES:
            if k in cat:
                return k
        return cat

    def _wider(self, post: Post):
        """점점 넓은 검색어 묶음: (설명, 검색어들, 키워드 일치 필요 여부)."""
        queries = [q.strip() for q in post.image_query.split("|") if q.strip()]
        short = []
        for q in queries:  # 'Bank of Korea interest rate decision' → 'interest rate', 'Bank Korea' …
            words = [w for w in q.split() if len(w) > 2]
            for i in range(0, len(words) - 1):
                short.append(" ".join(words[i:i + 2]))
            short += words
        short = list(dict.fromkeys(short))[:8]
        cat = CATEGORY_QUERIES.get(self._cat(post), [])
        yield "비슷한 키워드 사진", short, True
        yield "비슷한 키워드 사진", short[:4], False
        if cat:
            yield f"'{self._cat(post)}' 분야 사진", cat, False
        yield "일반 뉴스 사진", FALLBACK_QUERIES, False

    def _set_cover(self, post: Post, asset: ImageAsset, how: str) -> bool:
        got = self._take(asset, post.id)
        if got:
            post.image = got
            clear_auto_solid(post)
            self.log(f"{post.id}: {how} — {asset.title[:60] or asset.page_url}")
            return True
        return False

    def render(self, only=None, **kw) -> list[Path]:
        outs = super().render(only, **kw)
        self._write_report()
        return outs

    def _write_report(self) -> None:
        posts = self.load()
        lines = [f"# 오늘의 이슈 {len(posts)}선 ({self.dir.name})", ""]
        for p in posts:
            lines += [f"## {p.id}. {p.headline.replace(chr(10), ' ')}", f"- 분야: {p.category}"]
            if p.image.source == "placeholder":
                lines.append("- ⚠️ 기사와 맞는 사진 없음 → 단색 표지 (편집에서 사진 올리기)")
            else:
                lines.append(f"- 사진: {p.image.credit_line() or p.image.path} {p.image.page_url}")
            for s in p.sources[:5]:
                lines.append(f"- 참고: [{s.get('publisher', '')}] {s.get('title', '')} {s.get('url', '')}")
            lines.append("")
        (self.dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
