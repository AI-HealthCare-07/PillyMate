"""처방 질병분류기호(diagnosis_extracted) → 코드마다 쉬운 병명·공식 병명.

- 쉬운 병명: 우리가 붙인 이름 (app/data/kcd_easy_names.json, 45개. 프론트 diseaseCodes.js에서 옮김). 확인 화면 병명 칸에
  미리 채우는 이름이다. 없으면 None (짐작하지 않는다).
- 공식 병명: 건강보험심사평가원 상병마스터의 대표 병명 (kcd_master.load_master).
- known: 코드가 코드표에 그대로 있으면 True. 없으면 False (위 코드로 찾은 공식 병명은 그래도 준다: S8000 → S800 무릎의 타박상).
  코드표를 못 읽었으면 None (아는지 모름).

이 모듈은 import할 때 설정(config)이나 DB를 부르지 않는다 (병명 후보 스크립트와 DB 없는 테스트가 그대로 쓴다).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.services.kcd_master import find_name, load_master, normalize_code, parent_codes

logger = logging.getLogger(__name__)

EASY_NAMES_PATH = Path(__file__).resolve().parents[1] / "data" / "kcd_easy_names.json"  # app/data/kcd_easy_names.json


@dataclass(frozen=True)
class DiagnosisCodeName:
    code: str  # 다듬은 코드 (대문자, 영문·숫자만)
    easy_name: str | None
    official_name: str | None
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


def easy_name_of(code: str) -> str | None:
    """다듬은 코드 → 쉬운 병명. 그대로 없으면 코드 모양일 때만 긴 앞자리부터 3자리까지 찾는다 (J069 → J06)."""
    names = load_easy_names()
    if name := names.get(code):
        return name
    return next((names[parent] for parent in parent_codes(code) if parent in names), None)


def diagnosis_code_names(diagnosis_extracted: str | None) -> list[DiagnosisCodeName]:
    """'J00,H669' → 코드마다 병명. 쉼표로만 나누고(가이드와 같음), 처음 나온 순서로 중복을 뺀다.

    모양이 낯선 코드도 버리지 않고 known=False로 둔다 (사용자가 보고 고칠 수 있게).
    """
    codes = dict.fromkeys(c for part in (diagnosis_extracted or "").split(",") if (c := normalize_code(part)))
    table = load_master()  # 부를 때마다 이름으로 찾는다 (테스트가 이 이름을 바꿔 코드표가 없는 경우를 본다)
    out = []
    for code in codes:
        if not table:
            known, official_name = None, None
        else:
            entry, name_from = find_name(code, table)
            known = entry is not None
            official_name = table[name_from].name_ko if name_from else None
        out.append(DiagnosisCodeName(code, easy_name_of(code), official_name, known))
    return out
