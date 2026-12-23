"""병명을 몰라도 확정·가이드 만들기, 확정 뒤 병명·증상 고치기 (2026-12-21). LLM은 부르지 않는다(기본 가이드).

- 병명 칸이 비었거나 '모름'·'잘 모르겠어요'면 NULL로 저장하고, 그 말을 가이드 제목·문서 검색에 쓰지 않는다.
- 증상 버튼 값은 버튼에 있는 것만 저장하고, 병을 짐작하는 데 쓰지 않는다.
- 병명을 고치면 같은 가이드 행을 새 병명으로 다시 만든다. 약·복용 일정은 그대로, 처방이 하나 더 생기지 않는다.
"""

from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status

from app.main import app
from app.models.guides import Guide
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.repositories.prescription_repository import PrescriptionRepository
from app.scripts.seed_prescription import confirm_body_example
from app.services.chat.bot import chat_context
from app.services.prescriptions import PrescriptionService
from app.tests.prescription_apis.test_fallback_guide_regenerate_api import ok_generate_guide
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase, offline_generate_guide

GENERATE = "app.services.prescriptions.generate_guide"


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class TestUnknownDiagnosis(PrescriptionApiBase):
    async def confirmed_with_guide(self, c: AsyncClient, email: str, **body: Any) -> tuple[dict, Prescription, dict]:
        headers, p, meds = await self.prepare(c, email)
        res = await c.put(
            f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds) | body, headers=headers
        )
        assert res.status_code == status.HTTP_200_OK, res.text
        with patch(GENERATE, offline_generate_guide):
            guide = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
        assert guide.status_code == status.HTTP_201_CREATED, guide.text
        return headers, p, guide.json()

    async def test_unknown_diagnosis_makes_guide_with_unknown_scope(self) -> None:
        """병명도 확인한 기호도 없으면: 복약 안내는 그대로 만들고 생활 안내 범위는 unknown, 제목은 null."""
        async with client() as c:
            _, p, guide = await self.confirmed_with_guide(
                c, "unknown-dx@example.com", diagnosis_user_input="잘 모르겠어요", diagnosis_codes_checked=False
            )
        content = guide["guide_content"]
        assert content["title"] is None
        assert content["lifeScope"] == "unknown"
        assert content["detail"]["diagnosis_label"] is None
        assert content["detail"]["disease_group"] == "other"
        assert content["howTo"] and content["danger"]  # 복약 안내와 공통 위험 신호는 그대로
        assert (await Prescription.get(id=p.id)).diagnosis_user_input is None

    async def test_unchecked_codes_are_not_used_as_diagnosis(self) -> None:
        """처방전 기호(J00 감기)를 '달라요'로 고르고 병명을 비우면 감기 안내가 나오지 않는다 (시나리오 2)."""
        async with client() as c:
            _, _, guide = await self.confirmed_with_guide(
                c, "codes-differ@example.com", diagnosis_user_input="", diagnosis_codes_checked=False
            )
        detail = guide["guide_content"]["detail"]
        assert detail["disease_group"] == "other"
        assert guide["guide_content"]["lifeScope"] == "unknown"

    async def test_symptoms_saved_only_from_buttons(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "symptoms@example.com")
            body = confirm_body_example(meds) | {
                "diagnosis_user_input": "",
                "diagnosis_codes_checked": False,
                "symptoms": ["기침", "장염", "열", "열"],  # '장염'은 버튼에 없는 값(병명)이라 버린다
            }
            res = await c.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text
            assert res.json()["symptoms"] == ["열", "기침"]
            detail = await c.get(f"/api/v1/prescriptions/{p.id}", headers=headers)
        assert detail.json()["symptoms"] == ["열", "기침"]
        assert (await Prescription.get(id=p.id)).symptoms == ["열", "기침"]

    async def test_update_diagnosis_regenerates_same_guide_without_touching_meds(self) -> None:
        """병명 모름으로 만든 가이드에 나중에 병명을 넣으면 같은 가이드 행이 새 병명으로 바뀐다 (시나리오 11)."""
        async with client() as c:
            headers, p, first = await self.confirmed_with_guide(
                c, "update-dx@example.com", diagnosis_user_input="", diagnosis_codes_checked=False
            )
            med_ids = sorted(await Medication.filter(prescription_id=p.id).values_list("id", flat=True))
            with patch(GENERATE, offline_generate_guide):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/diagnosis",
                    json={"diagnosis_user_input": "중이염", "symptoms": ["귀 아픔"]},
                    headers=headers,
                )
            assert res.status_code == status.HTTP_200_OK, res.text
            body = res.json()
            fetched = await c.get(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)

        assert body["prescription"]["diagnosis_user_input"] == "중이염"
        assert body["prescription"]["symptoms"] == ["귀 아픔"]
        assert body["guide"]["guide_id"] == first["guide_id"]
        content = body["guide"]["guide_content"]
        assert content["title"] == "중이염" and content["lifeScope"] == "disease"
        assert content["detail"]["disease_group"] == "otitis_sinusitis"
        assert fetched.json()["guide_content"]["title"] == "중이염"  # 새로 불러도 이전 가이드가 아니다
        assert await Guide.filter(prescription_id=p.id).count() == 1
        assert await Prescription.filter(child_id=p.child_id).count() == 1  # 처방을 다시 등록하지 않는다
        assert sorted(await Medication.filter(prescription_id=p.id).values_list("id", flat=True)) == med_ids
        # 챗봇도 새 가이드에서 병명을 읽는다
        assert chat_context(content, {"prescription_date": None})["diagnosis"] == "중이염"

    async def test_update_to_unknown_clears_previous_diagnosis(self) -> None:
        """병명을 골랐다가 '잘 모르겠어요'로 바꾸면 이전 병명이 남지 않는다 (시나리오 8)."""
        async with client() as c:
            headers, p, _ = await self.confirmed_with_guide(c, "clear-dx@example.com", diagnosis_codes_checked=True)
            with patch(GENERATE, offline_generate_guide):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/diagnosis",
                    json={"diagnosis_user_input": "잘 모르겠어요", "diagnosis_codes_checked": False},
                    headers=headers,
                )
        assert res.status_code == status.HTTP_200_OK, res.text
        content = res.json()["guide"]["guide_content"]
        assert content["title"] is None and content["lifeScope"] == "unknown"
        assert content["detail"]["disease_group"] == "other"
        stored = await Prescription.get(id=p.id)
        assert stored.diagnosis_user_input is None and stored.diagnosis_codes_checked is False

    async def test_update_with_wrong_or_missing_field_keeps_diagnosis(self) -> None:
        """병명 키를 빠뜨리거나(400 '필수 항목') 모르는 키를 보낸(422) 요청은 거절하고, 기존 병명·가이드를 지우지 않는다.

        LLM도 부르지 않는다.
        """
        async with client() as c:
            headers, p, first = await self.confirmed_with_guide(
                c, "bad-dx-body@example.com", diagnosis_codes_checked=True
            )
            before = await Prescription.get(id=p.id)
            with patch(GENERATE, side_effect=AssertionError("가이드를 다시 만들면 안 된다")):
                for body, code in (
                    ({"diagnosis": "중이염"}, status.HTTP_400_BAD_REQUEST),
                    ({}, status.HTTP_400_BAD_REQUEST),
                    ({"symptoms": ["열"]}, status.HTTP_400_BAD_REQUEST),
                    ({"diagnosis_user_input": "중이염", "extra": 1}, status.HTTP_422_UNPROCESSABLE_CONTENT),
                ):
                    res = await c.put(f"/api/v1/prescriptions/{p.id}/diagnosis", json=body, headers=headers)
                    assert res.status_code == code, (body, res.text)
            guide = await c.get(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
        after = await Prescription.get(id=p.id)
        assert before.diagnosis_user_input and after.diagnosis_user_input == before.diagnosis_user_input
        assert after.symptoms == before.symptoms
        assert guide.json()["guide_content"]["title"] == first["guide_content"]["title"]

    async def test_explicit_null_still_clears_diagnosis(self) -> None:
        """병명을 지우려면 diagnosis_user_input: null을 명시한다 (화면의 '잘 모르겠어요')."""
        async with client() as c:
            headers, p, _ = await self.confirmed_with_guide(c, "null-dx@example.com", diagnosis_codes_checked=True)
            with patch(GENERATE, offline_generate_guide):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/diagnosis", json={"diagnosis_user_input": None}, headers=headers
                )
        assert res.status_code == status.HTTP_200_OK, res.text
        assert (await Prescription.get(id=p.id)).diagnosis_user_input is None

    async def test_update_diagnosis_keeps_old_guide_when_generation_crashes(self) -> None:
        """다시 만들다 예상 못 한 오류가 나면 병명도 바꾸지 않는다(병명과 가이드가 어긋나지 않게)."""

        def boom(*_: Any, **__: Any) -> dict:
            raise RuntimeError("가이드 모듈 오류")

        async with client() as c:
            headers, p, first = await self.confirmed_with_guide(
                c, "crash-dx@example.com", diagnosis_user_input="감기", diagnosis_codes_checked=True
            )
            with patch(GENERATE, boom):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/diagnosis", json={"diagnosis_user_input": "장염"}, headers=headers
                )
        assert res.status_code == status.HTTP_502_BAD_GATEWAY
        assert (await Prescription.get(id=p.id)).diagnosis_user_input == "감기"
        assert (await Guide.get(id=first["guide_id"])).guide_content["title"] == "감기"

    async def test_update_diagnosis_before_confirm_is_409(self) -> None:
        async with client() as c:
            headers, p, _ = await self.prepare(c, "ocr-done-dx@example.com")
            res = await c.put(
                f"/api/v1/prescriptions/{p.id}/diagnosis", json={"diagnosis_user_input": "감기"}, headers=headers
            )
        assert res.status_code == status.HTTP_409_CONFLICT

    async def test_update_diagnosis_without_guide_just_saves(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "no-guide-dx@example.com")
            await c.put(f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers)
            res = await c.put(
                f"/api/v1/prescriptions/{p.id}/diagnosis",
                json={"diagnosis_user_input": "기관지염", "symptoms": []},
                headers=headers,
            )
        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["guide"] is None
        stored = await Prescription.get(id=p.id)
        assert stored.diagnosis_user_input == "기관지염" and stored.symptoms is None
        assert not await Guide.exists(prescription_id=p.id)

    async def test_other_guardian_cannot_update_diagnosis(self) -> None:
        async with client() as c:
            _, p, _ = await self.confirmed_with_guide(c, "owner-dx@example.com", diagnosis_codes_checked=True)
            other = await self.login(c, "stranger-dx@example.com")
            res = await c.put(
                f"/api/v1/prescriptions/{p.id}/diagnosis", json={"diagnosis_user_input": "장염"}, headers=other
            )
        assert res.status_code == status.HTTP_404_NOT_FOUND


