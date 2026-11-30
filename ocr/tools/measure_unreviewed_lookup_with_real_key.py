"""M2-2: 검수 문서가 없는 약을 실제 식약처 API로 조회할 때 실패·시간 초과 수. 사진 단위로 캐시를 비우고 6초 예산으로 돈다.
개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 `uv run python -m ocr.tools.<이름>`으로 실행한다.
"""

import json
import time
from pathlib import Path

from app.services.guide import unreviewed_drug_reference as u
from app.services.guide.drug_reference import build_references_with_report
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]

print("key set:", u.lookup_enabled())
permit = default_permit_index()
mid = 0
for path in sorted((ROOT / "ocr/tests/clova_responses").glob("*.json")):
    saved = json.loads(path.read_text(encoding="utf-8"))
    res = build_result_from_fields(saved["fields"], saved["source_type"])
    meds = []
    for m in res["medications"]:
        mid += 1
        meds.append(normalize_medication({**m, "medication_id": mid}))
    refs, report = build_references_with_report(meds)
    missing = [m for m in meds if m["medication_id"] not in refs]
    if not missing:
        continue
    for m in missing:
        item, same = u.target_item(m, permit)
        print(f"  {path.stem} {m['name']}: 대표 품목 {item.item_name if item else '없음(허가 CSV에서 못 찾음)'}")
    u._cache.clear()
    t = time.monotonic()
    got = u.unreviewed_references(missing)
    print(f"{path.stem}: 빠진 약 {len(missing)}, 검수 전 요약 {len(got)}, {time.monotonic() - t:.1f}초")
