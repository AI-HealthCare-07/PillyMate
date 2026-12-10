"""부보호자 공유 (REQ-UX-001 공동 양육자 공유).

초대는 보호자 단위로 한 번, 볼 아이는 주보호자가 고른다 (12/8 팀 결정).
- ChildInvite: 주보호자가 만든 1회용 초대 링크 + 6자리 PIN. 링크 원문 토큰은 SHA-256 해시만, PIN은 HMAC만 저장한다.
  링크(expires_at, 1시간)와 PIN(pin_expires_at, 10분)은 만료가 따로다. PIN이 지나면 같은 링크에 PIN만 새로 받는다 (12/10).
- ChildInviteChild: 그 초대로 보여 줄 아이들 (주보호자가 고른 1명 이상).
- ChildCaregiver: 부보호자가 볼 수 있는 아이 하나 = 한 행. 아이의 주인(동의 주체)은 그대로 Child.guardian 한 명이다.
  주보호자는 나중에 아이를 더하거나 뺄 수 있다. 부보호자 수 제한은 주보호자 한 명당 센다.
"""

from tortoise import fields, models


class ChildInvite(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="invite_id")
    inviter: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="sent_invites", on_delete=fields.CASCADE, source_field="inviter_guardian_id"
    )
    token_hash = fields.CharField(max_length=64, unique=True, description="초대 토큰의 SHA-256 (원문은 저장하지 않음)")
    pin_hash = fields.CharField(max_length=64, description="1회용 PIN 6자리의 HMAC-SHA256 (원문은 저장하지 않음)")
    pin_failed_count = fields.SmallIntField(default=0, description="PIN을 틀린 횟수 (5번이면 이 초대는 못 씀)")
    expires_at = fields.DatetimeField(description="링크 만료 시각")
    pin_expires_at = fields.DatetimeField(description="PIN 만료 시각 (PIN만 새로 받으면 다시 늘어남)")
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


class ChildInviteChild(models.Model):
    """초대 하나로 보여 줄 아이들. 아이가 삭제되면 이 줄도 지워진다."""

    id = fields.BigIntField(primary_key=True, source_field="invite_child_id")
    invite: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.ChildInvite", related_name="invite_children", on_delete=fields.CASCADE, source_field="invite_id"
    )
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="invite_links", on_delete=fields.CASCADE, source_field="child_id"
    )

    class Meta:
        table = "child_invite_child"
        table_description = "초대로 보여 줄 아이"
        unique_together = (("invite", "child"),)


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
