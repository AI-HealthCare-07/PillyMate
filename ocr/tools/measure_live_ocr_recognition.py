"""지정 샘플 사진(처방전 15장·약봉투 15장)을 CLOVA OCR에 지금 다시 보내 인식도를 숫자로 잰다.

check_parser_accuracy는 저장해 둔 응답만 쓰지만, 이 도구는 사진마다 CLOVA를 한 번씩 실제로 부른다(30장 = 30회 요금).

    uv run --env-file .env python -m ocr.tools.measure_live_ocr_recognition \\
        --images-dir ~/Desktop/4조_시스템배포까지/HJ_OCR/"PillyMate Image" \\
        --output docs/experiments/OCR_실호출_인식도_2026-12-16/results.json

두 층으로 나눠 잰다.
1. CLOVA 글자 인식 (파서 전): 응답 시간, 글자 상자 수, 상자 신뢰도, 그리고 정답 값(약 이름·보험코드·병원명·처방일)이
   CLOVA가 읽은 글자 안에 그대로 있는지(완전 일치)와 가장 가까운 부분과의 글자 오류율(CER).
2. 파이프라인 최종 결과 (run_ocr와 같은 경로): 정답 파일과 항목별 정확도, 약 한 줄 전체 정답, 조용한 오류, OK·REVIEW·RETAKE 판정.
덧붙여 저장해 둔 응답(tests/clova_responses)과 오늘 응답의 글자가 얼마나 같은지(재현성)도 본다.

결과 JSON에는 숫자와 약 이름 등 정답 값만 남기고 CLOVA 원문은 넣지 않는다(환자 정보 보호).
--save-fields-dir를 주면 이름·주민번호를 가린 응답을 그 폴더에 저장한다(저장소 밖에 둘 것).
"""

import argparse
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from ocr import PILL_BAG, PRESCRIPTION, ClovaCredentials, OcrError
from ocr.clova_ocr_client import request_clova_ocr
from ocr.ocr_confidence_policy import judge_ocr_confidence
from ocr.ocr_pipeline import build_result_from_fields, detect_image_format
from ocr.tools.check_parser_accuracy import DEFAULT_EXPECTED_DIR, DEFAULT_RESPONSES_DIR, classify_wrong, compare_result
from ocr.tools.save_clova_responses import remove_patient_info

FOLDERS = (("처방전", PRESCRIPTION), ("약봉투", PILL_BAG))
LOW_BOX_CONFIDENCE = 0.8
# 약 한 줄 전체 정답에서 보는 칸 (usage는 자유 글이라 뺀다. check_parser_accuracy와 같다)
LINE_FIELDS = (
    "name",
    "insurance_code",
    "dose_per_time",
    "unit",
    "daily_count",
    "total_days",
    "max_daily_count",
    "as_needed",
    "route",
    "dosage_form",
)


def compact(text):
    """공백을 모두 지운 글자."""
    return re.sub(r"\s+", "", text or "")


def approximate_substring_distance(pattern, text):
    """pattern과 text의 어느 부분 문자열 사이 최소 편집 거리 (Sellers 알고리즘)."""
    if not pattern:
        return 0
    previous = [0] * (len(text) + 1)  # 어느 위치에서 시작해도 비용 0
    for i, p_char in enumerate(pattern, 1):
        current = [i] + [0] * len(text)
        for j, t_char in enumerate(text, 1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (p_char != t_char))
        previous = current
    return min(previous)


def date_in_text(date, text):
    """'2026-11-12'가 '2026-11-12'·'2026.11.12'·'2026년 11월 12일'·'20261112' 등으로 있는지."""
    year, month, day = date.split("-")
    pattern = rf"{year}\D{{0,3}}0?{int(month)}\D{{0,3}}0?{int(day)}(?!\d)"
    return re.search(pattern, text) is not None


