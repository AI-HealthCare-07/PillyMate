"""넓은 평가 사례(cases_full.json) 만들기: 가상 데이터 v1 처방 100건 전부 + 직접 만든 위험 사례 3건(edge)
+ 직접 만든 영아 사례 8건(cases_infant.json, 가상 데이터에 영아가 4건뿐이라 보탠 것).

실행 (저장소 루트에서, 가상 데이터 폴더는 저장소 밖에 있다):
    uv run python -m evals.guide.build_cases_full <가상데이터_v1 폴더>

- 가상 데이터 v1은 실제 환자 자료가 아니다 (공공 통계·식약처 자료 규칙으로 만든 값). 아이 이름·병원명은 넣지 않는다.
- 약 목록은 저장소의 data/sample/medication.csv, 아이·처방은 폴더의 child.csv·prescription.csv·provenance_child.csv를 읽는다.
- 영아 사례는 참고문서에 영아 나이 금기가 없는 검수 약만 쓰고, few-shot 예시 약은 쓰지 않는다.
- cases.json(27건)과 같은 규칙으로 만든다. 두 파일에 다 있는 24건이 글자까지 같지 않으면 멈춘다.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from app.services.guide.generator import age_band, age_months_on

HERE = Path(__file__).parent
MEDICATION_CSV = Path("data/sample/medication.csv")
GROUP = {
    "감기·기관지염": "cold_bronchitis",
    "결막염": "conjunctivitis",
    "장염": "enteritis",
    "아토피·피부염": "dermatitis",
    "중이염·부비동염": "otitis_sinusitis",
}


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _num(s: str) -> float | None:
    return float(s) if s else None


def _int(s: str) -> int | None:
    return int(float(s)) if s else None


def _medication(m: dict[str, str]) -> dict[str, Any]:
    return {
        "medication_id": int(m["medication_id"]),
        "name": m["name"],
        "dosage_form": m["dosage_form"],
        "route": m["route"],
        "dose_per_time": _num(m["dose_per_time"]),
        "unit": m["unit"] or None,
        "daily_count": _int(m["daily_count"]),
        "total_days": _int(m["total_days"]),
        "as_needed": m["as_needed"] == "True",
        "max_daily_count": _int(m["max_daily_count"]),
        "usage": m["usage"],
    }


def _tags(group: str, age_m: int, child: dict[str, str], p: dict[str, str], meds: list[dict[str, Any]]) -> list[str]:
    tags = [GROUP[group], age_band(age_m)]
    flags = [
        ("외용약", any(m["route"] == "외용" for m in meds)),
        ("필요시약", any(m["as_needed"] for m in meds)),
        ("알레르기", bool(child["allergies"])),
        ("냉장", any("냉장" in m["usage"] for m in meds)),
        ("취침전", any("자기 전" in m["usage"] or "취침" in m["usage"] for m in meds)),
        ("증상메모없음", not p["symptom_notes"]),
    ]
    return tags + [name for name, on in flags if on]


def build(folder: Path) -> list[dict[str, Any]]:
    children = {r["child_id"]: r for r in _read(folder / "child.csv")}
    groups = {r["child_id"]: r["disease_group"] for r in _read(folder / "provenance_child.csv")}
    meds_by: dict[str, list[dict[str, Any]]] = {}
    for m in _read(MEDICATION_CSV):
        meds_by.setdefault(m["prescription_id"], []).append(_medication(m))
    out = []
    for p in _read(folder / "prescription.csv"):
        child, meds = children[p["child_id"]], meds_by[p["prescription_id"]]
        age_m = age_months_on(dt.date.fromisoformat(child["birth_date"]), dt.date.fromisoformat(p["prescription_date"]))
        out.append({
            "id": f"rx{int(p['prescription_id']):03d}",
            "tags": _tags(groups[p["child_id"]], age_m, child, p, meds),
            "child": {"birth_date": child["birth_date"], "weight_kg": float(child["weight_kg"]),
                      "allergies": child["allergies"]},
            "prescription": {"prescription_id": int(p["prescription_id"]), "prescription_date": p["prescription_date"],
                             "diagnosis_user_input": p["diagnosis_user_input"],
                             "symptom_notes": p["symptom_notes"] or None},
            "medications": meds,
        })  # fmt: skip
    core = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in out}
    different = [c["id"] for c in core if c["id"] in by_id and by_id[c["id"]] != c]
    if different:
        sys.exit(f"cases.json과 다르게 만들어진 사례가 있어요: {different}")
    infant = json.loads((HERE / "cases_infant.json").read_text(encoding="utf-8"))
    return out + [c for c in core if c["id"].startswith("edge")] + infant


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("사용법: python -m evals.guide.build_cases_full <가상데이터_v1 폴더>")
    cases = build(Path(sys.argv[1]))
    path = HERE / "cases_full.json"
    path.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{path}: {len(cases)}건")


if __name__ == "__main__":
    main()
