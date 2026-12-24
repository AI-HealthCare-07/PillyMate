"""확정된 약 목록 → { medication_id: "참조 정보 요약" } (가이드의 약 정보 reference, GUIDE-004)

generate_guide() 안에서 부른다. BE-2는 references를 넘길 필요가 없다.
근거 데이터는 app/data/drug_refs.json (사람이 식약처 허가 문서와 대조해 검수한 요약).
API 서버 이미지에는 app/ 폴더만 들어가므로 코드와 데이터를 모두 app/ 안에 둔다.

매칭 순서
  0) 보호자가 S-04에서 고른 제품(item_seq) → 문서 품목기준코드가 같은 문서 (같은 제품)
     고른 제품이 있으면 OCR 보험코드보다 먼저 본다. 성분(permit_ingredient_index.lookup의 'seq')과 같은 제품을 믿기 위해서.
     고른 제품의 문서가 없으면 1)의 보험코드는 고른 제품의 보험코드일 때만 쓴다 (다른 제품 문서가 섞이지 않게).
  1) 보험코드 → 그 문서의 제품 (insurance_codes, 또는 허가 CSV에서 문서 품목기준코드의 보험코드)
  2) 이름 정확히 일치 (정규화 후, 별칭 names 포함). 약의 허가 품목과 부딪치지 않을 때만 같은 제품으로 쓴다
     - 허가 품목을 찾았으면(보험코드·이름·고른 제품) 문서 품목기준코드가 그 품목일 때만
     - 처방된 함량의 품목을 정할 수 없는 이름(name_strength_unknown, '타미플루캡슐' → 30·45·75mg)이면 쓰지 않음
     - 그 밖(허가 CSV가 이름을 모르거나 상표로만 찾은 경우 등)은 약 이름과 문서 품목명의 함량이 부딪칠 때 쓰지 않음
     예: '타미플루캡슐75mg' → 함량을 떼면 30mg 문서의 별칭 '타미플루캡슐30mg'과 이름이 같지만 품목이 달라 쓰지 않는다.
  2-2) 허가 품목의 품목기준코드와 같은 문서 (permit_item, 같은 제품) → '타미플루캡슐75mg'은 75mg 문서
  2-3) 2)에서 허가 확인으로 거절됐지만 성분이 같은 문서 → 같은 성분의 다른 제품 (permit_ingredient). 성분은 계속 채운다
       (고른 제품과 품목이 다른 문서는 2-2·2-3을 거치지 않고 3)으로 간다)
  3) 비슷한 이름 (difflib 유사도 0.88 이상)
  4) 같은 성분 (허가 CSV의 주성분 집합이 문서와 똑같을 때, permit_ingredient_index) → 요약에 '같은 성분' 표시
  5) 같은 성분 이름 (성분 표 merge.ingredient_of 또는 이름 괄호 속 글자) → 요약에 '같은 성분' 표시
  5-2) 염·단위 낱말만 다른 같은 이름 (salt_name): 1)~5)로 못 찾은 약만. '휴니즈레보세티리진정' → '휴니즈레보세티리진염산염정'.
       약 이름과 문서 이름에서 염('염산염'·'말레산염'·'수화물' 등)·단위 낱말을 떼고 정규화한 키가 같은 문서가 **하나뿐**일 때만.
       제품이 같다고 확인한 것은 아니라 '다른 제품'으로 요약한다(보관법·제품별 주의 뺌). 이름 함량이 문서와 부딪치면 fuzzy로
       돌려 성분을 채우지 않는다(guessed). 근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' (S10, 허가 35k 품목 대조에서 다른 성분 연결 0)
  6) 없음 → 결과에 넣지 않음 → 가이드에서 '약사 확인'이 켜짐
  예외) 이름과 보험코드가 허가 색인에서 서로 다른 제품을 가리키면(permit lookup how='code_name_mismatch') 0)~3)을 거치지 않는다.
       두 제품의 성분이 같을 때만 4) 같은 성분 문서를 '다른 제품'으로 쓰고(보관법·제품별 주의 뺌), 다르면 문서를 붙이지 않는다.
       예: '듀오넥스건조시럽' + 오구멘틴듀오시럽 보험코드 → 오구멘틴 문서를 '같은 제품'으로 써서 그 제품의 보관(1~25℃)이 나가던 문제.
       약사 확인은 service.require_pharmacist_check가 켠다.

3)·5)는 허가 CSV로 약과 문서의 성분을 둘 다 알 때 서로 다르면 쓰지 않는다 (성분이 다른 약에 연결 금지).
3)·4)·5)로 찾은 문서는 처방된 제품과 다를 수 있다. 문서의 품목기준코드가 약의 허가 품목(보험코드·이름으로 찾은 것)에
없으면 '다른 제품'으로 보고, 요약에 표시하고 제품별 정보(보관법·product_cautions)를 넣지 않는다.
  예: '세파클러건조시럽' → fuzzy로 '경보세파클러건조시럽' (다른 회사 제품) → 그 제품의 '실온 보관'을 넘기지 않는다.
  예: '소론도정5밀리그램' → permit_item으로 '소론도정' (같은 품목) → 같은 제품이라 보관법까지 넣는다.
4)·5)는 약의 투여 경로(내복·외용)와 문서 제형의 경로가 다르면 쓰지 않는다 (점안액 문서를 먹는 약에 붙이지 않기).
복합제는 성분 집합이 정확히 같을 때만 연결한다. 부분 일치는 쓰지 않는다 (짐작 금지).
"""

