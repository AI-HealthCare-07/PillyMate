"""식약처 DUR 병용금기로 함께 처방된 약의 금기 조합을 찾는다.

출처(설정 DUR_COMBINATION_SOURCE):
  - api(기본, 12/22): 식약처 DUR 품목정보 API(app/services/dur_api.py, 이용허락범위 제한 없음)를 품목별로 묻는다.
    약 → 허가 품목(permit_items) → 그 품목의 DUR 성분코드·병용금기 상대 성분코드. 두 약 중 하나의 금기 목록에
    상대 약의 DUR 성분코드가 있으면 금기 쌍이다. 허가 품목을 정하지 못한 약은 UNKNOWN(NO_CODE),
    API가 실패하면 표가 없을 때와 같이 DUR 확인을 건너뛴다({}).
  - table: 아래 로컬 표. 라이선스(공공누리 제2유형) 때문에 Git·이미지에 넣지 않는다.

허가 원문·검수 문서 판단(combination_notice)을 대체하지 않고 보완한다. 허가 원문에 상대 약 이름이 없거나
(계열 이름만 적힌 경우 등) 원문이 없는 약도 DUR에 공식 등록된 성분 코드 쌍이면 찾는다.

표: app/data/dur_combination.json.gz (scripts/build_dur_combination.py가 공공데이터포털 '한국의약품안전관리원_병용금기약물'
CSV로 만든다. 공공누리 제2유형: 출처표시, 상업적 이용금지). 라이선스 확인 전에는 Git에 넣지 않는다(.gitignore).
설정 DUR_COMBINATION_ENABLED(기본 false)가 꺼져 있거나 표(DUR_COMBINATION_PATH)가 없·깨지면 DUR 확인을 건너뛰고 기존 판단만 쓴다(status()로 확인).

약 → DUR 주성분코드(9자리: 성분 4 + 함량 2 + 경로 1 + 제형 2):
  1. 처방 보험코드가 DUR 제품코드에 있으면 그 코드 (앞자리 0을 보존한다)
  2. 허가 품목(품목기준코드·이름으로 찾음)의 보험코드가 DUR 제품코드에 있으면 그 코드.
     이름으로 찾은 후보끼리 성분이 다르면(보험코드 없는 '코푸' → 코푸시럽·코푸정) 후보 코드를 쓰지 않는다 → UNKNOWN
  3. 소아 처방 순위표의 품목 주성분코드가 표에 있으면 그 코드
  코드를 찾았는데 표에 없으면 NOT_LISTED(DUR 병용금기 대상 아님), 아무 코드도 못 찾으면 UNKNOWN(모름 — 금기 없음이 아니다).
  복합제는 DUR에 공식 등록된 복합제 코드로만 판단한다(성분을 쪼개 추정하지 않는다).

비고(조건)는 처방 정보로 판단할 수 있는 것만 판단한다:
  - 조건 없음 → 금기
  - 시간(48시간 이내 등)·용량(1주 MTX 15mg 이상 등)·질환·특정 병용요법 → 확인 불가: 공식 근거와 조건을 그대로 두고 확인 필요
    (같은 처방에 들었다고 48시간 이내 투약이라고 정하지 않는다)
  - 연령(75세 이상 등) → 아이 나이로 판단. 불충족이면 이 DUR 규칙만 적용하지 않는다(기존 판단은 그대로)
  - 위급상황 제외(에피네프린 등 응급약) → DUR 금기 문장을 새로 만들지 않는다(EMERGENCY). 허가 원문 금기 문장이 이미 나가면
    그 문장에 DUR 원문 조건('소생 등의 위급상황 제외')을 붙여 예외가 사라지지 않게 한다. 이 조합은 약사 확인 칸
    (보호자 화면·챗봇에 나감)에 넣지 않고 서버 로그에만 남긴다(combination_notice.emergency_exceptions, #173 리뷰).
    응급 사용을 어떻게 안내할지(최종 보호자 문구)는 약사 검토 항목이다.
"""

from __future__ import annotations

import csv
import gzip
import json
import logging
import re
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core import config
from app.services.guide import drug_reference
from app.services.guide import permit_ingredient_index as pi

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
RANKING_PATH = DATA_DIR / "pediatric_drug_ranking_2025.csv"
FORMAT_VERSION = 1

# 약 → 코드 결과
FOUND = "found"
NOT_LISTED = "not_listed"  # 코드를 확인했지만 DUR 병용금기 표에 없음
UNKNOWN = "unknown"  # 코드 연결 실패: 금기가 없다는 뜻이 아니다

