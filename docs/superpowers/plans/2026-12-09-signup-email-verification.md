# 회원가입 이메일 인증 + 약관 동의 기록 Implementation Plan

작성: thgPwls98

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 가입 전에 이메일 인증번호를 확인한 사람만 가입하게 하고, 가입할 때 필수 약관 2개의 동의 버전·시각을 저장한다.

**Architecture:** 인증번호 공통 함수를 `email_codes.py`로 빼서 아이 법정대리인 확인과 같이 쓴다. 새 테이블 `signup_email_code`(번호 + 인증 뒤 1회용 토큰)와 `guardian_consent`(약관 동의 기록)를 마이그레이션 16으로 만든다. `POST /auth/signup/email-code`, `POST /auth/signup/email-code/verify`를 추가하고, `POST /auth/signup`은 토큰과 동의 버전을 필수로 받는다.

**Tech Stack:** FastAPI, Tortoise ORM, aerich, MySQL 8, pytest(`tortoise.contrib.test.TestCase`), React 18 + Vite

**Spec:** `docs/superpowers/specs/2026-12-09-signup-email-verification-design.md`

## Global Constraints

- 인증번호 6자리, 10분 만료, 5번 틀리면 무효, 같은 이메일 재발송은 60초에 한 번.
- 인증 토큰 `secrets.token_urlsafe(32)`, DB에는 SHA-256만, 30분 만료, 1회용.
- 번호·토큰 원문을 DB나 운영 로그에 남기지 않는다. 로컬(`ENV=local`)에서 SMTP가 없을 때만 번호를 로그에 남긴다 (#132와 같음).
- 로그에 이메일을 남길 때는 `mask_email` 값만 쓴다 (가입 인증에는 남길 id가 없어서 이메일 원문을 쓰기 쉽다).
- 새 설정: `SIGNUP_CODE_EXPIRE_MINUTES: int = 10`, `SIGNUP_TOKEN_EXPIRE_MINUTES: int = 30` (`app/core/config.py`).
- 이메일은 항상 소문자로 바꿔 다룬다 (기존 `_lower`).
- 기존 보호자에게 `guardian_consent` 줄을 채우지 않는다 (사용자 결정).
- `child_consents.py`가 지금 내보내는 이름(메시지 상수, `mask_email` 등)은 계속 `from app.services.child_consents import …`로 가져올 수 있어야 한다. 기존 테스트가 `patch("app.services.child_consents.send_mail", …)`을 쓰므로 `send_mail`은 각 서비스 모듈에서 import해서 부른다.
- import 방향은 `app/services/auth.py → app/services/signup_verification.py` 한쪽뿐이다. `signup_verification.py`는 `auth.py`를 import하지 않는다. 그래서 `EMAIL_TAKEN_MESSAGE`는 `signup_verification.py`로 옮기고 `auth.py`가 import해서 쓴다.
- 필수 필드가 빠진 요청은 공통 처리기(`app/core/exception_handlers.py:45-51`)가 **400** `"필수 항목을 입력해 주세요: <필드>"`로 바꾼다. 값이 틀린 요청(빈 문자열, 형식 오류)만 422다.
- 테스트는 실제 메일을 보내면 안 된다. 로컬 `.env`에 SMTP가 들어 있으므로 Task 1에서 `conftest.py`에 `config.SMTP_HOST`를 비우는 autouse fixture를 두고(CI와 같은 조건), 메일 내용을 보는 테스트는 `patch("app.services.<모듈>.send_mail", AsyncMock())`을 명시한다.
- 파일 이름은 하는 일을 드러낸다 (`client.py` 같은 이름 금지).
- 커밋·푸시·PR은 사용자가 직접 한다. 각 Task 끝의 커밋 단계는 메시지만 제안한다.
- 테스트 실행 (root 권한이 필요해서 사용자가 실행한다. 이하 `PYTEST`):
  `(set -a; source /Users/mac/PillyMate/.env; set +a; DB_USER=root DB_PASSWORD="$DB_ROOT_PASSWORD" DB_HOST=localhost DB_PORT="$DB_EXPOSE_PORT" uv run --no-sync pytest <대상> -q)`
- 린트: `uv run --no-sync ruff check app && uv run --no-sync ruff format --check app`
- `send_mail(to, subject, text)`는 위치 인자로 부른다. 테스트 도우미 `mailed_code`가 `await_args.args[0]`·`args[2]`를 읽는다.
- 로그를 확인하는 테스트는 로거 이름을 지정한다: `self.assertLogs("app.services.<모듈>", level="WARNING")`. `app` 로거가 `propagate = False`(`app/core/logger.py:24`)라서 이름 없이 잡으면 안 잡힌다.

## Review Focus

1. 인증한 뒤 이메일을 바꿔 가입: A 이메일 토큰으로 B 이메일 가입 → 422. (Task 5 `test_token_for_other_email_is_rejected`)
2. 같은 토큰 재사용: 한 번 쓴 토큰으로 다시 가입 → 422. 토큰 사용 처리는 `token_used_at__isnull=True` 조건 update의 결과 개수로 판정한다. 동시에 같은 이메일로 가입하는 경우는 `guardian.email` UNIQUE가 막는다. (Task 5 `test_token_cannot_be_reused`)
3. 인증 뒤 번호를 다시 받기: 이미 받은 토큰으로 실제 가입까지 된다. (Task 5 `test_send_verify_resend_then_signup_end_to_end`)
4. 대소문자만 다른 이메일로 보내기·확인·가입: 모두 같은 이메일로 취급. (Task 4 `test_verify_ignores_email_case`, Task 5 E2E)
5. 틀린 번호를 넣으면 오류를 돌려줘도 틀린 횟수가 남는다 (트랜잭션 뒤에 오류를 던짐). (Task 4 `test_fifth_wrong_code_locks`)

---

### Task 1: 인증번호 공통 함수 분리

**Files:**
- Create: `app/services/email_codes.py`
- Modify: `app/services/child_consents.py:60-106, 367-375, 398-470`, `app/tests/conftest.py` (메일 차단 fixture)
- Test: `app/tests/auth_apis/test_email_codes.py`

옮기지 않는 것: SMTP가 없을 때 로컬에서 번호를 로그로 남기는 처리(`MailNotConfiguredError` 분기)와 `send_mail` 호출은 각 서비스에 그대로 둔다. 옮기면 `test_child_consent_api.py`의 `patch("app.services.child_consents.send_mail")` 7곳이 효과를 잃는다.

**Interfaces:**
- Produces (`app/services/email_codes.py`):
  - 상수 `CODE_DIGITS = 6`, `CODE_MAX_ATTEMPTS = 5`, `CODE_RESEND_SECONDS = 60`
  - 메시지 `MAIL_FAILED_MESSAGE`, `CODE_TOO_SOON_MESSAGE`, `CODE_EXPIRED_MESSAGE`, `CODE_LOCKED_MESSAGE`, `CODE_WRONG_MESSAGE` (지금 `child_consents.py` 문구 그대로 옮김)
  - `def new_code() -> str` — `secrets.randbelow`로 0을 채운 6자리
  - `def new_salt() -> str` — `secrets.token_hex(16)`
  - `def code_hash(salt: str, code: str) -> str` — 지금 `_code_hash`와 같은 결과
  - `def mask_email(email: str) -> str` — 지금 함수 그대로

- [ ] **Step 1: 실패하는 테스트 작성** — `test_email_codes.py`
  - `test_new_code_is_six_digits`: 100번 뽑아 모두 `len == 6`이고 `isdigit()`
  - `test_code_hash_matches_previous_format`: `code_hash("ab", "123456") == hashlib.sha256(b"ab:123456").hexdigest()`
  - `test_mask_email`: `mask_email("abcd@naver.com") == "ab***@naver.com"`, `mask_email("broken") == "***"`
- [ ] **Step 2: 실패 확인** — `PYTEST app/tests/auth_apis/test_email_codes.py` → `ModuleNotFoundError`
- [ ] **Step 3: `email_codes.py` 만들고 `child_consents.py`가 가져다 쓰게 바꾸기** — `GUARDIAN_CODE_DIGITS`·`GUARDIAN_CODE_MAX_ATTEMPTS`·`GUARDIAN_CODE_RESEND_SECONDS`는 `= CODE_…` 별칭으로 남기고, 메시지 상수는 import로 다시 내보낸다. 동작은 바꾸지 않는다.
- [ ] **Step 3-1: 메일 차단 fixture** — `conftest.py`에 autouse fixture `no_real_mail(monkeypatch)`: `monkeypatch.setattr(config, "SMTP_HOST", "")`와 `monkeypatch.setattr(mailer, "_send", Mock())`(만일을 위한 이중 차단, assert 없음). CI(`.github/workflows/checks.yml`)에는 SMTP가 없어서 기존 테스트는 이미 이 조건에서 통과한다. 그래서 기존 테스트를 고칠 필요가 없다. 지금은 로컬 `.env`의 SMTP 때문에, 만 14세 미만 아이를 등록하는 테스트 10개 파일이 백그라운드(`app/apis/v1/child_routers.py:29`)에서 실제 메일을 보내려 한다. 메일 내용을 보는 테스트는 지금처럼 `send_mail`을 patch하므로 영향이 없다. `SMTP_HOST`를 다른 값으로 patch하는 테스트도 없다
- [ ] **Step 3-2: 트러블슈팅 기록** — 버그 수정이므로 CLAUDE.md 규칙대로 `docs/troubleshooting.md` 인프라·개발 환경 절에 항목을 넣는다: 문제 "로컬에서 테스트를 돌리면 .env의 SMTP로 실제 법정대리인 인증번호 메일을 보내려 함", 원인(아이 등록 테스트가 만 14세 미만이라 백그라운드 발송, conftest에 차단 없음), 해결(conftest에서 SMTP_HOST 비우기). PR 번호는 PR을 만든 뒤 채우고, 맨 위 "담당별 PR" 표에도 넣는다. 같은 PR에서 "남아 있는 문제"에 "법정대리인 인증번호 메일이 실패해도 번호 줄이 남아 바로 다시 받으면 429가 난다(`child_consents.py:408-429`). 가입 인증번호는 이번에 고쳤다"를 넣는다
- [ ] **Step 4: 통과 확인** — `PYTEST app` → 모두 PASS
- [ ] **Step 5: 커밋 메시지 제안** — `♻️ refactor: 인증번호 공통 함수를 email_codes로 분리하고, 테스트가 실제 메일을 보내지 않게 막기`

### Task 2: 모델·설정·마이그레이션 16

**Files:**
- Create: `app/models/signup_email_codes.py`, `app/models/guardian_consents.py`
- Modify: `app/core/db/databases.py:7-20` (`TORTOISE_APP_MODELS`에 두 모듈 추가), `app/core/config.py:94-96` (설정 2개, SMTP 주석을 "법정대리인 확인과 회원가입 인증번호 메일. 운영에서 비어 있으면 가입이 막힌다"로), `app/services/mailer.py:1-5` (docstring 같은 내용으로)
- Modify: `envs/example.local.env:62-67`, `envs/example.prod.env:65-70` (SMTP 주석 같은 내용으로, `SIGNUP_CODE_EXPIRE_MINUTES=10`, `SIGNUP_TOKEN_EXPIRE_MINUTES=30` 추가)
- Create (생성됨): `app/core/db/migrations/models/16_*_signup_email_verification.py`
- Test: `app/tests/auth_apis/test_signup_models.py`

**Interfaces:**
- Produces:
  - `SignupEmailCode` (table `signup_email_code`, PK `code_id`): `email: CharField(255, db_index=True)` (`index=`는 tortoise 0.25.3에서 deprecated), `salt: CharField(32)`, `code_hash: CharField(64)`, `expires_at`, `attempts: SmallIntField(default=0)`, `verified_at: null`, `token_hash: CharField(64, null=True, unique=True)`, `token_expires_at: null`, `token_used_at: null`, `created_at: auto_now_add`
  - `GuardianConsentItem(StrEnum)`: `TERMS`, `PRIVACY`
  - `GuardianConsent` (table `guardian_consent`, PK `consent_id`): `guardian` FK → `models.Guardian`, `related_name="consents"`, `on_delete=CASCADE`, `source_field="guardian_id"`; `item: CharEnumField(GuardianConsentItem, max_length=20)`, `version: CharField(40)`, `agreed_at`, `withdrawn_at: null`
  - 칼럼 설명(description)은 설계 문서 4-1 표 문구를 쓴다.

- [ ] **Step 1: 실패하는 테스트 작성** — `test_signup_models.py`
  - `test_guardian_consent_is_deleted_with_guardian`: 보호자 하나에 `TERMS` 줄을 만들고 보호자를 지우면 `GuardianConsent.filter(guardian_id=…).count() == 0`
  - `test_token_hash_is_unique`: 같은 `token_hash`로 두 줄 만들면 `IntegrityError`
- [ ] **Step 2: 실패 확인** — `PYTEST app/tests/auth_apis/test_signup_models.py` → import 오류
- [ ] **Step 3: 모델·설정 추가, `TORTOISE_APP_MODELS` 등록**
- [ ] **Step 4: 마이그레이션 생성·적용**
  - `docker exec fastapi uv run --no-sync aerich migrate --name signup_email_verification` → `16_…_signup_email_verification.py` 생성
  - 생성된 파일에 두 `CREATE TABLE`과 `signup_email_code.email` 인덱스, `token_hash` UNIQUE가 있는지 읽어서 확인. 다른 테이블 변경이 섞여 있으면 멈추고 원인을 본다
  - `docker exec fastapi uv run --no-sync aerich upgrade` → `Success upgrading to 16_…`
  - `docker exec fastapi uv run --no-sync aerich heads` → `No available heads.`
- [ ] **Step 5: 통과 확인** — `PYTEST app/tests/auth_apis/test_signup_models.py` → PASS
- [ ] **Step 6: 커밋 메시지 제안** — `🗃️ db: 가입 이메일 인증번호·보호자 약관 동의 테이블 추가 (마이그레이션 16)`

### Task 3: 인증번호 보내기 API

**Files:**
- Create: `app/services/signup_verification.py`
- Modify: `app/dtos/auth.py`, `app/apis/v1/auth_routers.py`, `docs/specifications/2026-12-04_API_명세서_v2.0_thgPwls98.md` (2절 목록, 3절 새 항목, 12절 에러 표)
- Test: `app/tests/auth_apis/test_signup_email_code_api.py`

**Interfaces:**
- Consumes: Task 1 `new_code`, `new_salt`, `code_hash`, `mask_email`, 상수·메시지. Task 2 `SignupEmailCode`. `app.services.mailer.send_mail`, `MailNotConfiguredError`. `app.repositories.guardian_repository.GuardianRepository`
- Produces:
  - `EMAIL_TAKEN_MESSAGE = "이미 가입된 이메일이에요."`를 이 모듈로 옮긴다. `app/services/auth.py`는 `from app.services.signup_verification import EMAIL_TAKEN_MESSAGE`로 가져온다
  - DTO `SignupCodeRequest { email: Annotated[EmailStr, AfterValidator(_lower)] }`
  - DTO `SignupCodeSentResponse { expires_at: datetime, resend_after_seconds: int }` — `expires_at`은 `app/dtos/child_consents.py`의 `_kst` 직렬화와 같은 형식
  - `async def send_signup_code(email: str) -> SignupCodeSentResponse`
  - 라우트 `POST /auth/signup/email-code` → 200
  - 메일 제목 상수 `SIGNUP_MAIL_SUBJECT = "[PillyMate] 회원가입 인증번호 {code}"`, 본문에 `인증번호: {code}` 줄과 `config.SIGNUP_CODE_EXPIRE_MINUTES`분·`CODE_MAX_ATTEMPTS`회 안내(숫자를 문구에 고정하지 않는다), "직접 요청하지 않았다면 이 메일을 무시해 주세요." 문장

- [ ] **Step 1: 실패하는 테스트 작성** — 메일은 `patch("app.services.signup_verification.send_mail", AsyncMock())`
  - `test_sends_code_to_email`: 200, `send.await_args.args[0] == "new@example.com"`, 본문에서 꺼낸 번호가 6자리, 저장된 줄의 `code_hash`·`salt`에 번호 원문 없음, 응답 `resend_after_seconds == 60`
  - `test_taken_email_returns_409`: 가입된 보호자(`Guardian.create`로 직접)의 이메일을 대문자로 보내면 409, `detail == EMAIL_TAKEN_MESSAGE`, 메일 안 보냄
  - `test_resend_within_a_minute_returns_429`: 두 번째 요청 429, `detail == CODE_TOO_SOON_MESSAGE`
  - `test_resend_expires_previous_code`: 첫 줄의 `created_at`을 2분 전으로 돌리고 다시 보내면, 첫 줄 `expires_at <= now()`
  - `test_mail_failure_returns_503`: `send_mail`이 `OSError` → 503, `detail == MAIL_FAILED_MESSAGE`, 방금 만든 줄이 지워져 그 이메일의 줄이 0개
  - `test_mail_failure_then_immediate_retry`: 503 다음 바로(시각을 돌리지 않고) 다시 요청 → 200 (429가 아님)
  - `test_mail_failure_keeps_previous_code`: 번호를 받고 `created_at`을 2분 전으로 돌린 뒤 다시 받기가 503 → 먼저 받은 줄의 `expires_at`이 여전히 미래
  - `test_no_smtp_on_prod_returns_503`: `patch.object(config, "SMTP_HOST", "")`, `patch.object(config, "ENV", Env.PROD)`, 실제 `send_mail` → 503
  - `test_no_smtp_on_local_logs_code_and_succeeds`: `ENV=LOCAL`, `SMTP_HOST=""` → 200, `self.assertLogs("app.services.signup_verification", level="WARNING")`에 6자리 번호가 있고 이메일 원문은 없음(`mask_email` 값만)
- [ ] **Step 2: 실패 확인** — `PYTEST app/tests/auth_apis/test_signup_email_code_api.py` → 404 또는 import 오류
- [ ] **Step 3: DTO·서비스·라우트 구현** — 흐름은 `child_consents.send_guardian_code`와 같다: 가입 여부(`GuardianRepository().exists_by_email`) → 마지막 줄 `created_at` 60초 검사 → 새 줄 생성 → 메일 → **메일이 성공한 뒤에** `SignupEmailCode.filter(email=email, verified_at__isnull=True, id__lt=row.id, expires_at__gt=current).update(expires_at=current)`로 예전 번호를 만료 처리. 만료 시각은 `config.SIGNUP_CODE_EXPIRE_MINUTES`. 메일이 실패하면(503 두 경우 모두) 방금 만든 줄만 지우고 503을 던진다. 그래서 받지 못한 번호가 남지 않고, 바로 다시 눌러도 429가 나지 않으며, 이미 받아 둔 예전 번호도 살아 있다. 확인 API는 가장 최근 줄만 보므로 예전 번호가 잠깐 남아도 보안상 차이는 없다 (`child_consents.send_guardian_code`와 다른 점)
- [ ] **Step 4: 통과 확인** — 같은 명령 → PASS
- [ ] **Step 5: API 명세서 갱신** — 2절 목록에 `POST /auth/signup/email-code`(인증 불필요, S-01), 3절에 요청·응답·에러(409/429/503), 12절 에러 표에 같은 줄
- [ ] **Step 6: 커밋 메시지 제안** — `✨ feat: 회원가입 이메일 인증번호 보내기 API (이미 가입된 이메일이면 409)`

### Task 4: 인증번호 확인 API

**Files:**
- Modify: `app/services/signup_verification.py`, `app/dtos/auth.py`, `app/apis/v1/auth_routers.py`, API 명세서 2·3·12절
- Test: `app/tests/auth_apis/test_signup_email_code_api.py` (같은 파일에 `TestVerifySignupCode` 추가)

**Interfaces:**
- Consumes: Task 3 `send_signup_code`, `SignupEmailCode`, Task 1 메시지, `app.services.child_shares.hash_token`
- Produces:
  - DTO `SignupCodeVerifyRequest { email: Annotated[EmailStr, AfterValidator(_lower)], code: Annotated[str, Field(pattern=r"^\d{6}$")] }`
  - DTO `SignupCodeVerifiedResponse { verification_token: str, expires_at: datetime }`
  - `async def verify_signup_code(email: str, code: str) -> SignupCodeVerifiedResponse`
  - 라우트 `POST /auth/signup/email-code/verify` → 200

- [ ] **Step 1: 실패하는 테스트 작성** — 모든 테스트에서 `patch("app.services.signup_verification.send_mail", AsyncMock())`로 메일을 받는다. 본문에서 번호를 꺼내는 도우미 `mailed_code(send) -> str`는 `test_child_consent_api.mailed_code`와 같은 방식으로 이 파일에 둔다 (Task 5 E2E도 가져다 쓴다)
  - `test_right_code_returns_token`: 200, 토큰 길이 ≥ 40, 저장된 `token_hash == hash_token(token)`, `verified_at`이 채워짐, 토큰 원문은 DB에 없음
  - `test_wrong_code_returns_400_with_left`: 400, `detail == CODE_WRONG_MESSAGE.format(left=4)`
  - `test_fifth_wrong_code_locks`: 다섯 번째 틀림 410 `CODE_LOCKED_MESSAGE`, 줄의 `attempts == 5`, 그 뒤 맞는 번호도 410
  - `test_expired_code_returns_410`: `expires_at`을 과거로 돌리면 410 `CODE_EXPIRED_MESSAGE`
  - `test_code_cannot_be_used_twice`: 맞는 번호 두 번째 요청 410
  - `test_verify_ignores_email_case`: `New@Example.com`으로 보내고 `new@example.com`으로 확인 → 200
  - `test_resend_after_verify_keeps_token_row`: 인증 뒤 `created_at`을 2분 전으로 돌리고 다시 보내기 → 200이고, 먼저 받은 토큰 줄의 `token_hash`·`token_expires_at`이 바뀌지 않음 (실제 가입까지는 Task 5 E2E가 확인)
- [ ] **Step 2: 실패 확인** — 404
- [ ] **Step 3: 구현** — `confirm_guardian_code`와 같은 구조: 트랜잭션 안에서 `email`·`verified_at__isnull=True` 줄을 `-id` 순으로 `select_for_update().first()`, 오류는 트랜잭션 밖에서 던진다. 맞으면 `verified_at`, `token_hash`, `token_expires_at = now + SIGNUP_TOKEN_EXPIRE_MINUTES` 저장
- [ ] **Step 4: 통과 확인** — `PYTEST app/tests/auth_apis/test_signup_email_code_api.py` → PASS
- [ ] **Step 5: API 명세서 갱신** — 확인 API의 요청·응답·에러(400/410)
- [ ] **Step 6: 커밋 메시지 제안** — `✨ feat: 회원가입 이메일 인증번호 확인 API (맞으면 1회용 가입 토큰 발급)`

### Task 5: 가입에 토큰·약관 동의 받기 + 기존 테스트 옮기기 + 데모 시드

**Files:**
- Modify: `app/dtos/auth.py` (`SignUpRequest`), `app/services/auth.py:24-43`, `app/services/signup_verification.py`, `app/repositories/guardian_repository.py` (필요하면), `app/scripts/seed_guardians.py:34-43`
- Modify (탈퇴): `app/services/guardians.py:34-38` — 탈퇴 트랜잭션 안에서 `SignupEmailCode.filter(email=guardian.email).delete()`. `guardian_consent`는 CASCADE로 지워진다
- Modify (탈퇴 테스트): `app/tests/me_apis/test_withdraw_api.py:74-88` `counts(self, guardian_id)` → `counts(self, guardian_id: int, email: str)`로 바꾸고 `"guardian_consent"`, `"signup_email_code": SignupEmailCode.filter(email=email).count()` 추가. 호출부 `:92, :93, :99, :101, :107, :118, :160, :171`을 모두 고친다. `:98`의 `assert all(before.values())`가 통과하도록 가입은 `verified_signup_payload`로 한다 (동의 2줄, 인증 줄 1개가 생긴다)
- Modify (테스트 도우미): `app/tests/auth_apis/helpers.py`
- Modify (호출부 바꾸기): `app/tests/auth_apis/test_signup_api.py`, `test_login_api.py:13,27,32,65`, `app/tests/child_apis/test_child_api.py:25`, `app/tests/me_apis/test_me_api.py:13`, `test_withdraw_api.py:131`, `app/tests/drug_apis/test_drug_search_api.py:13`, `app/tests/prescription_apis/test_prescription_guide_apis.py:36-37` (변수 `signup`에 담아 넘기므로 그 줄을 `await verified_signup_payload(...)`로), `app/tests/prescription_registration_apis/test_prescription_registration_api.py:47`
- Modify: API 명세서 3절 1번(회원가입) 요청 필드·에러, 12절 에러 표
- Test: `app/tests/auth_apis/test_signup_api.py`

**Interfaces:**
- Consumes: Task 2 `GuardianConsent`, `GuardianConsentItem`, `SignupEmailCode`. Task 4가 만든 토큰 줄. `hash_token`
- Produces:
  - DTO `SignupAgreements { terms_version: ConsentVersion, privacy_version: ConsentVersion }` (`ConsentVersion`은 `app/dtos/child_consents.py`의 것)
  - `SignUpRequest`에 `email_verification_token: Annotated[str, Field(min_length=1, max_length=100)]`, `agreements: SignupAgreements` 추가 (둘 다 필수)
  - `SIGNUP_VERIFICATION_REQUIRED_MESSAGE = "이메일 인증을 다시 해 주세요."` (`app/services/signup_verification.py`에 정의, `auth.py`는 import)
  - `async def use_signup_token(email: str, token: str) -> None` (`signup_verification.py`) — 트랜잭션 안에서 불린다. `token_hash`로 줄을 찾아 이메일 일치·`token_expires_at` 이후가 아님(번호의 `expires_at`은 보지 않는다)·`token_used_at` 없음을 확인하고, `filter(id=…, token_used_at__isnull=True).update(token_used_at=now)`의 결과가 1이 아니면 422. 어떤 조건이 틀렸는지 구분하지 않는다
  - 테스트 도우미 `async def verified_signup_payload(**overrides: object) -> dict[str, object]` (`helpers.py`) — `signup_payload(**overrides)`를 만들고, 그 이메일(소문자)로 `verified_at`·`token_hash`·`token_expires_at`(30분 뒤)이 채워진 `SignupEmailCode` 줄을 DB에 바로 만든 뒤, `email_verification_token`과 `agreements={"terms_version": "test", "privacy_version": "test"}`를 넣어 돌려준다. `overrides`에 `email_verification_token`이 있으면 **DB 줄을 만들지 않고** 그 값만 페이로드에 넣는다 (같은 `token_hash`가 두 번 들어가 UNIQUE 오류가 나거나, 다른 이메일에 유효한 줄이 생겨 테스트가 거짓으로 통과하는 것을 막는다). 줄을 만들 때 `salt`·`code_hash`는 아무 값, `expires_at`은 지금 시각이면 된다

- [ ] **Step 1: 실패하는 테스트 작성** (`test_signup_api.py`)
  - `test_signup_saves_two_consents`: 201, `GuardianConsent` 2줄(`TERMS`·`PRIVACY`), 버전 `"test"`, `agreed_at`이 요청 전후 사이, 토큰 줄 `token_used_at` 채워짐
  - `test_signup_without_token_returns_400`: 토큰 필드 없음 → 400, `detail == "필수 항목을 입력해 주세요: email_verification_token"`
  - `test_send_verify_resend_then_signup_end_to_end`: `send_mail` patch, `New@Example.com`으로 받기 → `mailed_code`로 확인 → 줄의 `created_at`을 2분 전으로 돌리고 다시 받기 → 먼저 받은 토큰과 `NEW@example.com`으로 가입 → 201, `GuardianConsent` 2줄
  - `test_unknown_token_returns_422`: 아무 문자열 → 422, `detail == SIGNUP_VERIFICATION_REQUIRED_MESSAGE`, 보호자 안 생김
  - `test_token_for_other_email_is_rejected`: A 이메일로 만든 토큰으로 B 이메일 가입 → 422, 보호자 안 생김
  - `test_expired_token_returns_422`: `token_expires_at`을 과거로 → 422
  - `test_token_cannot_be_reused`: 같은 페이로드로 가입 → 201, 그 보호자를 지우고 같은 페이로드로 다시 → 422
  - `test_missing_agreements_returns_400`: `agreements` 없음 → 400 `"필수 항목을 입력해 주세요: agreements"`, `agreements: {}` → 400이고 detail에 `terms_version`·`privacy_version`이 들어 있음, `privacy_version=""` → 422
  - `test_failed_token_leaves_no_consents`: 422일 때 `GuardianConsent.count() == 0`
  - `test_withdraw_removes_signup_codes` (`test_withdraw_api.py`): 가입한 이메일의 `signup_email_code` 줄이 탈퇴 뒤 0개, 다른 이메일 줄은 남음
  - 기존 테스트(소문자 저장, 409 중복, 비밀번호 길이, 나이, 필수 항목 누락 `test_signup_api.py:35-40`·`:84-89`)는 모두 `await verified_signup_payload(...)`로 바꿔 그대로 통과해야 한다. 누락 테스트는 detail 문구를 정확히 비교하므로 토큰·agreements가 페이로드에 들어 있어야 한다. 409 중복 테스트는 두 번째 요청도 새 토큰으로 보낸다
- [ ] **Step 2: 실패 확인** — `PYTEST app/tests/auth_apis/test_signup_api.py` → 새 테스트 FAIL
- [ ] **Step 3: 구현** — `AuthService.signup` 순서: 비밀번호 길이 → 나이 → 이메일 중복(409) → `in_transaction()` 안에서 `use_signup_token` → 보호자 생성 → `GuardianConsent` 2줄(`agreed_at`은 같은 `now()`). 기존 `IntegrityError` → 409 처리는 유지한다. `except`는 `async with in_transaction()` 바깥에 두어, 동시 가입으로 409가 나면 토큰 사용 처리까지 되돌려지게 한다
- [ ] **Step 4: 테스트 도우미 추가하고 호출부 8개 파일 바꾸기** — 모두 `json=signup_payload(...)` → `json=await verified_signup_payload(...)`. `signup_payload`를 더는 쓰지 않는 파일(`test_withdraw_api.py:34`, `test_prescription_guide_apis.py:22` 등)은 import도 `verified_signup_payload`로 바꾼다 (ruff F401)
- [ ] **Step 5: 데모 시드** — `seed_guardians.py`에서 `created`가 참일 때만 `TERMS`·`PRIVACY` 줄을 버전 `"seed"`로 만든다. 이미 있던 데모 계정은 건드리지 않는다
- [ ] **Step 6: 전체 테스트·린트** — `PYTEST app` → 전부 PASS, 린트 통과
- [ ] **Step 7: API 명세서 갱신** — 1번 회원가입 요청 예시에 `email_verification_token`, `agreements` 추가, 422 "이메일 인증을 다시 해 주세요."와 400 필수 항목 누락 에러 줄 추가
- [ ] **Step 8: 커밋 메시지 제안** — `✨ feat: 회원가입에 이메일 인증 토큰과 약관 동의 버전을 받아 동의 기록 저장`

### Task 6: 가입 화면 연결 + 남은 문서

**Files:**
- Create: `frontend/src/api/signupVerification.js`
- Modify: `frontend/src/screens/auth.jsx` (상태 38-47, `validate` 77-139, `handleSubmit` 160-265, 이메일 칸 484-510), `frontend/src/data/privacy.js`
- Modify (문서): API 명세서 v2.0 미정 표 1156줄 '이메일 중복 확인' 줄 삭제, `docs/discussions/2026-12-04_MVP_개선사항_JR1121-oss.md:43` REQ-USER-001 상태 `완료`

**Interfaces:**
- Consumes: Task 3·4·5 API
- Produces:
  - `privacy.js`: `export const SIGNUP_TERMS_VERSION = 'draft-2026-12';`, `export const SIGNUP_PRIVACY_VERSION = 'draft-2026-12';`
  - `signupVerification.js`: `requestSignupCode(email) -> Promise<{ expires_at, resend_after_seconds }>`, `verifySignupCode(email, code) -> Promise<{ verification_token, expires_at }>`. 실패하면 서버 `detail` 문구를 담은 `SignupVerificationError(message, status)`를 던진다 (`childConsents.js`의 `request` 구조를 따른다, 인증 헤더 없음)

- [ ] **Step 1: API 함수와 버전 상수 추가**
- [ ] **Step 2: 화면 바꾸기**
  - '중복 확인' 버튼 → `[인증번호 받기]`. 누르면 먼저 `validate()`와 같은 이메일 형식·40자 검사를 하고, 통과할 때만 서버를 부른다. 성공하면 번호 입력칸(숫자 6자리) + `[확인]`, 60초 동안 `[다시 받기]` 비활성
  - 번호 칸은 가입 `<form>` 안에 있으므로, 번호 칸에서 Enter를 누르면 `preventDefault` 후 확인을 부른다 (가입 요청이 나가지 않게)
  - 확인되면 토큰을 상태에만 두고, 이메일 칸을 잠그고 "인증됨" 표시와 `[이메일 바꾸기]` 버튼. 누르면 토큰·번호를 비운다
  - 서버 오류 문구(409·429·400·410·503)는 이메일 칸 근처 오류로 보여 준다
  - `validate()`: 가입이고 토큰이 없으면 `'이메일 인증을 먼저 해 주세요.'`
  - 가입 요청 본문에 `email_verification_token`, `agreements: { terms_version: SIGNUP_TERMS_VERSION, privacy_version: SIGNUP_PRIVACY_VERSION }` 추가
  - 가입 성공·모드 전환(`changeMode`) 때 인증 상태도 비운다
  - 가입 응답의 `detail`이 "이메일 인증을 다시 해 주세요."와 같을 때만 토큰을 비우고 인증 단계로 돌린다 (비밀번호·나이 오류도 422라서 상태 코드로 판단하지 않는다)
- [ ] **Step 3: 빌드 확인** — `npm --prefix frontend run build` → 오류 없음
- [ ] **Step 4: 브라우저 확인** — 로컬 SMTP로 실제 메일이 나가므로, **받을 메일 주소는 반드시 사용자에게 묻고**, 받은 번호도 사용자에게 받아 입력한다. 다른 주소로는 보내지 않는다. `preview_start {name: "frontend"}`로 가입 화면을 열고 받기 → 확인 → 가입 → 로그인까지, 그리고 이미 가입된 이메일(`demo@pillymate.com`)로 받기 → "이미 가입된 이메일이에요."(메일 안 나감)를 확인한다. 스크린샷을 남긴다
- [ ] **Step 5: 문서 정리** — 미정 표 줄 삭제, REQ-USER-001 완료
- [ ] **Step 6: 커밋 메시지 제안** — `✨ feat: 가입 화면 '중복 확인'을 이메일 인증번호 받기·확인으로 바꾸고 약관 동의 버전 보내기`
