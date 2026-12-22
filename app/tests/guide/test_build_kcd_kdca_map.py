"""질병관리청 문서 연결 판정 초안 — scripts/rag/build_kcd_kdca_map.py

심평원·질병관리청 API는 부르지 않는다. 문서 본문은 원문 모양({title, sections})을 흉내 낸 가짜를 넣는다.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.services.guide.kdca_doc_map import load_map

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("build_kcd_kdca_map", ROOT / "scripts/rag/build_kcd_kdca_map.py")
b = importlib.util.module_from_spec(spec)
sys.modules["build_kcd_kdca_map"] = b
spec.loader.exec_module(b)

HOME = "물을 자주 마시게 하고 집에서 충분히 쉬게 해 주세요."


KID = "어린이도 걸릴 수 있습니다."  # ② 아이 언급 (나이 근거). ②가 아닌 단계를 보는 테스트에 넣는다


def body(title: str, **sections: str) -> dict:
    return {"title": title, "sections": [{"name": k.replace("_", " "), "text": v} for k, v in sections.items()]}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("수두와 대상포진", (["수두", "대상포진"], "", "")),
        ("크루프(후두염)", (["크루프"], "후두염", "")),
        ("폐렴(소아)", (["폐렴"], "", "소아")),
        ("기침(성인)", (["기침"], "", "성인")),
        ("다래끼와 콩다래끼", (["다래끼", "콩다래끼"], "", "")),
        ("소아 발열 대처법", (["소아 발열 대처법"], "", "")),
    ],
)
def test_split_title(title, expected):
    assert b.split_title(title) == expected


@pytest.mark.parametrize(
    ("word", "text", "expected"),
    [
        ("수두", "수두와 대상포진", True),
        ("수두", "수두증", False),  # 다른 병
        ("기관지염", "세기관지염", False),  # 다른 병
        ("기관지염", "만성기관지염", True),  # 급성·만성은 따로 본다
        ("중이염", "중이염은 귀 안쪽의 염증입니다.", True),
        ("발열", "소아 발열 대처법", True),
    ],
)
def test_standalone(word, text, expected):
    assert b.standalone(word, text) is expected


def test_broader_doc_reads_only_that_disease_and_skips_longer_name():
    """수두 → 「수두증(소아)」은 다른 병, 「수두와 대상포진」은 수두 문장만."""
    bodies = {
        "6305": body("수두증(소아)", 요약문="수두증은 뇌척수액이 고이는 병입니다.", 자가_관리=HOME),
        "6679": body(
            "수두와 대상포진",
            요약문="수두는 어린이에게 흔한 감염 질환입니다.",
            자가_관리="수두는 모든 발진이 딱지로 아물 때까지 외출을 삼가야 합니다.\n대상포진은 통증이 심하면 쉬어야 합니다.",
        ),
    }
    d = b.judge("B01", "수두", "수두", [(6305, "수두증(소아)"), (6679, "수두와 대상포진")], bodies)

    assert d.entry == {
        "code": "B01",
        "docs": [{"sn": 6679}],
        "focus": {"include": ["수두"], "exclude": ["대상포진"]},
        "match": "broader",
        "status": "todo",
    }
    assert d.chosen.lines == ["수두는 모든 발진이 딱지로 아물 때까지 외출을 삼가야 합니다."]
    assert "수두증" in next(r for r in d.reviews if r.sn == 6305).reject


def test_child_doc_wins_and_adult_doc_is_rejected():
    bodies = {
        "5249": body("폐렴(성인)", 자가_관리=HOME),
        "5474": body("폐렴(소아)", 자가_관리=HOME),
    }
    d = b.judge("J18", "폐렴", "상세불명 병원체의 폐렴", [(5249, "폐렴(성인)"), (5474, "폐렴(소아)")], bodies)

    assert (d.entry["match"], d.entry["docs"]) == ("exact", [{"sn": 5474}])
    assert "성인" in next(r for r in d.reviews if r.sn == 5249).reject


def test_child_doc_beats_general_doc_of_same_disease():
    bodies = {"1": body("폐렴", 자가_관리=HOME), "2": body("폐렴(소아)", 자가_관리=HOME)}
    d = b.judge("J18", "폐렴", "폐렴", [(1, "폐렴"), (2, "폐렴(소아)")], bodies)

    assert d.entry["docs"] == [{"sn": 2}]
    assert "소아 문서가 따로 있어요" in next(r for r in d.reviews if r.sn == 1).reject


def test_name_only_in_title_parenthesis_with_age_sentence_is_conditional():
    """급성 후두염 → 「크루프(후두염)」: 원문 '6개월~6세 어린이에게 주로 발생' → 만 6세 이하만."""
    summary = "크루프는 개 짖는 듯한 기침이 특징인 급성 호흡기 질환으로, 6개월~6세 어린이에게 주로 발생합니다."
    bodies = {"5727": body("크루프(후두염)", 요약문=summary, 자가_관리=HOME)}
    d = b.judge("J04", "급성 후두염", "급성 후두염 및 기관염", [(5727, "크루프(후두염)")], bodies)

    assert d.entry["match"] == "conditional"
    assert d.entry["docs"] == [{"sn": 5727, "when": {"max_age_years": 6}}]
    assert any(c.evidence == f"요약문: {summary}" for c in d.chosen.checks)


def test_age_sentence_is_ignored_when_name_is_the_title():
    """병명이 제목 그 자체면 나이 문장이 있어도 그 병 문서다 (크룹 진단이면 나이와 관계없이 쓴다)."""
    bodies = {"1": body("크루프", 요약문="6개월~6세 어린이에게 주로 발생합니다.", 자가_관리=HOME)}
    d = b.judge("J05", "크루프", "크루프", [(1, "크루프")], bodies)

    assert (d.entry["match"], d.entry["docs"]) == ("exact", [{"sn": 1}])


def test_doc_without_child_mention_and_no_child_patients_is_rejected(monkeypatch):
    """아이 언급도 없고 소아 다빈도 순위표에 0~9세 환자도 없으면 나이 근거가 없어 쓰지 않는다."""
    monkeypatch.setattr(b, "child_patients", lambda code: None)
    bodies = {"5716": body("잇몸병(치주질환)", 자가_관리=HOME)}
    d = b.judge("K05", "", "치은염 및 치주질환", [(5716, "잇몸병(치주질환)")], bodies)

    assert d.entry == {"code": "K05", "docs": [], "match": "none", "status": "todo"}
    assert "나이 근거 없음" in d.reviews[0].reject


def test_doc_without_child_mention_goes_to_sentence_review_when_children_get_it(monkeypatch):
    """아이도 걸리는 병(뇌전증·화상 등)의 일반 문서는 버리지 않고 '문장 검토'로 넘긴다 (12-21).
    12-11에는 버렸다: 「잇몸병(치주질환)」의 성인 치주 시술 문장이 아이 보호자에게 나갈 수 있어서.
    이제 그런 문장은 사람이 나갈 문장을 보고 focus.exclude로 뺀다."""
    monkeypatch.setattr(b, "child_patients", lambda code: ("G40", 10229))
    bodies = {"5961": body("뇌전증", 개요="뇌전증은 발작이 되풀이되는 병입니다.", 자가_관리=HOME)}
    d = b.judge("G40", "뇌전증", "뇌전증", [(5961, "뇌전증")], bodies)

    assert (d.entry["match"], d.entry["docs"], d.entry["status"]) == ("exact", [{"sn": 5961}], "todo")
    assert d.chosen.checks[1].answer == "문장 검토 (아이 언급 없음)"
    assert "0~9세 10,229명" in d.chosen.checks[1].evidence


def test_doc_without_child_mention_needs_enough_child_patients(monkeypatch):
    """0~9세 환자가 몇 명뿐인 어른 병(고혈압 252명)은 '문장 검토'로도 넘기지 않는다 (#237 리뷰)."""
    bodies = {"1": body("고혈압", 개요="고혈압은 혈압이 높은 상태입니다.", 자가_관리=HOME)}

    def verdict(n: int) -> b.Draft:
        monkeypatch.setattr(b, "child_patients", lambda code: ("I10", n))
        return b.judge("I10", "고혈압", "고혈압", [(1, "고혈압")], bodies)

    few = verdict(252)
    assert few.entry["match"] == "none"
    assert "0~9세 252명으로 기준(5,000명)보다 적어요" in few.reviews[0].reject
    assert verdict(b.MIN_CHILD_PATIENTS - 1).entry["match"] == "none"
    assert verdict(b.MIN_CHILD_PATIENTS).entry["match"] == "exact"


def test_child_patients_reads_ranking_with_parent_code(tmp_path):
    csv = tmp_path / "rank.csv"
    csv.write_text("0~9세_순위,코드,병명,0~9세_환자수\n1,J20,급성 기관지염,100\n2,Z00,검사,\n", encoding="utf-8")

    assert b.child_patients("J20", csv) == ("J20", 100)
    assert b.child_patients("J209", csv) == ("J20", 100)  # 순위표에 없으면 위 코드
    assert b.child_patients("Z00", csv) is None  # 0~9세 환자 수가 비어 있으면 없음
    assert b.child_patients("K29", csv) is None


def test_doc_with_child_mention_is_kept():
    bodies = {"5265": body("다래끼와 콩다래끼", 개요="다래끼는 어린이에게 흔합니다.", 자가_관리=HOME)}
    d = b.judge("H00", "다래끼", "맥립종 및 콩다래끼", [(5265, "다래끼와 콩다래끼")], bodies)

    assert (d.entry["match"], d.entry["docs"]) == ("exact", [{"sn": 5265}])
    assert d.chosen.checks[1].answer == "예 (본문에 아이 언급)"


def test_acute_code_rejects_chronic_doc():
    bodies = {"3547": body("만성기관지염", 자가_관리=HOME)}
    d = b.judge("J20", "급성 기관지염", "급성 기관지염", [(3547, "만성기관지염")], bodies)

    assert d.entry["match"] == "none"
    assert "만성인데" in d.reviews[0].reject


def test_doc_without_lines_for_caregiver_is_rejected():
    bodies = {
        "5707": body(
            "편도염", 대상별_맞춤_정보=KID, 치료="편도 절제 수술을 고려합니다.", 자가_관리="항생제를 끝까지 복용합니다."
        )
    }
    d = b.judge("J03", "편도염", "급성 편도염", [(5707, "편도염")], bodies)

    assert d.entry["match"] == "none"
    assert "나갈 문장이 없어요" in d.reviews[0].reject


def test_name_only_in_body_is_broader():
    bodies = {
        "5806": body(
            "알레르기",
            대상별_맞춤_정보=KID,
            정의="알레르기 비염은 코의 알레르기 반응입니다.",
            자가_관리=f"{HOME}\n알레르기 비염이 있으면 집 안을 자주 환기해 주세요.",
        )
    }
    d = b.judge("J30", "알레르기 비염", "혈관운동성 및 알레르기성 비염", [(5806, "알레르기")], bodies)

    assert (d.entry["match"], d.entry["docs"]) == ("broader", [{"sn": 5806}])
    assert d.entry["focus"] == {"include": ["비염"]}  # 원문이 띄어 써도 맞는 말
    assert d.chosen.lines == ["알레르기 비염이 있으면 집 안을 자주 환기해 주세요."]
    assert d.chosen.checks[0].evidence == "정의: 알레르기 비염은 코의 알레르기 반응입니다."


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (("알레르기 비염", "혈관운동성 및 알레르기성 비염"), {"비염", "알레르기비염", "알레르기성비염"}),
        (("감기(급성 비인두염)", "급성 비인두염[감기]"), {"감기", "비인두염"}),
        (
            ("폐렴(바이러스성)", "달리 분류되지 않은 바이러스폐렴"),
            {"폐렴", "바이러스폐렴", "달리분류되지않은바이러스폐렴"},
        ),
        (("아토피 피부염",), {"피부염", "아토피피부염"}),
        (("복부 및 골반 통증",), {"복부통증", "골반통증"}),  # '복부'만 떼지 않고, '통증'만으로도 찾지 않는다
        (("눈꺼풀의 기타 염증",), {"눈꺼풀의기타염증"}),  # '염증'은 어느 병에나 붙는 머리말
        (("구역 및 구토",), {"구역", "구토"}),
        (("감기(급성 상기도 감염)",), {"감기"}),  # 괄호 너머로 잇지 않는다 ("감염"은 STOP_WORDS)
    ],
)
def test_name_words_are_head_nouns(names, expected):
    assert b.name_words(*names) == expected


