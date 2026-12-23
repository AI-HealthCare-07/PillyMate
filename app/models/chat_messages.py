from tortoise import fields, models


class ChatMessage(models.Model):
    """챗봇 대화 한 마디 (보호자 질문 또는 챗봇 답) (12/23 추가).

    물어본 사람(guardian)만 볼 수 있다. 주보호자도 부보호자의 대화를 볼 수 없다.
    CHAT_HISTORY_DAYS일이 지나면 서버가 지운다. 처방·아이를 지우거나 건강정보 동의를 철회하거나 탈퇴하면 함께 지워지고(CASCADE),
    부보호자 연결을 끊으면 그 부보호자의 대화도 지운다(services/child_shares.py).
    """

    id = fields.BigIntField(primary_key=True, source_field="chat_message_id")
    guardian: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="chat_messages", on_delete=fields.CASCADE, source_field="guardian_id"
    )
    prescription: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Prescription", related_name="chat_messages", on_delete=fields.CASCADE, source_field="prescription_id"
    )
    is_user = fields.BooleanField(description="보호자 질문이면 1, 챗봇 답이면 0")
    text = fields.TextField(description="보호자가 적은 그대로, 또는 화면에 보여 준 답")
    needs_professional = fields.BooleanField(default=False, description="답에 의사·약사 상담 강조를 보였는지")
    sources = fields.JSONField(default=list, description="답에 원문을 인용한 자료 [{title, url}]")
    created_at = fields.DatetimeField(auto_now_add=True, db_index=True)

    class Meta:
        table = "chat_message"
        table_description = "챗봇 대화"
        indexes = (("guardian", "prescription", "id"),)
