"""쉬운 병명 소아 다빈도 2묶음 (26개) — 검수 근거: docs/references/쉬운병명_추가_검수표_2묶음_2026-12-22.md

1묶음(test_easy_names_pediatric_batch1.py)과 같은 꼴. 1묶음에서 '귀' 한 글자 낱말 때문에 뺀 B07 사마귀·H612 귀지떡을
넣었다(generator.EAR_LOOKALIKE_WORDS). 이름마다 가이드가 고르는 것과, 열이 안 나는 병 + '열'에 발열 문서가 남는지 고정한다.
"""

import pytest

from app.services.diagnosis_code_names import easy_name_of, load_easy_names, load_no_inherit_codes
from app.services.guide.disease_warnings import diseases_of
from app.services.guide.generator import conditions_of
from app.services.guide.kdca_doc_map import FEVERLESS_DOCS
from app.services.guide.kdca_home_care import FEVERLESS_EASY_CODES, allergy_hint_from, docs_by_name, load_prefetched
from app.services.guide.service import decide_group, disease_groups_of

BATCH2 = {
    "A04": "세균성 장감염",
    "B07": "사마귀",
    "B35": "백선증",
    "B353": "발 백선(무좀)",
    "H010": "안검염",
    "H045": "눈물길 협착",
    "H0452": "신생아 비루관 폐색",
    "H16": "각막염",
    "H612": "귀지떡",
    "J342": "비중격 편위",
    "J343": "코선반 비대",
    "K01": "매몰치·매복치",
    "K074": "부정교합",
    "K076": "턱관절 장애",
    "K58": "과민대장증후군",
    "L080": "농피증",
    "M542": "경추통",
    "M545": "요통",
    "M791": "근육통",
    "M796": "팔다리 통증",
    "N944": "월경통",
    "N946": "월경통",
    "R070": "목구멍 통증",
    "R42": "어지럼증",
    "S62": "손목·손 골절",
    "S92": "발 골절",
}
OPEN_FRACTURES = {
    "S6201", "S62111", "S62121", "S62171", "S62181", "S62191", "S62221", "S62231", "S62241", "S62251",
    "S62291", "S62321", "S62331", "S62341", "S62351", "S62391", "S6241", "S62521", "S62531", "S62571",
    "S62591", "S62621", "S62631", "S62641", "S62671", "S62691", "S6271", "S6281",
    "S9201", "S9211", "S92221", "S92231", "S92241", "S92281", "S92291", "S9231", "S9241", "S9251",
    "S9271", "S9291",
}  # fmt: skip
MYOFASCIAL = {f"M791{n}0" for n in range(10)}  # 근근막통증후군 (M791 '근육통' 아래) — 보류
NO_INHERIT_BATCH2 = {
    "H160", "H164",  # 각막궤양(응급도가 다름), 각막혈관신생(각막염이 아님)
    "H163",  # 간질 및 심부 각막염 — 보류
    "A043", "A047",  # 장출혈성 대장균(용혈요독증후군 위험), 클로스트리듐 디피실리 장결장염(항생제 관련)
    "K0762",  # 턱관절의 재발성 탈구 및 아탈구 — 보류
    "H0450", "H0451",  # 누관결석, 눈물점의 외번 ('눈물길 협착'이 아님)
    *OPEN_FRACTURES,  # 개방성 골절 (감염 위험으로 응급도가 다름)
    *MYOFASCIAL,
}  # fmt: skip

# 이름이 고르는 것: 질환군(병명 낱말), 세부 병 조건, 위험 신호. 2묶음 이름은 셋 다 없다
# ('세균성 장감염'은 '장염' 낱말이 없어 장염 질환군을, '목구멍 통증'은 감기 질환군을 켜지 않는다)
AGES = (1, 3, 5, 8, 15)

# 열이 날 수 있는 병: '열'을 그 병의 증상으로 보고 발열 문서를 따로 찾지 않는다. 나머지는 열이 안 나는 병
FEVER_DISEASES = {"A04", "L080", "R070"}


def test_batch2_names_are_in_the_table():
    table = load_easy_names()
    assert {code: table.get(code) for code in BATCH2} == BATCH2


def test_batch2_no_inherit_codes_are_in_the_list():
    assert len(NO_INHERIT_BATCH2) == 58
    assert NO_INHERIT_BATCH2 <= load_no_inherit_codes()


@pytest.mark.parametrize("code", BATCH2)
def test_name_picks_only_the_reviewed_group_condition_and_warning(code):
    name = BATCH2[code]
    prescription = {"diagnosis_user_input": name}
    assert disease_groups_of(name) == []
    assert decide_group(prescription).groups == []
    assert conditions_of(prescription) == set()
    assert all(diseases_of(prescription, years * 12) == [] for years in AGES)
    assert allergy_hint_from(name) is False


@pytest.mark.parametrize("age", AGES)
def test_wart_names_and_docs(age):
    prefetched = load_prefetched()
    assert [d.sn for d in docs_by_name("사마귀", age, False, prefetched)] == [6537]
    assert [d.sn for d in docs_by_name("물사마귀", age, False, prefetched)] == []  # B081 (B08 none)
    assert [d.sn for d in docs_by_name("발 백선(무좀)", age, False, prefetched)] == [5693]


