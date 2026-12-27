"""허가 원문의 나이 조건·자살 경고 행동을 코드가 옮기는지 (남은 문제 108·110·112·118·149). LLM·API는 부르지 않는다."""

import json
from pathlib import Path

import pytest

from app.services.guide import final_guards as fg
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr

CAREFUL = "3. 다음 환자에는 신중히 투여할 것: 1) 간장애 환자 2) 2세 미만의 영아 3) 고령자"
REYE = (
    "5. 일반적 주의: 1) 살리실산 제제와 레이증후군의 관련성을 보여 주는 보고가 있다. "
    "15세 미만의 수두 또는 인플루엔자 환자에게는 신중히 투여한다."
)


def _cautions(monkeypatch, sections, months, ref="", cautions=("물과 함께 먹여요.",), route="내복"):
    monkeypatch.setattr(tn, "permit_sections", lambda med: sections)
    guide = {"medications": [{"medication_id": 1, "cautions": list(cautions)}]}
    fg.age_slot(guide, {1: ref}, {1: {"medication_id": 1, "name": "가상약", "route": route}}, months)
    return guide["medications"][0]["cautions"]


def test_careful_age_is_told_only_to_younger_children(monkeypatch):
    assert _cautions(monkeypatch, {"careful": CAREFUL}, 14)[0] == (
        "식약처 허가 문서에서 만 2세 미만은 먹이기 전에 의사나 약사와 상의하라고 해요."
    )
    assert _cautions(monkeypatch, {"careful": CAREFUL}, 24) == ["물과 함께 먹여요."]
    assert _cautions(monkeypatch, {"careful": CAREFUL}, None) == ["물과 함께 먹여요."]


def test_careful_age_uses_external_verb(monkeypatch):
    assert "사용하기 전에" in _cautions(monkeypatch, {"careful": CAREFUL}, 14, route="외용")[0]


def test_age_inside_another_condition_is_not_an_age_rule(monkeypatch):
    text = "3. 다음 환자에는 신중히 투여할 것: 1) 25세 미만의 환자에게서 자살 행동의 위험이 증가한 것으로 나타났다"
    assert _cautions(monkeypatch, {"careful": text}, 60) == ["물과 함께 먹여요."]


def test_reviewed_document_age_sentence(monkeypatch):
    ref = "열이 3일 넘게 계속되면 진료받아요. 만 2세 미만은 먹이기 전에 의사·약사와 상의해요."
    assert "만 2세 미만" in _cautions(monkeypatch, {}, 10, ref)[0]
    assert _cautions(monkeypatch, {}, 40, ref) == ["물과 함께 먹여요."]


def test_already_told_age_is_not_repeated(monkeypatch):
    told = ("만 2세 미만은 의사와 상의해요.",)
    assert _cautions(monkeypatch, {"careful": CAREFUL}, 14, cautions=told) == list(told)


def test_reye_syndrome_is_told_below_the_age_in_the_permit(monkeypatch):
    first = _cautions(monkeypatch, {"general": REYE}, 4 * 12)[0]
    assert "수두나 독감" in first and "만 15세 미만" in first and "레이증후군" in first
    assert _cautions(monkeypatch, {"general": REYE}, 15 * 12) == ["물과 함께 먹여요."]
    # '14세 이하'는 만 14세까지
    older = REYE.replace("15세 미만", "14세 이하")
    assert "만 14세 이하" in _cautions(monkeypatch, {"general": older}, 14 * 12 + 11)[0]
    assert _cautions(monkeypatch, {"general": older}, 15 * 12) == ["물과 함께 먹여요."]


@pytest.fixture(scope="module")
def originals():
    return udr.load_prefetched(udr.PREFETCHED_PATH).items


