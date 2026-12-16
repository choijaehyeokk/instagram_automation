"""컨셉: 자기계발/마인드셋 계정 (검정 톤 + 흑백 사진). Type별 후보를 만들고 작업자가 하루 5개를 고른다."""
from __future__ import annotations

import random
import re
from dataclasses import asdict
from pathlib import Path

from instagen.concepts.base import Concept

from instagen.concepts.mindset import prompts
from instagen.concepts.mindset.quotes import BY_TEXT, Quote, for_type
from instagen.concepts.mindset.post_types import BY_KEY, TYPES
from instagen.config import ROOT, settings
from instagen.core.images import DownloadBlocked, download, fingerprint, openverse, stock, wikimedia
from instagen.core.images.local import pick_from_pool
from instagen.core.models import ImageAsset, Post, load_json, load_posts, save_json
from instagen.core.template import StyleSpec

SAMPLES = ROOT / "instagen" / "samples"
# 글귀 검색어·Type 키워드로 다 못 찾을 때만 쓰는 분위기용 기본 검색어 (특정 인물·소재에 치우치지 않게)
FALLBACK_QUERIES = (
    "dark moody landscape", "empty road night", "silhouette window light", "mountain fog",
    "city night lights", "stormy sea", "sunrise horizon", "rain window",
)
POOL = ROOT / "assets" / "mindset"
SOURCES_DIR = POOL / "sources"     # 명언 출처(작품·인물)별로 직접 넣은 이미지: sources/<작품명 또는 인물명>/
QUOTE_SHARE = 1.0                  # 자동생성 후보 중 명언·명대사 비율 기본값 (유명인·영화·만화 대사 위주)


# 말랑한(위로·감성·에세이) 문장과 유치한 구호를 거르는 금지어. 상남자 톤이라 칼·링·전장·승부 같은 단어는 허용.
CRINGE_WORDS = (
    # 에겐 — 위로·공감·감성
    "괜찮아", "괜찮다", "힘내", "할 수 있어", "넌 특별", "토닥", "수고했", "쉬어가", "쉬어 가", "천천히 가", "자존감",
    "나를 사랑", "소확행", "힐링", "설렘", "추억", "그리움", "눈물", "별이", "별처럼", "빛나", "꽃", "따뜻", "다정",
    "것 같다", "보내 본다", "해 본다",
    # 유치한 구호
    "짐승", "괴물", "한계를 부", "레벨이", "미친 듯", "증명하라", "증명해라",
)


def is_clean(text: str) -> bool:
    t = text.replace("\n", " ")
    return not any(w in t for w in CRINGE_WORDS)


# 릴스 문장은 '포기하지 않는 남자' 주제만 — 돈 이야기는 뺀다
MONEY_WORDS = ("돈", "월급", "연봉", "통장", "잔고", "카드값", "재테크", "적금", "주식", "부자")


def reel_ok(line: str) -> bool:
    t = line.replace("\n", " ")
    return is_clean(t) and "포기하지 마" not in t and not any(w in t for w in MONEY_WORDS)