import json
import logging
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from app.services.drug_lookup import UNIT_WORDS
from app.services.guide.drug_name_normalize import bracket_text, normalize_name
from app.services.guide.permit_ingredient_index import (
    CODE_NAME_MISMATCH,
    IngredientSet,
    PermitIngredientIndex,
    default_permit_index,
    is_same_product_lookup,
    strength_conflicts,
)

logger = logging.getLogger(__name__)

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "drug_refs.json"  # app/data/drug_refs.json
FUZZY_CUTOFF = 0.88
MAX_CHARS = 600  # 약 하나당 LLM에 넣는 최대 글자 수


BY_INGREDIENT_METHODS = ("permit_ingredient", "ingredient")
# 문서가 처방된 제품과 다를 수 있는 연결. same_product가 아니면 '다른 제품'으로 요약한다
MAYBE_OTHER_PRODUCT_METHODS = ("fuzzy", "salt_name", *BY_INGREDIENT_METHODS)
# 약봉투·처방전 이름에서 자주 빠지는 염·수화물 낱말 (5-2 salt_name). 긴 낱말부터 뗀다
SALT_WORDS = (
    "브롬화수소산염",
    "염산염",
    "말레산염",
    "황산염",
    "질산염",
    "타르타르산염",
    "푸마르산염",
    "베실산염",
    "메실산염",
    "시트르산염",
    "아세트산염",
    "숙신산염",
    "인산염",
    "칼륨염",
    "나트륨염",
    "이수화물",
    "일수화물",
    "삼수화물",
    "수화물",
    "무수물",
)


def salt_free_key(name: str) -> str:
    """단위 낱말을 맞추고 정규화한 뒤 염·수화물 낱말을 뗀 이름 키 (5-2)."""
    s = name or ""
    for word, unit in UNIT_WORDS:
        s = s.replace(word, unit)
    key = normalize_name(s)
    for w in SALT_WORDS:
        key = key.replace(w, "")
    return key


@dataclass
class Match:
    medication_id: int
    name: str
    method: str  # item_seq | insurance | exact | permit_item | fuzzy | permit_ingredient | ingredient | none
    key: str | None = None
    score: float = 1.0
    same_product: bool = False  # 문서 품목이 약의 허가 품목과 같은지 (fuzzy·같은 성분 연결일 때 판단)

    @property
    def used_as_same_product(self) -> bool:
        """문서를 처방된 그 제품의 정보로 쓰는지 (보관법·제품별 주의까지 넣는지).

        fuzzy·같은 성분 연결은 same_product일 때만 같은 제품이다. 'none'은 붙은 문서가 없으니 False.
        """
        return self.method != "none" and (self.method not in MAYBE_OTHER_PRODUCT_METHODS or self.same_product)


