"""A6 측정: 미리 받은 식약처 원문 파일이 없을 때 / 있을 때, 약마다 참조가 어디서 오는지와 참조 찾는 시간.

개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 실행한다.

    DB_HOST=127.0.0.1 uv run --env-file envs/.local.env python -m ocr.tools.measure_prefetched_mfds_sources --json out.json

세트
  - 3차: ocr/tests/clova_responses_pediatric_3rd (저장된 CLOVA 응답 → build_result_from_fields)
  - 기존30: ocr/tests/clova_responses
  - 가상: app/data/pediatric_drug_ranking_2025.csv에서 검수 문서를 뺀 원외처방 순위 ≤ 100의 내복·외용 묶음마다
          허가 품목 1개를 고정 난수로 골라, 그 품목명과 보험코드(EDI 첫 번째)를 처방 약처럼 넣는다. 4개씩 한 처방.
          (공식 순위의 '실제 제품명'으로 만든 가상 처방. 처방 건수 비중은 반영하지 않음)

약마다 분류: 검수 문서 / 검수 전 정보(파일) / 검수 전 정보(API) / 참조 정보 없음(+이유)
시간: 처방 1장의 references_for와 같은 단계(검수 문서 찾기 + 검수 전 조회, 6초 예산)를 잰다. LLM 시간은 파일과 상관없어 재지 않는다.
'없이'는 실제 식약처 API를 부른다 (처방마다 메모리 캐시를 비운다, M2-2와 같은 방식).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any

from app.services.guide import unreviewed_drug_reference as u
from app.services.guide.drug_reference import build_references
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]
RANKING = ROOT / "app/data/pediatric_drug_ranking_2025.csv"
SEED = 20261202
PER_DOC = 4


def saved_docs(folder: str) -> list[tuple[str, list[dict[str, Any]]]]:
    docs = []
    for path in sorted((ROOT / "ocr/tests" / folder).glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        meds = build_result_from_fields(saved["fields"], saved["source_type"])["medications"]
        docs.append((path.stem, meds))
    return docs


def virtual_docs(top: int = 100) -> list[tuple[str, list[dict[str, Any]]]]:
    permit = default_permit_index()
    rng = random.Random(SEED)
    meds = []
    with RANKING.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rank = row["순위_검수뺌"]
            if not rank or int(rank) > top or row["투여경로"] not in ("내복", "외용") or not row["품목기준코드"]:
                continue
            item = permit.by_seq.get(rng.choice(sorted(row["품목기준코드"].split())))
            if item:
                code = item.edi_codes[0] if item.edi_codes else None
                meds.append(
                    {
                        "name": item.item_name,
                        "insurance_code": code,
                        "route": row["투여경로"],
                        "_group": f"{row['주성분코드4']}{row['제형코드']}",
                    }
                )
    rng.shuffle(meds)
    return [(f"virtual_{i // PER_DOC + 1:02d}", meds[i : i + PER_DOC]) for i in range(0, len(meds), PER_DOC)]


def measure(docs: list[tuple[str, list[dict[str, Any]]]], prefetched: u.PrefetchedSources) -> dict[str, Any]:
    permit = default_permit_index()
    u.default_prefetched = lambda: prefetched  # fetch_sources도 같은 파일을 보게 (없이 = 빈 파일)
    per_med: list[dict[str, Any]] = []
    times: list[float] = []
    mid = 0
    for name, raw in docs:
        meds = []
        for m in raw:
            mid += 1
            meds.append(
                normalize_medication({**{k: v for k, v in m.items() if not k.startswith("_")}, "medication_id": mid})
            )
        u._cache.clear()
        t = time.monotonic()
        reviewed = build_references(meds)
        missing = [m for m in meds if m["medication_id"] not in reviewed]
        unreviewed = u.unreviewed_references(missing) if missing else {}
        times.append(time.monotonic() - t)
        for m in meds:
            item, _ = u.target_item(m, permit)
            if m["medication_id"] in reviewed:
                kind, why = "검수 문서", ""
            elif m["medication_id"] in unreviewed:
                kind = "검수 전 정보(파일)" if item and prefetched.lookup(item.item_seq)[0] else "검수 전 정보(API)"
                why = ""
            else:
                kind = "참조 정보 없음"
                if not item:
                    why = "품목 못 찾음 (target_item None → 세션 3)"
                elif prefetched.lookup(item.item_seq) == (True, None):
                    why = "허가 문서 없음 (파일 missing)"
                elif not u.lookup_enabled():
                    why = "파일에 없음 + 키 없음"
                else:
                    why = "파일에 없음 + API 예산 초과·실패"
            per_med.append(
                {"doc": name, "name": m.get("name"), "item": item.item_name if item else None, "kind": kind, "why": why}
            )
    kinds = Counter(r["kind"] for r in per_med)
    whys = Counter(r["why"] for r in per_med if r["why"])
    return {
        "docs": len(docs),
        "meds": len(per_med),
        "kinds": dict(kinds),
        "no_reference_reasons": dict(whys),
        "sec_median": round(statistics.median(times), 2) if times else None,
        "sec_max": round(max(times), 2) if times else None,
        "docs_without_any_unreviewed_needed": sum(1 for t in times if t < 0.05),
        "per_med": per_med,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--prefetched", type=Path, default=u.PREFETCHED_PATH)
    ap.add_argument("--sets", default="3차,기존30,가상")
    ap.add_argument("--skip-without", action="store_true", help="'파일 없이'(실제 API)를 건너뛴다")
    a = ap.parse_args()
    sets = {
        "3차": lambda: saved_docs("clova_responses_pediatric_3rd"),
        "기존30": lambda: saved_docs("clova_responses"),
        "가상": virtual_docs,
    }
    file_sources = u.load_prefetched(a.prefetched)
    print(
        f"key set: {u.lookup_enabled()}, 미리 받은 파일 {len(file_sources.items)}품목 (missing {len(file_sources.missing)})"
    )
    out: dict[str, Any] = {}
    for name in a.sets.split(","):
        docs = sets[name]()
        out[name] = {}
        variants = (
            [("있게", file_sources)] if a.skip_without else [("없이", u.PrefetchedSources()), ("있게", file_sources)]
        )
        for label, pre in variants:
            r = measure(docs, pre)
            out[name][label] = r
            print(
                f"{name} {label}: 처방 {r['docs']} 약 {r['meds']} {r['kinds']} 시간 중앙값 {r['sec_median']}초 최대 {r['sec_max']}초"
            )
            print(f"    참조 없음 이유: {r['no_reference_reasons']}")
    a.json.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