def test_chronic_doc_is_not_used_for_code_without_chronic():
    """알레르기 비염(J30)에 「만성비염」을 쓰지 않는다. 공식 병명이 만성이면 쓴다(J31)."""
    bodies = {"5703": body("만성비염", 대상별_맞춤_정보=KID, 자가_관리=HOME)}

    assert (
        b.judge("J30", "알레르기 비염", "혈관운동성 및 알레르기성 비염", [(5703, "만성비염")], bodies).entry["match"]
        == "none"
    )
    assert b.judge("J31", "만성 비염", "만성 비염, 비인두염 및 인두염", [(5703, "만성비염")], bodies).entry["docs"] == [
        {"sn": 5703}
    ]


def test_title_with_other_modifier_is_other_disease():
    """접촉성 피부염(L25) → 「지루 피부염」은 '피부염'만 같은 다른 병. 본문에서 다시 찾지 않는다."""
    bodies = {"6880": body("지루 피부염", 요약문="피부염은 유아기에 흔합니다.", 자가_관리=HOME)}
    d = b.judge("L25", "접촉성 피부염", "상세불명의 접촉피부염", [(6880, "지루 피부염")], bodies)

    assert d.entry["match"] == "none"
    assert "'지루'는 병명에 없는 말" in d.reviews[0].reject


