"""BECOMING 명언 · 명대사 라이브러리.

문장은 프로그램이 직접 고르고, AI는 이 문장을 바꾸지 않은 채 캡션·사진 검색어만 쓴다
(AI가 명언을 지어내거나 엉뚱한 사람 이름을 붙이는 일을 막기 위해).

kind
  classic  고전 인물·경전·역사 (저작권 만료)
  modern   현대 인물이 인터뷰·연설·책에서 한 짧은 말
  film     영화 대사
  drama    드라마 대사
  comic    만화·애니메이션 대사

[저작권 원칙]
- 한두 문장짜리 짧은 대사·명언만, 출처(인물 · 작품명)를 이미지와 캡션에 꼭 표기한다.
- 한국어는 우리가 직접 옮긴 문장이고, 긴 독백·가사·책 문단은 넣지 않는다.
- 영화 스틸컷·포스터·배우 얼굴은 쓰지 않는다. 배경은 지금처럼 무료 스톡 사진만 쓴다.
- 누가 한 말인지 확실하지 않은 문장(흔히 처칠·아인슈타인 등으로 잘못 알려진 말)은 '격언'으로 표기한다.

새 문장 추가: Q(...) 한 줄을 아래 목록에 넣으면 된다. types는 post_types.py의 Type 키.
"""
from __future__ import annotations

from dataclasses import dataclass

KIND_LABEL = {"classic": "고전 명언", "modern": "현대 인물", "film": "영화 대사", "drama": "드라마 대사", "comic": "만화 대사"}
WORK_PREFIX = {"film": "영화", "drama": "드라마", "comic": "만화"}


@dataclass(frozen=True)
class Quote:
    ko: str                      # 이미지에 들어갈 한국어 (줄바꿈 \n)
    by: str                      # 말한 사람 / 등장인물 (모르면 "격언")
    kind: str = "classic"
    types: tuple[str, ...] = ()
    en: str = ""                 # 원문 (영어권일 때)
    work: str = ""               # 작품명 (film / drama / comic)
    year: str = ""

    @property
    def key(self) -> str:
        return self.ko.replace("\n", " ").strip()

    @property
    def is_line(self) -> bool:
        """영화·드라마·만화 대사인지."""
        return self.kind in WORK_PREFIX

    def credit(self) -> str:
        """이미지 아래 출처 표기. 예) 록키 · 영화 〈록키 발보아〉"""
        if self.is_line:
            return f"{self.by} · {WORK_PREFIX[self.kind]} 〈{self.work}〉"
        return self.by

    def source_line(self) -> str:
        """캡션 맨 끝 출처 한 줄."""
        if self.is_line:
            yr = f"({self.year})" if self.year else ""
            return f"— {WORK_PREFIX[self.kind]} 〈{self.work}〉{yr} 중 {self.by}의 대사"
        if self.by == "격언":
            return ""
        return f"— {self.by}"


def Q(ko, by, kind="classic", types=(), en="", work="", year="") -> Quote:  # noqa: N802
    return Quote(ko, by, kind, tuple([types] if isinstance(types, str) else types), en, work, year)


