"""내 정보 수정 (PATCH /me)과 회원 탈퇴 (DELETE /me).

내 정보 수정
- 이름과 휴대전화만 바꾼다. 이메일은 로그인 아이디이고 생년월일은 만 19세 확인에 쓴 값이라 받지 않는다.
- 시연용 데모 계정은 여러 사람이 함께 쓰므로 바꿀 수 없다(403).

회원 탈퇴
- 현재 비밀번호를 다시 확인한다. 틀리면 아무것도 지우지 않는다(400 — 401이면 화면이 로그아웃시켜 버린다).
- 보호자 행을 지우면 DB의 ON DELETE CASCADE로 자녀·처방·약·가이드·복약 알림·복약 기록·푸시 구독이 함께 지워진다.
  보호자 행 DELETE 한 문장이라 중간에 일부만 지워지지 않고, 트랜잭션 안에서 실패하면 모두 그대로 남는다.
  약관 동의 기록(guardian_consent)도 CASCADE로 지워진다. 가입 인증 줄(signup_email_code)은 FK 없이 이메일로 묶여 있어
  같은 트랜잭션 안에서 따로 지운다.
  챗봇 대화(chat_message)도 CASCADE로 지워진다. 공통 의약품 데이터(허가 정보·약 정보 파일)는 보호자와 관계없어 그대로 둔다.
- 저장소의 처방 원본 사진은 CASCADE로 지워지지 않으므로, 행을 지운 뒤 자녀 삭제와 같은 방식으로 지운다.
  실패한 사진은 고아 사진 정리(services/prescription_image, 24시간마다)가 다시 지운다. 로컬 저장소와 S3 모두 정리한다.
- 탈퇴하면 보호자 행이 없어서 기존 토큰은 인증(get_request_user)에서 401이 된다. 같은 이메일로 새로 가입할 수 있다.
- 시연용 데모 계정은 여러 사람이 함께 쓰므로 탈퇴할 수 없다(403).
- 탈퇴 유예 기간·계정 복구는 없다.
"""

from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.core import config
from app.core.utils.security import verify_password
from app.dtos.guardians import MeUpdateRequest
from app.models.guardians import Guardian
from app.models.prescriptions import Prescription
from app.models.signup_email_codes import SignupEmailCode
from app.models.social_accounts import SocialAccount
from app.services.children import delete_images_quietly
from app.services.kakao_auth import KakaoAuthService

WRONG_PASSWORD_MESSAGE = "비밀번호가 맞지 않아요."
DEMO_ACCOUNT_MESSAGE = "데모 계정은 탈퇴할 수 없어요."
DEMO_ACCOUNT_EDIT_MESSAGE = "데모 계정은 정보를 바꿀 수 없어요."


async def update_guardian(guardian: Guardian, data: MeUpdateRequest) -> Guardian:
    """보낸 항목만 저장한다. 다른 칸은 건드리지 않는다."""
    if guardian.email == config.DEMO_GUARDIAN_EMAIL.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=DEMO_ACCOUNT_EDIT_MESSAGE)
    changes = data.model_dump(exclude_unset=True)
    guardian.update_from_dict(changes)
    await guardian.save(update_fields=[*changes, "updated_at"])
    return guardian


async def withdraw_guardian(guardian: Guardian, password: str) -> None:
    """비밀번호를 확인하고 보호자와 관련 데이터·원본 사진을 영구 삭제한다."""
    if not verify_password(password, guardian.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=WRONG_PASSWORD_MESSAGE)
    if guardian.email == config.DEMO_GUARDIAN_EMAIL.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=DEMO_ACCOUNT_MESSAGE)

    social_account = await SocialAccount.get_or_none(
        guardian_id=guardian.id,
        provider="kakao",
    )
    if social_account is not None:
        await KakaoAuthService().unlink_user(social_account.provider_user_id)

    async with in_transaction():
        image_keys: list[str] = await Prescription.filter(
            child__guardian_id=guardian.id, image_storage_key__isnull=False
        ).values_list("image_storage_key", flat=True)  # type: ignore[assignment]
        await SignupEmailCode.filter(email=guardian.email).delete()  # FK 없이 이메일로 묶여 있어 따로 지운다
        await guardian.delete()
    await delete_images_quietly(image_keys, f"guardian_id={guardian.id}")
