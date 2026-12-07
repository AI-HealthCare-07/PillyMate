"""부보호자 공유 (REQ-UX-001 공동 양육자 공유).

- ChildInvite: 주보호자가 만든 1회용 초대 링크. 링크 원문 토큰은 저장하지 않고 SHA-256 해시만 저장한다.
- ChildCaregiver: 초대를 수락해 아이에 연결된 부보호자. 아이의 주인(동의 주체)은 그대로 Child.guardian 한 명이다.
"""

from tortoise import fields, models


class ChildInvite(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="invite_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="invites", on_delete=fields.CASCADE, source_field="child_id"
    )
    inviter: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="sent_invites", on_delete=fields.CASCADE, source_field="inviter_guardian_id"
    )
    token_hash = fields.CharField(max_length=64, unique=True, description="초대 토큰의 SHA-256 (원문은 저장하지 않음)")
    expires_at = fields.DatetimeField(description="만료 시각")
    accepted_at = fields.DatetimeField(null=True, description="수락 시각 (1회용: 수락되면 다시 못 씀)")
    accepted_by: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian",
        related_name="accepted_invites",
        null=True,
        on_delete=fields.SET_NULL,
        source_field="accepted_guardian_id",
    )
    revoked_at = fields.DatetimeField(null=True, description="주보호자가 취소한 시각")
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "child_invite"
        table_description = "부보호자 초대 링크"


class ChildCaregiver(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="caregiver_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="caregivers", on_delete=fields.CASCADE, source_field="child_id"
    )
    guardian: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="shared_children", on_delete=fields.CASCADE, source_field="guardian_id"
    )
    created_at = fields.DatetimeField(auto_now_add=True, description="연결된 시각")

    class Meta:
        table = "child_caregiver"
        table_description = "부보호자 (공유받은 보호자)"
        unique_together = (("child", "guardian"),)
