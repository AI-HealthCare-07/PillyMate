"""화면 자동 테스트용 서버: 팀 앱 그대로 + 모의 OCR·LLM. 운영 이미지에는 들어가지 않는다(app/Dockerfile은 app·ocr만 복사).

바깥 서비스 키를 비우고 시작해 유료 호출이나 메일·푸시가 나갈 수 없다. DB 이름이 `_e2e`로 끝나지 않으면 켜지지 않는다.
"""

import os
import tempfile

for _key in (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "MFDS_API_KEY",
    "DATA_GO_KR_KEY",
    "HIRA_DISEASE_API_KEY",
    "KDCA_HEALTH_API_KEY",
    "CLOVA_OCR_URL",
    "CLOVA_OCR_SECRET",
    "KAKAO_REST_API_KEY",
    "KAKAO_ADMIN_KEY",
    "SMTP_HOST",
    "VAPID_PRIVATE_KEY",
):
    os.environ[_key] = ""
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="pillymate-e2e-")

import json  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import ocr.ocr_pipeline as ocr_pipeline  # noqa: E402
from app.core import config  # noqa: E402
from app.main import app  # noqa: E402
from app.models.medication_dose_logs import MedicationDoseLog  # noqa: E402
from app.models.medications import Medication  # noqa: E402
from app.models.prescriptions import Prescription  # noqa: E402
from app.services.guide import llm_client  # noqa: E402
from e2e.server.seed import seed  # noqa: E402

if not config.DB_NAME.endswith("_e2e"):
    raise RuntimeError("화면 자동 테스트는 이름이 _e2e로 끝나는 DB에서만 켤 수 있어요 (DB_NAME).")

# 팀 OCR 테스트에 있는 가상 처방전 24번의 저장된 CLOVA 응답 (필요시 '1일 최대 3회' 약 2개)
OCR_RESPONSE = Path(__file__).parents[2] / "ocr/tests/clova_responses_pediatric_5th/rx5_24_photo.json"
PRINTED_DATE = "2026년12월7일"
LLM_SECONDS = 0.5
llm_calls: list[list[int]] = []


def fake_ocr(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
    """처방일만 오늘로 바꾼다. 복용 기간 안이어야 홈에 일정이 보인다."""
    fields = json.loads(OCR_RESPONSE.read_text(encoding="utf-8"))["fields"]
    today = datetime.now(tz=config.TIMEZONE)
    for field in fields:
        if field["inferText"] == PRINTED_DATE:
            field["inferText"] = f"{today.year}년{today.month}월{today.day}일"
    return fields


def fake_llm(_system: str, user: str) -> dict[str, Any]:
    ids = sorted({int(i) for i in re.findall(r'"medication_id":\s*(\d+)', user)})
    llm_calls.append(ids)
    time.sleep(LLM_SECONDS)
    return {
        "summary": "모의 응답이에요. 처방대로 먹여 주세요.",
        "medications": [
            {
                "medication_id": i,
                "purpose": "처방받은 약이에요.",
                "how_to_give": ["처방받은 대로 먹여요."],
                "cautions": ["이상하면 약사에게 물어봐요."],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
            for i in ids
        ],
        "home_care_picks": [],
    }


llm_client.call_haiku = fake_llm
ocr_pipeline.request_clova_ocr = fake_ocr
ocr_pipeline.ClovaCredentials.from_environment = classmethod(lambda cls: cls("mock", "mock"))


@app.post("/e2e/seed")
async def make_seed(prescriptions: int = 1) -> dict[str, Any]:
    return await seed(prescriptions)


@app.get("/e2e/prescriptions/{prescription_id}")
async def stored(prescription_id: int) -> dict[str, Any]:
    """DB에 저장된 값 그대로. 화면 문구가 아니라 저장 결과를 확인할 때 쓴다."""
    medications = await Medication.filter(prescription_id=prescription_id).order_by("id")
    doses = await MedicationDoseLog.filter(medication__prescription_id=prescription_id).order_by("id")
    prescription = await Prescription.get(id=prescription_id)
    ids = {m.id for m in medications}
    return {
        "symptom_notes": prescription.symptom_notes,
        "medications": [
            {
                "name": m.name,
                "as_needed": m.as_needed,
                "daily_count": m.daily_count,
                "max_daily_count": m.max_daily_count,
            }
            for m in medications
        ],
        "doses": [
            {"medication_id": d.medication_id, "date": str(d.dose_date), "slot": d.slot, "is_taken": d.is_taken}
            for d in doses
        ],
        "llm_calls": sum(bool(ids & set(call)) for call in llm_calls),
    }
