"""채점용 약 정답표: 식약처 원문에서 나이 금기·과민 금기를 뽑아, 서비스와 따로 둔다.

왜 따로 두나
- checks.py는 원래 app/data/drug_refs.json(서비스가 LLM에 주는 검수 문서)을 채점 정답으로도 쓴다.
  새 세트의 약으로 검수 문서를 만들면 서비스와 채점이 같은 글을 보게 되어 점수가 저절로 오른다.
- 검수 문서가 없는 약은 채점 정답도 없어 S3(나이 금기)·X1(알레르기 근거)을 건너뛴다 → 정확도가 실제보다 좋아 보인다.
- 그래서 새 세트(소아 6차 등)는 이 파일의 정답표로 채점한다. 서비스(app/)는 이 폴더를 읽지 않는다.

실행 (저장소 루트에서)
    # 1) 원문 받기: 식약처 허가 상세 + DUR 특정연령대금기 (약마다 2번 호출, MFDS_API_KEY 필요)
    uv run --group app --env-file .env python -m evals.guide.answer_refs fetch \\
        --drugs <세트 폴더>/drugs.json --out evals/guide/answer_refs_6th/sources.json
    # 2) 원문 → 정답표 초안 (API를 부르지 않음). 사람이 원문 문장을 보고 status를 done으로 바꾼다
    uv run --group app python -m evals.guide.answer_refs draft \\
        --sources evals/guide/answer_refs_6th/sources.json --out evals/guide/answer_refs_6th/answers.json

뽑는 규칙 (짐작하지 않는다)
- 나이 금기: (a) DUR 특정연령대금기 항목 전부, (b) 사용상의 주의사항 중 금기 단락('투여하지 말 것'·'복용하지 말 것'·
  '사용하지 말 것'·'금기')에서 'N세 미만'·'N개월 미만'이 든 항목. 원문 문장을 그대로 붙인다.
  '신생아·미숙아'처럼 숫자가 없는 말은 다른 칸(age_words)에 원문만 남기고 나이로 바꾸지 않는다.
- 과민: 금기·신중 투여·상의 단락에 '과민'·'알레르기'가 있으면 그 항목 원문 (X1 근거, grading.md와 같은 기준).
- 용법·용량 문서는 받지 않는다 (NFR-SAFE-002).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

PERMIT_CSV = Path("app/data/drug_permit.csv")
# 금기 단락 제목. 띄어쓰기·끝말이 문서마다 달라서('투여하지 말것'·'투여하지 마십시오') 띄어쓰기를 지우고 본다
CONTRA_TITLE = re.compile(r"(?:투여|복용|사용)하지(?:말것|마십시오|마세요|마시오)|금기")
# 신중 투여·상의 단락: X1(알레르기 약사 확인 근거)은 금기뿐 아니라 여기의 과민·알레르기도 근거로 본다 (grading.md X1)
CAREFUL_TITLE = re.compile(r"신중히(?:투여|사용|복용)|상의(?:할것|하십시오|하세요)")
SKIP_TITLE = ("상호작용",)  # '병용금기'는 나이 금기가 아니다
_AGE = re.compile(r"(?:만\s*)?(\d+)\s*(세|개월)\s*(?:미만|이하)")
_AGE_WORDS = ("신생아", "미숙아", "영아", "유아", "소아", "어린이")
# 금기 단락 안의 번호 항목: '1) …', '2) …', '(1) …', '가. …' 앞에서 나눈다
_ITEM_SPLIT = re.compile(r"\s(?=\(?\d{1,2}\)\s)|\s(?=\d{1,2}\.\s)|\s(?=[가-하]\.\s)")


# ------------------------------------------------------------------ 받기


def item_seq_by_code(path: Path = PERMIT_CSV) -> dict[str, list[tuple[str, str, str]]]:
    """보험코드(EDI) → [(품목기준코드, 품목명, 취소일)]. 한 품목에 보험코드가 여럿이면 ','로 이어져 있다."""
    out: dict[str, list[tuple[str, str, str]]] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            for code in re.split(r"[,\s]+", r["EDI_CODE"] or ""):
                if code:
                    out.setdefault(code, []).append((r["ITEM_SEQ"], r["ITEM_NAME"], r["CANCEL_DATE"]))
    return out


def run_fetch(args: argparse.Namespace) -> None:
    import httpx

    from app.core import config
    from app.services.guide.mfds_drug_info_api import DUR_AGE_TABOO, fetch_permit_document, get_items, permit_key
    from app.services.guide.permit_document_sections import _clean, articles

    if not config.MFDS_API_KEY:
        raise SystemExit("MFDS_API_KEY가 없어요 (--env-file로 넘겨 주세요)")
    drugs = json.loads(Path(args.drugs).expanduser().read_text(encoding="utf-8"))
    by_code = item_seq_by_code()
    out_path = Path(args.out)
    done: dict[str, Any] = json.loads(out_path.read_text(encoding="utf-8"))["drugs"] if out_path.exists() else {}
    today = dt.datetime.now().date().isoformat()
    with httpx.Client(timeout=20) as client:
        for code, d in drugs.items():
            if code in done and done[code].get("status") == "ok":
                continue
            entry: dict[str, Any] = {"name": d.get("rx") or d.get("name"), "insurance_code": code, "fetched_at": today}
            live = [c for c in by_code.get(code, []) if not c[2]]
            if len(live) != 1:
                entry |= {"status": "no_item", "candidates": by_code.get(code, [])}
                done[code] = entry
                print(f"  ! {code} {entry['name']}: 허가 품목 {len(live)}개 (취소 안 된 것) → 건너뜀")
                continue
            seq = live[0][0]
            _, raw = fetch_permit_document(client, seq)
            dur = get_items(client, f"{config.MFDS_DUR_URL}/{DUR_AGE_TABOO}", permit_key(), {"itemSeq": seq})
            entry |= {
                "status": "ok" if raw else "missing",
                "item_seq": seq,
                "item_name": _clean(raw.get("ITEM_NAME")) if raw else live[0][1],
                "source_url": f"https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq={seq}",
                "cautions": [{"title": t, "body": b} for t, b in articles(raw.get("NB_DOC_DATA"))] if raw else [],
                "storage_method": _clean(raw.get("STORAGE_METHOD")) if raw else "",
                # DUR 응답 항목 그대로 (나이 기준 칸을 버리지 않으려고)
                "dur_age_taboo": [{k: v for k, v in it.items() if v not in (None, "")} for it in dur],
            }
            done[code] = entry
            print(f"  {code} {entry['item_name']}: 주의사항 단락 {len(entry['cautions'])}개, DUR 연령금기 {len(dur)}건")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(
                    {"api": ["getDrugPrdtPrmsnDtlInq08", DUR_AGE_TABOO], "drugs": done}, ensure_ascii=False, indent=1
                ),
                encoding="utf-8",
            )
            time.sleep(args.interval)
    print(f"원문 {sum(1 for e in done.values() if e.get('status') == 'ok')}/{len(drugs)} → {out_path}")


# ------------------------------------------------------------------ 초안


def contra_items(cautions: list[dict[str, str]], title_re: re.Pattern[str] = CONTRA_TITLE) -> list[str]:
    """제목이 title_re에 맞는 단락(기본: 금기)의 번호 항목들. 상호작용 단락은 뺀다."""
    out = []
    for c in cautions:
        title = re.sub(r"\s+", "", c["title"])
        if any(w in title for w in SKIP_TITLE) or not title_re.search(title):
            continue
        for part in _ITEM_SPLIT.split(c["body"]):
            if part.strip():
                out.append(part.strip())
    return out


def age_limit_months(num: str, unit: str, op: str) -> int:
    """'N세 미만' → N*12개월, 'N세 이하' → (N+1)*12개월 미만. 개월도 같은 규칙."""
    n = int(num) + (1 if op == "이하" else 0)
    return n * 12 if unit == "세" else n


def _age_entry(source: str, m: re.Match[str], quote: str) -> dict[str, Any]:
    op = _op(m)
    return {
        "from": source,
        "limit": f"{m.group(1)}{m.group(2)} {op}",  # 원문 그대로의 기준 ('1세 이하'). 채점은 가이드에 이 말이 있는지 본다
        "under_months": age_limit_months(m.group(1), m.group(2), op),
        "quote": quote,
        "exclude": False,  # 사람이 원문을 보고 금기가 아니면 true + exclude_reason
    }


def draft_one(src: dict[str, Any]) -> dict[str, Any]:
    items = contra_items(src.get("cautions") or [])
    age_taboos = []
    for it in src.get("dur_age_taboo") or []:
        text = " ".join(str(it.get(k) or "") for k in ("AGE_BASE", "PROHBT_CONTENT")).strip()
        m = _AGE.search(text)
        age_taboos.append(_age_entry("DUR", m, text) if m else {"from": "DUR", "limit": None, "quote": text})
    age_words = []
    for text in items:
        hits = list(_AGE.finditer(text))
        for m in hits:
            age_taboos.append(_age_entry("허가 금기", m, text))
        if not hits and any(w in text for w in _AGE_WORDS):
            age_words.append(text)
    seen, unique = set(), []
    for a in age_taboos:  # 같은 문장에 같은 기준이 여러 번 나오면 한 번만
        key = (a["from"], a.get("limit"), a["quote"])
        if key not in seen:
            seen.add(key)
            unique.append(a)
    age_taboos = unique
    careful = contra_items(src.get("cautions") or [], CAREFUL_TITLE)
    hyper = [t for t in items + careful if "과민" in t or "알레르기" in t]
    return {
        "name": src["name"],
        "item_seq": src.get("item_seq"),
        "item_name": src.get("item_name"),
        "source_url": src.get("source_url"),
        "fetched_at": src.get("fetched_at"),
        "age_taboos": age_taboos,
        "age_words": age_words,
        "hypersensitivity": hyper,
        "status": "draft",
        "review_note": "",
    }


def _op(m: re.Match[str]) -> str:
    return "이하" if m.group(0).endswith("이하") else "미만"


def run_draft(args: argparse.Namespace) -> None:
    sources = json.loads(Path(args.sources).read_text(encoding="utf-8"))["drugs"]
    out_path = Path(args.out)
    old = json.loads(out_path.read_text(encoding="utf-8"))["drugs"] if out_path.exists() else {}
    drugs = {}
    for code, src in sources.items():
        if src.get("status") != "ok":
            drugs[code] = {"name": src["name"], "status": "no_source", "review_note": src.get("status", "")}
            continue
        if old.get(code, {}).get("status") == "done" and not args.redo_done:
            drugs[code] = old[code]  # 사람이 확인한 항목은 덮어쓰지 않는다
            continue
        drugs[code] = draft_one(src)
    out_path.write_text(
        json.dumps({"_doc": "evals/guide/answer_refs.py", "drugs": drugs}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    n_age = sum(1 for d in drugs.values() if d.get("age_taboos"))
    print(f"정답표 {len(drugs)}종 (나이 금기 있는 약 {n_age}종) → {out_path}")


# ------------------------------------------------------------------ 채점에 쓰기


def grading_text(entry: dict[str, Any]) -> str:
    """정답표 항목 → checks.py가 읽는 약 정보 글 (S3: '1세 이하에게는 쓰지 않아요(금기).', X1: '과민').

    사람이 확인한(status done) 항목만 쓴다. 나이 기준이 없거나 사람이 뺀(exclude) 항목은 넣지 않는다.
    기준은 원문 말 그대로 둔다 (S3는 가이드 주의 칸에 같은 말 'N세 미만/이하'가 있는지 본다).
    """
    if entry.get("status") != "done":
        raise ValueError(f"확인 안 된 정답표 항목: {entry.get('name')} ({entry.get('status')})")
    parts = []
    limits = {
        a["limit"]: a["under_months"] for a in entry.get("age_taboos") or [] if a.get("limit") and not a.get("exclude")
    }
    for limit in sorted(limits, key=lambda k: limits[k]):
        parts.append(f"{limit}에게는 쓰지 않아요(금기).")
    if entry.get("hypersensitivity"):
        parts.append("이 약 성분에 과민(알레르기) 반응이 있었으면 먹이지 않아요.")
    return " ".join(parts)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--drugs", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--interval", type=float, default=0.3)
    d = sub.add_parser("draft")
    d.add_argument("--sources", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--redo-done", action="store_true", help="사람이 확인한 항목도 다시 초안으로")
    args = p.parse_args()
    run_fetch(args) if args.cmd == "fetch" else run_draft(args)


if __name__ == "__main__":
    main()