def test_title_with_other_body_part_is_other_disease():
    bodies = {"5708": body("귀의 통증 및 분비물", 원인="유아에게 많습니다.", 자가_관리=HOME)}
    d = b.judge("R10", "복통", "복부 및 골반 통증", [(5708, "귀의 통증 및 분비물")], bodies)

    assert d.entry["match"] == "none"
    assert "병명이 없어요" in d.reviews[0].reject  # '통증'만으로는 같은 병을 찾지 않는다


def test_generic_head_word_does_not_make_the_same_disease():
    # 12-11 소아 다빈도 초안: H01 '눈꺼풀의 기타 염증'이 「질염」 개요의 '염증은 …' 문장으로 같은 병이 됐다
    bodies = {"5960": body("질염", 개요="염증은 몸을 보호하는 과정입니다. 아기에게도 생길 수 있습니다.", 요약문=HOME)}
    assert b.candidates(("", "눈꺼풀의 기타 염증"), {5960: "질염"}) == []
    d = b.judge("H01", "", "눈꺼풀의 기타 염증", [(5960, "질염")], bodies)
    assert d.entry["match"] == "none"


@pytest.mark.parametrize(
    ("part", "word", "expected"),
    [
        ("소아 발열 대처법", "발열", []),
        ("급성 세균성 장염", "장염", ["세균성"]),
        ("지루 피부염", "피부염", ["지루"]),
        ("아토피 피부염", "피부염", []),
    ],
)
def test_other_words(part, word, expected):
    cover = b.words("아토피 피부염", "장염", "발열")
    assert b.other_words(part, word, cover) == expected


