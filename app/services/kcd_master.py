"""질병분류기호(KCD) 코드표: 건강보험심사평가원 상병마스터를 줄인 app/data/kcd_master.csv.

출처: 건강보험심사평가원 상병마스터 (공공데이터포털 15067467, 공공누리 제1유형: 출처표시)
      https://www.data.go.kr/data/15067467/fileData.do
데이터: 건강보험심사평가원_상병마스터_20260331.csv (KCD 9차 반영). 연 1회 갱신된다.
만들기: uv run --no-sync python -m app.scripts.build_kcd_master --src <받은 CSV>
        파일을 새로 받으면 MASTER_DATA_DATE도 함께 고친다.

kcd_master.csv 열: code, name_ko(대표 병명), complete(완전코드 Y/N), main_dx_ok(주상병 가능 Y/N),
                   sex(빈칸/F/M), age_min·age_max(청구 가능 나이, 세)

읽기 (load_master):
- 부르는 곳은 늘 인자 없이 load_master()로 부른다. @cache는 부른 모양으로 기억해서 load_master(MASTER_PATH)와
  섞으면 같은 표가 두 벌(워커마다 약 15MB) 생긴다.
- 돌려준 dict는 모든 요청이 함께 쓴다. 고치지 않는다.
- 파일은 이미지에 함께 들어간다. 파일을 바꾸면 서버를 다시 띄운다. 읽기에 실패한 빈 표도 워커가 다시 뜰 때까지
  그대로 기억한다.
- 처음 부를 때 약 90ms. 미리 읽어 두지 않고 처음 쓸 때 읽는다.

이 모듈은 import할 때 설정(config)이나 DB를 부르지 않는다 (스크립트와 DB 없는 테스트가 그대로 쓴다).
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path

logger = logging.getLogger(__name__)

MASTER_PATH = Path(__file__).resolve().parents[1] / "data" / "kcd_master.csv"  # app/data/kcd_master.csv
MASTER_SOURCE = "건강보험심사평가원 상병마스터 (공공누리 제1유형)"
MASTER_DATA_DATE = "2026-03-31"

_NOT_CODE = re.compile(r"[^A-Z0-9]")
_CODE_SHAPE = re.compile(r"[A-Z][0-9]{3,}")  # 앞자리로 올라가 찾을 수 있는 모양 (J0690 → J069)
_SHORTEST = 3  # 3자리(J06)가 가장 넓은 분류


def normalize_code(text: str) -> str:
    """질병분류기호 다듬기: 대문자로, 영문·숫자만 남긴다. ' j06.9 ' → 'J069'.

    전각 글자는 지우지 않고 반각으로 바꾼다 (OCR의 'J0５1'에서 '５'만 지우면 후두개염이 'J01' 부비동염이 된다)."""
    return _NOT_CODE.sub("", unicodedata.normalize("NFKC", text).upper())


@dataclass(frozen=True)
class KcdEntry:
    code: str
    name_ko: str  # 대표 병명 (상병마스터 첫 행)
    complete: bool  # 완전코드: False면 아래 세부 코드가 더 있다 (H669, R509 등. 처방전에는 그래도 찍힌다)
    main_dx_ok: bool  # 주상병으로 쓸 수 있는지
    sex: str | None  # 'F'·'M'이면 그 성별만 청구 가능
    age_min: int | None  # 청구 가능 나이(세)
    age_max: int | None


def _entry_from_row(row: dict[str, str]) -> KcdEntry:
    if None in row.values() or not row["code"] or not row["name_ko"]:  # 잘린 줄이면 DictReader가 None을 채운다
        raise ValueError(f"빈 칸이 있는 줄: {row.get('code')}")
    return KcdEntry(
        code=row["code"],
        name_ko=row["name_ko"],
        complete=row["complete"] == "Y",
        main_dx_ok=row["main_dx_ok"] == "Y",
        sex=row["sex"] or None,
        age_min=int(row["age_min"]) if row["age_min"] else None,
        age_max=int(row["age_max"]) if row["age_max"] else None,
    )


@cache
def load_master(path: Path = MASTER_PATH) -> dict[str, KcdEntry]:
    """kcd_master.csv → {코드: KcdEntry}. 파일이 없거나 깨졌으면 경고 한 줄을 남기고 빈 dict (병명 없이 동작)."""
    try:
        with path.open(encoding="utf-8", newline="") as f:
            table = {e.code: e for e in map(_entry_from_row, csv.DictReader(f))}
    except (OSError, UnicodeDecodeError, csv.Error, KeyError, ValueError) as e:
        logger.warning("질병분류기호 코드표를 읽지 못했어요(%s, %s). 병명 없이 진행해요.", type(e).__name__, path)
        return {}
    if not table:
        logger.warning("질병분류기호 코드표가 비어 있어요(%s). 병명 없이 진행해요.", path)
    return table


def parent_codes(code: str) -> Iterator[str]:
    """'J0690' → 'J069', 'J06'. 코드 모양('[A-Z][0-9]{3,}')이 아니면 아무것도 내지 않는다 ('J00R509'가 'J00'으로 가지 않게).

    find_name, diagnosis_code_names.easy_name_of(inherited_key), guide.kdca_doc_map.docs_for가 같은 규칙으로 위 코드를 찾는다.
    """
    if _CODE_SHAPE.fullmatch(code):
        for end in range(len(code) - 1, _SHORTEST - 1, -1):
            yield code[:end]


def find_name(code: str, table: dict[str, KcdEntry]) -> tuple[KcdEntry | None, str | None]:
    """(코드 그대로 찾은 항목 또는 None, 이름을 가져온 코드 또는 None). code는 normalize_code를 거친 값.

    그대로 있으면 그 항목 (불완전 코드도 그대로). 없으면 'J0690' → 'J069' → 'J06'처럼 끝에서 한 자리씩 떼며
    3자리까지 찾는다. 'J00R509'처럼 모양이 다르면 올라가지 않는다 (붙은 코드가 앞 코드 이름을 받지 않게).
    """
    if entry := table.get(code):
        return entry, code
    return None, next((parent for parent in parent_codes(code) if parent in table), None)
