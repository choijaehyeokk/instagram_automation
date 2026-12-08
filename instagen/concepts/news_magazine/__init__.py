"""컨셉: 오늘의 대한민국 10대 이슈 인스타그램 매거진 (실사진 + 요약 자막 + 두괄식 본문)."""
from __future__ import annotations

import re

from pathlib import Path

from instagen.concepts.base import Concept
from instagen.concepts.news_magazine import collector, prompts
from instagen.config import ROOT
from instagen.core.images import download, ogimage, openverse, stock, wikimedia
from instagen.core.images.local import find_numbered
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json
from instagen.core.storage import today_kst

SAMPLES = ROOT / "instagen" / "samples"

# 사진을 끝내 못 찾았을 때 분야별 기본 검색어 (영어)


def clear_auto_solid(post: Post) -> None:
    """사진을 못 찾아 자동으로 단색 표지로 바꿨던 설정을 되돌린다 (사진이 생겼을 때)."""
    post.extra.pop("image_note", None)
    if post.extra.pop("auto_solid", None):
        over = dict(post.extra.get("style_override") or {})
        over.pop("bg_mode", None)
        post.extra["style_override"] = over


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
            self.log(f"{today_kst()} 발행 기사 {len(items)}건 수집 ({scope}) → 이슈 {count}개 선정 중…")
            items.sort(key=lambda it: -it.get("coverage", 1))
            lines = "\n".join(
                f"[{it['id']}] ({it['publisher']}{', ' + it['category'] if it.get('category') else ''}"
                f"{', 보도 ' + str(it['coverage']) + '곳' if it.get('coverage', 1) > 1 else ''}) "
                f"{it['title']} | {it['summary'][:120]}" for it in collector.spread(items, 400))
            scope_rule = (f"선택 분야: {', '.join(cats)}. 이 분야에 해당하는 이슈만 고르고, category는 이 중 하나로 적는다. "
                          "분야별 개수는 맞추지 말고 이슈도(여러 매체 보도, 파급력) 순으로 고른다."
                          if cats else "분야: 전체. 정치·사회에 치우치지 않게 경제, IT·과학, 생활·문화, 연예, 스포츠 이슈도 "
                          "적절히 섞는다 (정치·사회·국제는 각각 최대 2개). 같은 분야 안에서는 이슈도 순. "
                          f"category는 다음 중 하나: {', '.join(collector.CATEGORIES)}.")
            recent = self._recent_issues()
            result = LLM().json(prompts.SELECT_SYSTEM, prompts.SELECT_USER.format(
                date=today_kst(), count=len(items), items=lines, n=count + 8, scope=scope_rule,
                recent="\n".join(f"- {r}" for r in recent[:60]) or "- (없음)"))
            by_id = {it["id"]: it for it in items}
            issues = []
            for iss in result["issues"]:
                iss["items"] = [by_id[i] for i in iss.get("item_ids", []) if i in by_id]
                issues.append(iss)
            fresh = self.drop_similar_text([i.get("title", "") for i in issues], recent, threshold=0.8)
            issues = [i for i in issues if i.get("title", "") in fresh] or issues
            issues = collector.balance(issues, count, cats)
            mix = {}
            for iss in issues:
                mix[iss.get("category", "")] = mix.get(iss.get("category", ""), 0) + 1
            self.log("분야 배분: " + ", ".join(f"{k} {v}" for k, v in mix.items()))
            save_json(self.dir / "raw_items.json", items)
        save_json(self.dir / "issues.json", {"date": today_kst(), "issues": issues})
        for iss in issues:
            self.log(f"{iss['rank']:>2}. [{iss.get('category', '')}] {iss['title']}")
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

        llm = LLM()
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

        llm = LLM()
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
        data = LLM().json(prompts.WRITE_SYSTEM + self.copy_tone_hint(), prompts.TOPIC_USER.format(
            date=today_kst(), topic=topic, note=note or "(없음)"), web_search=self.account.options.get("web_search", True))
        posts = self.load()
        post = self._post_from(f"{len(posts) + 1:02d}", data, "", data.get("sources") or [], {"topic": topic})
        self.attach_photo(post)
        posts.append(post)
        self.save(posts)
        return posts

    # ---------- 공통 ----------
    def _post_from(self, pid: str, data: dict, category: str, sources: list, extra: dict) -> Post:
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
        ⑤ (옵션) 언론사 기사 대표사진 ⑥ 못 찾으면 엉뚱한 사진 대신 단색 표지 + 안내"""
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
            best = self._best([sl.image_query], self._keywords(post, extra=sl.image_query), quick=True)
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

    def _best(self, queries: list[str], keywords: list[str], quick: bool = False) -> ImageAsset | None:
        """여러 소스에서 후보를 모아, 안 쓴 사진 중 기사 키워드와 가장 많이 겹치는 것을 고른다 (1개 이상 겹쳐야 함)."""
        sources = [("Wikimedia", wikimedia.search), ("Openverse", openverse.search)]
        if not quick:
            sources += [("Pexels", stock.pexels), ("Unsplash", stock.unsplash)]
        used, seen = self._used(), set()
        best, best_score = None, 0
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
                    # 구체적인 검색어(앞쪽)에서 나온 사진에 약간 가산점
                    score = self._score(a, keywords) * 10 + (len(queries) - rank)
                    if self._score(a, keywords) and score > best_score:
                        best, best_score = a, score
            if best_score >= 20:  # 키워드 2개 이상 맞으면 충분
                break
        return best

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
        # ③ 기사 속 인물·기관·장소의 위키백과 대표사진
        for ent in (post.extra or {}).get("image_entities") or []:
            try:
                asset = wikimedia.entity_image(ent)
            except Exception as e:  # noqa: BLE001
                self.log(f"위키백과 사진 검색 실패({ent}): {e}")
                continue
            if asset and self._key(asset) not in used and self._set_cover(post, asset, f"'{ent}' 대표사진"):
                return
        # ④ 검색 결과 중 기사 키워드와 맞는 사진
        queries = [q.strip() for q in post.image_query.split("|") if q.strip()]
        best = self._best(queries, self._keywords(post))
        if best and self._set_cover(post, best, "검색 사진"):
            return
        # ⑤ 언론사 대표사진 (계정 옵션으로 켠 경우만)
        if self.account.options.get("press_images"):
            for ln in links:
                asset = ogimage.fetch(ln.get("url", ""), ln.get("publisher", ""))
                if asset and self._key(asset) not in used and self._set_cover(post, asset, "기사 대표사진"):
                    return
        # ⑥ 기사와 맞는 사진이 없으면 엉뚱한 사진 대신 단색 표지
        post.image = ImageAsset(source="placeholder", query=post.image_query)
        over = dict(post.extra.get("style_override") or {})
        over["bg_mode"] = "solid"
        post.extra["style_override"] = over
        post.extra["auto_solid"] = True
        post.extra["image_note"] = "기사와 맞는 무료 사진을 못 찾아 단색 표지로 만들었어요. 편집에서 사진을 올려 주세요."
        self.log(f"{post.id}: 기사와 맞는 사진을 찾지 못해 단색 표지로 만들었습니다. 편집 화면에서 사진을 올릴 수 있어요.")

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