def test_child_mention_in_cause_list_does_not_count(monkeypatch):
    """「변비」 원인 목록의 '유아의 항문폐쇄증'은 아이 이야기가 아니다. 요약문·정의·개요 등에서만 센다."""
    monkeypatch.setattr(b, "child_patients", lambda code: None)
    bodies = {"5827": body("변비", 원인="유아의 항문폐쇄증이 원인일 수 있습니다.", 자가_관리=HOME)}
    d = b.judge("K590", "변비", "변비", [(5827, "변비")], bodies)

    assert d.entry["match"] == "none"
    assert "아이 언급이 없어요" in d.reviews[0].reject


def test_body_hit_needs_a_sentence_about_that_disease():
    """본문에서 찾을 때는 그 병명으로 시작하는 문장이 있어야 한다. 지나가는 언급('…로 피부염이 생깁니다')은 세지 않는다."""
    passing = body(
        "아토피피부염", 정의="아토피피부염은 가려움이 심한 병으로, 긁으면 피부염이 심해집니다.", 자가_관리=HOME
    )
    defining = body(
        "비부비동염",
        대상별_맞춤_정보=KID,
        정의="부비동염은 부비동 점막의 염증입니다.",
        자가_관리="부비동염이 있으면 코를 세게 풀지 않게 해 주세요.",
    )

    assert (
        b.judge("L25", "접촉성 피부염", "상세불명의 접촉피부염", [(1, "아토피피부염")], {"1": passing}).entry["match"]
        == "none"
    )
    d = b.judge("J32", "만성 부비동염", "만성 부비동염", [(1101, "비부비동염")], {"1101": defining})
    assert (d.entry["match"], d.entry["docs"]) == ("broader", [{"sn": 1101}])


