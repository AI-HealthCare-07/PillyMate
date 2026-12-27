"""'질정'이 든 이름이 질에 넣는 약(카네스텐질정)인지 먹는 정제(세프프로질정)인지 가른다.

약 이름은 '상표명(없으면 주성분명) + 제형' 순서라(식약처 고시 「의약품의 품목허가·신고·심사 규정」 제10조),
같은 '질정'도 끊는 곳이 다르다: 카네스텐+질정, 세프프로질+정. 글자만으로는 가를 수 없어 짐작하지 않고
허가 약 목록(ocr/data/vaginal_medicine_names.csv)에서 그 약을 찾아 정한다.

- 목록의 mark 칸은 허가정보의 ATC 코드로 만든다(tools/build_permit_drug_name_dictionary.py). 이름에 질정·질캡슐이 든 약은
  ATC가 G(비뇨생식기)면 Y, 아니면 N. 이름에 '질'이 없어도 정제·캡슐이고 G01(부인과 항감염제)이면 Y.
- 업소명은 생략할 수 있어서(같은 조) '도네페질정'이 목록의 '환인도네페질정'들과 끝이 같고 답이 모두 같으면 그 답을 쓴다.
- 목록에 없으면 처방전 괄호 속 성분을 본다. 성분 이름에 '질'이 있으면(세프프로질·도네페질) 먹는 약이다.
  반대로 성분에 '질'이 없다고 질정으로 정하지는 않는다: 프로비질정(모다피닐)·마스질정은 상표가 '질'로 끝나는 먹는 약이다.
- 그래도 모르면 None. 화면이 보호자에게 먹는 약인지 묻는다.
"""

import csv
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

VAGINAL_LIST_PATH = Path(__file__).resolve().parent / "data" / "vaginal_medicine_names.csv"

# 화면(frontend/src/api/prescriptionConfirm.js VAGINAL_LOOKALIKE)과 같은 규칙이라 한쪽을 고치면 다른 쪽도 고친다.
_LOOKALIKE = re.compile(r"질\s*(?:서방)?정(?![가-힣])|질\s*캡슐")
_SOFT_OR_HARD_CAPSULE = re.compile(r"[연경]질\s*캡슐")
_STRENGTH = re.compile(r"\d+(?:\.\d+)?(?:밀리그[램람]|마이크로그[램람]|그[램람]|mg|mcg|g|%)", re.IGNORECASE)
_TAIL = re.compile(r"[(\[（［/／]")
_MIN_SUFFIX = 5  # 업소명을 뺀 이름으로 볼 최소 글자 수. '프로질정'처럼 짧게 잘린 글자는 보지 않는다
_INSERTED = re.compile(r"질\s*내|질에|삽입")


def looks_vaginal(name):
    """이름에 질정·질캡슐로 읽힐 글자가 있는지. '연질캡슐'·'경질캡슐'의 '질캡슐'은 캡슐 종류라 뺀다."""
    main_name = _TAIL.split(name or "", maxsplit=1)[0]
    return bool(_LOOKALIKE.search(_SOFT_OR_HARD_CAPSULE.sub("캡슐", main_name)))


def vaginal_mark(name, atc_code):
    """허가정보 한 품목 → 목록의 mark 칸. 'Y' 질에 넣는 약, 'N' 먹는 약, '' 해당 없음이거나 ATC가 없어 모름."""
    atc = (atc_code or "").strip().upper()
    if looks_vaginal(name):
        return "" if not atc else "Y" if atc.startswith("G") else "N"
    return "Y" if atc.startswith("G01") and re.search(r"정(?![가-힣])|캡슐|캅셀", name) else ""


def _brand_key(name):
    """'도네페질정 5mg/1정' → '도네페질정'. 함량이 달라도 같은 상표면 같은 약으로 본다."""
    text = _TAIL.split(unicodedata.normalize("NFKC", name or "").strip(), maxsplit=1)[0]
    return re.sub(r"\s", "", _STRENGTH.sub("", text)).lower()


@lru_cache(maxsize=1)
def _permit_marks():
    by_name, by_code = defaultdict(set), defaultdict(set)
    with VAGINAL_LIST_PATH.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            by_name[_brand_key(row["name"])].add(row["mark"])
            for code in row["edi_codes"].split():
                by_code[code].add(row["mark"])
    return dict(by_name), dict(by_code)


def is_vaginal_medicine(name, insurance_code=None, usage=None):
    """질에 넣는 약이면 True, 먹는 약이면 False, 해당 없거나 알 수 없으면 None (looks_vaginal이면 '알 수 없음').

    보험코드와 이름이 서로 다른 답을 가리키면(코드나 이름을 잘못 읽음) 정하지 않는다.
    """
    by_name, by_code = _permit_marks()
    key = _brand_key(name)
    marks = by_name.get(key, set()) | by_code.get(insurance_code or "", set())
    if not marks and looks_vaginal(name) and len(key) >= _MIN_SUFFIX:
        marks = {mark for full_name, found in by_name.items() if full_name.endswith(key) for mark in found}
    if marks == {"Y"}:
        return True
    if marks == {"N"}:
        return False
    if marks or not looks_vaginal(name):
        return None
    in_brackets = " ".join(re.findall(r"[(\[（［]([^)\]）］]*)", name or ""))
    if "질" in re.sub(r"질산|질정|[연경]질", "", in_brackets):
        return False
    return True if usage and _INSERTED.search(usage) else None


def form_and_route(name, dosage_form, route, insurance_code=None, usage=None):
    """이름 글자로 정한 제형·경로를 허가 자료로 바로잡는다.

    질에 넣는 약은 서버 제형 목록에 없어 ETC·EXTERNAL. 질정처럼 보이는데 알 수 없으면 비워 두어 화면이 묻게 한다.
    """
    vaginal = is_vaginal_medicine(name, insurance_code, usage)
    if vaginal:
        return "ETC", "EXTERNAL"
    if vaginal is None and looks_vaginal(name):
        return None, None
    return dosage_form, route
