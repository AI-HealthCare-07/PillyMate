"""PR #166 리뷰(thgPwls98, 0fcb54e) 회귀 테스트. DB·외부 API 없음.

1 허가 원문이 없는 검수 약의 병용 금기 (검수 문서 금기 문장)  2 병용 금기 약사 확인 이유를 코드 이유로 묶기
4 불규칙 용언 끝맺기 ('붓어요' → '부어요')  5 이름 안의 '나잘'·'비액'을 코약으로 보지 않기
(+ 받침과 상관없이 모양이 같은 조사를 띄우던 것: '쇼크 에도')
"""

import csv
from typing import Any

import pytest

from app.services.guide import combination_notice as cn
from app.services.guide import drug_reference as dr
from app.services.guide import final_guards as fg
from app.services.guide import pharmacist_reasons as pr
from app.services.guide import sentence_guard as sg
from app.services.guide import service
from app.services.guide import taboo_notice as tn
from app.services.guide.polite_ending import polite


# ------------------------------------------------------------ 1. 검수 약의 병용 금기
def _rx(i: int, name: str, code: str, seq: str, route: str = "내복") -> dict[str, Any]:
    return {"medication_id": i, "name": name, "insurance_code": code, "item_seq": seq, "route": route}


CLARI = _rx(1, "헤리클로정250밀리그램", "643304270", "199800083")
DOMPE = _rx(2, "알보젠돔페리돈정", "652600040", "198900817")


CETI = _rx(1, "세노바액", "", "199800470")
THEO = _rx(2, "데오크레건조시럽20%", "", "")


def test_reviewed_drug_without_permit_text_alerts_both_cards_as_check():
    # 클래리트로마이신은 미리 받은 허가 원문이 없다. 검수 문서의 '함께 먹으면 안 되는 약이 많아요(돔페리돈 등)'만 근거라
    # 금기라고 하지 않고 두 카드 모두 '같이 먹여도 되는지 확인'으로 알린다 (금기 근거는 DUR 병용금기 연동 때 따로)
    assert tn.full_contraindication(CLARI) == ""
    out = cn.combinations([CLARI, DOMPE])
    assert {mid: taboo for mid, (_, taboo) in out.items()} == {1: False, 2: False}
    assert "알보젠돔페리돈정" in out[1][0][0] and "헤리클로정250밀리그램" in out[2][0][0]
    for said, _ in out.values():
        assert "금기" not in said[0].split("“")[0] and "같이 먹여도 되는지" in said[0]


def test_reviewed_plain_sentence_only_is_not_called_taboo():
    # 세티리진 검수 문서의 '테오필린, 리토나비어와 함께 먹지 않아요'는 원문 어느 칸에서 왔는지 알 수 없다
    # (원문은 일반약 '복용하는 동안 복용하지 말 것' 칸의 약동학 연구 결과): 금기라고 하지 않고 확인을 권한다
    meds = [CETI, {**THEO, "name": "데오크레건조시럽20%(테오필린)"}]
    with open("app/data/drug_permit.csv", encoding="utf-8-sig") as f:
        theo = next(r for r in csv.DictReader(f) if r["ITEM_NAME"].startswith("데오크레건조시럽"))
    meds[1].update(insurance_code=theo["EDI_CODE"], item_seq=theo["ITEM_SEQ"])
    out = cn.combinations(meds)
    assert {mid: taboo for mid, (_, taboo) in out.items()} == {1: False, 2: False}
    for said, _ in out.values():
        assert "금기" not in said[0] and "같이 먹여도 되는지" in said[0]


class _Doc:
    def __init__(self, cautions: str, method: str = "exact") -> None:
        self.doc = {"cautions": cautions}
        self.method = method

    def find(self, med):
        return self.doc, dr.Match(med["medication_id"], med.get("name", ""), self.method)


@pytest.mark.parametrize(
    ("sentence", "is_taboo"),
    [
        ("테오필린, 리토나비어와 함께 먹지 않아요.", True),
        ("함께 먹으면 안 되는 약이 많아요(돔페리돈 등) — 다른 약을 먹고 있으면 꼭 알려요.", True),
        ("다른 소염진통제와 함께 먹이지 않아요.", True),
        # 금기가 아닌 말
        ("졸릴 수 있어 진정제·졸리는 약을 함께 먹으면 알려요.", False),  # 알리기
        ("철분제와 함께 먹으면 흡수가 줄어 2시간 간격을 두어요.", False),  # 복용법
        ("열과 함께 피부에 붉은 반점이 생기면 중단해요.", False),  # 다른 약 이야기가 아님
        ("클래리트로마이신 같은 마크로라이드계 항생제에 알레르기가 있었으면 먹이지 않아요.", False),  # 알레르기
        ("이 약과 함께 경구수액 등으로 수분 보충을 계속해요.", False),
    ],
)
def test_reviewed_taboo_sentence_context(monkeypatch, sentence, is_taboo):
    monkeypatch.setattr(dr, "_default_index", lambda: _Doc(sentence))
    assert bool(cn.reviewed_contraindication(CLARI)) is is_taboo


