"""컨셉: 오늘의 대한민국 10대 이슈 인스타그램 매거진 (실사진 + 요약 자막 + 두괄식 본문)."""
from __future__ import annotations

from pathlib import Path

from instagen.concepts.base import Concept
from instagen.concepts.news_magazine import collector, prompts
from instagen.config import ROOT
from instagen.core.images import download, wikimedia
from instagen.core.images.local import find_numbered
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json
from instagen.core.storage import today_kst

SAMPLES = ROOT / "instagen" / "samples"


class NewsMagazineConcept(Concept):
    name = "news"
    description = "오늘의 대한민국 10대 이슈 매거진 (실사진 + 요약 자막 + 두괄식 본문)"

    # ---------- 자동 생성 ----------
    def auto(self, count: int | None = None, hours: int | None = None, web_search: bool | None = None, **_) -> list[Post]:
        o = self.account.options
        issues = self.collect(count or o.get("count", 10), hours or o.get("hours", 30))
        return self.write(issues, o.get("web_search", True) if web_search is None else web_search)

    def collect(self, count: int = 10, hours: int = 30) -> list[dict]:
        if self.sample:
            issues = load_json(SAMPLES / "news_issues.json")["issues"]
        else:
            from instagen.core.llm import LLM

            items, failed = collector.collect(hours=hours)
            if failed:
                self.log(f"수집 실패한 피드: {', '.join(failed)}")
            if len(items) < count:
                raise RuntimeError(f"수집된 기사가 {len(items)}건뿐입니다. 네트워크/피드를 확인하세요.")
            self.log(f"기사 {len(items)}건 수집 → 10대 이슈 선정 중…")
            lines = "\n".join(f"[{it['id']}] ({it['publisher']}) {it['title']} | {it['summary'][:120]}" for it in items)
            result = LLM().json(prompts.SELECT_SYSTEM, prompts.SELECT_USER.format(
                date=today_kst(), count=len(items), items=lines, n=count))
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
                posts.append(self._post_from(pid, data, iss.get("category", ""), srcs, {"issue_title": iss["title"]}))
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
                    caption=data["caption"], category=data.get("category") or category,
                    hashtags=data.get("hashtags", []), image_query=" | ".join(data.get("image_queries", [])),
                    sources=sources, extra=extra, slides=self.slides_from(data))

    def attach_photo(self, post: Post) -> None:
        """실사진: ① 배치 폴더 photos/NN.jpg 수동 지정 ② Wikimedia Commons 자유 라이선스 ③ 없으면 플레이스홀더.
        내용 카드는 각자 검색어로 찾고, 못 찾으면 표지 사진을 어둡게 깔아 쓴다."""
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
            found = self._search(sl.image_query)
            if found:
                try:
                    sl.image = download(found, self.dir / "images", f"{post.id}_{n}")
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")

    def _search(self, q: str):
        try:
            found = wikimedia.search(q, limit=2)
        except Exception as e:  # noqa: BLE001
            self.log(f"Wikimedia 검색 실패({q}): {e}")
            return None
        return found[0] if found else None

    def _attach_cover(self, post: Post) -> None:
        manual = find_numbered(self.dir / "photos", post.id)
        if manual:
            post.image = manual
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        queries = [q.strip() for q in post.image_query.split("|") if q.strip()] + list(self.account.spec.image_subjects[:1])
        for q in queries:
            try:
                found = wikimedia.search(q, limit=3)
            except Exception as e:  # noqa: BLE001
                self.log(f"Wikimedia 검색 실패({q}): {e}")
                continue
            if found:
                try:
                    post.image = download(found[0], self.dir / "images", post.id)
                    return
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")
        post.image = ImageAsset(source="placeholder", query=post.image_query)
        self.log(f"{post.id}: 자유 라이선스 실사진을 찾지 못했습니다. 화면에서 사진을 직접 올려주세요.")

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
