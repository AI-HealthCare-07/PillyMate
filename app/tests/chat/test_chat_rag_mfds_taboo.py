"""챗봇 식약처 문단: '먹이면 안 되는 경우'는 가이드 금기 규칙(taboo_notice)으로, 번호 목록은 항목 단위로 거른다 (#175 후속)."""

from app.services.chat.rag import collect_passages, mfds_item_passages, unsafe_sentence
from app.services.guide import taboo_notice as tn
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.unreviewed_drug_reference import UnreviewedSources

TABOO = (
    "2. 다음 환자에는 투여하지 말 것.: 1) 이 약 또는 이 약의 구성성분에 과민반응 환자 2) 위ㆍ십이지장궤양 환자 "
    "3) 수유부 4) 2세 미만 영아 5) 다음의 약을 함께 복용하지 말 것: MAO 억제제"
)


def _src(contra: str = TABOO, side: str = "", general: str = "") -> UnreviewedSources:
    sections = {"contraindication": contra}
    if side:
        sections["side_effects"] = side
    if general:
        sections["general"] = general
    return UnreviewedSources(doc=PermitDocument(item_seq="1", item_name="테스트시럽", sections=sections))


def _taboo(passages):
    return [p.text for p in passages if p.section == "먹이면 안 되는 경우"]


def test_taboo_list_is_not_dropped_whole_and_matches_guide_classes():
    """전에는 목록 전체가 한 문장이라 '수유부' 한 항목 때문에 통째로 버려졌다 (금기 문단 0개)."""
    got = _taboo(mfds_item_passages("1", _src(), "테스트시럽", med={"route": "ORAL"}, age_months=63))
    # 원문 항목 그대로, 한 목록으로 (항목은 '; ')
    assert got == ["이 약 또는 이 약의 구성성분에 과민반응 환자; 위ㆍ십이지장궤양 환자;"]
    # 가이드처럼 뺀다: 수유부(out_of_scope), 이 아이 나이에 안 맞는 '2세 미만'(not_applicable), 병용 단락(co_medication)
    assert "수유부" not in got[0] and "2세" not in got[0] and "MAO" not in got[0]
    # 가이드(taboo_notice.plan)가 고르는 항목과 같다
    keep = [
        r["text"] for r in tn.plan([], f"투여 금기: {TABOO}", 63, [], "시럽", True)["items"] if r["class"] == "unknown"
    ]
    assert keep == ["이 약 또는 이 약의 구성성분에 과민반응 환자", "위ㆍ십이지장궤양 환자"]


def test_age_taboo_that_applies_is_left_to_guide_pharmacist_check():
    """나이에 해당하는 금기(applies)는 가이드가 약사 확인 이유로 처방 정보에 넣으므로 참고 문단에는 넣지 않는다."""
    got = _taboo(mfds_item_passages("1", _src(), "테스트시럽", med={"route": "ORAL"}, age_months=18))
    assert len(got) == 1 and "2세" not in got[0] and "과민반응" in got[0]


def test_registered_allergy_taboo_is_left_to_guide():
    got = _taboo(
        mfds_item_passages(
            "1", _src("1) 아스피린 과민증 환자 2) 위궤양 환자"), "t", age_months=63, allergies=["아스피린"]
        )
    )
    assert got == ["위궤양 환자;"]


def test_form_restricted_taboo_uses_db_dosage_form():
    """'(주사제에 한함)' 금기는 시럽(DB 코드 SYRUP)에는 넣지 않는다 (가이드와 같은 제형 한정)."""
    src = _src("1) 신장애 환자(주사제에 한함) 2) 위궤양 환자(시럽제에 한함)")
    syrup = _taboo(mfds_item_passages("1", src, "t", med={"dosage_form": "SYRUP"}, age_months=63))
    assert syrup == ["위궤양 환자(시럽제에 한함);"]  # DB 코드 SYRUP → '시럽'으로 바꿔야 시럽 한정 금기가 남는다
    tablet = _taboo(mfds_item_passages("1", src, "t", med={"dosage_form": "TABLET"}, age_months=63))
    assert tablet == []


def test_other_sections_keep_items_except_the_unsafe_one():
    """부작용·일반 주의도 번호 목록이 한 문장이라 한 항목 때문에 통째로 버려지던 문제. 걸리는 항목만 뺀다."""
    src = _src(
        contra="",
        side="1. 이상반응: 1) 두통, 어지러움 2) 수유부에서 유즙 분비 감소 3) 발진",
        general="4. 일반적 주의: 1) 성인은 1회 10 mL 2) 7일 이상 증상이 계속되면 의사와 상의할 것",
    )
    texts = [p.text for p in mfds_item_passages("1", src, "t")]
    joined = " ".join(texts)
    assert "두통" in joined and "발진" in joined and "7일 이상" in joined
    assert "수유부" not in joined and "10 mL" not in joined
    assert "1. 이상반응:" not in texts and "4. 일반적 주의:" not in texts  # 머리말만 남은 조각은 문단으로 두지 않음


