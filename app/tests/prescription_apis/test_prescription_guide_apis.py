"""처방 확정·가이드 생성·조회 API 테스트 (테스트용 MySQL DB 'test'에서 돈다).

- 처방 업로드· 실패하는 가짜 LLM'을 넣어 fallback 가이드로 만든다. (API 비용 0)
"""

from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.guardians import Guardian
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.scripts.seed_prescription import confirm_body_example, create_demo_prescription
from app.services.guide import service as guide_service
from app.services.prescriptions import guide_inputs
from app.tests.auth_apis.helpers import verified_signup_payload
from app.tests.prescription_registration_apis.test_pill_bag_attach import _attach

PASSWORD = "pilly1234!"


def offline_generate_guide(child: dict, prescription: dict, medications: list[dict], **_: Any) -> dict:
    def no_llm(system: str, user: str) -> dict:
        raise ValueError("테스트에서는 LLM을 부르지 않아요")

    return guide_service.generate_guide(child, prescription, medications, call_llm=no_llm)


class PrescriptionApiBase(TestCase):
    async def login(self, client: AsyncClient, email: str) -> dict[str, str]:
        signup = await verified_signup_payload(email=email, password=PASSWORD)
        joined = await client.post("/api/v1/auth/signup", json=signup)
        res = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert res.status_code == 200, f"가입 {joined.status_code}: {joined.text}\n로그인 {res.status_code}: {res.text}"
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    async def prepare(self, client: AsyncClient, email: str = "rx@example.com"):
        headers = await self.login(client, email)
        guardian = await Guardian.get(email=email)
        p = await create_demo_prescription(guardian)
        meds = await Medication.filter(prescription_id=p.id).order_by("id")
        return headers, p, meds