@pytest.mark.parametrize(
    ("word", "sentence", "expected"),
    [
        ("변비", "변비는 딱딱한 변을 힘들게 보는 상태입니다.", True),
        ("알레르기비염", "알레르기 비염은 코의 알레르기 반응입니다.", True),
        ("인플루엔자", "인플루엔자, 폐렴알균 백신 접종도 권장됩니다.", False),
        ("알레르기비염", "알레르기 비염, 알레르기 결막염, 천식 등과 함께 나타납니다.", False),
        ("변비", "변비를 치료하지 않으면 길어집니다.", False),
    ],
)
def test_defines(word, sentence, expected):
    assert b.defines(word, sentence) is expected


def test_body_candidates_find_doc_that_defines_the_disease():
    """제목에 '변비'가 없어도 '변비는 …'으로 설명하는 「대변 이상」을 후보로 찾는다. 지나가는 언급은 세지 않는다."""
    bodies = {
        "5722": body("대변 이상", 개요="변비는 대변을 보기 힘든 상태를 말합니다."),
        "9": body("복통", 개요="복통은 변비 때문에 생기기도 합니다."),
        "5827": body("변비", 개요="변비는 배변이 힘든 상태입니다."),
    }

    assert b.body_candidates(("변비",), bodies, skip={5827}) == [(5722, "대변 이상")]


def test_child_doc_by_summary_beats_title_doc_without_child_mention():
    """변비(K590): 「변비」(5827)는 아이 언급이 없고, 「대변 이상」(5722)은 요약문이 아기 이야기 → 소아 문서를 쓴다."""
    bodies = {
        "5827": body("변비", 요약문="변비는 나이가 들수록 자주 나타납니다.", 자가_관리=HOME),
        "5722": body(
            "대변 이상",
            요약문="아기의 대변은 나이에 따라 다릅니다.\n변비는 딱딱한 변을 힘들게 보는 상태입니다.",
            자가_관리="변비가 있으면 물과 섬유질을 충분히 먹게 해 주세요.",
        ),
    }
    d = b.judge("K590", "변비", "변비", [(5827, "변비"), (5722, "대변 이상")], bodies)

    assert d.entry == {
        "code": "K590",
        "docs": [{"sn": 5722}],
        "focus": {"include": ["변비"]},
        "match": "broader",
        "status": "todo",
    }
    assert "소아 문서가 따로 있어요" in next(r for r in d.reviews if r.sn == 5827).reject


@pytest.mark.parametrize(
    ("word", "expected"), [("노인", "은"), ("지루", "는"), ("기저귀피부염", "은"), ("「만성비염」", "은")]
)
def test_eun(word, expected):
    assert b.eun(word) == expected


def test_missing_body_is_rejected_not_guessed():
    d = b.judge("J00", "감기", "급성 비인두염[감기]", [(5423, "감기")], {})

    assert d.entry["match"] == "none"
    assert d.reviews[0].reject == "본문을 받지 못했어요"


