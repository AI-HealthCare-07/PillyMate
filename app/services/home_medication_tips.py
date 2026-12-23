"""집에서 쓰는 약(처방전 없이 쓰는 약)의 주의점 — 가이드 화면과 챗봇이 그때그때 만든다(저장하지 않는다).

- 문장은 새로 만들지 않는다. DATA-REF-007의 약 계열·제형 문장과 home_products(제품 하나의 허가사항 문장)만 쓴다.
- 앱은 집에서 얼마나 자주 쓰는지 모른다. 그래서 횟수·간격이 든 문장, 필요할 때 먹는 처방에만 붙이는 문장(only_as_needed),
  검수 전 문장(needs_review), 처방에만 맞는 문장(home_use=false), 모든 약 공통 문장(잊었을 때 등)은 넣지 않는다.
- 약 계열은 허가 성분으로 정한다. 허가 품목을 정하지 못한 약은 이름으로 짐작하지 않는다.
- 약 계열·제품 문장이 하나도 없으면 has_ingredient_tips=False. 화면이 '제품 설명서를 확인해 주세요'를 보인다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.guide.drug_reference import site_of
from app.services.guide.dur_combination import permit_items
from app.services.guide.generator import age_band, for_teen_guide, ingredient_classes, load, usable
from app.services.guide.merge import ingredient_of
from app.services.guide.rx_tips import nums
from app.services.guide.service import ENGLISH_KEY_BY_PERMIT_INGREDIENT

# 같은 성분이라도 바르는 약에 '먹이세요' 문장이, 먹는 약에 '바르세요' 문장이 붙지 않게 제품 이름의 제형 낱말로 가른다
EYE_WORDS = ("점안", "안연고", "안겔")
# 들이마시는 약. '풀미코트레스퓰분무용현탁액'은 '현탁액'이어도 먹는 물약이 아니고, '흡입용캡슐'도 먹는 캡슐이 아니다 (#241 리뷰)
INHALED = re.compile(r"분무용|흡입|네뷸|레스퓰|레스풀|할러|헬러|디스커스|엘립타|에어로[솔졸]")
# 먹는 제형. '애드빌리퀴겔연질캡슐'·'알마겔현탁액'·'겔포스더블액션정'의 '겔'을 바르는 약으로 보지 않게 먼저 본다 (#241 리뷰)
ORAL_FORM = re.compile(r"캡슐|시럽|현탁액|내복|경구|과립|세립|정(?=$|[\s\d.])")
NOT_ORAL = re.compile(r"외용|(?<![연경])질(?:정|캡슐|연질|좌)|관장|직장|가글")
SKIN_WORDS = ("연고", "크림", "로션", "겔", "외용", "파스", "카타플라스마", "플라스타", "패취", "첩부", "스프레이")
# 이름은 '현탁액'이지만 피부·두피에 쓰는 약의 성분. 먹는 히드로코르티손·피리티온아연 현탁액은 허가 품목에 없다 (#241 검수)
SKIN_SUSPENSION_INGREDIENTS = {"히드로코르티손", "피리티온아연액"}
LIQUID_WORDS = ("시럽", "현탁액", "내복액", "세립시럽")
CLASS_ROUTE = {"topical_steroid": "skin", "eye_drop": "eye"}  # 나머지 계열은 먹는 약


@dataclass(frozen=True)
class HomeTip:
    text: str
    source_title: str
    source_url: str | None


@dataclass(frozen=True)
class HomeMedicationTips:
    ingredients: list[str] = field(default_factory=list)
    tips: list[HomeTip] = field(default_factory=list)
    has_ingredient_tips: bool = False


def _route(product: str) -> str:
    """제품 이름으로 정한 쓰는 곳: eye·inhaled·other(귀·코)·oral·skin."""
    if any(w in product for w in EYE_WORDS):
        return "eye"
    if INHALED.search(product):
        return "inhaled"
    if site_of(product) in ("귀", "코"):  # 코 스프레이에 바르는 스테로이드 문장이, 귀약에 먹는 약 문장이 붙지 않게
        return "other"
    if ORAL_FORM.search(product) and not NOT_ORAL.search(product):
        return "oral"
    return "skin" if any(w in product for w in SKIN_WORDS) else "oral"


def _allowed(item: dict[str, Any], age_months: int | None) -> bool:
    if item.get("needs_review", True) or item.get("only_as_needed") or item.get("home_use") is False:
        return False
    if nums(item["text"]):  # 표시가 빠진 횟수·간격 문장도 막는다
        return False
    if age_months is None:
        return usable(item, 0) and "min_months" not in item and "max_months" not in item
    return usable(item, age_months)


def home_medication_tips(name: str, item_seq: str | None, age_months: int | None) -> HomeMedicationTips:
    data = load("DATA-REF-007_med_tips.json")
    found, _unsettled = permit_items({"item_seq": item_seq, "insurance_code": None, "name": name})
    ingredients = sorted(found[0].ingredients) if found else []
    product = found[0].item_name.split("(")[0] if found else name
    route = _route(product)
    if route == "oral" and "현탁액" in product and SKIN_SUSPENSION_INGREDIENTS & set(ingredients):
        route = "skin"

    items: list[dict[str, Any]] = []
    for home in data["home_products"]:
        if set(home["ingredients"]) == set(ingredients) and any(w in product for w in home["name_words"]):
            items += home["items"]
    for ingredient in ingredients:
        key = ENGLISH_KEY_BY_PERMIT_INGREDIENT.get(ingredient) or ingredient_of(ingredient)
        for cls in ingredient_classes(key, data["ingredient_to_class"]):
            if CLASS_ROUTE.get(cls, "oral") == route:
                items += data["classes"].get(cls, [])
    items = [i for i in items if _allowed(i, age_months)]
    has_ingredient_tips = bool(items)
    if route == "oral" and any(w in product for w in LIQUID_WORDS):
        items += [i for i in data["dosage_form_tips"]["liquid"] if _allowed(i, age_months)]

    teen = age_months is not None and age_band(age_months) == "청소년"
    tips: dict[str, HomeTip] = {}
    for i in items:
        text = for_teen_guide(i["text"]) if teen else i["text"]
        source = data["sources"][i["source"]]
        tips.setdefault(text, HomeTip(text=text, source_title=source["title"], source_url=source.get("url")))
    return HomeMedicationTips(ingredients, list(tips.values()), has_ingredient_tips)