# 한 쌍 판단
TABOO = "taboo"  # 조건 없는 금기
CONDITION = "condition"  # 조건을 처방 정보로 판단할 수 없음 → 확인 필요 (근거·조건 보존)
EMERGENCY = "emergency"  # 위급상황 제외 조건: 보호자 문장 보류 (약사 검토)
NOT_MET = "not_met"  # 조건이 아이에게 해당하지 않음 → 이 DUR 규칙만 적용하지 않음
NONE = "none"  # 두 약 모두 코드를 찾았고 DUR에 이 쌍이 없음
NO_CODE = "no_code"  # 어느 한 약이라도 코드 연결 실패 → DUR로 판단 못 함

_AGE_AT_LEAST = re.compile(r"(\d+)\s?세\s?이상")
_TIME = re.compile(r"\d+\s?시간\s?이내")
_EMERGENCY = re.compile(r"(?:위급|응급)\s?상황\s?제외")
_EDI = re.compile(r"\d{1,9}")


@dataclass(frozen=True)
class DurTable:
    products: dict[str, str]  # 제품코드(보험코드 9자리) → 주성분코드 9자리
    ingredients: dict[str, str]  # 주성분코드 → 성분명(영문)
    pairs: dict[frozenset[str], tuple[tuple[str, str], ...]]  # 코드 쌍 → ((금기사유, 비고), …)
    manifest: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DurRule:
    reason: str  # DUR 금기사유 원문
    note: str  # DUR 비고(조건) 원문. 없으면 ""
    verdict: str  # TABOO · CONDITION · EMERGENCY · NOT_MET


@dataclass(frozen=True)
class DurResult:
    verdict: str  # TABOO · CONDITION · EMERGENCY · NOT_MET · NONE · NO_CODE
    rules: tuple[DurRule, ...] = ()
    how: tuple[str, str] = ("", "")  # 두 약의 코드 찾은 방법 (기록용)

    @property
    def shown(self) -> tuple[DurRule, ...]:
        """보호자에게 알릴 규칙 (금기 → 조건 확인 순서). 응급 예외·불충족 규칙은 뺀다."""
        return tuple(r for v in (TABOO, CONDITION) for r in self.rules if r.verdict == v)

    @property
    def emergency(self) -> tuple[DurRule, ...]:
        """위급상황 제외 조건이 붙은 규칙. 보호자 금기 문장은 만들지 않고, 허가 원문 금기 문장에 원문 조건을 붙인다."""
        return tuple(r for r in self.rules if r.verdict == EMERGENCY)


def edi(code: Any) -> str:
    """보험코드 9자리. 숫자로 저장돼 앞자리 0이 빠진 코드('75700010')는 0을 채운다."""
    s = str(code or "").strip()
    return s.zfill(9) if _EDI.fullmatch(s) else ""