class TestUnchangedDiagnosisEdit(PrescriptionApiBase):
    """병명·기호 확인·증상이 그대로인 저장은 LLM을 부르지 않고 지금 가이드를 그대로 돌려준다 (#227 리뷰).

    다시 만들면 LLM이 실패했을 때 멀쩡한 정상 가이드가 기본 가이드로 덮일 수 있었다.
    """

    SEED_DX = "감기, 급성 기관지염"  # 시드 처방 확정 값 (기호 J00·J209 확인함, 증상 없음)

    async def _confirmed(self, c: AsyncClient, email: str, guide: str | None) -> tuple[dict, Prescription]:
        headers, p, meds = await self.prepare(c, email)
        res = await c.put(f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        if guide is not None:
            make = ok_generate_guide if guide == "ok" else offline_generate_guide
            with patch(GENERATE, make):
                res = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
            assert res.status_code == status.HTTP_201_CREATED, res.text
            assert res.json()["guide_content"]["status"] == guide
        return headers, await Prescription.get(id=p.id)

    async def _put_without_llm(self, c: AsyncClient, headers: dict, p: Prescription, body: dict) -> dict:
        with patch(GENERATE, side_effect=AssertionError("바뀐 게 없으면 가이드를 다시 만들면 안 된다")) as gen:
            res = await c.put(f"/api/v1/prescriptions/{p.id}/diagnosis", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, (body, res.text)
        assert gen.call_count == 0
        return res.json()

    # 같은 값을 모양만 다르게 보내도 정리하면 지금 값과 같다
    SAME_BODIES = (
        {"diagnosis_user_input": SEED_DX, "diagnosis_codes_checked": True, "symptoms": []},
        {"diagnosis_user_input": f"  {SEED_DX} "},  # 기호 확인·증상을 보내지 않으면 그대로 둔다
        {"diagnosis_user_input": SEED_DX, "symptoms": ["장염"]},  # 버튼에 없는 증상은 버려져 '없음'과 같다
    )

    async def test_unchanged_edit_keeps_ok_guide_without_llm(self) -> None:
        async with client() as c:
            headers, p = await self._confirmed(c, "same-dx-ok@example.com", guide="ok")
            before = await Guide.get(prescription_id=p.id)
            for body in self.SAME_BODIES:
                data = await self._put_without_llm(c, headers, p, body)
                assert data["guide"]["guide_id"] == before.id
                assert data["guide"]["guide_content"] == before.guide_content
                assert data["prescription"]["diagnosis_user_input"] == self.SEED_DX
                assert data["prescription"]["has_guide"] is True
        after = await Guide.get(prescription_id=p.id)
        assert after.guide_content == before.guide_content and after.guide_content["status"] == "ok"
        stored = await Prescription.get(id=p.id)
        assert stored.updated_at == p.updated_at  # 처방 행도 저장하지 않았다
        assert (stored.diagnosis_user_input, stored.diagnosis_codes_checked, stored.symptoms) == (
            p.diagnosis_user_input,
            p.diagnosis_codes_checked,
            p.symptoms,
        )

    async def test_unchanged_edit_keeps_fallback_guide(self) -> None:
        """기본 가이드도 그대로 둔다(다시 만들기는 가이드 만들기 API의 일이다)."""
        async with client() as c:
            headers, p = await self._confirmed(c, "same-dx-fallback@example.com", guide="fallback")
            before = await Guide.get(prescription_id=p.id)
            data = await self._put_without_llm(c, headers, p, self.SAME_BODIES[0])
        assert data["guide"]["guide_content"]["status"] == "fallback"
        assert (await Guide.get(prescription_id=p.id)).guide_content == before.guide_content
        assert (await Prescription.get(id=p.id)).updated_at == p.updated_at

    async def test_unchanged_edit_without_guide_makes_no_guide(self) -> None:
        async with client() as c:
            headers, p = await self._confirmed(c, "same-dx-noguide@example.com", guide=None)
            data = await self._put_without_llm(c, headers, p, self.SAME_BODIES[0])
        assert data["guide"] is None and data["prescription"]["has_guide"] is False
        assert not await Guide.exists(prescription_id=p.id)
        assert (await Prescription.get(id=p.id)).updated_at == p.updated_at

    async def test_unknown_words_equal_saved_unknown(self) -> None:
        """병명이 비어 있는 처방에 '잘 모르겠어요'를 보내도 정리하면 같은 값(NULL)이라 다시 만들지 않는다."""
        async with client() as c:
            headers, p, meds = await self.prepare(c, "same-unknown@example.com")
            body = confirm_body_example(meds) | {"diagnosis_user_input": "", "diagnosis_codes_checked": False}
            res = await c.put(f"/api/v1/prescriptions/{p.id}/confirm", json=body, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text
            with patch(GENERATE, ok_generate_guide):
                assert (await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)).status_code == 201
            p = await Prescription.get(id=p.id)
            for dx in ("잘 모르겠어요", "모름", "", None):
                await self._put_without_llm(
                    c, headers, p, {"diagnosis_user_input": dx, "diagnosis_codes_checked": False}
                )
        assert (await Guide.get(prescription_id=p.id)).guide_content["status"] == "ok"

    async def test_each_changed_value_regenerates_once(self) -> None:
        """병명만, 증상만, 기호 확인만 바꿔도 각각 한 번씩 다시 만든다."""
        calls = {"n": 0}

        def counting(*args: Any, **kwargs: Any) -> dict:
            calls["n"] += 1
            return ok_generate_guide(*args, **kwargs)

        changes = (
            ({"diagnosis_user_input": "중이염"}, ("중이염", True, None)),
            ({"diagnosis_user_input": "중이염", "symptoms": ["열"]}, ("중이염", True, ["열"])),
            ({"diagnosis_user_input": "중이염", "diagnosis_codes_checked": False}, ("중이염", False, ["열"])),
        )
        async with client() as c:
            headers, p = await self._confirmed(c, "changed-dx@example.com", guide="ok")
            guide_id = (await Guide.get(prescription_id=p.id)).id
            for body, expected in changes:
                before = calls["n"]
                with patch(GENERATE, counting):
                    res = await c.put(f"/api/v1/prescriptions/{p.id}/diagnosis", json=body, headers=headers)
                assert res.status_code == status.HTTP_200_OK, res.text
                assert calls["n"] == before + 1, body
                assert res.json()["guide"]["guide_id"] == guide_id
                stored = await Prescription.get(id=p.id)
                assert (stored.diagnosis_user_input, stored.diagnosis_codes_checked, stored.symptoms) == expected
        assert calls["n"] == 3


class TestDiagnosisEditRaces(PrescriptionApiBase):
    """병명 고치기와 가이드 만들기·다시 만들기가 겹칠 때 이전 병명의 가이드가 저장되지 않는다.

    LLM을 기다리는 사이 다른 요청이 끝나는 상황을 만들려고, 가이드를 만드는 함수(_generate_content) 안에서
    다른 요청을 먼저 끝까지 보낸다."""

    async def _confirmed(self, c: AsyncClient, email: str, **body: Any) -> tuple[dict, Prescription]:
        headers, p, meds = await self.prepare(c, email)
        res = await c.put(
            f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds) | body, headers=headers
        )
        assert res.status_code == status.HTTP_200_OK, res.text
        return headers, p

    async def test_slow_regenerate_with_old_diagnosis_does_not_overwrite_edited_guide(self) -> None:
        """기본 가이드 '다시 만들기'(이전 병명 감기)가 LLM을 기다리는 동안 병명을 중이염으로 고쳤고, 고친 쪽도 LLM이
        실패해 기본 가이드로 저장됐다. 늦게 끝난 '다시 만들기'의 정상 가이드(감기)로 덮지 않는다."""
        original = PrescriptionService._generate_content
        calls = {"n": 0}

        async with client() as c:
            headers, p = await self._confirmed(
                c, "race-regen@example.com", diagnosis_user_input="감기", diagnosis_codes_checked=False
            )
            with patch(GENERATE, offline_generate_guide):  # 기본 가이드로 저장
                await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)

            async def slow(self: PrescriptionService, rx: Prescription) -> dict:
                calls["n"] += 1
                if calls["n"] == 1:  # '다시 만들기' 쪽: 이전 병명으로 만들기 시작
                    old = await original(self, rx)
                    edited = await c.put(
                        f"/api/v1/prescriptions/{p.id}/diagnosis",
                        json={"diagnosis_user_input": "중이염"},
                        headers=headers,
                    )
                    assert edited.status_code == status.HTTP_200_OK, edited.text
                    return old | {"status": "ok"}  # 늦게 끝난 쪽은 LLM이 성공했다고 본다
                return await original(self, rx)

            with patch(GENERATE, offline_generate_guide), patch.object(PrescriptionService, "_generate_content", slow):
                res = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text  # 고쳐 쓰지 않음
        stored = (await Guide.get(prescription_id=p.id)).guide_content
        assert stored["title"] == "중이염" and stored["status"] == "fallback"
        assert (await Prescription.get(id=p.id)).diagnosis_user_input == "중이염"

    async def test_first_guide_made_with_old_diagnosis_is_not_saved(self) -> None:
        """가이드가 아직 없을 때 '가이드 만들기'가 이전 병명으로 만드는 동안 병명을 고치면, 이전 병명 가이드를 저장하지 않고
        409로 알린다. 다시 누르면 새 병명으로 만든다."""
        original = PrescriptionService._generate_content
        calls = {"n": 0}

        async with client() as c:
            headers, p = await self._confirmed(
                c, "race-create@example.com", diagnosis_user_input="감기", diagnosis_codes_checked=False
            )

            async def slow(self: PrescriptionService, rx: Prescription) -> dict:
                calls["n"] += 1
                content = await original(self, rx)
                if calls["n"] == 1:
                    edited = await c.put(
                        f"/api/v1/prescriptions/{p.id}/diagnosis",
                        json={"diagnosis_user_input": "중이염"},
                        headers=headers,
                    )
                    assert edited.json()["guide"] is None  # 아직 가이드가 없어 병명만 저장
                return content

            with patch(GENERATE, offline_generate_guide), patch.object(PrescriptionService, "_generate_content", slow):
                first = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
                assert not await Guide.exists(prescription_id=p.id)
                again = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)

        assert first.status_code == status.HTTP_409_CONFLICT, first.text
        assert again.status_code == status.HTTP_201_CREATED, again.text
        assert again.json()["guide_content"]["title"] == "중이염"

    async def test_edit_regenerates_when_guide_appears_while_saving(self) -> None:
        """병명 고치기가 '가이드 없음'을 본 뒤 저장하기 전에 다른 요청이 이전 병명으로 가이드를 저장했으면,
        고치기가 새 병명으로 다시 만든다(이전 병명 가이드가 남지 않게)."""
        original_has_guide = PrescriptionRepository.has_guide
        calls = {"n": 0}

        async with client() as c:
            headers, p = await self._confirmed(
                c, "race-edit@example.com", diagnosis_user_input="감기", diagnosis_codes_checked=False
            )

            async def has_guide(self: PrescriptionRepository, prescription_id: int) -> bool:
                calls["n"] += 1
                if calls["n"] == 1:  # 고치기가 처음 볼 때는 없었는데, 그 사이 다른 요청이 감기로 저장
                    made = await c.post(f"/api/v1/prescriptions/{p.id}/guide", headers=headers)
                    assert made.status_code == status.HTTP_201_CREATED, made.text
                    return False
                return await original_has_guide(self, prescription_id)

            with patch(GENERATE, offline_generate_guide), patch.object(PrescriptionRepository, "has_guide", has_guide):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/diagnosis", json={"diagnosis_user_input": "중이염"}, headers=headers
                )

        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["guide"]["guide_content"]["title"] == "중이염"
        assert (await Guide.get(prescription_id=p.id)).guide_content["title"] == "중이염"
