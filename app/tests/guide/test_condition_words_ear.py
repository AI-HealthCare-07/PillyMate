"""'귀' 한 글자 낱말: '사마귀'·'귀지'·'기저귀'처럼 '귀'가 든 다른 말이 중이염 조건(otitis)을 켜지 않는지.

otitis는 중이염·부비동염 템플릿의 중이염 전용 문장('귀 안에 물이 남을 수 있어요' 등)을 고른다.
낱말 목록은 상병마스터 공식 병명에서 '귀'가 든 말을 모두 보고 정했다 (검수표: 쉬운병명_추가_검수표_2026-12-14.md '남은 일').
"""

import csv
from functools import cache
from pathlib import Path

import pytest

from app.services.guide.generator import EAR_LOOKALIKE_WORDS, conditions_of, merge_home_care_templates

KCD_MASTER = Path(__file__).resolve().parents[2] / "data" / "kcd_master.csv"


@cache
def kcd_official_names() -> list[str]:
    with KCD_MASTER.open(encoding="utf-8") as f:
        return [row["name_ko"] for row in csv.DictReader(f)]


@pytest.mark.parametrize(
    "name",
    [
        "사마귀",
        "귀지",
        "기저귀 피부염",
        "물사마귀",
        "귀지떡",
        "귀두염",
        "재귀열",
        "귀밑샘염",
        "귀먹음",
        "과민대장증후군, 방귀",
    ],
)
def test_lookalike_words_are_not_otitis(name):
    assert "otitis" not in conditions_of({"diagnosis_user_input": name})


@pytest.mark.parametrize(
    "text", ["귀찮아요", "귀가 후 열이 나요", "귀가후 열이 나요", "귀가 후에 열이 나요", "귀가했어요"]
)
def test_ear_lookalike_not_otitis(text):
    assert "otitis" not in conditions_of({"diagnosis_user_input": text})


@pytest.mark.parametrize(
    "name",
    [
        "중이염",
        "귀 통증",
        "귀가 아파요",
        "귀 아픔",
        # '귀가 후' 뒤에 한글이 이어지면 귀 증상이다 (#240 리뷰)
        "귀가 후끈거려요",
        "귀가 후끈거리고 아파요",
        "귀가 후벼 파듯 아파요",
        "사마귀, 중이염",
        "기저귀 피부염, 귀 통증",
        # 띄어쓰기를 지운 뒤 낱말을 지우면 앞뒤 글자와 붙어 '재귀'·'사귀'·'귀두'·'귀지'가 되던 글 (최종 diff 검토)
        "현재 귀 통증",
        "설사 귀 통증",
        "귀 두쪽 아파요",
        "귀 지끈거려요",
        "중이염, 방귀",
    ],
)
def test_real_ear_words_stay_otitis(name):
    assert "otitis" in conditions_of({"diagnosis_user_input": name})


@pytest.mark.parametrize("extra", ["사마귀", "귀지", "기저귀 피부염"])
def test_wart_text_does_not_add_otitis_sentences_to_sinusitis(extra):
    base = {"diagnosis_extracted": "J01", "diagnosis_user_input": "부비동염"}
    with_extra = {**base, "diagnosis_user_input": f"부비동염, {extra}"}
    assert merge_home_care_templates(["otitis_sinusitis"], with_extra) == merge_home_care_templates(
        ["otitis_sinusitis"], base
    )


def test_kcd_names_with_lookalikes_do_not_turn_on_otitis():
    # 상병마스터 공식 병명 중 EAR_LOOKALIKE_WORDS만 든 이름(중이염 아님)은 otitis를 켜지 않는다. 목록 하나하나 대신 전수로
    names = [
        n
        for n in kcd_official_names()
        if any(w in n.replace(" ", "") for w in EAR_LOOKALIKE_WORDS) and "중이염" not in n
    ]
    assert names and all("otitis" not in conditions_of({"diagnosis_user_input": n}) for n in names)


@pytest.mark.parametrize(
    ("code", "name", "chronic"),
    [
        ("J01", None, False),
        (None, "급성 부비동염", False),
        ("J32", None, True),
        (None, "만성 부비동염", True),
        (None, "만성 중이염, 급성 부비동염", False),
        (None, "축농증", False),
        (None, "만성 축농증", True),
    ],
)
def test_chronic_sinus_sentences(code, name, chronic):
    rx = {"diagnosis_extracted": code, "diagnosis_user_input": name}
    tpl = merge_home_care_templates(["otitis_sinusitis"], rx)
    ids = {i["id"] for s in tpl["sections"] for i in s["items"]}
    assert ("sinus.saline" in ids) is chronic
    assert ("sinus.course.chronic" in ids) is chronic
    assert "sinus.course.recheck" in ids