def load_table(path: Path) -> DurTable:
    """scripts/build_dur_combination.py가 만든 표를 읽는다."""
    data = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    if data.get("format_version") != FORMAT_VERSION:
        raise ValueError(f"DUR 표 형식이 달라요: {data.get('format_version')}")
    reasons, notes = data["reasons"], data["notes"]
    pairs = {frozenset((a, b)): tuple((reasons[r], notes[n]) for r, n in rules) for a, b, rules in data["pairs"]}
    manifest_path = path.with_name(path.name.replace(".json.gz", ".manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    return DurTable(dict(data["products"]), dict(data["ingredients"]), pairs, manifest)


def uses_api() -> bool:
    """DUR을 켰고 출처가 API인지 (기본 출처는 api)."""
    return bool(config.DUR_COMBINATION_ENABLED) and config.DUR_COMBINATION_SOURCE != "table"


def default_table() -> DurTable | None:
    """DUR 표. 설정(DUR_COMBINATION_ENABLED)이 꺼져 있거나 출처가 API면 None, 켜져 있어도 표가 없거나 읽지 못하면 None
    (어느 쪽이든 표로는 DUR 확인을 하지 않는다)."""
    if not config.DUR_COMBINATION_ENABLED or uses_api():
        return None
    return _table_at(config.DUR_COMBINATION_PATH)


@lru_cache(maxsize=4)
def _table_at(path: str) -> DurTable | None:
    p = Path(path)
    if not p.exists():
        logger.warning("DUR 병용금기 표가 없어 DUR 확인을 건너뛰어요: %s", p.name)
        return None
    try:
        return load_table(p)
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError) as e:  # 잘린 gzip은 EOFError
        logger.warning("DUR 병용금기 표를 읽지 못해 DUR 확인을 건너뛰어요: %s", e)
        return None


def status() -> dict[str, Any]:
    """DUR 사용 여부와 데이터 기준 (운영 확인용). 쓰지 않으면 off_reason에 이유."""
    name = Path(config.DUR_COMBINATION_PATH).name
    if not config.DUR_COMBINATION_ENABLED:
        return {"enabled": False, "off_reason": "설정 꺼짐 (DUR_COMBINATION_ENABLED)", "path": name}
    if uses_api():
        return {"enabled": True, "source": "api", "url": config.MFDS_DUR_URL, "key_set": bool(config.MFDS_API_KEY)}
    table = default_table()
    if table is None:
        return {"enabled": False, "off_reason": "표 없음 또는 읽기 실패", "path": name}
    m = table.manifest
    return {
        "enabled": True,
        "path": name,
        "pairs": len(table.pairs),
        "latest_notice_date": m.get("latest_notice_date"),
        "source_sha256": m.get("source_sha256"),
        "output_sha256": m.get("output_sha256"),
    }


@lru_cache(maxsize=1)
def _ranking_codes() -> dict[str, frozenset[str]]:
    """품목기준코드 → 소아 처방 순위표의 주성분코드 9자리."""
    out: dict[str, set[str]] = {}
    if not RANKING_PATH.exists():
        return {}
    with RANKING_PATH.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            for seq in (row.get("품목기준코드") or "").split():
                out.setdefault(seq, set()).update((row.get("주성분코드9") or "").split())
    return {k: frozenset(v) for k, v in out.items()}


def _permit_items(med: Mapping[str, Any]) -> tuple[list[Any], bool]:
    """(허가 품목, 후보가 있었지만 성분이 정해지지 않았나).

    permit.lookup은 (후보 모두의 성분이 같을 때만 그 성분, 아니면 None · 후보 품목 · 찾은 방법)을 돌려준다.
    성분이 None이면 후보끼리 다른 약이다(보험코드 없는 '코푸' → 코푸시럽·코푸정). 어느 후보가 처방 약인지 모르므로
    후보의 보험코드·품목기준코드로 DUR 코드를 찾지 않는다 (#173 리뷰). 성분이 같은 후보들(함량만 다름 등)은 그대로 쓴다.
    """
    permit = drug_reference._default_index().permit
    if permit is None:
        return [], False
    seq = str(med.get("item_seq") or "")
    if seq and seq in permit.by_seq:
        return [permit.by_seq[seq]], False
    ingredients, items, _how = permit.lookup(med)
    if ingredients is None:
        return [], bool(items)
    return list(items), False


def permit_items(med: Mapping[str, Any]) -> tuple[list[Any], bool]:
    """약 → 허가 품목 후보(성분이 같은 것만)와 '후보는 있었지만 성분이 정해지지 않았나'. DUR API 확인(medication_interactions)도 쓴다."""
    return _permit_items(med)


def codes(med: Mapping[str, Any], table: DurTable) -> tuple[str, frozenset[str], str]:
    """(FOUND·NOT_LISTED·UNKNOWN, DUR 주성분코드, 찾은 방법)."""
    if pi.is_code_name_mismatch(med):
        return UNKNOWN, frozenset(), "이름·보험코드 불일치"
    own = [e for e in (edi(x) for x in str(med.get("insurance_code") or "").split(",")) if e]
    if got := frozenset(table.products[e] for e in own if e in table.products):
        return FOUND, got, "보험코드"
    items, unsettled = _permit_items(med)
    permit_edis = [e for it in items for e in (edi(x) for x in it.edi_codes) if e]
    if got := frozenset(table.products[e] for e in permit_edis if e in table.products):
        return FOUND, got, "허가 보험코드"
    seqs = {str(med.get("item_seq") or "")} | {it.item_seq for it in items}
    ranked = frozenset(c for s in seqs if s for c in _ranking_codes().get(s, ()))
    if got := frozenset(c for c in ranked if c in table.ingredients):
        return FOUND, got, "순위표"
    if own or permit_edis or ranked:
        return NOT_LISTED, frozenset(), "DUR에 없음"
    if unsettled:  # 성분이 다른 허가 후보만 있음: 'DUR에 없음'이 아니라 모름
        return UNKNOWN, frozenset(), "허가 후보 성분 다름"
    return UNKNOWN, frozenset(), "코드 없음"


def rule_verdict(note: str, age_months: int | None) -> str:
    """DUR 비고(조건) → TABOO · CONDITION · EMERGENCY · NOT_MET."""
    if not note:
        return TABOO
    if _EMERGENCY.search(note):
        return EMERGENCY
    if m := _AGE_AT_LEAST.search(note):
        if age_months is not None and age_months < int(m[1]) * 12:
            return NOT_MET
        return CONDITION  # 나이를 모르거나 해당하면 성별 등 나머지 조건은 판단하지 않는다
    return CONDITION  # 시간·용량·질환·특정 병용요법: 처방 정보로 판단할 수 없다


_ORDER = (TABOO, CONDITION, EMERGENCY, NOT_MET)


def judge(a: Mapping[str, Any], b: Mapping[str, Any], table: DurTable, age_months: int | None = None) -> DurResult:
    """두 약의 DUR 병용금기 판단."""
    sa, ca, ha = codes(a, table)
    sb, cb, hb = codes(b, table)
    how = (ha, hb)
    if sa == UNKNOWN or sb == UNKNOWN:
        return DurResult(NO_CODE, how=how)
    found = {rule for x in ca for y in cb if x != y for rule in table.pairs.get(frozenset((x, y)), ())}
    result = _rules(found, age_months)
    return DurResult(result.verdict, result.rules, how)


def _rules(found: Iterable[tuple[str, str]], age_months: int | None) -> DurResult:
    rules = tuple(
        sorted(
            {DurRule(r, n, rule_verdict(n, age_months)) for r, n in found},
            key=lambda r: (_ORDER.index(r.verdict), r.reason, r.note),
        )
    )
    return DurResult(rules[0].verdict, rules) if rules else DurResult(NONE)


def api_item(med: Mapping[str, Any]) -> tuple[str, str]:
    """(DUR API로 물을 품목기준코드 또는 '', 찾은 방법). 품목을 정하지 못하면 ''."""
    if pi.is_code_name_mismatch(med):
        return "", "이름·보험코드 불일치"
    items, unsettled = _permit_items(med)
    if not items:
        return "", "허가 후보 성분 다름" if unsettled else "허가 품목 없음"
    seq = str(med.get("item_seq") or "")
    if seq and any(it.item_seq == seq for it in items):
        return seq, "품목기준코드"
    return items[0].item_seq, "허가 품목"


def judge_all_api(
    medications: Iterable[Mapping[str, Any]], age_months: int | None = None
) -> dict[frozenset[Any], DurResult]:
    """judge_all의 API 판. 식약처 DUR API가 실패하면 {} (DUR 미사용과 같음)."""
    from app.services import dur_api  # 순환 import를 피한다 (dur_api → mfds_drug_info_api)
    from app.services.guide.mfds_drug_info_api import MfdsApiError

    meds = list(medications)
    seqs = {id(m): api_item(m) for m in meds}
    try:
        infos = dur_api.fetch_items({s for s, _ in seqs.values() if s})
    except MfdsApiError as e:
        logger.warning("식약처 DUR API를 쓰지 못해 DUR 확인을 건너뛰어요: %s", e)
        return {}
    out = {}
    for i, a in enumerate(meds):
        for b in meds[i + 1 :]:
            (sa, ha), (sb, hb) = seqs[id(a)], seqs[id(b)]
            key = frozenset((a["medication_id"], b["medication_id"]))
            if not sa or not sb:
                out[key] = DurResult(NO_CODE, how=(ha, hb))
                continue
            found = [(t.reason, t.condition) for t in dur_api.taboo_between(infos[sa], infos[sb])]
            result = _rules(found, age_months)
            out[key] = DurResult(result.verdict, result.rules, (ha, hb))
    return out


def judge_all(
    medications: Iterable[Mapping[str, Any]], age_months: int | None = None, table: DurTable | None = None
) -> dict[frozenset[Any], DurResult]:
    """같은 처방의 약 쌍마다 판단. 표를 주면 그 표로, 아니면 설정의 출처(api·table)로. 쓰지 않으면 {} (DUR 미사용)."""
    table = table or default_table()
    if table is None:
        return judge_all_api(medications, age_months) if uses_api() else {}
    meds = list(medications)
    out = {}
    for i, a in enumerate(meds):
        for b in meds[i + 1 :]:
            out[frozenset((a["medication_id"], b["medication_id"]))] = judge(a, b, table, age_months)
    return out
