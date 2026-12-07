"""컨셉: 오늘의 대한민국 10대 이슈 인스타그램 매거진 (실사진 + 요약 자막 + 두괄식 본문)."""
from __future__ import annotations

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
CATEGORY_QUERIES = {
    "정치": ["National Assembly Seoul", "Korean flag government building"],
    "경제": ["Seoul financial district", "stock market screen"],
    "사회": ["Seoul street people", "Korean city crowd"],
    "국제": ["world map globe", "United Nations headquarters"],
    "IT/과학": ["semiconductor chip", "data center servers"],
    "IT": ["semiconductor chip", "smartphone technology"],
    "생활": ["Seoul apartment buildings", "supermarket shopping"],
    "문화": ["concert stage lights", "museum exhibition"],
    "연예": ["concert stage lights", "red carpet"],
    "스포츠": ["stadium crowd", "football match"],
}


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
                f"{it['title']} | {it['summary'][:120]}" for it in items[:400])
            scope_rule = (f"선택 분야: {', '.join(cats)}. 이 분야에 해당하는 이슈만 고르고, category는 이 중 하나로 적는다. "
                          "분야별 개수는 맞추지 말고 이슈도(여러 매체 보도, 파급력) 순으로 고른다."
                          if cats else "분야: 전체. 분야와 관계없이 오늘 가장 이슈도가 높은 순서로 고른다. "
                          f"category는 다음 중 하나: {', '.join(collector.CATEGORIES)}.")
            result = LLM().json(prompts.SELECT_SYSTEM, prompts.SELECT_USER.format(
                date=today_kst(), count=len(items), items=lines, n=count, scope=scope_rule))
            by_id = {it["id"]: it for it in items}
            issues = []
            for iss in result["issues"][:count]:
                iss["items"] = [by_id[i] for i in iss.get("item_ids", []) if i in by_id]
                issues.append(iss)
            save_json(self.dir / "raw_items.json", items)
        save_json(self.dir / "issues.json", {"date": today_kst(), "issues": issues})
        for iss in issues:
            self.log(f"{iss['rank']:>2}. [{iss.get('category', '')}] {iss['title']}")
        return issues

    def write(self, issues: list[dict], web_search: bool = True) -> list[Post]:
        if self.sample:
            posts, _ = load_posts(SAMPLES / "news_posts.json")
            cats = {i.get("category") for i in issues}
            posts = [p for p in posts if p.category in cats] or posts
        else:
            from instagen.core.llm import LLM

            llm = LLM()
            posts = []
            for iss in issues:
                pid = f"{iss['rank']:02d}"
                self.log(f"{pid} 작성 중: {iss['title']}")
                items_txt = "\n".join(
                    f"- ({it['publisher']}) {it['title']}\n  {it['summary']}\n  {it['url']}" for it in iss.get("items", [])
                ) or "- (관련 기사 정보 없음: 웹 검색으로 확인)"
                data = llm.json(prompts.WRITE_SYSTEM + self.copy_tone_hint(), prompts.WRITE_USER.format(
                    date=today_kst(), rank=iss["rank"], category=iss.get("category", ""), title=iss["title"],
                    items=items_txt), web_search=web_search)
                srcs = data.get("sources") or [{"title": it["title"], "url": it["url"], "publisher": it["publisher"]}
                                               for it in iss.get("items", [])]
                links = [{"url": it["url"], "publisher": it["publisher"]} for it in iss.get("items", [])]
                posts.append(self._post_from(pid, data, iss.get("category", ""), srcs,
                                             {"issue_title": iss["title"], "links": links}))
        for p in posts:
            self.attach_photo(p)
        self.save(posts)
        return posts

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
                    sources=sources, extra=extra, slides=self.slides_from(data))

    def attach_photo(self, post: Post) -> None:
        """표지·내용 카드 사진을 채운다. 표지는 반드시 사진이 들어가도록 여러 경로를 차례로 시도한다.
        ① photos/NN.jpg (직접 넣은 사진) ② 정책브리핑 등 공공누리 보도자료 대표사진 ③ Wikimedia Commons
        ④ Openverse(CC) ⑤ Pexels·Unsplash(키 있을 때) ⑥ (옵션) 언론사 기사 대표사진 ⑦ 분야 기본 검색어"""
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
            for cand in self._candidates([sl.image_query], quick=True):
                try:
                    sl.image = download(cand, self.dir / "images", f"{post.id}_{n}")
                    break
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")

    def _candidates(self, queries: list[str], quick: bool = False):
        """검색어별로 자유 라이선스 사진 후보를 순서대로 내놓는다."""
        sources = [("Wikimedia", wikimedia.search), ("Openverse", openverse.search)]
        if not quick:
            sources += [("Pexels", stock.pexels), ("Unsplash", stock.unsplash)]
        for q in queries:
            for name, fn in sources:
                try:
                    found = fn(q, limit=3)
                except Exception as e:  # noqa: BLE001
                    self.log(f"{name} 검색 실패({q}): {e}")
                    continue
                yield from found[:2]

    def _attach_cover(self, post: Post) -> None:
        manual = find_numbered(self.dir / "photos", post.id)
        if manual:
            post.image = manual
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        links = post.extra.get("links") or []
        # ② 공공누리 보도자료 사진 (정책브리핑 등)
        for ln in links:
            if ogimage.is_public(ln.get("url", "")):
                asset = ogimage.fetch(ln["url"], ln.get("publisher", ""))
                if asset and self._try_download(post, asset):
                    return
        # ③~⑤ 자유 라이선스 / 스톡
        queries = [q.strip() for q in post.image_query.split("|") if q.strip()]
        for cand in self._candidates(queries):
            if self._try_download(post, cand):
                return
        # ⑥ 언론사 대표사진 (계정 옵션으로 켠 경우만)
        if self.account.options.get("press_images"):
            for ln in links:
                asset = ogimage.fetch(ln.get("url", ""), ln.get("publisher", ""))
                if asset and self._try_download(post, asset):
                    return
        # ⑦ 분야 기본 검색어로 마지막 시도
        fallback = CATEGORY_QUERIES.get(post.category, ["Seoul city"]) + list(self.account.spec.image_subjects[:2])
        for cand in self._candidates(fallback):
            if self._try_download(post, cand):
                return
        post.image = ImageAsset(source="placeholder", query=post.image_query)
        self.log(f"{post.id}: 사진을 찾지 못했습니다. 편집 화면에서 사진을 직접 올려주세요.")

    def _try_download(self, post: Post, asset: ImageAsset) -> bool:
        try:
            post.image = download(asset, self.dir / "images", post.id)
            return True
        except Exception as e:  # noqa: BLE001
            self.log(f"다운로드 실패: {e}")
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
                lines.append("- ⚠️ 실사진 필요")
            else:
                lines.append(f"- 사진: {p.image.credit_line() or p.image.path} {p.image.page_url}")
            for s in p.sources[:5]:
                lines.append(f"- 참고: [{s.get('publisher', '')}] {s.get('title', '')} {s.get('url', '')}")
            lines.append("")
        (self.dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