class TestConfirmApi(PrescriptionApiBase):
    async def test_duplicate_requires_acknowledgement_of_current_candidates(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            guardian = await Guardian.get(email="rx@example.com")
            other = await create_demo_prescription(guardian)
            body = confirm_body_example(meds)
            url = f"/api/v1/prescriptions/{p.id}/confirm"
            response = await client.put(url, json=body, headers=headers)
            assert response.status_code == 409, response.text
            assert response.json()["detail"]["code"] == "DUPLICATE_PRESCRIPTION"
            assert [c["prescription_id"] for c in response.json()["detail"]["candidates"]] == [other.id]
            assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.OCR_DONE

            # 오래된 확인으로 새 후보를 통과할 수 없다.
            recent = await create_demo_prescription(guardian)
            body["acknowledged_duplicate_ids"] = [other.id]
            response = await client.put(url, json=body, headers=headers)
            assert response.status_code == 409, response.text
            assert {c["prescription_id"] for c in response.json()["detail"]["candidates"]} == {other.id, recent.id}
            assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.OCR_DONE

            body["acknowledged_duplicate_ids"] = [other.id, recent.id]
            response = await client.put(url, json=body, headers=headers)
            assert response.status_code == 200, response.text
            assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.CONFIRMED
            assert (await Prescription.get(id=other.id)).status == PrescriptionStatus.OCR_DONE

    async def prepare_as_needed_question(self, client, count=1):
        headers, p, meds = await self.prepare(client)
        for med in meds[:count]:
            med.ocr_value_snapshot = {**med.ocr_value_snapshot, "as_needed_check": True}
            await med.save(update_fields=["ocr_value_snapshot"])
        return headers, p, meds

    async def test_unanswered_as_needed_saves_nothing(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare_as_needed_question(client, count=2)
            body = confirm_body_example(meds)
            body["medications"][0]["name"] = "  가정  "
            body["medications"][1].update(name="나정", as_needed_checked=False)
            body["medications"].pop()
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)

        assert res.status_code == 422
        assert res.json()["detail"] == "필요할 때만 쓰는 약인지 확인해 주세요: 가정, 나정"
        stored = await Prescription.get(id=p.id)
        assert stored.status == PrescriptionStatus.OCR_DONE
        assert stored.diagnosis_user_input == p.diagnosis_user_input
        assert await Medication.filter(prescription_id=p.id).order_by("id").values_list("name", flat=True) == [
            m.name for m in meds
        ]

    async def test_regular_answer_and_reconfirm_without_answer(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare_as_needed_question(client)
            body = confirm_body_example(meds)
            url = f"/api/v1/prescriptions/{p.id}/confirm"
            body["medications"][0]["as_needed_checked"] = True
            res = await client.put(url, json=body, headers=headers)
            assert res.status_code == 200, res.text
            stored = await Medication.get(id=meds[0].id)
            assert not stored.as_needed and not stored.is_user_edited
            assert stored.ocr_value_snapshot == meds[0].ocr_value_snapshot
            del body["medications"][0]["as_needed_checked"]
            again = await client.put(url, json=body, headers=headers)
            assert again.status_code == 200, again.text

    async def test_as_needed_true_is_an_answer(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare_as_needed_question(client)
            body = confirm_body_example(meds)
            body["medications"][0].update(as_needed=True, daily_count=None)
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == 200, res.text
        assert (await Medication.get(id=meds[0].id)).as_needed is True

    async def test_new_medication_needs_no_as_needed_answer(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare_as_needed_question(client)
            body = confirm_body_example(meds)
            body["medications"][0]["medication_id"] = None
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == 200, res.text
        assert not await Medication.exists(id=meds[0].id)
        assert await Medication.exists(prescription_id=p.id, name=meds[0].name, is_user_edited=True)

    async def test_pill_bag_adds_required_as_needed_question(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            bag_med = {**meds[0].ocr_value_snapshot, "confidence": 0.95, "as_needed_check": True}
            attached = await _attach(headers, p.id, {"medications": [bag_med]})
            assert attached.status_code == 200, attached.text
            assert attached.json()["prescription"]["medications"][0]["as_needed_check"] is True
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == 422
        assert res.json()["detail"] == f"필요할 때만 쓰는 약인지 확인해 주세요: {meds[0].name}"

    async def test_confirm_success_and_user_edited_flag(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][1]["dose_per_time"] = 4.0  # 뮤코펙트 양을 보호자가 고침
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        data = res.json()
        assert data["status"] == "CONFIRMED"
        assert data["diagnosis_user_input"] == "감기, 급성 기관지염"
        assert data["has_guide"] is False
        edited = {m["name"]: m["is_user_edited"] for m in data["medications"]}
        assert edited["뮤코펙트시럽(암브록솔염산염)"] is True
        assert edited["세파클러건조시럽(내복)/60(1)mL/병"] is False  # 4.2 그대로 → 안 고친 것
        assert edited["세토펜현탁액(아세트아미노펜)"] is True  # OCR이 비운 하루 최대 횟수를 채움

    async def test_confirm_add_and_remove_medication(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            removed = body["medications"].pop(2)  # 비오플 삭제
            body["medications"].append(
                {
                    "medication_id": None,
                    "name": "지르텍시럽",
                    "dose_per_time": 2.5,
                    "unit": "mL",
                    "daily_count": 1,
                    "total_days": 5,
                    "as_needed": False,
                    "usage": "1일 1회 자기 전",
                    "route": "ORAL",
                    "dosage_form": "SYRUP",
                }
            )
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        names = [m["name"] for m in res.json()["medications"]]
        assert "지르텍시럽" in names and removed["name"] not in names
        assert not await Medication.exists(id=removed["medication_id"])

    async def test_confirm_without_diagnosis_saves_unknown(self):
        """병명은 필수가 아니다(2026-12-21). 비었거나 '잘 모르겠어요'면 병명 모름(NULL)으로 확정하고, 그 말을 병명으로 저장하지 않는다."""
        for index, said in enumerate((" ", "잘 모르겠어요", "모름"), start=1):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # 병명 저장만 확인하도록 서로 다른 아이의 처방으로 준비한다.
                headers, p, meds = await self.prepare(client, email=f"rx-unknown-{index}@example.com")
                body = confirm_body_example(meds) | {"diagnosis_user_input": said}
                res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text
            assert res.json()["diagnosis_user_input"] is None
            stored = await Prescription.get(id=p.id)
            assert stored.status == PrescriptionStatus.CONFIRMED and stored.diagnosis_user_input is None

    async def test_confirm_as_needed_without_max_is_ok(self):
        """처방전·약봉투에 하루 최대 횟수가 없는 필요시 약도 많아서, 비워도 확정한다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][3]["max_daily_count"] = None
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["medications"][3]["max_daily_count"] is None

    async def test_confirm_as_needed_without_total_days_is_ok(self):
        """필요할 때 먹는 약(해열제 등)은 정해진 복용 기간이 없을 수 있다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            assert body["medications"][3]["as_needed"] is True
            body["medications"][3]["total_days"] = None
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["medications"][3]["total_days"] is None

    async def test_confirm_regular_medication_with_blank_amounts_is_ok(self):
        """OCR이 못 읽은 1회 양·단위·하루 횟수·기간은 보호자가 비워 둔 채로 확정할 수 있다 (명세 7번)."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            assert body["medications"][0]["as_needed"] is False
            blank = {"dose_per_time": None, "unit": None, "daily_count": None, "total_days": None}
            body["medications"][0] |= blank
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        assert {k: res.json()["medications"][0][k] for k in blank} == blank

    async def test_confirm_saves_free_text_usage(self):
        """용법(usage)은 정해진 값 목록이 아니라 문자열이다. 보호자가 직접 적은 글도 그대로 저장한다."""
        free_text = "1일 3회 식후 즉시, 자기 전에는 빼고"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][0]["usage"] = free_text
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["medications"][0]["usage"] == free_text

    async def test_confirm_usage_over_100_chars_422(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][0]["usage"] = "가" * 101
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == 422

    async def test_confirm_medication_without_route_400(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][0]["route"] = None
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert res.json()["detail"] == "필수 항목을 입력해 주세요: medications[0].route"

    async def test_confirm_rule_errors_422(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            url = f"/api/v1/prescriptions/{p.id}/confirm"

            empty = confirm_body_example(meds) | {"medications": []}
            res_empty = await client.put(url, json=empty, headers=headers)

            prn = confirm_body_example(meds)
            prn["medications"][3]["daily_count"] = 3
            res_prn = await client.put(url, json=prn, headers=headers)

            other = confirm_body_example(meds)
            other["medications"][0]["medication_id"] = 999999
            res_other = await client.put(url, json=other, headers=headers)

        assert (res_empty.status_code, res_empty.json()["detail"]) == (422, "약을 1개 이상 입력해 주세요.")
        assert (res_prn.status_code, res_prn.json()["detail"]) == (
            422,
            "필요할 때 쓰는 약은 하루 복용 횟수를 비워 주세요.",
        )
        assert (res_other.status_code, res_other.json()["detail"]) == (422, "이 처방에 없는 약이 포함돼 있어요.")

    async def test_confirm_other_guardian_404_and_no_token_401(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            _, p, meds = await self.prepare(client)
            other_headers = await self.login(client, "other@example.com")
            body = confirm_body_example(meds)
            res_other = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=other_headers)
            res_anon = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body)
        assert res_other.status_code == status.HTTP_404_NOT_FOUND
        assert res_other.json()["detail"] == "처방전을 찾을 수 없어요."
        assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED
        assert res_anon.json()["detail"] == "로그인이 필요해요."

    async def test_confirm_with_item_seq_saves_ingredient(self):
        """S-04에서 제품을 고르면(item_seq) 서버가 허가정보에서 성분을 찾아 저장한다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][3]["item_seq"] = "199800888"  # 세토펜현탁액(아세트아미노펜)
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        picked = res.json()["medications"][3]
        assert (picked["item_seq"], picked["ingredient"]) == ("199800888", "아세트아미노펜")
        saved = await Medication.get(id=picked["medication_id"])
        assert (saved.item_seq, saved.ingredient) == ("199800888", "아세트아미노펜")

    async def test_confirm_without_item_seq_keeps_null(self):
        """제품을 고르지 않은 약(지금 화면)은 두 칸이 비어 있고, 확정은 그대로 된다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            res = await client.put(
                f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
            )

        assert res.status_code == status.HTTP_200_OK, res.text
        assert all(m["item_seq"] is None and m["ingredient"] is None for m in res.json()["medications"])

    async def test_confirm_unknown_item_seq_422(self):
        """허가정보에 없는 번호는 막고, 처방은 확정되지 않은 채로 둔다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            body = confirm_body_example(meds)
            body["medications"][0]["item_seq"] = "000000000"
            res = await client.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)

        assert (res.status_code, res.json()["detail"]) == (422, "목록에 없는 약이 있어요. 약을 다시 골라 주세요.")
        assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.OCR_DONE


@patch("app.services.prescriptions.generate_guide", offline_generate_guide)
class TestGuideApi(PrescriptionApiBase):
    async def test_guide_before_confirm_409(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, _ = await self.prepare(client)
            res = await client.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
        assert res.status_code == status.HTTP_409_CONFLICT
        assert res.json()["detail"] == "처방을 먼저 확정해 주세요."

    async def test_get_guide_before_create_404(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, _ = await self.prepare(client)
            res = await client.get(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
        assert res.status_code == status.HTTP_404_NOT_FOUND
        assert res.json()["detail"] == "아직 만든 가이드가 없어요."

    async def test_full_flow_confirm_create_get(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)

            created = await client.post(f"{base}/guide", headers=headers)
            again = await client.post(f"{base}/guide", headers=headers)
            fetched = await client.get(f"{base}/guide", headers=headers)
            locked = await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)

        assert created.status_code == status.HTTP_201_CREATED, created.text
        assert again.status_code == status.HTTP_200_OK  # 두 번째는 새로 만들지 않음
        assert again.json()["guide_id"] == created.json()["guide_id"]
        assert fetched.json() == created.json()

        content = created.json()["guide_content"]
        # 프론트(guide.jsx)가 읽는 키
        for key in ("schedule", "asNeeded", "howTo", "life", "danger", "summary", "disclaimer"):
            assert key in content
        assert [s["slot"] for s in content["schedule"]] == ["아침", "점심", "저녁"]
        assert ["세파클러건조시럽", "4.2mL", "5일"] in content["schedule"][0]["items"]
        assert "세토펜현탁액" in content["asNeeded"] and "하루 4번" in content["asNeeded"]
        assert len(content["howTo"]) == 4
        assert content["danger"]

        p_after = await Prescription.get(id=p.id)
        assert p_after.status == PrescriptionStatus.GUIDE_DONE
        assert locked.status_code == status.HTTP_409_CONFLICT
        assert locked.json()["detail"] == "가이드를 만든 처방은 수정할 수 없어요."

    async def test_guide_with_as_needed_medication_without_total_days(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            body = confirm_body_example(meds)
            body["medications"][3]["total_days"] = None  # 세토펜(필요할 때) 기간·최대 횟수 없음
            body["medications"][3]["max_daily_count"] = None
            await client.put(f"{base}/confirm", json=body, headers=headers)
            created = await client.post(f"{base}/guide", headers=headers)

        assert created.status_code == status.HTTP_201_CREATED, created.text
        content = created.json()["guide_content"]
        assert "세토펜현탁액" in content["asNeeded"]
        assert "번을 넘기지" not in content["asNeeded"]  # 최대 횟수가 없으면 지어내지 않는다
        assert len(content["howTo"]) == 4

    async def test_guide_unexpected_error_502_keeps_confirmed(self):
        def boom(*args: Any, **kwargs: Any) -> dict:
            raise RuntimeError("예상 못 한 오류")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
            with patch("app.services.prescriptions.generate_guide", boom):
                res = await client.post(f"{base}/guide", headers=headers)

        assert res.status_code == status.HTTP_502_BAD_GATEWAY
        assert res.json()["detail"] == "가이드를 만들지 못했어요. 다시 시도해 주세요."
        assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.CONFIRMED

    async def test_guide_basis_shows_document_and_disease_codes(self):
        """생성 근거(basis)에 문서 종류와 OCR 질병분류기호가 들어간다. 시드 처방: 처방전, J00,J209."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
            created = await client.post(f"{base}/guide", headers=headers)

        assert created.status_code == status.HTTP_201_CREATED, created.text
        basis = created.json()["guide_content"]["detail"]["basis"]
        assert basis["documents"][0]["type"] == "처방전"
        assert basis["diagnosis_codes"] == ["J00", "J209"]
        assert basis["cross_check"]["done"] is False

    async def test_confirm_saves_whether_guardian_checked_codes(self):
        """기호가 있는 처방은 맞아요(true)/달라요(false) 답을 저장하고 상세로 돌려준다. 답이 없으면 422."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)  # 시드 처방: J00,J209
            base = f"/api/v1/prescriptions/{p.id}"
            body = confirm_body_example(meds)
            unanswered = await client.put(
                f"{base}/confirm",
                json={k: v for k, v in body.items() if k != "diagnosis_codes_checked"},
                headers=headers,
            )
            differ = await client.put(
                f"{base}/confirm", json=body | {"diagnosis_codes_checked": False}, headers=headers
            )
            match = await client.put(f"{base}/confirm", json=body | {"diagnosis_codes_checked": True}, headers=headers)

        assert unanswered.status_code == 422, unanswered.text
        assert "맞는지 골라 주세요" in unanswered.json()["detail"]
        assert differ.json()["diagnosis_codes_checked"] is False
        assert match.json()["diagnosis_codes_checked"] is True
        assert (await Prescription.get(id=p.id)).diagnosis_codes_checked is True


# ---------------------------------------------------------------------- DB 없이 도는 단위 테스트
def _fake_rows(med_name: str, snapshot: dict | None, codes_checked: bool = True) -> tuple[Any, Any, list[Any]]:
    child = SimpleNamespace(birth_date=date(2023, 4, 2), weight_kg=None, allergies=None)
    p = SimpleNamespace(
        id=1,
        prescription_date=date(2026, 11, 12),
        hospital_name="해솔소아청소년과의원",
        diagnosis_user_input="감기",
        symptom_notes=None,
        source_type=SourceType("PRESCRIPTION"),
        diagnosis_extracted="J00",
        diagnosis_codes_checked=codes_checked,
    )
    med = SimpleNamespace(
        id=10,
        name=med_name,
        insurance_code=None,
        dose_per_time=None,
        unit=None,
        daily_count=None,
        total_days=None,
        as_needed=False,
        max_daily_count=None,
        usage=None,
        route=Route("ORAL"),
        dosage_form=DosageForm("SYRUP"),
        ocr_value_snapshot=snapshot,
    )
    return child, p, [med]


def test_guide_inputs_passes_name_on_prescription_when_name_unchanged():
    snapshot = {"name": "가나시럽", "name_on_prescription": "가나시럽(아세트아미노펜)/100(1)mL/병"}
    _, p_d, meds_d = guide_inputs(*_fake_rows("가나시럽", snapshot))
    assert meds_d[0]["name_on_prescription"] == "가나시럽(아세트아미노펜)/100(1)mL/병"
    assert (p_d["source_type"], p_d["diagnosis_extracted"]) == ("PRESCRIPTION", "J00")


def test_guide_inputs_hides_codes_guardian_did_not_check():
    """보호자가 기호가 맞다고 확인하지 않았으면 가이드(질환군·위험 신호·질병관리청 원문)에 기호를 넘기지 않는다.
    생성 근거에는 OCR이 읽은 값 그대로 보여 준다."""
    _, p_d, _ = guide_inputs(*_fake_rows("가나시럽", None, codes_checked=False))
    assert p_d["diagnosis_extracted"] is None
    assert p_d["diagnosis_extracted_unchecked"] == "J00"
    assert guide_service.record_of(p_d)["diagnosis_codes"] == ["J00"]


def test_unchecked_codes_do_not_pick_disease_group():
    """병명 칸이 비어 있는 처방(직접 API 호출)에서 확인 안 된 기호 J00으로 감기 템플릿을 고르지 않는다."""
    child, p, meds = _fake_rows("가나시럽", None, codes_checked=False)
    p.diagnosis_user_input = ""
    _, p_d, _ = guide_inputs(child, p, meds)
    assert guide_service.decide_group(p_d).group == "other"
    p.diagnosis_codes_checked = True
    _, p_d, _ = guide_inputs(child, p, meds)
    assert guide_service.decide_group(p_d).group == "cold_bronchitis"


def test_guide_inputs_drops_name_on_prescription_when_guardian_renamed():
    """보호자가 다른 약으로 바꿨으면 예전 약의 성분이 붙지 않게 원래 이름을 넘기지 않는다."""
    snapshot = {"name": "가나시럽", "name_on_prescription": "가나시럽(아세트아미노펜)/100(1)mL/병"}
    _, _, meds_d = guide_inputs(*_fake_rows("다라시럽", snapshot))
    assert meds_d[0]["name_on_prescription"] is None


def test_ingredient_found_from_name_on_prescription():
    med = {"medication_id": 1, "name": "가나시럽", "name_on_prescription": "가나시럽(아세트아미노펜)"}
    assert guide_service.normalize_medication(med | {"route": "ORAL", "dosage_form": "SYRUP"})["ingredient"] == (
        "acetaminophen"
    )


def test_record_of_pill_bag():
    record = guide_service.record_of(
        {"source_type": "PILL_BAG", "prescription_date": "2026-11-12", "hospital_name": None}
    )
    assert record["documents"][0]["type"] == "약봉투"
    assert record["diagnosis_codes"] == []
    assert "약봉투만 사용" in record["cross_check"]["summary"]


def test_guide_inputs_pass_picked_product():
    """확정 때 저장한 item_seq·성분이 가이드로 넘어간다."""
    child, p, meds = _fake_rows("가나시럽", None)
    meds[0].item_seq, meds[0].ingredient = "199800888", "아세트아미노펜"
    _, _, meds_d = guide_inputs(child, p, meds)
    assert (meds_d[0]["item_seq"], meds_d[0]["picked_ingredient"]) == ("199800888", "아세트아미노펜")
