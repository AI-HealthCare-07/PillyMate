"""평가용 식약처 응답 저장본: 한 번 받아 두고, 가이드 평가 때 식약처 API 대신 이것만 쓴다.

왜: 서비스는 검수 문서가 없는 약의 허가 원문을 그때그때 식약처 API로 받는다. 약 하나 4초, 전체 6초를 넘기면
원문 없이 가이드를 만든다. 그래서 같은 코드로 다시 돌려도 실행마다 LLM에 들어가는 원문이 달라져, 전후 비교에
코드 효과와 그날 API 속도가 섞였다 (소아 6차 train '공식 허가정보를 찾지 못해' 카드 132장 중 v13 21, v14 19, v15 12).

    # 1) 받기: 사례 묶음의 약마다 서비스가 찾을 품목을 모아, 시간 제한 없이(재시도 포함) 받아 저장
    uv run --group app --env-file .env python -m evals.guide.mfds_cache record --case-set 6th_train
    # 2) 평가: run.py --mfds-cache 6th_train → 식약처 API를 끄고 이 저장본만 본다
    uv run --group app --env-file .env python -m evals.guide.run --variant v16 --case-set 6th_train --mfds-cache 6th_train

- 파일 모양은 서비스의 미리 받은 원문 파일(app/data/mfds_sources_prefetched.json.gz)과 같다. 평가 때는 서비스가 보는
  그 파일 자리에 이 저장본을 끼우고 MFDS_API_KEY를 비운다. 서비스 코드는 바꾸지 않는다.
- 저장본에는 서비스 파일에 있는 품목도 다시 받아 넣는다. 서비스 파일이 바뀌어도 평가 입력은 그대로다.
- 받기에 실패한 품목은 파일의 failed에 남고 평가에서는 '원문 없음'이 된다. 다시 record하면 실패한 것만 다시 받는다.
- 알레르기 확인(allergy_permit_facts)은 API가 꺼지면 저장본의 주의사항 단락만 본다. 첨가제·주성분 칸은 저장본에 없어
  실제 서비스보다 덜 안다 (6차 train은 알레르기 정보가 없어 영향 없음).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from app.core import config
from app.services.guide import allergy_permit_facts
from app.services.guide import unreviewed_drug_reference as ur
from app.services.guide.mfds_drug_info_api import (
    MfdsApiError,
    fetch_dur_age_taboo,
    fetch_easy_drug,
    fetch_permit_document,
)
from app.services.guide.service import generate_guide

HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE / "mfds_cache"
TIMEOUT_SECONDS = 30.0
TRIES = 3


def cache_path(name: str) -> Path:
    return CACHE_DIR / f"{name}.json.gz"


def wanted_item_seqs(cases: list[dict[str, Any]]) -> list[str]:
    """사례마다 가이드를 한 번씩 만들어(LLM 없이) 서비스가 식약처에 물어보는 품목기준코드를 모은다.

    서비스 파일·API 모두 막은 채 세 군데 조회 함수(검수 전 원문, 보관 조건, 알레르기)만 가로챈다.
    """
    seen: list[str] = []

    def note(seq: str) -> None:
        if seq not in seen:
            seen.append(seq)

    def fake_sources(seq: str, **_: Any) -> None:  # 서비스는 제한 시각·시도 횟수도 함께 넘긴다
        note(seq)

    def fake_facts(seq: str) -> None:
        note(seq)

    def minimal_answer(meds: list[dict[str, Any]]) -> Callable[[str, str], dict[str, Any]]:
        """LLM 대신 형식만 맞춘 답. 답 뒤 보정(보관 조건 등)의 조회까지 지나가게 한다."""
        card = {"purpose": "처방받은 약이에요.", "how_to_give": ["처방대로 먹여요."], "cautions": [],
                "common_side_effects": [], "storage": None, "pharmacist_check_needed": False,
                "pharmacist_check_reason": None}  # fmt: skip
        answer = {"summary": "오늘 처방받은 약이에요.", "home_care_picks": [],
                  "medications": [{"medication_id": m["medication_id"], **card} for m in meds]}  # fmt: skip
        return lambda system, user: answer

    with _Swap(ur.PrefetchedSources(), api=True, fetch_sources=fake_sources, fetch_facts=fake_facts):
        for case in cases:
            meds = case["medications"]
            generate_guide(case["child"], case["prescription"], meds, call_llm=minimal_answer(meds))
    return seen


def fetch_one(client: httpx.Client, seq: str) -> tuple[str, dict[str, Any] | None, str]:
    """('ok' | 'missing' | 'failed', 원문, 오류). 서비스 fetch_sources와 같은 규칙에 시간 제한만 넉넉히, 실패하면 다시."""
    error = ""
    for attempt in range(TRIES):
        try:
            doc, _ = fetch_permit_document(client, seq)
            if not doc or doc.is_empty():
                return "missing", None, ""
            src = ur.UnreviewedSources(doc, fetch_dur_age_taboo(client, seq))
            try:
                src.easy = fetch_easy_drug(client, seq)
            except (MfdsApiError, httpx.HTTPError) as e:  # 서비스처럼 e약은요가 안 돼도 허가 문서로 쓴다
                error = f"e약은요 실패: {e}"
            return "ok", ur.sources_to_dict(src), error
        except (MfdsApiError, httpx.HTTPError) as e:
            error = str(e)[:200]
            time.sleep(2 * (attempt + 1))
    return "failed", None, error


def record(case_set: str, cases: list[dict[str, Any]], path: Path) -> dict[str, int]:
    """저장본 만들기. 이미 받은 품목(ok·missing)은 건너뛰고, 없거나 실패한 것만 받는다."""
    if not config.MFDS_API_KEY:
        raise SystemExit("MFDS_API_KEY가 없어요. --env-file .env로 실행하세요.")
    old = json.loads(gzip.open(path, "rt", encoding="utf-8").read()) if path.exists() else {}
    items: dict[str, Any] = dict(old.get("items") or {})
    missing: set[str] = set(old.get("missing") or [])
    failed: list[dict[str, str]] = []
    wanted = wanted_item_seqs(cases)
    now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        for seq in wanted:
            if seq in items or seq in missing:
                continue
            status, data, error = fetch_one(client, seq)
            if status == "ok" and data:
                items[seq] = {"fetched_at": now, **data}
            elif status == "missing":
                missing.add(seq)
            else:
                failed.append({"item_seq": seq, "error": error})
    out: dict[str, Any] = {
        "format_version": ur.PREFETCHED_FORMAT_VERSION,
        "created_at": old.get("created_at") or now,
        "updated_at": now,
        "case_set": case_set,
        "note": "평가 전용 식약처 응답 저장본 (evals/guide/mfds_cache.py). 검수 전 원문, 용법·용량 문서 없음",
        "wanted": wanted,
        "items": {s: items[s] for s in wanted if s in items},
        "missing": sorted(s for s in missing if s in wanted),
        "failed": failed,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, sort_keys=True)
    return {"품목": len(wanted), "원문": len(out["items"]), "허가 문서 없음": len(out["missing"]), "실패": len(failed)}


class _Swap:
    """조회 자리를 바꿔 끼우고 끝나면 되돌린다. api=False면 MFDS_API_KEY를 비워 식약처 API를 부르지 않는다."""

    def __init__(
        self,
        prefetched: ur.PrefetchedSources,
        api: bool = False,
        fetch_sources: Callable[..., Any] | None = None,
        fetch_facts: Callable[[str], Any] | None = None,
    ):
        self.prefetched, self.api = prefetched, api
        self.fetch_sources, self.fetch_facts = fetch_sources, fetch_facts

    def __enter__(self) -> _Swap:
        self.saved = (ur.default_prefetched, ur.fetch_sources, allergy_permit_facts.fetch_facts, config.MFDS_API_KEY)
        ur.default_prefetched = lambda: self.prefetched  # type: ignore[assignment]  # 서비스 셋이 모두 이 이름으로 부른다
        if self.fetch_sources:
            ur.fetch_sources = self.fetch_sources  # type: ignore[assignment]
        if self.fetch_facts:
            allergy_permit_facts.fetch_facts = self.fetch_facts  # type: ignore[assignment]
        if not self.api:
            config.MFDS_API_KEY = ""
        elif not config.MFDS_API_KEY:
            config.MFDS_API_KEY = "x"  # 품목 모으기: 가로챈 조회 함수만 불리고 실제 API는 부르지 않는다
        ur._cache.clear()
        allergy_permit_facts._cache.clear()
        return self

    def __exit__(self, *exc: object) -> None:
        ur.default_prefetched, ur.fetch_sources, allergy_permit_facts.fetch_facts, config.MFDS_API_KEY = self.saved  # type: ignore[assignment]
        ur._cache.clear()
        allergy_permit_facts._cache.clear()


def use_cache(name: str) -> tuple[_Swap, str]:
    """평가 동안 식약처 API를 끄고 저장본만 보게 한다. (바꿔 끼울 것, 파일 해시 앞 16자)."""
    import hashlib

    path = cache_path(name)
    if not path.exists():
        raise SystemExit(f"저장본이 없어요: {path}. 먼저 python -m evals.guide.mfds_cache record --case-set {name}")
    data = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
    if data.get("failed"):
        raise SystemExit(f"저장본에 받지 못한 품목 {len(data['failed'])}개가 있어요. record를 다시 실행하세요.")
    return _Swap(ur.load_prefetched(path)), hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> None:
    from evals.guide.run import CASE_SETS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["record"])
    ap.add_argument("--case-set", choices=sorted(CASE_SETS), required=True)
    args = ap.parse_args()
    cases = json.loads(CASE_SETS[args.case_set].read_text(encoding="utf-8"))
    print(record(args.case_set, cases, cache_path(args.case_set)))


if __name__ == "__main__":
    main()