def story_plan(n: int) -> list[str]:
    """카드 n장에 맞는 이야기 흐름 (장마다 역할). 1장은 표지 문장."""
    if n <= 1:
        return ["표지 문장"]
    if n == 2:
        return ["표지 문장 (명언·핵심 한 줄)", "마무리: 표지 문장을 받아 오늘의 결의로 닫는다"]
    if n == 3:
        return ["표지 문장 (명언·핵심 한 줄)", "이야기: 이 말이 나온 장면, 또는 지금 너의 현실",
                "마무리: 그래서 오늘 무엇을 할지, 단정·명령으로 닫는다"]
    middle = n - 3   # 표지·마무리 직전(전환)·마무리를 뺀 나머지
    story = max(1, (middle + 1) // 2)
    now = max(0, middle - story)
    roles = ["표지 문장 (명언·핵심 한 줄)"]
    roles += [f"이야기 {i}/{story}: 이 말이 나온 장면·상황을 차례로 (명언은 맥락의 사실만, 자체 문장은 그 문장이 가리키는 구체적 상황. 앞 장을 이어받아)" for i in range(1, story + 1)]
    roles += [f"지금 너 {i}/{now}: 그 이야기를 지금 읽는 사람의 핑계·현실에 붙인다" for i in range(1, now + 1)]
    roles += ["전환: 그래서 무엇이 달라져야 하는지 한 줄로 못 박는다",
              "마무리: 결의·선언·명령으로 이야기를 닫는다 (질문 금지)"]
    return roles


ASKING = re.compile(r"(\?\s*$)|넌 어떤|너는 어떤|당신은 어떤|너라면|너는\s*$|넌\s*$")


def finish_slides(slides: list, closing: str = "") -> list:
    """마지막 장이 질문·'넌 어떤가'로 끝나면 closing(단정형 한 줄)으로 바꾼다. closing도 없으면 그 장을 뺀다."""
    if not slides:
        return slides
    last = slides[-1]
    if not ASKING.search((last.title or last.body or "").strip()):
        return slides
    closing = (closing or "").strip()
    if closing and not ASKING.search(closing) and is_clean(closing):
        last.title, last.body = closing, ""
        return slides
    return slides[:-1]


def pick_lines(data: dict, n: int) -> list[str]:
    """릴스 문장 후보 → 금지어·자체 채점(임팩트·이해·오글)으로 걸러 좋은 순으로 n개. 원래 순서(흐름)는 유지."""
    cands = data.get("candidates")
    if not cands:  # 예전 형식 {"lines": [...]}
        return [str(x).strip() for x in data.get("lines", []) if str(x).strip() and reel_ok(str(x))]
    scored = []
    for i, c in enumerate(cands):
        if isinstance(c, str):
            c = {"line": c}
        line = str(c.get("line", "")).strip()
        if not line or not reel_ok(line) or max(len(x) for x in line.split("\n")) > 20:
            continue
        imp, clr, cri = (float(c.get(k, d) or d) for k, d in (("impact", 3), ("clear", 3), ("cringe", 3)))
        if cri >= 4 or clr <= 2:
            continue
        scored.append((imp + clr - cri, i, line))
    best = sorted(scored, key=lambda x: -x[0])[:n]
    return [line for _, _, line in sorted(best, key=lambda x: x[1])]


class MindsetConcept(Concept):
    name = "mindset"
    description = "자기계발/마인드셋 계정: Type별 후보 생성 → 하루 5개 선택 → 흑백 카드"

    @property
    def history_path(self) -> Path:
        return self.account.dir / "history.json"

    # ---------- 자동 생성 ----------
    def auto(self, per_type: int | None = None, types: list[str] | str | None = None,
             total: int | None = None, **_) -> list[Post]:
        """total: 만들 후보 전체 개수 (Type들에 고르게 나눔). 없으면 Type당 per_type개."""
        o = self.account.options
        per_type = per_type or o.get("per_type", 3)
        total = int(total or o.get("total") or 0)
        types = types if types is not None else o.get("types") or []
        if isinstance(types, str):
            types = [t.strip() for t in types.split(",") if t.strip()]
        chosen = [BY_KEY[k] for k in types if k in BY_KEY] or TYPES
        from instagen.core.storage import today_kst

        from instagen.core import posted

        posted.sync_instagram(self.account, self.log)
        rnd = random.Random(f"{today_kst()}-{len(self._recent())}")  # 실패 후 다시 눌러도 같은 요청 → 저장된 응답 재사용
        if total:
            if total < len(chosen):  # Type보다 적게 만들면 그날그날 다른 Type을 고름
                chosen = sorted(rnd.sample(chosen, total), key=lambda t: TYPES.index(t))
            quota = {t.key: total // len(chosen) + (1 if i < total % len(chosen) else 0) for i, t in enumerate(chosen)}
        else:
            quota = {t.key: per_type for t in chosen}
            total = per_type * len(chosen)
        if self.sample:
            posts, _ = load_posts(SAMPLES / "mindset_candidates.json")
            posts = posts[:total]
        else:
            from instagen.core.llm import LLM

            recent = self._recent()
            picked = self.pick_quotes(chosen, quota, recent, rnd)
            assigned = {f"Q{i}": q for i, q in enumerate((q for k in quota for q in picked.get(k, [])), 1)}
            ids = {q.key: qid for qid, q in assigned.items()}
            blocks = []
            for t in chosen:
                mine = picked.get(t.key, [])
                qtext = prompts.QUOTE_BLOCK.format(
                    m=len(mine), rest=quota[t.key] - len(mine),
                    items="\n".join(f"- {ids[q.key]}: {q.ko!r} — {q.credit()}"
                                    + (f" / 원문: {q.en}" if q.en else "")
                                    + (f" / 맥락: {q.ctx}" if q.ctx else "") for q in mine)) if mine else ""
                blocks.append(prompts.TYPE_BLOCK.format(
                    k=quota[t.key], key=t.key, name=t.name, label=t.label, mood=t.mood, keywords=", ".join(t.image_keywords),
                    form="split (반전형)" if t.layout == "split" else "cinema (직격형)", quotes=qtext))
            if assigned:
                self.log(f"명언·명대사 {len(assigned)}개 포함: " + ", ".join(q.credit() for q in assigned.values()))
            self.log(f"후보 {total}개를 한 번에 작성 중… (Type {len(chosen)}개, API 1회)")
            data = LLM(light=True).json(
                prompts.SYSTEM + self.copy_tone_hint(), prompts.USER_ALL.format(
                    n=total, types="\n\n".join(blocks),
                    recent="\n".join(f"- {r}" for r in recent[-80:]) or "- (없음)"),
                max_tokens=32000)
            keys = [t.key for t in chosen]
            own_left = {k: quota[k] - len(picked.get(k, [])) for k in keys}   # Type별로 허용된 자체 문장 수
            counts: dict[str, int] = {}
            posts = []
            for i, c in enumerate(data.get("candidates") or []):
                key = c.get("type") if c.get("type") in keys else keys[i % len(keys)]
                c = self.apply_quote(c, assigned)
                if c is None or (c.get("quote_ref") and any(p.extra.get("quote_ref") == c["quote_ref"] for p in posts)):
                    continue
                if c.get("quote_ref"):
                    key = next((k for k, qs in picked.items() if any(q.key == c["quote_ref"] for q in qs)), key)
                elif own_left.get(key, 0) <= 0:
                    # 명언 자리에 AI가 자기 문장을 써 넣은 경우: 명언 비율을 지키기 위해 뺀다
                    self.log(f"명언 자리라 뺀 자체 문장: {str(c.get('headline', '')).replace(chr(10), ' ')}")
                    continue
                elif not reel_ok(str(c.get("headline", ""))):
                    self.log(f"말랑한 표현이 있어 뺀 문장: {str(c.get('headline', '')).replace(chr(10), ' ')}")
                    continue
                if counts.get(key, 0) >= quota[key] or len(posts) >= total:
                    continue
                if not c.get("quote_ref"):
                    own_left[key] -= 1
                counts[key] = counts.get(key, 0) + 1
                posts.append(self._post_from(f"{len(posts) + 1:02d}", c, key))
            # AI가 빼먹은 지정 명언도 후보에 넣는다 (캡션은 라이브러리 맥락으로)
            used = {p.extra.get("quote_ref") for p in posts}
            for k, qs in picked.items():
                for q in qs:
                    if q.key in used or len(posts) >= total:
                        continue
                    self.log(f"AI가 빼먹은 명언을 직접 넣음: {q.credit()}")
                    c = self.apply_quote({"quote_id": "Q", "caption": self.fallback_caption(q),
                                          "hashtags": ["#자기계발", "#마인드셋", "#명대사", "#동기부여", "#BECOMING"]}, {"Q": q})
                    counts[k] = counts.get(k, 0) + 1
                    posts.append(self._post_from(f"{len(posts) + 1:02d}", c, k))
            posts = self.drop_similar(posts, recent)
            from instagen.core import posted

            hist = posted.history(self.account, sync=False)
            posts = posted.rank_by_novelty(posts, lambda p: p.headline, hist, self.log)  # 비슷한 건 후보 목록 뒤로
            for i, p in enumerate(posts, 1):
                p.id = f"{i:02d}"
        for p in posts:
            self.attach_image(p)
        self.save(posts)
        return posts

    # ---------- 명언 · 명대사 ----------
    def pick_quotes(self, chosen, quota: dict[str, int], recent: list[str], rnd: random.Random) -> dict[str, list[Quote]]:
        """후보 중 quote_share 비율만큼 라이브러리 명언·명대사를 Type별로 골라 둔다 (최근에 쓴 문장은 빼고)."""
        o = self.account.options
        share = float(o.get("quote_share", QUOTE_SHARE))
        kinds = o.get("quote_kinds") or None
        want = round(sum(quota.values()) * max(0.0, min(1.0, share)))
        if want <= 0:
            return {}
        seen = {r.replace(" ", "") for r in recent}
        pools = {}
        for t in chosen:
            pool = [q for q in for_type(t.key, kinds) if q.key.replace(" ", "") not in seen]
            rnd.shuffle(pool)
            # 영화·드라마 대사와 인물 명언이 고르게 섞이도록 종류를 번갈아 놓는다
            by_kind: dict[str, list[Quote]] = {}
            for q in pool:
                by_kind.setdefault("line" if q.is_line else "word", []).append(q)
            mixed = [q for pair in __import__("itertools").zip_longest(*by_kind.values()) for q in pair if q]
            pools[t.key] = mixed
        out: dict[str, list[Quote]] = {}
        used: set[str] = set()
        keys = [t.key for t in chosen]
        rnd.shuffle(keys)
        while want > 0:
            moved = False
            for k in keys:
                if want <= 0:
                    break
                if len(out.get(k, [])) >= quota[k]:
                    continue
                pool = [q for q in pools[k] if q.key not in used]
                if not pool:
                    continue
                q = pool[0]
                used.add(q.key)
                out.setdefault(k, []).append(q)
                want -= 1
                moved = True
            if not moved:
                break
        return out

    @staticmethod
    def fallback_caption(q: Quote) -> str:
        """AI 캡션이 없을 때: 라이브러리 맥락 + 짧은 명령."""
        ctx = q.ctx.rstrip(".") + "." if q.ctx else ""
        return "\n\n".join(x for x in (ctx, "말로 하는 각오는 공짜다.\n움직인 놈만 증명한다.", "오늘 미룬 일 하나, 자기 전에 끝내라.") if x)

    def apply_quote(self, c: dict, assigned: dict[str, Quote]) -> dict | None:
        """명언형 후보는 라이브러리 문장·출처로 덮어쓴다. 라이브러리에 없는 '명언'(AI가 지어낸 인용)은 뺀다."""
        q = assigned.get(str(c.get("quote_id") or "").strip()) or BY_TEXT.get(str(c.get("headline", "")).replace("\n", " ").strip())
        if q is None:
            if c.get("author") or c.get("form") == "quote":
                self.log(f"출처를 확인할 수 없는 인용이라 뺀 문장: {str(c.get('headline', '')).replace(chr(10), ' ')}")
                return None
            return c
        c = dict(c, headline=q.ko, author=q.credit(), quote_en=q.en, form="quote", quote_ref=q.key,
                 quote_kind=q.kind, panel_query="", image_query=q.scene or c.get("image_query", ""))
        src = q.source_line()
        cap = str(c.get("caption", "")).rstrip()
        if src and src not in cap:
            c["caption"] = f"{cap}\n\n{src}" if cap else src
        return c

    # ---------- 문장 릴스 (검은 배경 + 한글 문장 1장짜리 게시물 N개) ----------
    def reel_set(self, n: int = 10, theme: str = "") -> list[Post]:
        """검은 배경 가운데에 한글 문장 하나만 들어간 1장짜리 게시물을 n개 만든다 (각각 따로 릴스 1개)."""
        if self.sample:
            data = load_json(SAMPLES / "mindset_reel.json")
        else:
            from instagen.core.llm import LLM

            self.log(f"문장 {n}개 작성 중…")
            self.log(f"문장 후보 {n + 6}개를 쓰고 그중 좋은 {n}개만 고르는 중… (API 1회)")
            data = LLM(light=True).json(prompts.REEL_SYSTEM, prompts.REEL_USER.format(
                n=n, theme=theme or "(자유)", recent="\n".join(f"- {r}" for r in self._recent()[-60:]) or "- (없음)"))
        lines = pick_lines(data, n)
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

        llm = LLM(light=True)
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
        data = LLM(light=True).json(prompts.SYSTEM + self.copy_tone_hint(), prompts.TOPIC_USER.format(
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
                           "panel_query": c.get("panel_query", ""),
                           **({"quote_ref": c["quote_ref"], "quote_kind": c.get("quote_kind", "")} if c.get("quote_ref") else {})},
                    slides=finish_slides(self.slides_from(c), str(c.get("closing", ""))))

    def copy_tone_hint(self) -> str:
        """동기부여 캐러셀은 '내용 카드'가 아니라 문장이 장마다 한 줄씩 이어진다."""
        hint = super().copy_tone_hint()
        if self.account.spec.copy_tone.strip():
            hint += ("\n\n[우선순위] 위 스타일 샘플은 줄 길이·구성만 참고한다. 말투는 맨 위의 상남자 규칙이 우선이다. "
                     "샘플에 위로·감성·에세이 말투가 있으면 그 말투는 따르지 않는다.")
        n = int(self.account.options.get("slides", 1))
        if n > 1 and self.account.spec.layout in ("cinema", "split"):
            cut = hint.find("[카드뉴스 구성]")
            hint = hint[:cut].rstrip() if cut >= 0 else hint
            roles = "\n".join(f"  {i}장: {r}" for i, r in enumerate(story_plan(n), 1))
            hint += (
                f"\n\n[캐러셀 구성 — {n}장짜리 한 편의 이야기] 1장은 headline, 그 뒤 {n - 1}장은 JSON의 \"slides\" 배열에 넣는다 "
                f"(slides 배열 길이 = 정확히 {n - 1}).\n"
                "먼저 이 장수에 맞는 이야기 흐름을 잡고 쓴다. 장마다 역할:\n"
                f"{roles}\n"
                "규칙:\n"
                "- 1장부터 마지막 장까지 이어서 읽으면 한 편의 글이 된다. 앞 장의 말을 받아서 다음 장이 시작된다 (뜬금없는 새 이야기 금지).\n"
                "- 명언형이면 그 말이 나온 이야기(맥락)로 시작해서, 지금 읽는 사람의 현실로 넘어오고, 결의로 끝난다.\n"
                "- 마지막 장은 이야기를 닫는 한 방이다: 단정·선언·명령으로 끝낸다. 여운만 남기고 흐지부지 끝내지 않는다.\n"
                "- 마지막 장은 절대 질문으로 끝내지 않는다. \"넌 어떤가\", \"너는?\", \"너라면?\", \"~할 거냐?\" 같은 문장 금지.\n"
                "- 각 카드: {\"title\": \"한두 줄, 줄바꿈 \\n, 한 줄 16자 이내\", \"body\": \"\", \"image_query\": \"이 장면 사진 영어 검색어\"}\n"
                "- 전부 상남자 말투. 캡션 본문도 같은 흐름으로 쓰고 단정형으로 끝낸다.\n"
                "- JSON에 \"closing\": \"마지막 장을 대신할 수 있는 단정형 한 줄 (질문 금지)\" 도 함께 넣는다."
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
            got = self._hunt(post, pq, f"{post.id}_panel", int(post.id) + 3 if post.id.isdigit() else 3)
            if got:
                post.extra["panel_image"] = asdict(got)
        for n, sl in enumerate(post.slides, 2):
            if sl.image.path or not sl.image_query:
                continue
            got = self._hunt(post, sl.image_query, f"{post.id}_{n}", n)
            if got:
                sl.image = got

    # ---------- 사진 찾기: 글귀 느낌에 맞는 사진을 어떻게든 넣는다 ----------
    SOURCES = ("pexels", "pixabay", "unsplash", "openverse", "wikimedia")

    def _queries(self, post: Post | None, query: str) -> list[str]:
        t = BY_KEY.get(post.category) if post else None
        qs = []
        for q in (x.strip() for x in query.split("|") if x.strip()):
            qs.append(q)                           # 글귀에 맞춘 검색어 그대로
            words = q.split()
            if len(words) > 2:
                qs.append(" ".join(words[:2]))     # 너무 구체적이라 결과가 없으면 앞 두 단어로
        qs += list(t.image_keywords if t else ())
        qs += list(FALLBACK_QUERIES)
        return list(dict.fromkeys(qs))

    @property
    def _used_path(self) -> Path:
        return self.account.dir / "used_images.json"

    def _used(self) -> set[str]:
        if not hasattr(self, "_used_cache"):
            self._used_cache = set(load_json(self._used_path)) if self._used_path.exists() else set()
        return self._used_cache

    def _mark_used(self, asset: ImageAsset) -> None:
        used = self._used()
        used.add(asset.url or asset.path)
        save_json(self._used_path, sorted(used)[-3000:])

    def _hunt(self, post: Post | None, query: str, name: str, salt: int = 0) -> ImageAsset | None:
        """글귀 검색어 → 짧게 줄인 검색어 → Type 키워드 → 분위기 기본 검색어 순서로, 모든 무료 사진 소스를 돌며 찾는다.
        다 막히면 예전에 받아둔 사진 보관함에서 고른다."""
        used = self._used()
        if not hasattr(self, "_warned"):
            self._warned: set[str] = set()
        search = {"pexels": stock.pexels, "pixabay": stock.pixabay, "unsplash": stock.unsplash,
                  "openverse": openverse.search, "wikimedia": wikimedia.search}
        for q in self._queries(post, query):
            for src in self.SOURCES:
                try:
                    found = [f for f in search[src](q, limit=6) if f.url not in used]
                except Exception as e:  # noqa: BLE001
                    self.log(f"사진 검색 건너뜀: {e}")
                    continue
                for k in range(len(found)):
                    cand = found[(salt + k) % len(found)]
                    try:
                        got = download(cand, self.dir / "images", name)
                    except DownloadBlocked as e:
                        if str(e) not in self._warned:
                            self._warned.add(str(e))
                            self.log(f"사진 다운로드 건너뜀: {e}")
                        continue
                    except Exception as e:  # noqa: BLE001
                        self.log(f"다운로드 실패: {str(e)[:80]}")
                        continue
                    self._mark_used(got)
                    self._keep_in_library(got)
                    return got
        lib = self._from_library(name + (post.headline if post else ""))
        if lib:
            self.log(f"{name}: 새 사진을 못 찾아 사진 보관함에 있던 사진을 썼습니다.")
            return lib
        self.log(f"⚠️ {name}: 사진을 찾지 못했습니다. .env에 PEXELS_API_KEY 또는 PIXABAY_API_KEY(무료)를 넣거나 "
                 "assets/mindset/ 폴더에 사진을 넣어두면 항상 사진이 들어갑니다.")
        return None

    @property
    def _library(self) -> Path:
        return self.account.dir / "image_library"

    def _keep_in_library(self, asset: ImageAsset) -> None:
        import json as _json
        import shutil as _sh

        try:
            self._library.mkdir(parents=True, exist_ok=True)
            src = Path(asset.path)
            dst = self._library / f"{fingerprint(asset.url or asset.path)}{src.suffix}"
            if not dst.exists():
                _sh.copy(src, dst)
                dst.with_suffix(".json").write_text(_json.dumps(asdict(asset), ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    def _from_library(self, seed: str) -> ImageAsset | None:
        import json as _json

        if not self._library.exists():
            return None
        files = sorted(p for p in self._library.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        if not files:
            return None
        p = random.Random(seed).choice(files)
        meta = p.with_suffix(".json")
        info = _json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
        info.update(path=str(p))
        return ImageAsset(**{k: v for k, v in info.items() if k in ImageAsset.__dataclass_fields__})

    def _source_image(self, post: Post, q: Quote) -> ImageAsset | None:
        """명언·명대사 게시물: 말한 사람·작품에 맞는 사진.
        ① assets/mindset/sources/<작품명 또는 인물명>/ 에 직접 넣은 이미지 (공식 스틸 등, 게시 책임은 작업자)
        ② 실존 인물: 위키백과 대표 사진 → Commons 검색 (퍼블릭 도메인·CC 라이선스만, 출처 자동 표기)
        ③ 영화·드라마·만화: 스틸컷은 저작권 때문에 받지 않고, 작품에 맞는 장면을 무료 스톡에서 (_hunt)"""
        seed = post.id + post.headline
        local = pick_from_pool(SOURCES_DIR / q.folder, seed)
        if local:
            local.author = local.author or "작업자 제공"
            return local
        if self.sample or q.is_line:
            return None
        cands: list[ImageAsset] = []
        if q.wiki:
            try:
                got = wikimedia.entity_image(q.wiki)
                if got:
                    cands.append(got)
            except Exception as e:  # noqa: BLE001
                self.log(f"인물 사진 검색 건너뜀: {e}")
        for query in (x.strip() for x in q.photo.split("|") if x.strip()):
            try:
                cands += wikimedia.search(query, limit=3)
            except Exception as e:  # noqa: BLE001
                self.log(f"사진 검색 건너뜀: {e}")
                break
        for cand in cands:
            try:
                got = download(cand, self.dir / "images", post.id)
            except Exception as e:  # noqa: BLE001
                self.log(f"다운로드 실패: {str(e)[:80]}")
                continue
            got.query = got.query or q.by
            return got
        return None

    def _attach_cover(self, post: Post) -> None:
        """명언형: 출처에 맞는 사진 먼저 (_source_image).
        그 외: ① assets/mindset/<type>/ 또는 assets/mindset/ (직접 넣은 사진) ② 무료 사진 소스 전부 ③ 사진 보관함 ④ 질감 배경"""
        seed = post.id + post.headline
        q = BY_TEXT.get(str((post.extra or {}).get("quote_ref", "")))
        if q:
            got = self._source_image(post, q)
            if got:
                post.image = got
                post.extra["source_photo"] = True     # 인물·작품 사진: 얼굴이 가리지 않게 문장을 아래쪽에
                return
            if q.scene:
                post.image_query = q.scene      # 작품·인물에 맞는 장면 (예: 록키 → 복싱 링)
        local = None if q else pick_from_pool(POOL / post.category, seed) or pick_from_pool(POOL, seed)
        if local:
            post.image = local
            return
        if self.sample:
            post.image = ImageAsset(source="placeholder")
            return
        got = self._hunt(post, post.image_query, post.id, int(post.id) if post.id.isdigit() else 0)
        post.image = got or ImageAsset(source="placeholder", query=post.image_query)

    def _recent(self) -> list[str]:
        """저장한 게시물 + 최근에 만든 후보 문장 전부 (겹치거나 비슷한 문장을 다시 쓰지 않게)."""
        from instagen.core import posted

        out = [h for h in load_json(self.history_path)] if self.history_path.exists() else []
        out += posted.history(self.account, sync=False)   # 인스타그램에 이미 올린 것
        for b in self.account.batches()[:30]:
            try:
                out += [p["headline"] for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        return list(dict.fromkeys(h.replace("\n", " ") for h in out if h))

    def after_export(self, posts: list[Post]) -> None:
        hist = load_json(self.history_path) if self.history_path.exists() else []
        save_json(self.history_path, (hist + [p.headline for p in posts])[-300:])
