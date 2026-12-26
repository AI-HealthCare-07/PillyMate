"""템플릿 없는 병의 생활 안내: 질병관리청 국가건강정보포털 원문 인용 (app/services/guide/kdca_home_care.py).

앱 테스트 12-02: 다래끼(H00)는 템플릿이 없어 생활 습관에 공통 관찰 문장 2개만 나왔다.
"""

import json

import pytest

from app.services.guide import service
from app.services.guide.kdca_doc_map import SYMPTOM_DOCS, KdcaDoc, docs_for, load_map
from app.services.guide.kdca_home_care import (
    NECK_SENTENCE_WORDS,
    PREFETCHED_PATH,
    doc_items,
    fallback_template,
    is_neck_sprain,
    kdca_home_care_template,
    kdca_symptom_template,
    keep,
    load_prefetched,
    sentences,
)
from app.services.guide.view import build_life, curate, to_view

DOC = KdcaDoc(code="H00", sn=1, match="exact")


def _raw_texts() -> list[str]:
    return [s["text"] for d in load_prefetched().values() for s in d["sections"]]


def test_prefetched_file_has_every_mapped_document():
    data = json.loads(PREFETCHED_PATH.read_text(encoding="utf-8"))
    assert data["failed"] == []
    assert "5265" in data["docs"] and data["docs"]["5265"]["sections"]


def test_sentences_keep_letters_and_only_drop_bullets():
    text = "• 손을 자주 씻으세요. 눈을 비비지 마세요.\n1) 더운 찜질을 해요."
    assert sentences(text) == ["손을 자주 씻으세요.", "눈을 비비지 마세요.", "더운 찜질을 해요."]


def test_keep_drops_drugs_adults_lists_and_infant_talk_for_older_child():
    assert keep("하루 두 번 더운 찜질을 해 주면 좋습니다.", 109, DOC)
    assert not keep("아세트아미노펜을 먹이면 열이 내립니다.", 109, DOC)  # 약 이야기는 약 카드 몫
    assert not keep("성인은 하루 두 번 눈꺼풀을 닦아야 합니다.", 109, DOC)
    assert not keep("다음과 같은 증상이 있으면 병원에 가야 합니다.", 109, DOC)  # 목록을 가리키는 문장
    assert not keep("다래끼는 세균 감염으로 생기는 급성 염증이며, 두 가지로 나뉩니다.", 109, DOC)  # 정의 문장
    assert not keep("또한 학교에서 근무해서는 안 됩니다.", 109, DOC)  # 앞 문장에 기대는 문장
    assert not keep("콩다래끼는 마이봄샘이 막혀 생깁니다.", 109, DOC)  # 전문 용어
    assert not keep("먼지가 많은 날에는 콘택트렌즈를 끼지 않아요.", 109, DOC)
    assert keep("먼지가 많은 날에는 콘택트렌즈를 끼지 않아요.", 160, DOC)
    assert not keep("수유 뒤에는 아기를 세워 안아 트림을 시킵니다.", 109, DOC)
    assert keep("수유 뒤에는 아기를 세워 안아 트림을 시킵니다.", 10, DOC)


def test_focus_include_exclude():
    chickenpox = KdcaDoc(code="B01", sn=6679, match="broader", include=("수두",), exclude=("대상포진",))
    assert keep("수두에 걸린 아이는 손톱을 짧게 깎아 주세요.", 60, chickenpox)
    assert not keep("물집이 생기면 긁지 않도록 해 주세요.", 60, chickenpox)  # 어느 병 이야기인지 모름
    assert not keep("수두와 대상포진은 같은 바이러스로 생깁니다.", 60, chickenpox)


def test_extra_sections_are_used_only_when_asked():
    raw = {"sections": [{"name": "개요", "text": "변비가 있으면 물을 충분히 마시게 해 주세요."}]}
    assert doc_items(DOC, raw, 60) == []
    with_overview = KdcaDoc(code="K590", sn=5722, match="broader", extra_sections=("개요",))
    [(key, _, item)] = doc_items(with_overview, raw, 60)
    assert key == "home" and item["text"] == "변비가 있으면 물을 충분히 마시게 해 주세요."


