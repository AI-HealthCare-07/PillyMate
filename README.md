<p align="center">
  <img src="docs/logo/pillymate-logo.png" alt="PillyMate" width="280">
</p>

<p align="center"><b>처방전 사진 한 장으로 시작하는 우리 아이 복약 가이드</b></p>

<p align="center"><a href="https://pillymate.duckdns.org">서비스 바로 가기</a> · <a href="docs/README.md">문서 모음</a> · <a href="docs/troubleshooting.md">트러블슈팅</a></p>

PillyMate는 아이가 진료를 받은 뒤 보호자가 처방전이나 약봉투 사진을 올리면, 아이에게 맞춘 복약 안내와 생활 안내를 만들어 주는 모바일 우선 웹 서비스(PWA)입니다.
먹인 기록은 부보호자, 돌보미와 함께 봅니다.

> 모든 안내는 의료진의 지시를 돕는 보조 정보입니다.
> 진단, 처방 변경, 용량 조절 권고는 하지 않습니다.
> 안내 문장은 의사·약사의 검수를 받지 않았습니다.

## 왜 만들었나요

- 처방전과 약봉투만으로는 언제 무엇을 먹이고 무엇을 조심할지 한눈에 알기 어렵습니다.
- 돌봄이 부모, 조부모, 어린이집으로 넘어가면 약을 두 번 먹이거나 빠뜨리기 쉽습니다.

## 주요 기능

| 기능 | 내용 |
| --- | --- |
| 처방 등록 | 처방전·약봉투 사진이나 PDF를 읽고, 보호자가 확인하고 고친 뒤 등록 |
| 복약 가이드 | 약마다 먹이는 때와 주의할 점, 병명과 나이에 맞춘 생활 안내, 바로 진료받아야 할 신호 |
| Pilly Chat | 아이의 처방과 공식 자료를 바탕으로 답하는 챗봇. 급한 증상에는 119 안내를 먼저 표시 |
| 복약 체크·알림 | 누가 언제 먹였는지 기록하고, 먹일 시간에 웹 푸시로 알림 |
| 함께 먹는 약 확인 | 처방약과 집 약의 같은 성분, 병용금기, 알레르기를 확인 |
| 함께 돌보기 | 부보호자 초대, 가입 없이 여는 돌보미 링크, 어린이집 투약의뢰서와 투약확인서 |
| 개인정보 보호 | 항목별 동의와 철회, 처방을 확정하면 원본 사진 삭제, 회원 탈퇴 |

## 이용 흐름

1. 가입하고 아이를 등록합니다.
2. 처방전이나 약봉투 사진을 올립니다.
3. 읽은 약 이름과 용법을 원본과 비교해 확인합니다.
4. 복약 가이드를 만들고, 궁금한 점은 챗봇에 묻습니다.
5. 약을 먹이고 `먹였어요`를 누르면 함께 돌보는 사람에게도 보입니다.

## 구조

```mermaid
flowchart LR
    U["보호자 화면<br/>React PWA"] --> N["nginx<br/>HTTPS"]
    N --> F["FastAPI"]
    F --> M[("MySQL")]
    F --> R[("Redis")]
    F --> S[("Amazon S3<br/>확인 전 처방 사진")]
    F --> O["CLOVA OCR<br/>글자 인식"]
    F --> L["Claude API<br/>가이드·챗봇"]
    F --> G["공공 자료<br/>식약처·질병관리청·심평원"]
    P["push-scheduler<br/>매분 알림 확인"] --> M
    P -. "웹 푸시" .-> U
```

- 약 이름, 용량, 횟수, 일수는 보호자가 확정한 값만 씁니다. AI가 바꾸지 못합니다.
- AI가 쓴 안내는 코드가 식약처 허가정보로 알레르기와 나이 금기를 다시 확인합니다.

| 구분 | 기술 |
| --- | --- |
| 화면 | React 18, Vite, Tailwind CSS, PWA |
| 서버 | Python 3.13, FastAPI, Tortoise ORM |
| AI | CLOVA OCR, Claude Haiku 5.5, BM25 검색 |
| 데이터 | MySQL 8.0, Redis, Amazon S3 |
| 배포 | AWS EC2, Docker Compose, nginx, GitHub Actions |
| 품질 | Ruff, Pytest, Playwright |

## 시험 결과

모두 지어낸 가상 처방으로 한 내부 시험입니다.
시험마다 처방과 횟수가 달라 서로 비교하지 않습니다.

| 영역 | 결과 | 조건 |
| --- | --- | --- |
| [OCR](docs/ocr/experiments/OCR_실호출_인식도_2026-12-16/README.md) | 약 한 줄이 모두 맞은 비율 96.2% (100/104) | 개발에 쓴 처방전·약봉투 30장 |
| [처음 보는 약봉투](docs/ocr/experiments/2026-12-17_OCR_약봉투_양식개선_PR195_thgPwls98.md) | 맞은 칸 52/99 → 99/99 | 개발 중 열어 보지 않은 약봉투 5장 |
| [복약 가이드](docs/medication-guide/experiments/2026-12-07_FewShot_가이드_전후평가_JR1121-oss.md) | 규칙 위반이 없는 가이드 82% → 95% | 가상 처방 103건 × 5번 |
| [챗봇](docs/chatbot/experiments/2026-12-26_실제_LLM_재평가_가이드_챗봇_kangkiwi.md) | 규칙 위반이 없는 답 98%, 안전 위반 0건 | 질문 115개 × 3번 |

