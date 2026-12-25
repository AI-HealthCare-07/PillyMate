"""질에 넣는 약(카네스텐질정)이 먹는 약으로 저장되거나 허가 원문을 잃지 않는다."""

import pytest

from app.dtos.prescriptions import MedicationConfirmItem
from app.services.drug_search import search_drugs
from app.services.guide.permit_ingredient_index import default_permit_index, form_word
from app.services.guide.unreviewed_drug_reference import target_item
from app.services.prescriptions import medication_values


def values(name, route, form, item_seq=None):
    item = MedicationConfirmItem(name=name, route=route, dosage_form=form, as_needed=False, item_seq=item_seq)
    saved = medication_values(item)
    return saved["route"], saved["dosage_form"]


@pytest.mark.parametrize(
    ("name", "sent", "saved"),
    [
        ("카네스텐질정", ("ORAL", "TABLET"), ("EXTERNAL", "ETC")),
        ("카네스텐질정(클로트리마졸)", ("EXTERNAL", "ETC"), ("EXTERNAL", "ETC")),
        ("경보세프프로질정250밀리그램", ("ORAL", "TABLET"), ("ORAL", "TABLET")),
        ("경보세프프로질정250밀리그램", ("EXTERNAL", "ETC"), ("EXTERNAL", "ETC")),  # 보호자가 고른 답은 둔다
        ("새로나온질정", ("ORAL", "TABLET"), ("ORAL", "TABLET")),
        ("타이레놀정500밀리그람", ("ORAL", "TABLET"), ("ORAL", "TABLET")),
    ],
)
def test_confirm_saves_vaginal_medicine_as_not_oral(name, sent, saved):
    assert values(name, *sent) == saved


def test_picked_product_decides_over_typed_name():
    picked = next(c for c in search_drugs("카네스텐질정") if "질정" in c.name)
    assert values("카네스텐", "ORAL", "TABLET", picked.item_seq) == ("EXTERNAL", "ETC")


def test_form_word_tells_vaginal_tablet_from_oral_tablet():
    assert form_word("카네스텐질정(클로트리마졸)") == "질정"
    assert form_word("경보세프프로질정250밀리그램(세프프로질수화물)") == "정"


@pytest.mark.parametrize(("name", "route"), [("카네스텐질정", "외용"), ("경보세프프로질정250밀리그램", "내복")])
def test_permit_document_is_found(name, route):
    item, _ = target_item({"name": name, "route": route}, default_permit_index())
    assert item is not None and item.item_name.startswith(name)
