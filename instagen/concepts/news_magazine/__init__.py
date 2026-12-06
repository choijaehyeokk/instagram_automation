"""컨셉 1: 오늘의 대한민국 10대 이슈 인스타그램 매거진.

단계
  news collect  → issues.json   (RSS 수집 + 10대 이슈 선정)
  news write    → posts.json    (이슈별 자막/본문 작성 + 실사진 확보)
  news render   → 01.png ... + 01_caption.txt ... + report.md
  news run      → 위 3단계를 한 번에
"""
from __future__ import annotations

from pathlib import Path

from instagen.concepts.base import Concept
from instagen.concepts.news_magazine import collector, prompts
from instagen.concepts.news_magazine.renderer import render_post
from instagen.config import ROOT, settings
from instagen.core.images import download, wikimedia
from instagen.core.images.local import find_numbered
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json, save_posts
from instagen.core.storage import today_kst


class NewsMagazineConcept(Concept):
    name = "news"
    description = "오늘의 대한민국 10대 이슈 매거진 (실사진 + 요약 자막 + 두괄식 본문)"

    @classmethod
    def add_arguments(cls, sub) -> None:
        for cmd, help_ in [("collect", "뉴스 수집 + 10대 이슈 선정"), ("write", "이슈별 글 작성 + 사진 확보"),
                           ("render", "이미지/캡션 파일 생성"), ("run", "collect → write → render")]:
            p = sub.add_parser(cmd, help=help_)
            p.add_argument("--count", type=int, default=10, help="게시물 수 (기본 10)")
            p.add_argument("--hours", type=int, default=30, help="최근 몇 시간 기사까지 볼지")
            p.add_argument("--no-web-search", action="store_true", help="본문 작성 시 웹 검색 사실확인 끄기")
            p.add_argument("--only", type=str, default="", help="write/render를 특정 번호만 (예: 3,7)")

    # ---------- 1. 수집 + 이슈 선정 ----------
    def collect(self, count: int = 10, hours: int = 30, **_) -> list[dict]:
        if self.sample:
            issues = load_json(ROOT / "instagen" / "samples" / "news_issues.json")
            save_json(self.dir / "issues.json", issues)
            return issues["issues"]
        from instagen.core.llm import LLM

        items, failed = collector.collect(hours=hours)
        if failed:
            print(f"  ! 수집 실패한 피드: {', '.join(failed)}")
        if len(items) < count:
            raise SystemExit(f"수집된 기사가 {len(items)}건뿐입니다. 네트워크/피드를 확인하세요.")
        print(f"  기사 {len(items)}건 수집 → 이슈 선정 중…")
        lines = "\n".join(f"[{it['id']}] ({it['publisher']}) {it['title']} | {it['summary'][:120]}" for it in items)
        result = LLM().json(prompts.SELECT_SYSTEM,
                            prompts.SELECT_USER.format(date=self.date or today_kst(), count=len(items), items=lines, n=count))
        by_id = {it["id"]: it for it in items}
        issues = []
        for iss in result["issues"][:count]:
            iss["items"] = [by_id[i] for i in iss.get("item_ids", []) if i in by_id]
            issues.append(iss)
        save_json(self.dir / "raw_items.json", items)
        save_json(self.dir / "issues.json", {"date": self.date or today_kst(), "issues": issues})
        for iss in issues:
            print(f"  {iss['rank']:>2}. [{iss.get('category', '')}] {iss['title']}")
        return issues

    # ---------- 2. 글 작성 + 사진 ----------
    def write(self, only: str = "", no_web_search: bool = False, **_) -> list[Post]:
        issues_path = self.dir / "issues.json"
        if not issues_path.exists():
            raise SystemExit("issues.json이 없습니다. 먼저 `news collect`를 실행하세요.")
        issues = load_json(issues_path)["issues"]
        posts_path = self.dir / "posts.json"
        existing = {p.id: p for p in load_posts(posts_path)[0]} if posts_path.exists() else {}
        targets = _parse_only(only)

        if self.sample:
            posts, _ = load_posts(ROOT / "instagen" / "samples" / "news_posts.json")
        else:
            from instagen.core.llm import LLM

            llm = LLM()
            posts = []
            for iss in issues:
                pid = f"{iss['rank']:02d}"
                if targets and iss["rank"] not in targets and pid in existing:
                    posts.append(existing[pid])
                    continue
                print(f"  {pid} 작성 중: {iss['title']}")
                items_txt = "\n".join(
                    f"- ({it['publisher']}) {it['title']}\n  {it['summary']}\n  {it['url']}" for it in iss.get("items", [])
                ) or "- (관련 기사 정보 없음: 웹 검색으로 확인)"
                data = llm.json(
                    prompts.WRITE_SYSTEM,
                    prompts.WRITE_USER.format(date=self.date or today_kst(), rank=iss["rank"],
                                              category=iss.get("category", ""), title=iss["title"], items=items_txt),
                    web_search=settings.news_use_web_search and not no_web_search,
                )
                srcs = data.get("sources") or [
                    {"title": it["title"], "url": it["url"], "publisher": it["publisher"]} for it in iss.get("items", [])
                ]
                posts.append(Post(
                    id=pid, concept=self.name, headline=data["headline"], subline=data.get("subline", ""),
                    caption=data["caption"], category=data.get("category") or iss.get("category", ""),
                    hashtags=data.get("hashtags", []), image_query=" | ".join(data.get("image_queries", [])),
                    sources=srcs, extra={"issue_title": iss["title"]},
                ))

        for post in posts:
            if targets and int(post.id) not in targets and post.image.path:
                continue
            self._attach_photo(post)
        save_posts(posts_path, posts, {"date": self.date or today_kst(), "concept": self.name})
        print(f"  → {posts_path}")
        return posts

    def _attach_photo(self, post: Post) -> None:
        """실사진 확보: ① photos/NN.jpg 수동 지정 ② Wikimedia Commons 자유 라이선스 ③ 없으면 플레이스홀더+경고."""
        manual = find_numbered(self.dir / "photos", post.id)
        if manual:
            post.image = manual
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        for q in [q.strip() for q in post.image_query.split("|") if q.strip()]:
            try:
                found = wikimedia.search(q, limit=3)
            except Exception as e:  # noqa: BLE001
                print(f"    ! Wikimedia 검색 실패({q}): {e}")
                continue
            if found:
                try:
                    post.image = download(found[0], self.dir / "photos_auto", post.id)
                    print(f"    사진: {found[0].page_url}")
                    return
                except Exception as e:  # noqa: BLE001
                    print(f"    ! 다운로드 실패: {e}")
        post.image = ImageAsset(source="placeholder", query=post.image_query)
        print(f"    ! {post.id}: 자유 라이선스 사진을 찾지 못했습니다. photos/{post.id}.jpg 로 직접 넣어주세요.")

    # ---------- 3. 렌더링 ----------
    def render(self, only: str = "", **_) -> list[Path]:
        posts_path = self.dir / "posts.json"
        if not posts_path.exists():
            raise SystemExit("posts.json이 없습니다. 먼저 `news write`를 실행하세요.")
        posts, meta = load_posts(posts_path)
        date = meta.get("date") or self.date or today_kst()
        targets = _parse_only(only)
        # 렌더 직전에 수동 사진이 추가됐으면 반영
        for p in posts:
            manual = find_numbered(self.dir / "photos", p.id)
            if manual and manual.path != p.image.path:
                p.image = manual
        save_posts(posts_path, posts, meta)

        outs = []
        for i, p in enumerate(posts, 1):
            if targets and i not in targets:
                continue
            out = render_post(p, i, len(posts), date, self.dir / f"{p.id}.png")
            (self.dir / f"{p.id}_caption.txt").write_text(p.full_caption(), encoding="utf-8")
            outs.append(out)
            print(f"  ✓ {out.name}  {p.headline.replace(chr(10), ' ')}")
        _write_report(self.dir, posts, date)
        return outs

    def generate(self, **opts) -> list[Post]:
        self.collect(**opts)
        return self.write(**opts)


def _parse_only(only: str) -> set[int]:
    return {int(x) for x in only.replace(" ", "").split(",") if x}


def _write_report(folder: Path, posts: list[Post], date: str) -> None:
    lines = [f"# {date} 오늘의 이슈 {len(posts)}선", ""]
    for p in posts:
        lines += [f"## {p.id}. {p.headline.replace(chr(10), ' ')}", f"- 분야: {p.category}",
                  f"- 이미지: {p.id}.png / 캡션: {p.id}_caption.txt"]
        if p.image.source == "placeholder":
            lines.append(f"- ⚠️ 실사진 필요: photos/{p.id}.jpg 를 넣고 `news render` 다시 실행")
        else:
            lines.append(f"- 사진 출처: {p.image.credit_line() or p.image.path} {p.image.page_url}")
        for s in p.sources[:5]:
            lines.append(f"- 참고: [{s.get('publisher', '')}] {s.get('title', '')} {s.get('url', '')}")
        lines.append("")
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