def test_todo_rows_are_added_but_never_used(tmp_path):
    path = tmp_path / "map.json"
    path.write_text(
        '{\n  "_doc": "x",\n  "entries": [\n'
        '    {"code": "J00", "docs": [{"sn": 5423}], "match": "exact", "status": "done"}\n  ]\n}\n',
        encoding="utf-8",
    )
    bodies = {"5423": body("감기", 자가_관리=HOME)}
    drafts = [
        b.judge("J00", "감기", "급성 비인두염[감기]", [(9, "감기")], {}),  # 이미 있는 코드: 그대로 둔다
        b.judge("J09", "감기", "감기", [(5423, "감기")], bodies),
    ]

    assert b.add_todo_rows(drafts, path) == ["J09"]
    assert b.add_todo_rows(drafts, path) == []  # 두 번 돌려도 같은 줄을 또 넣지 않는다
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    assert entries[0] == {"code": "J00", "docs": [{"sn": 5423}], "match": "exact", "status": "done"}
    assert entries[1]["status"] == "todo"
    assert path.read_text(encoding="utf-8").splitlines()[4].startswith('    {"code": "J09"')
    assert set(load_map.__wrapped__(path)) == {"J00"}  # 가이드·챗봇은 done만 본다


def test_rewriting_real_map_keeps_bytes(tmp_path):
    path = tmp_path / "map.json"
    path.write_text(b.MAP_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    b.write_map(json.loads(path.read_text(encoding="utf-8"))["entries"], path)

    assert path.read_text(encoding="utf-8") == b.MAP_PATH.read_text(encoding="utf-8")


def test_official_name_from_master():
    assert b.official_name("J00") == "급성 비인두염[감기]"


def test_official_name_uses_parent_code_not_in_master():
    """상병마스터에 없는 하위 코드는 위 코드 이름을 쓴다 (전에는 심평원 질병정보 API에 물었다)."""
    assert b.official_name("S8000") == "무릎의 타박상"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("J00", ("급성 비인두염[감기]", "J00")),  # 자기 코드 이름
        ("S8000", ("무릎의 타박상", "S800")),  # 위 코드 이름을 빌려 옴
        ("ZZ00", (None, None)),  # 자기 코드도 위 코드도 상병마스터에 없음
    ],
)
def test_official_name_with_source(code, expected):
    assert b.official_name_with_source(code) == expected


def _draft(code: str, official: str | None, name_from: str | None) -> "b.Draft":
    return b.Draft(
        code=code,
        easy="",
        official=official,
        entry={"match": "none", "docs": []},
        chosen=None,
        reviews=[],
        name_from=name_from,
    )


def test_sheet_tags_a_name_borrowed_from_the_parent_code():
    """위 코드 이름을 쓴 코드만 제목에 '(S800 이름)'을 붙인다. 출처가 없으면(None·빈 문자열) 붙이지 않는다 (#178 리뷰)."""
    drafts = [
        _draft("J00", "급성 비인두염[감기]", "J00"),
        _draft("S8000", "무릎의 타박상", "S800"),
        _draft("ZZ00", None, None),
        _draft("ZZ01", None, ""),
        _draft("J01", "급성 부비동염", None),  # 출처를 모르는 옛 초안: 꼬리표 없이 예전 모양
    ]
    heads = [line for line in b.sheet(drafts).splitlines() if line.startswith("## ")]
    assert heads == [
        "## J00 급성 비인두염[감기] — 쉬운 병명 ''",
        "## S8000 무릎의 타박상 (S800 이름) — 쉬운 병명 ''",
        "## ZZ00 (상병마스터 병명 없음) — 쉬운 병명 ''",
        "## ZZ01 (상병마스터 병명 없음) — 쉬운 병명 ''",
        "## J01 급성 부비동염 — 쉬운 병명 ''",
    ]


def test_no_hira_api_left():
    for name in ("hira_name", "parse_hira", "NAME_LOOKUP", "config"):
        assert not hasattr(b, name), name
    assert callable(b.codes_from_table)  # 기본 대상(쉬운 병명 표)은 남긴다


def test_candidates_use_easy_and_official_names():
    docs = {5423: "감기", 7001: "비인두암"}
    assert b.candidates(("감기(급성 비인두염)", "급성 비인두염[감기]"), docs) == [(5423, "감기")]


