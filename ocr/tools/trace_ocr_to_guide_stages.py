"""처방전·약봉투 사진 1장이 OCR부터 가이드 카드까지 지나는 단계마다, 받은 인자와 내놓은 출력물을 저장한다.

    # 처방전·약봉투 한 쌍 (LLM은 고정 답, 돈이 들지 않음)
    uv run --group app --group dev python -m ocr.tools.trace_ocr_to_guide_stages \
        --responses-dir ocr/tests/clova_responses_pediatric_5th --pair 02 \
        --cases ocr/tests/cases_pediatric_5th.json --json 단계별.json

    # 실제 Claude Haiku로 (키가 있는 env 파일 필요, 문서 2장 = 호출 2번)
    uv run --env-file envs/.local.env --group app --group dev python -m ocr.tools.trace_ocr_to_guide_stages ... --llm haiku

단계 (함수 → 출력물). 실서비스 흐름과 같은 함수를 같은 순서로 부른다. DB·S3·CLOVA는 부르지 않는다.
  1 CLOVA        저장된 CLOVA fields (run_ocr 안의 request_clova_ocr 결과)
  2 파서         ocr_pipeline.parse_document(fields, source_type)
  3 결과 정리    format_prescription_result / format_medicine_bag_result(parsed)  = run_ocr 반환값
  4 신뢰도 판정  ocr_confidence_policy.judge_ocr_confidence(result)
  5 DB 저장      prescription_registration.medication_fields_from_ocr(약)   (가짜 행)
  6 확인 화면    prescription_query.to_registered_medication(행)            (S-04 응답, 보호자는 고치지 않았다고 본다)
  7 가이드 입력  prescriptions.guide_inputs(child, prescription, 행)
  8 정규화·참고자료  service.normalize_medication, service.references_and_guessed_ids
  9 LLM 입력     call_llm(system, user)이 받은 user 메시지 (generator.build_context)
 10 LLM 출력     call_llm이 돌려준 dict
 11 가이드       service.generate_guide 결과의 약 카드 + 오늘 체크리스트

개인정보: 저장된 CLOVA 응답은 이미 가린 값이지만, 파서 출력의 환자·처방의료인·약사 칸은 여기서 한 번 더 '(가림)'으로 바꾼다.
개발용 측정 도구다. app/ 코드는 읽기만 한다. ocr 패키지(run_ocr)는 이 파일을 import하지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.services import prescriptions as be
from app.services.guide import generator, service
from app.services.prescription_query import to_registered_medication
from ocr.ocr_confidence_policy import judge_ocr_confidence
from ocr.ocr_pipeline import PRESCRIPTION, parse_document
from ocr.ocr_result_formatter import format_medicine_bag_result, format_prescription_result
from ocr.tools import measure_rx_bag_guide_gap as gap

# 파서 출력에서 가리는 칸 (사람을 가리키는 칸)
PERSON_KEYS = frozenset(
    {
        "환자",
        "환자성명",
        "처방의료인",
        "조제약사",
        "약사성명",
        "전화번호",
        "팩스번호",
        "이메일",
        "사업자등록번호",
        "사업장소재지",
    }
)
LOW_BOX = 0.8


def plain(value: Any) -> Any:
    """Decimal·Enum·date·pydantic·SimpleNamespace → JSON에 쓸 수 있는 값."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dt.date):
        return value.isoformat()
    if hasattr(value, "model_dump"):
        return plain(value.model_dump())
    if isinstance(value, SimpleNamespace):
        return plain(vars(value))
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    return value


def hide_people(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: "(가림)" if k in PERSON_KEYS else hide_people(v) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_people(v) for v in value]
    return value


def clova_summary(fields: list[dict]) -> dict[str, Any]:
    """CLOVA fields는 글자 상자 수백 개라 통계만 남긴다 (글자는 2단계 파서 출력의 '글자상자'에 약 칸만 있다)."""
    confidences = [f.get("inferConfidence") for f in fields if isinstance(f.get("inferConfidence"), int | float)]
    return {
        "box_count": len(fields),
        "box_keys": sorted(fields[0].keys()) if fields else [],
        "mean_confidence": round(sum(confidences) / len(confidences), 4) if confidences else None,
        f"boxes_below_{LOW_BOX}": sum(c < LOW_BOX for c in confidences),
    }


def capturing(call_llm):
    """call_llm을 감싸 받은 인자(user 메시지)와 돌려준 답을 남긴다. 재시도하면 마지막 호출이 남는다."""
    seen: dict[str, Any] = {}

    def call(system: str, user: str) -> dict[str, Any]:
        seen["system_chars"] = len(system)
        seen["user"] = json.loads(user)
        seen["output"] = call_llm(system, user)
        return seen["output"]

    return call, seen