def test_chickenpox_guide_tells_how_it_spreads_for_every_age():
    """수두(B01): 생활 안내 절에는 전염 이야기가 없어 병태생리 절도 쓴다 (12-10).
    수두를 앓은 적 없는 아이는 나이와 상관없이 옮으니 18개월부터 만 14세까지 같은 문장이 나가고,
    대상포진·통계(%) 문장은 계속 빠진다."""
    for age_months in (18, 60, 120, 168):
        [doc] = docs_for(["B01"], age_months // 12)
        assert doc.extra_sections == ("병태생리",)
        texts = [item["text"] for _, _, item in doc_items(doc, load_prefetched()["6679"], age_months)]
        assert (
            "수두는 수포가 막 생겼을 때 전염력이 가장 강하며, 모든 수포가 딱지로 아물면 전염력은 거의 사라집니다."
            in texts
        )
        assert "수두는 모든 발진이 딱지로 아물 때까지 외출을 삼가야 합니다." in texts
        assert not any("대상포진" in t or "%" in t for t in texts)


def test_stye_template_quotes_original_sentences():
    tpl = kdca_home_care_template({"diagnosis_extracted": "H001"}, age_months=109)
    assert tpl and tpl["template_id"] == "KDCA-5265"
    assert set(tpl["sources"]) == {"KDCA-5265"}
    assert "공공누리 제4유형" in tpl["sources"]["KDCA-5265"]["title"]
    items = [i for s in tpl["sections"] for i in s["items"]]
    assert 3 <= len(items) <= 18
    raw = _raw_texts()
    for i in items:
        assert i["quote"] is True and i["source"] == "KDCA-5265"
        assert any(i["text"] in t for t in raw), i["text"]  # 원문 글자 그대로
    assert any("찜질" in i["text"] for i in items)
    assert tpl["sections"][0]["key"] == "home"  # 집에서 할 일이 정의·요약보다 앞


def test_no_template_without_codes_or_documents():
    assert kdca_home_care_template({"diagnosis_extracted": ""}, 109) is None
    assert kdca_home_care_template({"diagnosis_extracted": "R10"}, 109) is None  # 연결표 none
    assert kdca_home_care_template({"diagnosis_extracted": "H00"}, 109, prefetched={}) is None


def test_stye_guide_life_uses_kdca_quotes_without_notes():
    child = {"birth_date": "2017-11-01", "allergies": ""}
    rx = {
        "prescription_id": 99,
        "prescription_date": "2026-12-02",
        "diagnosis_user_input": "다래끼",
        "diagnosis_extracted": "H001",
    }
    meds = [
        {"medication_id": 1, "name": "크라비트점안액", "dose_per_time": 1, "unit": "방울", "daily_count": 4,
         "total_days": 7, "route": "EXTERNAL", "dosage_form": "ETC", "usage": "1일 4회 양쪽 눈"},
    ]  # fmt: skip

    def picks_with_note(_s: str, user: str) -> str:
        cands = json.loads(user)["home_care_candidates"]
        assert cands and all(c.get("quote") for c in cands)
        return json.dumps(
            {
                "summary": "만 9세 아이의 오늘 처방은 안약 1개예요. 눈을 비비지 않게 챙겨 주세요.",
                "medications": [
                    {"medication_id": 1, "purpose": "눈에 넣는 약이에요.", "how_to_give": ["하루 4번 넣어요."],
                     "cautions": [], "common_side_effects": [], "pharmacist_check_needed": False},
                ],
                "home_care_picks": [
                    {"template_item_id": c["template_item_id"], "personal_note": "학교에서도 눈을 비비지 않아요."}
                    for c in cands[:4]
                ],
            },
            ensure_ascii=False,
        )  # fmt: skip

    guide = service.generate_guide(child, rx, meds, references={}, call_llm=picks_with_note)
    assert guide["home_care"]["template_id"] == "KDCA-5265"
    items = [i for s in guide["home_care"]["sections"] for i in s["items"]]
    assert len(items) == 4 and all(i["personal_note"] is None for i in items)  # 원문에 덧붙이지 않는다
    life = build_life(guide)
    assert sum(1 for t in life if t in {i["text"] for i in items}) == 4
    assert any("질병관리청" in c for c in guide["verification"]["checks"])
    # 열 자료의 공통 관찰 문장이 다래끼 생활 습관에 끼지 않는다 (앱 테스트 12-02)
    assert guide["focus_points"] == []
    assert not any("축 늘어" in t or "끙끙" in t for t in life)


def _stye_rx() -> tuple[dict, dict]:
    child = {"birth_date": "2017-11-01", "allergies": ""}
    rx = {
        "prescription_id": 99,
        "prescription_date": "2026-12-02",
        "diagnosis_user_input": "다래끼",
        "diagnosis_extracted": "H001",
    }
    return child, rx


def _no_llm(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _llm_picks_nothing(_s: str, user: str) -> str:
    """형식에 맞는 LLM 답 (생활 안내는 고르지 않음). fallback이면 원문 후보를 쓰지 않으므로 원문 가이드를 보려면 이걸 쓴다."""
    meds = json.loads(user)["medications"]
    return json.dumps(
        {
            "summary": "오늘 처방 약을 안내해요. 처방대로 챙겨 주세요.",
            "medications": [
                {"medication_id": m["medication_id"], "purpose": "처방받은 약이에요.", "how_to_give": ["처방대로 먹여요."],
                 "cautions": [], "common_side_effects": [], "pharmacist_check_needed": False}
                for m in meds
            ],
            "home_care_picks": [],
        },
        ensure_ascii=False,
    )  # fmt: skip


def test_stye_with_fever_medicine_keeps_observe_point():
    """해열제가 같이 처방되면 관찰 문장은 이 아이에게 맞는 안내라 남긴다."""
    child, rx = _stye_rx()
    meds = [
        {"medication_id": 1, "name": "타이레놀현탁액", "ingredient": "acetaminophen", "dose_per_time": 5, "unit": "mL",
         "daily_count": 3, "total_days": 3, "route": "ORAL", "dosage_form": "SYRUP", "usage": "열날 때"},
    ]  # fmt: skip
    guide = service.generate_guide(child, rx, meds, references={}, call_llm=_llm_picks_nothing)
    assert guide["home_care"]["template_id"] == "KDCA-5265"
    assert [f["id"] for f in guide["focus_points"]] == ["common.focus.observe"]


def test_other_disease_without_kdca_document_still_uses_common_point():
    """원문이 없는 병(연결표 none)은 지금처럼 공통 관찰 문장이라도 보여 준다."""
    child, rx = _stye_rx()
    rx["diagnosis_extracted"] = "R10"
    meds = [
        {"medication_id": 1, "name": "어떤약정", "dose_per_time": 1, "unit": "정", "daily_count": 2,
         "total_days": 3, "route": "ORAL", "dosage_form": "TABLET", "usage": "아침·저녁"},
    ]  # fmt: skip
    guide = service.generate_guide(child, rx, meds, references={}, call_llm=_no_llm)
    assert guide["home_care"]["template_id"] == "none"
    assert [f["id"] for f in guide["focus_points"]] == ["common.focus.observe"]


def _fallback_guide(diagnosis: str, code: str | None, symptoms: list[str] | None = None) -> dict:
    """LLM 답이 형식에 맞지 않아 fallback 가이드가 나가는 경우."""
    rx = {
        "prescription_id": 1,
        "prescription_date": "2026-12-03",
        "diagnosis_user_input": diagnosis,
        "diagnosis_extracted": code,
        "symptoms": symptoms,
    }
    meds = [
        {"medication_id": 1, "name": "가글액", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
         "total_days": 5, "route": "EXTERNAL", "dosage_form": "ETC", "usage": "1일 3회"},
    ]  # fmt: skip
    return service.generate_guide(
        {"birth_date": "2021-10-01", "allergies": ""}, rx, meds, references={}, call_llm=lambda *_: "not json"
    )


FALLBACK_NEVER = (
    "니스타틴", "클로트리마졸", "질락틴", "코데인", "접종", "산소 공급", "인공호흡기", "에크모", "보건소",
    "환기관", "스펀지", "산성 용액", "먹는 약",
    "차가운 공기", "구강 작열감", "시력이 좋은 눈을 가려", "바이러스폐렴", "3세를 넘지", "논란이 있으나",
    "착용 시간을 점차", "기능적 심잡음", "예외는 있지만",
)  # fmt: skip


@pytest.mark.parametrize(
    ("diagnosis", "code", "expected"),
    [
        ("폐렴", "J18", "휴식을 충분히 취하는 것이 좋습니다"),
        ("여드름", "L700", "치료 효과가 나타나기까지"),
        ("외이도염", "H60", "외이도를 청결히"),
        ("수두", "B01", "수포를 긁으면"),
    ],
)
def test_fallback_guide_quotes_first_home_sentences(diagnosis, code, expected):
    """LLM이 실패해도 생활 안내가 비지 않게 '집에서 돌보기' 앞 4문장까지 넣는다. 공통 관찰 문장이 먼저 나온다.
    진료/관찰 칸은 따로 모두 넣고 lifeSafety에 보인다.

    후보는 문장 단위로 검수하지 않아 약·병원 치료 문장이 섞여 있으므로 기본 가이드에서는 한 번 더 거른다 (PR #78 리뷰).
    """
    guide = _fallback_guide(diagnosis, code)

    assert guide["status"] == "fallback"
    keys = [s["key"] for s in guide["home_care"]["sections"]]
    assert keys[0] == "home" and set(keys[1:]) <= {"observe", "see_doctor"}, keys
    quotes = [i["text"] for i in guide["home_care"]["sections"][0]["items"]]
    assert 1 <= len(quotes) <= 4
    assert any(expected in t for t in quotes), quotes
    life = build_life(guide)
    assert life[0] in [a for f in guide["focus_points"] for a in f["actions"]]
    assert set(quotes) <= set(life)
    assert not [t for t in life + to_view(guide)["lifeSafety"] if any(w in t for w in FALLBACK_NEVER)]
    assert any(s["id"].startswith("KDCA-") for s in guide["sources"])


@pytest.mark.parametrize("code", ["H669", "H6690", "H6691"])
def test_fallback_guide_skips_otitis_document(code):
    """중이염 문서(3568)의 집에서 돌보기는 환기관 수술 설명이라, 거르면 앞뒤가 빠진 문장만 남는다.

    병명 '중이염'을 적으면 질환군 템플릿을 쓰고, 기호만 있을 때 이 문서로 온다."""
    guide = _fallback_guide("", code)

    assert guide["home_care"]["template_id"] == "none"
    assert any("축 늘어" in t for t in build_life(guide) + to_view(guide)["danger"])
    assert not any(s["id"].startswith("KDCA-") for s in guide["sources"])


def test_fallback_guide_of_every_linked_code_has_no_drug_or_procedure_sentence():
    """연결표의 모든 병과 증상 문서에서, 나이마다 기본 가이드에 남는 원문 문장에 약·시술 말이 없다."""
    for code in [*load_map(), *SYMPTOM_DOCS]:
        for age_months in (12, 36, 60, 96, 180):
            template = (
                kdca_symptom_template([code], age_months)
                if code in SYMPTOM_DOCS
                else kdca_home_care_template({"diagnosis_extracted": code}, age_months)
            )
            sections = (fallback_template(template) or {"sections": []})["sections"]
            # 진료/관찰 문장은 하나도 빠지지 않는다
            assert [s for s in sections if s["key"] != "home"] == [
                s for s in (template or {"sections": []})["sections"] if s["key"] in ("observe", "see_doctor")
            ], code
            for section in sections:
                # 목 염좌는 압박 없는 3문장에 경부(목) 염좌 2문장을 더해 5칸까지 (12-25)
                limit = 5 if is_neck_sprain(None, [code]) else 4
                assert section["key"] != "home" or len(section["items"]) <= limit
                for item in section["items"]:
                    # 화면이 숨길 문장이 '집에서 돌보기' 4칸을 차지하지 않는다
                    assert section["key"] != "home" or curate(item["text"], item["id"]) == "show", (code, item["text"])
                    assert not any(w in item["text"] for w in FALLBACK_NEVER), (code, item["text"])


def test_fallback_guide_of_croup_has_no_unproven_cold_air_sentence():
    """찬 공기는 원문이 '확실한 근거는 없다'고 적은 방법이다 (#242 리뷰)."""
    guide = _fallback_guide("크루프", "J05")
    quotes = [i["text"] for i in guide["home_care"]["sections"][0]["items"]]

    assert any("즉시 병원을 방문" in t for t in to_view(guide)["lifeSafety"])
    assert not [t for t in quotes if "차가운 공기" in t]


@pytest.mark.parametrize(
    ("code", "expected"),
    [("J04", "즉시 병원을 방문"), ("B07", "병·의원을 방문"), ("R50", "수분 섭취 상태는"), ("R50", "진료를 받아야")],
)
def test_fallback_guide_keeps_see_doctor_and_observe_sentences(code, expected):
    """'집에서 돌보기' 칸만 남기면 진료/관찰 문장이 빠진다 (#242 리뷰). 화면의 lifeSafety까지 본다."""
    guide = _fallback_guide("", code)

    assert any(expected in t for t in to_view(guide)["lifeSafety"]), to_view(guide)["lifeSafety"]


def test_fallback_guide_does_not_tell_to_wean_hip_brace():
    """'정상이 되더라도 … 착용 시간을 점차 줄이며'는 앞의 '정상이 될 때까지 착용'이 없어 보호자가 스스로 줄여도
    된다고 읽힌다 (#242 리뷰)."""
    guide = _fallback_guide("", "Q65")
    quotes = [i["text"] for i in guide["home_care"]["sections"][0]["items"]]

    assert any("속옷" in t for t in quotes), quotes
    assert not [t for t in quotes if "착용 시간" in t]


@pytest.mark.parametrize(
    ("diagnosis", "code"), [("", "H530"), ("", "K12"), ("", "R01"), ("약시", ""), ("구내염", ""), ("심잡음", "")]
)
def test_fallback_guide_skips_documents_that_leave_only_fragments(diagnosis, code):
    """약시(6279)는 가림 치료 설명, 구내염(5485)은 다른 질환 문장이 섞여 앞 몇 문장만 떼면 뜻이 달라진다.
    심잡음(6307)은 종류를 모르는데 '치료할 필요가 없습니다'가 첫 문장이다 (#242 리뷰)."""
    guide = _fallback_guide(diagnosis, code)

    assert guide["home_care"]["template_id"] == "none"
    assert not any(s["id"].startswith("KDCA-") for s in guide["sources"])


@pytest.mark.parametrize(
    ("diagnosis", "code"),
    [("", "J12"), ("", "J13"), ("", "J15"), ("", "J159"), ("", "J18"), ("세균성 폐렴", ""), ("폐렴", "")],
)
@pytest.mark.parametrize("age_months", [12, 60, 180])
def test_pneumonia_candidates_have_no_viral_sentence(diagnosis, code, age_months):
    """바이러스폐렴 설명만 남으면 항생제가 필요 없다고 읽힐 수 있다. 바로 이어지는 세균폐렴 문장은 약 이야기라
    빠지기 때문이다 (#242 리뷰). 병명으로 찾으면 문서 번호로만 뺄 말을 고르므로 폐렴 줄 모두에 건다."""
    rx = {"diagnosis_extracted": code, "diagnosis_user_input": diagnosis}
    template = kdca_home_care_template(rx, age_months)
    texts = [i["text"] for s in template["sections"] for i in s["items"]]

    assert not [t for t in texts if "바이러스폐렴" in t or "바이러스 감염이 가장" in t]
    assert any("수분을 충분히" in t for t in texts)


@pytest.mark.parametrize(
    ("diagnosis", "code"), [("폐렴", "J12"), ("폐렴", "J13"), ("폐렴", "J15"), ("폐렴", "J18"), ("세균성 폐렴", "")]
)
def test_fallback_guide_of_pneumonia_has_no_viral_recovery_sentence(diagnosis, code):
    """원인균을 모르는 J18과 기호 없이 병명으로 찾는 처방도 있어, 기본 가이드는 어느 폐렴이든 이 문장을 넣지 않는다."""
    guide = _fallback_guide(diagnosis, code)
    quotes = [i["text"] for i in guide["home_care"]["sections"][0]["items"]]

    assert quotes
    assert not [t for t in quotes if "바이러스폐렴" in t]


@pytest.mark.parametrize("code", ["J12", "J13", "J15", "J18", "J189"])
@pytest.mark.parametrize("age_months", [12, 60, 180])
def test_pneumonia_candidates_have_no_hospital_treatment(code, age_months):
    """폐렴 문서(5474) 「비약물 치료」 절의 산소 공급·인공호흡기 문장은 집에서 할 일이 아니다. LLM 후보에서도 뺀다."""
    template = kdca_home_care_template({"diagnosis_extracted": code}, age_months)
    texts = [i["text"] for s in template["sections"] for i in s["items"]]

    assert not [t for t in texts if any(w in t for w in ("산소", "호흡을 보조", "인공호흡기", "중환자실", "에크모"))]
    assert any("수분을 충분히" in t for t in texts)
    assert any("손과 얼굴을 깨끗이" in t for t in texts)


def test_hospital_procedure_sentences_are_dropped():
    """'…술'로 끝나는 시술 이름과 '뽑아야'는 '수술'·'시술' 낱말 없이도 뺀다 (「잇몸병(치주질환)」 초안에서 나왔다).
    보호자가 하는 '심폐소생술'과 '기술' 같은 말은 남긴다."""
    from app.services.guide.kdca_home_care import unsuitable_for_child

    for s in (
        "잇몸의 염증이 연조직에 국한된 초기에는 치석제거술과 구강위생 관리로 회복이 가능합니다.",
        "치주염으로 진행되었을 경우 치근활택술이 필요합니다.",
        "치은 박리 소파술, 골 이식술 등을 통해 제거할 수 있습니다.",
        "질환이 심각하게 진행된 경우에는 치아를 뽑아야 합니다.",
    ):
        assert unsuitable_for_child(s, 60), s
    for s in (
        "아이가 숨을 쉬지 않으면 심폐소생술을 시작하세요.",
        "손을 깨끗이 씻는 기술을 익혀요.",
        # '…입술'·'…기술'은 시술이 아니다 (#165 리뷰)
        "윗입술이 부을 수 있어요.",
        "아랫입술을 깨물지 않게 해요.",
        "의학기술이 발달해 치료가 쉬워졌어요.",
        "의사소통기술을 익혀요.",
    ):
        assert not unsuitable_for_child(s, 60), s


def test_drinking_and_smoking_sentences_are_dropped():
    """원문 인용 길에서도 '술과 담배' 문장은 아이 보호자에게 내보내지 않는다 (「발치」 '술과 담배는 1주일 이상 삼가십시오')."""
    from app.services.guide.kdca_home_care import unsuitable_for_child

    for s in (
        "며칠간은 충분한 휴식을 취하며, 술과 담배는 1주일 이상 삼가십시오.",
        "추운 날씨에 술을 마시는 것은 피합니다.",
    ):
        assert unsuitable_for_child(s, 84), s
    for s in ("손을 깨끗이 씻는 기술을 익혀요.", "아이가 담배 연기를 맡지 않게 해 주세요."):
        assert not unsuitable_for_child(s, 84), s


def _home_sources(template: dict | None) -> list[str]:
    return [i["source"] for s in (template or {"sections": []})["sections"] if s["key"] == "home" for i in s["items"]]


# 변비 문서(5722)는 '집에서 돌보기' 문장이 1개라 남는 칸은 발열 문서가 쓴다
@pytest.mark.parametrize(
    ("symptoms", "counts"), [(["열", "변비"], [3, 1]), (["열", "설사"], [2, 2]), (["열", "설사", "변비"], [2, 1, 1])]
)
def test_fallback_shares_slots_between_docs(symptoms, counts):
    """기본 가이드의 '집에서 돌보기' 4칸을 발열 문서가 다 차지해, 함께 고른 증상의 문장이 빠졌다."""
    picked = _home_sources(fallback_template(kdca_symptom_template(symptoms, 36)))

    docs = [f"KDCA-{SYMPTOM_DOCS[s]}" for s in symptoms]
    assert [picked.count(d) for d in docs] == counts
    assert len(picked) == 4
    # 한 문서의 문장은 앞 문장에 기대기도 해 섞지 않는다
    assert picked == sorted(picked, key=picked.index)


def test_fallback_single_doc_unchanged():
    full = kdca_symptom_template(["열"], 36)
    home = next(s for s in full["sections"] if s["key"] == "home")
    picked = next(s for s in fallback_template(full)["sections"] if s["key"] == "home")

    assert picked["items"] == home["items"][:4]


@pytest.mark.parametrize("diagnosis", ["열, 목 염좌", "목 염좌, 열"])
def test_fallback_keeps_neck_sentences_with_other_doc(diagnosis):
    """문서가 둘이면 칸을 나눠 갖고, 목 염좌 전용 두 문장은 어느 문서가 앞이든 남는다."""
    fallback = fallback_template(kdca_home_care_template({"diagnosis_user_input": diagnosis}, 96))
    home = next(s for s in fallback["sections"] if s["key"] == "home")["items"]

    assert {i["source"] for i in home} == {"KDCA-6951", "KDCA-5441"}
    assert len([i for i in home if i["source"] == "KDCA-6951"]) == 2
    assert all(any(word in i["text"] for i in home) for word in NECK_SENTENCE_WORDS)
    assert len({i["id"] for i in home}) == len(home)


def test_fallback_guide_screen_shows_guide_for_every_picked_symptom():
    """화면의 증상별 안내 범위: '변비'가 '아직 넣지 못했어요'로 보이지 않는다."""
    guide = _fallback_guide("", None, symptoms=["열", "변비"])

    assert [s["hasGuide"] for s in to_view(guide)["lifeContext"]["symptoms"]] == [True, True]