# 제형 낱말 → 투여 경로. 흡입제처럼 내복·외용으로 나누기 애매한 것은 None (경로 확인을 하지 않음).
EXTERNAL_FORM_WORDS = (
    "점안",
    "점이",
    "이용액",
    "크림",
    "연고",
    "로션",
    "겔",
    "스프레이",
    "좌약",
    "좌제",
    "가글",
    "외용",
    "패취",
    "패치",
    "질정",  # permit_ingredient_index.form_word가 허가 자료로 확인한 것만 이 낱말로 준다
)
INHALED_FORM_WORDS = ("흡입", "할러", "네뷸", "에어로", "레스퓰", "레스풀", "헬러")
# 제형 낱말만으로는 먹는 약(내용액)인지 바르거나 헹구는 약(가글액·외용액)인지 알 수 없는 것
AMBIGUOUS_FORM_WORDS = ("액", "용액")


def route_of_form(form: str | None) -> str | None:
    """'점안액' → '외용', '건조시럽' → '내복', '흡입액' → None"""
    if not form or any(w in form for w in INHALED_FORM_WORDS):
        return None
    if form in AMBIGUOUS_FORM_WORDS:  # '헥사메딘액'(가글)이 먹는 약으로 잘못 걸러지던 문제
        return None
    return "외용" if any(w in form for w in EXTERNAL_FORM_WORDS) else "내복"


_SITES = (
    ("눈", re.compile(r"점안|안연고|안겔|안과용")),
    ("귀", re.compile(r"이용액|점이|이용현탁")),
    # '나잘'·'비액'은 제형 말로 쓸 때만 ('…나잘스프레이', '…나잘액', '…비액('). 이름 안의 글자('나잘렌정'·'유나잘탄정'·
    # '마그비액티브정'·'비액사딘캡슐')는 코약이 아니다 (#166 리뷰: 먹는 약 9개가 '코'로 나왔다)
    ("코", re.compile(r"나잘(?:스프레이|분무|액|연고|겔|젤|(?![가-힣]))|비강|점비|비액(?![가-힣])")),
    # 입으로 들이마시는 흡입제(폐): 나리타점비액(코) 같은 부데소니드 코 분무제가 풀미코트터부헬러 문서에 붙어
    # '흡입 뒤 입 헹구기'가 코약 카드에 나갈 수 있던 문제. 흡입제는 route_of_form이 None이라 내복·외용 비교로 걸러지지 않는다.
    ("폐", re.compile("|".join(INHALED_FORM_WORDS) + "|분무용현탁")),
)


def site_of(text: str | None) -> str | None:
    """제형·이름 글 → 쓰는 곳('눈'·'귀'·'코'). 모르거나 둘 이상이면 None (예: '점안·점이액'은 정하지 않음)."""
    hits = {site for site, rx in _SITES if rx.search(text or "")}
    return hits.pop() if len(hits) == 1 else None


