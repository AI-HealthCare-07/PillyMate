import os
import uuid
import zoneinfo
from dataclasses import field
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Env(StrEnum):
    LOCAL = "local"
    DEV = "dev"
    PROD = "prod"


# 운영(ENV=prod)에서 쓰면 안 되는 SECRET_KEY. 예전 envs/example.*.env에 들어 있던 예시 값이다 (NFR-SEC-002)
EXAMPLE_SECRET_KEYS = frozenset({"oz-codingschool-AI-health260127!@"})
MIN_PROD_SECRET_KEY_LENGTH = 32
DEFAULT_SECRET_KEY_PREFIX = "default-secret-key"


class Config(BaseSettings):
    # hide_input_in_errors: 설정 오류로 켜지지 않을 때 로그에 입력값(비밀번호·키)이 찍히지 않게 한다.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="allow", hide_input_in_errors=True
    )

    ENV: Env = Env.LOCAL
    SECRET_KEY: str = f"{DEFAULT_SECRET_KEY_PREFIX}{uuid.uuid4().hex}"
    TIMEZONE: zoneinfo.ZoneInfo = field(default_factory=lambda: zoneinfo.ZoneInfo("Asia/Seoul"))
    TEMPLATE_DIR: str = os.path.join(Path(__file__).resolve().parent.parent, "templates")

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "pw1234"
    DB_NAME: str = "ai_health"
    DB_CONNECT_TIMEOUT: int = 5
    DB_CONNECTION_POOL_MAXSIZE: int = 10

    JWT_ALGORITHM: str = "HS256"
    # 명세서 1절: 토큰 유효시간 12시간, 리프레시 토큰 없음
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 12 * 60
    JWT_LEEWAY: int = 5

    # CORS: 허용할 프론트 주소를 쉼표로 구분 (예: "http://localhost:5173,https://pillymate.example.com")
    # 기본값은 로컬 FE 개발 서버. 빈 값("")이면 CORS 미들웨어를 붙이지 않음 (FE·BE가 같은 도메인인 경우)
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    # 이미지 저장소: "local"이면 S3 없이 로컬 폴더에 저장 (개발용), "s3"면 AWS S3 사용
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_DIR: str = os.path.join(Path(__file__).resolve().parent.parent.parent, ".local_storage")
    AWS_REGION: str = "ap-southeast-2"
    S3_BUCKET: str = ""
    S3_PRESIGNED_URL_EXPIRE_SECONDS: int = 600  # 명세 6번: presigned URL 10분 유효
    # 처방 원본 사진 자동 정리 간격(초) (services/prescription_image): 확정 뒤 삭제 실패 재시도 + 확정하지 않은 사진 7일 뒤 삭제.
    # 기존 사진도 같은 기준으로 지운다. 0이면 자동 정리를 끈다(확정 직후 삭제·가이드 생성 때 재시도는 그대로).
    PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS: int = 600
    # 여러 서버 프로세스(uvicorn workers)가 한 번에 하나만 정리하도록 잠글 때 쓰는 Redis(docker-compose의 redis)
    REDIS_URL: str = "redis://redis:6379/0"

    # 외부 API 키: 코드에 넣지 않고 환경변수 또는 Secrets Manager로만 주입
    CLOVA_OCR_URL: str = ""
    CLOVA_OCR_SECRET: str = ""
    ANTHROPIC_API_KEY: str = ""
    # 가이드·챗봇이 함께 쓰는 Claude 모델 (app/services/guide/llm_client.py). 기본은 Haiku.
    # 확인한 모델은 claude-haiku-5-5·claude-sonnet-5-5뿐이다. Opus 5.5는 아직 안 된다(도구 강제 호출 거절·생각을 끌 수 없음).
    # 바꾸면 가이드 평가(evals/guide)로 전후를 비교한다. 1회 호출 25초 제한은 그대로다.
    LLM_MODEL: str = "claude-haiku-5-5"
    # 가이드 LLM에 좋은 답 예시 2개(app/resources/guide/few_shot/ex*.json)를 시스템 프롬프트 뒤에 붙인다 (services/guide/few_shot).
    # 111건 평가 위반 0개 비율 86% → 95% (docs/experiments/few-shot_6차·111건_재평가_및_약사확인이유_양식_2026-12-17.md). 끄려면 .env에 false
    GUIDE_FEW_SHOT_ENABLED: bool = True
    # 챗봇 RAG (app/services/chat/rag.py): 지금 처방 관련 공공 원문에서 문단을 찾아 LLM에 함께 준다. 끄려면 .env에 false
    CHAT_RAG_ENABLED: bool = True
    # 챗봇 문단 찾는 방법 (rag.retrieve): bm25(글자 비교, 기본) / vector(뜻 비교) / hybrid(둘을 RRF로 합침).
    # vector·hybrid는 벡터 DB가 필요하다. 벡터 DB를 열 수 없으면 bm25로 답한다. 어느 쪽을 쓸지는 비교 실험 뒤 정한다.
    CHAT_RAG_MODE: Literal["bm25", "vector", "hybrid"] = "bm25"
    # BM25에 넣을 조각을 자르는 방법 (bm25·hybrid 둘 다): bigram(글자 두 개씩, 설치 없음) / kiwi(형태소, 노션 가이드 방식).
    # kiwi는 rag 의존성 그룹(kiwipiepy)이 필요하다. 어느 쪽을 쓸지는 비교 실험(evals/chat/compare_methods.py) 뒤 정한다.
    CHAT_BM25_TOKENIZER: Literal["bigram", "kiwi"] = "bigram"
    # 벡터 검색에서 이 유사도(코사인, -1~1) 미만인 문단은 주지 않는다. 0이면 거르지 않는다. 값은 비교 실험 뒤 정한다.
    CHAT_VECTOR_MIN_SIMILARITY: float = 0.0
    # 챗봇 벡터 DB (app/services/chat/vector_store.py, 12/8 멘토링). rag 의존성 그룹이 필요하다 (uv sync --group rag)
    # 미리 채우기: scripts/rag/build_chat_vector_index.py (안 채워도 처음 보는 문단은 질문할 때 계산한다)
    # 임베딩 모델: 'text-embedding-'으로 시작하면 OpenAI API(OPENAI_API_KEY 필요, 질문이 OpenAI로 나감),
    # 그 밖에는 내 컴퓨터에서 계산하는 fastembed 모델. 기본은 키 없이 도는 로컬 모델이고, 어느 쪽을 쓸지는 비교 실험 뒤 정한다.
    CHAT_EMBEDDING_MODEL: str = "intfloat/multilingual-e5-small"
    # 보호자 질문을 OpenAI로 보내도 되는지. 동의 화면의 국외 이전 안내(AddChildConsent.jsx, childConsent.jsx)에는
    # 지금 Anthropic만 있어서 false다. OpenAI 모델을 서비스에서 쓰려면 동의 문구·버전을 먼저 바꾸고 true로 한다.
    # false면 OpenAI 모델을 골라도 챗봇은 BM25로 답한다 (미리 채우기 스크립트는 공공 원문만 보내므로 상관없다).
    CHAT_OPENAI_QUESTIONS_CONSENTED: bool = False
    OPENAI_API_KEY: str = ""  # 비밀값: .env 에만 넣는다
    CHROMA_DIR: str = os.path.join(Path(__file__).resolve().parent.parent.parent, ".chroma")
    FASTEMBED_CACHE_DIR: str = os.path.join(Path(__file__).resolve().parent.parent.parent, ".cache", "fastembed")

    # 식약처 공공데이터 API (공공데이터포털 일반 인증키 하나로 함께 씀. API마다 활용신청은 따로)
    MFDS_API_KEY: str = ""  # 비밀값: .env 에만 넣는다 (Decoding 키)
    # 허가정보: 보험코드·이름 → 주성분
    MFDS_PERMIT_URL: str = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08"
    # DUR: 연령금기·효능군중복·병용금기 (2차)
    MFDS_DUR_URL: str = "https://apis.data.go.kr/1471000/DURPrdlstInfoService03"
    # 동일 처방 DUR 병용금기 실험·검증용 설정 (app/services/guide/dur_combination.py).
    # 기본 꺼짐 유지. 실제 가이드는 이 설정과 관계없이 동일 처방 DUR 병용금기를 검사하지 않는다.
    # 다른 처방·집 약의 DUR 검사(medication_interactions) 및 DUR 연령금기와는 별개다.
    # 출처: api(기본) = 식약처 DUR 품목정보 API(이용허락범위 제한 없음, MFDS_API_KEY) / table = 로컬 CSV 표
    # (공공누리 제2유형·상업적 이용금지라 Git·이미지에 넣지 않음). 켜도 API가 실패하거나 표가 없·깨지면 기존 판단만 쓴다.
    DUR_COMBINATION_ENABLED: bool = False
    DUR_COMBINATION_SOURCE: str = "api"
    DUR_COMBINATION_PATH: str = os.path.join(Path(__file__).resolve().parent.parent, "data", "dur_combination.json.gz")
    # 의약품개요정보(e약은요): 일반의약품 쉬운 말 설명. 활용신청한 키가 MFDS_API_KEY와 다르면 여기에 (Decoding 키)
    DATA_GO_KR_KEY: str = ""
    MFDS_EASY_DRUG_URL: str = "https://apis.data.go.kr/1471000/DrbEasyDrugInfoService"
    # 심평원 질병정보서비스: 질병분류기호별 나이대·성별 환자 수 (Decoding 키). 소아 다빈도 순위표를 만들 때만 쓴다
    # (scripts/rag/rank_pediatric_diseases.py). 공식 병명은 상병마스터(app/data/kcd_master.csv)에서 찾는다
    HIRA_DISEASE_API_KEY: str = ""
    HIRA_DISEASE_URL: str = "https://apis.data.go.kr/B551182/diseaseInfoService1"
    # 질병관리청 국가건강정보포털 건강정보 API (국가건강정보포털에서 신청한 키)
    KDCA_HEALTH_API_KEY: str = ""

    # 웹 푸시(VAPID): 한 번 생성한 키 쌍을 계속 쓴다. 실서버 키를 바꾸면 기존 구독이 모두 무효가 됨
    VAPID_PUBLIC_KEY: str = ""  # 프론트가 구독할 때 쓰는 공개 키 (노출돼도 됨)
    VAPID_PRIVATE_KEY: str = ""  # 비밀값: .env 에만 넣는다
    VAPID_SUBJECT: str = ""  # 푸시 서버가 연락할 주소. 예: "mailto:team@pillymate.com"

    # 카카오 로그인 (OAuth 2.0)
    KAKAO_REST_API_KEY: str = ""
    KAKAO_CLIENT_SECRET: str = ""
    KAKAO_ADMIN_KEY: str = ""
    KAKAO_APP_ID: str = ""
    KAKAO_REDIRECT_URI: str = "http://localhost:5173/api/v1/auth/kakao/callback"

    # 데모 로그인(A1): 배포 환경에서 false로 끄면 404. 데모 보호자는 app/scripts/seed_guardians.py로 만든다.
    DEMO_LOGIN_ENABLED: bool = False
    DEMO_GUARDIAN_EMAIL: str = "demo@pillymate.com"

    # 부보호자 초대 링크(REQ-UX-001): 링크 앞부분이 될 프론트 주소와 유효 시간.
    # 링크는 {FRONTEND_BASE_URL}/invite#{token} 형태이고, QR은 프론트가 이 링크로 만든다.
    # 링크는 1시간, PIN은 10분 (12/10). PIN이 지나면 같은 링크에 PIN만 새로 받고, 링크가 지나면 '링크 바꾸기'로 새로 발급한다.
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    CHILD_INVITE_EXPIRE_MINUTES: int = 60
    CHILD_INVITE_PIN_EXPIRE_MINUTES: int = 10
    # 만 14세 이상 아이 본인 동의 링크 ({FRONTEND_BASE_URL}/child-consent#{token}) 유효 시간
    CHILD_CONSENT_LINK_EXPIRE_HOURS: int = 72
    # 만 14세 미만 아이 법정대리인 확인 메일의 인증번호(6자리) 유효 시간
    GUARDIAN_CODE_EXPIRE_MINUTES: int = 10
    # 회원가입 이메일 인증번호(6자리) 유효 시간, 인증 뒤 받는 토큰 유효 시간
    SIGNUP_CODE_EXPIRE_MINUTES: int = 10
    SIGNUP_TOKEN_EXPIRE_MINUTES: int = 30
    # 한 이메일이 1시간에 받을 수 있는 가입 인증번호 수 (1분 간격과 별도). 5번이면 하루 맞혀 볼 수 있는 횟수가 600번
    SIGNUP_CODE_SENDS_PER_HOUR: int = 5
    # 가입 인증 줄(가입하지 않은 이메일 포함)을 지우는 주기. 0이면 끈다
    SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS: int = 24 * 60 * 60
    # 챗봇 대화를 두는 날 수(동의 문구에 적은 값과 같게)와, 지난 대화를 지우는 주기(0이면 끈다. 꺼도 조회에는 나오지 않는다)
    CHAT_HISTORY_DAYS: int = 30
    CHAT_HISTORY_CLEANUP_INTERVAL_SECONDS: int = 24 * 60 * 60
    # 지금 가입 화면의 약관·개인정보 동의 문구 버전. 다른 값으로 가입하면 거절한다.
    # frontend/src/data/privacy.js의 SIGNUP_TERMS_VERSION·SIGNUP_PRIVACY_VERSION과 같이 올린다
    SIGNUP_TERMS_VERSION: str = "draft-2026-12"
    SIGNUP_PRIVACY_VERSION: str = "draft-2026-12e"

    # 메일 발송(SMTP) — 법정대리인 확인, 회원가입, 비밀번호 다시 정하기 인증번호 메일.
    # 운영에서 비어 있으면 가입과 비밀번호 다시 정하기가 막힌다.
    # 예: Gmail은 smtp.gmail.com / 587, 앱 비밀번호. 네이버는 smtp.naver.com / 587.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""  # 비밀값: .env 에만 넣는다
    MAIL_FROM: str = ""  # 보내는 주소. 비우면 SMTP_USER
    # 개인정보 담당 연락처(열람·정정·삭제·처리정지 요청 창구). 동의 문구와 메일에 보여 준다. 프론트는 VITE_PRIVACY_CONTACT_EMAIL
    PRIVACY_CONTACT_EMAIL: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @model_validator(mode="after")
    def _check_prod_secret_key(self) -> "Config":
        """운영에서는 SECRET_KEY가 비었거나, 짧거나, 예시 값이거나, 기본값(프로세스마다 바뀌는 무작위 값)이면 켜지지 않는다.
        기본값은 worker마다 달라 로그인 토큰이 다른 worker에서 풀리지 않는다. 로컬·개발은 검사하지 않는다."""
        if self.ENV != Env.PROD:
            return self
        key = self.SECRET_KEY
        if (
            len(key) < MIN_PROD_SECRET_KEY_LENGTH
            or key in EXAMPLE_SECRET_KEYS
            or key.startswith(DEFAULT_SECRET_KEY_PREFIX)
        ):
            raise ValueError(
                f"ENV=prod에서는 SECRET_KEY에 {MIN_PROD_SECRET_KEY_LENGTH}자 이상 무작위 값을 넣어야 해요 "
                '(python -c "import secrets; print(secrets.token_urlsafe(48))")'
            )
        return self