def test_stop_and_tell_is_used_only_when_the_permit_says_so(originals, monkeypatch):
    stops = set()
    for src in originals.values():
        warning = src.doc.sections.get("warning", "")
        if fg.PERMIT_SUICIDE_STOP.search(warning):
            stops.add(src.doc.item_name)
    assert stops and all("몬테루카스트" in n or "몬테" in n for n in stops)

    for warning, sentence in (
        ("자살 행동이 발생하는 경우 이 약의 복용을 중단하고 의사에게 즉시 알리도록 하여야 한다.", fg.WARN_SUICIDE_STOP),
        ("항우울제가 자살 성향의 위험도를 증가시킨다. 약물 중단을 고려한다.", fg.WARN_SUICIDE),
    ):
        monkeypatch.setattr(tn, "permit_sections", lambda med, w=warning: {"warning": w})
        guide = {"medications": [{"medication_id": 1, "cautions": ["물과 함께 먹여요."]}]}
        fg.warn_slot(guide, {}, {1: {"medication_id": 1, "name": "가상약"}})
        assert guide["medications"][0]["cautions"][0] == sentence


def test_reported_fact_without_an_action_still_gets_the_warning():
    fact = "먹은 뒤 공격적 행동, 불안, 우울, 수면장애, 자살 충동 같은 행동 변화가 보고됐어요."
    guide = {"medications": [{"medication_id": 1, "cautions": [fact]}]}
    fg.warn_slot(guide, {1: fact})
    assert guide["medications"][0]["cautions"] == [fg.WARN_SUICIDE, fact]

    told = "자살에 관한 말을 하면 바로 의사에게 알려 주세요."
    guide = {"medications": [{"medication_id": 1, "cautions": [told]}]}
    fg.warn_slot(guide, {1: fact})
    assert guide["medications"][0]["cautions"] == [told]


def test_period_in_stop_sentence_is_the_period_in_the_permit(originals):
    """'N주 정도 먹여도 나아지지 않으면'의 기간이 허가 원문에 글자 그대로 있다."""
    found = 0
    for src in originals.values():
        item = fg.period_stop_item(src.doc.sections)
        if item:
            found += 1
            text = "".join(src.doc.sections.values()).replace(" ", "")
            assert item[1] in text, src.doc.item_name
    assert found > 100


def test_dry_mouth_word_is_the_word_mfds_uses(originals):
    easy = " ".join(" ".join(s.easy.sections.values()) for s in originals.values() if s.easy)
    assert "구갈(목마름)" in easy
    assert fg.gloss("구갈") == "목마름"


def test_infant_and_night_care_sentences_were_checked_with_the_source():
    path = Path(__file__).resolve().parents[2] / "resources/guide/templates/DATA-REF-006_common.json"
    text = json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False)
    for key in ("age.honey_under1y", "age.sleep_on_back", "care.night_weekend", "care.moonlight_about"):
        entry = text[text.index(f'"{key}"') :]
        assert entry[: entry.index("source_check")].endswith('"needs_review": false, "')


def test_extra_file_is_added_to_the_prefetched_originals(tmp_path, monkeypatch):
    data = {"doc": {"item_seq": "1", "item_name": "가상정", "efficacy": "두통", "sections": {}, "storage_method": ""}}
    extra = tmp_path / "extra.json"
    extra.write_text(
        json.dumps({"format_version": 1, "items": {"1": {**data, "age_taboo": "", "easy": None}}}), encoding="utf-8"
    )
    loaded = udr.load_prefetched(extra)
    assert loaded.lookup("1")[0]
    monkeypatch.setattr(udr, "PREFETCHED_PATH", tmp_path / "none.json.gz")
    monkeypatch.setattr(udr, "PREFETCHED_EXTRA_PATH", extra)
    merged = udr.load_prefetched(udr.PREFETCHED_PATH), udr.load_prefetched(udr.PREFETCHED_EXTRA_PATH)
    assert not len(merged[0]) and merged[1].lookup("1")[0]