def test_main_runs_without_hira_key(monkeypatch, tmp_path):
    """심평원 API 키가 없어도 상병마스터 병명으로 시트를 쓴다 (전에는 쓰지 않는 키 확인에서 멈췄다)."""
    from app.core import config

    def fake_bodies(_client, sns, cache):
        cache.update({str(sn): body("감기", 요약문=f"감기는 코와 목에 생기는 병이에요. {KID}") for sn in sns})
        return cache

    monkeypatch.setattr(config, "HIRA_DISEASE_API_KEY", "")
    monkeypatch.setattr(b, "kdca_documents", lambda _client: {5423: "감기"})
    monkeypatch.setattr(b, "fetch_bodies", fake_bodies)
    out = tmp_path / "sheet.md"
    monkeypatch.setattr(sys, "argv", ["build_kcd_kdca_map.py", "--codes", "J00,S8000,ZZ00", "--out", str(out)])

    b.main()

    # 제목 줄 전체로 본다: J00·ZZ00에는 꼬리표가 없고, S8000만 위 코드(S800) 이름이라고 적는다 (#178 리뷰)
    heads = [line for line in out.read_text(encoding="utf-8").splitlines() if line.startswith("## ")]
    assert heads == [
        "## J00 급성 비인두염[감기] — 쉬운 병명 '감기(급성 비인두염)'",
        "## S8000 무릎의 타박상 (S800 이름) — 쉬운 병명 ''",
        "## ZZ00 (상병마스터 병명 없음) — 쉬운 병명 ''",
    ]


@pytest.mark.parametrize(
    ("sentence", "child"),
    [
        ("아이가 열이 나요.", True),
        ("아이들은 잘 넘어져요.", True),
        ("어린아이에게 흔해요.", True),
        ("청소년기에 많이 생겨요.", True),  # 서비스 대상이 만 19세 미만 (#165 리뷰)
        ("사춘기에 시작되는 경우가 많아요.", True),
        ("차가운 아이스크림을 먹을 때 시려요.", False),  # 「시린이」: 아이 언급이 아니다
        ("아이젠멩거 증후군이 생길 수 있어요.", False),
        ("아이디어", False),
        ("아이콘을 누르세요.", False),
        ("아이였을 때 앓았다.", True),
        ("아이일 경우 병원에 가요.", True),
        ("아기용 로션을 발라요.", True),
        ("우리아이가 열이 나요.", True),
        ("산모와 아기 모두 건강해요.", True),  # 문맥으로만 가릴 수 있어 시트에서 사람이 본다
    ],
)
def test_child_word_counts_only_whole_words(sentence: str, child: bool):
    assert bool(b.CHILD_WORD.search(sentence)) is child


# ── 붙여 쓴 공식 병명 ('보통여드름'·'칸디다구내염'·'급성 아토피결막염') ──────────────
# 공식 병명은 꾸밈말을 붙여 써서 국가건강정보포털 제목과 낱말이 맞지 않았다 (12-16: L700·B370·H101 후보 0개)


@pytest.mark.parametrize(
    ("token", "part", "expected"),
    [
        ("보통여드름", "여드름", "여드름"),  # 제목이 병명 끝 그대로
        ("칸디다구내염", "구내염", "구내염"),
        ("아토피결막염", "알레르기결막염", "결막염"),  # 둘 다 꾸밈말: 세 글자부터
        ("아토피결막염", "유행각결막염", "결막염"),  # 머리말은 같다 (다른 병인지는 ①이 본다)
        ("결막염", "각막염", None),  # '막염'은 머리말이 아니다
        ("수두증", "수두", None),  # 끝이 다르다
        ("감기", "감기", None),  # 같은 낱말은 원래 규칙이 본다
        ("급여드름", "여드름", None),  # 꾸밈말이 한 글자
        ("철결핍빈혈", "빈혈", "빈혈"),  # 제목 전체면 두 글자도 된다
        ("알코올위염", "위염", "위염"),
        ("치관주위염", "위염", None),  # '주위'의 염증이다 (#237 리뷰)
        ("관절주위염", "위염", None),
    ],
)
def test_compound_head(token, part, expected):
    assert b.compound_head(token, part) == expected


