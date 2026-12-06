"""카드뉴스에 많이 쓰는 무료 한글 폰트 목록 (모두 상업적 이용 가능).

대부분 SIL OFL 1.1. 'license'가 적힌 폰트는 제작처의 자체 무료 라이선스로, 이미지·영상·웹 사용은 되지만
폰트 파일 자체를 판매하거나 고쳐서 배포하면 안 된다.

`python -m instagen fonts` 또는 화면의 '무료 폰트 내려받기'로 fonts/ 폴더에 받는다.
weights: 굵기 이름 → (파일명, URL, 가변폰트면 wght 값)
"""
from __future__ import annotations

GF = "https://raw.githubusercontent.com/google/fonts/main/ofl"
PRET = "https://raw.githubusercontent.com/orioncactus/pretendard/main/packages/pretendard/dist/public/static"
NOON = "https://raw.githubusercontent.com/projectnoonnu"
SUIT = "https://raw.githubusercontent.com/sun-typeface/SUIT/main/fonts/static/otf"


def _gf(folder: str, file: str) -> tuple[str, str]:
    return file.replace("%5B", "[").replace("%5D", "]"), f"{GF}/{folder}/{file}"


# key: {label, category, weights: {black|bold|regular: (file, url, wght or None)}}
CATALOG: dict[str, dict] = {
    "pretendard": {"label": "Pretendard 프리텐다드", "category": "고딕", "weights": {
        "black": ("Pretendard-Black.otf", f"{PRET}/Pretendard-Black.otf", None),
        "bold": ("Pretendard-Bold.otf", f"{PRET}/Pretendard-Bold.otf", None),
        "regular": ("Pretendard-Regular.otf", f"{PRET}/Pretendard-Regular.otf", None)}},
    "suit": {"label": "SUIT 수트", "category": "고딕", "weights": {
        "black": ("SUIT-Heavy.otf", f"{SUIT}/SUIT-Heavy.otf", None),
        "bold": ("SUIT-Bold.otf", f"{SUIT}/SUIT-Bold.otf", None),
        "regular": ("SUIT-Regular.otf", f"{SUIT}/SUIT-Regular.otf", None)}},
    "notosans": {"label": "Noto Sans KR 본고딕", "category": "고딕", "weights": {
        "black": (*_gf("notosanskr", "NotoSansKR%5Bwght%5D.ttf"), 900),
        "bold": (*_gf("notosanskr", "NotoSansKR%5Bwght%5D.ttf"), 700),
        "regular": (*_gf("notosanskr", "NotoSansKR%5Bwght%5D.ttf"), 400)}},
    "gothica1": {"label": "Gothic A1 고딕A1", "category": "고딕", "weights": {
        "black": (*_gf("gothica1", "GothicA1-Black.ttf"), None),
        "bold": (*_gf("gothica1", "GothicA1-Bold.ttf"), None),
        "regular": (*_gf("gothica1", "GothicA1-Regular.ttf"), None)}},
    "ibmplex": {"label": "IBM Plex Sans KR", "category": "고딕", "weights": {
        "black": (*_gf("ibmplexsanskr", "IBMPlexSansKR-Bold.ttf"), None),
        "bold": (*_gf("ibmplexsanskr", "IBMPlexSansKR-SemiBold.ttf"), None),
        "regular": (*_gf("ibmplexsanskr", "IBMPlexSansKR-Regular.ttf"), None)}},
    "nanumgothic": {"label": "나눔고딕", "category": "고딕", "weights": {
        "black": (*_gf("nanumgothic", "NanumGothic-ExtraBold.ttf"), None),
        "bold": (*_gf("nanumgothic", "NanumGothic-Bold.ttf"), None),
        "regular": (*_gf("nanumgothic", "NanumGothic-Regular.ttf"), None)}},
    "blackhansans": {"label": "검은고딕 Black Han Sans", "category": "제목용", "weights": {
        "black": (*_gf("blackhansans", "BlackHanSans-Regular.ttf"), None)}},
    "dohyeon": {"label": "배민 도현체", "category": "제목용", "weights": {
        "black": (*_gf("dohyeon", "DoHyeon-Regular.ttf"), None)}},
    "jua": {"label": "배민 주아체", "category": "제목용", "weights": {
        "black": (*_gf("jua", "Jua-Regular.ttf"), None)}},
    "gugi": {"label": "구기체", "category": "제목용", "weights": {
        "black": (*_gf("gugi", "Gugi-Regular.ttf"), None)}},
    "sunflower": {"label": "해바라기체 Sunflower", "category": "제목용", "weights": {
        "black": (*_gf("sunflower", "Sunflower-Bold.ttf"), None),
        "regular": (*_gf("sunflower", "Sunflower-Light.ttf"), None)}},
    "orbit": {"label": "오르빗 Orbit", "category": "제목용", "weights": {
        "black": (*_gf("orbit", "Orbit-Regular.ttf"), None)}},
    "nanummyeongjo": {"label": "나눔명조", "category": "명조", "weights": {
        "black": (*_gf("nanummyeongjo", "NanumMyeongjo-ExtraBold.ttf"), None),
        "bold": (*_gf("nanummyeongjo", "NanumMyeongjo-Bold.ttf"), None),
        "regular": (*_gf("nanummyeongjo", "NanumMyeongjo-Regular.ttf"), None)}},
    "notoserif": {"label": "Noto Serif KR 본명조", "category": "명조", "weights": {
        "black": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 900),
        "bold": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 700),
        "regular": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 400)}},
    "gowunbatang": {"label": "고운바탕", "category": "명조", "weights": {
        "black": (*_gf("gowunbatang", "GowunBatang-Bold.ttf"), None),
        "regular": (*_gf("gowunbatang", "GowunBatang-Regular.ttf"), None)}},
    "hahmlet": {"label": "함렡 Hahmlet", "category": "명조", "weights": {
        "black": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 900),
        "bold": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 700),
        "regular": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 400)}},
    "songmyung": {"label": "송명체", "category": "명조", "weights": {
        "black": (*_gf("songmyung", "SongMyung-Regular.ttf"), None)}},
    "gowundodum": {"label": "고운돋움", "category": "감성", "weights": {
        "black": (*_gf("gowundodum", "GowunDodum-Regular.ttf"), None)}},
    "yeonsung": {"label": "연성체", "category": "감성", "weights": {
        "black": (*_gf("yeonsung", "YeonSung-Regular.ttf"), None)}},
    "dongle": {"label": "동글체", "category": "감성", "weights": {
        "black": (*_gf("dongle", "Dongle-Bold.ttf"), None),
        "regular": (*_gf("dongle", "Dongle-Regular.ttf"), None)}},
    "gaegu": {"label": "개구체", "category": "손글씨", "weights": {
        "black": (*_gf("gaegu", "Gaegu-Bold.ttf"), None),
        "regular": (*_gf("gaegu", "Gaegu-Regular.ttf"), None)}},
    "nanumpen": {"label": "나눔손글씨 펜", "category": "손글씨", "weights": {
        "black": (*_gf("nanumpenscript", "NanumPenScript-Regular.ttf"), None)}},
    "dokdo": {"label": "독도체", "category": "손글씨", "weights": {
        "black": (*_gf("dokdo", "Dokdo-Regular.ttf"), None)}},
    "chosungs": {"label": "조선궁서체", "category": "붓글씨", "license": "조선일보 무료 폰트 (개인·기업 무료)",
                 "weights": {"black": ("ChosunGs.woff",
                                       f"{NOON}/noonfonts_20-04/master/ChosunGs.woff", None)}},
    "yisunshin": {"label": "이순신체 Regular", "category": "붓글씨", "license": "아산시 무료 폰트 (상업 이용 가능)",
                  "weights": {"black": ("YiSunShinRegular.woff",
                                        f"{NOON}/noonfonts_two/master/YiSunShinRegular.woff", None)}},
    "nanumbrush": {"label": "나눔손글씨 붓", "category": "붓글씨", "weights": {
        "black": (*_gf("nanumbrushscript", "NanumBrushScript-Regular.ttf"), None)}},
    "eastseadokdo": {"label": "동해독도체 (거친 붓)", "category": "붓글씨", "weights": {
        "black": (*_gf("eastseadokdo", "EastSeaDokdo-Regular.ttf"), None)}},
    "bnwpicture": {"label": "흑백사진체 (거친 질감)", "category": "붓글씨", "weights": {
        "black": (*_gf("blackandwhitepicture", "BlackAndWhitePicture-Regular.ttf"), None)}},
    "notoserif_heavy": {"label": "본명조 Black (굵은 명조)", "category": "명조", "weights": {
        "black": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 900),
        "bold": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 900),
        "regular": (*_gf("notoserifkr", "NotoSerifKR%5Bwght%5D.ttf"), 600)}},
    "hahmlet_heavy": {"label": "함렡 Black (굵은 명조)", "category": "명조", "weights": {
        "black": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 900),
        "bold": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 900),
        "regular": (*_gf("hahmlet", "Hahmlet%5Bwght%5D.ttf"), 600)}},
}

DEFAULT_TITLE = "pretendard"
DEFAULT_BODY = "pretendard"