## 문서

| 문서 | 내용 |
| --- | --- |
| [PRD](docs/specifications/2026-12-04_PRD_v2.0_soooni1229-art.md) | 문제, 사용자, 범위 |
| [요구사항 정의서](docs/specifications/2026-12-24_최종_요구사항_정의서_team.md) | 기능·데이터·비기능 요구사항 |
| [API 명세서](docs/specifications/2026-12-04_API_명세서_v2.0_thgPwls98.md) | 요청, 응답, 오류 |
| [ERD](docs/specifications/2026-11-24_ERD_v1.2_thgPwls98.md) | DB 구조 |
| [트러블슈팅](docs/troubleshooting.md) | 문제, 원인, 해결, 결과 |
| [배포 설정](docs/guides/2026-12-24_자동_배포_설정_JR1121-oss.md) · [백업과 복구](docs/guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md) | 운영 방법 |

## 로컬에서 실행하기

Docker, Node.js가 필요합니다. 서버 테스트까지 돌리려면 [uv](https://github.com/astral-sh/uv)도 설치합니다.

**1. 환경 변수**

```bash
cp envs/example.local.env .env
```

`.env`를 열어 아래 세 값을 바꿉니다.

- `SECRET_KEY`: 새로 만든 값
- `DB_HOST`: `mysql`
- `REDIS_URL`: `redis://redis:6379/0`

처방전을 읽으려면 CLOVA OCR 키가, 가이드와 챗봇을 쓰려면 Anthropic API 키가 필요합니다.
키 파일은 저장소에 올리지 않습니다.

**2. 서버와 DB**

```bash
docker compose up -d --build fastapi
docker compose exec fastapi uv run --no-sync aerich upgrade
```

API 문서는 http://localhost:8000/docs 에서 볼 수 있습니다.
복약 알림까지 보려면 `docker compose up -d push-scheduler`를 실행합니다.

**3. 화면**

```bash
cd frontend
npm ci
npm run dev
```

http://localhost:5173 을 엽니다.

**4. 예시 데이터 (선택)**

`.env`에 `DEMO_LOGIN_ENABLED=true`가 있는지 보고 실행합니다.
두 번째 명령은 데모 계정의 아이, 기록, 처방 사진을 모두 지우고 새로 만듭니다.

```bash
docker compose exec fastapi uv run --no-sync python -m app.scripts.seed_guardians
docker compose exec fastapi uv run --no-sync python -m app.scripts.seed_demo_data
```

로그인 화면의 **데모로 둘러보기**를 누릅니다.

## 테스트

서버 테스트는 Docker 밖에서 돌고, 위에서 띄운 MySQL 컨테이너를 씁니다.
돌리기 전에 두 가지를 준비합니다.

- 처음 한 번 필요한 패키지를 설치합니다.

  ```bash
  uv sync --group app
  ```

- `.env`의 `DB_HOST`를 `localhost`로 바꿉니다. `mysql`은 Docker 안에서만 통하는 이름입니다.
  Docker 서버를 다시 만들 때는 `mysql`로 되돌립니다.

```bash
./scripts/ci/run_test.sh          # 서버 테스트
./scripts/ci/code_fommatting.sh   # 코드 형식을 맞추고 검사
```

화면 자동 테스트는 [e2e/README.md](e2e/README.md)를 봅니다.
PR을 올리면 세 가지 검사가 자동으로 돌고, `main`에 합쳐지면 검사를 통과한 뒤 운영 서버에 배포됩니다.

## 폴더 구조

```text
app/        FastAPI 서버 (API, 가이드, 챗봇, 알림)
frontend/   React 화면
ocr/        처방전·약봉투 인식과 정리
evals/      가이드·챗봇 평가
e2e/        화면 자동 테스트
infra/      Docker, nginx, 백업 설정
scripts/    배포와 검사 스크립트
docs/       기획, 실험, 트러블슈팅 문서
ai_worker/  AI 작업용 서버 (아직 쓰지 않음)
```

## 팀

| GitHub | 담당 |
| --- | --- |
| [thgPwls98](https://github.com/thgPwls98) (팀장) | OCR, 약 정보 데이터, 가이드 안전장치, 이메일 인증, 디자인 |
| [JR1121-oss](https://github.com/JR1121-oss) | 복약 가이드 생성·평가, 질환별 생활 안내, 개인정보 동의, 배포·백업 |
| [kangkiwi](https://github.com/kangkiwi) | 회원 인증, 자동 검사, 웹 푸시, 부보호자 초대, 챗봇 응급 판단·평가 |
| [soooni1229-art](https://github.com/soooni1229-art) | 로그인·약관, 챗봇 화면, 돌보미 링크, 카카오 로그인 |
| [egod8514-hash](https://github.com/egod8514-hash) | 처방 올리기·확인 화면, 아이 관리, 복약 기록, 투약의뢰서, 화면 자동 테스트 |