LIBRARY: list[Quote] = [
    # ---------------- 고전 ----------------
    Q("우리는 반복하는 행동 그 자체다.\n탁월함은 습관이다.", "윌 듀런트", types="discipline",
      en="We are what we repeatedly do. Excellence, then, is not an act, but a habit."),
    Q("오늘은 어제의 나를 이기고,\n내일은 오늘의 나를 이긴다.", "미야모토 무사시", types="discipline"),
    Q("천 일의 연습을 단련이라 하고,\n만 일의 연습을 연마라 한다.", "미야모토 무사시", types="discipline"),
    Q("자신을 다스리지 못하는 자는\n자유롭지 않다.", "에픽테토스", types=("discipline", "stoic"),
      en="No man is free who is not master of himself."),
    Q("가장 큰 승리는\n자기 자신을 이기는 것이다.", "플라톤", types="discipline"),
    Q("작은 일에 충실한 사람이\n큰일에도 충실하다.", "누가복음 16:10", types="discipline"),
    Q("천 리 길도\n한 걸음부터.", "노자", types="discipline",
      en="The journey of a thousand miles begins with a single step."),
    Q("우리를 괴롭히는 것은 사건이 아니라,\n사건에 대한 우리의 판단이다.", "에픽테토스", types="stoic",
      en="Men are disturbed not by things, but by the views which they take of things."),
    Q("최고의 복수는\n상대와 같은 사람이 되지 않는 것이다.", "마르쿠스 아우렐리우스", types="stoic",
      en="The best revenge is to be unlike him who performed the injury."),
    Q("우리는 현실보다\n상상 속에서 더 자주 고통받는다.", "세네카", types="stoic",
      en="We suffer more often in imagination than in reality."),
    Q("가는 길을 막는 것이\n곧 길이 된다.", "마르쿠스 아우렐리우스", types=("stoic", "resilience"),
      en="What stands in the way becomes the way."),
    Q("분노의 원인보다\n분노의 결과가 훨씬 더 해롭다.", "마르쿠스 아우렐리우스", types="stoic"),
    Q("승리하는 군대는 먼저 이겨 놓고 싸우고,\n패하는 군대는 싸우면서 이기려 한다.", "손자", types="ambition"),
    Q("배는 항구에 있을 때 가장 안전하다.\n그러나 배는 그러려고 만든 것이 아니다.", "존 A. 셰드", types="ambition",
      en="A ship in harbor is safe, but that is not what ships are built for."),
    Q("가치 있는 일 중에\n쉬운 것은 없다.", "시어도어 루스벨트", types="ambition"),
    Q("중요한 건 비평가가 아니다.\n경기장 안에 서 있는 사람이다.", "시어도어 루스벨트", types=("ambition", "hard_truth"),
      en="It is not the critic who counts. The credit belongs to the man who is actually in the arena."),
    Q("홀로 있기를 사랑하지 않는 자는\n자유도 사랑하지 않는다.", "쇼펜하우어", types="solitude",
      en="He who does not love solitude does not love freedom."),
    Q("나는 고독만큼\n좋은 동반자를 찾지 못했다.", "헨리 데이비드 소로", types="solitude",
      en="I never found the companion that was so companionable as solitude."),
    Q("나를 죽이지 못하는 것은\n나를 더 강하게 만든다.", "니체", types="resilience",
      en="What does not kill me makes me stronger."),
    Q("불은 금을 시험하고,\n역경은 강한 자를 시험한다.", "세네카", types="resilience"),
    Q("의인은 일곱 번 넘어져도\n다시 일어난다.", "잠언 24:16", types="resilience"),
    Q("살고자 하면 죽고,\n죽고자 하면 산다.", "이순신", types=("resilience", "ambition")),
    Q("신에게는 아직\n열두 척의 배가 남아 있습니다.", "이순신", types="resilience"),
    Q("하늘이 큰일을 맡기려 할 때는\n먼저 그 마음을 괴롭게 한다.", "맹자", types="resilience"),
    Q("인생은 짧은 게 아니다.\n우리가 낭비할 뿐이다.", "세네카", types="hard_truth",
      en="It is not that we have a short time to live, but that we waste a lot of it."),
    Q("잘못하고도 고치지 않는 것,\n그것이 진짜 잘못이다.", "공자", types="hard_truth"),
    Q("변명은 거짓말보다 나쁘다.\n지켜지는 거짓말이기 때문이다.", "알렉산더 포프", types="hard_truth",
      en="An excuse is worse than a lie, for an excuse is a lie, guarded."),
    Q("넘어진 횟수가 아니라\n일어난 횟수가 너를 말해준다.", "격언", types="resilience"),
    Q("말이 아니라\n행동이 너를 증명한다.", "격언", types="hard_truth"),
    Q("아무것도 하지 않으면\n아무 일도 일어나지 않는다.", "격언", types="hard_truth"),
    Q("성공은 실패에서 실패로 가면서도\n열정을 잃지 않는 것이다.", "격언", types="resilience"),   # 흔히 처칠로 잘못 알려짐

    # ---------------- 현대 인물 ----------------
    Q("누구나 그럴듯한 계획이 있다.\n입에 한 대 맞기 전까지는.", "마이크 타이슨", "modern", ("resilience", "hard_truth"),
      en="Everybody has a plan until they get punched in the mouth."),
    Q("지금 고통받고,\n평생 챔피언으로 살아라.", "무하마드 알리", "modern", "discipline",
      en="I hated every minute of training, but I said, 'Don't quit. Suffer now and live the rest of your life as a champion.'"),
    Q("나는 실패하고 또 실패했다.\n그래서 성공했다.", "마이클 조던", "modern", "resilience",
      en="I've failed over and over and over again in my life. And that is why I succeed."),
    Q("만 가지 발차기를 한 번씩 한 자보다\n한 가지를 만 번 한 자가 두렵다.", "이소룡", "modern", "discipline",
      en="I fear not the man who has practiced 10,000 kicks once, but I fear the man who has practiced one kick 10,000 times."),
    Q("규율이 곧\n자유다.", "조코 윌링크", "modern", "discipline", en="Discipline equals freedom."),
    Q("계속 갈망하라.\n계속 우직하라.", "스티브 잡스", "modern", "ambition", en="Stay hungry. Stay foolish."),
    Q("이봐,\n해 봤어?", "정주영", "modern", ("ambition", "hard_truth")),
    Q("무슨 생각을 해.\n그냥 하는 거지.", "김연아", "modern", "discipline"),

    # ---------------- 영화 ----------------
    Q("얼마나 세게 치느냐가 아니다.\n얼마나 세게 맞고도 나아가느냐다.", "록키", "film", "resilience",
      en="It ain't about how hard you hit. It's about how hard you can get hit and keep moving forward.",
      work="록키 발보아", year="2006"),
    Q("인생만큼\n세게 때리는 건 없다.", "록키", "film", "hard_truth",
      en="Nobody is gonna hit as hard as life.", work="록키 발보아", year="2006"),
    Q("남 탓하지 마라.\n그건 겁쟁이나 하는 짓이다.", "록키", "film", "hard_truth",
      en="Stop pointing fingers and blaming other people. Cowards do that.", work="록키 발보아", year="2006"),
    Q("한 걸음씩. 한 방씩.\n한 라운드씩.", "록키", "film", "discipline",
      en="One step at a time, one punch at a time, one round at a time.", work="크리드", year="2015"),
    Q("바쁘게 살든가,\n바쁘게 죽어가든가.", "앤디 듀프레인", "film", "hard_truth",
      en="Get busy living, or get busy dying.", work="쇼생크 탈출", year="1994"),
    Q("우리는 왜 넘어질까.\n다시 일어서는 법을 배우려고.", "토마스 웨인", "film", "resilience",
      en="Why do we fall? So we can learn to pick ourselves up.", work="배트맨 비긴즈", year="2005"),
    Q("속에 뭐가 있느냐가 아니라\n무엇을 하느냐가 나를 정한다.", "브루스 웨인", "film", "hard_truth",
      en="It's not who I am underneath, but what I do that defines me.", work="배트맨 비긴즈", year="2005"),
    Q("살아서 한 일은\n영원히 메아리친다.", "막시무스", "film", "ambition",
      en="What we do in life echoes in eternity.", work="글래디에이터", year="2000"),
    Q("모든 사람은 죽는다.\n하지만 모두가 진짜로 사는 건 아니다.", "윌리엄 월리스", "film", ("ambition", "hard_truth"),
      en="Every man dies, not every man really lives.", work="브레이브하트", year="1995"),
    Q("가족과 시간을 보내지 않는 남자는\n진짜 남자가 될 수 없다.", "비토 콜레오네", "film", "hard_truth",
      en="A man who doesn't spend time with his family can never be a real man.", work="대부", year="1972"),
    Q("하거나, 하지 않거나.\n해 본다는 건 없다.", "요다", "film", "discipline",
      en="Do. Or do not. There is no try.", work="스타워즈: 제국의 역습", year="1980"),
    Q("우리가 정할 수 있는 건\n주어진 시간에 무엇을 할지뿐이다.", "간달프", "film", "stoic",
      en="All we have to decide is what to do with the time that is given us.", work="반지의 제왕: 반지 원정대", year="2001"),
    Q("나는 돌아갈 힘을\n남겨두지 않았다.", "빈센트", "film", ("ambition", "solitude"),
      en="I never saved anything for the swim back.", work="가타카", year="1997"),
    Q("세상에서 가장 해로운 두 마디는\n'잘했어'다.", "플레처", "film", "hard_truth",
      en="There are no two words in the English language more harmful than 'good job'.", work="위플래쉬", year="2014"),
    Q("큰 힘에는\n큰 책임이 따른다.", "벤 파커", "film", "hard_truth",
      en="With great power comes great responsibility.", work="스파이더맨", year="2002"),
    Q("누가 너한테 못 한다고\n말하게 두지 마라. 나라도.", "크리스 가드너", "film", "ambition",
      en="Don't ever let somebody tell you you can't do something. Not even me.", work="행복을 찾아서", year="2006"),
    Q("중요한 건 기체가 아니라\n조종사다.", "매버릭", "film", "discipline",
      en="It's not the plane, it's the pilot.", work="탑건: 매버릭", year="2022"),
    Q("매너가\n사람을 만든다.", "해리 하트", "film", ("stoic", "discipline"),
      en="Manners maketh man.", work="킹스맨: 시크릿 에이전트", year="2014"),
    Q("계속 숨을 쉬어야 한다.\n내일도 해는 뜨니까.", "척 놀랜드", "film", ("solitude", "resilience"),
      en="I gotta keep breathing. Because tomorrow the sun will rise.", work="캐스트 어웨이", year="2000"),
    Q("우린 답을 찾을 것이다.\n늘 그랬듯이.", "쿠퍼", "film", "ambition",
      en="We will find a way. We always have.", work="인터스텔라", year="2014"),

    # ---------------- 드라마 · 만화 ----------------
    Q("어떻게든 버텨라.\n여기는 버티는 게 이기는 곳이다.", "오상식", "drama", ("resilience", "solitude"),
      work="미생", year="2014"),
    Q("포기하면 그 순간이\n바로 시합 종료다.", "안 선생님", "comic", "resilience", work="슬램덩크"),
]

BY_TEXT = {q.key: q for q in LIBRARY}


def for_type(type_key: str, kinds: list[str] | tuple[str, ...] | None = None) -> list[Quote]:
    return [q for q in LIBRARY if type_key in q.types and (not kinds or q.kind in kinds)]


# 예전 형식 (Type → [(문장, 인물)]) — 다른 곳에서 참고 자료로 쓰던 것과 호환
QUOTES: dict[str, list[tuple[str, str]]] = {}
for _q in LIBRARY:
    for _t in _q.types:
        QUOTES.setdefault(_t, []).append((_q.ko.replace("\n", " "), _q.credit()))
