"""사진 없이 '내용 설계(spec)'만으로 그리는 컨셉의 공통 부분 (factual 데이터 / 상식평가원 퀴즈 / 타임어택).

게시물 하나 = Post 하나. 그릴 내용은 post.extra["spec"]에 JSON으로 들어간다.
API 없이 확인할 때는 instagen/samples/<컨셉>.json 예시를 쓴다 (sample=True).
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from instagen.concepts.base import Concept
from instagen.config import ROOT
from instagen.core.models import ImageAsset, Post, load_json

SAMPLES = ROOT / "instagen" / "samples"


class SpecConcept(Concept):
    sample_file = ""
    REEL_VER = "1"
    web_search = False
    light = False          # True면 낮은 생각 강도(비용 절약)로 작성
    chunk = 5              # API 1회에 쓰는 개수 (많으면 응답이 잘림)

    # 컨셉마다: SYSTEM / USER / MANUAL_USER 프롬프트
    SYSTEM = ""
    USER = ""
    MANUAL_USER = ""

    def reel_version(self) -> str:
        return f"{self.name}-{self.REEL_VER}"

    def prompt_vars(self, count: int, topic: str) -> dict:
        return {}

    def dedupe_keys(self, post: dict) -> list[str]:
        """이전 게시물과 겹치는지 볼 문장들 (기본: 제목)."""
        spec = post.get("extra", {}).get("spec", {}) if "extra" in post else post.get("spec", {})
        return [post.get("headline") or post.get("title") or spec.get("title", "")]

    def _recent(self, limit: int = 120) -> list[str]:
        """최근 배치들에서 만든 제목(퀴즈는 문제)들. 새로 쓸 때 겹치지 않게 프롬프트에 넣고, 결과도 걸러낸다."""
        seen: list[str] = []
        for b in self.account.batches()[:40]:
            try:
                for p in load_json(b / "posts.json")["posts"]:
                    seen += self.dedupe_keys(p)
            except Exception:  # noqa: BLE001
                continue
        return list(dict.fromkeys(s for s in seen if s))[:limit]

    def post_from(self, pid: str, d: dict) -> Post:
        spec = d.get("spec") or {k: v for k, v in d.items() if k not in ("caption", "hashtags")}
        p = Post(id=pid, concept=self.name, headline=str(d.get("title") or spec.get("title") or ""),
                 caption=self.no_question_ending(str(d.get("caption", ""))), subline=str(spec.get("subtitle", "")),
                 category=str(spec.get("category", "")), hashtags=list(d.get("hashtags") or []),
                 extra={"spec": spec})
        src = spec.get("source") or ""
        if src:
            p.sources = [{"title": src, "url": spec.get("source_url", ""), "publisher": src}]
        p.image = ImageAsset(source="placeholder")
        return p

    def _llm_posts(self, user, web_search: bool) -> list[dict]:
        from instagen.config import settings
        from instagen.core.llm import LLM

        data = LLM(light=self.light).json(self.SYSTEM + self.copy_tone_hint_spec(), user, web_search=web_search, max_web_searches=4)
        return data.get("posts") if isinstance(data, dict) else data

    def copy_tone_hint_spec(self) -> str:
        tone = self.account.spec.copy_tone.strip()
        return f"\n\n[이 계정의 글 스타일 예시/톤]\n{tone}" if tone else ""

    def auto(self, count: int | None = None, topic: str = "", **_) -> list[Post]:
        """count개를 만든다. 한 번에 많이 쓰면 응답이 잘리거나 개수가 모자라서, chunk개씩 나눠 쓰고
        모자라면 남은 개수만 다시 요청한다 (받은 것은 바로 저장 → 중간에 실패해도 쓴 만큼 남음)."""
        count = int(count or self.account.options.get("count", 3))
        if self.sample:
            items = load_json(SAMPLES / self.sample_file)["posts"]
            posts = self.load()
            for d in items[:count]:
                posts.append(self.post_from(f"{len(posts) + 1:02d}", d))
            self.save(posts)
            return posts
        from instagen.core import posted

        hist = posted.history(self.account, log=self.log)
        posts = self.load()
        start = len(posts)
        calls, max_calls = 0, -(-count // self.chunk) + 2
        while len(posts) - start < count and calls < max_calls:
            need = count - (len(posts) - start)
            n = min(self.chunk, need)
            calls += 1
            k0 = len(posts) - start + 1
            self.log(f"{k0 if n == 1 else f'{k0}~{k0 + n - 1}'}번째 작성 중… (API {calls}회째)"
                     + (f" 주제: {topic}" if topic else ""))
            recent_list = self._recent() + [k for p in posts for k in self.dedupe_keys(asdict(p))]
            recent = ("\n".join(f"- {r}" for r in recent_list[-150:]) or "- (없음)") + posted.prompt_block(hist)
            ask = n + (2 if hist else 0)   # 이미 올린 게 있으면 후보를 조금 더 받아 비교해서 고른다
            items = self._llm_posts(self.USER.format(n=ask, topic=topic or "(자유, 분야를 골고루)", recent=recent,
                                                     **self.prompt_vars(ask, topic)), self.web_search) or []
            got = len(items)
            items = self.filter_items(items, self._recent(10_000) + recent_list)
            items = posted.rank_by_novelty(items, lambda d: " ".join(self.dedupe_keys(d)), hist, self.log)[:n]
            if got > len(items):
                self.log(f"후보 {got}개 중 이전 게시물과 덜 겹치는 {len(items)}개를 골랐어요.")
            for d in items:
                posts.append(self.post_from(f"{len(posts) + 1:02d}", d))
            self.save(posts)
            if not got:  # API가 아무것도 안 주면 더 부르지 않음
                break
        made = len(posts) - start
        if made < count:
            self.log(f"⚠️ {count}개 중 {made}개만 만들었어요. 부족한 만큼 다시 누르면 이어서 만들어요.")
        return posts

    def filter_items(self, items: list[dict], recent: list[str]) -> list[dict]:
        """이전 게시물과 겹치거나 너무 비슷한 것을 뺀다."""
        titles = [str(d.get("title") or (d.get("spec") or {}).get("title", "")) for d in items]
        keep = self.drop_similar_text(titles, recent, threshold=0.8)
        out = []
        for t, d in zip(titles, items):
            if t in keep:
                keep.remove(t)
                out.append(d)
        return out

    def topic(self, topic: str, note: str = "", **_) -> list[Post]:
        return self.auto(count=1, topic=f"{topic} {note}".strip())

    def manual(self, uploads: list[Path], use_upload_as_background: bool = False, note: str = "", **_) -> list[Post]:
        """올린 캡쳐(다른 계정 게시물·자료)를 읽고 같은 내용을 우리 템플릿 spec으로 다시 만든다."""
        from instagen.core.vision import image_block

        posts = self.load()
        for up in uploads:
            self.log(f"이미지 분석 중: {up.name}")
            items = self._llm_posts([image_block(up), {"type": "text", "text": self.MANUAL_USER.format(
                note=note or "(없음)", **self.prompt_vars(1, ""))}], self.web_search)
            for d in items[:1]:
                p = self.post_from(f"{len(posts) + 1:02d}", d)
                p.extra["uploads"] = [str(up)]
                posts.append(p)
        self.save(posts)
        return posts

    # ---------- 편집 ----------
    @staticmethod
    def spec_json(post: Post) -> str:
        return json.dumps(post.extra.get("spec", {}), ensure_ascii=False, indent=2)

    @staticmethod
    def set_spec(post: Post, text: str) -> None:
        spec = json.loads(text)
        post.extra["spec"] = spec
        post.headline = str(spec.get("title", post.headline))
        post.category = str(spec.get("category", post.category))

    # ---------- 렌더링 ----------
    def frames(self, post: Post) -> list:
        """card_paths 순서대로 PIL 이미지들."""
        raise NotImplementedError

    def render_one(self, post: Post, index: int = 0, total: int = 0) -> Path:
        paths = self.card_paths(post)
        paths[0].parent.mkdir(parents=True, exist_ok=True)
        for img, path in zip(self.frames(post), paths):
            img.convert("RGB").save(path, optimize=True)
        (paths[0].parent / f"{post.id}_caption.txt").write_text(self.caption_text(post), encoding="utf-8")
        return paths[0]

    def scenes(self, post: Post) -> list:
        raise NotImplementedError

    def make_reel(self, post: Post) -> Path:
        from instagen.core import video

        if not all(x.exists() for x in self.card_paths(post)):
            self.render_one(post)
        out = video.write(self.scenes(post), self.reel_path(post))
        out.with_suffix(".ver").write_text(self.reel_version())
        return out
