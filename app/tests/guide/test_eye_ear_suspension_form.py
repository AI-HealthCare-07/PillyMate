"""'점안현탁액'·'점이현탁액'을 먹는 현탁액으로 읽지 않는다 (남아 있는 문제 38번)."""

import pytest

from app.services.guide.drug_reference import route_of_form
from app.services.guide.permit_ingredient_index import default_permit_index, form_word
from app.services.guide.service import normalize_medication
from app.services.guide.unreviewed_drug_reference import target_item


@pytest.mark.parametrize(
    ("name", "form"),
    [
        ("로테프로점안현탁액0.5%(로테프레드놀에타보네이트)", "점안현탁액"),
        ("후메론-플러스점안현탁액", "점안현탁액"),
        ("실로덱스점이현탁액", "점이현탁액"),
        ("로테맥스 점안 현탁액", "점안현탁액"),
    ],
)
def test_eye_and_ear_suspensions_are_external(name: str, form: str) -> None:
    assert form_word(name) == form
    assert route_of_form(form) == "외용"


@pytest.mark.parametrize("name", ["돔페리돈현탁액1mg", "세토펜현탁액"])
def test_oral_suspensions_stay_oral(name: str) -> None:
    assert form_word(name) == "현탁액"
    assert route_of_form(form_word(name)) == "내복"


@pytest.mark.parametrize(
    "name", ["로테프로점안현탁액0.5%", "로테맥스점안현탁액0.5%", "엘라좁점안현탁액", "실로덱스점이현탁액"]
)
def test_external_prescription_gets_its_own_permit_item(name: str) -> None:
    item, _ = target_item({"name": name, "route": "외용"}, default_permit_index())
    assert item is not None
    assert item.item_name.startswith(name.split("0.5")[0]) or name.split("0.5")[0] in item.item_name


def test_oral_prescription_does_not_get_eye_drop_item() -> None:
    assert target_item({"name": "로테프로점안현탁액0.5%", "route": "내복"}, default_permit_index()) == (None, False)


@pytest.mark.parametrize(("name", "form"), [("로테맥스점안현탁액0.5%", "점안액"), ("실로덱스점이현탁액", "점이액")])
def test_unknown_dosage_form_is_filled_from_name(name: str, form: str) -> None:
    m = normalize_medication({"medication_id": 1, "name": name, "route": "EXTERNAL", "dosage_form": "ETC"})
    assert m["dosage_form"] == form
