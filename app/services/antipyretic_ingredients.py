"""집 약과 처방약의 해열 성분. 이부프로펜과 덱시부프로펜은 한 계열로 본다."""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from typing import Any

from app.models.medications import DosageForm, Medication, Route
from app.services.guide.dur_combination import permit_items
from app.services.guide.generator import ingredient_classes, load
from app.services.guide.merge import ingredient_of
from app.services.guide.service import ENGLISH_KEY_BY_PERMIT_INGREDIENT
from app.services.home_medication_tips import _route
from app.services.ocr_snapshot import insurance_code_for_lookup
from app.services.prescriptions import name_on_prescription_of

FAMILY_BY_CLASS = {
    "antipyretic_apap": "아세트아미노펜",
    "antipyretic_ibu": "이부프로펜 계열",
    "antipyretic_dexibu": "이부프로펜 계열",
}


@dataclass(frozen=True)
class HomeIngredients:
    families: frozenset[str]
    ingredient_known: bool
    external: bool


@cache
def _ingredient_to_class() -> dict[str, str]:
    return load("DATA-REF-007_med_tips.json")["ingredient_to_class"]


def _families(ingredients: Iterable[str]) -> frozenset[str]:
    families = set()
    for ingredient in ingredients:
        name = ingredient.strip()
        key = ENGLISH_KEY_BY_PERMIT_INGREDIENT.get(name) or ingredient_of(name)
        for cls in ingredient_classes(key, _ingredient_to_class()):
            if cls in FAMILY_BY_CLASS:
                families.add(FAMILY_BY_CLASS[cls])
    return frozenset(families)


def _product(item: Any) -> str:
    return item.item_name.split("(")[0]


def _forms(name: str, item_seq: str | None, items: list[Any]) -> tuple[bool, bool]:
    """(먹는 약이거나 좌약인가, 좌약인가).

    고른 품목이면 그 품목으로 본다. 이름만 적었으면 후보 순서가 제형과 상관없어 적은 이름을 먼저 본다
    ('부루펜크림'의 첫 후보는 부루펜정). 이름에 제형이 없는데 후보가 모두 바르는 약이면 바르는 약이다.
    """
    direct = bool(item_seq) and len(items) == 1 and items[0].item_seq == item_seq
    names = [_product(it) for it in items]
    typed = [] if direct else [name]
    oral = all(_route(n) == "oral" for n in typed) and (not names or any(_route(n) == "oral" for n in names))
    suppository = any(_is_suppository(n) for n in typed) or bool(names) and all(_is_suppository(n) for n in names)
    return oral, suppository


def _is_suppository(name: str) -> bool:
    return "좌약" in name or "좌제" in name


def home_ingredients(name: str, item_seq: str | None) -> HomeIngredients:
    """허가 품목을 못 찾으면 이름만으로 해열 성분을 짐작하지 않는다."""
    items, _ = permit_items({"item_seq": item_seq, "insurance_code": None, "name": name})
    oral, suppository = _forms(name, item_seq, items)
    return HomeIngredients(
        families=_families(items[0].ingredients) if items and oral else frozenset(),
        ingredient_known=bool(items),
        external=not oral or suppository,
    )


def prescription_families(m: Medication) -> frozenset[str]:
    """처방 좌약은 외용으로 저장돼도 해열 성분을 확인한다."""
    items, _ = permit_items(
        {
            "item_seq": m.item_seq,
            "insurance_code": insurance_code_for_lookup(m),
            "name": m.name,
            "name_on_prescription": name_on_prescription_of(m),
        }
    )
    if m.dosage_form != DosageForm.SUPPOSITORY and (
        m.route == Route.EXTERNAL
        or m.dosage_form in (DosageForm.OINTMENT, DosageForm.CREAM, DosageForm.EYE_DROP)
        or not _forms(m.name, m.item_seq, items)[0]
    ):
        return frozenset()
    return _families(items[0].ingredients if items else (m.ingredient or "").split("+"))
