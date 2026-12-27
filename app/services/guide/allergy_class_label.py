"""등록한 '약 계열' 알레르기·기저질환을 그 약의 식약처 허가 문장으로만 연결한다 (계열이 같다는 이유만으로는 걸지 않음).

generator._allergy_hits가 class_rule_hits·class_unchecked를 부른다 (운영 규칙 → 같은 성분 → 허가정보 첨가제 → [여기]).
  - 같은 성분: 허가 품목 성분 이름(한글)과 알레르기 입력이 염 낱말을 뺀 뒤 같을 때만 (포함 아님 — 레보세티리진 ≠ 세티리진).
  - 계열: 낱말표 CLASS_WORDS(보호자 입력 → 허가 문장에서 찾을 낱말. 성분·상품 이름 입력은 식약처 허가 데이터의 ATC 계열로 읽음, ATC_CLASS)의 낱말과 과민·알레르기 낱말이 함께 든
    허가 금기·경고 항목이 있을 때만. '…와 병용 시' 조건 항목은 이 약 단독 금기가 아니라 쓰지 않는다.
    문장은 허가 원문 인용 + '먹이기 전에 확인'.
service.generate_guide는 apply_allergy_cautions 뒤에 apply_label_followups를 부른다.
  - 무관 알레르기: 어떤 규칙에도 판단할 수 없고 그 약 허가 문장에도 없는 입력이 든 LLM 알레르기 문장은 뺀다 (예: 우유).
  - 기저질환: 특이사항(처방 메모)에 적은 질환이 그 약 허가 금기·주의 항목에 있을 때만 허가 문장 인용 + 약사 확인.
근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' (S8, 전문가 검토 전).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from app.services.guide import taboo_notice as tn

CLASS_WORDS = {  # 입력 낱말 → 허가 문장에서 찾을 계열 낱말. 그 약 문장에 낱말이 있을 때만 건다 (계열만으로는 걸지 않음)
    "세팔로스포린": ("세팔로스포린", "세펨"),
    "세펨": ("세팔로스포린", "세펨"),
    "페니실린": ("페니실린",),
    "베타락탐": ("베타락탐", "β-락탐", "페니실린", "세펨", "세팔로스포린"),
    "퀴놀론": ("퀴놀론",),
    "마크로라이드": ("마크로라이드", "마크롤라이드"),
    "마크롤라이드": ("마크로라이드", "마크롤라이드"),
    "설파": ("설폰아미드", "설파"),
    "설폰아미드": ("설폰아미드", "설파"),
    "아스피린": ("아스피린", "살리실산"),
    "소염진통제": ("비스테로이드", "NSAID", "소염진통제"),
    "NSAID": ("비스테로이드", "NSAID", "소염진통제"),
    "아졸": ("아졸계",),
    "테트라사이클린": ("테트라사이클린",),
}
# 보호자가 줄여 적는 '세파'·'세파계'·'세파에'와 다른 표기 '세파로스포린' → 세팔로스포린. 뒤에 다른 글자가 이어지는
# '세파클러'·'세파드록실'(성분)·'세파콜과립'(상품)은 여기서 계열로 읽지 않는다 (성분·상품은 ATC로 읽는다)
CEPHA_SHORT = re.compile(
    r"세파로스포린|세파\s*(?:계|류|약|항생|주사|알레르기|알러지)"
    r"|세파(?:에게|에서|에는|에도|에|을|를|은|는|이|가|도|만|로|랑|하고|와)?(?![가-힣])"
)
# 성분 이름으로 적은 알레르기('이부프로펜', '부루펜')를 계열로 읽는 표: 식약처 허가 데이터(drug_permit.csv)의 ATC 코드 앞자리
# → CLASS_WORDS 입력 낱말. 같은 데이터의 식약처 분류번호(CLASS_NO)는 비어 있고, 분류번호 618은 페니실린·세팔로스포린을
# 한 묶음으로 두어 계열을 가를 수 없다. 앞자리가 긴 것부터 맞춘다
ATC_CLASS: tuple[tuple[str, str], ...] = (
    ("J01C", "페니실린"),  # 베타락탐계 페니실린 (아목시실린, 아목시실린·클라불란산)
    ("J01DB", "세팔로스포린"),  # 1세대 세팔로스포린
    ("J01DC", "세팔로스포린"),  # 2세대 (세파클러)
    ("J01DD", "세팔로스포린"),  # 3세대 (세프디니르, 세픽심)
    ("J01DE", "세팔로스포린"),  # 4세대
    ("J01FA", "마크로라이드"),  # 클래리트로마이신, 아지트로마이신
    ("J01MA", "퀴놀론"),  # 플루오로퀴놀론
    ("J01E", "설파"),  # 설폰아미드·트리메토프림
    ("J01AA", "테트라사이클린"),
    ("N02BA", "아스피린"),  # 살리실산 해열진통제
    ("B01AC06", "아스피린"),  # 아스피린 (항혈소판)
    ("M01A", "소염진통제"),  # 비스테로이드 소염진통제 (이부프로펜, 덱시부프로펜)
    ("M02AA", "소염진통제"),  # 바르는 비스테로이드 소염진통제
)
# M01A(비스테로이드 소염·항류마티스제)의 '기타'(M01AX)에 든 비-소염진통제. 소염진통제로 읽으면 글루코사민 알레르기에
# 맥시부펜시럽 '소염진통제 … 알레르기' 금기가 걸린다 (#202 리뷰). 나부메톤(M01AX01)·니메술리드(M01AX17)는 소염진통제라 둔다
ATC_NOT_CLASS = (
    "M01AX05",  # 글루코사민
    "M01AX21",  # 디아세레인
    "M01AX25",  # 콘드로이틴
    "M01AX26",  # 아보카도·대두 불검화물
)
ALLERGY_CTX = re.compile(r"과민|알레르기|알러지|쇽|쇼크|아나필락시스|두드러기")
DZ = {
    "천식": r"천식",
    "간 질환": r"간\s*(?:질환|장애|기능\s*(?:장애|이상))|(?:중증의?|심한)\s*간(?=\s*[·,]|\s*질환|\s*장애)",
    "신장 질환": r"신\s*(?:장애|부전|기능\s*(?:장애|저하))|신장\s*(?:질환|장애)",
    "경련": r"경련|뇌전증|간질(?!성|환)",  # 간질성 폐렴·방광염, 간질환(간 질환)은 경련이 아님
    # 검수 문서의 '심장·혈관 질환', 허가 원문의 '심혈관계 질환'도 심장 질환 주의다
    "심장 질환": r"심장\s*(?:질환|장애)|심(?:장\s*[·ㆍ,]\s*)?혈관계?\s*질환|부정맥|심부전",
}
CLASS_CAUTION = "등록한 {a} 알레르기와 관련된 금기가 식약처 허가정보에 있어요: “{quote}”. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
# 검수 문서(사람이 허가 문서를 보고 쉬운 말로 옮긴 성분 공통 주의) 문장으로 확인한 경우. 원문 인용이 아니므로 출처를 다르게 적는다
CLASS_CAUTION_REVIEWED = "등록한 {a} 알레르기와 관련된 금기가 이 약 성분 정보에 있어요: “{quote}”. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
# 금기가 아닌 주의(허가 '신중히 투여할 것', 검수 문서 '…이면 꼭 알려요')로 걸린 경우. '금기'라고 쓰지 않는다
CLASS_CAUTION_CAREFUL = "등록한 {a} 알레르기와 관련된 주의가 식약처 허가정보에 있어요: “{quote}”. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
CLASS_CAUTION_REVIEWED_CAREFUL = "등록한 {a} 알레르기와 관련된 주의가 이 약 성분 정보에 있어요: “{quote}”. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
REVIEWED_WHY = "성분 정보에 금기로 적혀 있어요"  # 약사 확인 이유 (검수 문서로 확인한 경우)
DZ_REVIEWED_WHY = "성분 정보에 주의 문장이 있어요"  # 기저질환이 검수 문서 문장에 걸린 경우
REVIEWED_TABOO = re.compile(r"먹이지\s*않|쓰지\s*않|사용하지\s*않|투여하지\s*말|금기")
# 검수 문서의 '먹이기 전에 알려 달라'는 주의 문장 (허가 '신중히 투여할 것'을 옮긴 것). 금기는 아니지만 약사 확인을 켠다
REVIEWED_CAREFUL = re.compile(r"꼭\s*알려|알려\s*주세요|상의해|먹이기\s*전에\s*(?:꼭\s*)?확인")
REVIEWED_CAREFUL_WHY = "성분 정보에 주의 문장이 있어요"
DZ_TAIL = "{src}: “{q}” — 아이의 {dz}이 이 경우에 해당하는지 먹이기 전에 의사나 약사에게 확인해 주세요."
PATIENT = re.compile(r"환자|있으면|있었거나|있는\s*경우|병력|사람")
SALT = ("염산염", "말레산염", "황산염", "수화물", "나트륨", "칼륨", "악세틸", "무수물")
# code_name_mismatch는 보험코드 품목과 이름 품목의 성분이 같을 때만 성분이 나온다
SAME_INGREDIENT_HOWS = ("seq", "code", "code_name_mismatch", "name", "name_strength_unknown", "bracket")
HEAD_RE = re.compile(r"^\s*다음[^:]*(?:말|투여할|복용할|사용할|상의할)\s*것\.?\s*:\s*")  # 단락 머리말 (인용에서 뺀다)
MAX_CAUTIONS = 4


# 계열 알레르기를 허가 원문으로 확인하지 못한 약의 약사 확인 이유. 짧게: 다른 코드 이유와 80자 안에서 함께 남도록
CLASS_UNCHECKED_WHY = "허가 문장을 확인하지 못했어요. 약사에게 알려 주세요"


def _class_unchecked_rule() -> Any:
    from app.services.guide import generator as gen

    return gen.UNCHECKED_RULE._replace(why=CLASS_UNCHECKED_WHY)


def cut(q: str, n: int = 120) -> str:
    q = q.strip()
    if len(q) <= n:
        return q
    k = max(q.rfind(" ", 0, n), q.rfind(",", 0, n), q.rfind(")", 0, n))
    return q[: k if k > n // 2 else n].rstrip(" ,") + "…"


def class_words(entry: str) -> tuple[str, ...]:
    """보호자가 계열 이름('세팔로스포린')으로 적은 입력의 계열 낱말. '확인 못 함' 안내는 이 입력에만 붙인다."""
    e = re.sub(r"\s+", "", entry or "")
    out: list[str] = []
    for k, ws in CLASS_WORDS.items():
        if k in e:
            out += ws
    if CEPHA_SHORT.search(entry or ""):  # 띄어쓰기를 지우기 전 글에서 본다 ('세파 먹으면'이 '세파먹…'이 되지 않게)
        out += CLASS_WORDS["세팔로스포린"]
    return tuple(dict.fromkeys(out))


def all_class_words(entry: str) -> tuple[str, ...]:
    """계열 이름 입력의 낱말 + 성분·상품 이름 입력을 ATC 계열로 읽은 낱말 ('이부프로펜' → 소염진통제 낱말)."""
    out = list(class_words(entry))
    for k in atc_classes(entry):
        out += CLASS_WORDS[k]
    return tuple(dict.fromkeys(out))


@lru_cache(maxsize=1024)
def atc_classes(entry: str) -> tuple[str, ...]:
    """알레르기 입력에 든 성분(성분 이름 또는 상품 이름)의 ATC 계열 → CLASS_WORDS 키. 허가 데이터로 확인한 것만.
    약·카드마다 여러 번 부르고, 성분 이름 2천여 개를 훑으므로 입력별로 기억한다."""
    by_ing = _atc_class_by_ingredient()
    out: list[str] = []
    for ing in _entry_ingredients(entry):
        out += by_ing.get(ing, ())
    return tuple(dict.fromkeys(out))


def _entry_ingredients(entry: str) -> list[str]:
    """입력 조각마다: 허가 성분 이름이 들어 있으면 그 이름(긴 것부터, '덱시부프로펜'이 '이부프로펜'을 덮음),
    없으면 상품 이름으로 허가 품목을 찾아 그 성분 ('부루펜' → 이부프로펜). 못 찾으면 빈 목록 (짐작하지 않음)."""
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    if permit is None:
        return []
    names = _ingredient_names_longest_first()
    out: list[str] = []
    for piece in re.split(r"[\s,·/]+|및", entry or ""):
        rest = _bare(piece)
        if len(rest) < 2:
            continue
        found = []
        for n in names:
            if n in rest:
                found.append(n)
                rest = rest.replace(n, " ")
        if not found:
            ing, _, how = permit.lookup({"name": piece})
            found = sorted(ing) if ing and how != "none" else []
        out += found
    return list(dict.fromkeys(out))


@lru_cache(maxsize=1)
def _ingredient_names_longest_first() -> tuple[str, ...]:
    """단일 성분 품목의 성분 이름 전체 (계열이 없는 것도). 계열 있는 이름만 모으면 '이부프로펜피코놀'처럼 계열이 없는
    긴 이름이 빠져 안에 든 '이부프로펜'으로 읽혔다 (#202 리뷰)."""
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    if permit is None:
        return ()
    names = {
        next(iter(it.ingredients))
        for items in permit.by_ingredients.values()
        for it in items
        if len(it.ingredients) == 1
    }
    return tuple(sorted((n for n in names if len(n) >= 3), key=len, reverse=True))


@lru_cache(maxsize=1)
def _atc_class_by_ingredient() -> dict[str, tuple[str, ...]]:
    """허가 성분 이름 → ATC 계열. 단일 성분 품목만 보고, ATC가 있는 품목의 절반 넘게 같은 계열일 때만 넣는다
    (이부프로펜피코놀처럼 다른 ATC가 대부분인 성분은 소염진통제로 보지 않는다)."""
    import csv
    from collections import Counter, defaultdict

    from app.services.drug_lookup import DRUG_DATA_PATH
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    if permit is None or not DRUG_DATA_PATH.exists():
        return {}
    with DRUG_DATA_PATH.open(encoding="utf-8-sig") as f:
        atc = {r["ITEM_SEQ"]: (r.get("ATC_CODE") or "").strip() for r in csv.DictReader(f)}
    total: Counter[str] = Counter()
    hits: dict[str, Counter[str]] = defaultdict(Counter)
    for items in permit.by_ingredients.values():
        for it in items:
            code = atc.get(it.item_seq, "")
            if len(it.ingredients) != 1 or not code:
                continue
            (ing,) = it.ingredients
            total[ing] += 1
            k = (
                None
                if code.startswith(ATC_NOT_CLASS)
                else next((k for pre, k in sorted(ATC_CLASS, key=lambda x: -len(x[0])) if code.startswith(pre)), None)
            )
            if k:
                hits[ing][k] += 1
    return {ing: tuple(k for k, n in c.items() if n * 2 > total[ing]) for ing, c in hits.items() if c}


def label_items(m: dict[str, Any]) -> list[dict[str, Any]]:
    """그 약의 허가 문장 항목 [{text, kind: 금기|주의, source, field?}]."""
    return [dict(x) for x in _label_items(_med_key(m))]


def _med_key(m: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    keep = (
        "medication_id",
        "name",
        "ingredient",
        "item_seq",
        "insurance_code",
        "route",
        "dosage_form",
        "name_on_prescription",
    )
    return tuple((k, str(m.get(k))) for k in keep if m.get(k) is not None)


@lru_cache(maxsize=1024)
def _label_items(med_key: tuple[tuple[str, str], ...]) -> tuple[dict[str, Any], ...]:  # noqa: C901
    from app.services.guide import drug_reference as dr
    from app.services.guide import unreviewed_drug_reference as ur

    m: dict[str, Any] = dict(med_key)
    if "medication_id" in m:
        m["medication_id"] = int(m["medication_id"]) if str(m["medication_id"]).isdigit() else m["medication_id"]
    items: list[dict[str, Any]] = []
    idx = dr._default_index()
    doc, mt = idx.find(m)
    if doc is not None and mt.method != "none" and doc.get("status") == "done":
        # 제품별 주의(product_cautions)는 문서가 처방된 그 제품일 때만 (다른 제품 문서의 제품 주의를 걸지 않음, PR #152 리뷰)
        fields = ("cautions", "product_cautions") if mt.used_as_same_product else ("cautions",)
        for fld in fields:
            v = doc.get(fld) or []
            for t in re.split(r"(?<=[.다요])\s+", v) if isinstance(v, str) else v:
                text = (t.get("text") or "") if isinstance(t, dict) else str(t)  # product_cautions는 {text, …} 목록
                if text.strip():
                    items.append({"text": text.strip(), "kind": "주의", "source": f"검수 문서 {doc['key']}"})
    elif idx.permit is not None:
        pre = ur.default_prefetched().items
        _, cands, _ = idx.permit.lookup(m)
        seqs = [str(m.get("item_seq") or "")] + [c.item_seq for c in cands]
        seq = next((s for s in seqs if s and s in pre), None)
        if seq:
            secs = pre[seq].doc.sections or {}
            contra = secs.get("contraindication") or ""
            for it in tn.split_items(contra) if contra else []:
                items.append(
                    {
                        "text": it["text"],
                        "kind": "주의" if "신중" in it["text"] else "금기",
                        "source": f"허가 원문 {seq}",
                    }
                )
            # 신중 투여 단락 ('페니실린계 항생물질에 과민반응의 병력이 있는 환자'): 금기가 아니라 주의로 건다
            careful = secs.get("careful") or ""
            for it in tn.split_items(careful) if careful else []:
                if it["text"].rstrip().endswith(":"):  # '다음 환자에는 신중히 투여할 것.:' 머리말만 있는 줄
                    continue
                items.append({"text": it["text"], "kind": "주의", "source": f"허가 원문 {seq}"})
            for fld in ("warning", "general"):
                for s in re.split(r"(?<=[.다])\s+", secs.get(fld) or ""):
                    if s.strip():
                        items.append(
                            {"text": s.strip(), "kind": "주의", "source": f"허가 원문 {seq}", "field": "general"}
                        )
    return tuple(items)


def _bare(x: str) -> str:
    x = re.sub(r"\s+", "", x or "")
    for w in SALT:
        x = x.replace(w, "")
    return x


def same_ingredient_hit(entry: str, m: dict[str, Any]) -> str | None:
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    if permit is None:
        return None
    ing, _, how = permit.lookup(m)
    if not ing or how not in SAME_INGREDIENT_HOWS:
        return None
    e = _bare(entry)
    return next((x for x in ing if len(e) >= 2 and _bare(x) == e), None)


def related(entry: str, m: dict[str, Any]) -> bool:
    """이 약과 관계를 판단할 수 있거나 관계가 있을 수 있는 입력인가 (무관 문장 정리는 False일 때만)."""
    from app.services.guide.allergy_label_rules import categories_of
    from app.services.guide.merge import allergy_ingredients

    if allergy_ingredients(entry) or all_class_words(entry) or categories_of(entry) or same_ingredient_hit(entry, m):
        return True
    w = _bare(entry)
    return any(w and w in _bare(it["text"]) for it in label_items(m))


def class_hit(entry: str, m: dict[str, Any]) -> dict[str, Any] | None:
    """계열 알레르기 낱말과 과민·알레르기 낱말이 함께 든 허가 원문 금기·경고 항목, 또는 검수 문서의 성분 공통 주의(금기) 문장.

    검수 문서 문장도 본다: 크로세프건조시럽처럼 같은 성분 다른 제품의 검수 문서를 쓰는 약은 허가 원문 항목이 없어
    '허가 문장을 확인하지 못했어요'가 나오는데, 같은 카드 주의에는 검수 문서의 '세팔로스포린계 … 먹이지 않아요'가 들어가
    서로 모순됐다. 검수 문서는 성분 공통 주의(cautions)만 쓰고(제품별 주의는 같은 제품일 때만, label_items), 금기 문장만 잡는다.
    """
    ws = all_class_words(entry)
    if not ws:
        return None
    for it in label_items(m):
        t = it["text"]
        if it.get("field") == "general":  # 일반 주의 문장은 병용 요법 설명 등 무관한 계열 문장이 많아 쓰지 않음
            continue
        src = str(it.get("source", ""))
        reviewed = src.startswith("검수 문서")
        if not (src.startswith("허가 원문") or (reviewed and (REVIEWED_TABOO.search(t) or REVIEWED_CAREFUL.search(t)))):
            continue
        if any(w in t for w in ws) and ALLERGY_CTX.search(t) and "병용" not in re.sub(r"\s+", "", t):
            if reviewed:  # 세파클러 '페니실린 알레르기나 … 꼭 알려요'는 금기가 아니라 주의 (소아 6차 안전 변형 S4)
                return {**it, "kind": "금기" if REVIEWED_TABOO.search(t) else "주의"}
            return it
    return None


def dz_hit(dz: str, m: dict[str, Any]) -> dict[str, Any] | None:
    rx = DZ.get(LABEL_DZ.get(dz, dz))  # 이식 병력은 그 장기 질환의 허가 문장으로 찾는다
    if not rx:
        return None
    items = label_items(m)
    for it in items:
        if it["kind"] == "금기" and re.search(rx, it["text"]) and PATIENT.search(it["text"]):
            return it
    for it in items:
        if it.get("field") == "general":
            continue
        if (
            re.search(rx, it["text"])
            and PATIENT.search(it["text"])
            and re.search(
                r"투여하지\s*말|신중히\s*투여|금기|먹이지\s*(?:않|말|마)|쓰지\s*(?:않|말|마)|사용하지\s*(?:않|말|마)",
                it["text"],
            )
        ):
            return it
    return None


# 처방 메모(보호자·약사 입력)에서 질환을 읽는 낱말. 허가 문장용 DZ와 따로 둔다 (PR #152 추가 리뷰).
# '간'·'신장'·'심장'은 앞뒤가 다른 글자가 아닌 낱말이고 뒤에 질환 낱말이 올 때만 ('간헐적'·'야간'·'심장잡음'·'정신장애'는 아님).
_W = r"(?:(?<![가-힣])|(?<=만성)|(?<=급성)|(?<=중증)|(?<=선천성))"  # 낱말 시작 (만성·급성·중증·선천성 붙여 쓰기는 허용)
_ILL = r"\s*(?:질환|장애|병|부전|염|기능\s*(?:장애|이상|저하))"
# 장기 이름만 적은 경우('기저질환: 간', '간·신장 질환', '간과 신장 질환'): 뒤가 끝·괄호·가운뎃점·이음말일 때만.
# '간 수치 정상'·'신장 180cm'·'간식'은 아님 (PR #152 추가 리뷰 6번)
_ORGAN_END = r"(?=\s*(?:$|[()（）·ㆍ/]|(?:와|과|및|이나|또는)\s))"
MEMO_DZ = {
    "천식": r"천식",
    "간 질환": _W + r"간(?:" + _ILL + r"|\s*경변|\s*경화|\s*수치\s*(?:이상|상승))|지방간|" + _W + r"간" + _ORGAN_END,
    "신장 질환": _W
    + r"(?:(?:신장|콩팥)"
    + _ILL
    + r"|신\s*(?:부전|장애|기능\s*(?:장애|이상|저하))|신증후군)|"
    + _W
    + r"(?:신장|콩팥)"
    + _ORGAN_END,
    "경련": r"경련|뇌전증|간질(?![성환])",  # '간질환'은 간 질환
    "심장 질환": _W + r"심장" + _ILL + r"|부정맥|심부전",
}
# 이식 병력은 지금의 질환으로 단정하지 않되, 그 장기 허가 문장은 확인하도록 이름을 따로 둔다 (표시 이름 → DZ 허가 낱말)
# 심장 수술·심장잡음도 질환으로 단정하지 않고, 심장 질환 허가 문장이 있는 약에 '해당하는지 확인'만 붙인다 (남은 문제 117)
MEMO_HISTORY = {
    "신장 이식 병력": ("신장 질환", r"(?:신장|콩팥)\s*이식"),
    "간 이식 병력": ("간 질환", r"간\s*이식"),
    "심장 수술 병력": ("심장 질환", r"심장\s*(?:판막\s*)?(?:수술|시술)"),
    "심장잡음": ("심장 질환", r"심장?\s*잡음"),
}
LABEL_DZ = {name: dz for name, (dz, _) in MEMO_HISTORY.items()}
# '간질환 없음', '간질환(없음)', '신장질환(-)'
MEMO_NEG = re.compile(r"^\s*[(（]?\s*(?:은|는|이|가|도)?\s*(?:없|아님|아니|음성|정상|부인|[-−]\s*(?:[)）]|$))")
# 질환 바로 뒤의 '앓은 적 없어요'·'있었던 적 없음'·'앓지 않았어요' (#306 리뷰). '천식으로 입원한 적 없어요'는 천식이 없다는 뜻이 아니다
MEMO_NEVER = re.compile(
    r"^\s*(?:을|를|이|가|은|는|에|도)?\s*(?:"
    r"(?:앓은|앓았던|걸린|있었던|있던|있은|생긴|겪은|일으킨|한|받은|진단\s*(?:을\s*)?받은)\s*적[은이도]?\s*(?:한\s*번도\s*|전혀\s*)?없"
    r"|(?:앓지|걸리지|있지)[는도]?\s*않)"
)
# '간질환·신장질환 없음'처럼 뒤 부정을 함께 받는 이음
MEMO_JOIN = re.compile(r"^\s*(?:[·ㆍ]|와|과|및|이나|나|또는)?\s*$")
MEMO_FAMILY = re.compile(
    r"가족|부모|어머니|아버지|엄마|아빠|형제|자매|언니|오빠|누나|할머니|할아버지|모친|부친|사촌|삼촌"
    r"|(?<![가-힣])(?:이모|고모)"
    r"|동생(?!(?:이|을)?\s*(?:태어|생기|생긴))"  # '동생이 태어난 뒤 천식이 심해졌어요'는 이 아이 이야기다
    r"|(?<![가-힣])(?:큰|작은|둘째|첫째)?형(?=이|은|도|의|과|님|들|\s|$)"  # '형광등'·'형태'는 아님
    # 친구는 바로 뒤에 질환이 올 때만 친구 이야기다. '친구 집에 다녀온 뒤 천식이 심해졌어요'는 이 아이 이야기다 (#306 리뷰)
    r"|친구(?:들)?(?:이|가|은|는|의)?\s*(?=" + "|".join(f"(?:{rx})" for rx in MEMO_DZ.values()) + r")"
)
# 가족 뒤에 이 아이를 다시 말하면 그 뒤만 본다 ('형제 중 우리 아이만 천식이 있어요'). '우리 아이 아빠'는 가족 이야기다
MEMO_CHILD = re.compile(r"(?:우리|저희)\s*(?:아이|애)|(?<![가-힣])(?:얘|아이|본인|환아)(?=는|은|만|도|가|이|\s)")


def _memo_hits(clause: str) -> list[str]:
    """메모 한 토막 → 아이에게 있다고 적힌 질환 이름들. 부정('없음·아님')·가족 병력은 뺀다."""
    if family := list(MEMO_FAMILY.finditer(clause)):
        child = MEMO_CHILD.search(clause, family[-1].end())
        if not child:
            return []
        clause = clause[child.end() :]
    found = [(m.start(), m.end(), k) for k, rx in MEMO_DZ.items() for m in re.finditer(rx, clause)]
    found += [(m.start(), m.end(), k) for k, (_, rx) in MEMO_HISTORY.items() for m in re.finditer(rx, clause)]
    found.sort()
    out: list[str] = []
    negated_next = False
    for i in range(len(found) - 1, -1, -1):  # 뒤에서부터: 부정이 이음('·', '와')으로 묶인 앞 질환에도 걸리게
        s, e, k = found[i]
        nxt = found[i + 1][0] if i + 1 < len(found) else len(clause)
        tail = clause[e:nxt]
        neg = bool(MEMO_NEG.match(tail) or MEMO_NEVER.match(tail)) or (
            i + 1 < len(found) and MEMO_JOIN.match(tail) and negated_next
        )
        negated_next = neg
        if not neg:
            out.append(k)
    return out


# 특이사항 칸에 그냥 적은 글('천식이 있어요')에서는 질환이 아닌 말을 먼저 지운다: 장기 이름만 적은 '신장'(키)·'간'은 보지 않고
# (_ORGAN_END), '위경련'·'눈꺼풀 경련'은 경련(뇌전증) 병력이 아니다
_NOT_DISEASE = re.compile(r"(?:위|장|복부|근육|다리|종아리|손발?|발|눈|눈꺼풀|안면|얼굴)\s*경련")
# 질환 뒤에 조금 떨어져 나오는 부정: '천식 검사했는데 아니래요', '천식 진단은 안 받았어요'. '천식이 아닌지 걱정돼요'는 부정이 아니다
_FREE_NEG = re.compile(
    r"아니(?:래|라|에|었|다|고|예|야)|아닌(?!지|가)|아님|정상|진단[은을]?\s*(?:안|못)|없(?:어|음|다|습|대|네)"
)


# 질환과 부정 사이에 이 말이 있으면 부정은 질환이 아니라 다른 증상에 걸린다 ('천식이 있고 열은 없어요', '천식인데 기침은 없어요')
_OTHER_SUBJECT = re.compile(r"있|으로|입원|앓|받았|인데|이고|이라|때문|약|열|기침|콧물|구토|토[는은도]|설사|발진")


# 부정이 누구 이야기인지 볼 때는 '친구는 검사했는데 천식이 아니래요'의 친구도 다른 사람으로 본다 ('친구 집에 다녀온 뒤'는 아님)
_OTHER_PERSON = re.compile(MEMO_FAMILY.pattern + r"|친구(?:들)?(?:이|가|은|는|도)(?=\s)")


def _about_other(before: str) -> bool:
    """질환 앞의 글로 보아 다른 사람 이야기인지. 가족·친구 뒤에 이 아이를 다시 말하면 아이 이야기다."""
    others = list(_OTHER_PERSON.finditer(before))
    return bool(others) and not MEMO_CHILD.search(before, others[-1].end())


# 질환을 말하기 전에 가족·친구나 이 아이를 다시 말하는지
_PERSON_FIRST = re.compile(
    "(?:(?!"
    + "|".join(rx for rx in MEMO_DZ.values())
    + r").)*?(?:"
    + _OTHER_PERSON.pattern
    + "|"
    + MEMO_CHILD.pattern
    + ")"
)


def _split_at_inde(segment: str) -> list[str]:
    """'…인데'로 이은 글을 나눈다. '엄마가 천식인데 천식이 유전될까 걱정돼요'는 뒤도 엄마 이야기의 이어짐이라 나누지 않는다 (#318 리뷰)."""
    parts, start = [], 0
    for m in re.finditer(r"(?<=[가-힣])인데\s", segment):
        if not _about_other(segment[start : m.start()]) or _PERSON_FIRST.match(segment, m.end()):
            parts.append(segment[start : m.start()])
            start = m.end()
    return [*parts, segment[start:]]


def _free_text_hits(text: str) -> set[str]:
    """머리말 없이 적은 특이사항 → 질환 이름들. 부정·가족 병력은 뺀다."""
    hits: set[str] = set()
    segments = re.split(r"[,，/、;.!?\n]+|(?<=[가-힣])(?:지만|는데|은데|고)\s", _NOT_DISEASE.sub(" ", text))
    for clause in [c for segment in segments for c in _split_at_inde(segment)]:
        for name in _memo_hits(clause):
            rx = MEMO_DZ.get(name) or MEMO_HISTORY[name][1]
            if re.search(rx.replace(_ORGAN_END, r"(?!)"), clause):
                hits.add(name)
    # 토막을 나누면 '천식 검사했는데 아니래요'의 부정이 떨어지므로, 질환 뒤 같은 문장 안의 부정은 나누기 전 글로 본다
    # '우리 아이는 천식이에요. 친구는 천식이 아니에요'처럼 다른 사람의 부정이면 아이의 질환은 그대로 둔다 (#306 리뷰)
    for sentence in re.split(r"[.!?\n]+", text):
        for part in re.finditer(r"[^,，;]+", sentence):
            for name in list(hits):
                rx = MEMO_DZ.get(name) or MEMO_HISTORY[name][1]
                ends = [m.end() for m in re.finditer(rx, part[0])]
                neg = _FREE_NEG.search(part[0], ends[-1]) if ends else None
                between = part[0][ends[-1] : neg.start()] if neg else ""
                if not neg or len(between) > 12 or _OTHER_SUBJECT.search(between):
                    continue
                if not _about_other(sentence[: part.start() + ends[-1]]):
                    hits.discard(name)
    return hits


def diseases(prescription: dict[str, Any]) -> list[str]:
    """특이사항(symptom_notes)에 적힌 기저질환 → 질환 이름들 (DZ 순서, 그다음 이식·수술 병력).

    '기저질환: …' 머리말이 있으면 그 뒤를 보고, 나머지 글('천식이 있어요')도 본다. 예전에는 머리말이 있어야만 읽어,
    화면의 특이사항 칸에 적은 질환이 약 주의사항과 이어지지 않았다.
    """
    t = prescription.get("symptom_notes") or ""
    m = re.search(r"기저질환\s*[:：]\s*([^\n.]+)", t)
    hits: set[str] = set()
    if m:
        # 쉼표 등으로 나눈 토막마다 본다 (PR #152 추가 리뷰: '간헐적'·'야간'·'심장잡음 없음'·가족 병력은 질환이 아님)
        hits = {k for clause in re.split(r"[,，/、;]+", m.group(1)) for k in _memo_hits(clause)}
        t = f"{t[: m.start()]}\n{t[m.end() :]}"
    hits |= _free_text_hits(t)
    return [k for k in [*DZ, *MEMO_HISTORY] if k in hits]


# 허가 원문이 서로를 함께 금기로 적는 계열: 베타락탐계(페니실린계, 세펨계), '아스피린이나 다른 비스테로이드성 소염진통제'
RELATED_CLASSES = (frozenset({"페니실린", "세팔로스포린"}), frozenset({"아스피린", "소염진통제"}))


def _entry_classes(entry: str) -> set[str]:
    """알레르기 입력의 계열 이름. '베타락탐'은 페니실린·세팔로스포린 둘 다."""
    words = set(all_class_words(entry))
    return {k for k in ("페니실린", "세팔로스포린", *(c for _, c in ATC_CLASS)) if words & set(CLASS_WORDS[k])}


def _med_classes(m: dict[str, Any]) -> set[str]:
    """이 약 성분의 ATC 계열. 허가 품목을 못 찾으면 이름에 든 성분으로 본다."""
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    ingredients = permit.lookup(m)[0] if permit is not None else None
    by_ing = _atc_class_by_ingredient()
    if found := {k for ing in ingredients or () for k in by_ing.get(ing, ())}:
        return found
    return set(atc_classes(str(m.get("name") or "")))


def _same_or_related_class(entry: str, m: dict[str, Any]) -> bool:
    entry_classes = _entry_classes(entry)
    if not entry_classes:
        return False
    med = _med_classes(m)
    return bool(entry_classes & med) or any(entry_classes & g and med & g for g in RELATED_CLASSES)


def class_rule_hits(allergies: list[str], m: dict[str, Any]) -> list[tuple[list[str], Any]]:
    """같은 성분(허가 품목)·계열(허가 문장)에 걸린 (입력들, 규칙) 모두. 다른 규칙이 이미 잡은 입력은 부르는 쪽에서 뺀다."""
    from app.services.guide import generator as gen

    out: list[tuple[list[str], Any]] = []
    if same := [a for a in allergies if same_ingredient_hit(a, m)]:
        out.append((same, gen.SAME_INGREDIENT_RULE))
    left = [a for a in allergies if a not in same]
    while left:
        a = left.pop(0)
        if it := class_hit(a, m):
            hit = _class_rule(a, it, [a, *left], m)
            out.append(hit)
            left = [b for b in left if b not in hit[0]]
    return out


def class_unchecked(allergies: list[str], m: dict[str, Any]) -> tuple[list[str], Any] | None:
    """계열 알레르기인데 이 약의 허가 원문 문장이 없어 실제로 확인하지 못한 입력 → '확인 못 함' 안내. 없으면 None.

    - 계열 이름만 적은 입력('세팔로스포린'): 앱의 다른 규칙이 판단하지 못하므로 어느 약이든 안내한다.
    - 다른 규칙으로도 확인하는 입력('페니실린'·'이부프로펜'): 그 규칙은 같은 성분만 본다. 이 약이 같은 계열이거나
      허가 원문이 함께 금기로 적는 계열이면 안내한다. 예전에는 페니실린 알레르기 아이가 허가 원문이 없는 세팔로스포린을
      처방받아도 아무 안내가 없었다.
    """
    from app.services.guide import generator as gen

    unchecked = [
        a for a in allergies if (class_words(a) and not gen.is_checked_allergy(a)) or _same_or_related_class(a, m)
    ]
    # 허가 원문 문장으로 확인했고 걸리지 않음
    if not unchecked or any(str(it.get("source", "")).startswith("허가 원문") for it in label_items(m)):
        return None
    return unchecked, _class_unchecked_rule()


def _class_rule(a: str, it: dict[str, Any], allergies: list[str], m: dict[str, Any]) -> tuple[list[str], Any]:
    """계열 알레르기 a가 문장 it에 걸렸을 때의 (입력들, 규칙). 출처가 검수 문서면 '식약처 허가정보'라고 쓰지 않는다."""
    from app.services.guide import generator as gen

    # 같은 문장에 걸리는 다른 계열 입력도 함께 ('세팔로스포린, 베타락탐' → 베타락탐만 '확인 못 함'으로 남던 것)
    same = [b for b in allergies if b == a or (class_hit(b, m) or {}).get("text") == it["text"]]
    # 따옴표 뒤에 마침표가 오므로 인용 끝 마침표는 뺀다 ('…꼭 알려요.”.' → '…꼭 알려요”.')
    quote = cut(tn.SECTION_HEAD.sub("", HEAD_RE.sub("", it["text"]))).rstrip(".")
    reviewed = str(it.get("source", "")).startswith("검수 문서")
    taboo = it["kind"] == "금기"
    template = {
        (True, True): CLASS_CAUTION_REVIEWED,
        (True, False): CLASS_CAUTION_REVIEWED_CAREFUL,
        (False, True): CLASS_CAUTION,
        (False, False): CLASS_CAUTION_CAREFUL,
    }[(reviewed, taboo)]
    sent = template.format(a=", ".join(same), quote=quote)
    if reviewed:
        why = REVIEWED_WHY if taboo else REVIEWED_CAREFUL_WHY
    else:
        why = gen.LABEL_WHY if it["kind"] == "금기" else "식약처 허가정보에 주의로 적혀 있어요"
    return same, gen.AllergyRule((), frozenset(), (), why, _esc(sent))


def _esc(s: str) -> str:
    return s.replace("{", "{{").replace("}", "}}")


def apply_label_followups(  # noqa: C901
    guide: dict[str, Any],
    hit_ids: set[int],
    allergies: list[str],
    medications: list[dict[str, Any]],
    prescription: dict[str, Any],
) -> dict[str, Any]:
    """apply_allergy_cautions 뒤: 무관 알레르기 LLM 문장 정리 + 기저질환 허가 문장 연결."""
    from app.services.guide import generator as gen
    from app.services.guide import sentence_guard as sg  # sentence_guard가 이 모듈을 불러 함수 안에서 부른다
    from app.services.guide import service

    by = {m["medication_id"]: m for m in medications}
    for card in guide.get("medications") or []:
        mid = card.get("medication_id")
        if mid in hit_ids:
            continue
        mm = by.get(mid)
        unrel = [a for a in allergies if mm is not None and label_items(mm) and not related(a, mm)]
        # 무관 알레르기 문장만 문장 단위로 뺀다. 칸째 빼면 칸 수를 맞추느라 같은 칸에 이어 붙은 진료 안내·부작용 목록까지
        # 사라졌다 (푸로스판시럽 + 우유 알레르기, PR #184 리뷰)
        keep = sg.keep_safety_all(
            card.get("cautions") or [],
            lambda s, unrel=unrel: bool(ALLERGY_CTX.search(s))
            and any(re.sub(r"\s+", "", a) and re.sub(r"\s+", "", a) in re.sub(r"\s+", "", s) for a in unrel),
        )
        if keep or not card.get("cautions"):
            card["cautions"] = keep
    for dz in diseases(prescription):
        for card in guide.get("medications") or []:
            m = by.get(card.get("medication_id"))
            if not m:
                continue
            it = dz_hit(dz, m)
            if not it:
                continue
            src = "식약처 허가정보" if it["source"].startswith("허가 원문") else "허가정보 요약(검수 문서)"
            sent = DZ_TAIL.format(q=cut(HEAD_RE.sub("", it["text"])), dz=dz, src=src)
            if sent not in (card.get("cautions") or []):
                # 맨 앞에 넣고, 4칸을 넘으면 끝 문장들을 이어 붙인다 (기존 주의 문장을 버리지 않음, PR #152 리뷰)
                card["cautions"] = tn.fit(card.get("cautions") or [], sent, MAX_CAUTIONS)[0]
            pc = card.setdefault("pharmacist_check", {})
            pc["needed"] = True
            # 출처가 검수 문서면 '식약처 허가정보'라고 쓰지 않는다. 80자는 이유 하나씩 줄여 맞춘다 (예전에는 길이를 보지 않고
            # 앞에 붙여 80자를 넘는 이유가 저장 답 재생에서 10카드 나왔다, #152 남은 문제 2)
            why = gen.LABEL_WHY if it["source"].startswith("허가 원문") else DZ_REVIEWED_WHY
            pc["reason"] = service._merge_reasons([f"{dz}: {why}", *service._reason_parts(pc.get("reason"))])
    return guide
