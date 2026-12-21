"""쉬운 병명 소아 다빈도 1묶음 (30개) — 검수 근거: docs/references/쉬운병명_추가_검수표_2026-12-14.md

쉬운 병명은 확인 화면 병명 칸에 미리 채워지고, 보호자가 그대로 확정하면 diagnosis_user_input이 되어 가이드 질환군·
세부 병 조건·위험 신호를 고른다. 이름마다 그 결과를 고정해 두어, 이름이 엉뚱한 템플릿을 켜지 않게 한다.
"""

import pytest

from app.services.diagnosis_code_names import easy_name_of, load_easy_names, load_no_inherit_codes
from app.services.guide.disease_warnings import diseases_of
from app.services.guide.generator import conditions_of
from app.services.guide.kdca_home_care import kdca_home_care_template
from app.services.guide.service import decide_group, disease_groups_of

BATCH1 = {
    "K02": "충치",
    "K05": "잇몸병(치주질환)",
    "H52": "굴절이상(근시, 원시, 난시)",
    "K29": "위염",
    "K21": "위식도역류질환",
    "K30": "소화불량",
    "L03": "연조직염(봉와직염)",
    "L02": "종기",
    "B00": "헤르페스감염증(단순포진)",
    "H50": "사시",
    "B30": "바이러스 결막염",
    "J22": "급성 하기도감염",
    "J36": "편도주위농양",
    "L04": "급성 림프절염",
    "R51": "두통",
    "K006": "치아맹출장애",
    "S934": "발목 염좌",
    "S935": "발가락 염좌",
    "S936": "발 염좌",
    "S635": "손목 염좌",
    "S636": "손가락 염좌",
    "S637": "손 염좌",
    "S534": "팔꿈치 염좌",
    "S834": "무릎 염좌",
    "S835": "무릎 염좌",
    "S836": "무릎 염좌",
    "E301": "성조숙증",
    "N390": "요로감염",
    "J351": "편도 비대",
    "J352": "아데노이드 비대",
}
NO_INHERIT_BATCH1 = {
    "B000", "B003", "B004", "B005", "B007", "B008",  # 헤르페스습진·수막염·뇌염·눈병·파종성·기타 (연결표 none)
    "B303",  # 급성 유행성 출혈성 결막염 (연결표 none, #172 리뷰: 5270의 기간·잠복기 문장을 확인할 수 없음)
    "H524", "H525",  # 노년시, 조절의 장애 (연결표 none)
    "K298", "K299",  # 십이지장염, 위십이지장염 ('위염'이 아님)
    "K290", "K292",  # 급성 출혈성 위염(응급도가 가려짐), 알코올성 위염(원인 맥락이 다름) — 보류
    "K0500", "K052",  # 급성 연쇄알균치은구내염, 급성 치주염(치주농양·급성 치관주위염) — 응급도가 다름
    "L020", "L032", "L0332",  # 얼굴의 종기, 얼굴·배꼽의 연조직염 (연결표 none)
    "S8342", "S8343", "S8352", "S8353",  # 무릎 인대 파열 (연결표 none)
}  # fmt: skip

# 이름이 고르는 것: 질환군(병명 낱말), 세부 병 조건, 위험 신호. 여기 없는 이름은 셋 다 없다
# K02 '충치'는 이름만 적어도 치과 치료 후 질환군이 된다 (#182: 병명 낱말에 '충치')
GROUPS = {"B30": ["conjunctivitis"], "K02": ["dental_care"]}
CONDITIONS = {"K02": {"caries"}}
WARNINGS = {"B30": ["conjunctivitis"]}


def test_batch1_names_are_in_the_table():
    table = load_easy_names()
    assert {code: table.get(code) for code in BATCH1} == BATCH1


def test_batch1_no_inherit_codes_are_in_the_list():
    assert NO_INHERIT_BATCH1 <= load_no_inherit_codes()


@pytest.mark.parametrize("code", BATCH1)
def test_name_picks_only_the_reviewed_group_condition_and_warning(code):
    name = BATCH1[code]
    assert disease_groups_of(name) == GROUPS.get(code, [])
    assert conditions_of({"diagnosis_user_input": name}) == CONDITIONS.get(code, set())
    assert diseases_of({"diagnosis_user_input": name}, 60) == WARNINGS.get(code, [])


# CONDITION_WORDS의 '귀'는 한 글자라 '사마귀'·'귀지'·'기저귀'도 중이염으로 잡는다. 고칠 때까지 B07·H612는 넣지 않는다.
# L22 '기저귀 피부염'은 이 묶음 전(프론트 표)부터 있던 이름이라 예외로 두고, 고칠 일로 남긴다 (검수표 '남은 일')
EAR_WORD_KNOWN = {"L22": "기저귀 피부염"}


def test_no_name_has_the_one_letter_ear_word():
    with_ear = {code: name for code, name in load_easy_names().items() if "귀" in name}
    assert with_ear == EAR_WORD_KNOWN


