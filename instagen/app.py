"""카드뉴스 스튜디오 (Streamlit).  실행: python -m instagen app

좌측: 작업 탭 (설정 · 레퍼런스 · 생성 · 저장)
우측: Workspace (카드뉴스 세트별 슬라이드 보기 · 캡션 복사 · 편집 · PNG/ZIP)
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from instagen import accounts as A  # noqa: E402
from instagen.concepts import concept_for  # noqa: E402
from instagen.concepts.mindset.post_types import BY_KEY, TYPES  # noqa: E402
from instagen.concepts.mindset.quotes import KIND_LABEL  # noqa: E402
from instagen.concepts.news_magazine.collector import CATEGORIES as _CATS  # noqa: E402
from instagen.core.images.local import EXTS  # noqa: E402
from instagen.core.llm import LLMError  # noqa: E402
from instagen.core.models import ImageAsset, Post, Slide  # noqa: E402
from instagen.core.storage import today_kst  # noqa: E402
from instagen.core import fonts  # noqa: E402
from instagen.core.font_catalog import CATALOG  # noqa: E402
from instagen.core.template import LAYOUTS, TREATMENTS  # noqa: E402

st.set_page_config(page_title="카드뉴스 스튜디오", page_icon="📰", layout="wide")
st.markdown(
    """<style>
    section[data-testid="stSidebar"] {min-width: 430px; max-width: 520px;}
    div[data-testid="stImage"] img {border-radius: 10px;}
    .block-container {padding-top: 2rem;}
    </style>""",
    unsafe_allow_html=True,
)

ss = st.session_state
IMG_TYPES = [e.strip(".") for e in EXTS]
LANGS = ["한국어", "English", "日本語"]
NEWS_CATS = ["시사"] + _CATS
SPEC = {"factual", "quiz", "timeattack"}   # 사진 없이 내용 설계(spec)로 그리는 계정
TA_LEVELS = ["EASY", "NORMAL", "HARD", "EXTREME"]
THEMES = ["#0F172A", "#000000", "#1E3A8A", "#14532D", "#7F1D1D", "#312E81", "#FFFFFF", "#F5E6C8"]


def has_api_credentials() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
                or Path.home().joinpath(".config", "anthropic").exists())


@st.cache_data(show_spinner=False)
def font_preview(title_key: str, body_key: str, accent: str) -> bytes:
    """선택한 제목/본문 폰트 미리보기 이미지."""
    import io

    from PIL import Image, ImageDraw

    im = Image.new("RGB", (900, 230), "#0A0A0A")
    d = ImageDraw.Draw(im)
    with fonts.using(title_key, body_key):
        d.text((36, 30), "오늘의 이슈, 한눈에", font=fonts.font("heavy", 68), fill="#FFFFFF")
        d.rectangle([36, 122, 116, 128], fill=accent)
        d.text((36, 148), "카드뉴스 본문은 이렇게 보입니다. 1234 ABC", font=fonts.font("regular", 36), fill="#D4D4D4")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ 계정 / 배치
accounts = A.list_accounts()
ids = [a.id for a in accounts]
if ss.get("account_id") not in ids:
    ss.account_id = ids[0]
acc = A.load(ss.account_id)


def current_batch() -> Path | None:
    bl = acc.batches()
    if not bl:
        return None
    names = [b.name for b in bl]
    if ss.get("batch") not in names:
        ss.batch = names[0]
    return acc.batches_dir / ss.batch


def unfinished_news():
    """오늘 이슈는 골랐는데 본문을 다 못 쓴 뉴스 배치 (가장 최근 1개)."""
    if acc.concept != "news" or not acc.batches_dir.exists():
        return None
    from instagen.core.models import load_json as _lj

    for b in sorted(acc.batches_dir.glob("*_auto"), reverse=True)[:5]:
        f = b / "issues.json"
        if not f.exists():
            continue
        if _lj(f).get("date") != today_kst():
            return None
        issues, done = concept_for(acc, batch_dir=b, log=lambda m: None).pending()
        if issues and done < len(issues):
            return b, (issues, done)
        return None
    return None


def concept(batch: Path | None = None, log=None):
    return concept_for(acc, batch_dir=batch or current_batch(), log=log or (lambda m: None))


def sel_key(batch: Path) -> str:
    return f"sel::{acc.id}::{batch.name}"


def select_all(batch: Path, on: bool) -> None:
    """배치의 모든 세트를 선택 / 해제 (버튼 콜백). 카드 체크박스 상태도 같이 맞춘다."""
    ids = [p.id for p in concept(batch).load()] if on else []
    ss[sel_key(batch)] = ids
    for pid in [p.id for p in concept(batch).load()]:
        ss[f"chk_{batch.name}_{pid}"] = on


def select_buttons(batch: Path, prefix: str) -> None:
    c1, c2 = st.columns(2)
    c1.button("☑️ 전체 선택", key=f"{prefix}_all", on_click=select_all, args=(batch, True), use_container_width=True)
    c2.button("선택 해제", key=f"{prefix}_none", on_click=select_all, args=(batch, False), use_container_width=True)


def run_job(label: str, fn) -> None:
    """생성 작업 실행 + 진행 로그 표시."""
    st.caption("⏳ 작업 중에는 다른 버튼·탭을 누르거나 새로고침하지 마세요. 화면을 건드리면 작업이 멈춰요 "
               "(뉴스 자동생성은 쓴 만큼 저장돼서 '이어서 만들기'로 이어갈 수 있어요).")
    from instagen.core import llm as _llm

    _llm.job_start()
    with st.status(label, expanded=True) as status:
        try:
            fn(status.write)
            _llm.job_done()
            status.update(label="완료", state="complete")
        except (LLMError, RuntimeError, NotImplementedError) as e:
            status.update(label=f"실패: {str(e).splitlines()[0][:80]}", state="error")
            st.error(str(e))
            st.info("이미 받은 AI 응답은 저장해 뒀어요. 같은 버튼을 다시 누르면 API를 다시 부르지 않고 이어서 만들어요.")
            return
        except Exception as e:  # noqa: BLE001  예상 못 한 오류도 화면에 남긴다 (조용히 처음 화면으로 돌아가지 않게)
            import traceback

            status.update(label=f"실패: {type(e).__name__}", state="error")
            st.error(f"예상하지 못한 오류: {type(e).__name__}: {e}")
            st.info("이미 받은 AI 응답은 저장해 뒀어요. 같은 버튼을 다시 누르면 API를 다시 부르지 않고 이어서 만들어요.")
            with st.expander("자세한 오류 내용"):
                st.code(traceback.format_exc())
            return
    st.rerun()


def zip_bytes(files: list[tuple[Path, str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f, name in files:
            if f.exists():
                z.write(f, name)
    return buf.getvalue()


def save_style(**changes) -> None:
    acc.style = acc.spec.merged(**changes).to_dict()
    for k, v in changes.items():  # merged()는 빈 값을 무시하므로 직접 반영
        acc.style[k] = v
    acc.save()


def growth_settings(o: dict, acc) -> None:
    """조회수 관련 공통 설정: 공유·댓글 한 줄, 업로드 시간, 이미 올린 게시물 기록."""
    from instagen.core import posted
    from instagen.core.growth import SHARE_LINES, slots_for

    concept = acc.concept

    st.markdown("**조회수 설정**")
    o["share_line"] = st.checkbox("캡션 끝에 공유·댓글 한 줄 넣기", bool(o.get("share_line", False)),
                                  help="예) " + " / ".join(SHARE_LINES.get(concept, [])[:2]) +
                                       " — DM 공유·댓글은 처음 보는 사람에게 퍼뜨릴지 정하는 가장 큰 신호예요. "
                                       "저장·팔로우를 조르는 문구는 넣지 않아요.")
    slots = st.text_input("업로드 시간 (KST, 쉼표로)", ", ".join(slots_for(concept, o)),
                          help="저장할 때 '업로드_시간표.txt'를 만들어 고른 게시물을 이 시간에 하루씩 나눠 배치해요. "
                               "한 번에 몰아 올리면 서로 노출을 나눠 먹어요.")
    o["slots"] = [x.strip() for x in slots.split(",") if x.strip()]
    hist = posted.load(acc)
    with st.expander(f"이미 올린 게시물 기록 ({len(hist)}개) — 비슷한 주제는 다음 생성에서 뒤로 밀려요"):
        st.caption("💾 저장한 게시물은 자동으로 기록돼요. 앱 밖에서 올린 게시물은 첫 줄(제목)을 한 줄에 하나씩 붙여넣으세요. "
                   ".env에 INSTAGRAM_TOKEN_" + acc.id.upper().replace("-", "_") +
                   " (인스타그램 공식 API 토큰)을 넣으면 생성할 때 최근 게시물을 직접 확인해요.")
        pasted = st.text_area("붙여넣기", "", height=100, key=f"posted_{acc.id}")
        if st.button("기록에 추가", key=f"posted_add_{acc.id}") and pasted.strip():
            n = posted.add(acc, pasted.splitlines(), "manual")
            st.success(f"{n}개를 기록했어요.")
        if hist:
            st.code("\n".join(r["text"] for r in hist[-15:]), language=None)


def spec_settings(acc) -> None:
    """factual / 상식평가원 / 타임어택 계정 설정 (디자인은 프로필 무드에 맞춰 고정)."""
    s, o = acc.spec, dict(acc.options)
    name = st.text_input("계정 이름", acc.name)
    handle = st.text_input("계정명 (이미지 하단 표시)", acc.handle)
    logo = st.file_uploader("프로필 로고 (PNG, 원형으로 잘려 들어감)", type=IMG_TYPES, key=f"logo_{acc.id}")
    if s.logo_path and Path(s.logo_path).exists():
        st.image(s.logo_path, width=110)
    if acc.concept == "timeattack":
        from instagen.concepts.timeattack import TIERS, tier_label

        from instagen.concepts.timeattack import BG_STYLES

        o["bg"] = st.selectbox("배경", list(BG_STYLES), format_func=BG_STYLES.get,
                               index=list(BG_STYLES).index(o.get("bg", "minimal")) if o.get("bg", "minimal") in BG_STYLES else 0)
        o["levels"] = st.multiselect("난이도 (비우면 전체)", TA_LEVELS, default=[x for x in o.get("levels", []) if x in TA_LEVELS],
                                     format_func=lambda k: f"{tier_label(k)} ({TIERS[k][2]}초)")
    if acc.concept == "factual":
        o["curiosity"] = st.checkbox("궁금증 설정", value=bool(o.get("curiosity", True)),
                                     help="체크하면(기본) 표지 헤드라인의 결과 숫자를 네모(?)로 가려서 궁금하게 만들어요. 첫 화면에 답이 보이면 끝까지 볼 이유가 없어요. "
                                          "헤드라인이 이미 질문이면 그대로 둬요. 체크를 풀면 지금처럼 숫자가 보여요.")
        from instagen.concepts.factual import SCOPES

        o["scope"] = st.radio("비교 범위", list(SCOPES), format_func=SCOPES.get, horizontal=True,
                              index=list(SCOPES).index(o.get("scope", "mix")) if o.get("scope", "mix") in SCOPES else 0,
                              help="넓게: 나라·전국 통계처럼 큰 데이터. 좁게: 사람 vs 사람, 브랜드 vs 브랜드, "
                                   "도시 vs 도시, 20대만처럼 작은 범위의 1:1 비교. 섞기: 둘을 번갈아.")
    if acc.concept == "quiz":
        o["round_start"] = st.number_input("회차 시작 번호 (다음에 만들 회차)", 1, 9999, int(o.get("round_start", 1)),
                                           help="여기부터 번호를 매기고, 만들고 나면 다음 번호로 자동으로 넘어가요.")
    growth_settings(o, acc)
    copy_tone = st.text_area("스타일 샘플 (글 톤 예시, 선택)", s.copy_tone, height=100)
    st.caption("디자인은 프로필 무드에 맞춘 전용 템플릿을 씁니다 (factual: 흰·하늘 데이터 카드, "
               "상식평가원: 크림 시험지, 타임어택: 네온 보라).")
    if st.button("💾 설정 저장", type="primary", use_container_width=True):
        acc.name, acc.handle, acc.options = name, handle, o
        logo_path = s.logo_path
        if logo is not None:
            acc.dir.mkdir(parents=True, exist_ok=True)
            lp = acc.dir / f"logo{Path(logo.name).suffix.lower()}"
            lp.write_bytes(logo.getvalue())
            logo_path = str(lp)
        save_style(logo_path=logo_path, copy_tone=copy_tone)
        b = current_batch()
        if b:
            concept(b).render()
        st.rerun()


def spec_generate(acc) -> None:
    sample = st.checkbox("샘플 데이터로 (API 없이 디자인만 확인)", value=not has_api_credentials())
    what = {"factual": "데이터 릴스", "quiz": "퀴즈 릴스(5문항)", "timeattack": "타임어택 문제 릴스"}[acc.concept]
    mode = st.segmented_control("방식", ["자동생성", "수동생성"], default="자동생성", key=f"spec_mode_{acc.id}")
    if mode == "수동생성":
        st.caption("참고할 게시물·자료 캡쳐를 올리면 같은 주제·유형으로 우리 템플릿에 맞춰 새로 만듭니다.")
        files = st.file_uploader("참고 이미지", type=IMG_TYPES, accept_multiple_files=True, key=f"spec_up_{acc.id}")
        note = st.text_input("메모 (선택)", key=f"spec_note_{acc.id}")
        if files and st.button(f"⚡ {what} 만들기", type="primary", use_container_width=True):
            batch = acc.new_batch_dir("manual")
            (batch / "uploads").mkdir(parents=True, exist_ok=True)
            paths = []
            for f in files:
                (batch / "uploads" / f.name).write_bytes(f.getvalue())
                paths.append(batch / "uploads" / f.name)

            def job(log):
                c = concept_for(acc, batch_dir=batch, log=log)
                for p in c.manual(paths, note=note):
                    c.render_one(p)
                    if c.has_reel:
                        log(f"{p.id} 릴스 만드는 중…")
                        c.make_reel(p)
                ss.batch = batch.name
            run_job("만드는 중…", job)
        return
    c1, c2 = st.columns([1, 2])
    nk = f"spec_n_{acc.id}"

    def _on_count(nk=nk):
        a = A.load(acc.id)
        a.options["count"] = int(ss[nk])
        a.save()

    label = {"factual": "릴스 수", "quiz": "게시물(릴스) 수", "timeattack": "문제 수 (릴스 편 수)"}[acc.concept]
    q_n = None
    if acc.concept == "quiz":
        qk = f"quiz_q_{acc.id}"

        def _on_q(qk=qk):
            a = A.load(acc.id)
            a.options["questions"] = int(ss[qk])
            a.save()

        q_n = c1.number_input("문항 수 (릴스 1편에 들어가는 문제 수)", 3, 10, int(acc.options.get("questions", 5)),
                              key=qk, on_change=_on_q)
    n = c1.number_input(label, 1, 20, int(acc.options.get("count", 3)), key=nk, on_change=_on_count,
                        help="바꾸면 바로 저장돼서 다음에도 이 값으로 시작해요.")
    if acc.concept == "quiz":
        start = int(A.load(acc.id).options.get("round_start", 1))
        st.caption(f"제 {start}회부터 제 {start + int(n) - 1}회까지 {int(n)}편, 편마다 {int(q_n)}문항 (설정의 회차 시작 번호 기준).")
    topic = c2.text_input("주제·분야 (선택)", key=f"spec_topic_{acc.id}",
                          placeholder={"factual": "비우면 AI가 장르를 골라요. 예: 세계 국방력 순위, 배달앱 평점, 지금 폼 좋은 축구선수", "quiz": "예: 역사·과학 위주",
                                       "timeattack": "예: 도형 방정식만"}[acc.concept])
    st.caption({"factual": "공식 통계를 웹 검색으로 확인해 데이터 릴스를 만듭니다: 훅 헤드라인 → 순위·티어·막대가 하나씩 "
                           "공개 → 완성 표 (출처 필수). 마지막 화면은 PNG로도 저장돼요.",
                "quiz": "회차마다 5문항(객관식·주관식 섞음)으로 시험지 느낌 릴스를 만듭니다. 정답·해설은 본문에.",
                "timeattack": "인트로 → 문제 + 카운트다운 → 정답 순서의 릴스를 만듭니다. 자세한 풀이는 본문에."}[acc.concept])
    if st.button(f"✨ {what} 만들기", type="primary", use_container_width=True):
        def job(log):
            c = concept_for(acc, batch_dir=acc.new_batch_dir("sample" if sample else "auto"), sample=sample, log=log)
            extra = {"questions": int(q_n)} if q_n else {}
            for p in c.auto(count=int(n), topic=topic, **extra):
                c.render_one(p)
                if c.has_reel:
                    log(f"{p.id} 영상 만드는 중…")
                    c.make_reel(p)
            ss.batch = c.dir.name
        run_job("만드는 중…", job)
    if acc.concept == "timeattack":
        st.divider()
        st.markdown("**🧠 IQ 테스트 만들기**")
        st.caption("목표 수준을 고르면 그 수준의 문제 여러 개를 릴스 1편으로 묶습니다. "
                   "인트로 → (문제 + 타이머 → 정답·풀이) × N → 결과. 자세한 풀이는 본문에. API 1회.")
        i1, i2 = st.columns(2)
        from instagen.concepts.timeattack import TIERS, iq_key, tier_label

        iq = i1.selectbox("목표 수준", [t[1] for t in TIERS.values()], index=2,
                          format_func=lambda v: f"{tier_label(iq_key(v))} ({TIERS[iq_key(v)][2]}초)", key=f"iq_{acc.id}")
        iq_n = i2.number_input("문제 수", 2, 10, 5, key=f"iq_n_{acc.id}")
        if st.button(f"🧠 {tier_label(iq_key(iq))} 테스트 만들기", use_container_width=True, key=f"iq_go_{acc.id}"):
            def iq_job(log):
                c = concept_for(acc, batch_dir=acc.new_batch_dir("sample" if sample else "iq"), sample=sample, log=log)
                for p in c.iq_test(int(iq), int(iq_n), topic):
                    c.render_one(p)
                    log(f"{p.id} 영상 만드는 중…")
                    c.make_reel(p)
                ss.batch = c.dir.name
            run_job("IQ 테스트 만드는 중…", iq_job)


def spec_edit(p: Post, allp: list, idx: int) -> None:
    left, right = st.columns([1, 1.3])
    with right:
        st.caption("이미지에 들어가는 내용은 아래 JSON에서 고칩니다 (숫자·문제·정답·출처 등).")
        spec_text = st.text_area("내용 (JSON)", c.spec_json(p), height=380)
        caption = st.text_area("본문 캡션", p.caption, height=200)
        tags = st.text_input("해시태그 (공백으로 구분)", " ".join(p.hashtags))
    with left:
        paths = c.card_paths(p)
        n = st.segmented_control("미리보기", list(range(1, len(paths) + 1)), default=1, key=f"pv_{p.id}") or 1
        if paths[n - 1].exists():
            st.image(str(paths[n - 1]), use_container_width=True)
    if st.button("저장하고 다시 그리기", type="primary", use_container_width=True):
        try:
            c.set_spec(p, spec_text)
        except ValueError as e:
            st.error(f"JSON 형식 오류: {e}")
            return
        p.caption, p.hashtags = caption.strip(), [t for t in tags.split() if t]
        allp[idx] = p
        c.save(allp)
        c.render_one(p)
        if c.has_reel and c.reel_path(p).exists():
            c.make_reel(p)
        st.rerun()


# ================================================================== 좌측 작업 패널
with st.sidebar:
    st.markdown("### 📰 카드뉴스 스튜디오")
    labels = {a.id: f"{a.name}  ·  {A.CONCEPTS[a.concept]}" for a in accounts}
    st.selectbox("계정", ids, key="account_id", format_func=lambda i: labels[i])
    if not has_api_credentials():
        st.warning("Claude API 키가 없습니다. `.env`에 ANTHROPIC_API_KEY를 넣어야 AI 생성·분석이 동작합니다. "
                   "(샘플 모드는 키 없이 가능)")

    t_set, t_ref, t_gen, t_save = st.tabs(["⚙️ 설정", "🖼 레퍼런스", "✨ 생성", "💾 저장"])

    # -------------------------------------------------- 설정
    with t_set:
        if acc.concept in SPEC:
            spec_settings(acc)
        else:
            s = acc.spec
            o = dict(acc.options)

            st.markdown("**작성 언어**")
            lang = st.selectbox("Target Language", LANGS, index=LANGS.index(o.get("language", "한국어"))
                                if o.get("language", "한국어") in LANGS else 0, label_visibility="collapsed")
            st.caption("AI가 제목과 본문을 이 언어로 작성합니다.")

            st.markdown("**카드뉴스 구성**")
            slides = st.slider("카드 장수 (표지 포함)", 1, 10, int(o.get("slides", 5)),
                               help="1장이면 이미지 한 장짜리 게시물")
            if acc.concept == "news":
                st.caption("게시물 수는 ✨ 생성 탭에서 정해요.")
                o["web_search"] = st.checkbox("웹 검색으로 사실 확인", bool(o.get("web_search", True)))
                o["press_images"] = st.checkbox(
                    "언론사 기사 사진도 사용 (저작권 주의)", bool(o.get("press_images", False)),
                    help="무료·공공 사진을 못 찾을 때만 기사 대표 이미지를 씁니다. 언론사 사진은 저작권이 있어 "
                         "게시 전 사용 허락을 확인해야 합니다.")
                st.caption("자동생성은 실행한 날(KST) 발행된 기사만 가져옵니다.")
            else:
                o["pick"] = st.number_input("하루 올릴 개수", 1, 20, int(o.get("pick", 5)))
                o["types"] = st.multiselect("사용할 Type (비우면 전체)", [t.key for t in TYPES],
                                            default=[t for t in o.get("types", []) if t in BY_KEY],
                                            format_func=lambda k: f"{BY_KEY[k].name} ({BY_KEY[k].label})")
                o["vary_layout"] = st.checkbox("Type마다 레이아웃 다르게", bool(o.get("vary_layout", True)))
                o["quote_share"] = st.slider(
                    "명언·명대사 비율", 0, 100, int(round(float(o.get("quote_share", 0.3)) * 100)), 10,
                    help="자동생성 후보 중 이 비율만큼 명언·영화/드라마 명대사로 만듭니다. 문장과 출처는 "
                         "프로그램에 정리된 목록(quotes.py)에서만 골라 잘못된 인용을 막고, 이미지·캡션에 출처를 표기합니다.") / 100
                o["quote_kinds"] = st.multiselect(
                    "쓸 명언 종류 (비우면 전체)", list(KIND_LABEL), default=[k for k in o.get("quote_kinds", []) if k in KIND_LABEL],
                    format_func=lambda k: KIND_LABEL[k])
            growth_settings(o, acc)

            st.markdown("**로고 설정**")
            name = st.text_input("계정 이름", acc.name)
            handle = st.text_input("로고 대신 표시할 계정명", acc.handle)
            logo = st.file_uploader("로고 변경 (PNG 권장)", type=IMG_TYPES, key=f"logo_{acc.id}")
            if s.logo_path and Path(s.logo_path).exists():
                c1, c2 = st.columns([3, 1])
                c1.image(s.logo_path, width=120)
                if c2.button("제거", key="logo_rm"):
                    save_style(logo_path="")
                    st.rerun()
            logo_pos = st.segmented_control("로고 위치", ["left", "center", "right"], default=s.logo_pos,
                                            format_func=lambda k: {"left": "왼쪽", "center": "중간", "right": "오른쪽"}[k])

            st.markdown("**스타일 샘플 (작성 예시)**")
            copy_tone = st.text_area("스타일 샘플", s.copy_tone, height=110, label_visibility="collapsed",
                                     placeholder="[제목] 가고 싶은 여행지 [본문] 여기 진짜 대박이에요… (이모지 활용)")
            st.caption("샘플 양식을 넣으면 AI가 제목과 본문 구성을 따라 씁니다.")

            st.markdown("**배경 모드 및 스타일**")
            bg_mode = st.segmented_control("배경", ["photo", "solid"], default=s.bg_mode,
                                           format_func=lambda k: "🖼 키워드 사진" if k == "photo" else "🎨 단색 배경")
            overlay = st.slider("배경 어둡기 · 표지", 0.0, 0.8, float(s.overlay), 0.05)
            body_overlay = st.slider("배경 어둡기 · 내용 카드 (가독성)", 0.0, 0.9, float(s.body_overlay), 0.05)
            c1, c2 = st.columns(2)
            bg_color = c1.color_picker("테마/배경색", s.bg_color)
            theme_pick = c2.selectbox("빠른 선택", ["-"] + THEMES)
            if theme_pick != "-":
                bg_color = theme_pick
            c1, c2, c3 = st.columns(3)
            accent = c1.color_picker("포인트", s.accent)
            text_color = c2.color_picker("글자", s.text_color)
            sub_color = c3.color_picker("보조 글자", s.sub_color)
            c1, c2 = st.columns(2)
            layout = c1.selectbox("표지 레이아웃", list(LAYOUTS), index=list(LAYOUTS).index(s.layout),
                                  format_func=lambda k: LAYOUTS[k])
            treatment = c2.selectbox("사진 처리", list(TREATMENTS), index=list(TREATMENTS).index(s.treatment),
                                     format_func=lambda k: TREATMENTS[k])
            st.markdown("**폰트**")
            font_keys = list(CATALOG)
            have = set(fonts.installed_keys())

            def _flabel(k):
                c = CATALOG[k]
                return f"{c['label']} · {c['category']}" + ("" if k in have else "  (미설치)")

            c1, c2 = st.columns(2)
            font_title = c1.selectbox("제목 폰트", font_keys, format_func=_flabel,
                                      index=font_keys.index(s.font_title) if s.font_title in font_keys else 0)
            font_body = c2.selectbox("본문 폰트", font_keys, format_func=_flabel,
                                     index=font_keys.index(s.font_body) if s.font_body in font_keys else 0)
            missing = [k for k in font_keys if k not in have]
            if missing:
                st.caption(f"무료 폰트 {len(font_keys)}종 중 {len(missing)}종이 아직 설치되지 않았습니다. "
                           "미설치 폰트는 기본 고딕으로 대체됩니다.")
                if st.button(f"⬇️ 무료 폰트 전체 내려받기 ({len(missing)}종)", use_container_width=True):
                    with st.spinner("폰트 내려받는 중…"):
                        fonts.download(missing, log=lambda m: None)
                    st.rerun()
            if font_title in have or font_body in have:
                st.image(font_preview(font_title, font_body, accent), use_container_width=True)
            c1, c2 = st.columns(2)
            align = c1.selectbox("정렬", ["left", "center"], index=0 if s.align == "left" else 1,
                                 format_func=lambda k: "왼쪽" if k == "left" else "가운데")
            headline_size = st.slider("제목 글자 크기", 44, 120, s.headline_size)
            text_stroke = st.slider("글자 굵게 보정 (얇은 궁서체·붓글씨를 묵직하게)", 0, 3, int(s.text_stroke))
            c1, c2, c3 = st.columns(3)
            show_category = c1.checkbox("분야 태그", s.show_category)
            show_label = c2.checkbox("영문 라벨", s.show_label)
            show_index = c3.checkbox("순번", s.show_index)
            c1, c2, c3 = st.columns(3)
            show_date = c1.checkbox("날짜", s.show_date)
            show_credit = c2.checkbox("사진 출처", s.show_credit)
            show_swipe = c3.checkbox("Swipe →", s.show_swipe)

            if st.button("💾 설정 저장 + 현재 카드에 적용", type="primary", use_container_width=True):
                o["language"], o["slides"] = lang, slides
                acc.name, acc.handle, acc.options = name, handle, o
                logo_path = s.logo_path
                if logo is not None:
                    acc.dir.mkdir(parents=True, exist_ok=True)
                    lp = acc.dir / f"logo{Path(logo.name).suffix.lower()}"
                    lp.write_bytes(logo.getvalue())
                    logo_path = str(lp)
                save_style(layout=layout, treatment=treatment, accent=accent, text_color=text_color, sub_color=sub_color,
                           headline_size=headline_size, overlay=overlay, body_overlay=body_overlay, font_title=font_title, font_body=font_body, text_stroke=text_stroke,
                           align=align, show_category=show_category, show_label=show_label, show_index=show_index,
                           show_date=show_date, show_credit=show_credit, show_swipe=show_swipe,
                           bg_mode=bg_mode or s.bg_mode, bg_color=bg_color, logo_pos=logo_pos or s.logo_pos,
                           logo_path=logo_path, copy_tone=copy_tone)
                b = current_batch()
                if b:
                    concept(b).render()
                st.rerun()
            if st.button("디자인 기본값으로", use_container_width=True):
                acc.style = A.default_style(acc.concept)
                acc.save()
                st.rerun()

        with st.expander("➕ 새 계정 만들기"):
            with st.form("new_acc", clear_on_submit=True):
                n_name = st.text_input("계정 이름", placeholder="예: 경제 뉴스")
                n_concept = st.selectbox("컨셉", list(A.CONCEPTS), format_func=lambda k: A.CONCEPTS[k])
                n_handle = st.text_input("계정명", placeholder="@my_account")
                if st.form_submit_button("만들기") and n_name:
                    ss.account_id = A.create(n_name, n_concept, n_handle).id
                    st.rerun()

    # -------------------------------------------------- 레퍼런스
    with t_ref:
        st.caption("만들고 싶은 느낌의 카드뉴스 캡쳐를 여러 장 등록하고 '분석'을 누르면, 레이아웃·색감·글자 크기·글 톤을 "
                   "읽어 이 계정의 템플릿과 스타일 샘플에 반영합니다.")
        ups = st.file_uploader("유사 게시물 캡쳐", type=IMG_TYPES, accept_multiple_files=True, key=f"ref_up_{acc.id}")
        if ups and st.button("캡쳐 등록", use_container_width=True):
            acc.ref_dir.mkdir(parents=True, exist_ok=True)
            for u in ups:
                (acc.ref_dir / u.name).write_bytes(u.getvalue())
            st.rerun()
        refs = acc.references()
        if refs:
            cols = st.columns(3)
            for i, r in enumerate(refs):
                with cols[i % 3]:
                    st.image(str(r), use_container_width=True)
                    if st.button("삭제", key=f"del_ref_{r.name}", use_container_width=True):
                        r.unlink()
                        st.rerun()
            if st.button(f"🔍 {len(refs)}장 분석해서 템플릿에 반영", type="primary", use_container_width=True):
                from instagen.core.vision import analyze_references

                with st.spinner("레퍼런스 분석 중…"):
                    try:
                        spec = analyze_references(refs, acc.concept)
                        keep = {k: acc.style.get(k) for k in ("logo_path", "logo_pos") if acc.style.get(k)}
                        acc.style = {**spec.to_dict(), **keep}
                        acc.save()
                        b = current_batch()
                        if b:
                            concept(b).render()
                        st.rerun()
                    except LLMError as e:
                        st.error(str(e))
        else:
            st.info("등록된 캡쳐가 없습니다.")
        if acc.spec.notes:
            st.markdown("**최근 분석 결과**")
            st.markdown(acc.spec.notes)
            if acc.spec.image_subjects:
                st.caption("사진 소재: " + ", ".join(acc.spec.image_subjects))

    # -------------------------------------------------- 생성
    with t_gen:
        if acc.concept in SPEC:
            spec_generate(acc)
        else:
            mode = st.segmented_control("방식", ["자동생성", "수동생성"], default="자동생성")

            def _on_slides(k=f"gen_slides_{acc.id}"):
                a = A.load(acc.id)
                a.options["slides"] = int(ss[k])
                a.save()

            st.number_input("카드 장수 (표지 포함, 이 값으로 바로 생성)", 1, 10, int(acc.options.get("slides", 4)),
                            key=f"gen_slides_{acc.id}", on_change=_on_slides,
                            help="1장이면 이미지 한 장짜리 게시물. 바꾸면 바로 저장돼요.")
            if mode == "수동생성":
                st.caption("기사 캡쳐, 해외 게시물, 사진을 올리면 내용을 파악해 우리 템플릿·톤의 카드뉴스로 새로 씁니다. "
                           "원문 문장은 그대로 옮기지 않습니다.")
                files = st.file_uploader("데이터 입력 (여러 장 / 폴더째 드래그 가능)", type=IMG_TYPES,
                                         accept_multiple_files=True, key=f"man_up_{acc.id}")
                combine = st.checkbox("올린 이미지를 하나의 카드뉴스로 합치기", value=False,
                                      help="끄면 이미지 1장 → 카드뉴스 1세트 (1:1 순차 변환)")
                use_bg = st.checkbox("올린 이미지를 표지 배경으로 사용", value=False,
                                     help="직접 찍었거나 사용 권한이 있는 사진일 때만 켜세요. 끄면 자유 라이선스 사진을 새로 찾습니다.")
                note = st.text_area("메모 (선택)", placeholder="예: 숫자 위주로, 30대 직장인 관점으로", key="man_note")
                if files and st.button("⚡ 1:1 이미지 순차 변환" if not combine else "⚡ 카드뉴스로 변환",
                                       type="primary", use_container_width=True):
                    batch = acc.new_batch_dir("manual")
                    up_dir = batch / "uploads"
                    up_dir.mkdir(parents=True, exist_ok=True)
                    paths = []
                    for f in files:
                        (up_dir / f.name).write_bytes(f.getvalue())
                        paths.append(up_dir / f.name)

                    def job(log):
                        c = concept_for(acc, batch_dir=batch, log=log)
                        try:
                            c.manual(paths, use_upload_as_background=use_bg, note=note, combine=combine)
                        except Exception:
                            shutil.rmtree(batch, ignore_errors=True)
                            raise
                        c.render()
                        ss.batch = batch.name
                    run_job("이미지 분석 · 카드뉴스 작성 중…", job)
            else:
                sample = st.checkbox("샘플 데이터로 (API 없이 디자인만 확인)", value=not has_api_credentials())
                st.markdown("**카드뉴스 주제 / 키워드**")
                topic = st.text_area("주제", key="topic", label_visibility="collapsed",
                                     placeholder="예: 2027년 달라지는 청년 정책 5가지, 직장인 번아웃 신호")
                topic_note = st.text_input("메모 (선택)", key="topic_note")
                if st.button("✨ 이 주제로 카드뉴스 만들기", type="primary", use_container_width=True, disabled=not topic):
                    def job(log):
                        c = concept_for(acc, batch_dir=acc.new_batch_dir("topic"), log=log)
                        c.topic(topic, note=topic_note)
                        c.render()
                        ss.batch = c.dir.name
                    run_job("카드뉴스 작성 중…", job)
                st.divider()
                if acc.concept == "news":
                    st.markdown("**오늘의 뉴스 자동생성**")
                    saved_cats = [c for c in acc.options.get("categories", []) if c in NEWS_CATS]
                    ck = f"cats_{acc.id}"

                    def _on_cats(ck=ck, prev=saved_cats or ["전체"]):
                        cur = list(ss.get(ck) or [])
                        if "전체" in cur and "전체" not in prev:   # 전체를 새로 누르면 다른 분야 해제
                            cur = ["전체"]
                        elif "전체" in cur and len(cur) > 1:      # 분야를 누르면 전체 해제
                            cur = [c for c in cur if c != "전체"]
                        ss[ck] = cur or ["전체"]
                        a = A.load(acc.id)
                        a.options["categories"] = [c for c in ss[ck] if c != "전체"]
                        a.save()

                    if ck not in ss:
                        ss[ck] = saved_cats or ["전체"]
                    st.pills("뉴스 분야 (여러 개 선택 가능)", ["전체"] + NEWS_CATS, selection_mode="multi",
                             key=ck, on_change=_on_cats)
                    pk = f"pick_{acc.id}"

                    def _on_pick(pk=pk):
                        a = A.load(acc.id)
                        a.options["pick"] = "hot" if ss[pk] else "issue"
                        a.save()

                    st.toggle("🔥 도파민 픽 (20~40대가 멈춰서 볼 이슈 우선)", value=acc.options.get("pick", "hot") == "hot",
                              key=pk, on_change=_on_pick,
                              help="켜면 내 돈·기록·반전·셀럽·신제품 이슈를 먼저 고르고 행사·정치 공방은 줄여요. "
                                   "끄면 보도량(이슈도) 순. 어느 쪽이든 기사에 있는 사실만 씁니다.")
                    chosen = [c for c in ss[ck] if c != "전체"]
                    scope = "·".join(chosen) if chosen else "전체 분야"
                    nck = f"news_n_{acc.id}"

                    def _on_news_n(nck=nck):
                        a = A.load(acc.id)
                        a.options["count"] = int(ss[nck])
                        a.save()

                    news_n = st.number_input("만들 게시물(이슈) 수", 1, 20, int(acc.options.get("count", 10)), key=nck,
                                             on_change=_on_news_n, help="바꾸면 바로 저장돼요. 이슈 1개 = API 1회.")
                    st.caption(f"오늘 발행된 기사 중 {scope}에서 "
                               f"{'흥미·이슈도' if ss.get(pk, True) else '이슈도'}가 높은 {int(news_n)}개를 골라 "
                               f"이슈마다 카드뉴스 {acc.options.get('slides', 5)}장 세트를 만듭니다 "
                               f"(API {int(news_n) + 1}회).")
                    auto_label = "📰 오늘의 이슈 카드뉴스 자동생성"
                else:
                    st.markdown("**🎬 문장 릴스 (검은 배경 + 한글 문장)**")
                    st.caption("검은 화면 가운데에 한글 문장 하나만 들어간 이미지를 장 수만큼 각각 따로 만들고, "
                               "이미지마다 릴스 영상(6초)도 하나씩 만듭니다.")
                    rc1, rc2 = st.columns([1, 2])
                    reel_n = rc1.number_input("만들 개수", 1, 30, 10, key="reel_n")
                    reel_theme = rc2.text_input("주제·분위기 (선택)", key="reel_theme", placeholder="예: 혼자 버티는 밤, 증명")
                    if st.button("🎬 문장 이미지·릴스 만들기", use_container_width=True, key="reel_make"):
                        def reel_job(log):
                            c = concept_for(acc, batch_dir=acc.new_batch_dir("sample" if sample else "reel"),
                                            sample=sample, log=log)
                            posts = c.reel_set(int(reel_n), reel_theme)
                            c.render()
                            for p in posts:
                                log(f"{p.id} 릴스 영상 만드는 중…")
                                c.make_reel(p)
                            ss.batch = c.dir.name
                        run_job("문장 릴스 만드는 중…", reel_job)
                    st.divider()
                    st.markdown("**Type별 후보 자동생성**")
                    tk = f"mind_total_{acc.id}"

                    def _on_total(tk=tk):
                        a = A.load(acc.id)
                        a.options["total"] = int(ss[tk])
                        a.save()

                    n_total = st.number_input("만들 후보 수 (전체)", 1, 21, int(acc.options.get("total") or 6), key=tk,
                                              on_change=_on_total, help="바꾸면 바로 저장돼요. 고른 Type에 고르게 나눠 만들어요.")
                    st.caption(f"후보 {int(n_total)}개를 API 1회로 만들고, 우측에서 마음에 드는 것을 골라 저장하세요. "
                               "많이 만들수록 비용이 늘어요.")
                    auto_label = f"🔥 후보 {int(n_total)}개 자동생성"
                if acc.concept == "news" and not sample:
                    unfinished = unfinished_news()
                    if unfinished:
                        ub, (uissues, udone) = unfinished
                        st.warning(f"중간에 멈춘 자동생성이 있어요 (`{ub.name}`, {udone}/{len(uissues)}개 완료). "
                                   "이어서 만들면 이미 쓴 것과 고른 이슈는 그대로 쓰고, 남은 것만 API로 작성해요.")
                        if st.button(f"⏯ 이어서 만들기 ({len(uissues) - udone}개 남음)", type="primary",
                                     use_container_width=True, key="news_resume"):
                            def resume_job(log, ub=ub, uissues=uissues):
                                c = concept_for(acc, batch_dir=ub, log=log)
                                ss.batch = ub.name
                                c.write(uissues, acc.options.get("web_search", True))
                                c.render()
                            run_job("남은 이슈 작성 중…", resume_job)
                if st.button(auto_label, use_container_width=True):
                    def job(log):
                        c = concept_for(acc, batch_dir=acc.new_batch_dir("sample" if sample else "auto"), sample=sample, log=log)
                        ss.batch = c.dir.name   # 쓴 만큼 바로 보이게
                        if acc.concept == "news":
                            c.auto(count=int(ss.get(f"news_n_{acc.id}") or acc.options.get("count", 10)))
                        else:
                            c.auto(total=int(ss.get(f"mind_total_{acc.id}") or acc.options.get("total") or 6))
                        c.render()
                    run_job("자동생성 중…", job)

    # -------------------------------------------------- 저장
    with t_save:
        b = current_batch()
        if not b:
            st.info("아직 생성된 카드뉴스가 없습니다.")
        else:
            sel = list(ss.get(sel_key(b), []))
            st.markdown(f"현재 배치 `{b.name}` 에서 **{len(sel)}개** 선택")
            select_buttons(b, "save")
            st.caption("우측에서 '선택'한 순서대로 저장됩니다. 고르지 않으면 전체 저장. 카드뉴스 1세트 = 폴더 1개 "
                       "(1.png … N.png + caption.txt + reel.mp4)")
            with_reels = st.checkbox("🎬 릴스 영상(1080×1920 mp4)도 함께 저장", value=True)
            if st.button("💾 게시글 저장", type="primary", use_container_width=True):
                c = concept(b)
                with st.spinner("저장 중… (릴스 영상은 세트당 10초 정도 걸려요)"):
                    dest = c.export(sel or [p.id for p in c.load()], reels=with_reels)
                st.success(f"저장 완료: {dest}")
            st.markdown("**릴스만 따로 받기**")
            st.caption("이미 만든 카드 PNG로 릴스를 새 설정(표지 2초, 나머지 4초, 확대 없음)으로 다시 만듭니다. "
                       "AI를 다시 호출하지 않아 비용이 들지 않습니다.")
            if st.button("🎬 릴스 ZIP 만들기", use_container_width=True, key="reels_zip"):
                c = concept(b)
                with st.spinner("릴스 만드는 중… (세트당 몇 초)"):
                    ss["reels_zip_path"] = str(c.reels_zip(sel or None, log=lambda m: None))
            zp = Path(ss.get("reels_zip_path", ""))
            if zp.name and zp.exists() and zp.parent == b:
                st.download_button(f"⬇️ {zp.name}", zp.read_bytes(), file_name=f"{acc.id}_{zp.name}",
                                   use_container_width=True, key="reels_zip_dl")
        saved = sorted(acc.saved_dir.glob("*/posts.json"), reverse=True) if acc.saved_dir.exists() else []
        if saved:
            st.markdown("**저장된 게시글**")
            for pj in saved[:15]:
                d = pj.parent
                files = [(f, str(f.relative_to(d))) for f in sorted(d.rglob("*")) if f.is_file()]
                st.download_button(f"⬇️ {d.name} ({len(list(d.glob('*/1.png')))}세트)", zip_bytes(files),
                                   file_name=f"{acc.id}_{d.name}.zip", key=f"dl_{d.name}", use_container_width=True)


# ================================================================== 우측 Workspace
batch = current_batch()
h1, h2, h3 = st.columns([4, 3, 1.4])
h1.markdown(f"## {acc.name} Workspace")
if not batch:
    st.markdown("<div style='text-align:center;opacity:.5;padding:120px 0;letter-spacing:.4em'>NO ITEMS TO PREVIEW</div>",
                unsafe_allow_html=True)
    st.caption("좌측 ✨ 생성 탭에서 주제를 입력하거나, 캡쳐를 올려 시작하세요.")
    st.stop()

h2.selectbox("배치", [b.name for b in acc.batches()], key="batch", label_visibility="collapsed")
batch = current_batch()
c = concept(batch)
posts = c.load()
key = sel_key(batch)
ss.setdefault(key, [])
all_files = []
for post in posts:
    all_files += [(cp, f"{post.id}/{i}.png") for i, cp in enumerate(c.card_paths(post), 1)]
    all_files.append((batch / "cards" / f"{post.id}_caption.txt", f"{post.id}/caption.txt"))
h3.download_button("⬇️ 전체 ZIP", zip_bytes(all_files), file_name=f"{acc.id}_{batch.name}.zip",
                   use_container_width=True)


@st.dialog("카드뉴스 편집", width="large")
def edit_dialog(pid: str) -> None:
    allp = c.load()
    idx = next(i for i, p in enumerate(allp) if p.id == pid)
    p: Post = allp[idx]
    if acc.concept in SPEC:
        spec_edit(p, allp, idx)
        return
    left, right = st.columns([1, 1.3])
    with right:
        st.markdown("**표지 (1장)**")
        headline = st.text_area("표지 자막 (줄바꿈 = 엔터, *단어* = 포인트 색)", p.headline, height=100)
        subline = st.text_input("표지 보조 문장", p.subline)
        if acc.concept == "news":
            category = st.text_input("분야 태그", p.category)
            keyword = p.extra.get("keyword", "")
        else:
            category = st.selectbox("Type", [t.key for t in TYPES],
                                    index=[t.key for t in TYPES].index(p.category) if p.category in BY_KEY else 0,
                                    format_func=lambda k: f"{BY_KEY[k].name} ({BY_KEY[k].label})")
            keyword = st.text_input("큰 키워드 (키워드 레이아웃)", p.extra.get("keyword", ""))
        over = dict(p.extra.get("style_override") or {})
        lay_opts = ["(계정 기본)"] + list(LAYOUTS)
        lay = st.selectbox("이 게시물만 표지 레이아웃 바꾸기", lay_opts,
                           index=lay_opts.index(over["layout"]) if over.get("layout") in LAYOUTS else 0,
                           format_func=lambda k: LAYOUTS.get(k, k))
        cover_img = st.file_uploader("표지 사진 교체", type=IMG_TYPES, key=f"img_{batch.name}_{pid}")
        credit = st.text_input("사진 출처 표기", p.image.author if p.image.source == "local" else "",
                               placeholder="예: 대한민국 정책브리핑 / 직접 촬영")
        query = st.text_input("표지 사진 검색어 (영어, | 로 여러 개)", p.image_query)
        research = st.checkbox("이 검색어로 표지 사진 다시 찾기")

        st.markdown("**내용 카드**")
        new_slides: list[Slide] = []
        for n, sl in enumerate(p.slides, 2):
            with st.expander(f"{n}장 · {sl.title[:20]}", expanded=False):
                t = st.text_input("제목", sl.title, key=f"st_{pid}_{n}")
                bd = st.text_area("내용", sl.body, key=f"sb_{pid}_{n}", height=110)
                q = st.text_input("배경 사진 검색어", sl.image_query, key=f"sq_{pid}_{n}")
                up = st.file_uploader("배경 사진 교체", type=IMG_TYPES, key=f"su_{batch.name}_{pid}_{n}")
                rm = st.checkbox("이 카드 삭제", key=f"sr_{pid}_{n}")
                if rm:
                    continue
                img = sl.image
                if up is not None:
                    d_ = batch / "photos"
                    d_.mkdir(exist_ok=True)
                    dest = d_ / f"{pid}_{n}{Path(up.name).suffix.lower() or '.jpg'}"
                    dest.write_bytes(up.getvalue())
                    img = ImageAsset(path=str(dest), source="local")
                elif q != sl.image_query:
                    img = ImageAsset()  # 검색어가 바뀌면 다시 찾기
                new_slides.append(Slide(title=t, body=bd, image_query=q, image=img, kind=sl.kind))
        add = st.checkbox("➕ 빈 내용 카드 추가")
        caption = st.text_area("본문 캡션", p.caption, height=200)
        tags = st.text_input("해시태그 (공백으로 구분)", " ".join(p.hashtags))
    with left:
        n_total = p.slide_count
        n = st.segmented_control("미리보기", list(range(1, n_total + 1)), default=1, key=f"pv_{pid}") or 1
        st.image(str(c.card_path(p, n)), use_container_width=True)
        if p.extra.get("detected"):
            st.caption("원본에서 읽은 내용: " + p.extra["detected"])
        if p.sources:
            st.caption("참고: " + " · ".join(s_.get("publisher", "") or s_.get("url", "") for s_ in p.sources[:4]))
        regen_src = p.extra.get("uploads") or []
        if regen_src or p.extra.get("topic"):
            if st.button("🤖 AI로 다시 쓰기", use_container_width=True,
                         help="같은 원본/주제로 글과 카드를 새로 만듭니다 (현재 수정 내용은 사라짐)"):
                tmp = batch / "_regen"
                shutil.rmtree(tmp, ignore_errors=True)
                tmp.mkdir()
                try:
                    c2 = concept_for(acc, batch_dir=tmp)
                    if regen_src:
                        new = c2.manual([Path(x) for x in regen_src], combine=True,
                                        use_upload_as_background=p.image.author == "작업자 제공")[0]
                    else:
                        new = c2.topic(p.extra["topic"])[0]
                    # 새로 받은 사진을 이 배치로 옮기고 경로 갱신
                    (batch / "images").mkdir(exist_ok=True)
                    for asset in [new.image] + [sl.image for sl in new.slides]:
                        if asset.path and Path(asset.path).is_relative_to(tmp):
                            dst = batch / "images" / f"{p.id}_{Path(asset.path).name}"
                            shutil.move(asset.path, dst)
                            asset.path = str(dst)
                    new.id = p.id
                    allp[idx] = new
                    c.save(allp)
                    c.render_one(new, idx + 1, len(allp))
                except LLMError as e:
                    st.error(str(e))
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                st.rerun()

    if st.button("저장하고 다시 그리기", type="primary", use_container_width=True):
        p.headline, p.subline, p.caption, p.category = headline.strip(), subline.strip(), caption.strip(), category
        p.hashtags = [t for t in tags.split() if t]
        p.extra["keyword"] = keyword
        if lay in LAYOUTS:
            over["layout"] = lay
        else:
            over.pop("layout", None)
        p.extra["style_override"] = over
        if add:
            new_slides.append(Slide(title="제목", body="내용을 입력하세요."))
        p.slides = new_slides
        if cover_img is not None:
            photo_dir = batch / "photos"
            photo_dir.mkdir(exist_ok=True)
            for old in photo_dir.glob(f"{pid}.*"):
                old.unlink()
            dest = photo_dir / f"{pid}{Path(cover_img.name).suffix.lower() or '.jpg'}"
            dest.write_bytes(cover_img.getvalue())
            p.image = ImageAsset(path=str(dest), source="local", author=credit)
        elif p.image.source == "local":
            p.image.author = credit
        if research and query:
            p.image_query = query
            for old in (batch / "photos").glob(f"{pid}.*") if (batch / "photos").exists() else []:
                old.unlink()
            p.image = ImageAsset()
        attach = getattr(c, "attach_photo", None) or getattr(c, "attach_image")
        if not p.image.path or any(not sl.image.path and sl.image_query for sl in p.slides):
            keep = p.image if p.image.path else None
            attach(p)
            if keep:  # 표지는 유지, 내용 카드만 새로 찾음
                p.image = keep
        if p.image.path and p.extra.get("auto_solid"):
            from instagen.concepts.news_magazine import clear_auto_solid

            clear_auto_solid(p)
        allp[idx] = p
        c.save(allp)
        c.render_one(p, idx + 1, len(allp))
        st.rerun()


if not posts:
    st.warning("이 배치에는 카드뉴스가 없습니다.")
    st.stop()

sel_now = list(ss[key])
hc1, hc2 = st.columns([3, 2])
hc1.caption(f"{len(posts)}세트 · 선택 {len(sel_now)}개 — 카드를 고르고 좌측 💾 저장 탭에서 저장하세요.")
with hc2:
    select_buttons(batch, "ws")
COLS = 3
for row in range(0, len(posts), COLS):
    cols = st.columns(COLS)
    for col, p in zip(cols, posts[row:row + COLS]):
        with col, st.container(border=True):
            n_total = len(c.card_paths(p))
            n = 1
            if n_total > 1:
                n = st.segmented_control("슬라이드", list(range(1, n_total + 1)), default=1,
                                         key=f"nav_{batch.name}_{p.id}", label_visibility="collapsed") or 1
            img = c.card_path(p, n)
            if img.exists():
                st.image(str(img), use_container_width=True)
            label = BY_KEY[p.category].name if p.category in BY_KEY else p.category
            order = f" · ✅ {sel_now.index(p.id) + 1}번" if p.id in sel_now else ""
            st.markdown(f"**{p.id}** · {label} · {n_total}장{order}" if acc.concept not in SPEC
                        else f"**{p.id}** · {label} · {p.headline}{order}")
            if p.extra.get("image_note"):
                st.caption(f"⚠️ {p.extra['image_note']}")

            srcs = p.extra.get("uploads") or []
            if srcs:
                thumbs = st.columns(5)
                for tcol, sp in zip(thumbs, srcs[:5]):
                    if Path(sp).exists():
                        tcol.image(sp, use_container_width=True)

            st.markdown("생성된 본문 (캡션)")
            st.code(c.caption_text(p), language=None, wrap_lines=True, height=160)

            reel = c.reel_path(p)
            if reel.exists():
                with st.expander("🎬 릴스 미리보기", expanded=False):
                    st.video(str(reel))
                    st.download_button("릴스 mp4 다운로드", reel.read_bytes(), file_name=f"{acc.id}_{p.id}_reel.mp4",
                                       key=f"rdl_{batch.name}_{p.id}", use_container_width=True)
            a, b2, r1 = st.columns(3)
            d1, d2 = st.columns(2)
            if c.has_reel and r1.button("🎬 릴스", key=f"reel_{batch.name}_{p.id}", use_container_width=True,
                         help="이 카드뉴스로 릴스용 세로 영상(1080×1920)을 만듭니다"):
                with st.spinner("릴스 영상 만드는 중…"):
                    c.make_reel(p)
                st.rerun()
            ck = f"chk_{batch.name}_{p.id}"
            if ck not in ss:
                ss[ck] = p.id in sel_now
            checked = a.checkbox("선택", key=ck)
            if checked != (p.id in sel_now):
                ss[key] = sel_now + [p.id] if checked else [x for x in sel_now if x != p.id]
                st.rerun()
            if b2.button("✏️ 편집", key=f"edit_{batch.name}_{p.id}", use_container_width=True):
                edit_dialog(p.id)
            if img.exists():
                d1.download_button("⬇️ 이 카드 PNG", img.read_bytes(), file_name=f"{p.id}_{n}.png",
                                   key=f"png_{batch.name}_{p.id}_{n}", use_container_width=True)
            set_files = [(cp, f"{i}.png") for i, cp in enumerate(c.card_paths(p), 1)]
            set_files.append((batch / "cards" / f"{p.id}_caption.txt", "caption.txt"))
            d2.download_button("⬇️ 세트 ZIP", zip_bytes(set_files), file_name=f"{acc.id}_{p.id}.zip",
                               key=f"zip_{batch.name}_{p.id}", use_container_width=True)
