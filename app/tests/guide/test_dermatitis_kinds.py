import pytest

from app.services.diagnosis_code_names import load_easy_names
from app.services.guide import generator, kdca_home_care
from app.services.guide.generator import merge_home_care_templates
from app.services.guide.kdca_home_care import docs_by_name
from app.services.guide.service import decide_group, disease_groups_of

ATOPY_ID = "derm.course.long"
AGES = (1, 3, 5, 8, 15)
PF = kdca_home_care.load_prefetched()


def ids(p):
    return {i["id"] for s in merge_home_care_templates(["dermatitis"], p)["sections"] for i in s["items"]}


@pytest.mark.parametrize("p", [{"diagnosis_user_input": "아토피 피부염"}, {"diagnosis_extracted": "L20"}])
def test_atopy_sentence_for_atopy(p):
    assert ATOPY_ID in ids(p)


@pytest.mark.parametrize(
    "p",
    [
        {"diagnosis_user_input": "기저귀 피부염"},
        {"diagnosis_user_input": "습진"},
        {"diagnosis_user_input": "피부염"},
        {"diagnosis_user_input": "두드러기"},
        {"diagnosis_extracted": "L22"},
        {"diagnosis_extracted": "L23"},
        {"diagnosis_extracted": "L24"},
        {"diagnosis_extracted": "L30"},
    ],
)
def test_no_atopy_sentence_for_other_dermatitis(p):
    assert ATOPY_ID not in ids(p)


@pytest.mark.parametrize("name", ["지루 피부염", "지루피부염"])
@pytest.mark.parametrize("age", AGES)
def test_seborrheic_gets_kdca_doc_not_template(name, age):
    # 코드 L21은 쉬운 병명을 넣기 전에도 질환군이 없어 여기서는 병명 입력만 확인한다.
    assert decide_group({"diagnosis_user_input": name}).groups == []
    assert [d.sn for d in docs_by_name(name, age, False, PF)] == [6880]


@pytest.mark.parametrize(
    ("name", "groups"), [("지루 피부염, 습진", ["dermatitis"]), ("지루 피부염, 아토피", ["dermatitis"])]
)
def test_seborrheic_with_other_dermatitis_keeps_template(name, groups):
    assert decide_group({"diagnosis_user_input": name}).groups == groups


@pytest.mark.parametrize("age", AGES)
def test_seborrheic_with_fever_keeps_fever_doc(age):
    assert 6951 in [d.sn for d in docs_by_name("지루 피부염, 열", age, False, PF)]


def test_dermatitis_other_codes_match_the_table():
    picked = {
        c for c, n in load_easy_names().items() if "dermatitis" in disease_groups_of(n) and not c.startswith("L20")
    }
    # L21 지루 피부염은 이름이 피부염 템플릿을 고르지 않지만(6880 원문) 아토피가 아닌 피부염이다 (PR 전 diff 검토)
    assert picked | {"L21"} == set(generator.DERMATITIS_OTHER_CODES)


@pytest.mark.parametrize("age", AGES)
def test_seborrheic_common_spelling_gets_kdca_doc(age):
    # '지루성 피부염'은 '지루'로 템플릿에서 빠지므로 6880을 찾아야 안내가 남는다 (PR 전 diff 검토)
    assert disease_groups_of("지루성 피부염") == []
    assert [d.sn for d in docs_by_name("지루성 피부염", age, False, PF)] == [6880]


def test_every_only_for_value_has_a_family():
    # 새 only_for 값이 갈래에 없으면 for_conditions가 늘 문장을 남긴다 (PR 전 diff 검토)
    import json

    families = set().union(*generator.CONDITION_FAMILIES)
    values: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            if "only_for" in x:
                values.update([x["only_for"]] if isinstance(x["only_for"], str) else x["only_for"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    for path in generator.TEMPLATE_DIR.glob("DATA-REF-006_*.json"):
        walk(json.loads(path.read_text(encoding="utf-8")))
    assert values and values <= families


@pytest.mark.parametrize(
    ("groups", "p"),
    [
        (["otitis_sinusitis"], {"diagnosis_user_input": "중이염, 피부염"}),
        (["asthma_rhinitis"], {"diagnosis_user_input": "천식, 습진"}),
        (["dental_care"], {"diagnosis_user_input": "충치, 피부염"}),
    ],
)
def test_other_dermatitis_does_not_change_other_templates(groups, p):
    base = {**p, "diagnosis_user_input": p["diagnosis_user_input"].split(",")[0]}
    assert merge_home_care_templates(groups, p) == merge_home_care_templates(groups, base)


def test_other_dermatitis_keeps_unknown_dental_sentences():
    # 보호자 답으로 치과 치료 후를 고르면 '피부염'이 있어도 신경치료 문장을 유지한다.
    base = merge_home_care_templates(["dental_care"], {"diagnosis_user_input": ""})
    assert merge_home_care_templates(["dental_care"], {"diagnosis_user_input": "피부염"}) == base
