"""보관 문장의 부정 표현과 하이드라섹산 10mg·30mg 문서 (남은 문제 73·74·72). LLM·API는 부르지 않는다."""

import pytest

from app.services.guide import service
from app.services.guide.drug_reference import DrugRefIndex, summarize
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.pharmacy_bag import storage_conflicts_with_caution, storage_with_caution
from app.services.guide.storage_wording import bag_storage_words, storage_printed_in_usage

HOW = "식후에 먹여요."
CARE = "숨쉬기 힘들면 바로 진료받아요."


def _card(how: list[str], cautions: list[str], printed: str = "냉장보관") -> dict:
    meds = [{"medication_id": 1, "storage": printed, "storage_from_usage": True}]
    guide = {"medications": [{"medication_id": 1, "how_to_give": how, "cautions": cautions}]}
    return service.drop_storage_sentences_unlike_usage(guide, meds)["medications"][0]


@pytest.mark.parametrize(
    "text",
    [
        "냉장고에 넣지 마세요",
        "냉장고에 보관하지 마세요",
        "냉장보관을 하지 마세요",
        "냉장고에 두지 말 것",
        "냉장고에 넣지 않도록 하세요",
        "냉장실에 보관하지 마세요",
        "냉장보관하면 안 됩니다",
        "냉장 보관하시면 안돼요",
        "냉장고에 넣으면 안 됩니다",
        "냉장고에 두면 안 돼요",
        "냉장보관 불가",
        "냉장 보관이 불가능합니다",
        "냉장보관 절대 금지",
        "냉장보관은 절대 하지 마세요",
        "냉장고에 절대로 넣지 마세요",
        "냉장 보관을 피하세요",
        "냉장고에 넣는 것을 피해 주세요",
    ],
)
def test_clear_no_fridge_is_not_read_as_fridge(text):
    assert bag_storage_words(text) == {"냉장 금지"}
    # 예전에는 용법의 '냉장보관을 하지 마세요'가 보관 카드에 '냉장보관'으로 뒤집혀 나갔다
    assert storage_printed_in_usage(f"식후 30분, {text}") == "냉장 금지"
    assert storage_with_caution("실온보관", text) == "실온보관 (냉장 금지)"
    assert storage_conflicts_with_caution("냉장보관", text)


@pytest.mark.parametrize(
    "text",
    [
        "냉장보관하고 얼리지 마세요",
        "냉장보관하되 냉동하지 마세요",
        "냉장보관, 냉장고 문 쪽에 두지 마세요",
        "냉장보관하지 않으면 효과가 떨어져요",
        "냉장보관, 흔들지 마세요",
        "냉장보관하면 안전합니다",
        "냉장보관하지 않으면 안 됩니다",
        "냉장보관하고 얼리면 안 됩니다",
        "냉장보관, 냉장고 문 쪽에 두면 안 됩니다",
        "냉장보관 불가 시 실온보관",
        "냉장보관이 불가능한 경우 약사와 상의하세요",
        "냉장보관 절대 얼리지 마세요",
        "냉장보관하고 직사광선을 피하세요",
        "냉장보관, 직사광선을 피하세요",
        "냉장보관 피하주사",
    ],
)
def test_other_negation_does_not_turn_off_fridge(text):
    assert "냉장" in bag_storage_words(text) and "냉장 금지" not in bag_storage_words(text)


def test_no_need_for_fridge_is_not_printed_as_fridge():
    assert storage_printed_in_usage("식후 30분, 냉장보관은 필요 없음") is None


@pytest.mark.parametrize(
    "sentence",
    [
        "냉장고에 보관하지 않아도 돼요.",
        "냉장 보관을 하지 않아도 돼요.",
        "냉장 보관은 필요 없어요.",
        "냉장고에 넣지 않아도 괜찮아요.",
    ],
)
def test_sentence_against_printed_fridge_is_dropped(sentence):
    assert _card([HOW, sentence], [])["how_to_give"] == [HOW]
    assert _card([f"{HOW} {sentence}"], [])["how_to_give"] == [HOW]


@pytest.mark.parametrize("sentence", ["냉장고에 보관해요.", "냉장 보관한 약은 흔들어 먹여요."])
def test_sentence_same_as_printed_fridge_is_kept(sentence):
    assert _card([HOW, sentence], [])["how_to_give"] == [HOW, sentence]


def test_only_the_opposite_sentence_is_dropped_from_a_shared_cell():
    """한 칸에 반대 보관 문장과 진료 안내가 이어져 있으면 보관 문장만 뺀다 (예전에는 칸째 사라졌다)."""
    assert _card([HOW], [f"냉장 보관은 필요 없어요. {CARE}"])["cautions"] == [CARE]


@pytest.mark.parametrize(
    ("name", "item_seq"),
    [("하이드라섹산10mg(라세카도트릴)", "201405412"), ("하이드라섹산30mg(라세카도트릴)", "201405411")],
)
def test_each_strength_of_hidrasec_uses_its_own_document(name, item_seq):
    """72: 30mg은 10mg 문서의 별칭이라 '같은 성분의 다른 제품'이 되어 보관법이 빠졌다. 허가 원문의 저장방법은 둘이 같다."""
    doc, match = DrugRefIndex(permit=default_permit_index()).find({"medication_id": 1, "name": name})
    assert doc and doc["item_seq"] == item_seq and match.used_as_same_product
    assert "실온(1~30℃) 보관해요." in summarize(doc, by_ingredient=not match.used_as_same_product)
