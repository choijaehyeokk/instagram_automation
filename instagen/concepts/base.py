"""컨셉 플러그인 인터페이스.

계정(Account) 하나는 컨셉 하나를 쓴다. 컨셉은 '무엇을 쓸지'(수집·글 작성·이미지 확보)를 담당하고,
'어떻게 보일지'는 계정의 StyleSpec + core/template.py가 담당한다. (생성 ↔ 렌더링 분리)

새 컨셉 추가 방법:
  1. instagen/concepts/<이름>/ 폴더에 Concept를 상속한 클래스를 작성
     - auto(): 자동 생성 (스스로 소재를 찾아 글/이미지 작성)
     - manual(uploads): 수동 생성 (작업자가 올린 이미지·캡쳐를 읽어 우리 템플릿으로 재작성)
  2. instagen/concepts/__init__.py 의 REGISTRY에 등록
  3. instagen/accounts.py 의 CONCEPTS에 이름 추가
"""
from __future__ import annotations

import re

import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from instagen.core.models import Post, load_posts, save_posts
from instagen.core.storage import today_kst
from instagen.core.template import StyleSpec, render_card, render_slide

if TYPE_CHECKING:
    from instagen.accounts import Account


class Concept(ABC):
    name: str = ""
    description: str = ""
    has_reel: bool = True   # False면 이미지만 (릴스 영상을 만들지 않음)

    def __init__(self, account: "Account", batch_dir: Path | None = None, sample: bool = False, log=print):
        self.account = account
        self.sample = sample
        self.log = log
        self.dir: Path = batch_dir or account.new_batch_dir("auto")
        from instagen.core.llm import set_cache_dir

        set_cache_dir(account.dir)  # 받은 API 응답은 바로 남김 → 실패 후 다시 실행해도 같은 요청은 재과금 없음

    # ---------- 생성 ----------
    @abstractmethod
    def auto(self, **opts) -> list[Post]:
        """자동 생성 → posts.json"""

    @abstractmethod
    def manual(self, uploads: list[Path], use_upload_as_background: bool = False, note: str = "", **opts) -> list[Post]:
        """수동 생성: 올린 이미지/캡쳐 → 우리 템플릿 게시물 → posts.json"""

    # ---------- 스타일 ----------
    def style_for(self, post: Post) -> StyleSpec:
        return self.account.spec

    def label_for(self, post: Post) -> str:
        return ""

    @staticmethod
    def _printable(post: Post) -> Post:
        """카드에 찍히는 글자의 한자(美·中·與 …)를 한글로 — 카드 글꼴에 한자가 없어 □로 깨진다."""
        from dataclasses import replace

        from instagen.core.growth import hanja_to_hangul as h

        slides = [replace(sl, title=h(sl.title), body=h(sl.body)) for sl in post.slides]
        return replace(post, headline=h(post.headline), subline=h(post.subline), slides=slides)

    def caption_text(self, post: Post) -> str:
        """올릴 캡션 전체. 계정 설정 share_line을 켠 계정만 공유·댓글 한 줄을 넣는다 (기본은 넣지 않음)."""
        from instagen.core.growth import share_line

        on = bool(self.account.options.get("share_line", False))
        return post.full_caption(share=share_line(self.account.concept, post.id, on))

    def copy_tone_hint(self, slides: bool = True) -> str:
        """시스템 프롬프트 뒤에 붙는 계정별 지침: 레퍼런스 톤 + 작성 언어 + 카드뉴스 장수."""
        parts = []
        tone = self.account.spec.copy_tone.strip()
        if tone:
            parts.append(f"[이 계정의 글 스타일 예시/톤 — 이 구성과 말투를 최대한 따라서]\n{tone}")
        lang = self.account.options.get("language", "한국어")
        if lang and lang != "한국어":
            parts.append(f"[작성 언어] 이미지 속 문장, 슬라이드, 본문, 해시태그를 모두 {lang}로 작성한다. "
                         "(지침이 한국어로 쓰여 있어도 결과물은 이 언어로)")
        n = int(self.account.options.get("slides", 1))
        if slides and n > 1:
            parts.append(
                f"[카드뉴스 구성] 이 게시물은 카드뉴스 {n}장 세트다. 1장은 표지(headline/subline), "
                f"그 뒤 내용 카드를 정확히 {n - 1}장, JSON의 \"slides\" 배열로 함께 출력한다. "
                f"(slides 배열 길이 = {n - 1}, 더 적거나 많으면 안 된다)\n"
                "각 카드: {\"title\": \"카드 제목 8~22자\", \"body\": \"카드 내용 60~150자, 2~4문장\", "
                "\"image_query\": \"이 카드 배경 사진 영어 검색어\"}\n"
                "표지는 3초 안에 눈길을 끄는 후킹 문장, 내용 카드는 한 장에 한 포인트씩 흐름 있게, "
                "마지막 카드는 핵심 정리(질문으로 끝내지 않는다). 캡션 본문은 카드 내용을 확장해 설명한다."
            )
        return ("\n\n" + "\n\n".join(parts)) if parts else ""

    @staticmethod
    def no_question_ending(caption: str) -> str:
        """본문이 질문·참여 유도 문장(의견? 공유해볼까요? 댓글로…)으로 끝나면 그 줄을 빼고,
        저장·팔로우 유도 문구(다시 보려면 저장, 저장해두세요, 팔로우…)는 어디에 있든 뺀다."""
        cta = re.compile(r"저장해|다시 보려면|저장\s*[.!]?\s*$|팔로우")
        lines = [ln for ln in (caption or "").rstrip().split("\n") if not cta.search(ln.strip())]
        tags = []
        while lines and (not lines[-1].strip() or lines[-1].strip().startswith("#")):
            ln = lines.pop()
            if ln.strip():
                tags.insert(0, ln)
        pat = re.compile(r"(\?\s*[💬🙋👇🤔]*\s*$)|공유해|댓글|의견을|생각은|어떻게 생각|느낀 ?점|알려주세요|남겨주세요")
        while lines:
            last = lines[-1].strip()
            if not last or pat.search(last):
                lines.pop()
                continue
            break
        body = "\n".join(lines).rstrip()
        return (body + ("\n\n" + "\n".join(tags) if tags else "")).strip()

    @staticmethod
    def _norm(s: str) -> str:
        return re.sub(r"[^0-9a-zA-Z가-힣]", "", s or "").lower()

    def _is_similar(self, k: str, seen: list[str], threshold: float) -> bool:
        from difflib import SequenceMatcher

        if not k:
            return False
        for s in seen:
            if k == s or (min(len(k), len(s)) >= 6 and (k in s or s in k)):
                return True
            if len(k) >= 6 and SequenceMatcher(None, k, s).ratio() >= threshold:
                return True
        return False

    def drop_similar_text(self, texts: list[str], recent: list[str], threshold: float = 0.72) -> list[str]:
        """이전에 만든 것과 같거나 너무 비슷한 문장을 뺀다 (서로 비슷한 것도 하나만 남김)."""
        seen = [self._norm(r) for r in recent if r]
        out = []
        for t in texts:
            k = self._norm(t)
            if self._is_similar(k, seen, threshold):
                continue
            seen.append(k)
            out.append(t)
        if len(out) < len(texts):
            self.log(f"이전 게시물과 겹치거나 비슷한 {len(texts) - len(out)}개를 뺐습니다.")
        return out

    def drop_similar(self, posts: list[Post], recent: list[str], key=None, threshold: float = 0.72,
                     start: int = 1) -> list[Post]:
        key = key or (lambda p: p.headline)
        keep = set(self.drop_similar_text([key(p) for p in posts], recent, threshold))
        out = []
        for p in posts:
            if key(p) in keep:
                keep.discard(key(p))
                p.id = f"{start + len(out):02d}"
                out.append(p)
        return out

    def slides_from(self, data: dict) -> list:
        from instagen.core.models import Slide

        limit = max(0, int(self.account.options.get("slides", 1)) - 1)
        out = []
        for x in data.get("slides") or []:
            if isinstance(x, dict) and (x.get("title") or x.get("body")):
                out.append(Slide(title=str(x.get("title", "")), body=str(x.get("body", "")),
                                 image_query=str(x.get("image_query", ""))))
        if limit and len(out) < limit:
            self.log(f"⚠️ 내용 카드가 {len(out)}장만 나왔습니다 (설정 {limit}장).")
        return out[:limit]

    def topic(self, topic: str, note: str = "", **opts) -> list[Post]:
        """주제 하나로 카드뉴스 1세트 생성."""
        raise NotImplementedError

    # ---------- 저장 / 렌더링 ----------
    @property
    def posts_path(self) -> Path:
        return self.dir / "posts.json"

    def load(self) -> list[Post]:
        return load_posts(self.posts_path)[0] if self.posts_path.exists() else []

    def save(self, posts: list[Post]) -> None:
        save_posts(self.posts_path, posts, {"date": today_kst(), "concept": self.name, "account": self.account.id})

    def card_path(self, post: Post, n: int = 1) -> Path:
        """n=1 표지, n>=2 내용 카드"""
        return self.dir / "cards" / (f"{post.id}.png" if n == 1 else f"{post.id}_{n}.png")

    def card_paths(self, post: Post) -> list[Path]:
        return [self.card_path(post, n) for n in range(1, post.slide_count + 1)]

    def render_one(self, post: Post, index: int = 0, total: int = 0) -> Path:
        style = self.style_for(post)
        post = self._printable(post)
        out = render_card(post, style, self.card_path(post), brand=self.account.handle,
                          index=index, total=total, date=today_kst(), label=self.label_for(post))
        for n, slide in enumerate(post.slides, 2):
            render_slide(post, slide, n, style, self.card_path(post, n), brand=self.account.handle)
        for old in (self.dir / "cards").glob(f"{post.id}_*.png"):  # 슬라이드 수가 줄었으면 정리
            try:
                if int(old.stem.split("_")[-1]) > post.slide_count:
                    old.unlink()
            except ValueError:
                pass
        (self.dir / "cards" / f"{post.id}_caption.txt").write_text(self.caption_text(post), encoding="utf-8")
        return out

    def render(self, only: set[str] | None = None, **_) -> list[Path]:
        posts = self.load()
        outs = []
        for i, p in enumerate(posts, 1):
            if only and p.id not in only:
                continue
            outs.append(self.render_one(p, i, len(posts)))
        return outs

    def reel_path(self, post: Post) -> Path:
        return self.dir / "cards" / f"{post.id}_reel.mp4"

    def make_reel(self, post: Post) -> Path:
        """카드뉴스 세트 → 릴스용 세로 영상 (1080x1920 mp4)."""
        from instagen.core.reels import make_reel

        from instagen.core.reels import VERSION

        if not all(x.exists() for x in self.card_paths(post)):
            self.render_one(post)
        out = make_reel(self.card_paths(post), self.reel_path(post), durs=self.reel_durations(post))
        out.with_suffix(".ver").write_text(VERSION)
        return out

    @staticmethod
    def reel_durations(post: Post) -> list[float] | None:
        """표지 3초, 내용 카드는 글자 양만큼(3~5.5초). 짧은 카드에서 멈춰 있는 시간을 줄인다."""
        if not post.slides:
            return None
        body = [min(5.5, max(3.0, 1.8 + len(f"{sl.title}{sl.body}") / 30)) for sl in post.slides]
        return [3.0] + [round(x, 1) for x in body]

    def reel_version(self) -> str:
        from instagen.core.reels import VERSION

        return VERSION

    def reel_fresh(self, post: Post) -> bool:
        """릴스가 지금 카드·현재 릴스 설정으로 만들어졌는지 (아니면 다시 만든다)."""
        rp = self.reel_path(post)
        ver = rp.with_suffix(".ver")
        cards = [x for x in self.card_paths(post) if x.exists()]
        return (rp.exists() and ver.exists() and ver.read_text().strip() == self.reel_version()
                and (not cards or rp.stat().st_mtime >= max(x.stat().st_mtime for x in cards)))

    def reels_zip(self, ids: list[str] | None = None, log=print) -> Path:
        """배치의 릴스를 (필요하면 다시 만들어) ZIP 하나로. 카드 PNG만 쓰므로 API 비용 없음."""
        import zipfile

        posts = [p for p in self.load() if (not ids or p.id in ids) and self.has_reel]
        out = self.dir / f"reels_{self.dir.name}.zip"
        with zipfile.ZipFile(out, "w") as z:
            for p in posts:
                if not self.reel_fresh(p):
                    log(f"{p.id} 릴스 만드는 중…")
                    self.make_reel(p)
                z.write(self.reel_path(p), f"{p.id}_reel.mp4")
                z.writestr(f"{p.id}_caption.txt", self.caption_text(p))
        return out

    def export(self, ids: list[str], reels: bool = False) -> Path:
        """고른 게시물을 saved/<배치>/<순서>/1.png ... N.png + caption.txt 로 확정 저장 (카드뉴스 1세트 = 폴더 1개)."""
        posts = {p.id: p for p in self.load()}
        dest = self.account.saved_dir / self.dir.name
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        chosen = []
        for order, pid in enumerate(ids, 1):
            p = posts[pid]
            if not all(x.exists() for x in self.card_paths(p)):
                self.render_one(p)
            sub = dest / f"{order:02d}"
            sub.mkdir()
            for n, src in enumerate(self.card_paths(p), 1):
                shutil.copy(src, sub / f"{n}.png")
            (sub / "caption.txt").write_text(self.caption_text(p), encoding="utf-8")
            if reels and self.has_reel:
                rp = self.reel_path(p)
                if not self.reel_fresh(p):
                    self.make_reel(p)
                shutil.copy(rp, sub / "reel.mp4")
            chosen.append(p)
        save_posts(dest / "posts.json", chosen, {"account": self.account.id, "batch": self.dir.name})
        from instagen.core import posted

        posted.add(self.account, [" ".join(x for x in (p.headline.replace("\n", " ").replace("*", ""),
                                                        posted.first_line(p.caption)) if x) for p in chosen], "saved")
        from instagen.core.growth import schedule_text

        (dest / "업로드_시간표.txt").write_text(schedule_text(chosen, self.account.concept, self.account.options), encoding="utf-8")
        self.after_export(chosen)
        return dest

    def after_export(self, posts: list[Post]) -> None:
        pass

    def run(self, **opts) -> list[Path]:
        self.auto(**opts)
        return self.render()
