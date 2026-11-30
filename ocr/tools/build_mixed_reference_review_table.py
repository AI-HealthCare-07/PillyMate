"""M2-3: 다른 제품 문서(fuzzy·같은 성분)로 연결된 약의 보관·주의를 사람이 대조할 표.
개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 `uv run python -m ocr.tools.<이름>`으로 실행한다.
"""

import json
import re
from pathlib import Path

from app.services.guide.drug_reference import _default_index, build_references_with_report
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]

docs = {d["key"]: d for d in _default_index().drugs}
ADDITIVE = re.compile(r"[^.]*(과당|백당|유당|아스파탐|갈락토|페닐케톤)[^.]*\.")
rows = {}
mid = 0
for path in sorted((ROOT / "ocr/tests/clova_responses").glob("*.json")):
    saved = json.loads(path.read_text(encoding="utf-8"))
    meds = []
    for m in build_result_from_fields(saved["fields"], saved["source_type"])["medications"]:
        mid += 1
        meds.append(normalize_medication({**m, "medication_id": mid}))
    _, report = build_references_with_report(meds)
    for med, mt in zip(meds, report, strict=True):
        if mt.method not in ("fuzzy", "permit_ingredient", "ingredient"):
            continue
        k = (med["name"], mt.method, mt.key)
        r = rows.setdefault(k, {"photos": [], "bag_storage": set()})
        r["photos"].append(path.stem)
        if med.get("pharmacy_info") and med["pharmacy_info"].get("storage"):
            r["bag_storage"].add(med["pharmacy_info"]["storage"])
print(
    "| 약 (OCR 이름) | 사진 | 연결 | 연결 문서 | 문서 보관 | 같은 사진 약봉투 보관 | 문서의 첨가물·제형 주의 | 확인 |"
)
print("|---|---|---|---|---|---|---|---|")
for (name, method, key), r in sorted(rows.items()):
    d = docs[key]
    add = " ".join(m.group(0).strip() for m in ADDITIVE.finditer(d.get("cautions", ""))) or "-"
    print(
        f"| {name} | {', '.join(r['photos'])} | {method} | {key} | {d.get('storage', '')} | {', '.join(sorted(r['bag_storage'])) or '-'} | {add} | ☐ |"
    )
