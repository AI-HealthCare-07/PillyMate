from starlette import status
from tortoise.contrib.test import TestCase

from app.models.guides import Guide
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import make_prescription


class TestSharedViewAPI(TestCase):
    async def test_caregiver_sees_shared_child_without_photo(self) -> None:
        owner = await login("view-owner@example.com")
        helper = await login("view-grandma@example.com")
        stranger = await login("view-stranger@example.com")
        child_id = await make_child(owner)
        prescription = await make_prescription(child_id)
        await Guide.create(prescription_id=prescription.id, guide_content={})

        # 연결 전에는 아무것도 못 본다
        assert (await send("GET", "/children", headers=helper)).json() == []
        assert (await send("GET", f"/prescriptions/{prescription.id}", headers=helper)).status_code == 404

        await link_caregiver(child_id, owner, helper)

        # 목록: 주보호자는 OWNER, 부보호자는 CAREGIVER
        assert [c["role"] for c in (await send("GET", "/children", headers=owner)).json()] == ["OWNER"]
        children = (await send("GET", "/children", headers=helper)).json()
        assert [(c["child_id"], c["role"]) for c in children] == [(child_id, "CAREGIVER")]

        # 처방 목록·상세·가이드는 볼 수 있지만 원본 사진 주소는 주보호자만
        listed = await send("GET", f"/children/{child_id}/prescriptions", headers=helper)
        assert listed.status_code == status.HTTP_200_OK and len(listed.json()) == 1
        detail = await send("GET", f"/prescriptions/{prescription.id}", headers=helper)
        assert detail.status_code == status.HTTP_200_OK
        assert detail.json()["image_url"] is None
        assert (await send("GET", f"/prescriptions/{prescription.id}/guide", headers=helper)).status_code == 200

        # 가이드 만들기·처방 삭제는 주보호자 전용 (부보호자 404)
        assert (await send("POST", f"/prescriptions/{prescription.id}/guide", headers=helper)).status_code == 404
        assert (await send("DELETE", f"/prescriptions/{prescription.id}", headers=helper)).status_code == 404

        # 연결 안 된 사람은 여전히 404
        assert (await send("GET", f"/prescriptions/{prescription.id}", headers=stranger)).status_code == 404
        assert (await send("GET", f"/prescriptions/{prescription.id}/guide", headers=stranger)).status_code == 404
        assert (await send("GET", f"/children/{child_id}/prescriptions", headers=stranger)).status_code == 404
