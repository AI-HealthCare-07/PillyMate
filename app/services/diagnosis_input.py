"""보호자가 적은 병명·고른 증상 정리 (처방 등록·확정·병명 고치기·가이드 입력·챗봇이 같이 쓴다).

- '모름'·'없음'·'잘 모르겠어요' 같은 말은 병명이 아니다. 저장하지 않고(None), 질환 템플릿·문서 검색·제목에도 쓰지 않는다.
  (이 말이 병명 칸에 들어가면 질병관리청 문서를 '모름'으로 찾거나 가이드 제목이 '모름'이 됐다.)
- 증상은 화면 버튼 값(SYMPTOM_CHOICES)만 받는다. 증상으로 병명을 짐작하지 않는다: 증상 값은 병명 칸과 따로 저장하고,
  질환 템플릿을 고르는 데 쓰지 않는다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# 병명 칸에 적혀도 병명이 아닌 말 (공백·문장부호를 뺀 모양으로 비교한다)
UNKNOWN_DIAGNOSIS_WORDS = frozenset(
    {
        "모름",
        "모르겠음",
        "모르겠어요",
        "잘모르겠어요",
        "잘모름",
        "몰라요",
        "몰라",
        "없음",
        "없어요",
        "미상",
        "미확인",
        "병명모름",
        "병명없음",
        "확인안됨",
        "해당없음",
        "-",
        "x",
        "?",
    }
)

# 화면 증상 버튼 (frontend/src/data/diagnosisChoices.js와 같은 값). 병명과 따로 여러 개 고른다.
# 질병관리청 증상 문서로 생활 안내를 붙이는 것은 '열'(발열)·'설사'·'변비'뿐이다 (guide.kdca_doc_map.SYMPTOM_DOCS).
# 나머지는 기록·관리 포인트 순서에만 쓰고, 공식 자료가 없으니 새 생활 안내 문장을 만들지 않는다.
SYMPTOM_CHOICES: tuple[str, ...] = ("열", "기침", "콧물·코막힘", "설사", "구토", "발진", "귀 아픔", "변비")

_PUNCT = re.compile(r"[\s.,!~·?]+")


def _key(text: str) -> str:
    return _PUNCT.sub("", text).lower()


def clean_diagnosis(text: str | None) -> str | None:
    """병명 칸 값 → 저장할 병명. 비었거나 '모름'·'없음' 같은 말이면 None (병명 모름)."""
    value = (text or "").strip()
    if not value:
        return None
    key = _key(value)
    if not key or key in UNKNOWN_DIAGNOSIS_WORDS or value in UNKNOWN_DIAGNOSIS_WORDS:
        return None
    return value


def clean_symptoms(values: Iterable[str] | None) -> list[str]:
    """증상 버튼 값 목록 → 버튼에 있는 값만, 버튼 순서로, 한 번씩."""
    picked = {v.strip() for v in values or [] if isinstance(v, str)}  # JSON 칸이라 글자가 아닌 값도 올 수 있다
    return [s for s in SYMPTOM_CHOICES if s in picked]