def test_joined_seongin_is_not_adult():
    """'과민성인'의 '성인'은 성인 대상이 아니다 (#175와 같은 기준). 띄어 쓴 '성인'은 그대로 거른다."""
    assert not unsafe_sentence("이 약의 성분에 과민성인 환자")
    assert unsafe_sentence("성인은 1일 3회 복용한다")
    assert unsafe_sentence("임부는 복용하지 말 것")


def test_collect_passages_passes_child_to_taboo(monkeypatch):
    """서비스가 준 지금 아이 나이·알레르기·제형이 식약처 금기 고르기까지 간다."""
    from app.services.chat import rag

    seen = {}

    def fake_mfds(meds, age_months=None, allergies=None):
        seen.update(meds=meds, age=age_months, allergies=allergies)
        return []

    monkeypatch.setattr(rag, "kdca_passages", lambda *a, **k: [])
    monkeypatch.setattr(rag, "mfds_passages", fake_mfds)
    meds = [{"name": "테스트시럽", "route": "ORAL", "dosage_form": "SYRUP"}]
    collect_passages([], 30, "감기", meds, ["땅콩"])
    assert seen == {"meds": meds, "age": 30, "allergies": ["땅콩"]}


def test_adult_with_child_words_is_kept():
    """'성인 및 소아 강박장애의 치료'처럼 아이도 대상인 문장은 '성인'으로 거르지 않는다 (#176 리뷰: 셀트라정·리페리돈정 효능)."""
    assert not unsafe_sentence("2. 성인 및 소아 강박장애의 치료")
    assert not unsafe_sentence("4. 소아, 청소년 및 성인의 행동장애의 치료")
    assert unsafe_sentence("성인 및 소아: 1회 10 mL")  # 용량 숫자는 그대로 거른다
    assert unsafe_sentence("소아 및 임부에게 신중히 투여")  # 임부는 그대로 거른다
    src = _src(contra="", general="")
    src.doc.efficacy = "1. 우울증 2. 성인 및 소아 강박장애의 치료 3. 공황장애의 치료"
    joined = " ".join(p.text for p in mfds_item_passages("1", src, "t"))
    assert "강박장애" in joined and "우울증" in joined


def test_long_heading_only_chunk_is_not_a_passage():
    """뒤 항목('음주하지 말 것')이 빠지고 31자 넘는 머리말만 남은 조각 (#176 리뷰: 펙소페나딘 17품목에서 검색 1위)."""
    src = _src(
        contra="", general="3. 이 약을 복용(사용)하는 동안 다음의 행위를 하지 말 것: 1) 복용 전후 음주하지 말 것"
    )
    assert [p.text for p in mfds_item_passages("1", src, "t")] == []


def test_long_unparsed_taboo_items_are_kept_short_fragments_dropped():
    """가이드가 문장으로 못 바꾼 금기(unparsed)도 15자 이상이면 원문 그대로 남긴다 (#176 리뷰: '출혈성 대장염 환자 […]')."""
    contra = (
        "1) 출혈성 대장염 환자 [장관출혈성대장균(O-157)이나 이질균 등의 위독한 세균성 설사환자의 증상악화] "
        "2) 일반적주의 항 참조)"
    )
    item = tn.split_items(contra)[0]
    assert tn.classify(item, 60, [], "")["class"] == "unparsed"
    joined = " ".join(_taboo(mfds_item_passages("1", _src(contra), "t", age_months=60)))
    assert "출혈성 대장염" in joined
    assert "일반적주의 항 참조" not in joined


def test_real_allergy_changes_taboo_passage():
    """지금 알레르기로 금기 항목을 고른다: 대웅세파록실캡슐 + '세팔로스포린'이면 그 과민반응 항목은 가이드 몫이라 빠진다."""
    from app.services.guide.unreviewed_drug_reference import PREFETCHED_PATH, load_prefetched

    _, src = load_prefetched(PREFETCHED_PATH).lookup("198100123")  # 테스트는 기본 원문 파일을 비워 두니 직접 읽는다
    before = " ".join(_taboo(mfds_item_passages("198100123", src, "t", age_months=60)))
    after = " ".join(_taboo(mfds_item_passages("198100123", src, "t", age_months=60, allergies=["세팔로스포린"])))
    assert "세팔로스포린계 항생물질에 과민반응" in before
    assert "세팔로스포린" not in after and "전염단핵구증" in after