def test_known_ear_word_name_still_turns_on_otitis():
    # 위 예외가 실제로 중이염 조건을 켜는지 (CONDITION_WORDS를 고치면 이 테스트를 지우고 예외도 비운다)
    assert conditions_of({"diagnosis_user_input": EAR_WORD_KNOWN["L22"]}) == {"otitis"}


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("K219", "위식도역류질환"),  # 이 표를 넓힌 계기: 확인 화면 병명 칸이 비던 처방
        ("K210", "위식도역류질환"),
        ("K297", "위염"),
        ("H520", "굴절이상(근시, 원시, 난시)"),
        ("H5221", "굴절이상(근시, 원시, 난시)"),
        ("H505", "사시"),  # 사위: KCD에서 기타 사시 아래, 사시 문서 대상
        ("H506", "사시"),  # 기계적 사시: 막으면 사시 문서(6772) 연결까지 끊겨 이번에는 유지
        ("L0300", "연조직염(봉와직염)"),
        ("L0211", "종기"),
        ("B002", "헤르페스감염증(단순포진)"),
        ("B009", "헤르페스감염증(단순포진)"),
        ("B302", "바이러스 결막염"),
        ("K051", "잇몸병(치주질환)"),
        ("K0509", "잇몸병(치주질환)"),  # 급성 치은염 중 막은 K0500 옆 코드는 그대로
        ("K053", "잇몸병(치주질환)"),
        ("K0063", "치아맹출장애"),
        ("S9340", "발목 염좌"),
        ("S6351", "손목 염좌"),
        ("S5341", "팔꿈치 염좌"),
        ("S8341", "무릎 염좌"),
        ("S8350", "무릎 염좌"),
        ("S8359", "무릎 염좌"),
    ],
)
def test_child_codes_inherit_batch1_name(code, name):
    assert easy_name_of(code) == name


@pytest.mark.parametrize(
    "code",
    [
        *sorted(NO_INHERIT_BATCH1),
        "B0050",  # 막은 코드 아래 코드도 (B005 헤르페스바이러스눈병 → 홍채섬모체염)
        "H5250",
        "L0200",
        "L0201",
        "S83420",  # 코드표에 없는 더 긴 코드도 막힌 코드 아래면 물려받지 않는다
        "K0520",  # 치주농양 (K052 아래)
        "K0522",  # 급성 치관주위염 (K052 아래)
    ],
)
def test_blocked_codes_get_no_easy_name(code):
    assert easy_name_of(code) is None


@pytest.mark.parametrize(
    "code",
    [
        # 4자리에만 이름을 붙인 묶음: 같은 3자리 아래 다른 병은 그대로 빈칸
        "S93", "S930", "S932", "S9330",  # 발목 탈구·인대 파열
        "S63", "S630", "S634",  # 손목 탈구, 손가락 인대 파열
        "S53", "S530", "S532",  # 요골머리 탈구, 측부인대 파열
        "S83", "S830", "S832", "S837",  # 무릎 탈구, 반달연골 찢김, 다발성 손상
        "K00", "K001", "K007",  # 과잉치, 생치증후군
        "E30", "E300",  # 사춘기지연
        "N39", "N391", "N3940",  # 단백뇨, 요실금
        "J35", "J350", "J353",  # 만성 편도염(감기 템플릿이 켜져 뺌), 편도·아데노이드 비대
    ],
)  # fmt: skip
def test_codes_beside_four_digit_names_stay_blank(code):
    assert easy_name_of(code) is None


@pytest.mark.parametrize("code", ["K05", "K051", "K006", "K0063"])
@pytest.mark.parametrize("hospital", [None, "튼튼치과의원", "OO소아청소년과의원"])
def test_dental_names_keep_no_group_and_the_same_question(code, hospital):
    # 치과 치료 후 템플릿은 K02·K04 기호로만 붙는다. 쉬운 병명이 붙어도 질환군은 없고, 발치 질문(when_codes)은 그대로
    d = decide_group({"diagnosis_extracted": code, "hospital_name": hospital})
    assert d.groups == []
    assert [q["id"] for q in d.questions] == ["tooth_extraction.today"]


def test_viral_conjunctivitis_code_gets_conjunctivitis_template():
    assert decide_group({"diagnosis_extracted": "B30"}).groups == ["conjunctivitis"]
    # 다른 병과 같이 처방되면 적힌 기호 순서로 합친다 (H10 결막염과 같음)
    assert decide_group({"diagnosis_extracted": "J00, B30"}).groups == ["cold_bronchitis", "conjunctivitis"]


@pytest.mark.parametrize("age", [1, 3, 5, 8, 15])
def test_acute_hemorrhagic_conjunctivitis_gets_no_conjunctivitis_template(age):
    # B303은 막아서 '바이러스 결막염'을 물려받지 않는다: 결막염 질환군·템플릿('2주' 문장)도, 질병관리청 5270 문장도 없다 (#172 리뷰)
    assert easy_name_of("B303") is None
    rx = {"diagnosis_extracted": "B303", "diagnosis_user_input": ""}
    assert decide_group(rx).groups == []
    assert kdca_home_care_template(rx, age * 12) is None
    assert decide_group({"diagnosis_extracted": "J00, B303"}).groups == ["cold_bronchitis"]
