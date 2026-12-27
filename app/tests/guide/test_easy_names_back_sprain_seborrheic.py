"""허리 염좌(S335)·지루 피부염(L21) 쉬운 병명과 연결표 줄 — 검수 근거: docs/drug-data/references/2026-12-22_쉬운병명_추가_검수표_염좌_지루피부염_thgPwls98.md

허리 염좌는 연결표 S335 줄(5441)을 먼저 두어, 이름으로 찾아도 글자로 찾던 염좌 문서가 빠지지 않게 했다. 팔다리용 문장
(압박·심장보다 높게·'주로 발목이나 무릎')은 이 줄에서 쓰지 않는다. 지루 피부염은 피부염 템플릿 대신 6880 원문을 받는다.
"""

import pytest

from app.services.chat import rag
from app.services.diagnosis_code_names import easy_name_of, load_easy_names
from app.services.guide.kdca_doc_map import docs_for
from app.services.guide.kdca_home_care import (
    docs_by_name,
    fallback_template,
    is_neck_sprain,
    kdca_home_care_template,
    load_prefetched,
)
from app.services.guide.service import decide_group

BATCH3 = {"S335": "허리 염좌", "L21": "지루 피부염"}
AGES = (1, 3, 5, 8, 15)
LIMB_WORDS = ("압박하는", "심장보다", "주로 발목이나 무릎")
PF = load_prefetched()


def texts(code: str, age: int) -> list[str]:
    tpl = kdca_home_care_template({"diagnosis_extracted": code}, age * 12, PF) or {}
    return [i["text"] for s in tpl.get("sections", []) for i in s["items"]]


def test_batch3_names_are_in_the_table():
    table = load_easy_names()
    assert {code: table.get(code) for code in BATCH3} == BATCH3


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_gets_sprain_doc_by_code_and_name(age):
    assert [(d.code, d.sn) for d in docs_for(["S335"], age)] == [("S335", 5441)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌", age, False, PF)] == [("S335", 5441)]
    assert [d.sn for d in docs_by_name("허리 염좌, 열", age, False, PF)] == [5441, 6951]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["요추 염좌", "급성 허리 염좌", "허리 염좌"])