class DrugRefIndex:
    def __init__(self, path: Path = DEFAULT_PATH, permit: PermitIngredientIndex | None = None):  # noqa: C901
        """permit: 허가 CSV 성분 색인. 없으면 성분 확인 없이 이름·성분 표로만 찾는다."""
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:  # 데이터가 없으면 모든 약이 '약사 확인'이 된다. 조용히 넘어가지 않게 남긴다
            logger.warning("약 정보 파일이 없어 참조 없이 가이드를 만들어요: %s", path)
            data = {"drugs": []}
        # 다 채운 항목만 쓴다. 반쯤 채운 항목이 LLM에 들어가면 근거가 약해짐
        self.drugs = [d for d in data["drugs"] if d.get("status") == "done"]
        self.by_name: dict[str, dict] = {}
        self.by_ingredient: dict[str, dict] = {}
        self.by_insurance: dict[str, dict] = {}
        self.by_item_seq: dict[str, dict] = {}  # 문서 품목기준코드 → 문서 (보호자가 고른 제품으로 찾기)
        self.by_ingredient_set: dict[IngredientSet, list[dict]] = {}
        self.permit = permit
        self.doc_ingredients: dict[str, IngredientSet] = {}  # 문서 key → 성분 집합 (허가 CSV에서)
        self.by_salt_free: dict[str, list[dict]] = {}  # 염·단위 낱말을 뗀 이름 키 → 문서들 (5-2)
        for d in self.drugs:
            for n in [d["key"], *d.get("names", [])]:
                docs = self.by_salt_free.setdefault(salt_free_key(n), [])
                if d not in docs:
                    docs.append(d)
            for n in [d["key"], *d.get("names", [])]:
                self.by_name.setdefault(normalize_name(n), d)
            if d.get("ingredient"):
                self.by_ingredient.setdefault(normalize_name(d["ingredient"]), d)
            for code in d.get("insurance_codes", []):
                self.by_insurance[str(code)] = d
            if d.get("item_seq"):
                self.by_item_seq.setdefault(str(d["item_seq"]), d)
            item = permit.by_seq.get(str(d.get("item_seq") or "")) if permit else None
            if item:
                self.doc_ingredients[d["key"]] = item.ingredients
                self.by_ingredient_set.setdefault(item.ingredients, []).append(d)
                for code in item.edi_codes:
                    self.by_insurance.setdefault(code, d)

    def _conflicts(self, d: dict, med_ingredients: IngredientSet | None) -> bool:
        """약과 문서의 성분을 둘 다 아는데 서로 다르면 True."""
        doc = self.doc_ingredients.get(d["key"])
        return bool(med_ingredients and doc and med_ingredients != doc)

    @staticmethod
    def _route_ok(d: dict, med: dict) -> bool:
        """약의 경로(내복·외용)와 문서 제형의 경로를 둘 다 아는데 서로 다르면 False.
        외용끼리도 쓰는 곳(눈·귀·코)을 둘 다 아는데 다르면 False: 타리비드점안액·안연고(눈)에 에펙신이용액(귀) 문서가
        같은 성분으로 붙어 '귀에만 넣고' 문장이 눈약 카드에 나가던 문제 (저장 답 재생 20장)."""
        med_route = med.get("route")
        doc_routes = {r for f in d.get("dosage_forms", []) if (r := route_of_form(f))}
        if med_route in ("내복", "외용") and doc_routes and med_route not in doc_routes:
            return False
        med_site = site_of(f"{med.get('dosage_form') or ''} {med.get('name') or ''}")
        doc_site = site_of(" ".join([*d.get("dosage_forms", []), d.get("key", "")]))
        return not (med_site and doc_site and med_site != doc_site)

    def _pick_by_form(self, docs: list[dict], med: dict, item_seqs: set[str]) -> dict:
        """같은 성분 문서가 여럿이면 같은 제품(허가 품목) 문서 → 제형이 같은 문서(시럽 약 → 시럽 문서) 순서로 쓴다.

        같은 제품을 먼저 본다: 터부헬러(분말 흡입기)가 제형 '흡입제'만 보고 레스퓰(분무용) 문서에 붙던 문제 (M3 13-4절).
        """
        # 지금 순서에서는 같은 품목 문서를 _find_same_product의 2-2)가 먼저 찾아서 여기서 고를 일이 없다.
        # 단계 순서가 바뀌어도 다른 제품 문서보다 같은 제품 문서를 쓰도록 남긴다.
        same_product = next((d for d in docs if self._is_listed_item(d, item_seqs)), None)
        if same_product:
            return same_product
        form = med.get("dosage_form")
        return next((d for d in docs if form and form in d.get("dosage_forms", [])), docs[0])

    def _permit_lookup(self, med: dict) -> tuple[IngredientSet | None, set[str], str]:
        """(약의 성분 집합, 같은 제품으로 볼 허가 품목기준코드들, lookup의 how). 같은 제품 판단은 is_same_product_lookup.

        상표·포함 관계로 찾은 후보, 고른 제품을 못 찾고 보험코드·이름으로 넘어가 찾은 품목은 같은 제품 판단에 쓰지 않는다.
        permit이 없으면 (None, set(), 'none').
        """
        if not self.permit:
            return None, set(), "none"
        ingredients, items, how = self.permit.lookup(med)
        return ingredients, ({it.item_seq for it in items} if is_same_product_lookup(med, how) else set()), how

    @staticmethod
    def _is_listed_item(d: dict, item_seqs: set[str]) -> bool:
        """문서의 품목기준코드가 약의 허가 품목에 있으면 같은 제품."""
        return str(d.get("item_seq") or "") in item_seqs

    def _picked_codes(self, picked_seq: str) -> set[str]:
        """보호자가 고른 제품의 보험코드들 (허가 CSV). 모르면 빈 집합."""
        item = self.permit.by_seq.get(picked_seq) if self.permit else None
        return set(item.edi_codes) if item else set()

    def _name_match_agrees(self, d: dict, name: str, med_item_seqs: set[str], how: str) -> bool:
        """2) 이름이 같은 문서를 같은 제품으로 써도 되나: 약의 허가 품목과 부딪치지 않을 때만.

        허가 품목을 찾았으면 문서 품목기준코드가 그 품목이어야 한다. 함량의 품목을 정할 수 없는 이름은 쓰지 않는다.
        그 밖(허가 CSV가 이름을 모름, 상표·포함 관계로만 찾음, 고른 제품이 허가 CSV에 없음, permit 없음)은
        약 이름과 문서 품목명(허가 CSV에 없으면 문서 key)의 함량이 부딪치지 않아야 한다.
        """
        if med_item_seqs:
            return self._is_listed_item(d, med_item_seqs)
        if how == "name_strength_unknown":
            return False
        item = self.permit.by_seq.get(str(d.get("item_seq") or "")) if self.permit else None
        return not strength_conflicts(name, item.item_name if item else d["key"])

    def _find_same_product(
        self, med: dict, med_ingredients: IngredientSet | None, med_item_seqs: set[str], how: str
    ) -> tuple[dict, Match] | None:
        """0)~2-3) 이름·코드로 바로 정해지는 문서: 고른 제품 → 보험코드 → 이름 정확히 일치 → 품목기준코드.

        2)에서 허가 품목과 맞지 않아 거절된 문서는, 성분이 같으면 같은 성분의 다른 제품으로 돌려준다 (2-3).
        fuzzy로 넘기면 guessed가 되어 성분을 채우지 않기 때문이다 (service.references_and_guessed_ids). 없으면 None.
        """
        mid, name = med["medication_id"], med.get("name") or ""

        # 0) 보호자가 고른 제품. OCR 보험코드보다 먼저 본다 (성분도 고른 제품 기준이라 둘을 맞춘다)
        picked_seq = str(med.get("item_seq") or "").strip()
        if picked_seq and picked_seq in self.by_item_seq:
            d = self.by_item_seq[picked_seq]
            return d, Match(mid, name, "item_seq", d["key"], same_product=True)

        # 1) 보험코드. 제품을 골랐으면 그 제품의 보험코드일 때만 쓴다 (OCR 보험코드가 다른 제품이면 건너뜀)
        code = str(med.get("insurance_code") or "")
        if code and code in self.by_insurance and (not picked_seq or code in self._picked_codes(picked_seq)):
            d = self.by_insurance[code]
            return d, Match(mid, name, "insurance", d["key"])

        # 2) 이름 정확히 일치. 고른 제품과 품목이 다른 문서면 같은 제품으로 보지 않는다 (find의 fuzzy에서 '다른 제품'으로 처리)
        rejected = None
        d = self.by_name.get(normalize_name(name))
        if d and picked_seq and d.get("item_seq") and str(d["item_seq"]) != picked_seq:
            return None
        if d:
            if self._name_match_agrees(d, name, med_item_seqs, how):
                return d, Match(mid, name, "exact", d["key"])
            rejected = d

        # 2-2) 허가 품목의 품목기준코드와 같은 문서 ('타미플루캡슐75mg' → 75mg 문서)
        if seqs := sorted(med_item_seqs & self.by_item_seq.keys()):
            d = self.by_item_seq[seqs[0]]
            return d, Match(mid, name, "permit_item", d["key"], same_product=True)

        # 2-3) 2)에서 거절된 문서가 같은 성분이면 다른 제품으로 쓴다 ('타미플루캡슐45mg' → 30mg 문서, 보관법은 뺌)
        if rejected and med_ingredients and self.doc_ingredients.get(rejected["key"]) == med_ingredients:
            return rejected, Match(mid, name, "permit_ingredient", rejected["key"], same_product=False)
        return None

    def _find_by_salt_free(
        self, med: dict, key: str, med_ingredients: IngredientSet | None
    ) -> tuple[dict, Match] | None:
        """5-2) 염·단위 낱말만 다른 같은 이름의 문서가 하나뿐이면 다른 제품으로 연결 (함량이 부딪치면 fuzzy로 성분을 채우지 않음).

        이름이 그대로 같은 문서는 1)~5)가 이미 판단했으므로(성분이 달라 거절된 경우 포함) 쓰지 않는다.
        성분·경로 검사는 다른 단계와 같다."""
        mid, name = med["medication_id"], med.get("name") or ""
        docs = self.by_salt_free.get(salt_free_key(name)) or []
        if len(docs) != 1:
            return None
        d = docs[0]
        names = [d["key"], *d.get("names", [])]
        if key in {normalize_name(n) for n in names}:
            return None
        if self._conflicts(d, med_ingredients) or not self._route_ok(d, med):
            return None
        conflict = any(strength_conflicts(name, n) for n in names)
        return d, Match(mid, name, "fuzzy" if conflict else "salt_name", d["key"], 1.0, False)

    def _find_for_code_name_mismatch(
        self, med: dict, med_ingredients: IngredientSet | None
    ) -> tuple[dict | None, Match]:
        """이름·보험코드 불일치: 성분이 확인된 같은 성분 문서만 '다른 제품'으로. 성분을 모르면(두 제품 성분이 다름) 붙이지 않는다."""
        mid, name = med["medication_id"], med.get("name") or ""
        same = [d for d in self.by_ingredient_set.get(med_ingredients or frozenset(), []) if self._route_ok(d, med)]
        if not same:
            return None, Match(mid, name, "none", score=0.0)
        d = self._pick_by_form(same, med, set())
        return d, Match(mid, name, "permit_ingredient", d["key"], same_product=False)

    def _find_fuzzy(
        self, med: dict, key: str, med_ingredients: IngredientSet | None, med_item_seqs: set[str]
    ) -> tuple[dict, Match] | None:
        """3) 비슷한 이름 (유사도 FUZZY_CUTOFF 이상). 성분이 부딪치면 쓰지 않는다."""
        if not key:
            return None
        best, best_score = None, 0.0
        for cand, d in self.by_name.items():
            s = SequenceMatcher(None, key, cand).ratio()
            if s > best_score:
                best, best_score = d, s
        if best and best_score >= FUZZY_CUTOFF and not self._conflicts(best, med_ingredients):
            mid, name = med["medication_id"], med.get("name") or ""
            return best, Match(
                mid, name, "fuzzy", best["key"], round(best_score, 2), self._is_listed_item(best, med_item_seqs)
            )
        return None

    def find(self, med: dict) -> tuple[dict | None, Match]:
        mid, name = med["medication_id"], med.get("name") or ""

        med_ingredients, med_item_seqs, how = self._permit_lookup(med)

        if how == CODE_NAME_MISMATCH:
            return self._find_for_code_name_mismatch(med, med_ingredients)

        if found := self._find_same_product(med, med_ingredients, med_item_seqs, how):
            return found

        key = normalize_name(name)
        if found := self._find_fuzzy(med, key, med_ingredients, med_item_seqs):
            return found

        same = [d for d in self.by_ingredient_set.get(med_ingredients or frozenset(), []) if self._route_ok(d, med)]
        if same:
            d = self._pick_by_form(same, med, med_item_seqs)
            return d, Match(
                mid, name, "permit_ingredient", d["key"], same_product=self._is_listed_item(d, med_item_seqs)
            )

        ingr = normalize_name(
            med.get("ingredient") or bracket_text(name) or bracket_text(med.get("name_on_prescription") or "")
        )
        if ingr and ingr in self.by_ingredient:
            d = self.by_ingredient[ingr]
            if not self._conflicts(d, med_ingredients) and self._route_ok(d, med):
                return d, Match(mid, name, "ingredient", d["key"], same_product=self._is_listed_item(d, med_item_seqs))

        # 5-2) 염·단위 낱말만 다른 같은 이름이 문서 하나뿐일 때
        if found := self._find_by_salt_free(med, key, med_ingredients):
            return found
        return None, Match(mid, name, "none", score=0.0)