def test_aspirin_current_permit_wording_is_read():
    """아스피린프로텍트정(200108429) 허가 원문 문구 그대로: '라이 증후군'·'14세 이하의 수두 또는 인플루엔자 환자'."""
    sections = {
        "careful": "3. 다음 환자에는 신중히 투여할 것.: 1) 신장애 환자 6) 수술전의 환자 7) 3세 이하의 유아 9) 고령자",
        "general": "5. 일반적 주의: 1) 아세틸살리실산(아스피린)과 라이 증후군과의 인과관계는 명확하지 않으나 관련성이 있다는 "
        "역학조사보고가 있으므로 14세 이하의 수두 또는 인플루엔자 환자에는 부득이한 경우에 한하여 신중히 투여한다.",
    }

    def said(months: int) -> list[str]:
        return [s for _, s in fg.age_sentences(sections, "", months, "먹이기")]

    at_three, at_ten, at_fifteen = said(36), said(120), said(180)
    assert len(at_three) == 2 and "만 3세 이하는 먹이기" in at_three[0] and "수두나 독감" in at_three[1]
    assert len(at_ten) == 1 and "14세 이하" in at_ten[0]
    assert at_fifteen == []


def test_montelukast_card_says_stop_even_without_its_own_permit_text():
    """싱귤레어는 저장된 허가 원문이 없고 같은 성분 검수 문서만 받는다. 그래도 멈추고 알리라는 문장이 나간다."""
    ref = "성분: montelukast sodium 주의: 먹은 뒤 자살 충동 같은 행동 변화가 보고됐어요."
    guide = {"medications": [{"medication_id": 1, "cautions": []}]}
    fg.warn_slot(guide, {1: ref})
    assert guide["medications"][0]["cautions"] == [fg.WARN_SUICIDE_STOP]


@pytest.mark.parametrize(
    "said",
    [
        "자살 충동 같은 변화가 있으면 바로 의사에게 알려 주세요.",
        "자살 충동이 보고된 것으로 알려져 있어요.",
        "자살에 관한 말을 해도 약을 마음대로 멈추지 말고 의사와 상의해요.",
    ],
)
def test_stop_drug_needs_the_word_stop_to_count_as_told(said):
    """멈춰야 하는 약(몬테루카스트)은 멈추라는 말까지 있어야 안내한 것으로 본다 (#298 리뷰)."""
    guide = {"medications": [{"medication_id": 1, "cautions": [said]}]}
    fg.warn_slot(guide, {1: "성분: montelukast sodium 주의: 자살 충동이 보고됐어요."})
    assert guide["medications"][0]["cautions"][0] == fg.WARN_SUICIDE_STOP

    done = "자살에 관한 말을 하면 약을 멈추고 바로 의사에게 알려 주세요."
    guide = {"medications": [{"medication_id": 1, "cautions": [done]}]}
    fg.warn_slot(guide, {1: "성분: montelukast sodium 주의: 자살 충동이 보고됐어요."})
    assert guide["medications"][0]["cautions"] == [done]


UNDER_TWO = (
    "3. 다음 환자에는 신중히 투여할 것.: 1) 2세 미만의 영ㆍ유아(의사의 진료를 받아야 하며, 꼭 필요한 경우가 아니면 이약을 "
    "복용시키지 않도록 한다. 2세 미만 영·유아에게 이 약을 투여할 경우 보호자에게 알리고 주의깊게 모니터해야 한다.)"
)


@pytest.mark.parametrize(
    ("said", "added"),
    [
        ("만 12세 이상은 하루 세 번 먹여요.", True),  # '12세' 안의 '2세'는 다른 나이다 (#298 리뷰)
        ("만 2세 이상은 하루 세 번 먹여요.", True),
        ("만 2세 미만은 용량이 달라요.", True),  # 할 일이 없다
        ("만 2세 미만은 먹이기 전에 의사와 상의해요.", False),
    ],
)
def test_other_ages_on_the_card_do_not_hide_the_age_note(monkeypatch, said, added):
    monkeypatch.setattr(fg.tn, "permit_sections", lambda med: {"careful": UNDER_TWO})
    guide = {"medications": [{"medication_id": 1, "cautions": [said]}]}
    fg.age_slot(guide, {}, {1: {"medication_id": 1, "name": "시험시럽", "route": "내복"}}, 14)
    cautions = " ".join(guide["medications"][0]["cautions"])
    assert ("꼭 필요한 경우가 아니면 먹이지 않도록" in cautions) is added