def test_back_sprain_words_pick_back_row(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S335", 5441)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["허리 염좌, 발목 염좌", "발목 염좌, 허리 염좌", "급성 허리 염좌, 발목 염좌"])
def test_back_and_ankle_sprain_keeps_limb_sentences(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["발목 염좌", "염좌", "요추 염좌, 급성 손목 염좌", "허리와 무릎의 염좌"])
def test_sprain_text_keeps_default_row(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_row_reads_words_not_letters(age):
    # '발열'의 '발'은 '발 염좌'(S936)가 아니고, 부정한 '허리'는 허리 줄을 고르지 않는다 (PR 전 diff 검토)
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌, 발열", age, False, PF)] == [("S335", 5441), ("R50", 6951)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌 아님, 염좌", age, False, PF)] == [("S934", 5441)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌, 발 염좌", age, False, PF)] == [("S936", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_wider_sprain_row_keeps_first_position(age):
    docs = docs_by_name("허리 염좌, 열, 발목 염좌", age, False, PF)
    assert [d.sn for d in docs] == [5441, 6951]
    assert docs[0].code == "S934"


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_row_skips_limb_sentences(age):
    back = texts("S335", age)
    assert len(back) == 5  # 안정기간·얼음 직접 닿지 않게·온열치료 하지 않기·재활·얼음찜질 (PR 전 diff 검토)
    assert any("안정기간" in t for t in back)
    by_name = kdca_home_care_template({"diagnosis_user_input": "허리 염좌"}, age * 12, PF) or {}
    assert [i["text"] for s in by_name.get("sections", []) for i in s["items"]] == back
    assert not any(w in t for t in back for w in LIMB_WORDS)
    assert len(texts("S934", age)) == 8  # 발목 염좌 줄은 그대로


@pytest.mark.parametrize("code", ["S3350", "S3351"])
def test_back_sprain_children_inherit(code):
    assert easy_name_of(code) == "허리 염좌"


@pytest.mark.parametrize("code", ["S33", "S330", "S331", "S3310", "S334", "S336", "S337", "S13", "S130", "S135"])
def test_dislocation_and_other_codes_stay_blank(code):
    # 탈구·디스크 파열은 이름도 문서도 없다
    assert easy_name_of(code) is None
    assert docs_for([code], 3) == []


@pytest.mark.parametrize("code", ["S134", "S1340", "S13.6", "S136"])
def test_neck_sprain_code_gets_sprain_doc_without_name(code):
    # 목 염좌 기호는 염좌 문서를 받되 쉬운 병명은 아직 없다 (12-25)
    assert easy_name_of(code) is None
    assert [d.sn for d in docs_for([code], 3)] == [5441]


# 팔다리용 문장에만 있는 말. 목 염좌에는 나오지 않아야 한다
NOT_FOR_NECK = ("압박", "심장보다", "주로 발목")


def test_neck_sprain_text_still_finds_sprain_doc():
    # 목 염좌는 이름을 미뤘다. 글로 적으면 지금처럼 글자로 5441(발목 줄)을 찾는다
    assert [(d.code, d.sn) for d in docs_by_name("목 염좌", 3, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_seborrheic_code_with_easy_name_keeps_kdca_doc(age):
    # 이름이 붙어도(④ 쉬운 병명 단계) 피부염 템플릿을 고르지 않고 6880 원문을 받는다
    assert decide_group({"diagnosis_extracted": "L21"}).groups == []
    assert [d.sn for d in docs_for(["L21"], age)] == [6880]
    seb = texts("L21", age)
    assert len(seb) == 3
    assert not any("치료는 환자의" in t or "억지로 벗겨내는" in t for t in seb)


@pytest.mark.parametrize("code", ["L210", "L211", "L218", "L219"])
def test_seborrheic_children_inherit(code):
    assert easy_name_of(code) == "지루 피부염"


@pytest.mark.parametrize(
    ("name", "codes"),
    [
        ("목 염좌", None),
        ("경추 염좌", None),
        ("경추부의 염좌", None),
        ("목 부위 염좌", None),
        ("목뼈 염좌", None),
        ("목 인대 염좌", None),
        ("경추 인대 염좌", None),
        ("목과 발목 염좌", None),
        ("목 관절 및 인대의 염좌", None),
        ("목 염좌, 발목 염좌", None),
        ("발목 염좌 아님, 목 염좌", None),
        ("경추 부위 염좌", None),
        ("목 관절의 염좌", None),
        ("경추의 염좌 및 긴장", None),
        ("목과 등 염좌", None),
        ("목과 발목/손목 염좌", None),
        ("목의 긴장 및 염좌", None),
        ("경추부 긴장 및 염좌", None),
        ("경추부 관절 및 인대의 염좌", None),
        ("목 부위 관절의 염좌", None),
        ("목 근육 염좌", None),
        ("목/발목 염좌", None),
        ("목·발목 염좌", None),
        (None, "S134"),
        (None, "S134,S934"),
        (None, "S136,S934"),
        (None, "S13.60,S934"),
    ],
)
def test_neck_sprain_gets_no_compression(name, codes):
    rx = {"diagnosis_user_input": name, "diagnosis_extracted": codes}
    tpl = kdca_home_care_template(rx, 36, PF) or {}
    for section in tpl.get("sections", []):
        assert not any(any(w in i["text"] for w in NOT_FOR_NECK) for i in section["items"])


@pytest.mark.parametrize(
    ("name", "codes"),
    [("목 염좌", None), ("경추 염좌", None), (None, "S134,S934"), (None, "S134"), (None, "S136"), ("목 염좌", "S134")],
)
def test_neck_sprain_keeps_rest_and_ice(name, codes):
    # 압박만 빼고 안정, 얼음, 온열 금지 문장은 남긴다 (12-25)
    rx = {"diagnosis_user_input": name, "diagnosis_extracted": codes}
    tpl = kdca_home_care_template(rx, 36, PF)
    home = [i["text"] for s in fallback_template(tpl)["sections"] if s["key"] == "home" for i in s["items"]]
    assert len(home) == 5
    assert all(any(w in t for t in home) for w in ("안정기간", "얼음", "온열"))


@pytest.mark.parametrize(
    "name",
    [
        "발목 염좌",
        "손목의 염좌",
        "팔목 염좌",
        "발목 염좌, 목 통증",
        "목 염좌 아님, 발목 염좌",
        "목감기, 발목 염좌",
        "발목 관절 및 인대의 염좌",
        "손목과 발목 염좌",
        "목 관절 및 인대의 염좌 아님, 발목 염좌",
        "목과 발목 염좌 아님, 손목 염좌",
        "목과 허리 염좌(없음), 발목 염좌",
        "목과 어깨 통증, 발목 염좌",
        "목과 발열 동반 발목 염좌",
    ],
)
def test_limb_sprain_keeps_doc(name):
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 36, PF)
    assert "KDCA-5441" in tpl["sources"]


@pytest.mark.parametrize(
    ("name", "codes"),
    [("목 염좌", []), (None, ["S134", "S934"]), (None, ["S136", "S934"]), (None, ["S134"]), (None, ["S136"])],
)
def test_neck_sprain_chat(name, codes):
    text = " ".join(p.text for p in rag.kdca_passages(codes, 36, False, name) if p.id.startswith("K5441-"))
    assert "얼음" in text
    assert not any(w in text for w in NOT_FOR_NECK)


@pytest.mark.parametrize("name", ["발목 염좌", "목과 어깨 통증, 발목 염좌"])
def test_limb_sprain_chat_keeps_doc(name):
    assert any(p.id.startswith("K5441-") for p in rag.kdca_passages([], 36, False, name))


@pytest.mark.parametrize(
    "name",
    [
        "어깨 염좌",
        "어깨관절의 염좌 및 긴장",
        "턱 염좌",
        "등 염좌",
        "흉추의 염좌",
        "어깨와 발목 염좌",
        "발목 염좌, 어깨 염좌",
    ],
)
def test_other_sites_get_no_compression(name):
    # 어깨, 턱, 등, 흉추도 전용 문서가 없어 목과 같이 압박, 올려 두기를 뺀다 (12-25)
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    home = [i["text"] for s in fallback_template(tpl)["sections"] if s["key"] == "home" for i in s["items"]]
    assert len(home) == 3
    assert not any(w in t for t in home for w in NOT_FOR_NECK)
    chat = " ".join(p.text for p in rag.kdca_passages([], 96, False, name) if p.id.startswith("K5441-"))
    assert chat and not any(w in chat for w in NOT_FOR_NECK)


@pytest.mark.parametrize("code", ["S034", "S0340", "S233", "S434", "S43.4", "S435", "S436", "S437"])
def test_other_site_code_gets_rest_and_ice(code):
    # 어깨, 턱, 흉추 기호만 있어도 염좌 문서의 안정, 얼음, 온열 금지 문장을 쓴다 (12-25)
    tpl = kdca_home_care_template({"diagnosis_extracted": code}, 96, PF)
    home = [i["text"] for s in fallback_template(tpl)["sections"] if s["key"] == "home" for i in s["items"]]
    assert len(home) == 3
    assert all(any(w in t for t in home) for w in ("안정기간", "얼음", "온열"))
    chat = " ".join(p.text for p in rag.kdca_passages([code], 96, False, None) if p.id.startswith("K5441-"))
    assert "얼음" in chat and not any(w in chat for w in NOT_FOR_NECK)


def test_other_site_code_with_ankle_code_gets_no_compression():
    tpl = kdca_home_care_template({"diagnosis_extracted": "S434,S934"}, 96, PF)
    assert not any(w in i["text"] for s in tpl["sections"] for i in s["items"] for w in NOT_FOR_NECK)


@pytest.mark.parametrize("name", ["손등 염좌", "발등 염좌", "발목 염좌 등", "어깨 염좌 아님, 발목 염좌"])
def test_limb_words_keep_compression(name):
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    assert any("압박" in i["text"] for s in tpl["sections"] for i in s["items"])


NECK_ONLY = ("2~3일이 지난 후에는 온열요법", "무리하게 도수 치료")


@pytest.mark.parametrize(("name", "codes"), [("목 염좌", None), (None, "S134"), (None, "S136,S934")])
def test_neck_sprain_gets_neck_sentences(name, codes):
    # 「염좌」 '대상별 맞춤 정보'의 경부(목) 염좌 문장 (12-25)
    tpl = kdca_home_care_template({"diagnosis_user_input": name, "diagnosis_extracted": codes}, 96, PF)
    home = " ".join(i["text"] for s in fallback_template(tpl)["sections"] if s["key"] == "home" for i in s["items"])
    assert all(w in home for w in NECK_ONLY)
    chat = " ".join(p.text for p in rag.kdca_passages([codes] if codes == "S134" else [], 96, False, name))
    if codes != "S136,S934":
        assert all(w in chat for w in NECK_ONLY)


@pytest.mark.parametrize(
    ("name", "codes"), [("발목 염좌", None), ("어깨 염좌", None), ("허리 염좌", None), (None, "S434"), (None, "S934")]
)
def test_other_sprains_get_no_site_section(name, codes):
    # 부위별 설명 절의 다른 부위 문장(목, 손가락, 발목 고정 등)이 섞이지 않는다
    words = (*NECK_ONLY, "동반 테이프", "중립(90도)")
    tpl = kdca_home_care_template({"diagnosis_user_input": name, "diagnosis_extracted": codes}, 96, PF)
    assert not any(w in i["text"] for s in tpl["sections"] for i in s["items"] for w in words)
    chat = " ".join(p.text for p in rag.kdca_passages([codes] if codes else [], 96, False, name))
    assert not any(w in chat for w in words)


@pytest.mark.parametrize("name", ["경부 염좌", "경부의 염좌 및 긴장", "경부 및 요부 염좌"])
def test_neck_sprain_written_as_gyeongbu(name):
    # '경부'도 목이다 (#288 리뷰)
    assert is_neck_sprain(name, [])
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    home = " ".join(i["text"] for s in fallback_template(tpl)["sections"] if s["key"] == "home" for i in s["items"])
    assert "압박" not in home
    assert all(w in home for w in NECK_ONLY)


@pytest.mark.parametrize("name", ["등쪽 염좌", "흉부 염좌", "견부 염좌", "견갑부 염좌", "악관절 염좌"])
def test_other_site_words_get_no_compression(name):
    assert not is_neck_sprain(name, [])
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    assert not any("압박" in i["text"] for s in tpl["sections"] for i in s["items"])


@pytest.mark.parametrize("name", ["발등쪽 염좌", "손등쪽 염좌", "대퇴 경부 염좌", "경부염좌 아님, 발목 염좌"])
def test_words_that_look_like_other_sites_keep_compression(name):
    assert not is_neck_sprain(name, [])
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    assert any("압박" in i["text"] for s in tpl["sections"] for i in s["items"])


@pytest.mark.parametrize(
    "name",
    [
        "무릎 등 염좌",
        "발목 등의 염좌",
        "무릎관절 등 염좌",
        "발목 및 무릎 등 염좌",
        "손목 등 다발성 염좌",
        "발목 등쪽 염좌",
    ],
)
def test_deung_after_a_limb_is_not_the_back(name):
    # '등'이 '그 밖에'라는 뜻이거나 팔다리의 바깥면이면 등 부위가 아니다 (#288 리뷰)
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    assert any("압박" in i["text"] for s in tpl["sections"] for i in s["items"])


@pytest.mark.parametrize(
    "name", ["등 염좌", "무릎 및 등 염좌", "무릎, 등 염좌", "무릎/등 염좌", "목 등 염좌", "어깨 등 염좌"]
)
def test_back_neck_shoulder_still_get_no_compression(name):
    assert is_neck_sprain(name, []) == name.startswith("목")
    tpl = kdca_home_care_template({"diagnosis_user_input": name}, 96, PF)
    assert not any("압박" in i["text"] for s in tpl["sections"] for i in s["items"])
