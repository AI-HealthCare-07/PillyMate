"""소아 6차 세트 → 가이드 평가 사례 (정답 처방전 값으로, OCR 오류는 빼고 가이드만 잰다).

실행 (저장소 루트에서, 세트 폴더는 저장소 밖에 있다):
    uv run --group app python -m evals.guide.build_cases_6th <세트 폴더> --split train
    → evals/guide/cases_6th_train.json

- 처방전 정답 파일(labels/rx6_NN_*.json, API 명세 형식)을 BE와 같은 길로 가이드 입력으로 바꾼다:
  measure_rx_bag_guide_gap.fake_rows(가짜 DB 행) → prescriptions.guide_inputs. 아이 나이·병명은 세트의 split cases.json.
  몸무게·알레르기·증상 메모는 세트에 없어서 비운다 (S4·X1 알레르기 검사는 해당 없음).
- 채점 정답은 서비스 검수 문서(drug_refs.json)가 아니라 채점용 정답표(answer_refs_6th/answers.json, 식약처 원문)다.
  약마다 grading_refs에 넣는다. 정답표에 없거나 확인 안 된 약이 있으면 멈춘다.
- test는 마지막에 한 번만 잰다. 고치는 동안에는 --split test로 만들지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from app.services import prescriptions as be
from app.services.guide.generator import age_band
from evals.guide.answer_refs import grading_text
from ocr.tools.measure_rx_bag_guide_gap import CaseInput, fake_rows

HERE = Path(__file__).parent
ANSWERS = HERE / "answer_refs_6th" / "answers.json"


def _tags(age_m: int, meds: list[dict[str, Any]]) -> list[str]:
    """build_cases_full과 같은 꼴: [질환군 자리, 나이대, 표시…]. 6차는 질환군을 나누지 않아 'pediatric6'."""
    flags = [
        ("외용약", any(m["route"] == "EXTERNAL" for m in meds)),
        ("필요시약", any(m["as_needed"] for m in meds)),
        ("냉장", any("냉장" in (m.get("usage") or "") for m in meds)),
        ("취침전", any(w in (m.get("usage") or "") for w in ("자기 전", "취침") for m in meds)),
        ("증상메모없음", True),
    ]
    return ["pediatric6", age_band(age_m)] + [name for name, on in flags if on]


def build(folder: Path, split: str) -> list[dict[str, Any]]:
    info = json.loads((folder / split / "cases.json").read_text(encoding="utf-8"))
    answers = json.loads(ANSWERS.read_text(encoding="utf-8"))["drugs"]
    out = []
    for no in sorted(info):
        rx = [k for k in info[no]["images"] if k.startswith("rx")]
        if len(rx) != 1:
            raise ValueError(f"{no}번 건 처방전 그림이 {len(rx)}장")
        label = json.loads((folder / split / "labels" / rx[0].replace(".jpg", ".json")).read_text(encoding="utf-8"))
        date = dt.date.fromisoformat(label["prescription_date"])
        case_in: CaseInput = {"age_months": info[no]["age_months"], "diagnosis": info[no]["diagnosis"]}
        child, p, rows = fake_rows(label, "PRESCRIPTION", date, case_in)
        p.id = int(no)
        child_d, prescription_d, meds_d = be.guide_inputs(child, p, rows)
        grading = {}
        for m in meds_d:
            entry = answers.get(m["insurance_code"] or "")
            if not entry:
                raise ValueError(f"{no}번 건 {m['name']}({m['insurance_code']}): 채점용 정답표에 없음")
            grading[str(m["medication_id"])] = grading_text(entry)  # 확인 안 된 항목이면 여기서 멈춘다
        out.append(
            {
                "id": f"p6_{no}",
                "tags": _tags(info[no]["age_months"], meds_d),
                "child": child_d,
                "prescription": prescription_d,
                "medications": meds_d,
                "grading_refs": grading,
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--split", choices=["train", "test"], required=True)
    args = ap.parse_args()
    cases = build(args.folder.expanduser(), args.split)
    path = HERE / f"cases_6th_{args.split}.json"
    text = json.dumps(cases, ensure_ascii=False, indent=1)
    if re.search(r"\d{6}-\d{7}|010-\d{4}", text):
        raise SystemExit("주민번호·전화번호 모양이 들어 있어요")
    path.write_text(text + "\n", encoding="utf-8")
    print(f"{len(cases)}건 → {path}")


if __name__ == "__main__":
    main()
