"""처방 응답의 질병분류기호별 병명 칸(diagnosis_codes) — DB 없이 확인하는 부분.

API로 세 응답(등록·상세·확정)에 실제로 나오는지는 app/tests/prescription_apis/test_diagnosis_codes_response_api.py (DB 필요).
"""

import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.dtos.diagnosis_codes import DiagnosisCodeResponse
from app.dtos.prescription_query import PrescriptionDetailResponse as QueryDetailResponse
from app.dtos.prescription_registration import PrescriptionRegistrationResponse
from app.dtos.prescriptions import PrescriptionDetailResponse as ConfirmDetailResponse
from app.models.prescriptions import PrescriptionStatus, SourceType
from app.services.diagnosis_code_names import diagnosis_codes_response
from app.services.prescriptions import prescription_detail

REPO_ROOT = Path(__file__).resolve().parents[3]  # app 패키지가 설치돼 있지 않아 저장소 루트에서 import한다

J00 = {
    "code": "J00",
    "easy_name": "감기(급성 비인두염)",
    "official_name": "급성 비인두염[감기]",
    "official_name_code": "J00",
    "known": True,
}
UNKNOWN = {"code": "J0G9", "easy_name": None, "official_name": None, "official_name_code": None, "known": False}
# 코드표에 없는 코드: 공식 병명은 위 코드 S800의 것이고, 그 코드를 함께 준다 (#157 리뷰)
PARENT_NAME = {
    "code": "S8000",
    "easy_name": None,
    "official_name": "무릎의 타박상",
    "official_name_code": "S800",
    "known": False,
}


def test_response_lists_each_code_in_order():
    got = [c.model_dump() for c in diagnosis_codes_response("J00,J0G9,S8000")]
    assert got == [J00, UNKNOWN, PARENT_NAME]


@pytest.mark.parametrize("extracted", [None, "", " , "])
def test_response_is_empty_without_codes(extracted):
    assert diagnosis_codes_response(extracted) == []


def test_response_fields_are_fixed_and_required():
    fields = DiagnosisCodeResponse.model_fields
    assert list(fields) == ["code", "easy_name", "official_name", "official_name_code", "known"]
    assert all(f.is_required() for f in fields.values())


@pytest.mark.parametrize("dto", [QueryDetailResponse, ConfirmDetailResponse, PrescriptionRegistrationResponse])
def test_prescription_responses_require_diagnosis_codes(dto):
    field = dto.model_fields["diagnosis_codes"]
    assert field.is_required()
    names = list(dto.model_fields)
    assert names.index("diagnosis_codes") == names.index("diagnosis_extracted") + 1


def test_confirm_detail_builder_fills_diagnosis_codes():
    p = SimpleNamespace(
        id=1,
        child_id=2,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=date(2026, 12, 1),
        hospital_name="해솔소아청소년과의원",
        diagnosis_extracted="J00,J0G9",
        diagnosis_user_input="감기",
        symptom_notes=None,
        created_at=datetime(2026, 12, 1, 9, 0),
    )
    detail = prescription_detail(p, [], False)  # type: ignore[arg-type]
    assert [c.model_dump() for c in detail.diagnosis_codes] == [J00, UNKNOWN]


def test_names_module_still_imports_without_config_or_db():
    """병명 후보 스크립트(Task 7)가 import하므로 DTO를 더해도 설정·DB·FastAPI를 끌어오지 않아야 한다."""
    code = (
        "import sys; import app.services.diagnosis_code_names; "
        "bad = [m for m in ('app.core.config', 'tortoise', 'fastapi') if m in sys.modules]; "
        "print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO_ROOT)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == ""
