"""처방전에 같은 처방의 약봉투 더하기 (POST /prescriptions/{id}/pill-bag).

- 처방 1건 = 처방전 최대 1장 + 약봉투 최대 1장. 약봉투로 올린 처방·확인을 마친 처방·이미 더한 처방은 409.
- 약봉투 약을 처방전 약과 이름으로 짝지어 약국 안내(pharmacy_info)를 붙이고, 처방전에서 비어 있던 칸만 채운다.
- 두 문서 값이 다르면 바꾸지 않고 알려 주며, 확정 뒤에도 다르면 가이드에서 그 약의 약사 확인을 켠다.
- 약봉투 사진은 저장하지 않는다.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest
from httpx import ASGITransport, AsyncClient, Response
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.services.guide.service import generate_guide, record_of
from app.services.pill_bag_attach import (
    MatchKind,
    _updated_snapshot,
    check_pairs,
    fill_plan,
    match_kind,
    medication_mismatches,
    mismatch_reason,
    mismatched_fields,
    pair_medications,
    same_medicine,
)
from app.services.prescriptions import guide_inputs
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.prescription_registration_apis.test_pdf_first_page_to_jpeg import make_pdf
from app.tests.prescription_registration_apis.test_prescription_registration_api import (
    IMAGE_KEY,
    PNG_BYTES,
    login,
    make_child,
    retake_message,
    upload,
)
from ocr.ocr_pipeline import build_result_from_fields

OCR_TESTS = Path(__file__).resolve().parents[3] / "ocr" / "tests"
REGISTRATION = "app.services.prescription_registration"
ATTACH = "app.services.pill_bag_attach"


def _sample(name: str, source_type: str) -> dict[str, Any]:
    folder = "clova_responses_pediatric_3rd" if name.startswith(("rx3_", "bag3_")) else "clova_responses"
    path = next((OCR_TESTS / folder).glob(f"{name}_*.json"))
    return build_result_from_fields(json.loads(path.read_text(encoding="utf-8"))["fields"], source_type)


def _pairs() -> list[tuple[str, str]]:
    out = [(f"rx_{n:02d}", f"bag_{n:02d}") for n in range(1, 16)]
    return out + [(f"rx3_{n:02d}", f"bag3_{n:02d}") for n in range(1, 26)]


# ------------------------------------------------------------------ 짝짓기 (DB 없음)
# 저장된 40쌍 중 OCR 오독(한 글자·앞부분만 같음)이라 '확인 필요'로만 알리는 줄 — 같은 상표의 다른 제품과 글자로 구분할 수 없다
CHECK_LINES = {
    "rx_03": {2: 2},
    "rx_10": {3: 3},
    "rx3_05": {2: 2},
}  # 동페리돈↔돔페리돈, 건조사립↔건조시럽, 풀미코트레스퓰


@pytest.mark.parametrize(("rx_name", "bag_name"), _pairs())
def test_every_sample_pill_bag_medication_finds_its_prescription_line(rx_name: str, bag_name: str):
    """테스트용 처방전·약봉투 40쌍: 약봉투의 약마다 같은 줄의 처방전 약과 짝이 되거나(값 채움) 확인 필요로 잡힌다.
    다른 줄의 약과 짝지어지는 일은 없다."""
    rx, bag = _sample(rx_name, "PRESCRIPTION")["medications"], _sample(bag_name, "PILL_BAG")["medications"]
    sure = pair_medications(rx, bag)
    check = check_pairs(rx, bag, sure)
    assert check == CHECK_LINES.get(rx_name, {})
    assert {**sure, **check} == {i: i for i in range(len(bag))}


def test_unrelated_medicines_are_not_paired():
    rx = [{"name": "타미플루캡슐30밀리그램", "dose_per_time": 2, "total_days": 5}]
    bag = [{"name": "후시딘연고", "dose_per_time": None, "total_days": 7}]
    assert pair_medications(rx, bag) == {}


@pytest.mark.parametrize(
    ("rx_name", "bag_name"),
    [
        ("코푸시럽", "코대원시럽"),  # 이름이 비슷한 다른 약 (유사도 0.67)
        ("유시락스시럽", "코푸시럽"),  # 용량·일수가 같으면 예전 점수로는 0.70
        ("타이레놀정160mg", "타이레놀정80mg"),  # 함량이 다름
        ("아목시실린캡슐250mg", "아목시실린캡슐500mg"),
        ("부루펜시럽", "부루펜정200mg"),  # 제형이 다름
    ],
)
def test_similar_names_of_different_medicines_are_not_paired(rx_name: str, bag_name: str):
    """이름이 비슷하기만 한 다른 약은 같은 용량·일수여도 짝짓지 않는다 (다른 약의 값·약국 안내가 들어가지 않게)."""
    assert same_medicine(rx_name, bag_name) is False
    rx = [{"name": rx_name, "dose_per_time": 5, "total_days": 3}]
    bag = [{"name": bag_name, "dose_per_time": 5, "total_days": 3}]
    assert pair_medications(rx, bag) == {}


@pytest.mark.parametrize(
    ("rx_name", "bag_name"),
    [
        ("세티리진시럽1mg", "세티리진시럽"),  # 함량이 한쪽에만 (rx_02)
        ("오구멘틴듀오시럽228mg", "오구멘틴듀오시럽"),  # 같은 허가 품목
        ("토브렉스0.3%점안액", "토브렉스점안액0.3%"),
    ],
)
def test_same_medicine_written_differently_is_paired(rx_name: str, bag_name: str):
    assert same_medicine(rx_name, bag_name) is True


@pytest.mark.parametrize(
    ("rx_name", "bag_name"),
    [
        ("아모크라네오시럽", "아모크라듀오시럽"),  # 한 글자 다른 다른 제품 (네오 쪽은 허가 색인에 없음)
        ("클래리시드정", "클래리시드엑스엘정"),  # 앞부분만 같은 다른 제품 (둘 다 색인에 없음)
        ("클래리시드정250밀리그램", "클래리시드엑스엘정"),  # 함량이 한쪽에만 있어 함량 비교도 지나감
        ("동페리돈현탁액img", "돔페리돈현탁액"),  # 실제 오독 (rx_03)도 글자로는 위와 구분할 수 없다
        ("클래리시드건조사립125mg", "클래리시드건조시럽"),  # 실제 오독 (rx_10)
        ("풀미코트레스퓰분무용현탁액0.5mg", "풀미코트레스퓰0.5mg"),  # 약봉투가 제형 낱말을 뺌 (rx3_05)
    ],
)
def test_ocr_typo_like_pairs_are_only_flagged_for_check(rx_name: str, bag_name: str):
    """한 글자 다름·앞부분만 같음은 오독일 수도, 같은 상표의 다른 제품일 수도 있다. 값을 채우지 않고 확인 필요로만 알린다."""
    assert match_kind(rx_name, bag_name) == MatchKind.CHECK
    assert same_medicine(rx_name, bag_name) is False
    rx = [{"name": rx_name, "dose_per_time": 5, "total_days": 3}]
    bag = [{"name": bag_name, "dose_per_time": 5, "total_days": 3}]
    assert pair_medications(rx, bag) == {}
    assert check_pairs(rx, bag, {}) == {0: 0}


def _dose_med(confidence=0.95):
    snapshot = {"name": "가나다정", "dose_per_time": 1, "field_confidence": {"name": 0.95, "dose_per_time": confidence}}
    return Medication(name=snapshot["name"], dose_per_time=1, ocr_value_snapshot=snapshot)


@pytest.mark.parametrize(("confidence", "expected"), [(0.95, 0.5), (None, 0.5), (0.4, 0.4)])
def test_low_bag_confidence_marks_kept_value(confidence, expected):
    from app.services.ocr_snapshot import field_checks

    med = _dose_med(confidence)
    bag = {"dose_per_time": 1, "field_confidence": {"dose_per_time": 0.5}}
    med.ocr_value_snapshot = _updated_snapshot(med, bag, {}, None)
    assert med.ocr_value_snapshot["field_confidence"]["dose_per_time"] == expected
    assert field_checks(med)[0] == ["dose_per_time"]


@pytest.mark.parametrize("confidence", [0.9, 0.8, None, "0.5", False])
def test_high_or_missing_bag_confidence_keeps_rx(confidence):
    bag = {"dose_per_time": 1, "field_confidence": {"dose_per_time": confidence}}
    assert _updated_snapshot(_dose_med(), bag, {}, None)["field_confidence"]["dose_per_time"] == 0.95


def test_old_rx_snapshot_not_lowered():
    med = _dose_med()
    del med.ocr_value_snapshot["field_confidence"]
    bag = {"dose_per_time": 1, "field_confidence": {"dose_per_time": 0.5}}
    assert "dose_per_time" not in _updated_snapshot(med, bag, {}, None)["field_confidence"]


@pytest.mark.parametrize(
    ("count", "scores", "low"),
    [
        (4, {"max_daily_count": 0.8}, False),
        (4, {"max_daily_count": 0.79}, True),
        (4, {"max_daily_count": True}, True),
        (4, {"max_daily_count": "0.9"}, True),
        (4, {}, True),
        (4, None, False),
        (None, {}, False),
    ],
)
def test_bag_max_count_low(count, scores, low):
    bag = {"max_daily_count": count, "field_confidence": scores}
    snapshot = _updated_snapshot(_dose_med(), bag, {}, None)
    assert snapshot["pill_bag"].get("max_daily_count_low", False) is low


@pytest.mark.parametrize(("score", "expected"), [(0.6, []), (0.95, ["daily_count"])])
def test_bag_removes_filled_and_blurry_fields_from_question(score, expected):
    med = _dose_med()
    med.ocr_value_snapshot.update(daily_count=3, as_needed_low_fields=["daily_count", "usage"])
    bag = {"daily_count": 3, "usage": "식후", "field_confidence": {"daily_count": score, "usage": 0.6}}
    snapshot = _updated_snapshot(med, bag, {"usage": "식후"}, None)
    assert snapshot["as_needed_low_fields"] == expected


def test_mismatch_names_merged():
    med = _dose_med(0.4)
    med.ocr_value_snapshot.update(number_mismatch_fields=["total_days"], max_daily_count=3, unit="정")
    bag = {
        "dose_per_time": 1,
        "daily_count": 2,
        "max_daily_count": 3,
        "unit": None,
        "total_days": 5,
        "number_mismatch_fields": ["daily_count", "dose_per_time", "max_daily_count", "unit"],
        "field_confidence": {
            "dose_per_time": 0.5,
            "daily_count": 0.6,
            "max_daily_count": 0.7,
            "unit": 0.4,
            "total_days": 0.5,
        },
    }
    snapshot = _updated_snapshot(med, bag, {"daily_count": 2}, None, ["max_daily_count"])
    assert snapshot["number_mismatch_fields"] == ["daily_count", "dose_per_time", "total_days"]
    assert snapshot["field_confidence"] == {
        "name": 0.95,
        "daily_count": 0.6,
        "dose_per_time": 0.4,
        "max_daily_count": 0.7,
    }


@pytest.mark.parametrize(("rx", "bag"), [(False, True), (True, False)])
def test_bag_adds_as_needed_check_without_clearing_it(rx, bag):
    med = _dose_med()
    med.ocr_value_snapshot["as_needed_check"] = rx
    assert _updated_snapshot(med, {"as_needed_check": bag}, {}, None)["as_needed_check"] is True


@pytest.mark.parametrize(
    ("bag_as_needed", "uncertain", "current", "differs"),
    [
        (False, True, True, False),  # 약봉투 용법이 불확실하면 보호자의 필요시 답과 다르다고 하지 않는다
        (False, False, True, True),
        (True, False, False, True),
    ],
)
def test_uncertain_bag_is_not_compared_on_as_needed(bag_as_needed, uncertain, current, differs):
    med = _dose_med()
    bag = {"name": med.name, "dose_per_time": 2, "as_needed": bag_as_needed, "as_needed_check": uncertain}
    med.ocr_value_snapshot = _updated_snapshot(med, bag, {}, None)
    med.as_needed = current
    mismatches = medication_mismatches(med)
    assert ("as_needed" in mismatches) is differs
    assert "dose_per_time" in mismatches  # 숫자가 다른 칸은 그대로 알린다


@pytest.mark.parametrize(
    ("rx_name", "bag_name", "kind"),
    [
        ("오구멘틴듀오시럽228", "오구멘틴듀오시럽228.5mg/5ml", MatchKind.CHECK),  # 소수점 아래와 단위가 빠짐
        ("오구멘틴듀오시럽228", "오구멘틴듀오시럽228mg/5ml", MatchKind.SAME),
        ("타이레놀정500", "타이레놀정160mg", None),  # 단위가 없어도 숫자가 다르면 다른 약
        ("타세놀8시간이알서방정650mg", "타세놀8시간이알서방정325mg", None),  # 상표 속 '8'은 함량이 아니다
        ("글루코반스정500/2.5mg", "글루코반스정500/5mg", None),  # 복합제는 뒤 숫자까지 본다
        ("글루코반스정500/2.5", "글루코반스정500/5mg", None),  # 한쪽에 단위가 없어도 뒤 숫자까지 본다 (#295 리뷰)
        ("글루코반스정500/2.5", "글루코반스정500/2.5mg", MatchKind.SAME),
        ("글루코반스정500/2.5mg", "글루코반스정500mg/2.5mg", MatchKind.SAME),  # 단위를 앞 숫자에도 붙인 표기
        ("시험정1,000/5mg", "시험정2,000/5mg", None),  # 천 단위 쉼표
        ("오구멘틴듀오시럽228mg/5ml", "오구멘틴듀오시럽228mg", MatchKind.SAME),  # 농도는 복합제가 아니다
    ],
)
def test_strength_is_compared_like_name_check(rx_name: str, bag_name: str, kind: MatchKind | None):
    assert match_kind(rx_name, bag_name) == kind
    assert match_kind(bag_name, rx_name) == kind


def test_regular_medicine_does_not_take_max_daily_count_from_bag():
    """정기약에는 하루 최대 횟수를 채우지 않는다 (확정할 때 null로 덮여 '채웠다'는 안내만 남는다)."""
    regular = Medication(name="코푸시럽", as_needed=False, daily_count=3, max_daily_count=None, ocr_value_snapshot={})
    as_needed = Medication(
        name="세토펜현탁액", as_needed=True, daily_count=None, max_daily_count=None, ocr_value_snapshot={}
    )
    bag = {"name": "코푸시럽", "as_needed": True, "max_daily_count": 3}
    assert "max_daily_count" not in fill_plan(regular, bag)
    assert fill_plan(as_needed, {**bag, "name": "세토펜현탁액"})["max_daily_count"] == 3


def test_read_prescription_unit_is_not_overwritten():
    snapshot = {"unit": "정", "unit_source": "read"}
    med = Medication(name="마그밀정", unit="정", ocr_value_snapshot=snapshot)
    bag = {"name": "마그밀정", "unit": "포", "unit_source": "read"}
    assert "unit" not in fill_plan(med, bag)
    assert "unit" in mismatched_fields(snapshot, bag)


def test_mismatch_reason_reads_naturally():
    assert mismatch_reason(["dose_per_time"]) == "처방전과 약봉투의 1회 용량이 달라요"
    assert mismatch_reason(["daily_count", "total_days"]) == "처방전과 약봉투의 하루 횟수·일수가 달라요"
    assert mismatch_reason([]) is None


def test_mismatch_only_when_both_documents_have_a_value():
    rx = {"dose_per_time": 5.0, "daily_count": 3, "total_days": 3, "as_needed": False, "unit": "mL"}
    same = {"dose_per_time": 5.0, "daily_count": 3, "total_days": None, "as_needed": False, "unit": "mL"}
    assert mismatched_fields(rx, same) == []
    other = {**same, "dose_per_time": 4.0, "as_needed": True, "unit": "mL"}
    assert mismatched_fields(rx, other) == ["dose_per_time", "as_needed"]


# ------------------------------------------------------------------ 커밋 2: 약봉투 하루 최대 횟수 채우기·불일치
def _moved_max_count_med():
    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79, "usage": 0.99},
    }
    return Medication(
        name="신비아시럽",
        as_needed=True,
        daily_count=None,
        max_daily_count=3,
        usage="발열 시 4시간 이상 간격",
        ocr_value_snapshot=snapshot,
    )


def test_bag_max_count_same_as_moved_value_only_confirms():
    """옮긴 최대 횟수(3, 신뢰도 0.79)가 약봉투 값(3)과 같으면 값은 두고 신뢰도만 확정한다. 채운 칸(filled)에는 넣지 않는다."""
    from app.services.ocr_snapshot import field_checks
    from app.services.pill_bag_attach import confirm_plan, is_moved_max_daily_count

    med = _moved_max_count_med()
    bag = {
        "name": "신비아시럽",
        "as_needed": True,
        "max_daily_count": 3,
        "field_confidence": {"name": 0.99, "max_daily_count": 0.98},
    }
    assert is_moved_max_daily_count(med) is True
    plan = fill_plan(med, bag)
    confirmed = confirm_plan(med, bag)
    assert "max_daily_count" not in plan
    assert confirmed == ["max_daily_count"]
    med.ocr_value_snapshot = _updated_snapshot(med, bag, plan, "2026-12-16", confirmed)
    assert med.ocr_value_snapshot["max_daily_count"] == 3
    assert med.ocr_value_snapshot["field_confidence"]["max_daily_count"] == 0.98
    assert "max_daily_count" not in med.ocr_value_snapshot["pill_bag"]["filled"]
    assert med.ocr_value_snapshot["pill_bag"]["confirmed"] == ["max_daily_count"]
    assert "max_daily_count" not in (field_checks(med)[0] or [])
    assert "max_daily_count" not in medication_mismatches(med)


def test_bag_max_count_different_from_moved_value_is_reported_not_replaced():
    """옮긴 최대 횟수(3)와 약봉투 값(4)이 다르면 덮어쓰지 않는다. 처방전 값과 '확인 필요'가 남고 불일치로 알린다."""
    from app.services.ocr_snapshot import field_checks
    from app.services.pill_bag_attach import confirm_plan

    med = _moved_max_count_med()
    bag = {
        "name": "신비아시럽",
        "as_needed": True,
        "max_daily_count": 4,
        "field_confidence": {"name": 0.99, "max_daily_count": 0.98},
    }
    plan = fill_plan(med, bag)
    confirmed = confirm_plan(med, bag)
    assert "max_daily_count" not in plan
    assert confirmed == []
    med.ocr_value_snapshot = _updated_snapshot(med, bag, plan, "2026-12-16", confirmed)
    assert med.max_daily_count == 3
    assert med.ocr_value_snapshot["max_daily_count"] == 3
    assert med.ocr_value_snapshot["field_confidence"]["max_daily_count"] == 0.79
    assert med.ocr_value_snapshot["pill_bag"]["max_daily_count"] == 4
    assert "confirmed" not in med.ocr_value_snapshot["pill_bag"]
    assert "max_daily_count" in (field_checks(med)[0] or [])
    assert "max_daily_count" in medication_mismatches(med)


def test_printed_max_count_is_reported_not_replaced():
    """처방전에 '1일 최대 3회'가 찍혔으면 신뢰도가 낮아도(0.7) 약봉투 값(2)으로 덮지 않고 불일치로 알린다."""
    from app.services.pill_bag_attach import is_moved_max_daily_count

    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "필요시 1일 최대 3회",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.7, "usage": 0.99},
    }
    med = Medication(
        name="신비아시럽",
        as_needed=True,
        daily_count=None,
        max_daily_count=3,
        usage="필요시 1일 최대 3회",
        ocr_value_snapshot=snapshot,
    )
    bag = {
        "name": "신비아시럽",
        "as_needed": True,
        "max_daily_count": 2,
        "field_confidence": {"max_daily_count": 0.99},
    }
    assert is_moved_max_daily_count(med) is False
    assert "max_daily_count" not in fill_plan(med, bag)
    assert "max_daily_count" in mismatched_fields({"as_needed": True, "max_daily_count": 3}, bag)


def test_edited_max_count_is_not_replaced():
    """보호자가 이미 4로 고친 최대 횟수는 옮긴 값으로 보지 않아 약봉투 값으로 덮지 않는다."""
    from app.services.pill_bag_attach import is_moved_max_daily_count

    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79},
    }
    med = Medication(
        name="신비아시럽",
        as_needed=True,
        daily_count=None,
        max_daily_count=4,
        usage="발열 시 4시간 이상 간격",
        ocr_value_snapshot=snapshot,
    )
    bag = {"name": "신비아시럽", "as_needed": True, "max_daily_count": 5}
    assert is_moved_max_daily_count(med) is False
    assert "max_daily_count" not in fill_plan(med, bag)


def test_bag_without_max_count_keeps_moved_value():
    """약봉투에 하루 최대 횟수가 없으면 처방전의 옮긴 값과 '확인 필요'가 그대로 남는다."""
    from app.services.ocr_snapshot import field_checks

    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79},
    }
    med = Medication(
        name="신비아시럽",
        as_needed=True,
        daily_count=None,
        max_daily_count=3,
        usage="발열 시 4시간 이상 간격",
        ocr_value_snapshot=snapshot,
    )
    bag = {"name": "신비아시럽", "as_needed": True, "max_daily_count": None}
    assert "max_daily_count" not in fill_plan(med, bag)
    assert "max_daily_count" in (field_checks(med)[0] or [])


# ------------------------------------------------------------------ API
async def _attach(
    headers: dict[str, str],
    prescription_id: int,
    bag_result: Any,
    image: bytes = PNG_BYTES,
    content_type: str = "image/png",
) -> Response:
    run_ocr = bag_result if isinstance(bag_result, Mock) else Mock(return_value=bag_result)
    if isinstance(bag_result, Exception):
        run_ocr.side_effect = bag_result
    with patch(f"{ATTACH}.run_ocr", run_ocr):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            return await client.post(
                f"/api/v1/prescriptions/{prescription_id}/pill-bag",
                headers=headers,
                files={"image": ("bag.png", image, content_type)},
            )


class TestPillBagAttachAPI(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.storage = {
            "upload_image": Mock(return_value=IMAGE_KEY),
            "delete_image": Mock(),
            "get_presigned_url": Mock(return_value="https://example.com/rx.png"),
        }
        self.patches = [patch(f"{REGISTRATION}.{name}", mock) for name, mock in self.storage.items()]
        for patcher in self.patches:
            patcher.start()

    async def asyncTearDown(self) -> None:
        for patcher in self.patches:
            patcher.stop()
        await super().asyncTearDown()

    async def _register(self, email: str, rx_name: str = "rx_01", source_type: str = "PRESCRIPTION"):
        headers = await login(email)
        child = await make_child(email)
        result = _sample(rx_name, source_type)
        with patch(f"{REGISTRATION}.run_ocr", Mock(return_value=result)):
            if source_type == "PRESCRIPTION":
                response = await upload(headers, child.id)
            else:
                async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
                    response = await client.post(
                        "/api/v1/prescriptions",
                        headers=headers,
                        data={"child_id": str(child.id), "source_type": source_type},
                        files={"image": ("bag.png", PNG_BYTES, "image/png")},
                    )
        assert response.status_code == status.HTTP_201_CREATED, response.text
        self.storage["upload_image"].reset_mock()
        return headers, response.json()["prescription_id"]

    async def test_pill_bag_pdf_is_read_as_jpeg(self) -> None:
        headers, pid = await self._register("bag-pdf@example.com", "rx_05")
        run_ocr = Mock(return_value=_sample("bag_05", "PILL_BAG"))
        response = await _attach(headers, pid, run_ocr, image=make_pdf((595, 842)), content_type="application/pdf")

        assert response.status_code == status.HTTP_200_OK
        assert run_ocr.call_args.args[0].startswith(b"\xff\xd8\xff")
        self.storage["upload_image"].assert_not_called()

    async def test_pill_bag_adds_pharmacy_info_and_fills_blank_cells(self) -> None:
        headers, pid = await self._register("bag-ok@example.com", "rx_05")
        versions = "/api/v1/children/versions"
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            before = (await client.get(versions, headers=headers)).json()
        response = await _attach(headers, pid, _sample("bag_05", "PILL_BAG"))
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            after = (await client.get(versions, headers=headers)).json()
        # 약 칸을 채우면 함께 돌보는 보호자 화면도 다시 받아야 한다
        assert [c["records"] for c in after.values()] != [c["records"] for c in before.values()]

        assert response.status_code == status.HTTP_200_OK, response.text
        body = response.json()
        assert [m["name"] for m in body["matched"]] == ["로코이드크림0.1%", "엘리델크림1%", "유시락스시럽"]
        assert body["unmatched_bag_names"] == []
        detail = body["prescription"]
        assert detail["pill_bag_attached"] is True
        assert detail["pill_bag_dispensed_date"] == "2026-11-08"
        assert all(m["pill_bag_checked"] for m in detail["medications"])
        # 약봉투 사진은 저장하지 않는다
        self.storage["upload_image"].assert_not_called()

        meds = await Medication.filter(prescription_id=pid).order_by("id")
        bag = _sample("bag_05", "PILL_BAG")["medications"]
        for med, bag_med in zip(meds, bag, strict=True):
            assert med.ocr_value_snapshot["pharmacy_info"] == bag_med["pharmacy_info"]
            assert med.ocr_value_snapshot["pill_bag"]["dispensed_date"] == "2026-11-08"
            assert med.is_user_edited is False
        # 처방전에서 읽은 1회 양(크림 1)은 약봉투가 비어 있어도(적당량) 그대로 둔다
        assert float(meds[0].dose_per_time) == 1.0

    async def test_bag_fills_only_blank_prescription_cells(self) -> None:
        headers, pid = await self._register("bag-fill@example.com", "rx_01")
        seto = (await Medication.filter(prescription_id=pid).order_by("id"))[3]
        seto.max_daily_count = None
        seto.usage = None
        await seto.save()
        bag = _sample("bag_01", "PILL_BAG")
        bag["medications"][3]["usage"] = "필요시 간격 4시간"
        bag["medications"][3]["max_daily_count"] = 5

        response = await _attach(headers, pid, bag)

        assert response.status_code == status.HTTP_200_OK, response.text
        seto = await Medication.get(id=seto.id)
        assert seto.usage == "필요시 간격 4시간"
        assert seto.max_daily_count == 5
        assert seto.total_days == 3  # 처방전 값이 있으면 약봉투(비어 있음)로 지우지 않는다
        assert {"usage", "max_daily_count"} <= set(seto.ocr_value_snapshot["pill_bag"]["filled"])
        assert seto.ocr_value_snapshot["usage"] == "필요시 간격 4시간"  # 고치지 않은 칸이 '고친 칸'으로 잡히지 않게

    async def test_different_values_are_reported_not_overwritten(self) -> None:
        headers, pid = await self._register("bag-diff@example.com", "rx_02")
        bag = _sample("bag_02", "PILL_BAG")
        bag["medications"][1]["dose_per_time"] = 5.0  # 부루펜시럽: 처방전 6.6667

        body = (await _attach(headers, pid, bag)).json()

        ibu = next(m for m in body["matched"] if m["name"] == "부루펜시럽")
        assert ibu["mismatched"] == ["dose_per_time"]
        med = next(m for m in body["prescription"]["medications"] if m["name"] == "부루펜시럽")
        assert med["dose_per_time"] == pytest.approx(6.6667)
        assert med["pill_bag_mismatches"] == ["dose_per_time"]

    async def test_second_pill_bag_is_refused(self) -> None:
        headers, pid = await self._register("bag-twice@example.com")
        assert (await _attach(headers, pid, _sample("bag_01", "PILL_BAG"))).status_code == status.HTTP_200_OK
        response = await _attach(headers, pid, _sample("bag_01", "PILL_BAG"))
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json()["detail"] == "이 처방에는 약봉투를 이미 더했어요."

    async def test_pill_bag_prescription_cannot_take_another_pill_bag(self) -> None:
        headers, pid = await self._register("bag-bag@example.com", "bag_01", source_type="PILL_BAG")
        response = await _attach(headers, pid, _sample("bag_01", "PILL_BAG"))
        assert response.status_code == status.HTTP_409_CONFLICT

    async def test_confirmed_prescription_is_refused(self) -> None:
        headers, pid = await self._register("bag-confirmed@example.com")
        await Prescription.filter(id=pid).update(status=PrescriptionStatus.CONFIRMED)
        response = await _attach(headers, pid, _sample("bag_01", "PILL_BAG"))
        assert response.status_code == status.HTTP_409_CONFLICT

    async def test_bag_of_another_prescription_changes_nothing(self) -> None:
        headers, pid = await self._register("bag-other@example.com", "rx_06")
        before = [m.ocr_value_snapshot for m in await Medication.filter(prescription_id=pid).order_by("id")]
        response = await _attach(headers, pid, _sample("bag_05", "PILL_BAG"))  # 크림·시럽 ↔ 타미플루·부루펜정·코푸시럽

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert "같은 처방" in response.json()["detail"]
        after = [m.ocr_value_snapshot for m in await Medication.filter(prescription_id=pid).order_by("id")]
        assert after == before

    async def test_similar_name_different_medicine_is_reported_not_filled(self) -> None:
        """약봉투의 '코대원시럽'은 처방전 '코푸시럽'과 용량·일수가 같아도 짝짓지 않고 처방전에 없는 약으로 알린다."""
        headers, pid = await self._register("bag-similar@example.com", "rx_06")
        cofu = (await Medication.filter(prescription_id=pid).order_by("id"))[2]
        cofu.usage = None
        await cofu.save()
        before = cofu.ocr_value_snapshot
        bag = _sample("bag_06", "PILL_BAG")
        bag["medications"][2]["name"] = "코대원시럽"
        bag["medications"][2]["usage"] = "식후 30분"

        response = await _attach(headers, pid, bag)

        assert response.status_code == status.HTTP_200_OK, response.text
        body = response.json()
        assert [m["name"] for m in body["matched"]] == ["타미플루캡슐30밀리그램", "부루펜정200밀리그램"]
        assert body["unmatched_bag_names"] == ["코대원시럽"]
        cofu = await Medication.get(id=cofu.id)
        assert cofu.usage is None  # 다른 약의 용법을 채우지 않는다
        assert cofu.ocr_value_snapshot == before  # 약국 안내·약봉투 값도 붙이지 않는다

    async def test_typo_like_medicine_is_flagged_not_filled(self) -> None:
        """약봉투의 '타미플루캅슐'(한 글자 다름)은 같은 약인지 확실하지 않아 값·약국 안내를 넣지 않고 needs_check로 알린다."""
        headers, pid = await self._register("bag-check@example.com", "rx_06")
        tami = (await Medication.filter(prescription_id=pid).order_by("id"))[0]
        before = tami.ocr_value_snapshot
        bag = _sample("bag_06", "PILL_BAG")
        bag["medications"][0]["name"] = "타미플루캅슐30mg"

        response = await _attach(headers, pid, bag)

        assert response.status_code == status.HTTP_200_OK, response.text
        body = response.json()
        assert [m["name"] for m in body["matched"]] == ["부루펜정200밀리그램", "코푸시럽"]
        assert body["needs_check"] == [
            {"medication_id": tami.id, "name": "타미플루캡슐30밀리그램", "bag_name": "타미플루캅슐30mg"}
        ]
        assert body["unmatched_bag_names"] == []
        assert (await Medication.get(id=tami.id)).ocr_value_snapshot == before
        tami_out = next(m for m in body["prescription"]["medications"] if m["medication_id"] == tami.id)
        assert tami_out["pill_bag_checked"] is False

    async def test_bag_with_only_similar_name_medicine_changes_nothing(self) -> None:
        headers, pid = await self._register("bag-similar-only@example.com", "rx_06")
        before = [m.ocr_value_snapshot for m in await Medication.filter(prescription_id=pid).order_by("id")]
        bag = _sample("bag_06", "PILL_BAG")
        bag["medications"] = [{**bag["medications"][2], "name": "코대원시럽"}]

        response = await _attach(headers, pid, bag)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        after = [m.ocr_value_snapshot for m in await Medication.filter(prescription_id=pid).order_by("id")]
        assert after == before

    async def test_blurry_bag_asks_for_retake(self) -> None:
        headers, pid = await self._register("bag-blur@example.com")
        bag = _sample("bag_01", "PILL_BAG")
        for m in bag["medications"]:
            m["confidence"] = 0.4
        with patch(f"{REGISTRATION}.logger") as logger:
            response = await _attach(headers, pid, bag)
        assert "OCR 다시 찍기 (PILL_BAG): 신뢰도 낮음" in retake_message(logger)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["code"] == "OCR_LOW_CONFIDENCE"

    async def test_empty_bag_asks_for_retake(self) -> None:
        headers, pid = await self._register("bag-empty@example.com")
        with patch(f"{REGISTRATION}.logger") as logger:
            response = await _attach(headers, pid, {"medications": []})
        assert retake_message(logger) == "OCR 다시 찍기 (PILL_BAG): 약 표를 찾지 못함"
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["code"] == "OCR_LOW_CONFIDENCE"

    async def test_other_guardian_gets_404(self) -> None:
        _, pid = await self._register("bag-owner@example.com")
        stranger = await login("bag-stranger@example.com")
        response = await _attach(stranger, pid, _sample("bag_01", "PILL_BAG"))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_guide_shows_both_documents_and_flags_remaining_mismatch(self) -> None:
        headers, pid = await self._register("bag-guide@example.com", "rx_02")
        bag = _sample("bag_02", "PILL_BAG")
        bag["medications"][1]["dose_per_time"] = 5.0
        await _attach(headers, pid, bag)

        p = await Prescription.get(id=pid).prefetch_related("child")
        meds = await Medication.filter(prescription_id=pid).order_by("id")
        child_d, prescription_d, meds_d = guide_inputs(p.child, p, meds)
        record = record_of(prescription_d)
        assert [d["type"] for d in record["documents"]] == ["처방전", "약봉투"]
        assert record["cross_check"]["done"] is True
        assert record["cross_check"]["mismatch_count"] == 1

        def no_llm(_s: str, _u: str) -> str:
            raise ValueError("LLM 없이 기본 가이드")

        prescription_d["diagnosis_user_input"] = "감기"
        guide = generate_guide(child_d, prescription_d, meds_d, references={}, call_llm=no_llm)
        ibu = next(m for m in guide["medications"] if m["name"].startswith("부루펜"))
        assert ibu["pharmacist_check"]["needed"] is True
        assert "약봉투" in ibu["pharmacist_check"]["reason"]
