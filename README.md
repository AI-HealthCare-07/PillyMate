<p align="center">
  <img src="docs/logo/pillymate-logo.png" alt="PillyMate" width="280">
</p>

<p align="center"><b>처방전 사진 한 장으로 시작하는 우리 아이 복약 가이드</b></p>

<div align="center">

| 구분 | 링크 |
| :---: | :---: |
| 서비스 | [PillyMate 열기](https://pillymate.duckdns.org) |
| 시연 영상 | [모바일](https://youtu.be/N8YNE9MVwEA), [데스크톱](https://youtu.be/Peo9qYNJpOU) |

</div>

PillyMate는 만 19세 미만 아이가 진료를 받은 뒤 보호자가 처방전이나 약봉투 사진을 올리면, 아이에게 맞춘 복약 안내와 생활 안내를 만들어 주는 모바일 우선 웹 서비스(PWA)입니다.
5명이 2026년 11월 16일부터 12월 29일까지 만든 팀 프로젝트입니다.

- **보호자가 확정한 처방만 씁니다.** 사진에서 읽은 약 이름과 용량은 보호자가 확인한 뒤에 안내에 쓰입니다.
- **AI의 답을 코드가 다시 확인합니다.** 식약처 허가 원문과 대조해 빠진 금기를 채우고, 분명한 응급 표현에는 AI를 거치지 않고 119를 안내합니다.
- **돌보는 사람이 함께 기록합니다.** 보호자, 부보호자, 돌보미가 먹인 기록을 함께 봐서, 약을 두 번 먹이거나 빠뜨리는 일을 줄이도록 했습니다.

> 모든 안내는 의료진의 지시를 돕는 보조 정보입니다.
> 진단, 처방 변경, 용량 조절 권고는 하지 않습니다.
> 안내는 식약처, 질병관리청 같은 공식 자료를 바탕으로 만듭니다.
> 안내 문장은 의사·약사의 검수를 받지 않았습니다.
> 둘러볼 때는 실제 개인정보와 처방전을 올리지 말아 주세요.

## 왜 만들었나요

받은 과제는 진료기록으로 복약 안내와 생활 안내를 만드는 것이었습니다.
저희는 보호자가 약을 대신 챙기는 연령대인 소아청소년으로 복약 관리 대상을 좁히고, 앱의 주 사용자를 소아청소년의 보호자로 정했습니다.
약을 먹는 사람은 아이지만, 처방 내용을 이해하고 실제로 챙기는 사람은 보호자라는 점에 집중했습니다.

보호자가 약을 챙길 때 겪는 어려움은 세 가지로 보았습니다.

- 처방전과 약봉투만으로는 언제 무엇을 먹이고 무엇을 조심할지 한눈에 알기 어렵습니다.
- 같은 약이라도 아이의 나이와 알레르기에 따라 조심할 점이 다릅니다.
- 돌봄이 부모, 조부모, 어린이집으로 넘어가면 약을 두 번 먹이거나 빠뜨리기 쉽습니다.

보호자 중에서도 퇴근 후 약을 챙기는 맞벌이 부모를 먼저 생각했고, 조부모, 돌보미, 어린이집 교사까지 함께 쓰도록 넓혔습니다.

## 화면

| 홈 | 처방 올리기 | 처방 내용 확인 | 복약 가이드 | Pilly Chat |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/readme/01_홈_복약_체크.png" alt="지금 먹일 약과 양을 보고 체크하는 홈 화면" width="128"> | <img src="docs/screenshots/readme/02_처방_올리기.png" alt="처방전이나 약봉투 사진을 고르고 아이 이름이 맞는지 확인하는 화면" width="128"> | <img src="docs/screenshots/readme/03_처방_내용_확인.png" alt="사진에서 읽은 약 이름, 1회 양, 횟수, 기간을 확인하고 고치는 화면" width="128"> | <img src="docs/screenshots/readme/04_복약_가이드.png" alt="약마다 먹이는 때와 알림 시각, 알레르기 안내를 보여 주는 화면" width="128"> | <img src="docs/screenshots/readme/05_Pilly_Chat.png" alt="처방받은 약의 사용법을 묻고 답을 받는 챗봇 화면" width="128"> |
| 먹일 약을 보고 체크 | 사진이나 PDF 고르기 | 읽은 약 고치기 | 먹이는 때와 주의점 | 처방에 대해 묻기 |

가상의 아이와 처방으로 찍었습니다. 가이드와 챗봇의 문장은 AI가 만든 답이 아니라 화면용 예시입니다.

<details>
<summary>전체 흐름도 보기: 주요 화면 24개가 이어지는 순서</summary>

<img src="docs/screenshots/readme/06_전체_흐름도.png" alt="첫 화면, 로그인, 홈에서 처방 올리기, 기록, Pilly Chat, MY로 이어지는 주요 화면 24개의 흐름도">

그림을 누르면 크게 볼 수 있습니다.

</details>

## 주요 기능

| 기능 | 내용 |
| --- | --- |
| 처방 등록 | 처방전·약봉투 사진이나 PDF를 읽고, 보호자가 확인하고 고친 뒤 등록 |
| 복약 가이드 | 약마다 먹이는 때와 주의할 점, 병명과 나이에 맞춘 생활 안내, 바로 진료받아야 할 신호 |
| Pilly Chat | 아이의 처방과 공식 자료를 바탕으로 답하는 챗봇. 급한 증상에는 119 안내를 먼저 표시. 대화는 30일 동안 보관하고 직접 지울 수 있음 |
| 복약 체크·알림 | 누가 언제 먹였는지 기록하고, 먹일 시간에 웹 푸시로 알림. 해열제처럼 필요할 때 쓰는 약과 집에 있던 약은 먹인 시각을 따로 기록 |
| 함께 먹는 약 확인 | 처방약과 집에 있던 약의 같은 성분, 병용금기, 알레르기를 확인 |
| 함께 돌보기 | **부보호자**: 초대받아 아이 정보를 보고 복약 체크, 알림, 챗봇을 함께 씀<br>**돌보미**: 가입 없이 링크와 PIN 6자리로 그날 먹일 약을 보고 체크. 병명은 보이지 않고 자정에 닫힘<br>**어린이집**: 투약의뢰서를 링크로 보내면 교사가 투약확인서를 써서 돌려줌. PDF로 출력도 가능 |
| 기록 | 복약 달력, 지난 가이드, 진료나 예방접종 같은 건강 기록 |
| 가입·로그인 | 이메일 인증 가입, 카카오 로그인, 이메일 인증번호로 비밀번호 다시 정하기 |
| 개인정보 보호 | 항목별 동의와 철회, 처방을 확정하면 원본 사진 삭제(확정하지 않은 사진은 7일 뒤 삭제), 회원 탈퇴 |

## AI를 쓰는 방식

AI에게 전부 맡기지 않고, AI를 부르기 전과 후에 코드가 확인합니다.

| 단계 | AI를 부르기 전 | AI가 하는 일 | AI가 답한 뒤 |
| --- | --- | --- | --- |
| 처방 인식 | 사진이나 PDF를 받음 | CLOVA OCR이 글자를 읽음 | 글자를 약 단위로 묶고, 확실하지 않은 칸은 보호자에게 확인 요청 |
| 복약 가이드 | 식약처와 질병관리청 자료에서 그 약과 병명에 맞는 내용을 찾음 | Claude가 보호자가 읽기 쉬운 말로 씀 | 코드가 허가 원문과 대조해 빠진 금기 문장을 덧붙이고, '빼먹어도 된다'처럼 근거 없이 위험한 문장은 정해 둔 규칙으로 찾아 지움 |
| Pilly Chat | 분명한 응급 표현이면 AI를 부르지 않고 바로 119를 안내. 아니면 관련 원문을 찾음 | Claude가 답을 쓰고, 어린 아기의 열이나 과다복용 같은 정해진 위험 신호가 질문에 있는지도 고름 | 코드가 원문 인용을 붙이고, 위험 신호가 있으면 정해진 진료 안내를 붙임 |

- 약 이름, 용량, 횟수, 일수는 보호자가 확정한 값만 쓰고, AI가 바꾸지 못합니다. 글자가 흐려 신뢰도가 낮으면 저장하지 않고 다시 찍도록 안내합니다.
- 약 정보는 식약처 허가 자료, 생활 안내는 질병관리청 건강정보, 병명은 심평원 코드표를 씁니다. 자료를 찾지 못한 약은 약사에게 확인하라고 안내합니다.

## 구조

```mermaid
flowchart LR
    U["보호자 화면<br/>React PWA"] --> N["nginx<br/>HTTPS"]
    N --> F["FastAPI"]
    F --> M[("MySQL")]
    F --> R[("Redis<br/>로그인 횟수 제한<br/>중복 생성 방지")]
    F --> S[("Amazon S3<br/>확인 전 처방 사진")]
    F --> O["CLOVA OCR<br/>글자 인식"]
    F --> L["Claude API<br/>가이드·챗봇"]
    F --> G["공공 자료<br/>식약처·질병관리청·심평원"]
    F --> E["메일 서버(SMTP)<br/>인증번호 발송"]
    F --> K["카카오<br/>로그인"]
    P["push-scheduler<br/>매분 알림 확인"] --> M
    P -. "웹 푸시" .-> U
```

| 구분 | 기술 |
| --- | --- |
| 화면 | React 18, Vite, Tailwind CSS, PWA |
| 서버 | Python 3.13, FastAPI, Tortoise ORM |
| AI | CLOVA OCR, Claude (코드 기본값 Haiku 5.5, 운영 Sonnet 5.5), BM25 검색 |
| 데이터 | MySQL 8.0, Redis, Amazon S3 |
| 배포 | AWS EC2, Docker Compose, nginx, GitHub Actions |
| 품질 | Ruff, Pytest, Playwright |

`main`에 합친 코드는 자동 검사를 통과하면 운영 서버에 배포됩니다.
새 버전이 응답하지 않으면 서버와 화면을 이전 버전으로 되돌립니다. DB는 되돌리지 않으므로, DB 구조가 바뀌는 배포는 먼저 백업합니다. DB는 매일 새벽 4시에도 백업합니다.

## 기술을 고른 이유

새로운 기술보다 우리 조건에서 결과가 확인된 방법을 골랐습니다.

| 고민 | 비교한 결과 | 선택 |
| --- | --- | --- |
| [챗봇이 원문을 찾는 방법](docs/chatbot/experiments/2026-12-08_BM25_임베딩_RAG_비교_soooni1229-art.md) | 정답 문단을 3등 안에 찾은 비율은 임베딩이 높았지만(질문 13개에서 84.6%, BM25 69.2%), 답변의 자동 검사는 BM25가 더 많이 통과(질문 6개를 3번씩 물어 18번 중 18번, 임베딩 16번) | BM25. 임베딩은 질문과 비슷하지만 답은 없는 문단을 인용한 일이 있음 |
| [가이드에 넣을 참고 자료 고르기](docs/medication-guide/experiments/2026-12-21_복약가이드_AI_실험종합_egod8514-hash.md) | 꼭 필요한 정보가 들어간 수는 규칙 3,142개, 벡터 검색 추가 3,145개(3,711개 중). 벡터 검색을 더하면 AI가 읽는 양이 늘어남 | 제목과 단어로 고르는 규칙 |
| [다른 보호자의 기록을 화면에 반영하기](https://github.com/AI-HealthCare-07/PillyMate/pull/257) | 변경의 95%가 화면에 보이기까지 5초마다 확인은 4.0초, SSE는 0.08초, WebSocket은 0.07초 이내. 놓친 변경은 셋 다 0건(로컬 시험) | 연결을 계속 관리하지 않아도 되는 5초마다 확인 |

## 시험 결과

OCR, 가이드, 챗봇 수치는 모두 지어낸 가상 처방으로 한 내부 시험이며, 실제 사용 정확도가 아닙니다.
시험마다 처방과 횟수가 달라 수치끼리 비교할 수 없습니다.

| 영역 | 결과 | 조건 |
| --- | --- | --- |
| [OCR](docs/ocr/experiments/OCR_실호출_인식도_2026-12-16/README.md) | 약 한 줄이 모두 맞은 비율 96.2% (100/104) | 개발에 계속 쓴 처방전·약봉투 30장 |
| [처음 보는 약봉투](docs/ocr/experiments/2026-12-17_OCR_약봉투_양식개선_PR195_thgPwls98.md) | 맞은 칸 52/99 → 99/99 | 다른 양식을 읽게 고치기 전과 후, 개발 중 열어 보지 않은 약봉투 5장 |
| [복약 가이드](docs/medication-guide/experiments/2026-12-17_FewShot_6차_111건_재평가_JR1121-oss.md) | 규칙 위반이 없는 가이드 86% → 95% | 좋은 답 예시를 넣기 전과 후, 111건 × 5번, AI가 쓴 내용을 보는 코드 검사 17가지 기준 |
| [챗봇](docs/chatbot/experiments/2026-12-26_실제_LLM_재평가_가이드_챗봇_kangkiwi.md) | 규칙 위반이 없는 답 98%. 응급 안내 누락이나 처방에 없는 용량 같은 안전 규칙 위반은 0건 | 질문 115개 × 3번, 코드 검사 13가지 기준 |
| [API 응답시간](docs/integration/experiments/2026-12-30_API_응답시간_측정_thgPwls98.md) | P95 0.57초, 오류 0건 (목표 3초) | AI를 부르지 않는 API 20개, 30명 동시 사용, 요청 1,200번, 식약처 조회를 뺀 로컬 시험 |
| [서버 자동 테스트](https://github.com/AI-HealthCare-07/PillyMate/pull/291) | 7,962개 통과, 실패 0개 | 작업 브랜치 5개를 합친 코드에서 전체 실행 |

규칙은 처방에 없는 용량을 쓰지 않는지, 나이 금기와 응급 안내가 빠지지 않는지 등을 코드로 검사한 것입니다.
가이드와 챗봇 시험은 비용을 줄이려고 Haiku 5.5로 했습니다. 답변 품질을 우선해 운영에 쓰는 Sonnet 5.5의 결과가 아닙니다.

## 대표 트러블슈팅

| 문제 | 해결 | 결과 |
| --- | --- | --- |
| [약봉투의 0.25정을 25정으로 읽음](docs/troubleshooting/ocr/2026-12-16_0.25정을_25정으로_읽는데_확인_표시가_없음_용량_100배_PR187_thgPwls98.md) | 나뉘어 인식된 소수점 앞자리까지 함께 읽고, 같은 봉투의 영수증과 비교 | 확인 표시 없이 틀린 칸 2 → 0 (약봉투 20장) |
| [챗봇이 위험 신호를 다르게 표현한 말을 놓침](docs/troubleshooting/chatbot/2026-12-24_위험_신호_말을_정규식에_하나씩_더해도_리뷰_때마다_놓치는_말이_새로_나옴_PR267_kangkiwi.md) | AI가 답을 쓰면서 위험 신호도 고르게 하고, 정규식과 AI 중 하나라도 잡으면 정해진 안내를 표시 | 정규식이 놓친 말에 안내가 나온 답 0/18 → 18/18 |
| [타미플루 75mg에 30mg 제품의 자료가 연결됨](docs/troubleshooting/drug-data/2026-12-08_이름으로_찾은_약이_다른_함량_품목에_같은_제품_으로_연결됨_알레그라정30밀_PR127_thgPwls98.md) | 이름뿐 아니라 함량과 품목 번호까지 맞을 때만 같은 약으로 봄 | 다른 제품의 자료가 연결된 이름 11 → 0 (이름 표기 74,575개) |
| [처방 여러 개를 동시에 처음 체크하면 저장이 실패함](docs/troubleshooting/frontend/2026-12-23_처방_여러_개를_동시에_처음_체크하면_교착_1213_으로_500이_나고_일부_PR257_egod8514-hash.md) | 아직 없는 기록을 잠그지 않게 바꿔 교착을 없앰 | 저장된 기록의 비율 33% → 100% (처방 4개 동시 저장을 20번 시험) |

더 많은 사례는 [트러블슈팅](docs/troubleshooting.md)에 있습니다.

## 남은 한계

- 실제 보호자가 가이드를 읽고 잘 이해하는지는 아직 평가하지 않았습니다.
- 가이드 생성은 목표인 3초보다 오래 걸립니다. 개발 환경의 Haiku 5.5에서 95%가 7.2초 안에 끝났고, Sonnet 5.5는 12월 21일 시험에서 최대 16.2초였습니다.

그 밖의 과제는 [남아 있는 문제](docs/troubleshooting/follow-up/남아_있는_문제.md)에 정리했습니다.

## 팀

| GitHub | 담당 |
| --- | --- |
| [thgPwls98](https://github.com/thgPwls98) (팀장) | OCR, 약 정보 데이터, 가이드 안전장치, 이메일 인증, 디자인 |
| [JR1121-oss](https://github.com/JR1121-oss) | 복약 가이드 생성·평가, 질환별 생활 안내, 함께 먹는 약 확인, 비밀번호 다시 정하기, 개인정보 동의, 배포·백업 |
| [kangkiwi](https://github.com/kangkiwi) | 회원 인증, 자동 검사, 웹 푸시, 부보호자 초대, 챗봇 응급 판단·평가 |
| [soooni1229-art](https://github.com/soooni1229-art) | 로그인·약관, 챗봇 화면, 돌보미 링크, 카카오 로그인 |
| [egod8514-hash](https://github.com/egod8514-hash) | 처방 올리기·확인 화면, 아이 관리, 복약 기록, 투약의뢰서, 화면 자동 테스트 |

## 문서

| 문서 | 내용 |
| --- | --- |
| [PRD](docs/specifications/2026-12-28_PRD_최종_JR1121-oss.docx) | 문제, 사용자, 범위 (Word 파일) |
| [요구사항 정의서](docs/specifications/2026-12-24_최종_요구사항_정의서_team.md) | 기능·데이터·비기능 요구사항 |
| [API 명세서](docs/specifications/2026-12-04_API_명세서_v2.0_thgPwls98.md) | 요청, 응답, 오류 |
| [ERD](docs/specifications/2026-12-27_ERD_v1.3_kangkiwi.md) | DB 구조 |
| [평가 항목별 근거](docs/specifications/2026-12-30_평가_항목별_근거_thgPwls98.md) | 평가 항목 20개마다 한 일, 확인할 자료, 부족한 점 |
| [트러블슈팅](docs/troubleshooting.md) | 문제, 원인, 해결, 결과 |
| [배포 설정](docs/guides/2026-12-24_자동_배포_설정_JR1121-oss.md) · [백업과 복구](docs/guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md) | 운영 방법 |

전체 목록은 [문서 모음](docs/README.md)에 있습니다.

<details>
<summary>로고 시안 보기: 약을 품고 꼼꼼히 챙기는 보호자를 첫 글자 P에 담았습니다</summary>

<img src="docs/logo/pillymate-logo-proposal.png" alt="PillyMate 로고, P 심볼, 앱 아이콘, 어두운 배경과 작은 크기에서 쓰는 모양, 네 가지 색" width="720">

</details>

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
```

## 로컬에서 실행하기

<details>
<summary>실행 방법 보기</summary>

Docker, Node.js 22가 필요합니다. 서버 테스트까지 돌리려면 [uv](https://github.com/astral-sh/uv)도 설치합니다.

**1. 환경 변수**

```bash
cp envs/example.local.env .env
```

`.env`를 열어 아래 세 값을 바꿉니다.

- `SECRET_KEY`: 새로 만든 값
- `DB_HOST`: `mysql`
- `REDIS_URL`: `redis://redis:6379/0`

처방전을 읽으려면 CLOVA OCR 주소와 키(`CLOVA_OCR_URL`, `CLOVA_OCR_SECRET`)가, 가이드와 챗봇을 쓰려면 Anthropic API 키(`ANTHROPIC_API_KEY`)가 필요합니다.
두 키를 비워 두면 이 기능들만 쓸 수 없고, 예시 데이터에도 가이드가 만들어지지 않습니다.
키를 넣은 `.env`는 저장소에 올리지 않습니다.

**2. 서버와 DB**

```bash
docker compose up -d --build fastapi
docker compose exec fastapi uv run --no-sync aerich upgrade
```

API 문서는 http://localhost:8000/docs 에서 볼 수 있습니다.

복약 알림까지 보려면 웹 푸시 키가 필요합니다. 아래 명령으로 키를 만듭니다.

```bash
docker compose exec fastapi uv run --no-sync python -m app.scripts.generate_vapid_keys
```

출력된 `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_SUBJECT`를 `.env`의 같은 이름 칸에 넣습니다. `VAPID_SUBJECT`는 `mailto:` 뒤를 연락받을 메일 주소로 바꿉니다.
세 값 중 하나라도 비어 있으면 알림이 가지 않습니다. 값을 넣은 뒤 서버를 다시 띄우고 알림 스케줄러를 켭니다.

```bash
docker compose up -d fastapi push-scheduler
```

**3. 화면**

```bash
cd frontend
npm ci
npm run dev
```

http://localhost:5173 을 엽니다.

**4. 예시 데이터 (선택)**

`.env`에 `DEMO_LOGIN_ENABLED=true`가 있는지 보고, 새 터미널을 열어 저장소 맨 위 폴더에서 실행합니다.
두 번째 명령은 데모 계정의 아이, 기록, 처방 사진을 모두 지우고 새로 만듭니다.

```bash
docker compose exec fastapi uv run --no-sync python -m app.scripts.seed_guardians
docker compose exec fastapi uv run --no-sync python -m app.scripts.seed_demo_data
```

로그인 화면의 **데모로 둘러보기**를 누릅니다.

</details>

## 테스트

<details>
<summary>테스트 방법 보기</summary>

서버 테스트는 Docker 밖에서 돌고, 위에서 띄운 MySQL 컨테이너를 씁니다.
돌리기 전에 두 가지를 준비합니다.

- 처음 한 번 필요한 패키지를 설치합니다.

  ```bash
  uv sync --group app
  ```

- `.env`의 `DB_HOST`를 `localhost`로, `REDIS_URL`을 `redis://localhost:6379/0`으로 바꿉니다. `mysql`과 `redis`는 Docker 안에서만 통하는 이름입니다.
  Docker 서버를 다시 만들 때는 원래 값으로 되돌립니다.

```bash
bash scripts/ci/run_test.sh          # 서버 테스트
bash scripts/ci/code_fommatting.sh   # 코드 형식을 맞추고 검사
```

화면 자동 테스트는 [e2e/README.md](e2e/README.md)를 봅니다.
PR을 올리면 코드 형식 검사, 서버 테스트, 화면 자동 테스트가 자동으로 돕니다.

</details>
