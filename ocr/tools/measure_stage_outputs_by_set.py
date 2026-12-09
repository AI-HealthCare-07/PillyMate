"""저장된 테스트 세트 전체를 OCR → 가이드 단계마다 세어, 단계별로 무엇이 생기고 어디서 틀리는지 표로 낸다.

    uv run --group app --group dev python -m ocr.tools.measure_stage_outputs_by_set --markdown 표.md [--json 결과.json]

한 쌍을 자세히 보려면 trace_ocr_to_guide_stages를 쓴다. 이 도구는 그 도구의 trace_document를 사진마다 불러 숫자만 모은다.
LLM 자리에는 고정 답을 넣는다(돈이 들지 않음). 그래서 10단계(LLM 출력)는 세지 않는다.

세는 것 (단계 번호는 trace_ocr_to_guide_stages와 같다)
  1 CLOVA        글자 상자 수, 신뢰도 0.8 미만 상자 비율
  2 파서         정리 성공, 읽은 약 줄 수가 정답 약 수와 같은 문서
  3 결과 정리    정답과 다른 칸 (check_parser_accuracy.classify_wrong: 빈칸 / 확인 표시 / 조용한 오류)
  4 신뢰도 판정  OK / REVIEW / RETAKE 문서 수
  5 DB 저장      3단계 값이 DB 칸으로 옮겨지며 바뀐 칸 수 (길이 자르기·허용 목록 밖·범위 밖)
  6 확인 화면    S-04가 묻는 칸 수와 그중 실제로 틀린 칸 수 (check_parser_accuracy.flagged_fields와 같은 규칙)
  9 LLM 입력     같은 번호 처방전·약봉투 쌍에서 LLM user 메시지의 약 칸이 다른 약 쌍 수 (3차·5차만)
 11 가이드       같은 쌍에서 코드가 만드는 카드 칸이 다른 약 쌍 수 (3차·5차만)

정답과 비교하는 칸은 check_parser_accuracy와 같다. 약봉투 usage는 정답이 null로 두는 칸이라 6단계 '실제로 틀림'에서 뺀다.
개발용 측정 도구다. app/ 코드는 읽기만 한다. ocr 패키지(run_ocr)는 이 파일을 import하지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ocr.ocr_pipeline import PRESCRIPTION, parse_document
from ocr.ocr_result_formatter import format_prescription_result
from ocr.tools import measure_rx_bag_guide_gap as gap
from ocr.tools.check_parser_accuracy import ALL_SETS, TESTS_DIR, classify_wrong, flagged_fields
from ocr.tools.trace_ocr_to_guide_stages import trace_document

# 세트 이름 → 건별 나이·병명 파일 (없으면 measure_rx_bag_guide_gap의 기본 가짜 아이)
CASES = {"소아 5차": TESTS_DIR / "cases_pediatric_5th.json"}
# 처방전·약봉투가 같은 번호로 짝인 세트 (기존 30장은 같은 번호여도 같은 처방이 아니다)
PAIRED_SETS = ("소아 3차", "소아 5차")
DB_FIELDS = (
    "name",
    "insurance_code",
    "dose_per_time",
    "unit",
    "daily_count",
    "total_days",
    "as_needed",
    "max_daily_count",
    "usage",
    "route",
    "dosage_form",
    "confidence",
)
LLM_INPUT_FIELDS = (
    "name",
    "dosage_form",
    "route",
    "dose",
    "daily_count",
    "as_needed",
    "max_daily_count",
    "min_interval_hours",
    "total_days",
    "usage",
    "reference",
)
CARD_FIELDS = ("dose_text", "schedule", "checklist", "storage", "pharmacist_check")


def parsed_rows(parsed: dict[str, Any], source: str) -> int:
    rows = parsed.get("처방의약품") if source == PRESCRIPTION else parsed.get("약품")
    return len(rows or [])


def _same(a: Any, b: Any) -> bool:
    return json.dumps(a, ensure_ascii=False, sort_keys=True) == json.dumps(b, ensure_ascii=False, sort_keys=True)


def _card_value(card: dict[str, Any], key: str) -> Any:
    """카드 칸 비교 값. 체크리스트는 약 이름 부분을 빼고(이름 차이만으로 다르게 나오지 않게), 약사 확인은 켜짐만 본다."""
    value = card.get(key)
    if key == "checklist":
        return [re.sub(r"^[^:]*:", ":", t) for t in value or []]
    if key == "pharmacist_check":
        return (value or {}).get("needed")
    if key == "schedule":  # measure_rx_bag_guide_gap과 같은 칸만 (usage_original은 용법 글자라 9단계 usage에서 센다)
        return {k: (value or {}).get(k) for k in ("type", "daily_count", "slots", "timing", "total_days")}
    return value


def measure_document(path: Path, expected_path: Path, date: dt.date | None, case, counts: dict) -> dict:
    """사진 1장. counts에 단계별 숫자를 더하고, 쌍 비교에 쓸 9·11단계 약 목록을 돌려준다."""
    traced = trace_document(path, date, case, "fixed")
    st, source = traced["stages"], traced["source_type"]
    c = counts[source]
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected_meds = expected.get("medications") or []

    c["docs"] += 1
    c["boxes"] += st["1_clova_fields"]["box_count"]
    c["low_boxes"] += st["1_clova_fields"][f"boxes_below_{0.8}"]

    saved = json.loads(path.read_text(encoding="utf-8"))
    parsed = parse_document(saved["fields"], source)
    c["parsed_ok"] += 1
    c["row_count_match"] += parsed_rows(parsed, source) == len(expected_meds)

    result = st["3_run_ocr_result"]
    c["meds"] += len(result["medications"])
    for item in classify_wrong(result, expected):
        c[f"wrong_{item.kind}"] += 1
        c.setdefault("wrong_list", []).append([path.stem, item.field, item.actual, item.expected, item.kind])

    c[f"level_{st['4_confidence_judgement']['level']}"] += 1

    for med, row in zip(result["medications"], st["5_db_rows"], strict=True):
        for key in DB_FIELDS:
            if not _same(med.get(key), row.get(key)):
                c["db_changed"] += 1
                c.setdefault("db_changed_list", []).append([path.stem, key, med.get(key), row.get(key)])

    for s04 in st["6_s04_response"]:
        c["s04_low_confidence_meds"] += bool(s04["low_confidence"])
        c["s04_unit_inferred"] += bool(s04["unit_inferred"])
        c["s04_name_review"] += s04["name_review"] != "none"
    for i, med in enumerate(result["medications"]):
        exp = expected_meds[i] if i < len(expected_meds) else {}
        for field in sorted(flagged_fields(med)):
            if field == "usage" and source != PRESCRIPTION:
                c["s04_flagged_bag_usage"] += 1
                continue
            c["s04_flagged"] += 1
            wrong = med.get(field) != exp.get(field)
            c["s04_flagged_wrong"] += wrong
            c.setdefault("s04_flagged_list", []).append([path.stem, field, med.get(field), exp.get(field), wrong])

    llm_meds = (st["9_llm_input"]["user"] or {}).get("medications") or []
    cards = {card["medication_id"]: card for card in st["11_guide_cards"]}
    return {
        "user": st["9_llm_input"]["user"],
        "meds": [
            {"name": m["name"], "llm": m, "card": {k: _card_value(cards[m["medication_id"]], k) for k in CARD_FIELDS}}
            for m in llm_meds
        ],
    }


def compare_pair(rx: dict, bag: dict, pc: dict) -> None:
    """같은 처방의 처방전·약봉투: LLM 입력 약 칸과 카드 칸이 다른 약 쌍 수."""
    pc["doc_pairs"] += 1
    for key in ("child", "diagnosis_label_from_guardian", "home_care_candidates"):
        pc[f"doc_diff_{key}"] += not _same(rx["user"].get(key), bag["user"].get(key))
    pairs, held = gap.pair_meds(rx["meds"], bag["meds"])
    pc["held"] += len(held)
    for r, b, _ in pairs:
        pc["med_pairs"] += 1
        llm_diff = [k for k in LLM_INPUT_FIELDS if not _same(r["llm"].get(k), b["llm"].get(k))]
        for k in llm_diff:
            pc[f"llm_{k}"] += 1
        pc["llm_any_except_reference"] += any(k != "reference" for k in llm_diff)
        for k in CARD_FIELDS:
            pc[f"card_{k}"] += not _same(r["card"][k], b["card"][k])


def measure_set(name: str, responses: str, expected: str) -> dict:
    resp_dir, exp_dir = TESTS_DIR / responses, TESTS_DIR / expected
    cases = gap.load_cases(CASES.get(name))
    counts: dict[str, Counter] = defaultdict(Counter)
    pair_counts: Counter = Counter()
    by_photo = {}
    for path in sorted(resp_dir.glob("*.json")):
        num = re.search(r"_(\d+)_", path.name).group(1)  # type: ignore[union-attr]
        case = gap.case_for(cases, num) if cases else None
        # 쌍 비교와 같게 약봉투에도 처방전 처방일을 넣는다 (measure_rx_bag_guide_gap.collect)
        date = None
        if name in PAIRED_SETS:
            rx_path = next(resp_dir.glob(f"rx*_{num}_*.json"))
            rx_saved = json.loads(rx_path.read_text(encoding="utf-8"))
            rx_date = format_prescription_result(parse_document(rx_saved["fields"], PRESCRIPTION)).get(
                "prescription_date"
            )
            date = dt.date.fromisoformat(rx_date) if rx_date else None
        by_photo[path.stem] = (num, measure_document(path, exp_dir / path.name, date, case, counts))
    if name in PAIRED_SETS:
        for stem, (num, rx) in by_photo.items():
            if stem.startswith("rx"):
                bag = next(v for s, (n, v) in by_photo.items() if s.startswith("bag") and n == num)
                compare_pair(rx, bag, pair_counts)
    return {"set": name, "by_source": {k: dict(v) for k, v in counts.items()}, "pairs": dict(pair_counts)}


def to_markdown(results: list[dict]) -> str:
    lines = []
    for src in (PRESCRIPTION, "PILL_BAG"):
        lines += [
            f"## {src}",
            "",
            "| 단계 | 숫자 | " + " | ".join(r["set"] for r in results) + " |",
            "|---|---|" + "---|" * len(results),
        ]
        rows = [
            ("1", "문서 · 평균 글자 상자", lambda c: f"{c['docs']} · {c['boxes'] / c['docs']:.0f}"),
            ("1", "0.8 미만 상자 비율", lambda c: f"{c['low_boxes'] / c['boxes']:.1%}"),
            ("2", "약 줄 수가 정답과 같은 문서", lambda c: f"{c['row_count_match']}/{c['docs']}"),
            (
                "3",
                "약 · 틀린 칸 (빈칸/확인 표시/조용한 오류)",
                lambda c: f"{c['meds']} · {c['wrong_empty']}/{c['wrong_flagged']}/{c['wrong_silent']}",
            ),
            ("4", "OK / REVIEW / RETAKE", lambda c: f"{c['level_OK']} / {c['level_REVIEW']} / {c['level_RETAKE']}"),
            ("5", "DB로 옮기며 바뀐 칸", lambda c: str(c["db_changed"])),
            ("6", "묻는 칸 → 그중 실제로 틀림", lambda c: f"{c['s04_flagged']} → {c['s04_flagged_wrong']}"),
            (
                "6",
                "약 한 줄 경고 · 단위 짐작 · 이름 확인",
                lambda c: f"{c['s04_low_confidence_meds']} · {c['s04_unit_inferred']} · {c['s04_name_review']}",
            ),
        ]
        for stage, label, fmt in rows:
            cells = [fmt(Counter(r["by_source"].get(src, {}))) if r["by_source"].get(src) else "-" for r in results]
            lines.append(f"| {stage} | {label} | " + " | ".join(cells) + " |")
        lines.append("")
    paired = [r for r in results if r["pairs"]]
    lines += [
        "## 처방전 ↔ 약봉투 쌍",
        "",
        "| 단계 | 다른 약 쌍 | " + " | ".join(r["set"] for r in paired) + " |",
        "|---|---|" + "---|" * len(paired),
    ]
    lines.append(
        "| - | 문서 쌍 · 약 쌍 · 판단 보류 | "
        + " | ".join(
            f"{r['pairs']['doc_pairs']} · {r['pairs']['med_pairs']} · {r['pairs'].get('held', 0)}" for r in paired
        )
        + " |"
    )
    for key in ("child", "diagnosis_label_from_guardian", "home_care_candidates"):
        lines.append(
            f"| 9 | (문서) {key} | " + " | ".join(str(r["pairs"].get(f"doc_diff_{key}", 0)) for r in paired) + " |"
        )
    for k in LLM_INPUT_FIELDS:
        lines.append(f"| 9 | {k} | " + " | ".join(str(r["pairs"].get(f"llm_{k}", 0)) for r in paired) + " |")
    lines.append(
        "| 9 | reference 말고 하나라도 | "
        + " | ".join(str(r["pairs"].get("llm_any_except_reference", 0)) for r in paired)
        + " |"
    )
    for k in CARD_FIELDS:
        lines.append(f"| 11 | {k} | " + " | ".join(str(r["pairs"].get(f"card_{k}", 0)) for r in paired) + " |")
    return "\n".join(lines)


def main() -> None:
    logging.disable(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    results = [measure_set(*s) for s in ALL_SETS]
    md = to_markdown(results)
    print(md)
    if args.markdown:
        args.markdown.write_text(md + "\n", encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
