"""샘플 약 전체의 대표 품목으로 식약처 API(허가 상세+DUR+e약은요) 응답 시간. 그리고 사진 단위 6초 예산 시뮬레이션.
개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 `uv run python -m ocr.tools.<이름>`으로 실행한다.
"""

import json
import statistics
import time
from pathlib import Path

from app.services.guide import unreviewed_drug_reference as u
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]

permit = default_permit_index()
photos = []
mid = 0
for path in sorted((ROOT / "ocr/tests/clova_responses").glob("*.json")):
    saved = json.loads(path.read_text(encoding="utf-8"))
    meds = []
    for m in build_result_from_fields(saved["fields"], saved["source_type"])["medications"]:
        mid += 1
        meds.append(normalize_medication({**m, "medication_id": mid}))
    photos.append((path.stem, meds))
# 1) 품목별 순차 시간 (캐시 없이)
seqs = {}
for _, meds in photos:
    for m in meds:
        item, _ = u.target_item(m, permit)
        if item:
            seqs.setdefault(item.item_seq, item.item_name)
times, found, failed = [], 0, 0
for seq, name in seqs.items():
    u._cache.clear()
    t = time.monotonic()
    src = u.fetch_sources(seq)
    dt = time.monotonic() - t
    times.append(dt)
    found += bool(src)
    failed += not src
    print(f"{name[:24]:24} {dt:4.1f}s {'찾음' if src else '없음/오류'}")
print(
    f"품목 {len(seqs)}개: 찾음 {found}, 없음·오류 {failed}, 중앙값 {statistics.median(times):.1f}s, 최대 {max(times):.1f}s, 4s 넘음 {sum(t > 4 for t in times)}"
)
# 2) 사진 단위: 모든 약을 검수 전 조회한다고 가정, 캐시 비우고 6초 예산
over = 0
for stem, meds in photos:
    u._cache.clear()
    t = time.monotonic()
    got = u.unreviewed_references(meds)
    targets = sum(1 for m in meds if u.target_item(m, permit)[0])
    dt = time.monotonic() - t
    over += len(got) < targets
    print(f"{stem}: 대상 {targets}, 받은 요약 {len(got)}, {dt:.1f}s")
print("예산 안에 다 못 받은 사진:", over, "/", len(photos))
