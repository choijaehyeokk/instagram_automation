# 카드뉴스 스튜디오 (Instagram 카드뉴스 · 릴스 생성기)

계정별 컨셉에 맞춰 인스타그램 **카드뉴스 세트**(표지 + 내용 카드 + 본문 캡션)와 **릴스용 세로 영상**을 만들어 주는 프로그램입니다.
지금은 산출물(PNG · 캡션 · mp4)까지 만들고, 인스타그램 자동 업로드는 안정화 이후에 붙일 예정입니다.

| 계정 (기본 2개) | 컨셉 | 기본 디자인 |
|---|---|---|
| 한국 기사 | 오늘의 이슈 / 주제별 뉴스 카드뉴스 | 메인 실사진 + `NEWS` 배지 + 3줄 자막(흰/노랑/흰), 본문 상세 |
| 동기부여 | 자기계발 · 마인드셋, Type별 후보 → 하루 5개 선택 | 흑백·검정 톤 사진 + 굵은 흰 글씨 |

계정은 화면에서 더 만들 수 있고, 계정마다 디자인·언어·로고·글 스타일을 따로 가집니다.

## 설치 (처음 한 번)

Python 3.10 이상이 필요합니다.

```bash
git clone https://github.com/choijaehyeokk/instagram_automation.git
cd instagram_automation
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # 그리고 .env 를 열어 키 입력
```

`.env`에 넣을 것
- `ANTHROPIC_API_KEY` — 글 작성 · 캡쳐 분석에 필요 (https://console.anthropic.com 에서 발급)
- `PEXELS_API_KEY`, `UNSPLASH_ACCESS_KEY` — 선택. 동기부여 계정 무료 스톡 사진 검색용

키가 없어도 **샘플 모드**로 디자인과 화면은 바로 확인할 수 있습니다.

## 실행

```bash
python -m instagen app
```
브라우저가 열리면 왼쪽 패널에서 작업하고, 오른쪽 Workspace에서 결과를 확인합니다.

### 왼쪽 작업 탭
- **⚙️ 설정**: 작성 언어, 카드 장수(1~10), 로고와 로고 위치, 스타일 샘플(작성 예시), 배경 모드(사진/단색), 어둡기, 테마색, 글꼴, 표시 요소
- **🖼 레퍼런스**: 따라 하고 싶은 계정의 게시물 캡쳐를 여러 장 올리고 **분석** → 레이아웃·색감·글 톤을 읽어 템플릿에 자동 반영
- **✨ 생성**
  - 자동생성: ① 주제/키워드 입력 → 카드뉴스 1세트 ② (뉴스) 오늘의 주요 이슈 N개 → 이슈별 카드뉴스 ③ (동기부여) Type별 후보
  - 수동생성: 기사 캡쳐·해외 게시물·사진을 여러 장 올리면 **1:1 순차 변환**(또는 묶어서 1세트)으로 우리 템플릿·톤의 카드뉴스로 새로 작성
- **💾 저장**: 오른쪽에서 고른 순서대로 저장 (+ 릴스 mp4)

### 오른쪽 Workspace
카드뉴스 세트마다 슬라이드 넘겨보기, 원본 캡쳐 썸네일, 캡션 복사, ✏️ 편집(자막·내용 카드·사진 교체·사진 재검색·AI로 다시 쓰기), 🎬 릴스 만들기, PNG/ZIP 다운로드.

표지 자막에서 `*단어*` 처럼 별표로 감싸면 포인트 색으로 칠해집니다.

## 결과물 위치

```
workspace/accounts/<계정>/
  batches/<날짜_시간_방식>/cards/   생성 결과 (01.png, 01_2.png …, 01_caption.txt, 01_reel.mp4)
  saved/<배치>/01/                  저장한 세트: 1.png … N.png, caption.txt, reel.mp4
```

릴스 영상은 1080×1920, 30fps, 무음입니다. 음악은 인스타그램 앱에서 올릴 때 추가하세요.

## 이미지 저작권 원칙
- **뉴스 계정**: 실사진을 쓰되 Wikimedia Commons의 자유 라이선스(CC0 · CC BY · CC BY-SA · 퍼블릭 도메인) 사진만 자동으로 가져오고, 출처를 이미지와 캡션에 표기합니다. 언론사 보도사진은 자동으로 가져오지 않습니다. 정부 보도자료 사진(공공누리 1유형 등)이나 직접 찍은 사진은 편집 화면에서 **표지 사진 교체**로 넣고 출처를 적으세요.
- **동기부여 계정**: `assets/mindset/`에 넣은 사진(직접 촬영·AI 생성) → Pexels → Unsplash → Wikimedia 순으로 찾습니다.
- 수동생성은 캡쳐 속 내용을 읽어 **새로 쓰고**, 원문 문장이나 다른 계정의 이미지를 그대로 쓰지 않습니다. ('올린 이미지를 배경으로 사용'은 사용 권한이 있는 사진일 때만 켜세요.)

## 폰트
`fonts/` 폴더에 Pretendard Black 같은 굵은 폰트를 넣으면 뉴스 자막이 레퍼런스처럼 더 묵직해집니다. 자세한 건 `fonts/README.md`.

## 명령줄 (선택)
```bash
python -m instagen accounts
python -m instagen auto --account korea-news --sample
python -m instagen manual --account korea-news shot1.png shot2.png
python -m instagen analyze --account mindset
```

## 새 컨셉 추가
`instagen/concepts/base.py`의 안내를 따르면 됩니다. 컨셉은 '무엇을 쓸지'(수집 · 글 · 이미지)만 담당하고, 디자인은 계정 스타일(`instagen/core/template.py`)이 담당합니다.

## 테스트
```bash
python -m pytest -q
```