def text_targets(expected, source_type):
    """CLOVA 원문에서 찾아볼 정답 값 목록: (종류, 값)."""
    targets = []
    if expected.get("hospital_name"):
        targets.append(("hospital_name", expected["hospital_name"]))
    # 질병분류기호는 한 글자 칸에 두 줄로 인쇄돼 상자를 읽힌 순서로 이으면 줄끼리 섞인다 → 원문 비교에서 뺀다
    for med in expected.get("medications") or []:
        targets.append(("drug_name", med["name"]))
        if source_type == PRESCRIPTION and med.get("insurance_code"):
            targets.append(("insurance_code", med["insurance_code"]))
    return targets


def measure_raw_text(fields, expected, source_type):
    """CLOVA가 읽은 글자 안에 정답 값이 있는지 → {종류: [{value, exact, cer}]}."""
    joined = compact("".join(field["inferText"] for field in fields))
    spaced = " ".join(field["inferText"] for field in fields)
    found = defaultdict(list)
    for kind, value in text_targets(expected, source_type):
        target = compact(value)
        distance = approximate_substring_distance(target, joined)
        found[kind].append({"value": value, "exact": distance == 0, "cer": distance / len(target)})
    if expected.get("prescription_date"):
        ok = date_in_text(expected["prescription_date"], spaced) or date_in_text(expected["prescription_date"], joined)
        found["prescription_date"].append({"value": expected["prescription_date"], "exact": ok, "cer": None})
    return found


def box_stats(fields):
    confidences = [field["inferConfidence"] for field in fields]
    return {
        "boxes": len(fields),
        "characters": sum(len(compact(field["inferText"])) for field in fields),
        "mean_confidence": statistics.mean(confidences),
        "median_confidence": statistics.median(confidences),
        "min_confidence": min(confidences),
        "low_box_ratio": sum(c < LOW_BOX_CONFIDENCE for c in confidences) / len(confidences),
    }


def similarity_to_saved(fields, image_stem):
    """저장한 응답과 오늘 응답의 글자 유사도 (둘 다 이름·주민번호를 가린 뒤). 저장본이 없으면 None."""
    saved_path = DEFAULT_RESPONSES_DIR / f"{image_stem}.json"
    if not saved_path.exists():
        return None
    saved = json.loads(saved_path.read_text(encoding="utf-8"))["fields"]
    a = compact("".join(f["inferText"] for f in saved))
    b = compact("".join(f["inferText"] for f in fields))
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _failed_pipeline_result(expected, error_name):
    checks = [
        {"field": field, "ok": False, "actual": None, "expected": expected_value}
        for field, _ok, _actual, expected_value in compare_result({}, expected)
    ]
    return {
        "parsed": False,
        "error": error_name,
        "checks": checks,
        "line_correct": [False] * len(expected.get("medications") or []),
    }


def measure_pipeline(fields, expected, source_type):
    try:
        actual = build_result_from_fields(fields, source_type)
    except OcrError as error:
        return _failed_pipeline_result(expected, type(error).__name__)
    checks = [
        {"field": field, "ok": ok, "actual": actual_value, "expected": expected_value}
        for field, ok, actual_value, expected_value in compare_result(actual, expected)
    ]
    actual_meds = actual.get("medications") or []
    lines = []
    for i, expected_med in enumerate(expected.get("medications") or []):
        actual_med = actual_meds[i] if i < len(actual_meds) else {}
        lines.append(all(actual_med.get(f) == expected_med.get(f) for f in LINE_FIELDS))
    wrong = classify_wrong(actual, expected)
    verdict = judge_ocr_confidence(actual)
    return {
        "parsed": True,
        "checks": checks,
        "line_correct": lines,
        "wrong_kinds": {k: sum(w.kind == k for w in wrong) for k in ("empty", "flagged", "silent")},
        "silent_errors": [
            {"field": w.field, "actual": w.actual, "expected": w.expected} for w in wrong if w.kind == "silent"
        ],
        "verdict": verdict["level"],
        "min_med_confidence": verdict["min_confidence"],
        "med_confidences": [m.get("confidence") for m in actual_meds],
    }


