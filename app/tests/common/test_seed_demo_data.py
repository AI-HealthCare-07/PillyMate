"""데모 아이와 처방을 다시 만들 때 다른 계정과 원본 사진을 지켜요."""

from datetime import date, timedelta
from unittest.mock import call, patch

from tortoise.contrib.test import TruncationTestCase
from tortoise.timezone import now

from app.core import config
from app.core.config import Env
from app.core.validators.guardian_validators import international_age
from app.models.child_consents import ChildConsent, ConsentItem
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medications import Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.scripts.seed_demo_data import create_demo_guides, seed_demo_data
from app.services import children
from app.services.medication_alarms import course_start, scheduled_slots
from app.services.prescriptions import PrescriptionService

TODAY = date(2028, 2, 29)


async def make_guardian(email: str) -> Guardian:
    return await Guardian.create(email=email, password_hash="x", name="보호자", birth_date=date(1990, 1, 1))


async def add_child(guardian: Guardian) -> Child:
    return await Child.create(guardian=guardian, name="추가아이", birth_date=date(2020, 1, 1), consent_agreed_at=now())


async def add_photo(child: Child, key: str) -> Prescription:
    return await Prescription.create(
        child=child, source_type=SourceType.PRESCRIPTION, status=PrescriptionStatus.UPLOADED, image_storage_key=key
    )


class TestSeedDemoData(TruncationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.demo = await make_guardian(config.DEMO_GUARDIAN_EMAIL.upper())
        self.delete_images = self.enterContext(patch.object(children, "delete_images_quietly"))
        self.create_guide = self.enterContext(patch.object(PrescriptionService, "create_guide"))

    async def test_creates_two_children_with_active_and_past_courses(self) -> None:
        await seed_demo_data(self.demo, TODAY)

        kids = await Child.filter(guardian_id=self.demo.id)
        assert len(kids) == 2
        assert {international_age(kid.birth_date, TODAY) for kid in kids} == {3, 8}
        diagnoses = []
        for kid in kids:
            consents = await ChildConsent.filter(child=kid, guardian=self.demo, version="seed")
            assert {c.item for c in consents} == set(ConsentItem)
            assert any(c.item == ConsentItem.GUARDIAN and c.confirmed_at for c in consents)

            courses = await Prescription.filter(child=kid, status=PrescriptionStatus.CONFIRMED)
            assert len(courses) >= 2
            names = {p.diagnosis_user_input for p in courses}
            assert all(names)
            diagnoses.append(names)
            active = past = False
            for course in courses:
                meds = await Medication.filter(prescription=course)
                start = course_start(course)
                end = start + timedelta(days=max(m.total_days for m in meds) - 1)
                if start <= TODAY <= end:
                    active = True
                    assert any(
                        m.route == Route.ORAL
                        and start + timedelta(days=m.total_days) > TODAY
                        and scheduled_slots(m) == ["아침", "점심", "저녁"]
                        for m in meds
                    )
                if end < TODAY:
                    past = True
            assert active and past
        assert diagnoses[0].isdisjoint(diagnoses[1])
        ointment = await Medication.get(route=Route.EXTERNAL)
        assert ointment.dose_per_time is None and ointment.unit is None
        self.create_guide.assert_not_called()

    async def test_rerun_resets_without_touching_other_accounts(self) -> None:
        other = await add_child(await make_guardian("other@example.com"))
        photo = await add_photo(other, "other.jpg")
        await seed_demo_data(self.demo, TODAY)
        count = await Prescription.filter(child__guardian_id=self.demo.id).count()
        extra = await add_child(self.demo)
        await add_photo(extra, "demo.jpg")

        await seed_demo_data(self.demo, TODAY)

        assert await Child.filter(guardian_id=self.demo.id).count() == 2
        assert await Prescription.filter(child__guardian_id=self.demo.id).count() == count
        assert not await Child.exists(id=extra.id)
        assert await Child.exists(id=other.id)
        assert await Prescription.exists(id=photo.id, child=other, image_storage_key="other.jpg")
        assert self.delete_images.await_args.args[0] == ["demo.jpg"]

    async def test_refuses_prod(self) -> None:
        child = await add_child(self.demo)
        with patch.object(config, "ENV", Env.PROD), self.assertRaises(RuntimeError):
            await seed_demo_data(self.demo, TODAY)
        assert await Child.exists(id=child.id)

    async def test_refuses_other_accounts(self) -> None:
        other = await make_guardian("other@example.com")
        child = await add_child(other)
        with self.assertRaises(RuntimeError):
            await seed_demo_data(other, TODAY)
        assert await Child.exists(id=child.id)

    async def test_images_kept_when_creation_fails(self) -> None:
        child = await add_child(self.demo)
        photo = await add_photo(child, "demo.jpg")
        with (
            patch.object(Medication, "create", side_effect=RuntimeError("생성 실패")),
            self.assertRaisesRegex(RuntimeError, "생성 실패"),
        ):
            await seed_demo_data(self.demo, TODAY)

        self.delete_images.assert_not_called()
        assert await Child.all() == [child]
        assert await Prescription.exists(id=photo.id, image_storage_key="demo.jpg")

    async def test_skips_guides_without_key(self) -> None:
        await seed_demo_data(self.demo, TODAY)
        with patch.object(config, "ANTHROPIC_API_KEY", ""):
            await create_demo_guides(self.demo)
        self.create_guide.assert_not_called()

    async def test_guides_continue_after_failure(self) -> None:
        await seed_demo_data(self.demo, TODAY)
        ids = await Prescription.filter(child__guardian_id=self.demo.id).values_list("id", flat=True)
        self.create_guide.side_effect = RuntimeError("숨길 내용")
        with patch.object(config, "ANTHROPIC_API_KEY", "mock-key"), patch("builtins.print") as output:
            await create_demo_guides(self.demo)
        self.create_guide.assert_has_awaits([call(pid, self.demo.id) for pid in ids], any_order=True)
        messages = str(output.call_args_list)
        assert "RuntimeError" in messages and "숨길 내용" not in messages and "mock-key" not in messages
