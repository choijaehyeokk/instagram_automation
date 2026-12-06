"""컨셉 2: 자기계발/마인드셋 계정 (검정 톤 + 흑백 사진).

단계
  mindset generate --per-type 3   → candidates/ (Type별 후보 이미지 + contact_sheet.png + candidates.json)
  mindset select 2,5,8,11,14      → final/ (고른 5개를 1~5번으로 정리 + 캡션)
  mindset render                  → candidates.json을 고친 뒤 후보 이미지만 다시 그리기
"""
from __future__ import annotations

import shutil
from pathlib import Path

from instagen.concepts.base import Concept
from instagen.concepts.mindset import prompts
from instagen.concepts.mindset.renderer import render_post
from instagen.concepts.mindset.post_types import BY_KEY, TYPES
from instagen.config import ROOT, settings
from instagen.core.images import download, stock, wikimedia
from instagen.core.images.local import pick_from_pool
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json, save_posts
from instagen.core.render import contact_sheet
from instagen.core.storage import today_kst

HISTORY = ROOT / "output" / "mindset_history.json"
POOL = ROOT / "assets" / "mindset"


class MindsetConcept(Concept):
    name = "mindset"
    description = "자기계발/마인드셋 계정: Type별 후보 생성 → 5개 선택 → 흑백 카드"

    @classmethod
    def add_arguments(cls, sub) -> None:
        g = sub.add_parser("generate", help="Type별 후보 생성 + 미리보기 렌더링")
        g.add_argument("--per-type", type=int, default=3, help="Type당 후보 수 (기본 3)")
        g.add_argument("--types", type=str, default="", help="쓸 Type만 (예: discipline,stoic). 기본 전체")
        s = sub.add_parser("select", help="후보 번호 5개를 골라 최종본 만들기")
        s.add_argument("numbers", type=str, help="예: 2,5,8,11,14")
        sub.add_parser("render", help="candidates.json 수정 후 후보 이미지 다시 그리기")
        sub.add_parser("types", help="Type 목록 보기")

    # ---------- 후보 생성 ----------
    def generate(self, per_type: int = 3, types: str = "", **_) -> list[Post]:
        chosen = [BY_KEY[k.strip()] for k in types.split(",") if k.strip()] if types else TYPES
        posts: list[Post] = []
        if self.sample:
            posts, _ = load_posts(ROOT / "instagen" / "samples" / "mindset_candidates.json")
        else:
            from instagen.core.llm import LLM

            llm = LLM()
            recent = _recent_headlines()
            for t in chosen:
                print(f"  [{t.name}] 후보 {per_type}개 작성 중…")
                data = llm.json(prompts.SYSTEM, prompts.USER.format(
                    name=t.name, label=t.label, mood=t.mood, keywords=", ".join(t.image_keywords), n=per_type,
                    recent="\n".join(f"- {r}" for r in recent[-60:]) or "- (없음)"))
                for c in data["candidates"][:per_type]:
                    posts.append(Post(
                        id=f"{len(posts) + 1:02d}", concept=self.name, headline=c["headline"],
                        subline=c.get("subline", ""), caption=c["caption"], category=t.key,
                        hashtags=c.get("hashtags", []), image_query=c.get("image_query") or t.image_keywords[0],
                        extra={"keyword": c.get("keyword", ""), "author": c.get("author", ""), "layout": t.layout},
                    ))
        for p in posts:
            self._attach_image(p)
        save_posts(self.dir / "candidates.json", posts, {"date": self.date or today_kst(), "concept": self.name})
        self.render()
        return posts

    def _attach_image(self, post: Post) -> None:
        """저작권 걱정 없는 이미지: ① assets/mindset/<type>/ 또는 assets/mindset/ (직접 넣은 사진/AI 생성 이미지)
        ② Pexels ③ Unsplash ④ Wikimedia Commons ⑤ 어두운 질감 배경."""
        local = pick_from_pool(POOL / post.category, post.id + post.headline) or pick_from_pool(POOL, post.id + post.headline)
        if local:
            post.image = local
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        for search in (stock.pexels, stock.unsplash, wikimedia.search):
            try:
                found = search(post.image_query, limit=5)
            except Exception as e:  # noqa: BLE001
                print(f"    ! 이미지 검색 실패({search.__module__}): {e}")
                continue
            if found:
                pick = found[int(post.id) % len(found)]
                try:
                    post.image = download(pick, self.dir / "images", post.id)
                    return
                except Exception as e:  # noqa: BLE001
                    print(f"    ! 다운로드 실패: {e}")
        post.image = ImageAsset(source="placeholder", query=post.image_query)

    # ---------- 후보 렌더링 ----------
    def render(self, **_) -> list[Path]:
        path = self.dir / "candidates.json"
        if not path.exists():
            raise SystemExit("candidates.json이 없습니다. 먼저 `mindset generate`를 실행하세요.")
        posts, _ = load_posts(path)
        outs = []
        for p in posts:
            out = render_post(p, self.dir / "candidates" / f"{p.id}.png", seed=int(p.id))
            outs.append(out)
        labels = [f"{p.id}  {BY_KEY[p.category].name if p.category in BY_KEY else p.category}" for p in posts]
        sheet = contact_sheet(outs, labels, self.dir / "contact_sheet.png")
        _write_candidates_md(self.dir, posts)
        print(f"  ✓ 후보 {len(outs)}개 → {self.dir / 'candidates'}")
        print(f"  ✓ 한눈에 보기 → {sheet}")
        print("  다음: python -m instagen mindset select 01,04,07,10,13  (원하는 번호 5개)")
        return outs

    # ---------- 선택 ----------
    def select(self, numbers: str, **_) -> list[Path]:
        posts, meta = load_posts(self.dir / "candidates.json")
        by_id = {p.id: p for p in posts}
        ids = [f"{int(n):02d}" for n in numbers.replace(" ", "").split(",") if n]
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise SystemExit(f"없는 후보 번호: {', '.join(missing)}")
        final = self.dir / "final"
        if final.exists():
            shutil.rmtree(final)
        final.mkdir(parents=True)
        chosen = []
        outs = []
        for order, cid in enumerate(ids, 1):
            p = by_id[cid]
            src = self.dir / "candidates" / f"{cid}.png"
            if not src.exists():
                render_post(p, src, seed=int(cid))
            dst = final / f"{order}.png"
            shutil.copy(src, dst)
            (final / f"{order}_caption.txt").write_text(p.full_caption(), encoding="utf-8")
            chosen.append(p)
            outs.append(dst)
            print(f"  {order}. ({cid}) {p.headline.replace(chr(10), ' ')}")
        save_posts(final / "selected.json", chosen, meta)
        _append_history(chosen)
        print(f"  ✓ 최종 {len(outs)}개 → {final}")
        return outs


def _write_candidates_md(folder: Path, posts: list[Post]) -> None:
    lines = ["# 오늘의 후보", ""]
    for p in posts:
        t = BY_KEY.get(p.category)
        lines += [f"## {p.id} · {t.name if t else p.category}", p.headline, "", p.caption, "",
                  f"이미지: {p.image.credit_line() or p.image.source} {p.image.page_url}", ""]
    (folder / "candidates.md").write_text("\n".join(lines), encoding="utf-8")


def _recent_headlines() -> list[str]:
    if HISTORY.exists():
        return [h.replace("\n", " ") for h in load_json(HISTORY)]
    return []


def _append_history(posts: list[Post]) -> None:
    hist = load_json(HISTORY) if HISTORY.exists() else []
    hist.extend(p.headline for p in posts)
    save_json(HISTORY, hist[-300:])
