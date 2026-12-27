from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.utils.security import hash_password, verify_password
from app.core.validators import is_adult_guardian, is_valid_password_length
from app.dtos.auth import GuardianSummary, LoginRequest, LoginResponse, SignUpRequest
from app.models.guardian_consents import GuardianConsent, GuardianConsentItem
from app.models.guardians import Guardian
from app.models.signup_email_codes import SignupEmailCode
from app.models.social_accounts import SocialAccount
from app.repositories.guardian_repository import GuardianRepository
from app.services.jwt import JwtService
from app.services.login_attempts import clear_attempts, count_attempt, lock_if_last
from app.services.signup_verification import EMAIL_TAKEN_MESSAGE, TERMS_CHANGED_MESSAGE, use_signup_token

# 명세서 8절 에러 메시지 문구
PASSWORD_LENGTH_MESSAGE = "비밀번호는 8~64자로 입력해 주세요."
UNDER_AGE_MESSAGE = "만 19세 이상만 가입할 수 있어요."
LOGIN_FAILED_MESSAGE = "이메일 또는 비밀번호가 맞지 않아요."
DEMO_LOGIN_UNAVAILABLE_MESSAGE = "데모 로그인을 사용할 수 없어요."
KAKAO_LINKED_MESSAGE = "이미 연결된 카카오 계정입니다."


class AuthService:
    def __init__(self) -> None:
        self.repo = GuardianRepository()
        self.jwt_service = JwtService()

    async def signup(
        self,
        data: SignUpRequest,
        *,
        kakao_user_id: str | None = None,
    ) -> Guardian:
        if not is_valid_password_length(data.password):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=PASSWORD_LENGTH_MESSAGE)
        if not is_adult_guardian(data.birth_date):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=UNDER_AGE_MESSAGE)

        # 예전 화면에서 동의한 버전이면 기록하지 않는다 (동의 기록이 증거가 되려면 지금 버전이어야 한다)
        if (data.agreements.terms_version, data.agreements.privacy_version) != (
            config.SIGNUP_TERMS_VERSION,
            config.SIGNUP_PRIVACY_VERSION,
        ):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=TERMS_CHANGED_MESSAGE)

        email = str(data.email)
        if await self.repo.exists_by_email(email):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EMAIL_TAKEN_MESSAGE)

        password_hash = hash_password(data.password)  # bcrypt는 느려서 트랜잭션(토큰 줄 잠금) 밖에서 만든다
        versions = {
            GuardianConsentItem.TERMS: data.agreements.terms_version,
            GuardianConsentItem.PRIVACY: data.agreements.privacy_version,
        }
        # 토큰 사용·보호자·약관 동의를 한 트랜잭션으로 묶는다. except를 트랜잭션 바깥에 두어서
        # 동시에 같은 이메일로 가입해 409가 나면 토큰 사용 처리까지 되돌린다.
        try:
            async with in_transaction():
                await use_signup_token(email, data.email_verification_token)
                guardian = await self.repo.create_guardian(
                    email=email,
                    password_hash=password_hash,
                    name=data.name,
                    birth_date=data.birth_date,
                    gender=data.gender,
                    phone_number=data.phone_number,
                )
                if kakao_user_id is not None:
                    try:
                        await SocialAccount.create(
                            guardian=guardian,
                            provider="kakao",
                            provider_user_id=kakao_user_id,
                        )
                    except IntegrityError as err:
                        # 같은 카카오 계정으로 동시에 가입한 경우. 아래 except가 잡으면 이메일 중복 문구가 나가서 따로 잡는다.
                        # 트랜잭션 안에서 올리므로 보호자·토큰 사용도 함께 되돌린다.
                        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=KAKAO_LINKED_MESSAGE) from err
                agreed_at = now()
                for item, version in versions.items():
                    await GuardianConsent.create(guardian=guardian, item=item, version=version, agreed_at=agreed_at)
                # 가입을 마쳤으니 인증번호·토큰 줄은 더 필요 없다 (409로 되돌리면 이것도 되돌려진다)
                await SignupEmailCode.filter(email=email).delete()
        except IntegrityError as err:  # 동시에 같은 이메일로 가입한 경우 (UNIQUE 제약)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EMAIL_TAKEN_MESSAGE) from err
        return guardian

    async def authenticate(self, data: LoginRequest) -> Guardian:
        # DB는 ó와 o를 같은 글자로 본다. 가입할 수 없는 글자가 든 이메일은 없는 계정으로 다룬다(똑같이 401).
        guardian = await self.repo.get_by_email(data.email) if data.email.isascii() else None
        # 입력한 글자로 세면 DB가 같다고 보는 다른 글자로 바꿔 5번 제한을 피할 수 있어, 찾은 계정의 이메일로 센다
        counted_email = guardian.email if guardian else data.email
        attempt = await count_attempt(counted_email)  # 이미 5번 틀렸으면 429
        # 이메일·비밀번호 중 어느 쪽이 틀렸는지 알려 주지 않는다.
        if not guardian or not verify_password(data.password, guardian.password_hash):
            await lock_if_last(counted_email, attempt)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FAILED_MESSAGE)
        await clear_attempts(counted_email)
        return guardian

    async def demo_guardian(self) -> Guardian:
        if not config.DEMO_LOGIN_ENABLED:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=DEMO_LOGIN_UNAVAILABLE_MESSAGE)
        guardian = await self.repo.get_by_email(config.DEMO_GUARDIAN_EMAIL.lower())
        if not guardian:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=DEMO_LOGIN_UNAVAILABLE_MESSAGE)
        return guardian

    async def login(self, guardian: Guardian) -> LoginResponse:
        token = self.jwt_service.create_access_token(guardian)
        return LoginResponse(
            access_token=str(token),
            expires_in=self.jwt_service.expires_in,
            guardian=GuardianSummary(
                guardian_id=guardian.id,
                name=guardian.name,
                child_count=await self.repo.count_children(guardian.id),
            ),
        )