def measure_image(image_path, source_type, credentials, save_fields_dir, expected_dir=DEFAULT_EXPECTED_DIR):
    expected = json.loads((expected_dir / f"{image_path.stem}.json").read_text(encoding="utf-8"))
    image_bytes = image_path.read_bytes()
    started = time.perf_counter()
    try:
        fields = request_clova_ocr(image_bytes, detect_image_format(image_bytes), credentials)
    except OcrError as error:
        return {
            "image": image_path.name,
            "source_type": source_type,
            "capture": "scan" if "_scan" in image_path.stem else "photo",
            "called": False,
            "error": type(error).__name__,
            "pipeline": _failed_pipeline_result(expected, type(error).__name__),
        }
    latency = time.perf_counter() - started
    masked = remove_patient_info(fields, source_type)
    if save_fields_dir:
        save_fields_dir.mkdir(parents=True, exist_ok=True)
        (save_fields_dir / f"{image_path.stem}.json").write_text(
            json.dumps(
                {"source_type": source_type, "image_name": image_path.name, "fields": masked}, ensure_ascii=False
            ),
            encoding="utf-8",
        )
    return {
        "image": image_path.name,
        "source_type": source_type,
        "capture": "scan" if "_scan" in image_path.stem else "photo",
        "called": True,
        "latency_seconds": latency,
        "clova": box_stats(fields),
        "raw_text": measure_raw_text(fields, expected, source_type),
        "similarity_to_saved": similarity_to_saved(masked, image_path.stem),
        "pipeline": measure_pipeline(fields, expected, source_type),
    }


def ratio(hit, total):
    return f"{hit}/{total} ({hit / total:.1%})" if total else "-"


def summarize(results, group):
    """group: 같은 묶음의 결과 목록 → 요약 dict."""
    called = [r for r in results if r["called"]]
    summary = {"images": len(results), "called": len(called)}
    # 칸별 정답 분모는 호출·정리에 실패한 사진도 넣는다 (전부 실패한 묶음도 0/N으로 보이게)
    fields = defaultdict(lambda: [0, 0])
    for r in results:
        for check in (r.get("pipeline") or {}).get("checks") or []:
            fields[check["field"]][0] += check["ok"]
            fields[check["field"]][1] += 1
    summary["fields"] = {k: {"correct": c, "total": t} for k, (c, t) in fields.items()}
    lines = [ok for r in results for ok in (r.get("pipeline") or {}).get("line_correct") or []]
    summary["line_correct"] = {"correct": sum(lines), "total": len(lines)}
    if not called:
        return summary
    summary["latency_mean"] = statistics.mean(r["latency_seconds"] for r in called)
    summary["latency_max"] = max(r["latency_seconds"] for r in called)
    summary["box_mean_confidence"] = statistics.mean(r["clova"]["mean_confidence"] for r in called)
    summary["low_box_ratio"] = statistics.mean(r["clova"]["low_box_ratio"] for r in called)
    summary["boxes_mean"] = statistics.mean(r["clova"]["boxes"] for r in called)
    raw = defaultdict(list)
    for r in called:
        for kind, items in r["raw_text"].items():
            raw[kind].extend(items)
    summary["raw_text"] = {
        kind: {
            "exact": sum(i["exact"] for i in items),
            "total": len(items),
            "mean_cer": statistics.mean(i["cer"] for i in items) if items[0]["cer"] is not None else None,
        }
        for kind, items in raw.items()
    }
    sims = [r["similarity_to_saved"] for r in called if r["similarity_to_saved"] is not None]
    summary["similarity_to_saved_mean"] = statistics.mean(sims) if sims else None
    summary["similarity_to_saved_min"] = min(sims) if sims else None
    parsed = [r for r in called if r["pipeline"]["parsed"]]
    summary["parsed"] = len(parsed)
    summary["wrong_kinds"] = {
        k: sum(r["pipeline"]["wrong_kinds"][k] for r in parsed) for k in ("empty", "flagged", "silent")
    }
    summary["verdicts"] = {
        level: sum(r["pipeline"]["verdict"] == level for r in parsed) for level in ("OK", "REVIEW", "RETAKE")
    }
    med_conf = [c for r in parsed for c in r["pipeline"]["med_confidences"] if c is not None]
    summary["med_confidence_mean"] = statistics.mean(med_conf) if med_conf else None
    return summary


