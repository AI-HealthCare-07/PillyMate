"""M1/M2: 저장된 CLOVA 응답 → run_ocr 결과 → 가이드 참고자료 매칭 방법을 문서 종류별로 센다.

    uv run python -m ocr.tools.measure_guide_reference_match_by_source [--json 결과.json] [--responses-dir 응답폴더]

app/ 코드는 읽기만 한다 (references_for의 1단계인 build_references_with_report만 부른다. 식약처 API는 부르지 않음).

개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 `uv run python -m ocr.tools.<이름>`으로 실행한다.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.services.guide.drug_reference import build_references_with_report
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]

DEFAULT_RESPONSES_DIR = ROOT / "ocr/tests/clova_responses"
METHODS = ("insurance", "exact", "permit_item", "fuzzy", "permit_ingredient", "ingredient", "none")


def collect(responses_dir=DEFAULT_RESPONSES_DIR):
    permit = default_permit_index()
    rows = []
    mid = 0
    for path in sorted(responses_dir.glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        result = build_result_from_fields(saved["fields"], saved["source_type"])
        meds = []
        for m in result["medications"]:
            mid += 1
            meds.append(normalize_medication({**m, "medication_id": mid}))
        _, report = build_references_with_report(meds)
        for med, match in zip(meds, report, strict=True):
            row = {
                "photo": path.stem,
                "source": saved["source_type"],
                "name": med.get("name"),
                "ocr_original_name": med.get("name_before_correction"),
                "insurance_code": med.get("insurance_code"),
                "method": match.method,
                "doc_key": match.key,
            }
            if match.method == "none":
                ingredients, items, how = permit.lookup(med)
                if ingredients:
                    row["none_reason"] = "성분 문서 없음"
                    row["ingredients"] = sorted(ingredients)
                elif items:
                    row["none_reason"] = "허가 후보 성분 불일치"
                else:
                    row["none_reason"] = "이름 인식 실패"
                row["permit_how"] = how
            rows.append(row)
    return rows


def print_tables(rows):  # noqa: C901 — 표 여러 개를 차례로 찍는 개발용 출력
    print("## 문서 종류별 method 분포\n")
    print("| method | 처방전 | 약봉투 |")
    print("|---|---|---|")
    by = {s: Counter(r["method"] for r in rows if r["source"] == s) for s in ("PRESCRIPTION", "PILL_BAG")}
    for m in METHODS:
        print(f"| {m} | {by['PRESCRIPTION'][m]} | {by['PILL_BAG'][m]} |")
    totals = {s: sum(c.values()) for s, c in by.items()}
    print(f"| 합계 | {totals['PRESCRIPTION']} | {totals['PILL_BAG']} |")
    for s in ("PRESCRIPTION", "PILL_BAG"):
        found = totals[s] - by[s]["none"]
        print(f"- {s}: 검수 문서 연결 {found}/{totals[s]} ({found / totals[s]:.1%})")

    print("\n## none 약 (실패 유형별)\n")
    print("| 사진 | 이름 | 보험코드 | 유형 | 허가 조회 | 성분 |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        if r["method"] == "none":
            print(
                f"| {r['photo']} | {r['name']} | {r['insurance_code'] or ''} | {r['none_reason']} | "
                f"{r['permit_how']} | {','.join(r.get('ingredients', []))} |"
            )

    print("\n## 같은 성분으로 연결된 약 (permit_ingredient / ingredient)\n")
    print("| 사진 | 이름 | method | 연결 문서 |")
    print("|---|---|---|---|")
    for r in rows:
        if r["method"] in ("permit_ingredient", "ingredient"):
            print(f"| {r['photo']} | {r['name']} | {r['method']} | {r['doc_key']} |")

    print("\n## 이름 교정된 약\n")
    for r in rows:
        if r.get("ocr_original_name"):
            print(f"- {r['photo']}: {r['ocr_original_name']} → {r['name']} ({r['method']})")

    # 같은 약 쌍: 상표(앞 4글자)가 같은 처방전 약과 약봉투 약
    print("\n## 처방전·약봉투 같은 약 쌍 (이름 앞 4글자 기준)\n")
    print("| 앞 4글자 | 처방전 (이름 → method/문서) | 약봉투 (이름 → method/문서) |")
    print("|---|---|---|")
    groups = defaultdict(lambda: {"PRESCRIPTION": [], "PILL_BAG": []})
    for r in rows:
        key = (r["ocr_original_name"] or r["name"] or "")[:4]
        groups[key][r["source"]].append(r)
    for key, g in sorted(groups.items()):
        if g["PRESCRIPTION"] and g["PILL_BAG"]:

            def fmt(rs):
                seen = dict.fromkeys(f"{r['name']} → {r['method']}/{r['doc_key'] or '-'}" for r in rs)
                return "<br>".join(seen)

            print(f"| {key} | {fmt(g['PRESCRIPTION'])} | {fmt(g['PILL_BAG'])} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--responses-dir", type=Path, default=DEFAULT_RESPONSES_DIR)
    args = ap.parse_args()
    rows = collect(args.responses_dir)
    print_tables(rows)
    if args.json:
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