def trace_document(path: Path, prescription_date: dt.date | None, case: gap.CaseInput | None, llm: str) -> dict:
    saved = json.loads(path.read_text(encoding="utf-8"))
    source = saved["source_type"]
    fields = saved["fields"]
    stages: dict[str, Any] = {"1_clova_fields": clova_summary(fields)}

    parsed = parse_document(fields, source)
    stages["2_parser"] = hide_people(plain(parsed))

    result = (format_prescription_result if source == PRESCRIPTION else format_medicine_bag_result)(parsed)
    stages["3_run_ocr_result"] = plain(result)
    stages["4_confidence_judgement"] = judge_ocr_confidence(result)

    child, p, rows = gap.fake_rows(result, source, prescription_date, case)
    stages["5_db_rows"] = [
        {k: plain(v) for k, v in vars(r).items() if k != "ocr_value_snapshot"}
        | {"ocr_value_snapshot": "(3단계 약 dict 그대로)"}
        for r in rows
    ]
    stages["6_s04_response"] = [plain(to_registered_medication(r, None)) for r in rows]

    child_d, prescription_d, meds_d = be.guide_inputs(child, p, rows)
    stages["7_guide_inputs"] = {"child": child_d, "prescription": prescription_d, "medications": plain(meds_d)}
    stages["7_efficacy_confirm"] = [plain(be.efficacy_of(r)) for r in rows]

    normalized = [service.normalize_medication(m) for m in meds_d]
    references, guessed = service.references_and_guessed_ids(normalized)
    stages["8_normalized"] = plain(normalized)
    stages["8_references"] = {"by_medication_id": references, "guessed_ids": sorted(guessed)}

    if llm == "haiku":
        from app.services.guide.llm_client import call_haiku

        base = call_haiku
    else:
        base = gap.fake_llm_for([m["medication_id"] for m in meds_d])
    call, seen = capturing(base)
    guide = service.generate_guide(child_d, prescription_d, meds_d, call_llm=call)
    stages["9_llm_input"] = {"system_prompt_chars": seen.get("system_chars"), "user": seen.get("user")}
    stages["10_llm_output"] = plain(seen.get("output"))
    cards = guide["medications"]
    stages["11_guide_cards"] = [
        {
            k: c.get(k)
            for k in (
                "medication_id",
                "name",
                "dosage_form",
                "dose_text",
                "schedule",
                "purpose",
                "how_to_give",
                "cautions",
                "storage",
                "pharmacist_check",
            )
        }
        | {"checklist": [i["text"] for i in generator.build_checklist([c], []) if i.get("category") == "복약"]}
        for c in cards
    ]
    stages["11_guide_status"] = {k: guide.get(k) for k in ("status", "fallback_reason") if k in guide}
    return {"photo": path.stem, "source_type": source, "llm": llm, "stages": stages}


def main() -> None:
    logging.disable(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses-dir", type=Path, default=gap.DEFAULT_RESPONSES_DIR)
    ap.add_argument("--pair", required=True, help="건 번호 두 자리 (예: 02)")
    ap.add_argument("--cases", type=Path, help="measure_rx_bag_guide_gap --cases와 같은 건별 나이·병명")
    ap.add_argument("--llm", choices=("fixed", "haiku"), default="fixed")
    ap.add_argument("--json", type=Path, required=True)
    args = ap.parse_args()

    case = gap.case_for(gap.load_cases(args.cases), args.pair)
    docs = {}
    for kind in ("rx", "bag"):
        found = sorted(args.responses_dir.glob(f"{kind}*_{args.pair}_*.json"))
        if len(found) != 1:
            raise SystemExit(f"{kind} {args.pair}번 파일이 {len(found)}개")
        docs[kind] = found[0]
    # 쌍의 두 문서에 처방전 처방일을 똑같이 넣는다 (measure_rx_bag_guide_gap.collect와 같음)
    rx_saved = json.loads(docs["rx"].read_text(encoding="utf-8"))
    rx_parsed = format_prescription_result(parse_document(rx_saved["fields"], rx_saved["source_type"]))
    date = dt.date.fromisoformat(rx_parsed["prescription_date"]) if rx_parsed.get("prescription_date") else None
    out = {
        "pair": args.pair,
        "case": case,
        "documents": {kind: trace_document(path, date, case, args.llm) for kind, path in docs.items()},
    }
    args.json.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"저장: {args.json}")


if __name__ == "__main__":
    main()
