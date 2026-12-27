"""OCR 약 이름 자동 보정 결과 확인 (S-04) — 보정 전·후 이름 읽기와, 보험코드가 고른 이름과 다른 약을 가리키지 않는지.

보험코드는 숫자를 잘못 읽을 수 있다: 토브렉스 653603021의 숫자 하나가 틀린 653603001은 토브라덱스(스테로이드 복합).
"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.models.medications import DosageForm, Route
from app.models.prescriptions import SourceType
from app.services import drug_efficacy
from app.services import prescriptions as prescriptions_service
from app.services.guide import permit_ingredient_index as permit
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem
from app.services.ocr_snapshot import code_matches_name, corrected_names, insurance_code_for_lookup
from app.services.prescriptions import guide_inputs

TOBREX, TOBRADEX = "653603021", "653603001"
FAKE_INDEX = PermitIngredientIndex(
    [
        PermitItem("1", "토브렉스0.3%점안액(토브라마이신)", frozenset({"토브라마이신"}), (TOBREX,)),
        PermitItem("2", "토브라덱스점안액", frozenset({"토브라마이신", "덱사메타손"}), (TOBRADEX,)),
        PermitItem("3", "타리비드점안액", frozenset({"오플록사신"}), ("111111111",)),
        # 같은 성분·다른 제품 (서방정) / 같은 상표·다른 함량
        PermitItem("4", "타이레놀정500밀리그램(아세트아미노펜)", frozenset({"아세트아미노펜"}), ("644400000",)),
        PermitItem("5", "타이레놀8시간이알서방정(아세트아미노펜)", frozenset({"아세트아미노펜"}), ("672300240",)),
        PermitItem("6", "광동클래리트로마이신건조시럽125mg/5mL", frozenset({"클래리트로마이신"}), ("641805291",)),
        PermitItem("7", "광동클래리트로마이신건조시럽250mg/5mL", frozenset({"클래리트로마이신"}), ("641805301",)),
    ]
)
# 보정이 맞은 경우: '점인액'을 '점안액'으로 고침
RIGHT_FIX = {"name": "토브렉스0.3%점안액", "name_before_correction": "토브렉스0.3%점인액"}
# 보정이 틀린 경우: 처음 인식한 이름이 맞았는데, 잘못 읽은 코드(토브라덱스)를 따라 다른 약으로 고침
WRONG_FIX = {"name": "토브라덱스점안액", "name_before_correction": "토브렉스점안액"}


@pytest.fixture(autouse=True)
def fake_permit_index():
    with patch.object(permit, "default_permit_index", return_value=FAKE_INDEX):
        yield


def med(name, snapshot=RIGHT_FIX, code=TOBREX):
    return SimpleNamespace(
        id=10,
        name=name,
        insurance_code=code,
        dose_per_time=None,
        unit=None,
        daily_count=None,
        total_days=None,
        as_needed=False,
        max_daily_count=None,
        usage=None,
        route=Route("EXTERNAL"),
        dosage_form=DosageForm("EYE_DROP"),
        item_seq=None,
        ingredient=None,
        ocr_value_snapshot=snapshot,
    )


def test_corrected_names_only_for_auto_corrected_medication():
    assert corrected_names(RIGHT_FIX) == ("토브렉스0.3%점안액", "토브렉스0.3%점인액")
    assert corrected_names({"name": "코푸시럽", "name_before_correction": None}) == (None, None)
    assert corrected_names({"name": "코푸시럽"}) == (None, None)
    assert corrected_names(None) == (None, None)


def test_code_matches_name_by_product():
    assert code_matches_name(TOBREX, "토브렉스0.3%점안액")
    assert code_matches_name(TOBREX, "토브렉스 0.3% 점안액")
    assert not code_matches_name(TOBRADEX, "토브렉스점안액")  # 성분이 다른 약
    assert not code_matches_name(TOBREX, "토브렉스0.3%점인액")  # 이름으로 약을 찾을 수 없음
    assert not code_matches_name("999999999", "토브렉스0.3%점안액")  # 코드로 약을 찾을 수 없음
    assert not code_matches_name(None, "토브렉스0.3%점안액")
    # 성분이 같아도 다른 제품·다른 함량이면 같은 약이 아니다
    assert not code_matches_name("672300240", "타이레놀정500밀리그램")
    assert not code_matches_name("641805291", "광동클래리트로마이신건조시럽250mg")
    assert code_matches_name("641805291", "광동클래리트로마이신건조시럽125mg")


BUP20, BUP10, TACHION100, TACHION50 = "642000001", "642000002", "642000003", "642000004"
STRENGTH_INDEX = PermitIngredientIndex(
    [
        PermitItem("20", "비유피-4정20밀리그램(프로피베린염산염)", frozenset({"프로피베린"}), (BUP20,)),
        PermitItem("21", "비유피-4정10밀리그램(프로피베린염산염)", frozenset({"프로피베린"}), (BUP10,)),
        PermitItem("22", "타치온정100밀리그램(글루타티온(환원형))", frozenset({"글루타티온"}), (TACHION100,)),
        PermitItem("23", "타치온정50밀리그램(글루타티온(환원형))", frozenset({"글루타티온"}), (TACHION50,)),
    ]
)


@pytest.mark.parametrize(
    ("code", "name", "same"),
    [
        (BUP20, "비유피-4정20밀리그램", True),
        (BUP10, "비유피-4정20밀리그램", False),  # 상표의 4를 함량으로 읽으면 같은 제품이 된다
        (BUP10, "비유피-4정10밀리그램", True),
        (BUP20, "비유피-4정", True),  # 함량이 없으면 비교하지 않는다
        (BUP10, "비유피-4정", True),
        (TACHION100, "타치온정50", False),  # 단위 없는 함량은 이름 찾기에서 걸러져 다른 함량과 같아지지 않는다
        (TACHION100, "타치온정50밀리그램", False),
        (TACHION50, "타치온정50밀리그램", True),
        (TACHION50, "타치온정", True),
    ],
)
def test_strength_in_name_is_not_brand_number(code, name, same):
    with patch.object(permit, "default_permit_index", return_value=STRENGTH_INDEX):
        assert code_matches_name(code, name) is same


def test_right_fix_keeps_code_only_for_name_that_matches_it():
    assert insurance_code_for_lookup(med("토브렉스0.3%점안액")) == TOBREX
    # 처음 인식한 이름(오타)은 같은 줄이어도 이름으로 약을 확인할 수 없어서 코드를 쓰지 않는다
    assert insurance_code_for_lookup(med("토브렉스0.3%점인액")) is None


def test_wrong_fix_original_name_does_not_use_misread_code():
    """처음 인식한 이름이 맞고 자동 보정이 틀렸을 때, 처음 인식한 이름을 고르면 잘못 보정된 약(코드)을 쓰지 않는다."""
    assert insurance_code_for_lookup(med("토브렉스점안액", WRONG_FIX, TOBRADEX)) is None
    # 보정된 이름을 그대로 고르면 이름과 코드가 같은 약이라 쓴다(보호자가 처방전과 비교해 고른 이름)
    assert insurance_code_for_lookup(med("토브라덱스점안액", WRONG_FIX, TOBRADEX)) == TOBRADEX


def test_code_dropped_when_guardian_types_other_drug():
    assert insurance_code_for_lookup(med("타리비드점안액")) is None
    renamed_plain = med("타리비드점안액", snapshot={"name": "토브렉스0.3%점안액"})
    assert insurance_code_for_lookup(renamed_plain) is None


def test_untouched_plain_medication_keeps_code_as_before():
    """보정 없이 이름도 그대로인 약은 지금까지처럼 코드를 쓴다(색인에 없는 코드도)."""
    assert insurance_code_for_lookup(med("코푸시럽", snapshot={"name": "코푸시럽"}, code="641900260")) == "641900260"
    assert insurance_code_for_lookup(med("새약", snapshot=None, code=None)) is None


def _guide_rows(medication):
    child = SimpleNamespace(birth_date=date(2023, 4, 2), weight_kg=None, allergies=None)
    p = SimpleNamespace(
        id=1,
        prescription_date=date(2026, 11, 12),
        hospital_name="해솔소아청소년과의원",
        diagnosis_user_input="결막염",
        symptom_notes=None,
        source_type=SourceType("PRESCRIPTION"),
        diagnosis_extracted=None,
    )
    return child, p, [medication]


def test_guide_ingredients_follow_original_name_after_wrong_fix():
    """가이드 입력: 처음 인식한 이름을 고르면 코드가 빠지고, 성분 찾기가 토브라덱스가 아니라 토브렉스로 간다."""
    picked = guide_inputs(*_guide_rows(med("토브렉스점안액", WRONG_FIX, TOBRADEX)))[2][0]
    assert (picked["name"], picked["insurance_code"]) == ("토브렉스점안액", None)
    assert FAKE_INDEX.ingredients_for(picked) == frozenset({"토브라마이신"})
    # 예전엔 코드가 먼저라 토브라덱스 성분이 붙었다. 이제 이름(토브렉스)과 코드(토브라덱스)의 성분이 다르면
    # 어느 쪽 성분도 쓰지 않는다(#162 보험코드·약 이름 불일치 차단).
    assert FAKE_INDEX.ingredients_for({**picked, "insurance_code": TOBRADEX}) is None
    # 이름과 코드가 같은 약이면 그대로 코드 성분을 쓴다
    assert FAKE_INDEX.ingredients_for({**picked, "name": "토브라덱스점안액", "insurance_code": TOBRADEX}) == frozenset(
        {"토브라마이신", "덱사메타손"}
    )


def test_efficacy_inputs_do_not_use_misread_code():
    seen = []
    with patch.object(prescriptions_service, "efficacy_for", side_effect=lambda m, _i: seen.append(m) or None):
        prescriptions_service.efficacy_of(med("토브렉스점안액", WRONG_FIX, TOBRADEX))
    assert seen[0]["insurance_code"] is None


async def test_mfds_efficacy_lookup_does_not_use_misread_code():
    find = AsyncMock(return_value=None)
    with (
        patch.object(drug_efficacy, "enabled", return_value=True),
        patch.object(drug_efficacy, "find_efficacy", find),
    ):
        await drug_efficacy.efficacy_for_medications(
            [med("토브렉스0.3%점안액"), med("토브렉스점안액", WRONG_FIX, TOBRADEX), med("타리비드점안액")]
        )
    assert [c.args[2:] for c in find.call_args_list] == [
        ("토브렉스0.3%점안액", TOBREX),
        ("토브렉스점안액", None),
        ("타리비드점안액", None),
    ]


def test_real_permit_index_original_pick_after_wrong_fix():
    """실제 허가정보 색인으로도: 잘못 보정된 약(토브라덱스)의 코드가 처음 인식한 이름(토브렉스)에 붙지 않는다."""
    real = permit.load_permit_items(permit.DRUG_DATA_PATH) if permit.DRUG_DATA_PATH.exists() else []
    if not real:
        pytest.skip("허가정보 파일이 없어요")
    index = PermitIngredientIndex(real)
    with patch.object(permit, "default_permit_index", return_value=index):
        assert insurance_code_for_lookup(med("토브렉스점안액", WRONG_FIX, TOBRADEX)) is None
        assert insurance_code_for_lookup(med("토브렉스0.3%점안액")) == TOBREX
        picked = guide_inputs(*_guide_rows(med("토브렉스점안액", WRONG_FIX, TOBRADEX)))[2][0]
    assert "덱사메타손" not in (index.ingredients_for(picked) or set())


# ------------------------------------------------------------------ 확정 API: 자동 보정 이름 확인 (name_checked)
# API를 직접 불러도 보호자가 확인하지 않은 자동 보정 약은 확정되지 않는지. DB 없이 저장소를 가짜로 바꿔 서비스만 본다.

from contextlib import asynccontextmanager  # noqa: E402

from fastapi import HTTPException  # noqa: E402

from app.dtos.prescriptions import PrescriptionConfirmRequest  # noqa: E402
from app.models.prescriptions import PrescriptionStatus  # noqa: E402
from app.services.prescriptions import PrescriptionService  # noqa: E402


class FakeRepo:
    def __init__(self, status, meds):
        self.p = SimpleNamespace(
            id=1,
            child_id=3,
            status=status,
            source_type=SourceType("PRESCRIPTION"),
            prescription_date=date(2026, 12, 1),
            hospital_name="테스트의원",
            diagnosis_extracted=None,
            diagnosis_user_input="",
            symptom_notes=None,
            created_at=None,
        )
        self.meds = meds
        self.updated = []

    async def get_for_guardian(self, *_):
        return self.p

    async def has_guide(self, *_):
        return False

    async def get_medications(self, *_):
        return self.meds

    async def update_prescription(self, p, values):
        self.saved = values

    async def update_medication(self, med, values):
        self.updated.append(values)

    async def create_medication(self, *_):
        raise AssertionError("새 약 없음")

    async def delete_medications(self, ids):
        assert ids == []


def stored(mid, snapshot):
    return SimpleNamespace(**{**vars(med(snapshot["name"], snapshot)), "id": mid})


def confirm_body(*items):
    return PrescriptionConfirmRequest(
        diagnosis_user_input="결막염",
        medications=[
            {
                "medication_id": mid,
                "name": name,
                "route": "EXTERNAL",
                "dosage_form": "EYE_DROP",
                "name_checked": checked,
            }
            for mid, name, checked in items
        ],
    )


@asynccontextmanager
async def no_transaction():
    yield


async def run_confirm(status, meds, body):
    service = PrescriptionService()
    service.repo = FakeRepo(status, meds)
    with (
        patch("app.services.prescriptions.in_transaction", no_transaction),
        patch.object(service, "_lock_for_confirm", AsyncMock(return_value=service.repo.p)),
        patch("app.services.prescriptions.duplicate_candidates", AsyncMock(return_value=[])),
        patch("app.services.prescriptions.prescription_detail", lambda *a, **k: "ok"),
    ):
        return service, await service.confirm(1, 7, body)


PLAIN = {"name": "코푸시럽"}


BAG_BRAND_FIX = {"name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}  # 코드 없이 상표를 고침 → required
CONFLICT = {"name": "토브렉스점안액"}  # 보정 없음, 코드는 토브라덱스 → required


def stored_with(mid, snapshot, code):
    return SimpleNamespace(**{**vars(med(snapshot["name"], snapshot, code)), "id": mid})


async def test_direct_confirm_without_check_of_required_names_is_422():
    meds = [stored_with(1, BAG_BRAND_FIX, None), stored_with(2, CONFLICT, TOBRADEX), stored_with(3, RIGHT_FIX, TOBREX)]
    body = confirm_body((1, "맥시부펜시럽", False), (2, "토브렉스점안액", False), (3, "토브렉스0.3%점안액", False))
    service = PrescriptionService()
    service.repo = FakeRepo(PrescriptionStatus.OCR_DONE, meds)
    with (
        patch("app.services.prescriptions.in_transaction", no_transaction),
        patch.object(service, "_lock_for_confirm", AsyncMock(return_value=service.repo.p)),
        pytest.raises(HTTPException) as e,
    ):
        await service.confirm(1, 7, body)
    assert e.value.status_code == 422
    # 코드로 같은 제품이 확인된 보정(notice)은 묻지 않는다
    assert e.value.detail == "약 이름을 확인해 주세요: 맥시부펜시럽, 토브렉스점안액"
    # 검증에 실패하면 아무것도 저장하지 않는다
    assert service.repo.updated == [] and not hasattr(service.repo, "saved")


async def test_notice_level_corrections_confirm_without_check():
    meds = [stored_with(1, RIGHT_FIX, TOBREX), stored_with(3, PLAIN, None)]
    body = confirm_body((1, "토브렉스0.3%점안액", False), (3, "코푸시럽", False))
    service, result = await run_confirm(PrescriptionStatus.OCR_DONE, meds, body)
    assert result == "ok"
    assert service.repo.saved["status"] == PrescriptionStatus.CONFIRMED


async def test_confirm_after_required_names_checked():
    meds = [stored_with(1, BAG_BRAND_FIX, None), stored_with(2, CONFLICT, TOBRADEX)]
    body = confirm_body((1, "맥시부펜시럽", True), (2, "토브렉스점안액", True))
    service, result = await run_confirm(PrescriptionStatus.OCR_DONE, meds, body)
    assert result == "ok"
    assert all("name_checked" not in v for v in service.repo.updated)


async def test_plain_medications_need_no_name_check():
    _, result = await run_confirm(PrescriptionStatus.OCR_DONE, [stored(3, PLAIN)], confirm_body((3, "코푸시럽", False)))
    assert result == "ok"


async def test_reconfirming_confirmed_prescription_does_not_ask_again():
    body = confirm_body((1, "맥시부펜시럽", False))
    _, result = await run_confirm(PrescriptionStatus.CONFIRMED, [stored_with(1, BAG_BRAND_FIX, None)], body)
    assert result == "ok"


def test_name_checked_defaults_to_false_for_old_clients():
    body = PrescriptionConfirmRequest(
        diagnosis_user_input="결막염",
        medications=[
            {"medication_id": 1, "name": "토브렉스0.3%점안액", "route": "EXTERNAL", "dosage_form": "EYE_DROP"}
        ],
    )
    assert body.medications[0].name_checked is False
