"""컨셉: 자기계발/마인드셋 계정 (검정 톤 + 흑백 사진). Type별 후보를 만들고 작업자가 하루 5개를 고른다."""
from __future__ import annotations

import random
from dataclasses import asdict
from pathlib import Path

from instagen.concepts.base import Concept

from instagen.concepts.mindset import prompts
from instagen.concepts.mindset.quotes import QUOTES
from instagen.concepts.mindset.post_types import BY_KEY, TYPES
from instagen.config import ROOT, settings
from instagen.core.images import download, openverse, stock, wikimedia
from instagen.core.images.local import pick_from_pool
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json
from instagen.core.template import StyleSpec

SAMPLES = ROOT / "instagen" / "samples"
POOL = ROOT / "assets" / "mindset"


class MindsetConcept(Concept):
    name = "mindset"
    description = "자기계발/마인드셋 계정: Type별 후보 생성 → 하루 5개 선택 → 흑백 카드"

    @property
    def history_path(self) -> Path:
        return self.account.dir / "history.json"

    # ---------- 자동 생성 ----------
    def auto(self, per_type: int | None = None, types: list[str] | str | None = None, **_) -> list[Post]:
        o = self.account.options
        per_type = per_type or o.get("per_type", 3)
        types = types if types is not None else o.get("types") or []
        if isinstance(types, str):
            types = [t.strip() for t in types.split(",") if t.strip()]
        chosen = [BY_KEY[k] for k in types if k in BY_KEY] or TYPES
        if self.sample:
            posts, _ = load_posts(SAMPLES / "mindset_candidates.json")
        else:
            from instagen.core.llm import LLM

            recent = self._recent()
            blocks = []
            for t in chosen:
                pool = list(QUOTES.get(t.key, []))
                random.shuffle(pool)
                blocks.append(prompts.TYPE_BLOCK.format(
                    key=t.key, name=t.name, label=t.label, mood=t.mood, keywords=", ".join(t.image_keywords),
                    form="split (반전형)" if t.layout == "split" else "quote (명언형) 또는 cinema (직격형)",
                    quotes="\n".join(f"- {q} — {a}" for q, a in pool[:3]) or "- (없음)"))
            self.log(f"Type {len(chosen)}개 × 후보 {per_type}개를 한 번에 작성 중… (API 1회)")
            data = LLM(effort=settings.claude_effort_light).json(
                prompts.SYSTEM + self.copy_tone_hint(), prompts.USER_ALL.format(
                    n=per_type, types="\n\n".join(blocks),
                    recent="\n".join(f"- {r}" for r in recent[-80:]) or "- (없음)"),
                max_tokens=16000)
            keys = [t.key for t in chosen]
            counts: dict[str, int] = {}
            posts = []
            for i, c in enumerate(data.get("candidates") or []):
                key = c.get("type") if c.get("type") in keys else keys[i // max(1, per_type) % len(keys)]
                if counts.get(key, 0) >= per_type:
                    continue
                counts[key] = counts.get(key, 0) + 1
                posts.append(self._post_from(f"{len(posts) + 1:02d}", c, key))
            posts = self.drop_similar(posts, recent)
        for p in posts:
            self.attach_image(p)
        self.save(posts)
        return posts

    # ---------- 문장 릴스 (검은 배경 + 한글 문장 1장짜리 게시물 N개) ----------
    def reel_set(self, n: int = 10, theme: str = "") -> list[Post]:
        """검은 배경 가운데에 한글 문장 하나만 들어간 1장짜리 게시물을 n개 만든다 (각각 따로 릴스 1개)."""
        if self.sample:
            data = load_json(SAMPLES / "mindset_reel.json")
        else:
            from instagen.core.llm import LLM

            self.log(f"문장 {n}개 작성 중…")
            data = LLM(effort=settings.claude_effort_light).json(prompts.REEL_SYSTEM, prompts.REEL_USER.format(
                n=n, theme=theme or "(자유)", recent="\n".join(f"- {r}" for r in self._recent()[-60:]) or "- (없음)"))
        lines = [str(x).strip() for x in data.get("lines", []) if str(x).strip()]
        if not self.sample:
            lines = self.drop_similar_text(lines, self._recent())
        lines = lines[:n]
        if not lines:
            raise RuntimeError("문장을 만들지 못했습니다. 다시 시도해 주세요.")
        posts = self.load()
        tags = data.get("hashtags", [])
        tail = (self.no_question_ending(data.get("caption", "")).strip().splitlines() or [""])[-1]
        for line in lines:
            body = line.replace("\n", " ")
            post = Post(id=f"{len(posts) + 1:02d}", concept=self.name, headline=line,
                        caption=f"{body}\n\n{tail}".strip(), category="reel", hashtags=tags,
                        extra={"form": "black", "style_override": {"layout": "black"}, "theme": theme})
            post.image = ImageAsset(source="placeholder")
            posts.append(post)
        self.save(posts)
        return posts

    # ---------- 수동 생성 ----------
    def manual(self, uploads: list[Path], use_upload_as_background: bool = False, note: str = "",
               combine: bool = False, start: int = 1, **_) -> list[Post]:
        from instagen.core.llm import LLM
        from instagen.core.vision import image_block

        llm = LLM(effort=settings.claude_effort_light)
        posts = []
        type_list = ", ".join(f"{t.key}({t.name})" for t in TYPES)
        for i, group in enumerate(([list(uploads)] if combine else [[u] for u in uploads]), start):
            up = group[0]
            self.log(f"{i:02d} 이미지 분석 중: {', '.join(g.name for g in group)}")
            data = llm.json(prompts.SYSTEM + self.copy_tone_hint(), [*map(image_block, group), {"type": "text", "text":
                            prompts.MANUAL_USER.format(types=type_list, note=note or "(없음)")}])
            post = self._post_from(f"{i:02d}", data, data.get("type") if data.get("type") in BY_KEY else TYPES[0].key)
            post.extra.update({"detected": data.get("detected", ""), "uploads": [str(g) for g in group]})
            if use_upload_as_background:
                post.image = ImageAsset(path=str(up), source="local", author="작업자 제공")
            else:
                self.attach_image(post)
            posts.append(post)
        if start > 1:
            posts = self.load() + posts
        self.save(posts)
        return posts

    # ---------- 주제로 1세트 ----------
    def topic(self, topic: str, note: str = "", **_) -> list[Post]:
        from instagen.core.llm import LLM

        self.log(f"주제 게시물 작성 중: {topic}")
        type_list = ", ".join(f"{t.key}({t.name})" for t in TYPES)
        data = LLM(effort=settings.claude_effort_light).json(prompts.SYSTEM + self.copy_tone_hint(), prompts.TOPIC_USER.format(
            topic=topic, note=note or "(없음)", types=type_list))
        posts = self.load()
        post = self._post_from(f"{len(posts) + 1:02d}", data, data.get("type") if data.get("type") in BY_KEY else TYPES[0].key)
        post.extra["topic"] = topic
        self.attach_image(post)
        posts.append(post)
        self.save(posts)
        return posts

    # ---------- 공통 ----------
    def _post_from(self, pid: str, c: dict, type_key: str) -> Post:
        t = BY_KEY[type_key]
        return Post(id=pid, concept=self.name, headline=c["headline"], subline=c.get("subline", ""),
                    caption=self.no_question_ending(c["caption"]), category=t.key, hashtags=c.get("hashtags", []),
                    image_query=c.get("image_query") or t.image_keywords[0],
                    extra={"keyword": c.get("keyword", ""), "author": c.get("author", ""),
                           "form": c.get("form", ""), "quote_en": c.get("quote_en", ""),
                           "panel_query": c.get("panel_query", "")},
                    slides=self.slides_from(c))

    def copy_tone_hint(self) -> str:
        """동기부여 캐러셀은 '내용 카드'가 아니라 문장이 장마다 한 줄씩 이어진다."""
        hint = super().copy_tone_hint()
        n = int(self.account.options.get("slides", 1))
        if n > 1 and self.account.spec.layout in ("cinema", "split"):
            cut = hint.find("[카드뉴스 구성]")
            hint = hint[:cut].rstrip() if cut >= 0 else hint
            hint += (
                f"\n\n[캐러셀 구성] 이 게시물은 {n}장이다. 1장은 headline, 그 뒤 {n - 1}장은 문장이 한 줄씩 이어지는 "
                "카드로 JSON의 \"slides\" 배열에 넣는다. 각 카드: {\"title\": \"이어지는 한 줄 (16자 이내)\", \"body\": \"\", "
                "\"image_query\": \"이 장면 사진 영어 검색어\"}. 장을 넘길수록 감정이 쌓이고 마지막 장이 가장 세게 끝난다."
            )
        return hint

    def style_for(self, post: Post) -> StyleSpec:
        spec = self.account.spec
        if "layout" in (post.extra.get("style_override") or {}):
            return spec
        form = (post.extra or {}).get("form", "")
        if spec.layout in ("cinema", "split"):
            if form == "split" or (not form and BY_KEY.get(post.category, TYPES[0]).layout == "split"):
                return spec.merged(layout="split")
            if form in ("quote", "cinema") or (post.extra or {}).get("author"):
                return spec.merged(layout="cinema")
            if not self.account.options.get("vary_layout", True):
                return spec
            t = BY_KEY.get(post.category)
            return spec.merged(layout=t.layout if t and t.layout in ("cinema", "split") else spec.layout)
        t = BY_KEY.get(post.category)
        if t and self.account.options.get("vary_layout", True) and t.layout not in ("cinema", "split"):
            spec = spec.merged(layout=t.layout)
        return spec

    def label_for(self, post: Post) -> str:
        if post.category == "reel":
            return "REEL"
        t = BY_KEY.get(post.category)
        return t.label if t else post.category.upper()

    def attach_image(self, post: Post) -> None:
        self._attach_cover(post)
        if self.sample:
            return
        pq = (post.extra or {}).get("panel_query")
        if pq and (post.extra or {}).get("form") == "split":
            found = self._find(pq, int(post.id) + 3)
            if found:
                try:
                    post.extra["panel_image"] = asdict(download(found, self.dir / "images", f"{post.id}_panel"))
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")
        for n, sl in enumerate(post.slides, 2):
            if sl.image.path or not sl.image_query:
                continue
            found = self._find(sl.image_query, n)
            if found:
                try:
                    sl.image = download(found, self.dir / "images", f"{post.id}_{n}")
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")

    def _find(self, query: str, salt: int):
        for search in (stock.pexels, stock.unsplash, openverse.search, wikimedia.search):
            try:
                found = search(query, limit=5)
            except Exception as e:  # noqa: BLE001
                self.log(f"이미지 검색 실패: {e}")
                continue
            if found:
                return found[salt % len(found)]
        return None

    def _attach_cover(self, post: Post) -> None:
        """① assets/mindset/<type>/ 또는 assets/mindset/ (직접 넣은 사진·AI 이미지) ② Pexels ③ Unsplash ④ Wikimedia ⑤ 질감 배경"""
        seed = post.id + post.headline
        local = pick_from_pool(POOL / post.category, seed) or pick_from_pool(POOL, seed)
        if local:
            post.image = local
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        for search in (stock.pexels, stock.unsplash, openverse.search, wikimedia.search):
            try:
                found = search(post.image_query, limit=5)
            except Exception as e:  # noqa: BLE001
                self.log(f"이미지 검색 실패: {e}")
                continue
            if found:
                try:
                    post.image = download(found[int(post.id) % len(found)], self.dir / "images", post.id)
                    return
                except Exception as e:  # noqa: BLE001
                    self.log(f"다운로드 실패: {e}")
        post.image = ImageAsset(source="placeholder", query=post.image_query)

    def _recent(self) -> list[str]:
        """저장한 게시물 + 최근에 만든 후보 문장 전부 (겹치거나 비슷한 문장을 다시 쓰지 않게)."""
        out = [h for h in load_json(self.history_path)] if self.history_path.exists() else []
        for b in self.account.batches()[:30]:
            try:
                out += [p["headline"] for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        return list(dict.fromkeys(h.replace("\n", " ") for h in out if h))

    def after_export(self, posts: list[Post]) -> None:
        hist = load_json(self.history_path) if self.history_path.exists() else []
        save_json(self.history_path, (hist + [p.headline for p in posts])[-300:])
