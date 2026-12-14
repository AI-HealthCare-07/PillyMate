"""처방 질병분류기호(diagnosis_extracted) → 코드마다 쉬운 병명·공식 병명.

- 쉬운 병명: 우리가 붙인 이름 (app/data/kcd_easy_names.json, 75개: 프론트 표에서 옮긴 45개 + 소아 다빈도 1묶음 30개.
  이제 이 파일 하나뿐이다). 확인 화면 병명 칸에 미리 채우는 이름이다. 없으면 None (짐작하지 않는다).
  표에 없는 하위 코드는 위 코드 이름을 물려받는데, 검수에서 다른 병이거나 안내가 달라진다고 본 코드(no_inherit, 82개)는
  물려받지 않는다 (docs/references/쉬운병명_상속_검수표_2026-12-11.md, 쉬운병명_추가_검수표_2026-12-14.md).
- 공식 병명: 건강보험심사평가원 상병마스터의 대표 병명 (kcd_master.load_master).
- known: 코드가 코드표에 그대로 있으면 True. 없으면 False (위 코드로 찾은 공식 병명은 그래도 준다: S8000 → S800 무릎의 타박상).
  공식 병명을 가져온 코드(official_name_code)도 함께 줘서, 화면이 위 분류의 이름이라고 밝힐 수 있게 한다.
  코드표를 못 읽었으면 None (아는지 모름).

이 모듈은 import할 때 설정(config)이나 DB를 부르지 않는다 (병명 후보 스크립트와 DB 없는 테스트가 그대로 쓴다).
응답 DTO(app.dtos.diagnosis_codes)도 pydantic만 쓴다.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Container
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.dtos.diagnosis_codes import DiagnosisCodeResponse
from app.services.kcd_master import find_name, load_master, normalize_code, parent_codes

logger = logging.getLogger(__name__)

EASY_NAMES_PATH = Path(__file__).resolve().parents[1] / "data" / "kcd_easy_names.json"  # app/data/kcd_easy_names.json


@dataclass(frozen=True)
class DiagnosisCodeName:
    code: str  # 다듬은 코드 (대문자, 영문·숫자만)
    easy_name: str | None
    official_name: str | None
    official_name_code: (
        str | None
    )  # 공식 병명을 가져온 코드. 코드표에 그대로 있으면 code와 같고, 위 코드에서 찾았으면 그 코드
    known: bool | None


@cache
def load_easy_names() -> dict[str, str]:
    """{코드: 쉬운 병명}. 파일이 없거나 깨졌으면 경고 한 줄 + 빈 dict. 빈 이름·글자가 아닌 값은 뺀다.

    load_master와 같은 약속: 돌려준 dict는 모든 요청이 함께 쓰니 고치지 않는다. 읽기에 실패한 빈 표도
    워커가 다시 뜰 때까지 그대로 기억한다 (파일은 이미지에 함께 들어간다).
    """
    path = EASY_NAMES_PATH  # 함수 안에서 읽어야 테스트가 경로를 바꿀 수 있다
    try:
        names = json.loads(path.read_text(encoding="utf-8"))["names"]
        items = names.items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("쉬운 병명 표를 읽지 못했어요(%s, %s). 쉬운 병명 없이 진행해요.", type(e).__name__, path)
        return {}
    return {code: name.strip() for code, name in items if isinstance(name, str) and name.strip()}


@cache
def load_no_inherit_codes() -> frozenset[str] | None:
    """위 코드의 쉬운 병명을 물려받지 않는 코드. 목록을 못 읽으면 None (그러면 물려받기를 아예 하지 않는다)."""
    path = EASY_NAMES_PATH
    try:
        codes = json.loads(path.read_text(encoding="utf-8"))["no_inherit"]
        if not isinstance(codes, list) or not all(isinstance(c, str) for c in codes):
            raise TypeError("no_inherit는 코드 문자열 목록이어야 해요")
    except (OSError, ValueError, KeyError, TypeError) as e:
        logger.warning(
            "물려받지 않는 코드 목록을 읽지 못했어요(%s, %s). 위 코드 병명을 쓰지 않아요.", type(e).__name__, path
        )
        return None
    return frozenset(codes)


def easy_name_of(code: str) -> str | None:
    """다듬은 코드 → 쉬운 병명. 그대로 없으면 코드 모양일 때만 긴 앞자리부터 3자리까지 찾는다 (J069 → J06).

    no_inherit 코드와 그 아래 코드는 물려받지 않는다 (J051 급성 후두개염이 J05 '크룹'을 받지 않게, J0510도 마찬가지).
    """
    names = load_easy_names()
    if name := names.get(code):
        return name
    blocked = load_no_inherit_codes()
    if blocked is None:  # 목록을 못 읽었으면 막을 코드를 모르니 물려받지 않는다
        return None
    key = inherited_key(code, names, blocked)
    return names[key] if key else None


def inherited_key(code: str, table: Container[str], blocked: Container[str]) -> str | None:
    """다듬은 코드 → table에 있는 키: 코드 자기 줄, 없으면 가장 가까운 위 코드 (J0690 → J069 → J06).

    올라가다 no_inherit 코드를 만나면 멈춘다. 쉬운 병명과 질병관리청 문서 연결(kdca_doc_map)이 같은 규칙을 쓴다.
    """
    if code in table:
        return code
    if code in blocked:
        return None
    for parent in parent_codes(code):
        if parent in table:
            return parent
        if parent in blocked:
            return None
    return None


def inherit_blocked(code: str) -> bool:
    """코드나 그 위 코드가 no_inherit인지 (다듬기 전 문자열도 받는다). 목록을 못 읽으면 False.

    챗봇이 이런 코드의 처방에서 병명 글자로 위 코드 문서를 다시 찾지 않게 쓴다.
    """
    blocked = load_no_inherit_codes()
    if not blocked:
        return False
    c = normalize_code(code)
    return c in blocked or any(p in blocked for p in parent_codes(c))


def diagnosis_code_names(diagnosis_extracted: str | None) -> list[DiagnosisCodeName]:
    """'J00,H669' → 코드마다 병명. 쉼표로만 나누고(가이드와 같음), 처음 나온 순서로 중복을 뺀다.

    모양이 낯선 코드도 버리지 않고 known=False로 둔다 (사용자가 보고 고칠 수 있게).
    """
    codes = dict.fromkeys(c for part in (diagnosis_extracted or "").split(",") if (c := normalize_code(part)))
    table = load_master()  # 부를 때마다 이름으로 찾는다 (테스트가 이 이름을 바꿔 코드표가 없는 경우를 본다)
    out = []
    for code in codes:
        if not table:
            known, name_from = None, None
        else:
            entry, name_from = find_name(code, table)
            known = entry is not None
        out.append(
            DiagnosisCodeName(
                code=code,
                easy_name=easy_name_of(code),
                official_name=table[name_from].name_ko if name_from else None,
                official_name_code=name_from,
                known=known,
            )
        )
    return out


def diagnosis_codes_response(diagnosis_extracted: str | None) -> list[DiagnosisCodeResponse]:
    """처방 응답(5번 등록·6번 상세·7번 확정)의 diagnosis_codes 칸. 코드가 없으면 []."""
    return [DiagnosisCodeResponse.model_validate(n) for n in diagnosis_code_names(diagnosis_extracted)]
