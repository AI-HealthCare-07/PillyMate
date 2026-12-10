"""A1: 약이 다른 제품 문서(fuzzy·같은 성분)로 연결될 때 참고자료의 보관·제품별 주의가 어떻게 되는지 본다.

    uv run python -m ocr.tools.reproduce_other_product_storage [--responses-dir 응답폴더]

- 약마다 연결 방법, 같은 제품인지, 참고자료에 '보관:'이 들어갔는지, 같은 약의 약봉투 보관(있으면)을 출력한다.
- 마지막에 '다른 제품이라 보관이 빠진 처방전 약' 목록과 개수를 낸다.

개발용 측정 도구다. app/ 코드를 읽기 전용으로 import한다. ocr 패키지(run_ocr)와 테스트는 이 파일을 import하지 않으므로
API 서버·ocr 모듈 의존 방향(ocr은 app을 모른다)은 그대로다. 프로젝트 루트에서 `uv run python -m ocr.tools.<이름>`으로 실행한다.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from app.services.guide.drug_reference import build_references_with_report
from app.services.guide.service import normalize_medication
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESPONSES_DIR = ROOT / "ocr/tests/clova_responses"


def collect(responses_dir):
    rows, mid = [], 0
    for path in sorted(responses_dir.glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        meds = []
        for m in build_result_from_fields(saved["fields"], saved["source_type"])["medications"]:
            mid += 1
            meds.append(normalize_medication({**m, "medication_id": mid}))
        refs, report = build_references_with_report(meds)
        for med, match in zip(meds, report, strict=True):
            ref = refs.get(med["medication_id"], "")
            rows.append(
                {
                    "photo": path.stem,
                    "source": saved["source_type"],
                    "name": med["name"],
                    "method": match.method,
                    "doc_key": match.key,
                    # 붙은 문서가 있고 그 문서를 같은 제품으로 쓰지 않을 때 (none은 문서가 없다)
                    "other_product": match.method != "none" and not match.used_as_same_product,
                    "storage_in_reference": ref.split("보관:")[1].strip() if "보관:" in ref else None,
                    "bag_storage": (med.get("pharmacy_info") or {}).get("storage"),
                }
            )
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--responses-dir", type=Path, default=DEFAULT_RESPONSES_DIR)
    args = parser.parse_args()
    rows = collect(args.responses_dir)

    counts = Counter((r["source"], r["method"], r["other_product"]) for r in rows if r["method"] != "none")
    print("| 문서 | method | 다른 제품 | 약 수 |\n|---|---|---|---|")
    for (source, method, other), n in sorted(counts.items()):
        print(f"| {source} | {method} | {'예 (보관 뺌)' if other else '아니오'} | {n} |")

    dropped = [r for r in rows if r["source"] == "PRESCRIPTION" and r["other_product"]]
    print(f"\n## 다른 제품이라 보관이 빠진 처방전 약 ({len(dropped)}개)\n")
    print("| 사진 | 약 | 연결 | 연결 문서 |\n|---|---|---|---|")
    for r in dropped:
        print(f"| {r['photo']} | {r['name']} | {r['method']} | {r['doc_key']} |")


if __name__ == "__main__":
    main()