def test_reviewed_doc_by_similar_name_is_not_used(monkeypatch):
    monkeypatch.setattr(dr, "_default_index", lambda: _Doc("돔페리돈과 함께 먹지 않아요.", method="fuzzy"))
    assert cn.reviewed_contraindication(CLARI) == []


def test_reviewed_eat_sentence_skips_external_partner():
    sentences = ["테오필린, 리토나비어와 함께 먹지 않아요."]
    assert cn.find_reviewed(sentences, {"테오필린"}, "ORAL")[1] == cn.ASK
    assert cn.find_reviewed(sentences, {"테오필린"}, "EXTERNAL") is None
    assert cn.find_reviewed(sentences, {"테오필"}, "ORAL") is None  # 이름이 다른 낱말 안에 든 것은 아니다


def test_permit_text_comes_first(monkeypatch):
    # 허가 원문이 있으면 검수 문서는 보지 않는다 (원문 결과 109쌍이 그대로)
    monkeypatch.setattr(tn, "full_contraindication", lambda med: "1) 이 약에 과민반응 환자")
    called = []
    monkeypatch.setattr(cn, "reviewed_contraindication", lambda med: called.append(med) or [])
    assert cn.combination_cautions([CLARI, DOMPE]) == {}
    assert called == []


# ------------------------------------------------------------ 2. 병용 금기 약사 확인 이유
def _final(*parts: str) -> str:
    guide = {"medications": [{"pharmacist_check": {"needed": True, "reason": service._merge_reasons(list(parts))}}]}
    return service.finalize_pharmacist_reasons(guide)["medications"][0]["pharmacist_check"]["reason"]


CEF = "세팔로스포린 알레르기: 성분 정보에 금기로 적혀 있어요"
EGG = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."


def test_combination_reason_is_code_finding():
    item = pr.classify(cn.REASON)
    assert (item.kind, item.status, item.detail) == ("combination", pr.CONFIRMED, "함께 처방된 약 금기")


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        (
            (CEF, service.AS_NEEDED_LIMIT_REASON, cn.REASON),
            "관련 금기·주의 정보: 세팔로스포린 알레르기(금기), 함께 처방된 약 금기 / 확인 필요: 먹이는 간격·하루 최대 횟수",
        ),
        (
            ("식약처 DUR 12세 미만 연령 금기예요", service.AS_NEEDED_LIMIT_REASON, cn.REASON),
            "관련 금기·주의 정보: 12세 미만 연령 금기(DUR), 함께 처방된 약 금기 / 확인 필요: 먹이는 간격·하루 최대 횟수",
        ),
    ],
)
def test_combination_reason_kept_in_group(parts, expected):
    assert _final(*parts) == expected


def test_combination_reason_uses_short_form_when_long():
    reason = _final(
        CEF, EGG, "천식: 식약처 허가정보에 금기·주의로 적혀 있어요", service.AS_NEEDED_LIMIT_REASON, cn.REASON
    )
    assert "병용 금기" in reason and len(reason) <= pr.REASON_MAX
    assert reason.startswith("관련 금기·주의 정보: ") and "확인 필요: " in reason


def test_combination_reason_alone_keeps_full_sentence():
    assert _final(cn.REASON) == cn.REASON
    assert _final(cn.REASON_CHECK) == cn.REASON_CHECK


# 44자가 넘는 LLM 질문과 병용 금기 이유가 함께 있으면, 예전에는 LLM 질문만 남고 코드가 찾은 금기가 사라졌다
LONG_ASK = (
    "이 약을 먹이는 동안 아이가 평소와 다르게 졸려 하거나 기운이 없으면 어떻게 해야 하는지 약사에게 확인해 주세요."
)


@pytest.mark.parametrize("n", [44, 52, 60, len(LONG_ASK)])
@pytest.mark.parametrize(
    ("code", "kept"),
    [
        (cn.REASON, "병용 금기"),
        (cn.REASON_DUR, "병용 금기(DUR)"),
        (cn.REASON_DUR_CONDITION, "병용 조건(DUR)"),
        (cn.REASON_CHECK, "함께 먹는 약"),
    ],
)
@pytest.mark.parametrize("llm_first", [True, False])
def test_code_reason_is_not_dropped_for_long_llm_question(n, code, kept, llm_first):
    ask = LONG_ASK[:n]
    reason = _final(ask, code) if llm_first else _final(code, ask)
    assert len(reason) <= pr.REASON_MAX
    assert code in reason or kept in reason  # 코드가 찾은 이유는 긴 문장이든 짧은 근거든 남는다