@pytest.mark.parametrize("name", ["치아의 박리(완전탈구)", "손가락의 다발탈구", "목의 다발탈구"])
def test_two_letter_piece_of_a_joined_title_is_not_a_head(name):
    """'및'으로 나눈 두 글자 조각은 머리말이 아니다: 손가락·목·치아 탈구는 고관절 문서와 다른 병이다 (#237 리뷰)."""
    title = "발달성 고관절 이형성증 및 탈구"
    bodies = {"1": body(title, 요약문="영아에게 생기는 고관절 탈구입니다.", 자가_관리=HOME)}

    assert b.candidates((name, None), {1: title}) == []
    assert b.judge("S632", "", name, [(1, title)], bodies).entry["match"] == "none"


def test_compound_tokens_drop_acute_and_spaced_words():
    assert b.compound_tokens("급성 아토피결막염", "보통여드름", "감기") == {"아토피결막염", "보통여드름"}


def test_candidates_find_doc_by_compound_head():
    docs = {6969: "여드름", 5485: "구내염", 5266: "알레르기결막염", 5270: "유행각결막염", 5423: "감기"}
    assert b.candidates(("", "보통여드름"), docs) == [(6969, "여드름")]
    assert b.candidates(("", "칸디다구내염"), docs) == [(5485, "구내염")]
    assert {sn for sn, _ in b.candidates(("", "급성 아토피결막염"), docs)} == {5266, 5270}


def test_compound_name_uses_whole_doc_when_title_is_the_head():
    """보통여드름 → 「여드름」: 원문이 '보통'을 종류로 들지 않으니 여드름 전체 문서 (부사 '보통 …'은 종류가 아니다)."""
    bodies = {"6969": body("여드름", 요약문="청소년기에 가장 흔합니다. 보통 사춘기에 시작됩니다.", 자가_관리=HOME)}
    d = b.judge("L700", "", "보통여드름", [(6969, "여드름")], bodies)

    assert d.entry == {"code": "L700", "docs": [{"sn": 6969}], "match": "exact", "status": "todo"}
    assert "끝 낱말 '여드름'" in d.chosen.checks[0].evidence


def test_compound_name_listed_as_a_kind_reads_only_that_kind():
    """칸디다구내염 → 「구내염」: 요약문이 '구강 칸디다증'을 종류로 든다. 넓은 문서라 칸디다 문장만."""
    bodies = {
        "5485": body(
            "구내염",
            요약문="감염성 구내염은 단순포진 구내염, 구강 칸디다증이 있습니다.",
            자가_관리="칸디다증은 입안을 깨끗이 닦아 주세요.\n아프타 구내염은 자극적인 음식을 피하세요.",
            역학_및_통계=KID,
        )
    }
    d = b.judge("B370", "", "칸디다구내염", [(5485, "구내염")], bodies)

    assert d.entry == {
        "code": "B370",
        "docs": [{"sn": 5485}],
        "focus": {"include": ["칸디다"]},
        "match": "broader",
        "status": "todo",
    }
    assert "칸디다증은 입안을 깨끗이 닦아 주세요." in d.chosen.lines
    assert not any("아프타" in line for line in d.chosen.lines)


def test_compound_name_with_other_modifier_needs_the_kind_in_the_doc():
    """아토피결막염: 「알레르기결막염」은 '아토피각결막염'을 종류로 들어 통과, 「유행각결막염」은 들지 않아 다른 병."""
    bodies = {
        "5266": body("알레르기결막염", 요약문="계절성, 아토피각결막염 등 유형이 있습니다. " + KID, 자가_관리=HOME),
        "5270": body("유행각결막염", 요약문="바이러스로 생기는 눈병입니다. " + KID, 자가_관리=HOME),
    }
    d = b.judge("H101", "", "급성 아토피결막염", [(5266, "알레르기결막염"), (5270, "유행각결막염")], bodies)

    assert d.entry["docs"] == [{"sn": 5266}]
    assert d.entry["focus"] == {"include": ["아토피"]}
    assert "병명이 없어요" in next(r for r in d.reviews if r.sn == 5270).reject
