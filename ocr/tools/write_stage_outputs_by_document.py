"""세트의 처방전·약봉투 한 장 한 장이 OCR부터 가이드 카드까지 단계마다 내놓은 값을 **빠짐없이** 마크다운으로 적는다.

trace_ocr_to_guide_stages.trace_document를 세트의 모든 쌍에 돌리고, 단계별 출력을 줄이지 않고 표로 옮긴다.
1단계는 CLOVA 글자 상자 전부, 3단계는 정답과의 비교까지 적는다. 쌍마다 파일 하나, 목차 파일 하나를 만든다.

    # 5차 전체 (LLM은 고정 답, 돈이 들지 않음)
    uv run --group app --group dev python -m ocr.tools.write_stage_outputs_by_document \\
        --responses-dir ocr/tests/clova_responses_pediatric_5th \\
        --expected-dir ocr/tests/expected_results_pediatric_5th \\
        --cases ocr/tests/cases_pediatric_5th.json --title "소아 5차" --out-dir 출력폴더

    # 실제 Claude Haiku로 (키가 있는 env 파일 필요, 문서 50장 = 호출 50번 이상)
    uv run --env-file envs/.local.env ... --llm haiku
    # 저장한 JSON으로 문서만 다시 만들기 (LLM·식약처 조회를 다시 하지 않음)
    uv run ... --from-json 출력폴더/단계별_출력.json --out-dir 출력폴더

사람을 가리키는 칸(환자·의료인·약사 이름, 연락처, 주민등록번호 모양)은 `(가림)`으로 바꾼다. 가상 문서라도 적지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
from pathlib import Path
from typing import Any

from ocr.ocr_pipeline import PRESCRIPTION, parse_document
from ocr.ocr_result_formatter import format_prescription_result
from ocr.tools import measure_rx_bag_guide_gap as gap
from ocr.tools.check_parser_accuracy import (
    DOCUMENT_FIELDS,
    MEDICATION_FIELDS,
    WRONG_DOCUMENT_FIELDS,
    WRONG_MEDICATION_FIELDS,
    classify_wrong,
    compare_result,
)
from ocr.tools.trace_ocr_to_guide_stages import LOW_BOX, PERSON_KEYS, trace_document

HIDDEN = "(가림)"
LONG_TEXT = 200  # 이보다 긴 글은 표 칸에 넣지 않고 표 아래에 따로 적는다
# 이름과 상관없이 모양만으로 가리는 글자: 주민등록번호, 전화·팩스번호, 이메일, 사업자등록번호
PERSON_SHAPES = re.compile(
    r"\d{6}\s*-\s*\d{7}|\d{2,4}\s*[-)]\s*\d{3,4}\s*-\s*\d{4}|[\w.+-]+@[\w-]+\.[\w.]+|\d{3}-\d{2}-\d{5}"
)
STAGES = (
    ("1_clova_fields", "1단계 — CLOVA OCR: 글자 상자"),
    ("2_parser", "2단계 — 파서: 문서 양식의 칸"),
    ("3_run_ocr_result", "3단계 — 결과 정리: run_ocr 반환값"),
    ("4_confidence_judgement", "4단계 — 신뢰도 판정"),
    ("5_db_rows", "5단계 — DB 저장: Medication 행"),
    ("6_s04_response", "6단계 — 확인 화면 S-04 응답"),
    ("7_guide_inputs", "7단계 — 가이드 입력"),
    ("7_efficacy_confirm", "7단계 — 약효 확인"),
    ("8_normalized", "8단계 — 정규화한 약"),
    ("8_references", "8단계 — 참고자료"),
    ("9_llm_input", "9단계 — LLM 입력"),
    ("10_llm_output", "10단계 — LLM 출력"),
    ("11_guide_cards", "11단계 — 가이드 카드"),
    ("11_guide_status", "11단계 — 생성 상태"),
)
KIND_LABEL = {"rx": "처방전", "bag": "약봉투"}


# ------------------------------------------------------------------ 사람 칸 가리기


def people_texts(parsed: Any) -> set[str]:
    """파서 출력에서 사람을 가리키는 칸(PERSON_KEYS)의 글자들."""
    found: set[str] = set()

    def walk(value: Any, person: bool) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, person or k in PERSON_KEYS)
        elif isinstance(value, list):
            for v in value:
                walk(v, person)
        elif person and isinstance(value, str) and value.strip():
            found.add(value.strip())

    walk(parsed, False)
    return found


def _is_person(text: str, people: set[str]) -> bool:
    t = text.strip()
    if PERSON_SHAPES.search(t):
        return True
    if len(t) < 2:
        return False
    return any(t in p or (len(p) >= 2 and p in t) for p in people)


def readable_boxes(fields: list[dict], people: set[str]) -> list[tuple[int, str, float | None]]:
    """CLOVA 글자 상자 → (번호, 글자, 신뢰도). 사람 칸 글자는 (가림)."""
    return [
        (i, HIDDEN if _is_person(f.get("inferText", ""), people) else f.get("inferText", ""), f.get("inferConfidence"))
        for i, f in enumerate(fields, 1)
    ]


# ------------------------------------------------------------------ 값 → 마크다운


def _cell(value: Any) -> str:
    if value is None:
        return ""
    text = json.dumps(value, ensure_ascii=False) if isinstance(value, dict | list | bool) else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _row(cells: list[str]) -> str:
    return "|" + "|".join(f" {c} " if c else " " for c in cells) + "|"


def _is_long(value: Any) -> bool:
    return isinstance(value, str) and len(value) > LONG_TEXT


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


def _table(rows: list[dict]) -> str:
    columns: list[str] = []
    for r in rows:
        columns += [k for k in r if k not in columns]
    long_cols = [c for c in columns if any(_is_long(r.get(c)) for r in rows)]
    short_cols = [c for c in columns if c not in long_cols]
    parts = []
    if short_cols:
        lines = [_row(short_cols), _row(["---"] * len(short_cols))]
        lines += [_row([_cell(r.get(c)) for c in short_cols]) for r in rows]
        parts.append("\n".join(lines))
    label_col = columns[0] if columns else None
    for i, r in enumerate(rows, 1):
        label = f"{label_col} {r.get(label_col)}" if label_col and label_col not in long_cols else f"{i}번째 줄"
        for c in long_cols:
            if r.get(c) is not None:
                parts.append(f"**{label} · {c}**\n\n{_quote(str(r[c]))}")
    return "\n\n".join(parts)


def markdown_block(value: Any) -> str:
    """dict → 칸·값 표 (+ 아래에 목록·긴 글), dict 목록 → 표, 그 밖 → 글자. 값을 줄이지 않는다."""
    if isinstance(value, list):
        if not value:
            return "(없음)"
        if all(isinstance(v, dict) for v in value):
            return _table(value)
        return _cell(value)
    if not isinstance(value, dict):
        return _cell(value) or "(없음)"
    simple = {
        k: v
        for k, v in value.items()
        if not _is_long(v)
        and not (isinstance(v, dict) and v)
        and not (isinstance(v, list) and v and all(isinstance(x, dict) for x in v))
    }
    parts = []
    if simple:
        lines = [_row(["칸", "값"]), _row(["---", "---"])] + [_row([_cell(k), _cell(v)]) for k, v in simple.items()]
        parts.append("\n".join(lines))
    for k, v in value.items():
        if k in simple:
            continue
        body = _quote(v) if _is_long(v) else markdown_block(v)
        parts.append(f"**{k}**\n\n{body}")
    return "\n\n".join(parts)


# ------------------------------------------------------------------ 실행


def pair_files(responses_dir: Path) -> dict[str, dict[str, Path]]:
    """건 번호 → {'rx': 경로, 'bag': 경로}. 파일 이름은 rx5_02_scan.json처럼 '종류+세트_번호_방식'."""
    pairs: dict[str, dict[str, Path]] = {}
    for path in sorted(responses_dir.glob("*.json")):
        kind = "rx" if path.stem.startswith("rx") else "bag" if path.stem.startswith("bag") else None
        parts = path.stem.split("_")
        if kind and len(parts) >= 2:
            pairs.setdefault(parts[1], {})[kind] = path
    return {num: files for num, files in pairs.items() if set(files) == {"rx", "bag"}}


def answer_check(result: dict, expected_path: Path) -> dict:
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    checks = compare_result(result, expected)
    return {
        "checked": len(checks),
        "correct": sum(ok for _, ok, _, _ in checks),
        "wrong": [
            {"칸": w.field, "읽은 값": w.actual, "정답": w.expected, "분류": w.kind}
            for w in classify_wrong(result, expected)
        ],
        "unjudged_differences": unjudged_differences(result, expected),
        "expected": expected,
    }


def unjudged_differences(result: dict, expected: dict) -> list[dict]:
    """정답과 비교는 하지만 틀린 칸으로 세지 않는 칸(병원명·질병코드·용법)에서 값이 다른 곳 (리포트 3절)."""
    rows = [
        {"칸": f, "읽은 값": result.get(f), "정답": expected.get(f)}
        for f in DOCUMENT_FIELDS
        if f not in WRONG_DOCUMENT_FIELDS and result.get(f) != expected.get(f)
    ]
    actual_meds = result.get("medications") or []
    for i, exp in enumerate(expected.get("medications") or []):
        act = actual_meds[i] if i < len(actual_meds) else {}
        rows += [
            {"칸": f"medications[{i}].{f}", "읽은 값": act.get(f), "정답": exp.get(f)}
            for f in MEDICATION_FIELDS
            if f not in WRONG_MEDICATION_FIELDS and act.get(f) != exp.get(f)
        ]
    return rows


def trace_pair(files: dict[str, Path], expected_dir: Path, case, llm: str) -> dict:
    # 쌍의 두 문서에 처방전 처방일을 똑같이 넣는다 (measure_rx_bag_guide_gap.collect와 같음)
    rx_saved = json.loads(files["rx"].read_text(encoding="utf-8"))
    rx_date = format_prescription_result(parse_document(rx_saved["fields"], PRESCRIPTION)).get("prescription_date")
    date = dt.date.fromisoformat(rx_date) if rx_date else None
    docs = {}
    for kind, path in files.items():
        saved = json.loads(path.read_text(encoding="utf-8"))
        traced = trace_document(path, date, case, llm)
        parsed = parse_document(saved["fields"], saved["source_type"])
        traced["clova_boxes"] = readable_boxes(saved["fields"], people_texts(parsed))
        traced["answer_check"] = answer_check(traced["stages"]["3_run_ocr_result"], expected_dir / path.name)
        docs[kind] = traced
    return docs


def collect(responses_dir: Path, expected_dir: Path, cases_path: Path | None, llm: str) -> dict:
    cases = gap.load_cases(cases_path)
    pairs = {}
    for num, files in pair_files(responses_dir).items():
        case = gap.case_for(cases, num) if cases else None
        pairs[num] = {"case": case, "documents": trace_pair(files, expected_dir, case, llm)}
    return {"llm": llm, "responses_dir": str(responses_dir), "pairs": pairs}


# ------------------------------------------------------------------ 문서


def document_markdown(kind: str, doc: dict, llm: str) -> str:
    st = doc["stages"]
    out = [f"## {KIND_LABEL[kind]} — `{doc['photo']}`"]
    for key, title in STAGES:
        out.append(f"### {title}")
        if key == "1_clova_fields":
            out.append(markdown_block(st[key]))
            boxes = [
                {
                    "번호": i,
                    "글자": t,
                    "신뢰도": c,
                    f"{LOW_BOX} 미만": "예" if isinstance(c, int | float) and c < LOW_BOX else "",
                }
                for i, t, c in doc["clova_boxes"]
            ]
            out.append(
                f"<details><summary>글자 상자 {len(boxes)}개 전부</summary>\n\n{markdown_block(boxes)}\n\n</details>"
            )
            continue
        if key == "10_llm_output" and llm == "fixed":
            out.append("> LLM 자리에 **고정 답**을 넣은 실행입니다. 아래 문장은 실제 Haiku가 쓴 글이 아닙니다.")
        if key == "9_llm_input":
            out.append(
                f"system 프롬프트: {st[key].get('system_prompt_chars')}자 (모든 문서에 같음, 여기에는 싣지 않음)"
            )
            out.append(markdown_block(st[key].get("user")))
            continue
        out.append(markdown_block(st.get(key)))
        if key == "3_run_ocr_result":
            check = doc["answer_check"]
            unjudged = check.get("unjudged_differences")
            if unjudged is None:  # 이 칸이 생기기 전에 저장한 JSON
                unjudged = unjudged_differences(st["3_run_ocr_result"], check["expected"])
            out.append(
                f"**정답과 비교**: 비교한 칸 {check['checked']}개 중 같은 값 {check['correct']}개. "
                f"틀린 칸 {len(check['wrong'])}개, 세지 않는 칸에서 다른 값 {len(unjudged)}개"
            )
            out.append("틀린 칸 (리포트에서 세는 칸):")
            out.append(markdown_block(check["wrong"]) if check["wrong"] else "없음")
            out.append("세지 않는 칸(병원명·질병코드·용법)에서 정답과 다른 값:")
            out.append(markdown_block(unjudged) if unjudged else "없음")
            out.append(f"<details><summary>정답 전체</summary>\n\n{markdown_block(check['expected'])}\n\n</details>")
    return "\n\n".join(out)


def pair_markdown(title: str, num: str, pair: dict, llm: str) -> str:
    case = pair["case"] or {}
    head = [
        f"# {title} {num}번 쌍 — 단계별 전체 출력",
        f"- 아이: 생후 {case.get('age_months')}개월, 보호자가 입력한 병명: {case.get('diagnosis')}"
        if case
        else "- 아이: 기본 가짜 아이 (measure_rx_bag_guide_gap)",
        f"- LLM: {'실제 Claude Haiku' if llm == 'haiku' else '고정 답 (10단계 문장은 실제 Haiku 글이 아님)'}",
        "- 사람을 가리키는 칸은 `(가림)`으로 바꿨습니다.",
        "- [목차로](00_목차.md)",
    ]
    return (
        "\n".join(head)
        + "\n\n"
        + "\n\n".join(document_markdown(kind, pair["documents"][kind], llm) for kind in ("rx", "bag"))
        + "\n"
    )


def index_markdown(title: str, data: dict) -> str:
    lines = [
        f"# {title} — 처방전·약봉투 한 장씩 단계별 전체 출력 ({dt.date.today().isoformat()})",
        "",
        "저장된 CLOVA 응답을 지금 코드의 각 단계에 차례로 넣고, 단계마다 나온 값을 줄이지 않고 적었습니다. "
        "CLOVA·DB·S3는 부르지 않았습니다. 사람을 가리키는 칸은 `(가림)`으로 바꿨습니다.",
        "",
        f"- 응답 폴더: `{data['responses_dir']}`",
        f"- LLM: {'실제 Claude Haiku' if data['llm'] == 'haiku' else '**고정 답** (10단계와 11단계의 문장은 실제 Haiku 글이 아님. 11단계의 1회량·시간·체크리스트·보관·약사 확인 규칙은 실서비스와 같음)'}",
        "- 단계: 1 CLOVA → 2 파서 → 3 결과 정리(+정답 비교) → 4 신뢰도 판정 → 5 DB 저장 → 6 확인 화면 → 7 가이드 입력 "
        "→ 8 정규화·참고자료 → 9 LLM 입력 → 10 LLM 출력 → 11 가이드 카드 "
        "(단계 설명은 [단계별 비교 문서](../OCR에서_가이드까지_단계별_출력물_비교.md))",
        "- 쌍 파일마다 처방전 11단계, 약봉투 11단계 순서입니다. 1단계 글자 상자 전부와 3단계 정답 전체는 펼쳐서 봅니다.",
        "",
        "| 쌍 | 아이 · 병명 | 처방전 | 약봉투 | 약 수 (처방전/약봉투) | 틀린 칸 (처방전/약봉투) | 신뢰도 판정 | 생성 상태 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for num, pair in data["pairs"].items():
        rx, bag = pair["documents"]["rx"], pair["documents"]["bag"]
        case = pair["case"] or {}
        meds = [len(d["stages"]["3_run_ocr_result"]["medications"]) for d in (rx, bag)]
        wrong = [len(d["answer_check"]["wrong"]) for d in (rx, bag)]
        levels = [d["stages"]["4_confidence_judgement"]["level"] for d in (rx, bag)]
        status = [d["stages"]["11_guide_status"].get("status") for d in (rx, bag)]
        lines.append(
            f"| [{num}]({num}번.md) | {case.get('age_months', '')}개월 · {case.get('diagnosis', '')} | "
            f"`{rx['photo']}` | `{bag['photo']}` | {meds[0]}/{meds[1]} | {wrong[0]}/{wrong[1]} | "
            f"{levels[0]}/{levels[1]} | {status[0]}/{status[1]} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    logging.disable(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses-dir", type=Path, default=gap.DEFAULT_RESPONSES_DIR)
    ap.add_argument("--expected-dir", type=Path)
    ap.add_argument("--cases", type=Path, help="measure_rx_bag_guide_gap --cases와 같은 건별 나이·병명")
    ap.add_argument("--llm", choices=("fixed", "haiku"), default="fixed")
    ap.add_argument("--title", default="소아 5차")
    ap.add_argument("--from-json", type=Path, help="전에 저장한 단계별_출력.json으로 문서만 다시 만든다")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    if args.from_json:
        data = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        if not args.expected_dir:
            raise SystemExit("--expected-dir가 필요해요")
        data = collect(args.responses_dir, args.expected_dir, args.cases, args.llm)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if not args.from_json:
        (args.out_dir / "단계별_출력.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
        )
    (args.out_dir / "00_목차.md").write_text(index_markdown(args.title, data), encoding="utf-8")
    for num, pair in data["pairs"].items():
        (args.out_dir / f"{num}번.md").write_text(pair_markdown(args.title, num, pair, data["llm"]), encoding="utf-8")
    print(f"저장: {args.out_dir} (쌍 {len(data['pairs'])}개)")


if __name__ == "__main__":
    main()