def print_summary(name, s):
    print(f"\n[{name}] 사진 {s['images']}장 / 호출 성공 {s['called']} / 정리 성공 {s.get('parsed', 0)}")
    if not s["called"]:
        for field, v in s.get("fields", {}).items():
            print(f"  {field:28} {ratio(v['correct'], v['total'])}")
        if s.get("line_correct", {}).get("total"):
            print(f"  약 한 줄 전체 정답 {ratio(s['line_correct']['correct'], s['line_correct']['total'])}")
        return
    print(
        f"  응답 시간 평균 {s['latency_mean']:.2f}s (최대 {s['latency_max']:.2f}s), 상자 평균 {s['boxes_mean']:.0f}개"
    )
    print(f"  상자 신뢰도 평균 {s['box_mean_confidence']:.4f}, 0.8 미만 상자 비율 {s['low_box_ratio']:.2%}")
    for kind, v in s["raw_text"].items():
        cer = f", 평균 CER {v['mean_cer']:.2%}" if v["mean_cer"] is not None else ""
        print(f"  원문 안 {kind:18} {ratio(v['exact'], v['total'])}{cer}")
    if s["similarity_to_saved_mean"] is not None:
        print(
            f"  저장본과 글자 유사도 평균 {s['similarity_to_saved_mean']:.2%} (최저 {s['similarity_to_saved_min']:.2%})"
        )
    for field, v in s.get("fields", {}).items():
        print(f"  {field:28} {ratio(v['correct'], v['total'])}")
    if "line_correct" in s:
        print(f"  약 한 줄 전체 정답 {ratio(s['line_correct']['correct'], s['line_correct']['total'])}")
        print(f"  틀린 칸 빈칸/확인표시/조용한오류 = {s['wrong_kinds']}")
        print(f"  판정 {s['verdicts']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="샘플 사진을 CLOVA에 실제로 보내 인식도를 재요.")
    parser.add_argument("--images-dir", type=Path, required=True, help="처방전/·약봉투/ 폴더가 든 폴더")
    parser.add_argument("--output", type=Path, required=True, help="결과 JSON 경로")
    parser.add_argument(
        "--expected-dir", type=Path, default=DEFAULT_EXPECTED_DIR, help="사진 이름과 같은 이름의 정답 JSON 폴더"
    )
    parser.add_argument("--save-fields-dir", type=Path, help="가린 CLOVA 응답 저장 폴더 (저장소 밖)")
    args = parser.parse_args(argv)

    credentials = ClovaCredentials.from_environment()
    results = []
    for folder, source_type in FOLDERS:
        for image_path in sorted((args.images_dir / folder).iterdir()):
            if image_path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                continue
            result = measure_image(image_path, source_type, credentials, args.save_fields_dir, args.expected_dir)
            results.append(result)
            status = f"{result['latency_seconds']:.2f}s" if result["called"] else result["error"]
            print(f"{image_path.name}: {status}", flush=True)

    groups = {}
    for _, source_type in FOLDERS:
        for capture in (None, "scan", "photo"):
            chosen = [r for r in results if r["source_type"] == source_type and capture in (None, r.get("capture"))]
            name = f"{source_type}" + (f"/{capture}" if capture else "")
            groups[name] = summarize(chosen, name)
    groups["전체"] = summarize(results, "전체")
    for name, s in groups.items():
        print_summary(name, s)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps({"summary": groups, "images": results}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"\n결과: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
