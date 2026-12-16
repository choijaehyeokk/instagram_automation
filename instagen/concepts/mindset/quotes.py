"""BECOMING 명언 · 명대사 라이브러리 (상남자 톤).

문장은 프로그램이 직접 고르고, AI는 이 문장을 바꾸지 않은 채 이야기·캡션만 쓴다
(AI가 명언을 지어내거나 엉뚱한 사람 이름을 붙이는 일을 막기 위해).

kind
  classic  고전 인물·경전·역사 (저작권 만료)
  modern   현대 인물이 인터뷰·연설·책에서 한 짧은 말
  film     영화 대사
  drama    드라마 대사
  comic    만화·애니메이션 대사
  book     소설 속 대사

[사진 — 출처에 맞는 그림]
  wiki   실존 인물의 위키백과 문서명. 문서 대표 사진이 Wikimedia Commons 자유 라이선스(퍼블릭 도메인·CC)일 때만 쓴다.
  photo  Commons에서 찾을 검색어 (동상·초상화·명화처럼 저작권이 끝난 그림). | 로 여러 개.
  scene  작품·인물에 맞는 장면을 무료 스톡 사진에서 찾는 영어 검색어. | 로 여러 개.
         영화·드라마·만화는 스틸컷·포스터·만화 컷이 저작권 대상이라 자동으로 받지 않고, 이 장면 사진을 쓴다.
  공식 이미지를 직접 쓰고 싶으면 assets/mindset/sources/<작품명 또는 인물명>/ 에 넣는다 (가장 먼저 사용, 게시 책임은 작업자).

[저작권 원칙]
- 한두 문장짜리 짧은 대사·명언만, 출처(인물 · 작품명)를 이미지와 캡션에 꼭 표기한다.
- 한국어는 우리가 직접 옮긴 문장이고, 긴 독백·가사·책 문단은 넣지 않는다.
- 누가 한 말인지 확실하지 않은 문장은 '격언' 또는 '(전해지는 말)'로 표기한다.

ctx: 이 말이 나온 실제 맥락 한 줄. AI는 캡션 첫머리 '이야기'를 이 사실에서만 풀어 쓴다 (지어낸 일화 방지).

새 문장 추가: Q(...) 한 줄을 아래 목록에 넣으면 된다. types는 post_types.py의 Type 키.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

KIND_LABEL = {"classic": "고전 명언", "modern": "현대 인물", "film": "영화 대사", "drama": "드라마 대사",
              "comic": "만화 대사", "book": "소설 대사"}
WORK_PREFIX = {"film": "영화", "drama": "드라마", "comic": "만화", "book": "소설"}


@dataclass(frozen=True)
class Quote:
    ko: str                      # 이미지에 들어갈 한국어 (줄바꿈 \n)
    by: str                      # 말한 사람 / 등장인물 (모르면 "격언")
    kind: str = "classic"
    types: tuple[str, ...] = ()
    en: str = ""                 # 원문 (영어권일 때)
    work: str = ""               # 작품명 (film / drama / comic / book)
    year: str = ""
    ctx: str = ""                # 이 말이 나온 맥락 (사실만)
    wiki: str = ""               # 실존 인물 위키백과 문서명
    photo: str = ""              # Commons 검색어 (퍼블릭 도메인 그림·동상)
    scene: str = ""              # 무료 스톡 장면 검색어

    @property
    def key(self) -> str:
        return self.ko.replace("\n", " ").strip()

    @property
    def is_line(self) -> bool:
        """영화·드라마·만화·소설 대사인지."""
        return self.kind in WORK_PREFIX

    @property
    def folder(self) -> str:
        """직접 넣은 이미지를 찾을 폴더 이름 (작품명, 없으면 인물명)."""
        name = self.work or self.by
        return re.sub(r"[\\/:*?\"<>|]", "", name).strip()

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


def Q(ko, by, kind="classic", types=(), en="", work="", year="", ctx="", wiki="", photo="", scene="") -> Quote:  # noqa: N802
    return Quote(ko, by, kind, tuple([types] if isinstance(types, str) else types), en, work, year, ctx, wiki, photo, scene)


LIBRARY: list[Quote] = [
    # ================= 고전 · 역사 =================
    Q("살고자 하면 죽고,\n죽고자 하면 산다.", "이순신", types=("resilience", "ambition"),
      ctx="명량 해전 전날, 13척으로 133척을 맞아야 했던 이순신이 장수들에게 한 말 (난중일기)",
      wiki="이순신", photo="Statue of Admiral Yi Sun-sin Gwanghwamun", scene="old warship sea storm|stormy sea dark"),
    Q("신에게는 아직\n열두 척의 배가 남아 있습니다.", "이순신", types="resilience",
      ctx="수군을 없애라는 선조의 명에 이순신이 올린 장계. 칠천량 패전 뒤 남은 배는 12척이었다",
      wiki="이순신", photo="Yi Sun-sin statue", scene="wooden ship sea fog|stormy sea dark"),
    Q("싸움이 급하다.\n내 죽음을 알리지 마라.", "이순신", types=("resilience", "hard_truth"),
      ctx="노량 해전에서 총탄을 맞은 이순신의 마지막 말 (전방급 신물언아사)",
      wiki="이순신", photo="Statue of Admiral Yi Sun-sin Gwanghwamun", scene="naval battle sea smoke|stormy sea dark"),
    Q("이익을 보면 의리를 생각하고,\n위태로우면 목숨을 내놓는다.", "안중근", types=("hard_truth", "ambition"),
      ctx="뤼순 감옥에서 사형을 앞둔 안중근이 남긴 유묵 (견리사의 견위수명, 논어 구절)",
      wiki="안중근", scene="prison bars light|calligraphy brush ink"),
    Q("방패를 들고 돌아오거나,\n방패에 실려 돌아오라.", "스파르타의 어머니", types=("ambition", "resilience"),
      en="Come back with your shield, or on it.",
      ctx="전쟁에 나가는 아들에게 방패를 건네며 스파르타 어머니들이 한 말 (플루타르코스 기록)",
      photo="Spartan hoplite statue|Leonidas statue Sparta", scene="ancient shield bronze|greek helmet dark"),
    Q("와서\n가져가라.", "레오니다스", types=("ambition", "hard_truth"),
      en="Molon labe. (Come and take them.)",
      ctx="테르모필레에서 무기를 내려놓으라는 페르시아 왕에게 300 스파르타의 왕이 한 답 (플루타르코스 기록)",
      photo="Leonidas statue Thermopylae", scene="greek spear helmet|ancient warrior statue"),
    Q("왔노라.\n보았노라. 이겼노라.", "율리우스 카이사르", types="ambition",
      en="Veni, vidi, vici.",
      ctx="젤라 전투를 닷새 만에 끝낸 카이사르가 로마 원로원에 보낸 세 단어짜리 보고",
      photo="Julius Caesar bust marble", scene="roman statue marble|roman ruins dark"),
    Q("주사위는\n던져졌다.", "율리우스 카이사르", types=("ambition", "discipline"),
      en="Alea iacta est.",
      ctx="군대를 이끌고 루비콘강을 건너면 반역자가 되는 순간, 카이사르가 강을 건너며 한 말",
      photo="Julius Caesar bust marble", scene="dice dark table|river crossing fog"),
    Q("길을 찾지 못하면,\n길을 만들 것이다.", "한니발 (전해지는 말)", types=("ambition", "resilience"),
      en="I will either find a way or make one.",
      ctx="코끼리 부대를 끌고 알프스를 넘어 로마로 쳐들어간 카르타고의 장군 한니발이 했다고 전해지는 말",
      photo="Hannibal crossing the Alps painting", scene="snow mountain pass|mountain climber storm"),
    Q("내 사전에\n불가능이란 없다.", "나폴레옹", types="ambition",
      ctx="불가능하다는 보고를 받은 나폴레옹이 편지에 쓴 말로 알려져 있다 (원문: 불가능은 프랑스어가 아니다)",
      photo="Napoleon Crossing the Alps David", scene="horse rider storm|old map dark"),
    Q("무사도란\n죽는 것임을 깨달았다.", "야마모토 쓰네토모 〈하가쿠레〉", types=("discipline", "stoic", "solitude"),
      ctx="사무라이 야마모토 쓰네토모가 남긴 무사의 마음가짐 〈하가쿠레〉 첫머리. 매일 죽음을 각오하면 망설임이 없다는 뜻",
      photo="samurai armor Edo period", scene="katana sword dark|samurai armor"),
    Q("오늘은 어제의 나를 이기고,\n내일은 오늘의 나를 이긴다.", "미야모토 무사시", types=("discipline", "solitude"),
      ctx="평생 60여 번의 결투에서 한 번도 지지 않은 검객 무사시가 〈오륜서〉에 남긴 수련의 원칙",
      photo="Miyamoto Musashi self portrait", scene="katana sword dark|wooden sword dojo"),
    Q("천 일의 연습을 단련이라 하고,\n만 일의 연습을 연마라 한다.", "미야모토 무사시", types="discipline",
      ctx="무사시가 〈오륜서〉에 쓴 말. 단련(鍛鍊)이라는 단어가 여기서 나왔다",
      photo="Miyamoto Musashi self portrait", scene="blacksmith forge sparks|katana blade"),
    Q("승리하는 군대는 먼저 이겨 놓고 싸우고,\n패하는 군대는 싸우면서 이기려 한다.", "손자", types="ambition",
      ctx="2500년 전 병법서 〈손자병법〉 군형편. 준비 없이 덤비는 쪽이 진다는 뜻",
      photo="Sun Tzu statue", scene="chess pieces dark|ancient bamboo scroll"),
    Q("좋은 사람이 무엇인지 논하지 마라.\n그런 사람이 되어라.", "마르쿠스 아우렐리우스", types=("stoic", "hard_truth"),
      en="Waste no more time arguing what a good man should be. Be one.",
      ctx="전쟁터 막사에서 로마 황제가 자신에게 쓴 일기 〈명상록〉 10권",
      photo="Marcus Aurelius equestrian statue", scene="roman statue marble|military tent night"),
    Q("가는 길을 막는 것이\n곧 길이 된다.", "마르쿠스 아우렐리우스", types=("stoic", "resilience"),
      en="What stands in the way becomes the way.",
      ctx="역병과 전쟁이 이어지던 시기 로마 황제가 〈명상록〉 5권에 쓴 말",
      photo="Marcus Aurelius bust", scene="rock wall cliff|mountain path stone"),
    Q("분노의 원인보다\n분노의 결과가 훨씬 더 해롭다.", "마르쿠스 아우렐리우스", types="stoic",
      ctx="로마 황제 마르쿠스 아우렐리우스 〈명상록〉 11권", photo="Marcus Aurelius bust", scene="storm sea dark"),
    Q("자신을 다스리지 못하는 자는\n자유롭지 않다.", "에픽테토스", types=("discipline", "stoic"),
      en="No man is free who is not master of himself.",
      ctx="노예로 태어나 다리를 절면서도 철학자가 된 에픽테토스의 말",
      photo="Epictetus engraving", scene="chains dark|man silhouette dark room"),
    Q("우리를 괴롭히는 것은 사건이 아니라,\n사건에 대한 우리의 판단이다.", "에픽테토스", types="stoic",
      en="Men are disturbed not by things, but by the views which they take of things.",
      ctx="노예 출신 철학자 에픽테토스 〈엥케이리디온〉 5장", photo="Epictetus engraving", scene="man sitting alone dark room"),
    Q("불은 금을 시험하고,\n역경은 강한 자를 시험한다.", "세네카", types="resilience",
      ctx="네로 황제의 스승이자 스토아 철학자 세네카의 말", photo="Seneca bust", scene="fire flames dark|blacksmith forge"),
    Q("인생은 짧은 게 아니다.\n우리가 낭비할 뿐이다.", "세네카", types="hard_truth",
      en="It is not that we have a short time to live, but that we waste a lot of it.",
      ctx="세네카 〈인생의 짧음에 관하여〉", photo="Seneca bust", scene="hourglass dark|clock dark"),
    Q("나를 죽이지 못하는 것은\n나를 더 강하게 만든다.", "니체", types="resilience",
      en="What does not kill me makes me stronger.",
      ctx="평생 병에 시달린 니체가 〈우상의 황혼〉에 쓴 말", wiki="프리드리히 니체", scene="storm lightning dark|man walking storm"),
    Q("왜 살아야 하는지 아는 사람은\n어떤 고난도 견딘다.", "니체", types=("resilience", "ambition"),
      en="He who has a why to live can bear almost any how.",
      ctx="니체 〈우상의 황혼〉. 아우슈비츠 생존자 빅터 프랭클이 수용소에서 붙들었던 문장",
      wiki="프리드리히 니체", scene="barbed wire dark|man walking snow"),
    Q("하늘이 큰일을 맡기려 할 때는\n먼저 그 마음을 괴롭게 한다.", "맹자", types="resilience",
      ctx="〈맹자〉 고자 하편", photo="Mencius portrait", scene="mountain storm|lone tree fog"),
    Q("인간은 파멸할 수는 있어도\n패배하지는 않는다.", "산티아고", "book", ("resilience", "hard_truth"),
      en="A man can be destroyed but not defeated.", work="노인과 바다", year="1952",
      ctx="84일 동안 고기를 못 잡던 늙은 어부가 사흘을 싸워 잡은 청새치를 상어에게 뜯기면서 한 말 (헤밍웨이)",
      scene="old fisherman boat sea|fishing boat storm"),
    Q("중요한 건 비평가가 아니다.\n경기장 안에 서 있는 사람이다.", "시어도어 루스벨트", types=("ambition", "hard_truth"),
      en="It is not the critic who counts. The credit belongs to the man who is actually in the arena.",
      ctx="1910년 파리 소르본 연설 '경기장의 남자'. 얼굴이 먼지와 땀과 피로 범벅된 사람에게 공이 있다는 내용",
      wiki="시어도어 루스벨트", scene="boxing ring dark|stadium dark"),
    Q("말은 부드럽게 하되,\n큰 몽둥이를 들고 다녀라.", "시어도어 루스벨트", types=("stoic", "ambition"),
      en="Speak softly and carry a big stick.",
      ctx="루스벨트가 즐겨 쓴 서아프리카 속담. 그의 외교 원칙이 되었다", wiki="시어도어 루스벨트",
      scene="baseball bat dark|man in suit silhouette"),
    Q("우리는 결코\n항복하지 않을 것이다.", "윈스턴 처칠", types=("resilience", "ambition"),
      en="We shall never surrender.",
      ctx="1940년 덩케르크 철수 직후, 나치 침공을 앞둔 영국 의회에서 처칠이 한 연설",
      wiki="윈스턴 처칠", photo="Winston Churchill V sign", scene="war ruins dark|soldiers beach"),

    # ================= 현대 인물 =================
    Q("나비처럼 날아서\n벌처럼 쏜다.", "무하마드 알리", "modern", ("ambition", "discipline"),
      en="Float like a butterfly, sting like a bee.",
      ctx="1964년 22살 알리가 '절대 못 이긴다'던 챔피언 소니 리스턴과의 경기를 앞두고 외친 말. 그리고 이겼다",
      wiki="무하마드 알리", photo="Muhammad Ali 1966", scene="boxing gloves dark|boxing ring light"),
    Q("나는 가장 위대하다.\n그걸 알기도 전에 그렇게 말했다.", "무하마드 알리", "modern", ("ambition", "hard_truth"),
      en="I am the greatest. I said that even before I knew I was.",
      ctx="자기 확신을 먼저 말하고 그다음에 증명해 낸 복서 알리의 말",
      wiki="무하마드 알리", photo="Muhammad Ali 1966", scene="boxing ring light|boxer shadow"),
    Q("지금 고통받고,\n평생 챔피언으로 살아라.", "무하마드 알리", "modern", "discipline",
      en="Don't quit. Suffer now and live the rest of your life as a champion.",
      ctx="훈련의 매 순간이 싫었다는 알리가 그래도 그만두지 않은 이유",
      wiki="무하마드 알리", scene="boxer training sweat|heavy bag gym dark"),
    Q("누구나 그럴듯한 계획이 있다.\n입에 한 대 맞기 전까지는.", "마이크 타이슨", "modern", ("resilience", "hard_truth"),
      en="Everybody has a plan until they get punched in the mouth.",
      ctx="자신을 이길 작전이 있다는 상대에 대해 묻자 헤비급 챔피언 타이슨이 한 대답",
      wiki="마이크 타이슨", scene="boxing gloves dark|boxing ring corner"),
    Q("규율이란 하기 싫은 일을\n사랑하는 것처럼 해내는 것이다.", "마이크 타이슨", "modern", "discipline",
      en="Discipline is doing what you hate to do, but doing it like you love it.",
      ctx="소년원 출신으로 20살에 최연소 헤비급 챔피언이 된 타이슨의 말",
      wiki="마이크 타이슨", scene="heavy bag gym dark|boxer training"),
    Q("새벽 4시의 LA를\n본 적 있나?", "코비 브라이언트", "modern", ("discipline", "solitude"),
      en="Do you know what Los Angeles looks like at 4 a.m.?",
      ctx="왜 그렇게 잘하냐는 질문에 코비가 되물은 말. 그는 매일 새벽 4시에 훈련을 시작했다",
      wiki="코비 브라이언트", scene="city night empty street 4am|basketball court night"),
    Q("나는 실패하고 또 실패했다.\n그래서 성공했다.", "마이클 조던", "modern", "resilience",
      en="I've failed over and over and over again in my life. And that is why I succeed.",
      ctx="고등학교 농구부에서 탈락했던 조던. 그는 9000번 넘게 슛을 놓쳤다고 말했다",
      wiki="마이클 조던", scene="basketball hoop night|basketball court empty"),
    Q("만 가지 발차기를 한 번씩 한 자보다\n한 가지를 만 번 한 자가 두렵다.", "이소룡", "modern", "discipline",
      en="I fear not the man who has practiced 10,000 kicks once, but I fear the man who has practiced one kick 10,000 times.",
      ctx="절권도를 만든 무술가 이소룡의 말", wiki="이소룡", photo="Bruce Lee 1973", scene="martial arts dojo dark|fist wrapped hands"),
    Q("물이 되어라,\n친구여.", "이소룡", "modern", ("stoic", "discipline"),
      en="Be water, my friend.",
      ctx="1971년 이소룡이 출연한 드라마 〈롱스트리트〉 속 대사이자 그의 무술 철학. 물은 컵에 담기면 컵이 되고, 부서뜨리기도 한다",
      wiki="이소룡", photo="Bruce Lee 1973", scene="water splash dark|waterfall black and white"),
    Q("재능 같은 건 없다.\n이건 노력이고, 집착이다.", "코너 맥그리거", "modern", ("discipline", "hard_truth"),
      en="There's no talent here, this is hard work. This is an obsession.",
      ctx="배관공 견습생에서 UFC 두 체급 챔피언이 된 맥그리거의 말",
      wiki="코너 맥그리거", scene="mma cage dark|fighter hand wraps"),
    Q("그래서,\n보트는 누가 들 건데?", "데이비드 고긴스", "modern", ("discipline", "hard_truth", "solitude"),
      en="Who's gonna carry the boats?",
      ctx="네이비실 지옥주 훈련에서 다들 그만두고 싶어 할 때 고긴스가 던진 말. 130kg 해충방역원에서 네이비실이 된 남자",
      wiki="데이비드 고긴스", scene="navy seal training boat|soldiers carrying boat beach"),
    Q("규율이 곧\n자유다.", "조코 윌링크", "modern", "discipline", en="Discipline equals freedom.",
      ctx="이라크 라마디 전투를 지휘한 네이비실 지휘관 조코 윌링크. 매일 새벽 4시 30분 손목시계 사진을 올린다",
      wiki="조코 윌링크", scene="wristwatch dark|alarm clock dark morning"),
    Q("이봐,\n해 봤어?", "정주영", "modern", ("ambition", "hard_truth"),
      ctx="안 된다고 보고하는 임원들에게 현대 창업자 정주영이 되묻던 말. 소 판 돈 70원 들고 상경한 사람",
      wiki="정주영", scene="shipyard crane dark|construction site night"),
    Q("무슨 생각을 해.\n그냥 하는 거지.", "김연아", "modern", "discipline",
      ctx="다큐멘터리에서 스트레칭하며 무슨 생각을 하냐는 질문에 김연아가 한 대답",
      scene="ice rink dark|skate blade ice"),

    # ================= 영화 =================
    Q("얼마나 세게 치느냐가 아니다.\n얼마나 세게 맞고도 나아가느냐다.", "록키", "film", "resilience",
      en="It ain't about how hard you hit. It's about how hard you can get hit and keep moving forward.",
      work="록키 발보아", year="2006", ctx="세상 탓만 하는 아들에게 늙은 복서 록키가 한 말",
      scene="boxing ring dark|boxer tired corner|city stairs dawn"),
    Q("인생만큼\n세게 때리는 건 없다.", "록키", "film", "hard_truth",
      en="Nobody is gonna hit as hard as life.", work="록키 발보아", year="2006",
      ctx="같은 장면, 아들에게", scene="boxer tired corner|boxing gloves dark"),
    Q("남 탓하지 마라.\n그건 겁쟁이나 하는 짓이다.", "록키", "film", "hard_truth",
      en="Stop pointing fingers and blaming other people. Cowards do that.", work="록키 발보아", year="2006",
      ctx="같은 장면, 아들에게", scene="boxing gloves hanging|boxing ring empty"),
    Q("한 걸음씩. 한 방씩.\n한 라운드씩.", "록키", "film", "discipline",
      en="One step at a time, one punch at a time, one round at a time.", work="크리드", year="2015",
      ctx="트레이너가 된 록키가 아폴로의 아들 아도니스에게", scene="boxer training|stairs climbing dark"),
    Q("넌 어둠을 받아들였을 뿐이다.\n난 그 속에서 태어나 길러졌다.", "베인", "film", ("solitude", "resilience"),
      en="You merely adopted the dark; I was born in it, molded by it.", work="다크 나이트 라이즈", year="2012",
      ctx="지하 감옥에서 자란 베인이 배트맨을 쓰러뜨리며 한 말", scene="dark sewer tunnel|prison pit dark|gotham city night"),
    Q("우리는 왜 넘어질까.\n다시 일어서는 법을 배우려고.", "토마스 웨인", "film", "resilience",
      en="Why do we fall? So we can learn to pick ourselves up.", work="배트맨 비긴즈", year="2005",
      ctx="우물에 빠진 어린 브루스에게 아버지가", scene="old well dark|bats cave dark"),
    Q("속에 뭐가 있느냐가 아니라\n무엇을 하느냐가 나를 정한다.", "브루스 웨인", "film", "hard_truth",
      en="It's not who I am underneath, but what I do that defines me.", work="배트맨 비긴즈", year="2005",
      ctx="정체를 숨긴 채 떠나며 레이첼에게 남긴 말", scene="rooftop city night man|gotham city night"),
    Q("힘과\n명예.", "막시무스", "film", ("discipline", "ambition"),
      en="Strength and honor.", work="글래디에이터", year="2000",
      ctx="로마 장군 막시무스가 전투 전 부하들과 주고받던 구호", scene="roman soldier helmet|colosseum dark|sword sand"),
    Q("살아서 한 일은\n영원히 메아리친다.", "막시무스", "film", "ambition",
      en="What we do in life echoes in eternity.", work="글래디에이터", year="2000",
      ctx="게르마니아 전투 직전 기병대 앞에서", scene="colosseum dark|roman soldiers"),
    Q("놈들이 우리 목숨은 가져가도\n자유는 절대 못 가져간다.", "윌리엄 월리스", "film", ("ambition", "resilience"),
      en="They may take our lives, but they'll never take our freedom!", work="브레이브하트", year="1995",
      ctx="겁먹고 도망치려는 스코틀랜드 농민군 앞에서 월리스가", scene="scottish highlands fog|sword medieval"),
    Q("모든 사람은 죽는다.\n하지만 모두가 진짜로 사는 건 아니다.", "윌리엄 월리스", "film", ("ambition", "hard_truth"),
      en="Every man dies, not every man really lives.", work="브레이브하트", year="1995",
      ctx="처형을 앞둔 월리스가", scene="scottish highlands fog|medieval castle dark"),
    Q("아무것도 내주지 마라.\n그리고 전부 빼앗아라.", "레오니다스", "film", "ambition",
      en="Give them nothing, but take from them everything!", work="300", year="2006",
      ctx="100만 페르시아 군을 300명으로 막아선 스파르타 왕이 전투 직전", scene="spartan shield spear|greek helmet dark"),
    Q("거절할 수 없는\n제안을 하지.", "비토 콜레오네", "film", "ambition",
      en="I'm gonna make him an offer he can't refuse.", work="대부", year="1972",
      ctx="대부가 대자의 부탁을 듣고 조용히 한 말", scene="man in suit dark|whiskey glass dark office"),
    Q("가족 밖의 누구에게도\n네 생각을 말하지 마라.", "비토 콜레오네", "film", ("stoic", "solitude"),
      en="Never tell anyone outside the family what you're thinking again.", work="대부", year="1972",
      ctx="협상 자리에서 속을 드러낸 큰아들 소니를 대부가 꾸짖으며", scene="man in suit dark|old office lamp dark"),
    Q("가족과 시간을 보내지 않는 남자는\n진짜 남자가 될 수 없다.", "비토 콜레오네", "film", "hard_truth",
      en="A man who doesn't spend time with his family can never be a real man.", work="대부", year="1972",
      ctx="결혼식 날 대자 조니에게", scene="family dinner table dark|old hands holding"),
    Q("사람들이 묻더군. 내가 돌아왔냐고.\n그래, 돌아온 것 같다.", "존 윅", "film", ("resilience", "solitude"),
      en="People keep asking if I'm back. Yeah, I'm thinking I'm back.", work="존 윅", year="2014",
      ctx="모든 걸 잃은 전설의 킬러가 다시 정장을 입으며", scene="man in black suit rain|pistol dark table|car night rain"),
    Q("나에겐 아주 특별한 기술이 있다.\n오랜 세월 쌓아 온 기술이.", "브라이언 밀스", "film", "discipline",
      en="What I do have are a very particular set of skills. Skills I have acquired over a very long career.",
      work="테이큰", year="2008", ctx="딸을 납치한 범인에게 전화로", scene="phone dark table|man silhouette city night"),
    Q("내일만 사는 놈은\n오늘만 사는 놈한테 죽는다.", "차태식", "film", ("ambition", "hard_truth"),
      work="아저씨", year="2010", ctx="아이를 구하러 간 전직 특수요원이 범죄 조직에게",
      scene="man silhouette dark alley|knife dark|rain night street"),
    Q("모든 걸 잃고 나서야\n우리는 뭐든 할 자유를 얻는다.", "타일러 더든", "film", ("resilience", "solitude"),
      en="It's only after we've lost everything that we're free to do anything.", work="파이트 클럽", year="1999",
      ctx="집이 폭발해 전부 잃은 주인공에게", scene="burning house night|basement fight dark"),
    Q("30초 안에 버리고 떠날 수 없는 건\n곁에 두지 마라.", "닐 맥컬리", "film", ("solitude", "stoic"),
      en="Don't let yourself get attached to anything you are not willing to walk out on in 30 seconds flat.",
      work="히트", year="1995", ctx="프로 강도가 자신의 원칙을 말하며", scene="los angeles night highway|man alone window city night"),
    Q("값을 하며\n살아라.", "밀러 대위", "film", ("hard_truth", "ambition"),
      en="Earn this.", work="라이언 일병 구하기", year="1998",
      ctx="라이언 한 명을 구하려다 부대원 대부분을 잃은 대위가 숨을 거두며 라이언에게", scene="war soldiers helmet|cemetery crosses"),
    Q("이상은 평화롭다.\n역사는 폭력적이다.", "워대디", "film", "hard_truth",
      en="Ideals are peaceful. History is violent.", work="퓨리", year="2014",
      ctx="2차 대전 전차장이 신병에게 전쟁을 가르치며", scene="tank war mud|soldier helmet dark"),
    Q("순순히 어두운 밤을\n받아들이지 마라.", "브랜드 교수", "film", ("resilience", "ambition"),
      en="Do not go gentle into that good night.", work="인터스텔라", year="2014",
      ctx="인류를 구하러 떠나는 우주인들에게 브랜드 교수가 읽어 준 딜런 토머스의 시 구절", scene="rocket launch night|space astronaut dark"),
    Q("하거나, 하지 않거나.\n해 본다는 건 없다.", "요다", "film", "discipline",
      en="Do. Or do not. There is no try.", work="스타워즈: 제국의 역습", year="1980",
      ctx="'해 볼게요'라는 루크에게 스승 요다가", scene="swamp fog dark|forest fog"),
    Q("나는 돌아갈 힘을\n남겨두지 않았다.", "빈센트", "film", ("ambition", "solitude"),
      en="I never saved anything for the swim back.", work="가타카", year="1997",
      ctx="유전자로는 질 수밖에 없던 동생이 바다 수영 대결에서 형을 이긴 이유", scene="ocean swimmer night|dark ocean waves"),
    Q("세상에서 가장 해로운 두 마디는\n'잘했어'다.", "플레처", "film", "hard_truth",
      en="There are no two words in the English language more harmful than 'good job'.", work="위플래쉬", year="2014",
      ctx="제자를 피 나도록 몰아붙인 지휘자가", scene="drum kit dark|drumsticks blood"),
    Q("생각하지 마라.\n그냥 해라.", "매버릭", "film", "discipline",
      en="Don't think. Just do.", work="탑건: 매버릭", year="2022",
      ctx="불가능한 작전을 앞두고 망설이는 후배 조종사에게", scene="fighter jet sky|pilot helmet dark"),
    Q("중요한 건 기체가 아니라\n조종사다.", "매버릭", "film", "discipline",
      en="It's not the plane, it's the pilot.", work="탑건: 매버릭", year="2022",
      ctx="낡은 기체로 신형기를 상대해야 하는 상황에서", scene="fighter jet sky|cockpit dark"),
    Q("바쁘게 살든가,\n바쁘게 죽어가든가.", "앤디 듀프레인", "film", "hard_truth",
      en="Get busy living, or get busy dying.", work="쇼생크 탈출", year="1994",
      ctx="누명을 쓰고 19년을 감옥에서 버틴 남자가 친구에게", scene="prison bars light|man arms rain storm"),
    Q("누가 너한테 못 한다고\n말하게 두지 마라. 나라도.", "크리스 가드너", "film", "ambition",
      en="Don't ever let somebody tell you you can't do something. Not even me.", work="행복을 찾아서", year="2006",
      ctx="노숙을 하면서도 증권사에 들어간 아버지가 아들에게 (실화)", scene="basketball court empty|city street man walking"),

    # ================= 드라마 =================
    Q("판결을 내린 자가\n직접 칼을 휘둘러야 한다.", "에다드 스타크", "drama", ("hard_truth", "discipline"),
      en="The man who passes the sentence should swing the sword.", work="왕좌의 게임", year="2011",
      ctx="탈영병을 직접 처형한 영주가 어린 아들에게", scene="sword snow|medieval castle winter"),
    Q("벽에 몰리면,\n그 벽을 부숴라.", "하비 스펙터", "drama", ("resilience", "ambition"),
      en="When you're backed against the wall, break the goddamn thing down.", work="슈츠", year="2011",
      ctx="뉴욕 최고의 변호사가 궁지에 몰린 후배에게", scene="brick wall dark|man in suit city"),
    Q("난 꿈 같은 건 없다.\n목표가 있을 뿐.", "하비 스펙터", "drama", "ambition",
      en="I don't have dreams, I have goals.", work="슈츠", year="2011",
      ctx="뉴욕 최고의 변호사의 말버릇", scene="man in suit city|office window city night"),
    Q("난 위험에 처한 게 아니야.\n내가 바로 위험이다.", "월터 화이트", "drama", "ambition",
      en="I am not in danger. I am the danger.", work="브레이킹 배드", year="2011",
      ctx="평범한 화학 교사였던 남자가 걱정하는 아내에게", scene="desert road dark|man hat silhouette"),
    Q("어떻게든 버텨라.\n여기는 버티는 게 이기는 곳이다.", "오상식", "drama", ("resilience", "solitude"),
      work="미생", year="2014", ctx="계약직 신입 장그래에게 오 과장이", scene="office late night window|subway window reflection"),

    # ================= 만화 · 애니메이션 =================
    Q("영감님의 영광의 시대는 언제였죠?\n난… 지금입니다.", "강백호", "comic", ("ambition", "resilience"),
      work="슬램덩크", ctx="등 부상으로 선수 생명이 위태로운데도 코트로 돌아가겠다며 안 선생님에게",
      scene="basketball court empty|basketball hoop night"),
    Q("왼손은\n거들 뿐.", "강백호", "comic", ("discipline", "stoic"),
      work="슬램덩크", ctx="2만 번 연습한 슛을 경기 마지막 순간에 던지며", scene="basketball shot dark|basketball hoop night"),
    Q("포기하면 그 순간이\n바로 시합 종료다.", "안 선생님", "comic", "resilience", work="슬램덩크",
      ctx="중학생 정대만이 포기하려던 결승전에서", scene="scoreboard dark|basketball court empty"),
    Q("아무 일도…\n없었다.", "롤로노아 조로", "comic", ("stoic", "solitude"),
      work="원피스", ctx="선장 루피의 고통을 혼자 전부 떠안고 피투성이로 선 채, 무슨 일이 있었냐는 물음에",
      scene="man standing alone ruins|blood sword dark|katana dark"),
    Q("등에 난 상처는\n검사의 수치다.", "롤로노아 조로", "comic", ("ambition", "hard_truth"),
      work="원피스", ctx="세계 최강 검사에게 베이기 직전, 등을 보이지 않고 정면으로 돌아서며",
      scene="three swords dark|samurai back scar"),
    Q("두 번 다시\n지지 않겠다.", "롤로노아 조로", "comic", ("resilience", "ambition"),
      work="원피스", ctx="세계 최강 검사에게 처음 패배한 뒤, 하늘에 칼을 들고 선장에게 맹세하며",
      scene="sword raised sky|stormy sea dark"),
    Q("한 번 한 말은 굽히지 않는다.\n그게 나의 닌자의 길이다.", "나루토", "comic", ("discipline", "hard_truth"),
      work="나루토", ctx="마을의 낙오자 취급을 받던 소년이 자신에게 한 약속", scene="forest fog dark|headband cloth wind"),
    Q("무엇도 버리지 못하는 자는\n아무것도 바꿀 수 없다.", "아르민", "comic", ("ambition", "hard_truth"),
      work="진격의 거인", ctx="괴물보다 무서운 세상에서 살아남기 위해 소년이 내린 결론", scene="giant wall ruins|ruined city fog"),
    Q("결과는 아무도 모른다.\n후회 없는 쪽을 골라라.", "리바이", "comic", ("stoic", "discipline"),
      work="진격의 거인", ctx="인류 최강의 병사가 선택을 망설이는 부하에게", scene="soldier cloak wind|forest fog dark"),
    Q("바쳐라.\n심장을.", "엘빈 스미스", "comic", ("ambition", "resilience"),
      work="진격의 거인", ctx="돌아오지 못할 돌격을 앞두고 조사병단 단장이 병사들에게", scene="horse cavalry charge|soldiers salute"),
    Q("일어서, 걸어. 앞으로 나아가라.\n너에겐 멀쩡한 다리가 있잖아.", "에드워드 엘릭", "comic", "resilience",
      work="강철의 연금술사", ctx="금기를 어겨 팔과 다리를 잃은 소년이, 믿던 것이 무너져 주저앉은 사람에게", scene="mechanical arm metal|road walking dark"),
    Q("무언가를 얻으려면\n같은 대가를 치러야 한다.", "알폰스 엘릭", "comic", "hard_truth",
      work="강철의 연금술사", ctx="연금술의 원칙 '등가교환'. 금기를 어기고 형은 팔다리를, 동생은 몸을 잃었다",
      scene="alchemy circle chalk|old scale balance"),
    Q("팔굽혀펴기 100번, 윗몸일으키기 100번,\n스쿼트 100번, 달리기 10km. 매일.", "사이타마", "comic", "discipline",
      work="원펀맨", ctx="한 방에 모든 적을 쓰러뜨리는 히어로가 밝힌 훈련법의 전부. 3년 동안 하루도 안 빠졌다",
      scene="push up dark gym|man running road dawn"),
]

BY_TEXT = {q.key: q for q in LIBRARY}


def for_type(type_key: str, kinds: list[str] | tuple[str, ...] | None = None) -> list[Quote]:
    return [q for q in LIBRARY if type_key in q.types and (not kinds or q.kind in kinds)]


# 예전 형식 (Type → [(문장, 인물)]) — 다른 곳에서 참고 자료로 쓰던 것과 호환
QUOTES: dict[str, list[tuple[str, str]]] = {}
for _q in LIBRARY:
    for _t in _q.types:
        QUOTES.setdefault(_t, []).append((_q.ko.replace("\n", " "), _q.credit()))