@pytest.mark.parametrize("name", ["발목 염좌", "발가락 염좌", "손목 염좌", "팔꿈치 염좌", "무릎 염좌"])
def test_sprain_names_keep_their_doc(name):
    # 1묶음 염좌 이름은 FEVERLESS_DOCS에 5441을 더해도 그대로 염좌 문서만 받는다
    assert [d.sn for d in docs_by_name(name, 8, False, load_prefetched())] == [5441]


def test_feverless_lists_match_the_review():
    # 문서가 있는 열 안 나는 병(B07 사마귀 6537, B353 발 백선 5693, L21 지루 피부염 6880)은 문서로, 나머지는 코드로 적는다
    assert {6537, 5693, 6880} <= FEVERLESS_DOCS
    assert FEVERLESS_EASY_CODES == set(BATCH2) - FEVER_DISEASES - {"B07", "B353"}


@pytest.mark.parametrize("code", sorted(set(BATCH2) - FEVER_DISEASES))
def test_feverless_names_keep_fever_doc(code):
    sns = [d.sn for d in docs_by_name(f"{BATCH2[code]}, 열", 3, False, load_prefetched())]
    assert 6951 in sns


@pytest.mark.parametrize("code", sorted(FEVER_DISEASES))
def test_fever_disease_names_take_fever_as_their_symptom(code):
    assert 6951 not in [d.sn for d in docs_by_name(f"{BATCH2[code]}, 열", 3, False, load_prefetched())]


@pytest.mark.parametrize(
    ("diagnosis", "has_fever_doc"),
    [
        ("손에 사마귀, 열", True),  # 쉬운 병명 그대로가 아니라 글자로 찾는 경로 (FEVERLESS_DOCS 6537)
        ("어지럼증, 요통, 열", True),  # 열 안 나는 병끼리
        ("어지럼증, 세균성 장감염, 열", False),  # 열이 날 수 있는 병이 하나라도 있으면 '열'은 그 병의 증상
        ("발목 염좌, 열", True),  # 염좌 5441은 열이 나는 병이 아니다 (FEVERLESS_DOCS)
        ("손목 염좌, 미열", True),
        ("염좌, 열", True),  # 쉬운 병명이 아닌 글자로 찾는 경로
    ],
)
def test_fever_doc_with_text_and_mixed_names(diagnosis, has_fever_doc):
    assert (6951 in [d.sn for d in docs_by_name(diagnosis, 3, False, load_prefetched())]) is has_fever_doc


@pytest.mark.parametrize(("code", "name"), [("H0452", "신생아 비루관 폐색"), ("B353", "발 백선(무좀)")])
def test_own_name_wins_over_the_parent_name(code, name):
    # 5자리 H0452는 H045 '눈물길 협착', B353은 B35 '백선증'보다 자기 이름이 먼저다
    assert easy_name_of(code) == name


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("K0110", "매몰치·매복치"),
        ("K0118", "매몰치·매복치"),
        ("K0760", "턱관절 장애"),
        ("K0766", "턱관절 장애"),
        ("H161", "각막염"),
        ("H1612", "각막염"),
        ("H162", "각막염"),
        ("K581", "과민대장증후군"),
        ("B350", "백선증"),
        ("B359", "백선증"),
        ("A045", "세균성 장감염"),
        ("A049", "세균성 장감염"),
        ("S620", "손목·손 골절"),
        ("S6200", "손목·손 골절"),
        ("S6250", "손목·손 골절"),
        ("S920", "발 골절"),
        ("S9200", "발 골절"),
        ("H0453", "눈물길 협착"),
        ("H0456", "눈물길 협착"),
        ("M5456", "요통"),
        ("M5422", "경추통"),
        ("M7966", "팔다리 통증"),
        ("M7910", "근육통"),
        ("M79108", "근육통"),
    ],
)
def test_child_codes_inherit_batch2_name(code, name):
    assert easy_name_of(code) == name


@pytest.mark.parametrize("code", sorted(NO_INHERIT_BATCH2))
def test_blocked_codes_get_no_easy_name(code):
    assert easy_name_of(code) is None


@pytest.mark.parametrize(
    "code",
    [
        # 4자리에만 이름을 붙인 묶음: 같은 3자리 아래 다른 병은 그대로 빈칸
        "K07", "K070", "K073",  # 턱 크기·치아 위치 이상
        "H61", "H610", "H611",  # 외이 연골막염·귓바퀴 장애
        "H01", "H011",
        "J34", "J340", "J341",  # 코 농양, 부비동 낭
        "H04", "H043", "H044",  # 눈물길 염증
        "M54", "M541", "M543",  # 신경뿌리병증, 좌골신경통
        "M79", "M797",  # 섬유근통
        "R07", "R074",  # 흉통
        "N94", "N940", "N945",  # 배란통, 이차성 월경통
        "L08", "L081",
        "M65", "S02", "S33", "S13", "E22", "K03", "K04", "J39",  # 뺀 후보
        "L21", "L211",  # 지루 피부염: 피부염 템플릿(아토피 문장) 때문에 이번에 뺐다
    ],
)  # fmt: skip
def test_codes_beside_four_digit_names_stay_blank(code):
    assert easy_name_of(code) is None