def test_long_llm_question_is_kept_with_short_code_reason_when_it_fits():
    reason = _final(LONG_ASK[:52], cn.REASON)
    assert reason == f"{pr.CONFIRMED}: 병용 금기 / {LONG_ASK[:52]}"


def test_llm_question_is_dropped_before_code_reason_when_nothing_fits():
    assert _final(LONG_ASK, cn.REASON) == cn.REASON


def test_combination_check_reason_is_needs_check_not_taboo():
    item = pr.classify(cn.REASON_CHECK)
    assert (item.kind, item.status) == ("combination", pr.NEEDS_CHECK)
    reason = _final("식약처 DUR 12세 미만 연령 금기예요", service.AS_NEEDED_LIMIT_REASON, cn.REASON_CHECK)
    assert reason.startswith("관련 금기·주의 정보: 12세 미만 연령 금기(DUR) / 확인 필요: ")
    assert "함께 처방된 약 같이 먹여도 되는지" in reason or "함께 먹는 약" in reason
    assert "병용 금기" not in reason and len(reason) <= pr.REASON_MAX


# ------------------------------------------------------------ 4. 불규칙 용언
@pytest.mark.parametrize(
    ("stem", "polite_form"),
    [
        ("물을 표시선까지 붓", "물을 표시선까지 부어요"),
        ("설명을 잘 듣", "설명을 잘 들어요"),
        ("다 낫", "다 나아요"),
        ("옆으로 눕", "옆으로 누워요"),
        ("가렵", "가려워요"),
        ("손을 씻", "손을 씻어요"),  # 규칙
        ("꼭꼭 씹", "꼭꼭 씹어요"),  # 규칙
        ("옷을 입", "옷을 입어요"),  # 규칙
        ("손으로 잡", "손으로 잡아요"),  # 규칙
        ("한 포를 뽑", "한 포를 뽑아요"),  # 규칙
        ("서로 돕", "서로 도와요"),
        ("굽", "굽도록 해요"),  # '구워요'·'굽어요' 어느 쪽인지 글자로 정할 수 없다
        ("뚜껑을 닫", "뚜껑을 닫아요"),  # 규칙
        ("얇게 바르", "얇게 발라요"),
        ("지시에 따르", "지시에 따라요"),
        ("식후에 먹이", "식후에 먹여요"),
        ("다시 먹이지 말", "다시 먹이지 마세요"),
        ("길을 걷", "길을 걷도록 해요"),  # '걸어요'·'걷어요' 어느 쪽인지 글자로 정할 수 없다
    ],
)
def test_polite_irregular(stem, polite_form):
    assert polite(stem) == polite_form


def test_keep_clauses_does_not_make_wrong_verb():
    out = sg.keep_clauses(
        "물을 표시선까지 붓고, 잘 흔들어 먹여요.", lambda s: "흔들" in s, "물을 표시선까지 붓고 흔든다."
    )
    assert out == "물을 표시선까지 부어요."


# ------------------------------------------------------------ 5. 쓰는 곳
@pytest.mark.parametrize(
    "name",
    [
        "나잘렌시럽",
        "나잘렌정",
        "유나잘탄정5/80밀리그램",
        "모아비액티브정",
        "마그비액티브정",
        "메가비액티브정",
        "투엠비액티브정",
        "비액사딘캡슐",
    ],
)
def test_oral_names_are_not_nose(name):
    assert dr.site_of(name) is None


@pytest.mark.parametrize(
    "name",
    [
        "나조넥스나잘스프레이",
        "옥시졸나잘액",
        "피로신나잘연고",
        "시너스비액(옥시메타졸린)",
        "노즈쿨점비액",
        "내추럴비강분무액",
    ],
)
def test_nose_names_stay_nose(name):
    assert dr.site_of(name) == "코"


# ------------------------------------------------------------ 조사 (#162 리뷰 예문, 최신 코드)
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("쇽으로 이어져요", "쇼크로 이어져요"),
        ("쇽이나 호흡곤란", "쇼크나 호흡곤란"),
        ("쇽에도 주의", "쇼크에도 주의"),
        ("중증 신장애로 약을 줄여요", "심한 신장 기능 이상으로 약을 줄여요"),
        ("쇽까지 갈 수 있어요", "쇼크까지 갈 수 있어요"),
        ("신장애에서는", "신장 기능 이상에서는"),
        ("쇽처럼", "쇼크처럼"),
        ("병용금기", "함께 사용 금기"),
    ],
)
def test_invariant_particles_are_not_spaced(before, after):
    assert fg.gloss(before) == after
