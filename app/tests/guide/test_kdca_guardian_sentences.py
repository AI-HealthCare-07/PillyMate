"""질병관리청 원문 후보에 의료진·약 이야기나 앞뒤가 빠진 문장이 섞이지 않는가 (남은 문제 93·164·66·8). LLM·API는 부르지 않는다."""

import pytest

from app.services.guide import kdca_home_care as k
from app.services.guide.kdca_doc_map import docs_for_sns


def _template(code: str = "", name: str = "", age_months: int = 48) -> dict:
    out = k.kdca_home_care_template({"diagnosis_extracted": code, "diagnosis_user_input": name}, age_months)
    assert out
    return out


def _texts(template: dict | None) -> list[str]:
    return [i["text"] for s in (template or {}).get("sections", []) for i in s["items"]]


def _has(texts: list[str], word: str) -> bool:
    return any(word in t for t in texts)


@pytest.mark.parametrize("word", ["클로나제팜", "니스타틴", "질락틴", "방사선", "대체치료"])
def test_stomatitis_has_no_drug_or_hospital_treatment(word):  # 93
    texts = _texts(_template("K12"))
    assert not _has(texts, word)
    assert _has(texts, "대개 1주일 전후에 자연 치유")  # 경과 문장은 남는다


def test_dropped_sentence_does_not_pull_in_an_unseen_one():
    """상한에 밀려 있던 문장이 빈자리로 올라오지 않는다 (돌 전 아기 구내염에 '천연 알로에나 꿀이 사용되기도')."""
    assert not _has(_texts(_template("K12", age_months=6)), "꿀")


@pytest.mark.parametrize(("code", "name"), [("B30", ""), ("H10", ""), ("", "유행각결막염")])
def test_staff_sentences_are_not_for_guardians(code, name):  # 66
    texts = _texts(_template(code, name))
    assert not _has(texts, "거짓막") and not _has(texts, "병원 내에서")
    assert _has(texts, "수건, 세면도구, 침구 등을 따로 사용")


def test_acne_has_no_extraction_by_staff():  # #292 리뷰
    texts = _texts(_template("L700", age_months=160))
    assert texts and not _has(texts, "면포는 의료진이")


def test_fallback_guide_has_no_workplace_or_cut_off_sentence():  # 164
    asthma = _texts(k.fallback_template(_template("J45")))
    assert asthma and not _has(asthma, "작업 환경")
    hfmd = _texts(k.fallback_template(_template("B084")))
    assert _has(hfmd, "차가운 물이나 음료수") and not _has(hfmd, "피부를 잡아당겼다")


def test_first_hygiene_sentence_is_added_when_home_care_fills_the_document():  # 8
    texts = _texts(_template("J45"))
    assert _has(texts, "집안을 자주 청소하고 집먼지진드기에 과민한 사람은")
    assert _has(texts, "자극적인 냄새(스프레이, 도시가스 등)를 피합니다.")  # 대신 밀려난 문장은 없다


@pytest.mark.parametrize(
    ("sentence", "ok"),
    [
        ("가상약 5 mL를 하루 세 번 입안에 물고 있습니다.", False),
        ("가상약 10mg씩 1일 2회 바릅니다.", False),
        ("열상, 찰과상: 흐르는 깨끗한 물로 세척 후 깨끗한 거즈로 압박하여 지혈합니다.", True),
        ("갑자기 호르몬 보충을 중단하면 몸의 불균형이 생길 수 있어 꾸준히 투약하는 것이 중요합니다.", True),
        (
            "청소년의 카페인 최대 일일 섭취 권고량은 체중 1 kg당 2.5 mg으로, 체중 60 kg을 기준으로 할 때 150 mg입니다.",
            True,
        ),
    ],
)
def test_dose_sentence_rule(sentence, ok):
    assert k._for_guardian(sentence) is ok


@pytest.mark.parametrize("age_months", [3, 18, 48, 160])
def test_see_doctor_and_observe_sentences_are_never_dropped(age_months, monkeypatch):
    """어느 문서에서도 진료·관찰 칸 문장은 이 규칙으로 줄지 않는다."""

    def reserved() -> dict[int, list[str]]:
        out = {}
        for sn, raw in k.load_prefetched().items():
            for doc in docs_for_sns([int(sn)], age_months // 12):
                out[doc.sn] = [i["text"] for key, _, i in k.doc_items(doc, raw, age_months) if key in k.RESERVED]
        return out

    now = reserved()
    monkeypatch.setattr(k, "_for_guardian", lambda s: True)
    monkeypatch.setattr(k, "continued_lines", lambda t: set())
    assert now == reserved() and any(now.values())