# '(정제) 6세 미만의 유아에게는 정제가 아닌 액제를 투여할 것' — 액제를 먹이라는 뜻이라 이미 액제인 약에는 해당하지 않는다.
# 칸 전체가 이 한 문장일 때만 뺀다. 다른 금기가 함께 있으면 그대로 둔다
_TABLET_ONLY_AGE_TABOO = re.compile(r"\(정제\)[^.]*정제가 아닌 액제[^.]*\.?")
LIQUID_FORMS = frozenset({"시럽", "건조시럽", "현탁액", "액제"})


def dur_age_taboo_for(d: dict, dosage_form: str | None) -> str:
    """문서의 DUR 연령 금기 중 이 약의 제형에 해당하는 것. 제형을 모르면 그대로 둔다(안전한 쪽).

    같은 성분의 정제 문서를 액제에 쓸 때 정제에만 해당하는 금기가 '연령 금기'로 잘못 나갔다 (씨잘액, 2026-12-22)."""
    text = str(d.get("dur_age_taboo") or "").strip()
    if dosage_form in LIQUID_FORMS and _TABLET_ONLY_AGE_TABOO.fullmatch(text):
        return ""
    return text


def summarize(d: dict, by_ingredient: bool = False, dosage_form: str | None = None) -> str:
    """LLM에 넣을 요약. 용법·용량은 넣지 않는다 (NFR-SAFE-002).

    by_ingredient: 다른 제품 문서로 찾은 경우. 표시를 붙이고 제품마다 다른 보관법·제품별 주의(product_cautions)는 뺀다.
    """
    src = d.get("source", {})
    head = f"[출처: {src.get('name', '')}"
    if d.get("item_seq"):
        head += f", 품목기준코드 {d['item_seq']}"
    head += "]"
    if by_ingredient:
        head += " (같은 성분의 다른 제품 정보 — 제품별 차이는 약사 확인)"
    product_cautions = [] if by_ingredient else [c["text"] for c in d.get("product_cautions", []) if c.get("text")]
    cautions = " ".join(c for c in (d.get("cautions"), *product_cautions) if c)
    dur_age_taboo = dur_age_taboo_for(d, dosage_form)
    parts = [
        head,
        f"성분: {d['ingredient']}" if d.get("ingredient") else "",
        f"효능: {d['efficacy']}" if d.get("efficacy") else "",
        f"주의: {cautions}" if cautions else "",
        f"연령 금기(DUR): {dur_age_taboo}" if dur_age_taboo else "",
        f"흔한 부작용: {d['side_effects']}" if d.get("side_effects") else "",
        f"보관: {d['storage']}" if d.get("storage") and not by_ingredient else "",
    ]
    text = " ".join(p for p in parts if p)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"


@lru_cache(maxsize=1)
def _default_index() -> DrugRefIndex:
    return DrugRefIndex(permit=default_permit_index())


def build_references(medications: list[dict], index: DrugRefIndex | None = None) -> dict[int, str]:
    refs, _ = build_references_with_report(medications, index)
    return refs


def build_references_with_report(
    medications: list[dict], index: DrugRefIndex | None = None
) -> tuple[dict[int, str], list[Match]]:
    index = index or _default_index()
    refs: dict[int, str] = {}
    report: list[Match] = []
    for med in medications:
        d, m = index.find(med)
        report.append(m)
        if d:
            refs[med["medication_id"]] = summarize(
                d, by_ingredient=not m.used_as_same_product, dosage_form=med.get("dosage_form")
            )
    return refs, report
