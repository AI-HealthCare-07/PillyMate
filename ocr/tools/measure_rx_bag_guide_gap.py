"""같은 처방의 처방전·약봉투 사진으로 만든 가이드를 약 단위로 짝지어, LLM 없이 코드가 만드는 칸을 비교한다.

    # 지금 코드 (고친 뒤)
    uv run python -m ocr.tools.measure_rx_bag_guide_gap --json 결과.json [--markdown 표.md]

    # 건별 나이·병명을 넣어서 (세트가 확인하라고 넣은 나이 금기·병명 안내를 보려면). 몸무게는 넣지 않는다
    uv run python -m ocr.tools.measure_rx_bag_guide_gap --responses-dir ocr/tests/clova_responses_pediatric_5th \
        --cases ocr/tests/cases_pediatric_5th.json --json 결과.json

    # 다른 커밋의 코드 (고치기 전): 그 커밋을 git worktree로 꺼낸 폴더를 PYTHONPATH 맨 앞에 두고 이 파일 경로로 실행한다.
    # 저장된 CLOVA 응답은 --responses-dir로 지금 폴더의 것을 넣는다 (3차 세트는 고치기 전 커밋에 없다).
    cd <worktree> && PYTHONPATH=<worktree> <repo>/.venv/bin/python <repo>/ocr/tools/measure_rx_bag_guide_gap.py \
        --responses-dir <repo>/ocr/tests/clova_responses_pediatric_3rd --json 전.json

흐름 (DB 없이 가짜 행으로 BE와 같은 길을 지난다)
  저장된 CLOVA 응답 → ocr_pipeline.build_result_from_fields (run_ocr 결과 형식, CLOVA는 부르지 않음)
  → prescription_registration.medication_fields_from_ocr (DB 칸으로 자르고 ocr_value_snapshot에 OCR 약 dict)
  → prescriptions.guide_inputs·efficacy_of (BE가 가이드 입력·약효 분류를 만드는 함수)
  → guide.service.generate_guide (call_llm 자리에 고정 답: LLM이 쓰는 칸은 양쪽이 똑같다)

같은 번호의 rx3_NN·bag3_NN에는 같은 가짜 아이·처방일·병명 입력을 넣어, 처방전·약봉투 차이만 남게 한다.
--cases가 없으면 모든 건에 같은 가짜 아이(CHILD)·병명(DIAGNOSIS_INPUT)을, 있으면 건 번호(NN)마다 그 나이·병명을 넣는다.
--cases에서는 몸무게를 비운다(세트에 몸무게가 없다). 그래서 몸무게 기반 안내(해열제 mg/kg 문장 등)는 이 측정 범위 밖이다.
약 짝짓기는 이름(merge._norm_name) 유사도로 하고, 0.6 미만이거나 1등·2등 차이가 0.05 미만이면 '판단 보류'로 둔다.

개발용 측정 도구다. app/ 코드는 읽기만 한다. ocr 패키지(run_ocr)는 이 파일을 import하지 않는다.
테스트(ocr/tests/test_measure_rx_bag_guide_gap.py)는 이 파일을 import하므로 app 그룹이 필요하다 (--group app).
고치기 전 커밋에는 없는 함수가 있어 getattr로 찾고, 없으면 그 칸을 None으로 둔다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import json
import logging
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, TypedDict

from app.services import prescriptions as be
from app.services.guide import drug_reference, generator, merge, service, view
from app.services.prescription_registration import medication_fields_from_ocr
from ocr.ocr_pipeline import build_result_from_fields

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESPONSES_DIR = ROOT / "ocr/tests/clova_responses_pediatric_3rd"

# 쌍의 두 문서에 똑같이 넣는 가상 입력. 병명은 질환군 템플릿에 걸리지 않는 말이라 생활 안내는 공통만 나온다(카드에는 영향 없음).
CHILD = {"birth_date": dt.date(2023, 6, 1), "weight_kg": 15.0, "allergies": None}
DIAGNOSIS_INPUT = "소아과 진료"
# --cases: 처방일을 읽지 못한 문서는 이 날짜(5차 세트 교부일)를 처방일로 넣고, 여기서 나이를 빼 생일을 정한다
CASE_DATE_FALLBACK = dt.date(2026, 12, 6)
PAIR_MIN_SCORE = 0.6
PAIR_TIE_MARGIN = 0.05

# 비교하는 코드 칸 (이름, 설명)
FIELDS = [
    ("efficacy", "약효 분류 (확정 응답 efficacy_of: 낱말/출처)"),
    ("efficacy_query", "약효 분류 (조회 응답: 약봉투 인쇄 분류, 처방전 약은 허가 API라 이 도구에서는 비움)"),
    ("dose_text", "1회량 표시 (dose_text)"),
    ("schedule", "복용 시간·횟수·일수 (schedule)"),
    ("as_needed", "필요시 안내 문장 (view.build_as_needed)"),
    ("min_interval_hours", "필요시 최소 간격 숫자"),
    ("checklist", "오늘 체크리스트 줄"),
    ("storage", "보관 카드"),
    ("ref_method", "참고자료 연결 방법"),
    ("ref_doc", "연결 문서"),
    ("other_product", "'다른 제품' 문서 여부"),
    ("pharmacist_check", "약사 확인 (코드 규칙)"),
]


def fake_llm_for(medication_ids: list[int]):
    """LLM 자리에 넣는 고정 답. 보관은 비우고 약사 확인은 끈다 → 카드의 보관·약사 확인은 코드 규칙만 보인다."""

    def call(_system: str, _user: str) -> dict[str, Any]:
        return {
            "summary": "측정용 고정 답",
            "medications": [
                {
                    "medication_id": mid,
                    "purpose": "측정용",
                    "how_to_give": ["측정용"],
                    "cautions": [],
                    "common_side_effects": [],
                    "storage": None,
                    "pharmacist_check_needed": False,
                    "pharmacist_check_reason": None,
                }
                for mid in medication_ids
            ],
            "home_care_picks": [],
        }

    return call


class CaseInput(TypedDict):
    """세트 README의 건 하나: 개월 나이와 한글 병명 (가상 문서라 실제 환자 정보가 아니다)."""

    age_months: int
    diagnosis: str


def load_cases(path: Path | None) -> dict[str, CaseInput]:
    """건 번호("01"~) → 나이·병명. 파일이 없으면 빈 dict (모든 건에 기본 가짜 아이).

    건마다 age_months는 정수, diagnosis는 빈 글자가 아니어야 한다. 세트의 samples.json은 만 1세 이상이면
    age_months가 null이라 그대로 옮기면 틀린다. 틀리면 건 번호를 넣은 ValueError.
    건 번호는 사진 파일 이름(rx5_01_…)과 같은 두 자리 숫자여야 한다. '1'로 적으면 '01번 건이 없음'으로 멈춰
    원인을 찾기 어렵다 (#128 리뷰). 세트에 없는 번호는 다 돈 뒤 check_cases_used가 잡는다.
    """
    if not path:
        return {}
    cases = json.loads(path.read_text(encoding="utf-8"))
    for num, case in cases.items():
        if not re.fullmatch(r"\d{2}", num):
            raise ValueError(f"{path.name}: 건 번호 {num!r}는 두 자리 숫자여야 함 (예: '01')")
        age, diagnosis = case.get("age_months"), case.get("diagnosis")
        if not isinstance(age, int) or isinstance(age, bool) or age < 0:
            raise ValueError(f"{path.name} {num}번 건: age_months는 0 이상의 정수여야 함 (지금 {age!r})")
        if not isinstance(diagnosis, str) or not diagnosis.strip():
            raise ValueError(f"{path.name} {num}번 건: diagnosis가 비어 있음 (지금 {diagnosis!r})")
    return cases


def _months_before(day: dt.date, months: int) -> dt.date:
    """day에서 months개월 전. 그 달에 없는 날(2월 30일 등)은 그 달 말일로."""
    total = day.year * 12 + day.month - 1 - months
    year, month = divmod(total, 12)
    month += 1
    next_month = dt.date(year + (month == 12), month % 12 + 1, 1)
    return dt.date(year, month, min(day.day, (next_month - dt.timedelta(days=1)).day))


def fake_rows(
    result: dict[str, Any], source_type: str, prescription_date: dt.date | None, case: CaseInput | None = None
):
    """run_ocr 결과 → BE가 DB에서 읽는 것과 같은 모양의 가짜 행 (Child, Prescription, Medication 목록).

    case가 있으면 생일은 처방일에서 그 개월 수를 뺀 날, 몸무게는 모름(None), 병명은 그 병명.
    처방일을 읽지 못했으면 처방일도 CASE_DATE_FALLBACK으로 넣는다. 비워 두면 가이드가 오늘 날짜로 나이를 다시 재서
    돌리는 날마다 나이가 바뀐다 (5차 rx5_07). case가 없으면 처방일은 읽은 그대로다.
    """
    if case:
        prescription_date = prescription_date or CASE_DATE_FALLBACK
        birth = _months_before(prescription_date, case["age_months"])
        child = SimpleNamespace(birth_date=birth, weight_kg=None, allergies=None)
        diagnosis = case["diagnosis"]
    else:
        child = SimpleNamespace(**CHILD)
        diagnosis = DIAGNOSIS_INPUT
    p = SimpleNamespace(
        id=1,
        prescription_date=prescription_date,
        hospital_name=result.get("hospital_name"),
        diagnosis_user_input=diagnosis,
        symptom_notes=None,
        source_type=SimpleNamespace(value=source_type),
        diagnosis_extracted=result.get("diagnosis_extracted"),
    )
    meds = []
    for i, m in enumerate(result["medications"], start=1):
        f = medication_fields_from_ocr(m)
        meds.append(SimpleNamespace(id=i, item_seq=None, ingredient=None, is_user_edited=False, **f))
    return child, p, meds


def _efficacy_dict(e: Any) -> dict[str, Any] | None:
    if e is None:
        return None
    d = e.model_dump() if hasattr(e, "model_dump") else dict(vars(e))
    return {k: d.get(k) for k in ("label", "atc_code", "source", "match") if k in d}


def measure_document(
    path: Path, prescription_date: dt.date | None, references_out: dict | None = None, case: CaseInput | None = None
) -> dict:
    """사진 1장 → 약마다 코드가 만드는 칸. prescription_date는 쌍에서 처방전 날짜로 맞춘다."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    source = saved["source_type"]
    result = build_result_from_fields(saved["fields"], source)
    child, p, rows = fake_rows(result, source, prescription_date, case)
    child_d, prescription_d, meds_d = be.guide_inputs(child, p, rows)

    normalized = [service.normalize_medication(m) for m in meds_d]
    _, report = drug_reference.build_references_with_report(normalized)
    references = service.references_for(normalized)
    if references_out is not None:
        references_out[path.stem] = {"child": child_d, "prescription": prescription_d, "medications": meds_d}

    guide = service.generate_guide(
        child_d, prescription_d, meds_d, call_llm=fake_llm_for([m["medication_id"] for m in meds_d])
    )
    printed = getattr(_import_query(), "printed_bag_efficacy", None)  # 고치기 전 커밋에는 없다
    cards = {c["medication_id"]: c for c in guide["medications"]}
    out = []
    for row, med, match in zip(rows, meds_d, report, strict=True):
        card = cards[row.id]
        checklist = [i["text"] for i in generator.build_checklist([card], []) if i.get("category") == "복약"]
        ref = references.get(row.id, "")
        same_product = getattr(match, "same_product", None)
        maybe_other = getattr(
            drug_reference, "MAYBE_OTHER_PRODUCT_METHODS", ("fuzzy", "permit_ingredient", "ingredient")
        )
        s = card["schedule"]
        out.append(
            {
                "photo": path.stem,
                "source": source,
                "medication_id": row.id,
                "name": row.name,
                "name_before_correction": (row.ocr_value_snapshot or {}).get("name_before_correction"),
                "insurance_code": row.insurance_code,
                "route": med.get("route"),
                "dosage_form": card.get("dosage_form"),
                "efficacy": _efficacy_dict(be.efficacy_of(row)),
                "efficacy_query": _efficacy_dict(printed(row)) if printed else None,
                "dose_text": card["dose_text"],
                "schedule": {k: s.get(k) for k in ("type", "daily_count", "slots", "timing", "total_days")},
                "as_needed": view.build_as_needed([card]) or None,
                "min_interval_hours": s.get("min_interval_hours"),
                "checklist": checklist[0] if checklist else None,
                "storage": card.get("storage"),
                "ref_method": match.method,
                "ref_doc": match.key,
                "same_product": same_product,
                "other_product": match.method in maybe_other and not same_product,
                "pharmacist_check": {
                    "needed": card["pharmacist_check"]["needed"],
                    "reason": card["pharmacist_check"].get("reason"),
                },
                "has_pharmacy_info": bool(med.get("has_pharmacy_info")),
                "bag_storage": med.get("storage"),
                "reference_has_storage": "보관:" in ref,
                "reference_unreviewed": "검수 전" in ref,
                "reference_sha1": hashlib.sha1(ref.encode()).hexdigest()[:10] if ref else None,
                "reference": ref or None,
            }
        )
    return {"photo": path.stem, "source": source, "prescription_date": prescription_d["prescription_date"], "meds": out}


def _import_query():
    try:
        import app.services.prescription_query as q

        return q
    except ImportError:
        return None


def pair_meds(rx: list[dict], bag: list[dict]) -> tuple[list[tuple[dict, dict, float]], list[dict]]:
    """처방전 약 ↔ 약봉투 약. 확실한 쌍과 판단 보류(짝 없음·애매함) 목록."""
    scores = {
        (i, j): difflib.SequenceMatcher(None, merge._norm_name(r["name"]), merge._norm_name(b["name"])).ratio()
        for i, r in enumerate(rx)
        for j, b in enumerate(bag)
    }
    pairs, used_i, used_j, held = [], set(), set(), []
    for (i, j), s in sorted(scores.items(), key=lambda kv: -kv[1]):
        if i in used_i or j in used_j or s < PAIR_MIN_SCORE:
            continue
        rivals = [v for (a, b), v in scores.items() if (a == i) != (b == j) and a not in used_i and b not in used_j]
        if rivals and max(rivals) > s - PAIR_TIE_MARGIN:
            continue  # 다른 약과도 거의 같은 점수 → 아래에서 판단 보류
        pairs.append((rx[i], bag[j], round(s, 3)))
        used_i.add(i)
        used_j.add(j)
    held += [{"side": "처방전", **rx[i]} for i in range(len(rx)) if i not in used_i]
    held += [{"side": "약봉투", **bag[j]} for j in range(len(bag)) if j not in used_j]
    return pairs, held


def _same(a: Any, b: Any) -> bool:
    return json.dumps(a, ensure_ascii=False, sort_keys=True) == json.dumps(b, ensure_ascii=False, sort_keys=True)


SAME, BOTH_EMPTY, DIFF = "same", "both_empty", "diff"


def field_values(rx: dict, bag: dict, key: str) -> tuple[Any, Any]:
    """비교할 값 한 쌍. 낱말 비교에 약 이름이 끼면 이름 차이만으로 다르게 나오므로 이름 부분은 뺀다."""
    a, b = rx.get(key), bag.get(key)
    if key in ("as_needed", "checklist"):
        a, b = (_drop_name(a) if a else a), (_drop_name(b) if b else b)
    if key in ("efficacy", "efficacy_query"):
        a, b = (a or {}).get("label"), (b or {}).get("label")
    if key == "pharmacist_check":
        a, b = (a or {}).get("needed"), (b or {}).get("needed")
    return a, b


def compare_pair(rx: dict, bag: dict) -> dict[str, str]:
    """약 1쌍의 칸별 상태: same(같고 값 있음) / both_empty(둘 다 비어 같음) / diff(다름).

    '같음'만 세면 고치기 전처럼 양쪽 다 비어 있는 것(약효 '확인 중' 등)이 좋은 결과로 보여서 나눈다.
    False(약사 확인 꺼짐·다른 제품 아님)는 값이 있는 것으로 본다.
    """
    states = {}
    for key, _ in FIELDS:
        a, b = field_values(rx, bag, key)
        if not _same(a, b):
            states[key] = DIFF
        else:
            states[key] = BOTH_EMPTY if a in (None, "", []) else SAME
    return states


def _drop_name(text: str) -> str:
    return re.sub(r"^[^:\n]*:", ":", text, flags=re.M)


def case_for(cases: dict[str, CaseInput], num: str) -> CaseInput | None:
    """건 번호의 나이·병명. --cases를 줬는데 그 건이 없으면 기본 아이로 몰래 돌지 않게 멈춘다."""
    if not cases:
        return None
    if num not in cases:
        raise KeyError(f"--cases 파일에 {num}번 건이 없음")
    return cases[num]


def check_cases_used(cases: dict[str, CaseInput], used: set[str]) -> None:
    """--cases 파일에만 있는 건 번호(오타 '26' 등)가 있으면 멈춘다. 조용히 무시하면 그 건을 쟀다고 잘못 읽는다 (#128 리뷰)."""
    unused = sorted(set(cases) - used)
    if unused:
        raise ValueError(f"--cases 파일에 세트에 없는 건 번호: {', '.join(unused)}")


def collect(
    responses_dir: Path, references_out: dict | None = None, cases: dict[str, CaseInput] | None = None
) -> dict[str, Any]:
    rx_paths = sorted(responses_dir.glob("rx*_*.json"))
    pairs_out = []
    for rx_path in rx_paths:
        num = re.search(r"_(\d+)_", rx_path.name).group(1)  # type: ignore[union-attr]
        case = case_for(cases or {}, num)
        prefix = rx_path.name.split("_")[0].replace("rx", "bag")
        bag_paths = list(responses_dir.glob(f"{prefix}_{num}_*.json"))
        if len(bag_paths) != 1:
            pairs_out.append({"pair": num, "error": f"약봉투 파일 {len(bag_paths)}개"})
            continue
        rx_saved = json.loads(rx_path.read_text(encoding="utf-8"))
        rx_date = build_result_from_fields(rx_saved["fields"], rx_saved["source_type"]).get("prescription_date")
        date = dt.date.fromisoformat(rx_date) if rx_date else None
        rx_doc = measure_document(rx_path, date, references_out, case)
        bag_doc = measure_document(bag_paths[0], date, references_out, case)
        matched, held = pair_meds(rx_doc["meds"], bag_doc["meds"])
        pairs_out.append(
            {
                "pair": num,
                "rx_photo": rx_doc["photo"],
                "bag_photo": bag_doc["photo"],
                "prescription_date": rx_doc["prescription_date"],
                "med_pairs": [{"name_score": s, "rx": r, "bag": b, "diff": compare_pair(r, b)} for r, b, s in matched],
                "held": held,
            }
        )
    check_cases_used(cases or {}, {p["pair"] for p in pairs_out})
    return {"responses_dir": str(responses_dir), "fields": FIELDS, "pairs": pairs_out}


def summarize(data: dict[str, Any]) -> dict[str, Any]:
    med_pairs = [mp for p in data["pairs"] for mp in p.get("med_pairs", [])]
    return {
        "doc_pairs": len(data["pairs"]),
        "med_pairs": len(med_pairs),
        "held": sum(len(p.get("held", [])) for p in data["pairs"]),
        "states": {
            k: {st: sum(mp["diff"][k] == st for mp in med_pairs) for st in (SAME, BOTH_EMPTY, DIFF)} for k, _ in FIELDS
        },
        "any_diff": sum(DIFF in mp["diff"].values() for mp in med_pairs),
    }


def to_markdown(data: dict[str, Any]) -> str:
    s = summarize(data)
    lines = [
        f"문서 쌍 {s['doc_pairs']} · 약 쌍 {s['med_pairs']} · 판단 보류(짝 없음·애매) {s['held']}",
        "",
        "| 칸 | 같음 (값 있음) | 둘 다 비어 있음 | 다름 |",
        "|---|---|---|---|",
    ]
    for k, desc in FIELDS:
        st = s["states"][k]
        lines.append(f"| {desc} | {st[SAME]} | {st[BOTH_EMPTY]} | {st[DIFF]} |")
    lines += ["", "| 쌍 | 처방전 약 | 약봉투 약 | 다른 칸 |", "|---|---|---|---|"]
    for p in data["pairs"]:
        for mp in p.get("med_pairs", []):
            changed = ", ".join(k for k, _ in FIELDS if mp["diff"][k] == DIFF) or "-"
            lines.append(f"| {p['pair']} | {mp['rx']['name']} | {mp['bag']['name']} | {changed} |")
        for h in p.get("held", []):
            lines.append(
                f"| {p['pair']} | {h['name'] if h['side'] == '처방전' else ''} | "
                f"{h['name'] if h['side'] == '약봉투' else ''} | 판단 보류 (짝 없음) |"
            )
    return "\n".join(lines)


def main() -> None:
    logging.disable(logging.WARNING)  # fallback·조회 실패 경고는 측정 결과에 담긴다
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses-dir", type=Path, default=DEFAULT_RESPONSES_DIR)
    ap.add_argument("--json", type=Path, help="쌍별 결과 전체 (참고자료 글자 포함)")
    ap.add_argument("--markdown", type=Path, help="요약 표")
    ap.add_argument("--inputs-json", type=Path, help="문서별 가이드 입력 (LLM 비교 도구가 같은 입력을 쓰는지 확인용)")
    ap.add_argument(
        "--cases",
        type=Path,
        help="건 번호별 나이·병명 JSON (예: ocr/tests/cases_pediatric_5th.json). 몸무게는 비워서 몸무게 기반 안내는 비교하지 않음",
    )
    args = ap.parse_args()
    inputs: dict[str, Any] = {}
    data = collect(args.responses_dir, inputs, load_cases(args.cases))
    data["summary"] = summarize(data)
    md = to_markdown(data)
    print(md)
    if args.json:
        args.json.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(md + "\n", encoding="utf-8")
    if args.inputs_json:
        args.inputs_json.write_text(json.dumps(inputs, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
