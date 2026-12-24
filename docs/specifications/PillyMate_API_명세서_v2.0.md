# PillyMate API 명세서 v2.0

2026-12-04 작성, 2026-12-24 최종 수정 · 작성: thgPwls98 · 수정: JR1121-oss · 기준: `main` 브랜치 코드(`fa07e70`, #259 병합 시점)

## 개요

v1.0(11/24 제출본)을 바탕으로, 그 뒤에 구현된 내용을 **코드 기준으로** 다시 정리한 문서입니다.
v1.0에 없던 엔드포인트 14개(자녀 수정·삭제, 회원 탈퇴, 처방 삭제, 챗봇, 복약 알림, 복약 체크, 웹 푸시, 약 검색)를 더했고,
기존 API에서 바뀐 요청·응답·에러를 반영했습니다. 12-22에는 카카오 로그인(K), 부보호자 초대(I), 복약 돌보미 링크(T),
투약의뢰서 보내기(R), 필요시 약 기록(N) 엔드포인트 34개를 더했고, 12-24에는 #219부터 #257까지의 변경을 main 코드와 대조해 반영했습니다.
지금 목록에는 상태 확인을 포함해 83개가 있습니다. v1.0과 달라진 점은 부록 A에 모았습니다.

- 문서와 코드가 다르면 **코드가 기준**입니다. 서버를 실행한 뒤 `/docs`(Swagger)에서 실제 요청·응답을 확인할 수 있습니다.
- 코드가 아직 정해지지 않았거나 서로 맞지 않는 부분은 숨기지 않고 13절 "확인이 필요한 부분"에 적었습니다.
- `docs/specifications/API_명세서_반영_예정사항_2026-12-02.md`의 내용은 이 문서 5절에 모두 반영했습니다.
- 번호는 v1.0 번호(1~10, A1·A2, P1~P4)를 그대로 쓰고, 새 API에는 11번부터 번호를 붙였습니다. 묶음으로 더한 API는 글자와 번호를 함께 씁니다(C·K·I·T·R·N).
- `POST /prescriptions/{prescription_id}/guide-compare`와 그 아래 `/full`, `/few-shot`은 로컬 개발용이라(`ENV`가 `local`이 아니면 `404`) 목록에 넣지 않았습니다.

## 0. 확정 사항

| 항목 | 결정 | 비고 |
| --- | --- | --- |
| 회원가입 항목 | 이메일·비밀번호·이름·생년월일·휴대전화 번호·이메일 인증 토큰·약관 동의(이용약관·개인정보) 필수, 성별은 선택 | 11/20, 11/25. 성별 선택은 12/8, 이메일 인증·약관 동의는 12/9 |
| 오래 걸리는 요청 | 동기 처리 (OCR, 가이드 생성 최대 60초, 챗봇 최대 30초) | 11/20 |
| 보호자 나이 | 만 19세 이상만 가입 | NFR-SEC-005 |
| 자녀 나이 | 만 19세 미만만 등록 | NFR-SEC-006. 11/24 결정(만 18세 미만)을 12/4에 바꿈. 코드도 만 19세 미만으로 바꿈 (`app/services/children.py`의 `CHILD_AGE_LIMIT = 19`, 화면 `AddChildConsent.jsx` 같은 값) |
| 원본 사진 보관 | **처방을 확정하면 삭제.** 확정하지 않은 사진은 올린 지 7일 뒤 서버가 자동 삭제 | v1.0의 "가이드 생성 시 삭제"에서 바뀜 |
| 로그인 방식 | 이메일·비밀번호 로그인, 데모 로그인, 카카오 로그인(K1-K6). 구글 로그인은 없음 | 11/24에는 소셜 로그인이 2차였음 |
| 웹 푸시 | 구독 API, 테스트 발송, 알림 시각에 맞춘 자동 발송까지 구현 | 자동 발송은 서버와 다른 프로세스(`app/scripts/push_scheduler.py`)가 매분 확인 |
| 챗봇 | 1차에 포함. 대화는 30일 동안 저장하고 물어본 사람만 봄(12/23, 14-1·14-2번) | v1.0에서는 범위 밖이었음 |

## 1. 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 기본 주소 | `/api/v1` (로컬 `http://127.0.0.1:8000/api/v1`). 상태 확인 `GET /health`만 `/api/v1` 밖에 있음 |
| 데이터 형식 | JSON. 사진을 올리는 5번·21번은 `multipart/form-data`, 카카오가 부르는 K6은 폼 |
| 필드 이름 | `snake_case`. 단, 가이드 내용(`guide_content`)의 화면용 키는 camelCase (6절, 13절) |
| 인증 | 회원가입(1, 1-1, 1-2)·로그인·데모 로그인·카카오(K1-K6)·아이 동의 링크(C5·C6)·돌보미 링크(T4-T7)·의뢰서 링크(R6·R7)·VAPID 공개 키(P1)·상태 확인(`GET /health`) 외 모든 API는 `Authorization: Bearer <access_token>` |
| 토큰 | JWT, 유효시간 12시간(`expires_in: 43200`), 리프레시 토큰 없음. 로그아웃은 FE가 토큰을 지움 |
| 권한 | 내 자녀·내 처방전만 조회·수정. 공유받은 아이는 일부 API만 됨(4절 '함께 돌보기'). 없거나 남의 데이터면 `404` (있는지 알려 주지 않음) |
| 에러 형식 | `{"detail": "한국어 메시지"}`. 5번 다시 찍기만 `code`가 더 붙음 |
| 필수값 누락 | `400` + `{"detail": "필수 항목을 입력해 주세요: email, name"}` |
| 형식·규칙 위반 | `422`. 서버가 직접 검사한 것은 `detail`이 문자열, FastAPI 자동 검증은 `detail`이 목록(`[{"loc", "msg", "type", ...}]`) |
| 처리하지 못한 오류 | `500` + `{"detail": "서버에서 알 수 없는 오류가 발생했어요."}` |
| 날짜·시각 | 날짜 `YYYY-MM-DD`, 일시 ISO 8601 + KST (`2026-11-20T10:30:00+09:00`), 알림 시각 `HH:MM` |
| ID | 정수 |
| 쿼리 파라미터 | 17번·N1 `from`·`to`, 19번 `q`·`limit`, 20번 `request_date`, 22번 `dur`, R2 `offset`·`limit`·`request_date`, T6 `share_id`, K2 `code`·`state`·`error` |
| DB | MySQL 8.0 · Tortoise ORM · aerich 마이그레이션 |

### 입력 오류 처리

`RequestValidationError` 공통 처리기(`app/core/exception_handlers.py`)가 아래처럼 응답합니다.

- 오류 중 하나라도 `type`이 `missing`이면 `400`이고, 빠진 필드 이름을 쉼표로 이어 `detail`에 넣습니다. 이름 앞의 위치(`body`, `query` 등)는 뺍니다.
- 그 밖의 자동 검증 오류는 `422`이고 `detail`은 목록입니다. 직접 만든 검사(휴대전화 형식 등)의 문구는 목록 항목의 `msg` 안에 `"Value error, 휴대전화 번호 형식이 맞지 않아요."`처럼 앞말이 붙어 들어 있습니다.
- FE는 `detail`이 문자열이면 그대로 보여 줍니다. 목록일 때는 화면마다 다릅니다.
  - 가입·로그인 화면: 항목마다 `msg`를 `" / "`로 이어 보여 줌 (`frontend/src/screens/auth.jsx`)
  - 자녀·챗봇 화면: `"입력 내용을 확인해 주세요."` (`frontend/src/api/children.js`, `frontend/src/api/prescriptionFlow.js`)
  - 그 밖의 화면(처방 올리기·확인, 가이드, 기록, 복약 알림, 회원 탈퇴): 그 화면의 기본 오류 문구. 예: 처방 올리기 `"처방전을 올리지 못했어요."` (`frontend/src/api/prescriptionRegistration.js`)
- 서비스에서 직접 검사하는 규칙(비밀번호 길이, 나이, 체중, 동의, 약 목록 등)은 12절 "에러 메시지 문구"를 `detail` 문자열로 돌려줍니다.

### 인증 실패

토큰이 없거나, 만료됐거나, 잘못됐거나, 그 보호자가 없으면(탈퇴 포함) 모두 `401` `"로그인이 필요해요."`이고 `WWW-Authenticate: Bearer` 헤더가 붙습니다.

### 경로 파라미터

| 이름 | 설명 |
| --- | --- |
| `child_id` | 로그인한 보호자의 자녀 ID(일부 API는 공유받은 자녀도 됨). 없거나 남의 자녀면 `404` `"자녀 정보를 찾을 수 없어요."` |
| `prescription_id` | 로그인한 보호자 자녀의 처방전 ID(일부 API는 공유받은 자녀도 됨). 없거나 남의 처방전이면 `404` `"처방전을 찾을 수 없어요."` |

## 2. API 목록

| # | 메서드 | 경로 | 기능 | 인증 | 화면 |
| --- | --- | --- | --- | --- | --- |
| 1 | POST | `/auth/signup` | 회원가입 | 불필요 | S-01 |
| 1-1 | POST | `/auth/signup/email-code` | 회원가입 이메일 인증번호 보내기 | 불필요 | S-01 |
| 1-2 | POST | `/auth/signup/email-code/verify` | 회원가입 이메일 인증번호 확인 | 불필요 | S-01 |
| 2 | POST | `/auth/login` | 로그인, 토큰 발급 | 불필요 | S-01 |
| A1 | POST | `/auth/demo-login` | 데모 계정 로그인 | 불필요 | S-01 |
| A2 | GET | `/me` | 내 정보 | 필요 | 공통 |
| A3 | DELETE | `/me` | 회원 탈퇴 | 필요 | 설정 |
| K1 | GET | `/auth/kakao/start` | 카카오 로그인 시작 | 불필요 | S-01 |
| K2 | GET | `/auth/kakao/callback` | 카카오 인증 결과 받기 | 불필요(카카오) | S-01 |
| K3 | POST | `/auth/kakao/exchange` | 카카오 인증을 로그인으로 바꾸기 | 불필요(쿠키) | S-01 |
| K4 | POST | `/auth/kakao/link` | 기존 회원에 카카오 연결 | 불필요(쿠키) | S-01 |
| K5 | POST | `/auth/kakao/signup` | 카카오로 회원가입 | 불필요(쿠키) | S-01 |
| K6 | POST | `/auth/kakao/unlink-webhook` | 카카오 연결 해제 알림 받기 | 카카오 관리자 키 | - |
| 3 | POST | `/children` | 자녀 등록 | 필요 | S-02 |
| 4 | GET | `/children` | 내 자녀 목록 | 필요 | S-02, S-03 |
| 11 | PATCH | `/children/{child_id}` | 자녀 정보 수정 | 필요 | 자녀 관리 |
| 12 | DELETE | `/children/{child_id}` | 자녀 삭제 | 필요 | 자녀 관리 |
| 24 | GET | `/children/versions` | 다른 보호자가 바꾼 것이 있는지 확인 | 필요 | 홈, 기록, 가이드, MY |
| C1 | GET | `/children/{child_id}/consents` | 자녀 동의 상태·기록 | 필요 | 자녀 관리 |
| C2 | POST | `/children/{child_id}/consents/health/withdraw` | 건강정보 동의 철회 | 필요 | 자녀 관리 |
| C3 | POST | `/children/{child_id}/consents/health` | 건강정보 다시 동의 | 필요 | 자녀 관리 |
| C4 | POST | `/children/{child_id}/consent-links` | 만 14세 이상 아이 본인 동의 링크 만들기 | 필요 | 자녀 관리 |
| C5 | POST | `/child-consents/preview` | 아이 동의 링크 열기 | 불필요(토큰) | 아이 동의 |
| C6 | POST | `/child-consents/accept` | 아이 본인 동의 | 불필요(토큰) | 아이 동의 |
| C7 | POST | `/children/{child_id}/guardian-code` | 법정대리인 확인 인증번호 (다시) 받기 | 필요 | 아이 동의 |
| C8 | POST | `/children/{child_id}/guardian-code/confirm` | 법정대리인 확인 인증번호 입력 | 필요 | 아이 동의 |
| I1 | POST | `/caregivers/invites` | 부보호자 초대 링크·PIN 만들기 | 필요 | 공유 |
| I2 | POST | `/caregivers/invites/{invite_id}/reissue` | 초대 링크 바꾸기 | 필요 | 공유 |
| I3 | POST | `/caregivers/invites/{invite_id}/pin` | 초대 PIN만 새로 받기 | 필요 | 공유 |
| I4 | GET | `/caregivers/invites` | 보낸 초대 목록 | 필요 | 공유 |
| I5 | DELETE | `/caregivers/invites/{invite_id}` | 보낸 초대 취소 | 필요 | 공유 |
| I6 | GET | `/caregivers` | 내 부보호자 목록 | 필요 | 공유 |
| I7 | PUT | `/caregivers/{guardian_id}/children` | 부보호자에게 보여 줄 아이 바꾸기 | 필요 | 공유 |
| I8 | DELETE | `/caregivers/{guardian_id}` | 부보호자 연결 모두 끊기 | 필요 | 공유 |
| I9 | DELETE | `/children/{child_id}/caregivers/{guardian_id}` | 아이 하나에서 연결 끊기 | 필요 | 공유 |
| I10 | POST | `/invites/preview` | 받은 초대 확인 | 필요 | 초대 받기 |
| I11 | POST | `/invites/accept` | 초대 수락 | 필요 | 초대 받기 |
| T1 | POST | `/children/{child_id}/temporary-shares` | 복약 돌보미 링크 만들기 | 필요 | 공유 |
| T2 | GET | `/children/{child_id}/temporary-shares` | 복약 돌보미 링크 목록 | 필요 | 공유 |
| T3 | DELETE | `/children/{child_id}/temporary-shares/{share_id}` | 복약 돌보미 링크 끊기 | 필요 | 공유 |
| T4 | POST | `/shared/temporary-shares/resume` | 돌보미 링크 열기 | 불필요(토큰) | 복약 돌보미 |
| T5 | POST | `/shared/temporary-shares/pin` | 돌보미 PIN 확인 | 불필요(토큰) | 복약 돌보미 |
| T6 | GET | `/shared/temporary-shares/detail` | 오늘 먹일 약 보기 | 불필요(쿠키) | 복약 돌보미 |
| T7 | PUT | `/shared/temporary-shares/doses` | 돌보미 복약 체크 | 불필요(쿠키) | 복약 돌보미 |
| 5 | POST | `/prescriptions` | 처방전 사진 등록 + OCR | 필요 | S-03 |
| 21 | POST | `/prescriptions/{prescription_id}/pill-bag` | 처방전에 같은 처방의 약봉투 더하기 + OCR | 필요 | S-04 |
| 6 | GET | `/prescriptions/{prescription_id}` | 처방전 상세 | 필요 | S-04, S-07 |
| 7 | PUT | `/prescriptions/{prescription_id}/confirm` | 처방 확정 | 필요 | S-04 |
| 7-1 | PUT | `/prescriptions/{prescription_id}/diagnosis` | 확정한 처방의 병명·증상 고치기 (가이드 다시 만들기) | 필요 | S-05 |
| 10 | GET | `/children/{child_id}/prescriptions` | 자녀별 처방전 목록 | 필요 | S-07 |
| 13 | DELETE | `/prescriptions/{prescription_id}` | 처방 기록 삭제 | 필요 | S-07 |
| H1 | GET | `/children/{child_id}/health-records` | 직접 남긴 건강기록 목록 | 필요 | S-07 |
| H2 | POST | `/children/{child_id}/health-records` | 건강기록 직접 남기기 | 필요 | S-07 |
| H3 | DELETE | `/health-records/{health_record_id}` | 직접 남긴 건강기록 삭제 | 필요 | S-07 |
| 8 | POST | `/prescriptions/{prescription_id}/guide` | 가이드 생성 | 필요 | S-05 |
| 9 | GET | `/prescriptions/{prescription_id}/guide` | 가이드 조회 | 필요 | S-05 |
| 20 | GET | `/prescriptions/{prescription_id}/medication-request` | 투약의뢰서 칸 채우기 | 필요 | S-05 |
| R1 | POST | `/children/{child_id}/medication-requests` | 투약의뢰서 만들기·보내기 | 필요 | 투약의뢰서 |
| R2 | GET | `/children/{child_id}/medication-requests` | 투약의뢰서 목록 | 필요 | 투약의뢰서 |
| R3 | GET | `/medication-requests/{request_id}` | 투약의뢰서·투약확인서 보기 | 필요 | 투약의뢰서 |
| R4 | POST | `/medication-requests/{request_id}/share` | 의뢰서 링크 새로 만들기 | 필요 | 투약의뢰서 |
| R5 | DELETE | `/medication-requests/{request_id}/share` | 의뢰서 공유 멈추기 | 필요 | 투약의뢰서 |
| R6 | POST | `/shared/medication-requests/view` | 선생님이 의뢰서 보기 | 불필요(토큰) | 투약확인서 |
| R7 | POST | `/shared/medication-requests/result` | 선생님이 투약확인서 보내기 | 불필요(토큰) | 투약확인서 |
| 14 | POST | `/prescriptions/{prescription_id}/chat` | 챗봇 질문 | 필요 | S-06 |
| 14-1 | GET | `/prescriptions/{prescription_id}/chat` | 저장된 챗봇 대화 | 필요 | S-06 |
| 14-2 | DELETE | `/children/{child_id}/chat` | 챗봇 대화 모두 지우기 | 필요 | S-06 |
| 15 | GET | `/children/{child_id}/alarms` | 자녀의 복약 알림 설정 목록 | 필요 | 알림 |
| 16 | PATCH | `/prescriptions/{prescription_id}/alarms` | 처방의 복약 알림 설정 변경 | 필요 | 알림 |
| 17 | GET | `/children/{child_id}/doses` | 복약 체크 기록 조회 | 필요 | 홈, 달력 |
| 18 | PUT | `/prescriptions/{prescription_id}/doses` | 복약 체크 저장 | 필요 | 홈 |
| 25 | GET | `/children/{child_id}/as-needed-doses` | 필요할 때 먹는 약 기록 조회 | 필요 | 홈 |
| 25-1 | POST | `/prescriptions/{prescription_id}/as-needed-doses` | 필요할 때 먹는 약 먹였다고 남기기 | 필요 | 홈 |
| 25-2 | DELETE | `/as-needed-doses/{log_id}` | 잘못 남긴 기록 지우기 | 필요 | 홈 |
| 26 | GET | `/children/{child_id}/home-medication-doses` | 집 약 먹인 기록 조회 | 필요 | 홈 |
| 26-1 | POST | `/children/{child_id}/home-medications/{home_medication_id}/doses` | 집 약 먹였다고 남기기 | 필요 | 홈 |
| 26-2 | DELETE | `/children/{child_id}/home-medication-doses/{log_id}` | 잘못 남긴 집 약 기록 지우기 | 필요 | 홈 |
| 26-3 | GET | `/children/{child_id}/unchecked-home-doses` | 성분을 확인하지 못한 먹인 집 약 | 필요 | 홈 |
| 22 | GET | `/children/{child_id}/medication-interactions` | 지금 먹는 처방·집 약끼리 같은 성분·DUR 병용금기·효능군 중복 확인 | 필요 | 홈 |
| 22-1 | GET | `/children/{child_id}/allergy-warnings` | 지금 쓰는 처방 약·집 약 중 아이 알레르기에 걸리는 약 확인 | 필요 | 홈 |
| 23 | GET·POST | `/children/{child_id}/home-medications` | 집에서 함께 먹이는 약 목록·적기 | 필요 | 홈 |
| 23-1 | PATCH, DELETE | `/children/{child_id}/home-medications/{home_medication_id}` | 사용 시작일, 종료일, 약 이름 고치기와 집 약 지우기 | 필요 | 홈 |
| 23-2 | GET | `/children/{child_id}/home-medications/tips` | 집에서 쓰는 약의 주의점 | 필요 | 가이드 |
| P1 | GET | `/push/vapid-public-key` | 웹 푸시 공개 키 | 불필요 | 알림 |
| P2 | POST | `/push/subscriptions` | 웹 푸시 구독 저장 | 필요 | 알림 |
| P3 | DELETE | `/push/subscriptions` | 웹 푸시 구독 해제 | 필요 | 알림 |
| P4 | POST | `/push/test` | 나에게 테스트 알림 | 필요 | 알림 |
| N1 | GET | `/children/{child_id}/as-needed-doses` | 필요시 약 복용 기록 조회 | 필요 | 홈 |
| N2 | POST | `/prescriptions/{prescription_id}/as-needed-doses` | 필요시 약 먹임 기록 | 필요 | 홈 |
| N3 | DELETE | `/as-needed-doses/{log_id}` | 필요시 약 기록 지우기 | 필요 | 홈 |
| 19 | GET | `/drugs/search` | 약 검색 | 필요 | S-04 |
| - | GET | `/health` (`/api/v1` 밖) | 서버 상태 확인 | 불필요 | - |

## 3. 인증·내 정보

### 1. `POST /auth/signup` 회원가입

```json
// 요청
{ "email": "parent@example.com", "password": "pilly1234!", "name": "김보호", "gender": "FEMALE", "birth_date": "1990-05-14", "phone_number": "010-1234-5678", "email_verification_token": "k3J...", "agreements": { "terms_version": "draft-2026-12", "privacy_version": "draft-2026-12c" } }

// 응답 201
{ "guardian_id": 1, "email": "parent@example.com", "name": "김보호", "birth_date": "1990-05-14", "gender": "FEMALE", "phone_number": "01012345678" }
```

| 필드 | 규칙 |
| --- | --- |
| `email` | 이메일 형식. 앞뒤 공백을 빼고 소문자로 저장 |
| `password` | 8~64자. bcrypt 해시로 저장 |
| `name` | 1~50자 |
| `birth_date` | `YYYY-MM-DD`. 만 19세 미만이면 `422` |
| `gender` | 선택. `MALE`·`FEMALE`·`null`. 빼고 보내도 됩니다 (12/8 선택으로 바꿈, 서비스에 쓰지 않음) |
| `phone_number` | `010-1234-5678`, `01012345678`, `+821012345678` 중 하나. 숫자만(`01012345678`) 저장 |
| `email_verification_token` | 필수. 1-2번에서 받은 `verification_token` (1~100자). 같은 이메일로 받은 것이어야 하고, 30분 안에 한 번만 쓸 수 있음 |
| `agreements` | 필수. `terms_version`(서비스 이용약관)·`privacy_version`(개인정보 수집·이용)에 화면이 보여 준 문구 버전(각 1~40자). 서버 설정의 지금 버전(`SIGNUP_TERMS_VERSION`·`SIGNUP_PRIVACY_VERSION`, 지금 `draft-2026-12`·`draft-2026-12c`)과 같아야 하고, 다르면 `422`. 서버가 동의 시각과 함께 항목별로 저장 |

- 토큰 사용·보호자 생성·약관 동의 저장·그 이메일의 인증 기록 삭제는 한 트랜잭션입니다. 어느 하나라도 실패하면 토큰은 쓰지 않은 상태로 남습니다.
- 약관 버전이 다르면(예전 화면을 띄워 둔 경우) 토큰을 쓰지 않고 `422` `"약관이 바뀌었어요. 새로고침해 주세요."`입니다.
- 토큰이 없는 값이거나, 다른 이메일로 받았거나, 만료됐거나, 이미 썼으면 모두 같은 `422` `"이메일 인증을 다시 해 주세요."`입니다(어느 경우인지 알려 주지 않음).
- 에러: `400` 필수값 누락(`email_verification_token`, `agreements`, `agreements.terms_version` 등), `409` 이미 가입된 이메일(동시에 같은 이메일로 가입해도 `409`), `422` 비밀번호 길이·만 19세 미만·약관 버전이 다름·이메일 인증 필요(문자열), 이메일·성별·휴대전화·날짜 형식·빈 약관 버전(목록)

### 1-1. `POST /auth/signup/email-code` 회원가입 이메일 인증번호 보내기

```json
// 요청
{ "email": "parent@example.com" }

// 응답 200
{ "expires_at": "2026-12-09T10:10:00+09:00", "resend_after_seconds": 60 }
```

- 이메일은 앞뒤 공백을 빼고 소문자로 바꿔 다룹니다. 6자리 인증번호를 메일로 보내며 10분 동안 쓸 수 있습니다.
- 같은 이메일은 1분에 한 번만 다시 받을 수 있고, 1시간에 5번까지 받을 수 있습니다(`SIGNUP_CODE_SENDS_PER_HOUR`). 새 번호를 받으면 예전 번호는 무효가 됩니다. 메일을 보내지 못하면 새 번호는 남지 않고(횟수에도 세지 않음), 먼저 받은 번호는 그대로 쓸 수 있습니다.
- 인증 기록은 가입하면 바로 지우고, 가입하지 않은 이메일 것은 만든 지 하루가 지나면 서버가 24시간마다 지웁니다(`SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS`).
- 에러: `400` 필수값 누락, `409` 이미 가입된 이메일, `422`(목록) 이메일 형식, `429` 1분 안에 다시 요청·1시간에 5번 넘게 요청, `503` 메일을 보내지 못함(SMTP 미설정 포함)

### 1-2. `POST /auth/signup/email-code/verify` 회원가입 이메일 인증번호 확인

```json
// 요청
{ "email": "parent@example.com", "code": "123456" }

// 응답 200
{ "verification_token": "k3J...", "expires_at": "2026-12-09T10:40:00+09:00" }
```

- `code`는 숫자 6자리입니다. 이메일은 앞뒤 공백을 빼고 소문자로 바꿔 다룹니다.
- 맞으면 가입에 쓸 1회용 `verification_token`을 줍니다(30분 동안 유효). 토큰 원문은 이 응답에만 있고 서버에는 SHA-256만 남습니다. 번호는 한 번 확인하면 다시 쓸 수 없습니다.
- 틀리면 `400`(남은 횟수 안내)이고, 다섯 번째로 틀리면 번호가 무효가 되어 `410`입니다. 틀린 횟수는 오류를 돌려줘도 남습니다.
- 에러: `400` 필수값 누락·번호가 맞지 않음, `410` 번호 만료·없음·5번 틀림, `422`(목록) 이메일 형식·번호가 숫자 6자리가 아님

### 2. `POST /auth/login` 로그인

```json
// 요청
{ "email": "parent@example.com", "password": "pilly1234!" }

// 응답 200
{
  "access_token": "eyJhbGciOi...",
  "token_type": "bearer",
  "expires_in": 43200,
  "guardian": { "guardian_id": 1, "name": "김보호", "child_count": 2 }
}
```

- 이메일은 소문자로 바꿔 찾습니다. 형식이 틀린 이메일도 `422`가 아니라 `401`입니다.
- `child_count`가 0이면 FE는 자녀 등록(S-02)으로 보냅니다.
- 에러: `400` 필수값 누락, `401` `"이메일 또는 비밀번호가 맞지 않아요."` (어느 쪽이 틀렸는지 알려 주지 않음), `422`(목록) `email`·`password`가 문자열이 아님(예: 숫자를 보냄)

### A1. `POST /auth/demo-login` 데모 로그인

요청 본문 없음. 환경변수 `DEMO_GUARDIAN_EMAIL`(기본 `demo@pillymate.com`)의 보호자로 로그인하며 응답은 2번과 같습니다.

- `DEMO_LOGIN_ENABLED`가 `false`(기본값)이거나 데모 보호자가 DB에 없으면 `404` `"데모 로그인을 사용할 수 없어요."`

### A2. `GET /me` 내 정보

```json
// 응답 200
{ "guardian_id": 1, "email": "parent@example.com", "name": "김보호", "birth_date": "1990-05-14", "gender": "FEMALE", "phone_number": "01012345678", "created_at": "2026-11-20T10:00:00+09:00" }
```

- `gender`, `phone_number`는 이전 가입자·데모 계정이면 `null`일 수 있습니다.
- 에러: `401`

### A3. `DELETE /me` 회원 탈퇴

본인 확인을 위해 지금 비밀번호를 **요청 본문**으로 보냅니다. 성공하면 `204`(본문 없음)입니다.

```json
// 요청
{ "password": "pilly1234!" }
```

- `password`는 1~128자.
- 비밀번호가 틀리면 `400` `"비밀번호가 맞지 않아요."`이고 아무것도 지우지 않습니다. (`401`이면 FE가 로그아웃시키므로 `400`을 씀)
- 데모 계정은 `403` `"데모 계정은 탈퇴할 수 없어요."`
- 보호자 행을 지우면 자녀·처방·약·가이드·복약 알림·복약 기록·푸시 구독·약관 동의 기록이 DB `ON DELETE CASCADE`로 함께 지워집니다. 가입 이메일 인증 기록도 같은 트랜잭션에서 지웁니다. 남아 있던 원본 사진은 행을 지운 뒤 지웁니다(실패한 사진은 자동 정리가 다시 지움).
- 카카오로 연결된 회원은 카카오 연결을 먼저 해제합니다. 해제하지 못하면 `502`(카카오 오류)·`503`(설정 없음)이고 아무것도 지우지 않습니다. 카카오에서 이미 끊긴 회원은 그대로 탈퇴합니다.
- 탈퇴 뒤 기존 토큰은 `401`이 되고, 같은 이메일로 다시 가입할 수 있습니다. 유예 기간·계정 복구는 없습니다.
- 에러: `400` 비밀번호 누락·불일치, `401`, `403` 데모 계정, `502`·`503` 카카오 연결 해제 실패

### 카카오 로그인 (K1-K6)

카카오 계정으로 로그인·연결·가입합니다(`social_account` 테이블). 구글 로그인은 없습니다.

1. 화면이 브라우저를 K1로 보냄 → 카카오 로그인 → 카카오가 K2로 돌려보냄
2. K2가 `/login?kakao=결과`로 보냄
3. `linked`면 K3으로 바로 로그인. `signup_required`면 기존 회원은 K4(연결), 새 회원은 K5(가입)

| `kakao` 값 | 뜻 |
| --- | --- |
| `linked` | 이미 연결된 카카오 계정 |
| `signup_required` | 연결된 PillyMate 계정이 없음 |
| `cancelled` | 카카오 화면에서 취소함 |
| `failed` | 설정 없음·인증 만료·카카오나 Redis 오류 |

- 인증 티켓은 `kakao_login_ticket` 쿠키로만 주고받습니다(`HttpOnly`, `SameSite=Lax`, 경로 `/api/v1/auth/kakao`). 5분(`linked`) 또는 30분(`signup_required`) 동안 한 번만 쓸 수 있고, 카카오 사용자 번호는 Redis에만 둡니다.
- K3·K4·K5는 `Origin`이 `KAKAO_REDIRECT_URI`의 주소와 같아야 합니다. 없거나 다르면 `403`.
- 로그인된 응답은 2번 로그인 응답에 `"status": "authenticated"`를 더한 것입니다.
- K3·K4·K5 공통 에러: `401` 티켓 없음·만료·이미 씀, `403`, `409` `"인증 요청을 처리 중입니다. 잠시 후 다시 시도해주세요."`(같은 티켓을 동시에 보냄)

- **K1 `GET /auth/kakao/start`** — `302` 카카오 로그인 화면. 10분짜리 `kakao_browser_nonce` 쿠키를 남깁니다. 시작하지 못하면 JSON 대신 `303` `/login?kakao=failed`.
- **K2 `GET /auth/kakao/callback`** — 카카오가 부릅니다. 쿼리 `code`·`state`(취소하면 `error`). `state`와 K1 쿠키가 맞는지 보고 항상 `303`으로 위 표의 결과를 돌려줍니다.
- **K3 `POST /auth/kakao/exchange`** — 요청 본문 없음. `200` 로그인된 응답, 연결된 계정이 없으면 `200` `{ "status": "signup_required" }`(티켓은 K4·K5에서 쓰도록 남김).
- **K4 `POST /auth/kakao/link`** — 요청은 2번과 같음(`email`, `password`). `200` 로그인된 응답. 이메일·비밀번호가 틀리면 2번과 같은 `401`이고 티켓은 남습니다. 이미 연결된 카카오 계정이거나 이미 카카오가 연결된 회원이면 `409`.
- **K5 `POST /auth/kakao/signup`** — 요청과 검사 규칙은 1번과 같음(이메일 인증·약관 동의 포함). `201` 로그인된 응답. 이미 연결된 카카오 계정이면 `409`. 그 밖의 에러는 1번과 같습니다.
- **K6 `POST /auth/kakao/unlink-webhook`** — 사용자가 카카오에서 연결을 끊으면 카카오 서버가 부릅니다. 카카오 연결만 지우고 보호자 계정과 데이터는 남깁니다.
  - 헤더 `Authorization: KakaoAK {KAKAO_ADMIN_KEY}`, 폼 `app_id`·`user_id`(숫자 1-20자리)·`referrer_type`(`ACCOUNT_DELETE`·`FORCED_ACCOUNT_DELETE`·`UNLINK_FROM_ADMIN`·`UNLINK_FROM_APPS`·`INCOMPLETE_SIGN_UP`)
  - `200`(본문 없음). 연결이 없던 사용자여도 `200`
  - 에러: `400` 잘못된 값, `401` 키 불일치, `403` `app_id` 불일치, `500` DB 오류, `503` `KAKAO_ADMIN_KEY`·`KAKAO_APP_ID` 미설정

## 4. 자녀

### 자녀 응답 형식 (3·4·11번 공통)

```json
{
  "child_id": 3, "name": "민준", "birth_date": "2021-03-02", "gender": "MALE", "weight_kg": 18.5,
  "allergies": "계란", "notes": "열성 경련 이력 있음",
  "created_at": "2026-11-20T10:30:00+09:00", "role": "OWNER",
  "consent": { "health_agreed": true, "child_consent_required": false, "child_agreed": false,
               "grace_until": null, "can_register_prescription": true }
}
```

`gender`·`weight_kg`·`allergies`·`notes`는 `null`일 수 있습니다. `consent`는 아래 '자녀 동의' 절의 동의 상태입니다.
어린이집·반 이름은 아이 정보에 저장하지 않습니다(12/8). 투약의뢰서를 쓸 때만 받고, 20번이 지난 의뢰서 값을 미리 채웁니다.

### 3. `POST /children` 자녀 등록

```json
// 요청
{ "name": "민준", "birth_date": "2021-03-02", "consent_agreed": true, "consent_version": "draft-2026-12", "gender": "MALE", "weight_kg": 18.5, "allergies": "계란", "notes": "열성 경련 이력 있음" }
// 응답 201: 자녀 응답 형식
```

| 필드 | 필수 | 규칙 |
| --- | --- | --- |
| `name` | O | 50자 이하. 공백만 있으면 `400` |
| `birth_date` | O | 미래 날짜면 `422`, 만 19세 이상이면 `422` |
| `consent_agreed` | O | 보호자 동의 3항목을 모두 체크했을 때만 `true`. `false`면 `422`. `true`면 받은 시각을 `consent_agreed_at`에 저장 |
| `consent_version` | | 보호자가 본 동의 문구 버전, 40자 이하. 항목(GUARDIAN·PERSONAL·HEALTH)마다 이 버전으로 동의 기록을 남깁니다. 없으면 `"legacy"` |
| `gender` | | `MALE`·`FEMALE`·`null`(미선택) |
| `weight_kg` | | 0.5~150 |
| `allergies`, `notes` | | 빈 문자열은 `null`로 저장 |

- **중복 등록 막기:** 같은 보호자에게 이름과 생년월일이 같은 아이가 있으면 `409` `"이미 등록된 아이가 있어요."`. 이름은 공백을 모두 빼고 영문 대소문자를 구분하지 않고 비교합니다("민 준" = "민준"). 체중·성별·알레르기는 보지 않습니다.
- 에러: `400` 필수값 누락(`consent_agreed`가 없는 경우 포함)·이름 공백, `401`, `409` 중복, `422` 동의 없음·미래 생년월일·나이 제한·체중 범위(문자열), 날짜·성별 형식(목록)

### 4. `GET /children` 내 자녀 목록

로그인한 보호자의 자녀를 등록 순서대로, 그 뒤에 공유받은 아이를 자녀 응답 형식의 목록으로 돌려줍니다. 내 아이는 `role: "OWNER"`, 공유받은 아이는 `"CAREGIVER"`입니다. 없으면 `[]`. 에러: `401`

### 11. `PATCH /children/{child_id}` 자녀 정보 수정

보낸 항목만 바꿉니다. 응답 `200`은 자녀 응답 형식입니다.

```json
// 요청 예: 체중만 바꾸고 알레르기는 비움
{ "weight_kg": 19.2, "allergies": null }
```

- 받는 필드: `name`, `birth_date`, `gender`, `weight_kg`, `allergies`, `notes`. `consent_agreed`는 받지 않고 동의 시각은 등록 때 값을 그대로 둡니다.
- `name`·`birth_date`는 비울 수 없습니다. `null`이나 공백을 보내면 `400`.
- `weight_kg`·`allergies`·`notes`는 `null`(또는 빈 문자열)을 보내면 비웁니다. `gender`는 `null`을 보내면 미선택으로 바뀝니다.
- 검사 규칙과 문구는 3번과 같습니다. 이름이나 생년월일이 실제로 바뀔 때만 중복(`409`)을 확인합니다.
- 건강정보 동의를 철회한 아이에게 `allergies`·`notes` 값을 보내면 `403` `"건강정보 처리 동의가 없어 알레르기·특이사항을 저장할 수 없어요. 아이 정보에서 다시 동의해 주세요."`. 비우기(`null`·빈 문자열)는 됩니다.
- 에러: `400`, `401`, `403`, `404`, `409`, `422`

### 12. `DELETE /children/{child_id}` 자녀 삭제

성공하면 `204`. 처방·약·가이드·복약 알림·복약 기록이 DB `ON DELETE CASCADE`로 함께 지워지고, 남아 있던 원본 사진도 지웁니다. 사진 삭제가 실패해도 자녀 삭제는 되돌리지 않습니다(자동 정리가 다시 지움). 에러: `401`, `404`

### 24. `GET /children/versions` 바뀐 것 확인 (12/24 추가)

화면이 5초마다 불러, 값이 달라진 영역만 다시 받습니다. 그래서 한 보호자가 바꾼 것이 다른 보호자의 화면에 새로고침 없이 보입니다. 내 아이와 함께 돌보는 아이가 모두 들어갑니다. 아이가 없으면 `{}`.

```json
// 응답 200 — 키는 child_id
{
  "1": { "profile": "70a1bb9ad6778d37", "records": "21b7d47e8c54906e", "doses": "1c98f470b7f50f96",
         "as_needed": "1c98f470b7f50f96", "home_meds": "cf1cbb66a638b486" }
}
```

| 영역 | 값이 달라지는 때 |
| --- | --- |
| `profile` | 아이 정보, 아이 동의 |
| `records` | 처방, 약, 복약 알림 시각·켜기, 가이드, 직접 남긴 건강기록 |
| `doses` | 복약 체크, 함께 돌보는 보호자 연결 |
| `as_needed` | 필요할 때 먹는 약 기록, 집 약 먹인 기록, 함께 돌보는 보호자 연결 |
| `home_meds` | 집에서 함께 먹이는 약 |

- 값은 '달라졌는지'만 봅니다. 크기나 순서에는 뜻이 없습니다.
- 저장해 두지 않고 부를 때마다 DB를 읽어 만듭니다. 아이 수와 상관없이 조회는 14번입니다.
- 아이 목록 자체가 바뀐 것(공유받음, 연결 끊김, 삭제)은 키가 늘거나 줄어드는 것으로 압니다.
- 에러: `401`

### 자녀 동의 (C1~C8, 12/8 추가)

개인정보 보호법 제22조(항목별 동의)·제22조의2(만 14세 미만 법정대리인)·제23조(민감정보 별도 동의)·제37조(철회)에 맞춰 동의를 항목별로 기록합니다. 문구는 법적 검토 전 초안입니다.

- **기록:** 3번 등록 때 보호자 동의 3항목(`GUARDIAN` 법정대리인 확인, `PERSONAL` 개인정보, `HEALTH` 건강정보)을 한 줄씩 남깁니다(`child_consent` 테이블). 철회는 줄을 지우지 않고 `withdrawn_at`을 채웁니다.
- **만 14세 이상:** 보호자 동의만으로는 부족해서 아이 본인의 `PERSONAL`·`HEALTH` 동의가 필요합니다. 문자는 보내지 않습니다(비용). 보호자가 C4 링크를 복사해 전하거나, 같은 기기에서 아이가 직접 엽니다.
- **처방 올리기(5번·21번) 막기:** `can_register_prescription`이 `false`면 `403`. 기존 처방·가이드·복약 기록 보기는 막지 않습니다.
  - 건강정보 동의를 철회한 아이: `"건강정보 처리 동의가 없어 처방을 올릴 수 없어요. 아이 정보에서 다시 동의해 주세요."`
  - 만 14세 이상인데 아이 본인 동의가 없는 아이: `"만 14세 이상 아이는 본인 동의가 필요해요. 아이 정보에서 '아이 동의 받기'를 눌러 주세요."`
- **등록한 뒤 만 14세가 된 아이:** 만 14세 생일부터 30일(`grace_until`)까지는 그대로 올릴 수 있습니다. 생일이 지나면 복약 알림 스케줄러(10분마다)가 주보호자에게 한 번 푸시로 알립니다. 처음부터 만 14세 이상으로 등록한 아이는 유예가 없습니다.
- **동의 기록 전에 등록한 아이(마이그레이션 13이 `version: "draft-2026-11"`로 채운 아이):** 만 14세 안내를 본 적이 없으므로, 이미 만 14세 이상이어도 바로 막지 않습니다. 만 14세 알림 푸시를 보낸 날부터 30일이 유예입니다(푸시 전에는 오늘부터 30일로 보입니다).

동의 상태(`consent`, C1~C3 응답):

| 필드 | 뜻 |
| --- | --- |
| `health_agreed` | 건강정보 동의가 살아 있음 (보호자·아이 누구든) |
| `child_consent_required` | 만 14세 이상이라 아이 본인 동의가 필요함 |
| `child_agreed` | 아이 본인이 건강정보에 동의함 |
| `grace_until` | 등록 뒤 만 14세가 된 아이의 유예 마지막 날. 없으면 `null` |
| `can_register_prescription` | 새 처방을 올릴 수 있음 |
| `guardian_confirm_required` | 만 14세 미만인데 법정대리인 확인(이메일 인증번호)을 아직 하지 않음 |
| `guardian_confirmed` | 메일로 받은 인증번호를 넣어 법정대리인 확인을 마침 |

- **C1 `GET /children/{child_id}/consents`** — `200` `{ "state": 동의 상태, "records": [{ "item", "subject": "GUARDIAN"|"CHILD", "version", "agreed_at", "withdrawn_at" }] }`. 주보호자만(공유받은 보호자는 `404`).
- **C2 `POST .../consents/health/withdraw`** — `200` 동의 상태. 처방(약·가이드·복약 알림·복약 기록)·투약의뢰서·직접 남긴 건강기록(H1-H3)·집에서 먹이는 약(23번)·원본 사진·알레르기·특이사항을 바로 지웁니다. 이름·생년월일·부보호자 연결은 남깁니다. 아이 본인 동의도 함께 철회되고, 아직 쓰지 않은 아이 동의 링크(C4)는 바로 만료됩니다. 철회할 동의가 없으면 `409`.
- **C3 `POST .../consents/health`** — 요청 `{ "version": "draft-2026-12" }`, `200` 동의 상태. 이미 동의 중이면 `409`. 만 14세 이상이면 아이 본인 동의를 다시 받아야 합니다.
- **C4 `POST .../consent-links`** — `201` `{ "token", "consent_url": "https://…/child-consent#토큰", "expires_at" }`. 72시간, 1회용. 새로 만들면 쓰지 않은 예전 링크는 바로 만료됩니다. 토큰은 SHA-256 해시만 저장합니다. 만 14세 미만이거나 이미 동의했으면 `409`.
- **C5 `POST /child-consents/preview`** — 로그인 없이. 요청 `{ "token" }`, `200` `{ "child_name", "guardian_name", "expires_at" }`. 생년월일·건강정보는 내려 주지 않습니다.
- **C6 `POST /child-consents/accept`** — 로그인 없이. 요청 `{ "token", "version", "personal": true, "health": true }`, `204`. 두 항목 중 하나라도 `false`면 `422`.
- C5·C6 에러: 없는 링크 `404`, 쓴 링크·만료된 링크 `410`.
- **법정대리인 확인 (만 14세 미만, 시행령 제17조의2):** 3번 등록이 끝나면 서버가 주보호자 가입 이메일로 동의 내용과 6자리 인증번호(OTP)를 보냅니다. 번호는 10분 동안 쓸 수 있고, 5번 틀리면 무효입니다. 다시 받기는 1분에 한 번입니다. 번호 원문은 저장하지 않고 salt를 붙인 SHA-256만 저장합니다(`guardian_confirm_code` 테이블). 맞는 번호를 넣으면 `GUARDIAN` 항목 기록에 `confirmed_at`이 남습니다. 확인 전에는 처방 올리기가 `403` `"법정대리인 확인이 끝나지 않아 처방을 올릴 수 없어요. 가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요."`. 동의 기록 전에 등록한 아이(`draft-2026-11`)는 `guardian_confirm_required`만 `true`로 보이고 막지 않습니다. 메일은 `SMTP_HOST` 등 설정이 있어야 갑니다(로컬은 설정이 없으면 번호를 서버 로그에 남김).
- **C7 `POST /children/{child_id}/guardian-code`** — 주보호자만. `200` `{ "sent_to": "ab***@naver.com", "expires_at" }`. 예전 번호는 바로 무효가 됩니다. 만 14세 이상이거나 이미 확인했으면 `409`, 1분 안에 다시 요청하면 `429`, 메일을 보내지 못하면 `503`.
- **C8 `POST /children/{child_id}/guardian-code/confirm`** — 주보호자만. 요청 `{ "code": "482913" }`(숫자 6자리, 아니면 `422`), `200` 동의 상태. 틀리면 `400` `"인증번호가 맞지 않아요. N번 더 입력할 수 있어요."`, 만료되면 `410` `"인증번호가 만료됐어요. 인증번호를 다시 받아 주세요."`, 5번 틀리면 `410` `"인증번호를 5번 틀렸어요. 인증번호를 다시 받아 주세요."`, 이미 확인했으면 `409`.
- C1 `records[]`에 `confirmed_at`(법정대리인 확인 시각, `GUARDIAN` 항목)이 붙습니다.
- 현재 한계: 링크를 보호자 기기에서 열어도 되므로, 실제로 아이가 눌렀는지는 확인하지 않습니다. `subject: "CHILD"`는 "아이 동의 링크로 동의함"이라는 뜻입니다.

### 함께 돌보기: 부보호자 초대·관리 (I1-I11)

주보호자가 1회용 링크와 PIN으로 다른 보호자 계정에 아이를 보여 줍니다. 모두 로그인이 필요합니다.

| 항목 | 규칙 |
| --- | --- |
| 유효 시간 | 링크 1시간(`CHILD_INVITE_EXPIRE_MINUTES`), PIN 10분(`CHILD_INVITE_PIN_EXPIRE_MINUTES`). 링크는 한 번 수락하면 끝 |
| 개수 | 부보호자는 주보호자 한 명당 5명, 수락을 기다리는 초대는 5개까지. 넘으면 `409` |
| PIN | 숫자 6자리. 링크 하나에 5번 틀리면 그 링크는 `410`. PIN을 새로 받아도 틀린 횟수는 그대로 |
| 저장 | 토큰은 SHA-256, PIN은 HMAC-SHA256만 저장. 원문은 만들 때 한 번만 내려 줌 |
| 아이 이름 | 수락한 뒤에만 알려 줌. 수락 전(I10)에는 보낸 사람과 아이 수만 |
| 새로 등록한 아이 | 자동으로 공유되지 않음. I7로 더함 |

부보호자(`role: "CAREGIVER"`)가 쓸 수 있는 API:

| 구분 | API |
| --- | --- |
| 됨 | 4(공유받은 아이도 목록에 나옴), 6(`image_url`은 항상 `null`), 9, 10, 14(챗봇), 15, 17, 18, 22, 23·23-1·23-2, H1, N1-N3, I9(자기 연결만), I10, I11 |
| 안 됨 (`404`) | 공유받은 아이의 수정·삭제·동의, 처방 등록·확정·병명 고치기·삭제, 가이드 만들기, 건강기록 남기기·지우기, 알림 변경, 투약의뢰서, 복약 돌보미 링크, 부보호자 관리 |

```json
// I1·I2 요청 (아이 1-20명, 겹치면 하나로)
{ "child_ids": [3, 4] }

// I1·I2 응답 201 (token·invite_url·pin은 이때만)
{
  "invite_id": 7, "token": "…", "invite_url": "https://…/invite#토큰", "pin": "482913",
  "expires_at": "2026-12-22T11:00:00+09:00", "pin_expires_at": "2026-12-22T10:10:00+09:00",
  "children": [{ "child_id": 3, "name": "민준" }, { "child_id": 4, "name": "서연" }]
}

// I6 목록의 한 항목이자 I7 응답
{ "guardian_id": 9, "name": "김할머니", "linked_at": "2026-12-22T10:05:00+09:00", "children": [{ "child_id": 3, "name": "민준" }] }
```

- **I1 `POST /caregivers/invites`** — 초대 만들기. 남의 아이가 섞이면 `404`, 개수 제한 `409`.
- **I2 `POST /caregivers/invites/{invite_id}/reissue`** — 링크 바꾸기. 이전 링크·PIN은 바로 막히고 고른 아이들로 새로 발급합니다. 링크가 만료됐거나 PIN이 잠긴 초대도 됩니다. 이미 수락·취소됐거나 남의 초대면 `404`, 부보호자 5명이면 `409`.
- **I3 `POST /caregivers/invites/{invite_id}/pin`** — PIN만 새로 받기. 요청 본문 없음. `201` `{ "invite_id", "pin", "pin_expires_at", "expires_at" }`. 링크가 살아 있는 초대만 되고, 아니면 `404`(I2로 안내).
- **I4 `GET /caregivers/invites`** — 아직 쓸 수 있는 초대 목록. `200` `[{ "invite_id", "created_at", "expires_at", "pin_expires_at", "children" }]`. 링크·PIN 원문은 없습니다.
- **I5 `DELETE /caregivers/invites/{invite_id}`** — 초대 취소. `204`. 이미 수락·취소됐거나 남의 초대면 `404`.
- **I6 `GET /caregivers`** — 내 부보호자 목록(처음 연결된 순서). 없으면 `[]`.
- **I7 `PUT /caregivers/{guardian_id}/children`** — 보여 줄 아이를 `child_ids`로 덮어씁니다. `200`. 내 부보호자가 아니거나 남의 아이가 섞이면 `404`.
- **I8 `DELETE /caregivers/{guardian_id}`** — 내 모든 아이에서 연결 끊기. `204`, 내 부보호자가 아니면 `404`.
- **I9 `DELETE /children/{child_id}/caregivers/{guardian_id}`** — 아이 하나에서 연결 끊기. `204`. 주보호자는 누구든, 부보호자는 자기 자신만 되고 그 밖은 `404`.
- **I10 `POST /invites/preview`** — 요청 `{ "token" }`, `200` `{ "inviter_name", "child_count", "expires_at" }`. 없는 링크 `404`, 못 쓰는 링크 `410`.
- **I11 `POST /invites/accept`** — 요청 `{ "token", "pin" }`, `200` `{ "inviter_name", "children" }`.
  - `400` 내가 만든 링크, PIN 시간 지남(틀린 횟수에 넣지 않음), PIN 틀림(남은 횟수 안내)
  - `409` 고른 아이를 이미 모두 공유받음, 부보호자 5명 초과
  - `404` 없는 링크, `410` 만료·사용·취소·PIN 5번 틀림·공유할 아이가 남지 않음
- 공통 에러: `400` 필수값 누락, `401`, `422`(목록) 형식. 문구는 12절.

### 복약 돌보미 링크 (T1-T7)

조부모·돌봄 선생님처럼 계정이 없는 사람이 **오늘** 먹일 약만 보고 체크하는 링크입니다. T1-T3은 주보호자 로그인, T4-T7은 로그인 없이 씁니다.

| 항목 | 규칙 |
| --- | --- |
| 유효 시간 | 그날 자정(KST)까지. 아이당 살아 있는 링크 5개까지 |
| PIN | 숫자 6자리, 한 번만 쓸 수 있음. 5번 틀리면 잠기고(`429`) 새 링크를 만들어야 함 |
| 세션 | PIN을 맞힌 브라우저에 `temporary_share_session_{share_id}` 쿠키(`HttpOnly`, `SameSite=Strict`, 경로 `/api/v1/shared/temporary-shares`). 다른 브라우저에서는 열 수 없음 |
| 보이는 것 | 고른 약과 먹는 때만. 아이 이름은 `"아이"`로 가림 |
| 응답 헤더 | T3을 뺀 성공 응답에 `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex, nofollow` |
| 요청 출처 | T4·T5·T7은 `Origin`이 있는데 `FRONTEND_BASE_URL`과 다르면 `403` |

```json
// T1 요청 (label 1-50자, items 1개 이상, slot은 아침·점심·저녁·자기 전)
{ "label": "할머니", "share_date": "2026-12-22", "items": [{ "medication_id": 41, "slot": "점심" }] }

// T1 응답 201 (share_url·pin은 이때만)
{
  "share_id": 5, "child_id": 3, "label": "할머니", "share_date": "2026-12-22",
  "created_at": "2026-12-22T10:00:00+09:00", "expires_at": "2026-12-23T00:00:00+09:00",
  "revoked_at": null, "last_used_at": null, "pin_locked": false,
  "share_url": "https://…/share/temporary#토큰", "pin": "482913"
}

// T6·T7 응답 200
{
  "child_name": "아이", "label": "할머니", "share_date": "2026-12-22", "expires_at": "2026-12-23T00:00:00+09:00",
  "items": [
    { "medication_id": 41, "prescription_id": 12, "medication_name": "타이레놀현탁액", "dose_per_time": "5", "unit": "mL",
      "dosage_form": "SYRUP", "route": "ORAL", "usage": null, "slot": "점심", "is_taken": true, "checked_at": "2026-12-22T12:35:00+09:00",
      "checked_by_label": "할머니", "checked_by_me": true, "efficacy": { "…": "7번 확정 응답과 같음" } }
  ]
}
```

- **T1 `POST /children/{child_id}/temporary-shares`** — 링크 만들기. `404` 내 아이가 아님, `409` 5개 초과, `422` 오늘이 아닌 날짜·빈 이름표·공유할 수 없는 약(필요시 약, 남의 약, 확정 전 처방, 복용 기간 밖, 먹는 때가 아님).
- **T2 `GET /children/{child_id}/temporary-shares`** — 만든 링크 목록(최근 것부터, 만료·해제된 것 포함). T1 응답에서 `share_url`·`pin`을 뺀 형식. `404`.
- **T3 `DELETE /children/{child_id}/temporary-shares/{share_id}`** — 링크 끊기. `204`. 이미 끊었거나 없으면 `404`.
- **T4 `POST /shared/temporary-shares/resume`** — 링크를 열 때 부릅니다. 요청 `{ "token" }`. PIN이 필요하면 `200` `{ "authenticated": false }`, 이미 인증한 브라우저면 `200` `{ "authenticated": true, "share_id", "expires_at" }`. 다른 브라우저에서 이미 인증했으면 `409`, PIN이 잠겼으면 `429`.
- **T5 `POST /shared/temporary-shares/pin`** — 요청 `{ "token", "pin" }`. `200` `{ "authenticated": true, "share_id", "expires_at" }`와 세션 쿠키. 틀리면 `401`(남은 횟수), 이미 쓴 PIN `409`, 5번 틀리면 `429`.
- **T6 `GET /shared/temporary-shares/detail?share_id=`** — 오늘 먹일 약과 체크 상태.
- **T7 `PUT /shared/temporary-shares/doses`** — 요청 `{ "share_id", "medication_id", "slot", "is_taken" }`. 체크·취소한 뒤 T6 형식을 돌려줍니다. 기록은 18번과 같은 곳에 남고 `checked_by_label`에 이름표가 붙습니다. 공유하지 않은 약이거나 다른 사람이 남긴 '먹임' 기록을 취소하면 `403`.
- T4-T7 공통 에러: `404` 없는 링크, `410` 만료·해제된 링크. T6·T7은 세션 쿠키가 없으면 `401` `"PIN 인증이 필요해요."`, 맞지 않으면 `404`.

### 투약의뢰서 보내기·투약확인서 (R1-R7)

보호자가 의뢰서를 저장해 링크로 보내면, 선생님이 로그인 없이 보고 투약확인서를 한 번 보냅니다. R1-R5는 주보호자 로그인, R6·R7은 링크 토큰만 씁니다. 칸에 미리 채울 값은 20번(6절)이 줍니다.

- 약 이름·종류·1회 양·투약 방법·보관 방법은 요청으로 받지 않고 **서버가 처방에서 찾아** 남깁니다. 처방을 지워도 의뢰서의 약 이름은 남습니다(`medication_id`만 `null`).
- 링크는 `투약일 다음 날 23:59:59`(KST)까지입니다. 새로 만들어도 이 시각은 같습니다. 토큰은 SHA-256만 저장합니다.
- 선생님에게는 아이 이름과 의뢰서 내용만 보입니다(생년월일·체중·병명 없음).
- 투약확인서를 받아도 복약 체크 기록(17번)은 바뀌지 않습니다.

```json
// R1 요청
{
  "request_date": "2026-12-22", "daycare_name": "해님어린이집", "class_name": "햇살반",
  "symptom": "기침, 콧물", "allergy": "계란", "note": null,
  "guardian_name": "김보호", "guardian_phone": "010-1234-5678", "guardian_signature": "data:image/png;base64,...",
  "items": [{ "medication_id": 31, "slot": "점심", "request_time": "12:30" }]
}

// R1 응답 201 (share_token은 이때만. R3은 share_token 없이, R6·R7은 child_id·share_active도 없이 같은 형식)
{
  "request_id": 8, "child_id": 3, "child_name": "하윤", "request_date": "2026-12-22",
  "daycare_name": "해님어린이집", "class_name": "햇살반", "symptom": "기침, 콧물", "allergy": "계란", "note": null,
  "guardian_name": "김보호", "guardian_phone": "01012345678", "guardian_signature": "data:image/png;base64,...",
  "status": "REQUESTED", "teacher_name": null, "teacher_signature": null, "teacher_note": null,
  "confirmed_at": null, "created_at": "2026-12-22T08:10:00+09:00",
  "share_expires_at": "2026-12-23T23:59:59+09:00", "share_active": true, "share_token": "…",
  "items": [
    { "item_id": 15, "medication_id": 31, "prescription_id": 12, "hospital_name": "해솔소아청소년과의원",
      "prescription_date": "2026-12-20", "source_type": "PRESCRIPTION", "slot": "점심", "request_time": "12:30",
      "medication_name": "뮤코펙트시럽", "dosage_kind": "물약", "dose_text": "4mL",
      "method_text": "먹는 약 · 1일 3회 식후 30분", "storage_text": null,
      "result": null, "given_time": null, "given_amount": null, "result_reason": null }
  ]
}

// R7 요청
{
  "token": "…", "teacher_name": "이선생", "teacher_signature": "data:image/png;base64,...", "teacher_note": null,
  "items": [{ "item_id": 15, "result": "GIVEN", "given_time": "12:40", "given_amount": "4mL", "reason": null }]
}
```

| R1 필드 | 규칙 |
| --- | --- |
| `request_date` | 필수. 오늘(KST) 이후 |
| `symptom`, `guardian_name` | 필수. 각 500자·50자 이하. 공백만 있으면 `400` |
| `guardian_phone` | 필수. 휴대전화 형식. 숫자만 남겨 저장 |
| `guardian_signature` | 필수. PNG data URL, 300,000자 이하 |
| `daycare_name`, `class_name`, `allergy`, `note` | 선택. 각 100·50·200·1000자 이하 |
| `items` | 1-40개. `slot`은 그 약의 먹는 때, `request_time`은 `HH:MM` |

- **R1 `POST /children/{child_id}/medication-requests`** — 의뢰서 만들기. `404`, `409` 이미 먹였다고 체크한 약·같은 날 같은 때로 이미 의뢰한 약, `422` 규칙 위반(확정 전 처방, 필요시 약, 복용 기간 밖, 1회 양이나 투약 방법이 처방에 없는 약 등).
- **R2 `GET /children/{child_id}/medication-requests`** — 목록(투약일 최신순). 쿼리 `offset`(기본 0), `limit`(1-50, 기본 20), `request_date`. `200` `[{ "request_id", "request_date", "daycare_name", "status", "slots", "item_count", "results", "share_active", "share_expires_at", "created_at" }]`. `results`는 `{ "given", "partial", "not_given" }` 개수이고 확인 전이면 `null`.
- **R3 `GET /medication-requests/{request_id}`** — 의뢰서와 투약확인서 하나. 남의 의뢰서는 `404`.
- **R4 `POST /medication-requests/{request_id}/share`** — 링크 새로 만들기. 이전 링크는 바로 막힙니다. `200` `{ "share_token", "share_expires_at" }`. 이미 투약확인서를 받았거나 링크 마감이 지났으면 `409`.
- **R5 `DELETE /medication-requests/{request_id}/share`** — 공유 멈추기. `204`. 의뢰서와 결과는 그대로이고, 이미 멈췄어도 `204`.
- **R6 `POST /shared/medication-requests/view`** — 요청 `{ "token" }`. 없는 링크 `404`, 기간이 지난 링크 `410`.
- **R7 `POST /shared/medication-requests/result`** — 투약확인서 보내기. 성공하면 `status`가 `CONFIRMED`.
  - `items`는 의뢰서의 약마다 하나씩. `result`는 `GIVEN`(투약)·`PARTIAL`(일부 투약)·`NOT_GIVEN`(미투약)
  - `GIVEN`·`PARTIAL`은 `given_time`·`given_amount`, `PARTIAL`·`NOT_GIVEN`은 `reason`이 필요. 없으면 `422`
  - 투약일 전이거나 이미 보냈으면 `409`, 투약일 당일에 지금보다 늦은 시간을 적으면 `422`
- R6·R7의 성공 응답에는 `Cache-Control: no-store`가 붙습니다.

## 5. 처방전

### 약 항목 형식 (5·6번 응답의 `medications[]`)

```json
{
  "medication_id": 41,
  "name": "타이레놀현탁액",
  "insurance_code": "648500030",
  "dose_per_time": 5.0,
  "unit": "mL",
  "daily_count": 3,
  "total_days": 3,
  "as_needed": false,
  "max_daily_count": null,
  "usage": "식후 30분",
  "route": "ORAL",
  "dosage_form": "SYRUP",
  "confidence": 0.93,
  "low_confidence": false,
  "is_user_edited": false,
  "item_seq": null,
  "ingredient": null,
  "efficacy": { "label": "해열진통제", "atc_code": "N02BE01", "source": "mfds_atc" },
  "ocr_corrected_name": null,
  "name_before_correction": null,
  "name_review": "none",
  "name_review_reason": null,
  "low_fields": [],
  "unit_inferred": true,
  "pill_bag_checked": false,
  "pill_bag_filled": [],
  "pill_bag_mismatches": [],
  "slots": ["아침", "점심", "저녁"]
}
```

| 필드 | 설명 |
| --- | --- |
| `name` 외 값 | OCR이 못 읽었으면 `null`. `name`은 빈 문자열일 수 있음 |
| `unit` | `mL`·`포`·`정`·`캡슐`·`g`·`방울`·`개` |
| `route` | `ORAL`·`EXTERNAL` |
| `dosage_form` | `SYRUP`·`DRY_SYRUP`·`POWDER`·`TABLET`·`CAPSULE`·`OINTMENT`·`CREAM`·`EYE_DROP`·`SUPPOSITORY`·`ETC` |
| `confidence` | 약 한 줄 OCR 신뢰도(0~1). 이름을 자동 보정한 약은 0.79 이하로 낮춰져 있음 |
| `low_confidence` | S-04 약 한 줄 경고. 신뢰도가 0.8 미만이면 `true`(정확히 0.8은 `false`, 모르면 `false`). 이름을 자동 보정한 약은 스냅숏의 `confidence_before_correction`(0~1 숫자)이 있으면 그 값으로 판단 |
| `is_user_edited` | 확정 때 최초 OCR 값(`ocr_value_snapshot`)과 하나라도 다르면 `true`. 보호자가 새로 넣은 약도 `true` |
| `item_seq` / `ingredient` | S-04에서 고른 제품과 그 성분. 다시 확정할 때 그대로 돌려보냄. 안 골랐거나 허가정보에서 빠진 품목이면 `null` |
| `efficacy` | 홈 '오늘 먹을 약' 배지용 약효 분류. 확실하지 않거나 조회하지 못하면 `null`. 5번 응답에서는 항상 `null` |
| `ocr_corrected_name` / `name_before_correction` | OCR이 약 이름을 사전으로 자동 보정한 약만 채움(보정된 이름 / 처음 인식한 이름). 아니면 둘 다 `null`. `name`은 지금 적용된 이름이라 다를 수 있음 |
| `name_review` | 약 이름 확인 단계 `none`·`notice`·`required`. 서버에 저장된 OCR 값으로 정함 |
| `name_review_reason` | `code_confirmed`·`product_confirmed`·`name_only`·`code_conflict`. `none`이면 `null` |
| `low_fields` | 항목별 신뢰도가 0.8 미만인 칸 이름 목록. 항목별 신뢰도가 없는 예전 데이터는 `null` |
| `unit_inferred` | 단위를 처방전·약봉투에서 읽지 않고 약 이름·제형으로 짐작했으면 `true`. 모르면 `null` |
| `slots` | 이 약을 먹이는 때(`아침`·`점심`·`저녁`·`자기 전`). 복약 알림·복약 체크·투약의뢰서와 같은 규칙(`medication_alarms.scheduled_slots`)이고, 화면의 복약 달력·홈은 이 값을 그대로 씀. 필요시 약, 하루 횟수나 기간이 없는 약은 `[]` (12/21 추가) |

**`efficacy.source`**

- `mfds_atc`: 식약처 허가정보 ATC 코드로 찾음
- `mfds_ingredient`: ATC가 없어 주성분으로 찾음
- `pharmacy_bag`: 약봉투에 약국이 인쇄한 분류. `atc_code`는 `null`이고 식약처 조회를 하지 않음. 보호자가 약 이름을 바꾼 약은 쓰지 않음
- `insurance_code`: 내부 허가정보 CSV에서 보험코드로 찾음. `atc_code`는 `null`이고 식약처 조회를 하지 않음
- `name_lookup`: 내부 허가정보 CSV에서 약 이름으로 찾음. `atc_code`는 `null`이고 식약처 조회를 하지 않음

약국마다 분류 낱말이 달라 같은 약도 처방전(`mfds_atc`)과 약봉투(`pharmacy_bag`)의 `label`이 다를 수 있습니다.

**`name_review` 판정** (`app/services/ocr_snapshot.name_review`)

| 경우 | 결과 |
| --- | --- |
| 자동 보정 + 보험코드 품목과 보정된 이름이 같은 제품(품목·함량·제형) | `notice` / `code_confirmed` |
| 자동 보정 + 보험코드 품목과 다른 제품 | `required` / `code_conflict` |
| 자동 보정 + 믿을 수 있는 보험코드 없음, 상표·함량 숫자가 그대로이고 다시 보정해도 같은 이름이며 허가정보의 공식 제품 하나로 정해짐 | `notice` / `product_confirmed` |
| 자동 보정 + 위 조건을 못 채움 (상표가 같다는 것만으로는 `notice`가 되지 않음) | `required` / `name_only` |
| 보정 없음 + 보험코드 품목과 이름이 허가정보에서 서로 다른 제품 | `required` / `code_conflict` |
| 그 밖 | `none` / `null` |

- 믿을 수 있는 보험코드가 없는 경우: 약봉투, 코드 없음, 허가정보에 없는 코드, 스냅숏 `field_confidence.insurance_code`가 0.8 미만이거나 항목별 신뢰도는 있는데 코드 신뢰도가 없는 경우. 항목별 신뢰도가 없는 예전 데이터는 코드를 그대로 봅니다.
- `required`인 약은 7번 확정에서 `name_checked: true`가 있어야 합니다.

**`low_fields` 판정** (`app/services/ocr_snapshot.field_checks`)

- 대상 칸: `name`·`dose_per_time`·`unit`·`daily_count`·`max_daily_count`·`total_days`·`usage`
- 그 칸의 신뢰도가 0.8 미만이거나, 값은 읽었는데 신뢰도가 없으면 넣습니다(정확히 0.8은 정상).
- 약봉투는 같은 약의 영수증 숫자와 다르면 1회 양·횟수·일수 칸을 0.79 이하로 낮춥니다. 글자가 흐린 것이 아니라 두 표가 다르다는 뜻입니다.
- 약봉투 1회 양을 일부만 읽었거나(`1/2정`) 번호와 구분하기 어려우면(`1. 2정`) 값은 그대로 두고 `dose_per_time` 칸의 신뢰도만 0.79 이하로 낮춥니다.
- 빼는 칸: 읽지 못한 칸(값 없음), 보호자가 고친 칸, 자동 보정한 이름(`name_review`가 맡음), 짐작한 단위, 신뢰도가 없는 용법(약봉투 체크 칸 글자로만 만든 용법).
- 화면은 `low_fields`가 `null`일 때만 예전처럼 `low_confidence`로 약 한 줄에 경고합니다.

### 5. `POST /prescriptions` 처방전 등록 + OCR

`multipart/form-data`

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `child_id` | O | 내 자녀 ID |
| `source_type` | O | `PRESCRIPTION`(처방전) 또는 `PILL_BAG`(약봉투) |
| `image` | O | jpg·png·pdf, 10MB 이하. PDF는 첫 장만 JPG로 바꿔 읽고 저장한다 (배포 nginx 설정은 13절 11번) |
| `diagnosis_user_input` | | 병명. 200자에서 자름. 비어 있거나 '모름'·'없음'·'잘 모르겠어요' 같은 말이면 `null`(병명 모름) |
| `symptom_notes` | | 증상·특이사항 |
| `symptoms` | | 증상 버튼 값. 같은 이름으로 여러 번 보냄(`symptoms=열&symptoms=구토`). `열`·`기침`·`콧물·코막힘`·`설사`·`구토`·`발진`·`귀 아픔`·`변비`만 받고 나머지는 버림. 응답 `symptoms`는 이 순서의 목록(없으면 `[]`) |

처리 순서:
1. `child_id`가 내 자녀인지 확인 → 아니면 `404`
2. 원본 파일이 비어 있거나 10MB를 넘으면 `422`. `Content-Type`은 `image/jpeg`·`image/png`·`application/pdf`만 허용하고, PDF가 `%PDF-`로 시작하지 않으면 형식 오류로 `422`
3. PDF면 입력 폼을 포함한 첫 장만 JPG로 변환(긴 변 최대 2000px, 최대 300dpi, 품질 90). 암호가 필요하거나 페이지가 없거나 열 수 없으면 저장·OCR 전에 `422`
4. 사진 저장 (키 `prescriptions/{child_id}/{무작위값}.jpg|png`, 저장소는 `STORAGE_BACKEND`로 `local` 또는 `s3`). PDF 원본은 저장하지 않고, `image_url`은 변환한 JPG를 가리킵니다.
5. `run_ocr()` 호출 (11절). OCR이 사진 형식을 읽지 못하면 사진을 지우고 `422`, 그 밖의 OCR 오류는 사진을 지우고 `502`
6. `judge_ocr_confidence()`로 신뢰도 판정. `RETAKE`면 처방을 저장하지 않고 사진을 지운 뒤 `422` + `code`
7. 통과하면 `prescription`(`status = OCR_DONE`)과 `medication` 행을 한 트랜잭션으로 저장. OCR 결과 약 dict는 `ocr_value_snapshot`에 그대로 저장(원문·마스킹 원문은 없음). 저장이 실패하면 사진을 지움
8. `201` 응답

| 가장 낮은 약 `confidence` | `ocr_confidence.level` | 처리 |
| --- | --- | --- |
| 0.8 이상 | `OK` | 저장 → S-04 |
| 0.6 이상 ~ 0.8 미만 | `REVIEW` | 저장 → S-04에서 `low_confidence`·`low_fields`로 강조 |
| 0.6 미만 또는 약 0개 | `RETAKE` | 저장 안 함 → `422 {"detail": ..., "code": "OCR_LOW_CONFIDENCE"}` → 다시 찍기 모달 |

신뢰도가 없는(`null`) 약은 판정에서 뺍니다. 모든 약이 `null`이면 `REVIEW`입니다.

```json
// 응답 201: 6번 형식 + ocr_confidence
{
  "prescription_id": 12, "child_id": 3, "source_type": "PRESCRIPTION", "status": "OCR_DONE",
  "prescription_date": "2026-11-19", "hospital_name": "행복소아과의원", "diagnosis_extracted": "J06",
  "diagnosis_codes": [ { "code": "J06", "easy_name": "감기(급성 상기도 감염)", "official_name": "다발성 및 상세불명 부위의 급성 상기도감염", "official_name_code": "J06", "known": true } ],
  "diagnosis_user_input": null, "symptom_notes": null,
  "image_url": "https://...", "has_guide": false, "created_at": "2026-11-20T10:30:00+09:00",
  "ocr_confidence": { "level": "REVIEW", "min_confidence": 0.78, "low_confidence_count": 1 },
  "medications": [ { "...": "약 항목 형식", "efficacy": null } ]
}
```

- `ocr_confidence.min_confidence`는 모든 약의 신뢰도가 `null`이면 `null`입니다.
- OCR 결과 내용은 서버 로그에 남기지 않습니다.
- 에러: `400` 필수값 누락, `401`, `403` 동의 없음(4절 '자녀 동의'), `404` `"자녀 정보를 찾을 수 없어요."`, `422` 파일 형식·용량 오류, PDF 열기 실패, 신뢰도 부족(`code: OCR_LOW_CONFIDENCE`), `502` OCR 실패

### 21. `POST /prescriptions/{prescription_id}/pill-bag` 처방전에 약봉투 더하기

처방 1건에는 **처방전 최대 1장 + 약봉투 최대 1장**을 올릴 수 있습니다. 처방전으로 등록(5번)한 처방의 확인 화면(S-04)에서 같은 처방으로 받은 약봉투를 한 장 더합니다.

```
// 요청: multipart/form-data
image: (파일, jpg·png·pdf, 10MB 이하)
```

```json
// 응답 200
{
  "prescription": { "...": "6번 처방전 상세 형식 (pill_bag_attached: true)" },
  "dispensed_date": "2026-11-19",
  "matched": [
    { "medication_id": 41, "name": "세토펜현탁액", "filled": ["max_daily_count"], "mismatched": [] },
    { "medication_id": 42, "name": "부루펜시럽", "filled": [], "mismatched": ["dose_per_time"] }
  ],
  "unmatched_bag_names": [],
  "needs_check": [
    { "medication_id": 43, "name": "클래리시드건조사립125mg", "bag_name": "클래리시드건조시럽" }
  ],
  "notes": []
}
```

- 처방전으로 올린, 확인 전(`OCR_DONE`) 처방에만 한 번 더할 수 있습니다.
- 추가한 약봉투는 5번과 같은 파일 검사를 거칩니다. PDF는 첫 장만 JPG로 바꿔 읽습니다. 약봉투 원본과 변환한 JPG는 모두 저장하지 않으며, 처방전의 `image_url`은 유지합니다.
- 약봉투 약을 처방전 약과 **확실히 같은 약일 때만** 짝짓습니다. 이름이 같거나, 두 이름이 같은 식약처 허가 품목이거나, 함량만 빠진 경우입니다. 함량이 둘 다 있는데 다르거나 제형이 다르면 다른 약입니다. 1회 양·일수는 같은 약 후보 사이의 순서만 정합니다. 확실한 짝이 하나도 없으면 422입니다.
- 짝이 된 약에 하는 일 (약 줄의 `ocr_value_snapshot`에 더함, DB 칸 추가 없음):
  - 약국이 인쇄한 분류·효능·성상·주의·보관(`pharmacy_info`)을 붙입니다. 가이드는 약봉투로 올린 처방과 똑같이 이것을 약국 안내로 씁니다.
  - 처방전에서 **비어 있던 칸만** 약봉투 값으로 채웁니다(`filled`): `dose_per_time`·`daily_count`·`total_days`·`max_daily_count`·`usage`. 단위(`unit`)는 처방전에서 비었거나 짐작한 경우에만 약봉투 단위 칸에서 읽은 값으로 채웁니다. 처방전에서 직접 읽은 단위는 바꾸지 않고, 약봉투와 다르면 아래처럼 `mismatched`로 알려 줍니다.
  - 처방전과 약봉투 값이 둘 다 있는데 다르면 **바꾸지 않고** `mismatched`로 알려 줍니다(`dose_per_time`·`unit`·`daily_count`·`total_days`·`as_needed`).
- 약 항목(5·6번 `medications[]`)에 `pill_bag_checked`(약봉투와 맞춰 봤는지), `pill_bag_filled`, `pill_bag_mismatches`가 붙습니다. 다른 칸은 지금 값으로 다시 계산하므로 보호자가 약봉투 값으로 고치면 사라집니다.
- 확정한 값이 약봉투와 계속 다르면 8번 가이드에서 그 약의 약사 확인을 켜고(`처방전과 약봉투의 1회 용량이 달라요` 같은 이유), 생성 근거에 두 문서와 교차 확인 결과를 적습니다.
- `needs_check`: OCR 오독일 수도 있는 짝(한 글자만 다름, 앞 5글자 이상이 같음). 같은 상표의 다른 제품(`아모크라네오`↔`아모크라듀오`, `클래리시드정`↔`클래리시드엑스엘정`)과 글자로 구분할 수 없어 **값·약국 안내를 채우지 않고** 알려만 줍니다. S-04에서 '같은 약인지 확인해 주세요'로 보입니다.
- `unmatched_bag_names`: 약봉투에는 있는데 처방전에서 찾지 못한 약. 추가하지 않고 알려만 줍니다(보호자가 S-04에서 직접 추가).
- `notes`: 조제일이 처방일보다 앞서거나 7일 넘게 뒤면 같은 처방인지 확인하라는 안내.
- 에러
  - `404`: 없거나 내 처방전이 아님
  - `409`: 약봉투로 올린 처방, 확인을 마친 처방, 약봉투를 이미 더한 처방
  - `422`: 파일 형식·용량 오류, PDF 열기 실패, 흐려서 다시 찍기(`code: "OCR_LOW_CONFIDENCE"`), 약봉투 약을 처방전에서 하나도 찾지 못함(아무것도 바꾸지 않음)
  - `502`: OCR 실패·시간 초과

### 6. `GET /prescriptions/{prescription_id}` 처방전 상세

```json
// 응답 200
{
  "prescription_id": 12,
  "child_id": 3,
  "source_type": "PRESCRIPTION",
  "status": "OCR_DONE",
  "prescription_date": "2026-11-19",
  "hospital_name": "행복소아과의원",
  "diagnosis_extracted": "J06",
  "diagnosis_codes": [
    { "code": "J06", "easy_name": "감기(급성 상기도 감염)", "official_name": "다발성 및 상세불명 부위의 급성 상기도감염", "official_name_code": "J06", "known": true }
  ],
  "diagnosis_user_input": null,
  "symptom_notes": null,
  "image_url": "https://...(S3면 presigned URL, 10분 유효)",
  "has_guide": false,
  "created_at": "2026-11-20T10:30:00+09:00",
  "medications": [ { "...": "약 항목 형식" } ],
  "pill_bag_attached": false,
  "pill_bag_dispensed_date": null
}
```

- 약은 `medication_id` 순서입니다.
- `pill_bag_attached`: 21번으로 약봉투를 더했으면 `true`, `pill_bag_dispensed_date`는 그 약봉투의 조제일(못 읽었으면 `null`).
- `diagnosis_extracted`는 처방전의 질병분류기호(여러 개면 쉼표로 이음)이며 **참고용**입니다. 기호 그대로를 병명으로 보여 주지 않습니다.
- `diagnosis_codes`: `diagnosis_extracted`의 기호마다 병명입니다. 처음 나온 순서이고 같은 기호는 한 번만 나옵니다. 기호가 없으면(약봉투로 올린 처방 포함) `[]`입니다. 5·7번 응답에도 같은 칸이 있습니다.
  - `code`: 다듬은 기호(대문자, 영문·숫자만)
  - `easy_name`: 보호자용 쉬운 병명. 확인 화면 병명 칸(`diagnosis_user_input`)은 처방 올리기에서 적은 병명(확정한 처방은 확정한 병명)만 채우고, 기호의 병명은 **참고**로만 보여 줍니다(2026-12-21부터 미리 채우지 않음). 보호자가 '맞아요'를 고르면 그때 이 병명을 칸에 넣고, '달라요'나 '병명을 잘 모르겠어요'를 고르면 넣지 않습니다. 모르면 `null`이고 아래 `official_name`을 씁니다.
  - `official_name`: 공식 병명(건강보험심사평가원 상병마스터 대표 병명). 확인 화면은 쉬운 병명이 없는 기호일 때 확인 질문('처방전에 적힌 병(…)이 이번 처방과 맞나요?')에 쓰고, 병명 칸을 미리 채우지는 않습니다. 화면에 보여 줄 때는 아래 출처를 함께 적습니다. 코드표에 없는 기호도 위 기호로 찾으면 줍니다(예: `S8000` → `S800` 무릎의 타박상).
  - `official_name_code`: 공식 병명을 가져온 기호. 코드표에 그대로 있으면 `code`와 같습니다. **`code`와 다르면 위 분류의 이름**이라 정확한 병명이 아니니, 보여 줄 때는 "S800(위 분류) 무릎의 타박상"처럼 밝혀 주세요. 공식 병명이 없으면 `null`.
  - `known`: `true` 코드표에 있는 기호 / `false` 코드표에 없음(OCR 오독일 수 있음) / `null` 서버가 코드표를 읽지 못해 알 수 없음
  - 출처: 건강보험심사평가원 상병마스터(공공데이터포털, 공공누리 제1유형). 쉬운 병명은 PillyMate가 붙인 이름입니다(`app/data/kcd_easy_names.json`).
- `symptoms`: 보호자가 고른 증상 버튼 값 목록(위 5번 순서). 없으면 `[]`. 5·7번 응답에도 같은 칸이 있습니다. 증상으로 병명을 짐작하지 않습니다.
- `diagnosis_codes_checked`: 보호자가 7번 확정 때 기호가 맞다고('맞아요') 골랐으면 `true`. '달라요'를 골랐거나, 확정 전이거나, 기호가 없으면 `false`. 5·7번 응답에도 같은 칸이 있습니다.
- `image_url`은 아래를 모두 만족할 때만 주고, 아니면 `null`입니다.
  - 상태가 `OCR_DONE` (확정하면 원본 사진을 지우므로)
  - `created_at`으로부터 7일이 지나지 않음
  - 저장소 키가 남아 있음
- 로컬 저장소(`STORAGE_BACKEND=local`)에서는 `image_url`이 서명 없는 `file://` 주소입니다.
- `image_url`이 `null`이어도 확정(7번)과 가이드 생성(8번)은 그대로 진행됩니다.
- 약효(`efficacy`): 약봉투에 인쇄된 분류가 있으면 그것을 쓰고, 나머지 약은 식약처 허가정보로 찾습니다. 조회가 실패하면 `null`이고 응답은 그대로 나갑니다.
- 환자 성명·주민등록번호는 응답에 없습니다.
- 에러: `401`, `404`

### 7. `PUT /prescriptions/{prescription_id}/confirm` 처방 확정

보호자가 고친 최종 약 목록과 병명을 통째로 보냅니다. 서버는 기존 약 목록을 이 내용으로 바꾸고 `status = CONFIRMED`로 바꿉니다.

```json
// 요청
{
  "prescription_date": "2026-11-19",
  "hospital_name": "행복소아과의원",
  "diagnosis_user_input": "목감기, 접촉성 피부염",
  "diagnosis_codes_checked": true,
  "symptom_notes": "밤에 기침이 심함",
  "symptoms": ["기침", "콧물·코막힘"],
  "medications": [
    { "medication_id": 41, "name": "타이레놀현탁액", "dose_per_time": 5.0, "unit": "mL",
      "daily_count": null, "total_days": 3, "as_needed": true, "max_daily_count": 4,
      "usage": "열날 때", "route": "ORAL", "dosage_form": "SYRUP",
      "item_seq": null, "name_checked": false },
    { "medication_id": null, "name": "리도멕스크림", "dose_per_time": null, "unit": null,
      "daily_count": 2, "total_days": 7, "as_needed": false, "max_daily_count": null,
      "usage": "하루 2번 바르기", "route": "EXTERNAL", "dosage_form": "CREAM",
      "item_seq": "199700123", "name_checked": false }
  ]
}
```

**처방 필드**

| 필드 | 규칙 |
| --- | --- |
| `diagnosis_user_input` | 선택, 200자 이하. 없거나 공백이거나 '모름'·'없음'·'잘 모르겠어요' 같은 말이면 병명 모름(`null`)으로 저장하고 확정합니다(2026-12-21까지는 필수였음). 병명이 없으면 가이드는 질환별 생활 안내 없이 복약 안내·공통 안내·위험 신호로 만듭니다(`lifeScope`) |
| `diagnosis_codes_checked` | 처방에 질병분류기호(`diagnosis_codes`)가 있으면 **필수**: 보호자가 이번 처방과 맞다고('맞아요') 골랐으면 `true`, 다르다고('달라요') 골랐으면 `false`. 비우면 `422` `"처방전에 적힌 병이 이번 처방과 맞는지 골라 주세요."`. 기호가 없으면 비워도 됩니다. **`true`일 때만** 가이드(질환군·병마다 다른 위험 신호·질병관리청 원문·덧붙임 질문)와 챗봇 원문 검색이 기호를 씁니다. `false`면 `diagnosis_user_input` 병명만 씁니다. 기호가 없는 처방은 `true`를 보내도 `false`로 저장합니다 |
| `prescription_date` | `null`이면 기존 값을 그대로 둠 |
| `hospital_name` | 100자 이하. `null`이나 빈 문자열이면 기존 값을 그대로 둠 |
| `symptom_notes` | `null`이면 기존 값을 그대로 둠 |
| `symptoms` | 증상 버튼 값 목록. `null`이면 등록 때 값을 그대로 두고, `[]`이면 지움. 버튼에 없는 값은 버림 |
| `medications` | 1개 이상. 비어 있거나 없으면 `422` |

**약 필드**

| 필드 | 규칙 |
| --- | --- |
| `medication_id` | OCR로 만들어진 약이면 그 ID, 새로 넣은 약이면 `null`. 이 처방의 약이 아니거나 같은 ID가 두 번 오면 `422` |
| `name` | 필수, 100자 이하 |
| `route`, `dosage_form` | 필수 (값은 약 항목 형식과 같음) |
| `dose_per_time` | 0보다 큼, 소수 둘째 자리까지. 실제 처방전은 둘째 자리 이하로 적으므로 확정 값은 둘째 자리로 맞춤(FE가 반올림해 보냄). OCR이 읽은 원래 값(가상 처방전은 `0.3333`처럼 넷째 자리까지)은 `ocr_value_snapshot`에 그대로 남음. 이런 약은 고치지 않아도 `is_user_edited`가 `true`가 될 수 있음(화면에 쓰지 않음) |
| `unit` | `mL`·`포`·`정`·`캡슐`·`g`·`방울`·`개` |
| `daily_count` | 1~24. `as_needed: true`이면 `null`이어야 함(값이 있으면 `422`) |
| `total_days` | 1~365 |
| `as_needed` | 기본 `false` |
| `max_daily_count` | 1~24 |
| `usage` | 100자 이하 |
| `item_seq` | S-04 약 검색(19번)에서 고른 제품의 품목기준코드(20자 이하). 안 골랐으면 `null`. 허가정보에 없는 값이면 `422`. 성분(`ingredient`)은 서버가 이 코드로 찾아 저장 |
| `name_checked` | 기본 `false`, DB에 저장하지 않음. 아래 "이름 확인" 참고 |

`dose_per_time`·`unit`·`daily_count`·`total_days`·`max_daily_count`·`usage`는 비워도 확정할 수 있습니다(11절 폴백 기준).

**이름 확인 (`name_checked`)**

- 상태가 `OCR_DONE`일 때, 6번 응답의 `name_review`가 `required`인 약은 보호자가 S-04에서 두 이름 중 하나를 고르거나, 그대로 맞다고 확인하거나, 직접 고친 뒤 `name_checked: true`로 보내야 합니다.
- 하나라도 `false`면 `422` `"약 이름을 확인해 주세요: {이름, …}"`이고 아무것도 저장하지 않습니다.
- 확인 대상인지는 서버에 저장된 OCR 값으로 다시 계산합니다. `notice`·`none` 약, 새로 넣은 약, 이미 `CONFIRMED`인 처방의 재확정은 보지 않습니다.

**검사 순서** (먼저 걸린 에러 하나만 돌려줌)

1. 내 처방인지 → `404`
2. 가이드가 이미 있거나 `GUIDE_DONE`이면 → `409`
3. 약 목록이 비었으면 → `422`
4. `as_needed: true`인데 `daily_count`가 있으면 → `422`
5. 약 필수 필드 누락 → `400` `"필수 항목을 입력해 주세요: medications[0].route"` (병명은 필수가 아님)
6. 이 처방에 없는 `medication_id`, 중복 ID → `422`
7. 허가정보에 없는 `item_seq` → `422`
8. 이름 확인이 안 된 약 → `422`
9. 질병분류기호가 있는데 `diagnosis_codes_checked`를 비움 → `422`

**저장**

- 처방 필드 변경, 약 수정·추가, 빠진 약 삭제, 상태 변경을 한 트랜잭션으로 처리합니다. 빠진 약의 복약 알림·복약 기록도 함께 지워집니다.
- `is_user_edited`는 확정할 때마다 `ocr_value_snapshot`(최초 OCR 값)과 비교해 다시 계산합니다. OCR 값으로 되돌리면 `false`로 돌아갑니다.
- `ocr_value_snapshot`과 DB의 `insurance_code`는 바꾸지 않습니다(최초 OCR 값).
- 약 정보·약효 조회에 쓰는 보험코드: 자동 보정했거나 이름을 바꾼 약은 지금 이름과 보험코드가 허가정보에서 같은 제품(품목·함량)일 때만 씁니다. 손대지 않은 약은 코드와 이름이 서로 다른 제품으로 확인될 때만 쓰지 않습니다. 성분이 같다는 것만으로 같은 약으로 보지 않습니다.
- 저장이 끝나면 원본 사진을 지웁니다. 삭제가 실패해도 확정은 성공이고, 키가 남아 다시 확정·가이드 생성·자동 정리 때 다시 지웁니다.

**응답 200**

6번과 같은 처방 필드에 `status: "CONFIRMED"`, `image_url: null`, `has_guide: false`이고, 약 항목은 아래 형식입니다. **6번 약 항목 형식과 다릅니다** (13절).

```json
{
  "medication_id": 41, "name": "타이레놀현탁액", "insurance_code": "648500030",
  "dose_per_time": 5.0, "unit": "mL", "daily_count": null, "total_days": 3,
  "as_needed": true, "max_daily_count": 4, "usage": "열날 때",
  "route": "ORAL", "dosage_form": "SYRUP", "confidence": 0.93, "is_user_edited": true,
  "item_seq": null, "ingredient": null,
  "efficacy": { "label": "해열진통제", "atc_code": null, "source": "insurance_code" },
  "slots": []
}
```

- `low_confidence`·`ocr_corrected_name`·`name_before_correction`·`name_review`·`name_review_reason`·`low_fields`·`unit_inferred`가 없습니다.
- `item_seq`·`ingredient`는 6번 상세에도 같은 값이 있습니다(#246).
- `slots`는 6번과 같습니다. 확정한 값으로 다시 정하므로 화면은 확정 직후 이 값으로 복약 일정을 만듭니다.
- `efficacy`는 6번 상세와 같은 값입니다(`{label, atc_code, source}`, 찾는 순서: 약봉투 인쇄 분류 → 내부 허가정보 CSV → 식약처 API). 복약 돌보미 화면의 약효 딱지도 같은 값입니다.
- 에러: `400` 약 필수 필드 누락, `401`, `404`, `409` 가이드를 만든 처방, `422` 약 목록 비어 있음·값 규칙 위반·다른 처방의 `medication_id`·없는 `item_seq`·이름 미확인·질병분류기호 확인 안 함

### 7-1. `PUT /prescriptions/{prescription_id}/diagnosis` 병명·증상 고치기

확정한 처방(`CONFIRMED`·`GUIDE_DONE`)의 병명·기호 확인·증상만 바꿉니다. 처방을 새로 만들지 않고, 약·복용 일정·복약 알림·복약 기록은 바꾸지 않습니다. 주보호자만 쓸 수 있습니다(부보호자는 `404`).

```json
// 요청 (모든 칸 선택)
{ "diagnosis_user_input": "중이염", "diagnosis_codes_checked": false, "symptoms": ["귀 아픔"] }
// 응답 200
{ "prescription": { "...": "6번 처방 상세와 같음" }, "guide": { "...": "8번 응답과 같음. 가이드가 없던 처방은 null" } }
```

| 필드 | 규칙 |
| --- | --- |
| `diagnosis_user_input` | **필수 키**. 병명을 지우려면 `null`(또는 빈칸·'모름'·'잘 모르겠어요')을 명시하면 병명 모름(`null`)으로 저장. 키가 없으면 `400` `"필수 항목을 입력해 주세요: diagnosis_user_input"`이고 아무것도 바꾸지 않음 |
| `diagnosis_codes_checked` | 기호가 있는 처방에서만 씀. `null`이면 지금 값을 그대로 둠 |
| `symptoms` | `null`이면 지금 값을 그대로 두고, `[]`이면 지움. 버튼에 없는 값은 버림 |

- 가이드가 이미 있으면 새 병명으로 **바로 다시 만들어** 같은 가이드(`guide_id` 그대로)를 고쳐 씁니다(LLM 1회). 이전 병명의 가이드가 남지 않습니다. 병명 저장과 가이드 저장은 한 트랜잭션입니다.
- 정리한 병명·질병분류기호 확인·증상이 지금 값과 모두 같으면 저장하지 않고 가이드도 다시 만들지 않습니다(LLM 0회). 지금 처방과 가이드(없으면 `null`)를 그대로 200으로 돌려줍니다.
- LLM이 실패하면 새 병명으로 만든 기본 가이드(`status: "fallback"`)를 저장합니다. 화면의 '가이드 다시 만들기'(8번)로 다시 시도합니다.
- 가이드를 만드는 중 예상 못 한 오류가 나면 병명도 바꾸지 않고 `502` `"가이드를 만들지 못했어요. 다시 시도해 주세요."`.
- 금기·용량·약사 확인 같은 안전 문장은 LLM이 아니라 약 정보로 다시 붙이므로 새 가이드에도 그대로 있습니다. 챗봇은 다음 질문부터 새 병명·증상을 씁니다.
- 표에 없는 키(예: `diagnosis`)는 받지 않습니다(`422` `extra_forbidden`). 키를 잘못 써서 기존 병명이 `null`로 지워지지 않게 하려는 것입니다.
- 에러: `400` `diagnosis_user_input` 키 없음, `401`, `404` 남의 처방·부보호자, `409` `"확정한 처방만 병명을 고칠 수 있어요. 처방 확인 화면에서 확정해 주세요."`, `422` 200자 초과·모르는 키, `502`

### 10. `GET /children/{child_id}/prescriptions` 처방전 목록

최신 등록순(`created_at` 내림차순)으로 돌려줍니다. 없으면 `[]`.

```json
// 응답 200
[
  { "prescription_id": 12, "source_type": "PRESCRIPTION", "status": "GUIDE_DONE", "prescription_date": "2026-11-19",
    "diagnosis_user_input": "목감기, 접촉성 피부염", "hospital_name": "행복소아과의원",
    "medication_count": 2, "created_at": "2026-11-20T10:30:00+09:00" }
]
```

에러: `401`, `404`

### 13. `DELETE /prescriptions/{prescription_id}` 처방 기록 삭제

성공하면 `204`. 상태와 관계없이 지울 수 있습니다. 약·가이드·복약 알림·복약 기록이 DB `ON DELETE CASCADE`로 함께 지워지고, 남아 있던 원본 사진도 지웁니다. 사진 삭제가 실패해도 처방 삭제는 성공입니다. 에러: `401`, `404`

### 건강기록 직접 남기기 (H1-H3, 12/21 추가)

처방전 없이 다녀온 진료(예방접종, 검진 등)를 보호자가 직접 적은 기록입니다(`health_record` 테이블). 처방전으로 만든 건강기록은 처방(10·6번)에서 화면이 만들고, 여기에는 직접 적은 기록만 둡니다. 약은 이름만 남기고 복약 일정·알림은 만들지 않습니다.

- 권한: H1 보기는 주보호자·부보호자, H2 남기기·H3 지우기는 주보호자만. 부보호자나 남의 아이·기록은 `404`.
- 아이를 지우면(12번) 함께 지워지고(CASCADE), 건강정보 동의를 철회하면(C2) 바로 지웁니다.

**H1 `GET /children/{child_id}/health-records`** — 다녀온 날 최근 것부터(같은 날이면 나중에 남긴 것부터).

```json
// 응답 200
[
  { "health_record_id": 3, "child_id": 1, "visit_date": "2026-12-20", "hospital": "튼튼소아청소년과",
    "title": "예방접종", "medication_names": ["타이레놀현탁액"], "note": "열 38.5도",
    "created_at": "2026-12-20T10:12:00+09:00" }
]
```

**H2 `POST /children/{child_id}/health-records`** — `201`, H1 형식의 한 건.

```json
// 요청
{ "visit_date": "2026-12-20", "hospital": "튼튼소아청소년과", "title": "예방접종",
  "medication_names": ["타이레놀현탁액"], "note": "열 38.5도" }
```

- `hospital`·`title`은 꼭 적습니다(앞뒤 공백은 지우고 1-100자). `medication_names`는 선택, 20개까지, 같은 이름은 한 번만 남깁니다. `note`는 선택, 500자까지.
- 에러: `401`, `403` 처방 등록(5번)과 같은 동의 조건을 마치지 않음, `404`, `422` 빈 값·길이 초과·`"다녀온 날은 오늘이거나 지난 날이어야 해요."` (오늘 KST보다 뒤)

**H3 `DELETE /health-records/{health_record_id}`** — `204`. 에러: `401`, `404`

## 6. 가이드

### 8. `POST /prescriptions/{prescription_id}/guide` 가이드 생성

요청 본문 없음. 서버가 DB에서 자녀 정보·확정 처방을 읽어 가이드 모듈에 넘기고, 결과를 화면 형식으로 바꿔 저장한 뒤 돌려줍니다. 보통 20초 안팎, 최대 60초.

```json
// 응답 201 (새로 만듦, 기본 가이드를 다시 만듦) / 200 (저장된 가이드를 그대로 돌려줌)
{
  "guide_id": 7,
  "prescription_id": 12,
  "created_at": "2026-11-20T10:31:00+09:00",
  "guide_content": { "...": "아래 guide_content 형식" }
}
```

처리 순서:
1. 내 처방인지 → `404`
2. 이미 정상 가이드(`status: "ok"`)가 있으면 새로 만들지 않고 `200`으로 돌려줌. 저장된 것이 기본 가이드(`status: "fallback"`)면 다시 만듦. 같은 처방을 동시에 요청하면 한 요청만 만들고 나머지는 끝나기를 기다렸다가 저장된 가이드를 `200`으로 받음(만든 요청이 실패해 저장된 것이 없으면 `502`)
3. 가이드가 없고 상태가 `CONFIRMED`가 아니면 `409` `"처방을 먼저 확정해 주세요."`
4. 남아 있는 원본 사진을 지움 (실패해도 계속)
5. 가이드 모듈 `generate_guide()`를 별도 스레드에서 호출, 60초 제한
6. 가이드 저장과 `status = GUIDE_DONE` 변경을 한 트랜잭션으로 처리. 기본 가이드를 다시 만든 경우에는 같은 가이드(`guide_id` 그대로)의 내용만 바꿈
7. `201` 응답. 다시 만들었는데 또 기본 가이드면 저장된 것을 바꾸지 않고 `200`으로 돌려줌

- LLM이 실패해도 모듈이 기본 가이드(`status: "fallback"`)를 만들어 대개 성공합니다. 모듈 자체가 실패하거나 60초를 넘기면, 저장된 가이드가 있을 때는 그것을 `200`으로 돌려주고, 없으면 상태는 `CONFIRMED` 그대로이고 `502` `"가이드를 만들지 못했어요. 다시 시도해 주세요."`입니다. FE는 같은 API를 다시 부르면 됩니다.
- 같은 처방에 요청이 동시에 두 번 오면 `guide.prescription_id` UNIQUE 제약으로 하나만 저장되고, 저장에 실패한 쪽은 먼저 저장된 가이드를 `200`으로 받습니다. 단, 먼저 저장된 것이 기본 가이드이고 늦게 온 것이 정상 가이드면 정상 가이드로 바꾸고 `201`입니다. 정상 가이드는 늦게 온 응답으로 바뀌지 않습니다.
- 만드는 동안 7-1번으로 병명·기호 확인·증상이 바뀌면 이전 병명으로 만든 가이드를 저장하지 않습니다. 처음 만드는 가이드면 `409` `"가이드를 만드는 동안 병명이 바뀌었어요. 가이드를 다시 만들어 주세요."`, 기본 가이드를 다시 만들던 중이면 저장된 가이드(7-1번이 새 병명으로 만든 것)를 `200`으로 돌려줍니다.
- 에러: `401`, `404`, `409` 확정 전 처방·만드는 동안 병명이 바뀜, `502`

### 9. `GET /prescriptions/{prescription_id}/guide` 가이드 조회

응답 `200`은 8번과 같은 형식입니다. 예전 화면 형식으로 저장된 가이드는 `detail`로 지금 형식(`fe-12`)을 다시 만들어 돌려줍니다(LLM을 다시 부르지 않고 DB도 바꾸지 않음).

에러: `401`, `404` 처방전 없음 또는 `"아직 만든 가이드가 없어요."`

### 20. `GET /prescriptions/{prescription_id}/medication-request` 투약의뢰서 칸 채우기

어린이집·유치원 투약의뢰서(REQ-MED-005)에 적을 값을 확정한 처방으로 채워 돌려줍니다. LLM을 쓰지 않고, 이 API는 의뢰서를 저장하지 않습니다(PDF·이미지는 화면이 만들고, 저장해서 링크로 보내는 것은 4절 R1-R7). 가이드가 있든 없든 매번 처방 값으로 계산합니다.

- 쿼리: `request_date` (선택, `YYYY-MM-DD`). 의뢰하는 날이며 없으면 오늘(KST). 아이 나이를 이 날로 계산합니다.

```json
// 응답 200
{
  "prescription_id": 12, "suggested": true, "request_date": "2026-12-08",
  "child": { "name": "하윤", "age_text": "3세 6개월", "daycare_name": "해님어린이집", "daycare_class": "햇살반" },
  "guardian": { "name": "김보호", "phone_number": "01012345678" },
  "hospital_name": "해솔소아청소년과의원", "prescription_date": "2026-12-08",
  "symptoms": "기침, 콧물", "diagnosis": "감기",
  "period": { "start": "2026-12-08", "end": "2026-12-10" },
  "medications": [
    { "medication_id": 31, "name": "뮤코펙트시럽", "form_label": "물약", "dose_text": "4mL",
      "times": ["아침", "점심", "저녁"], "usage": "1일 3회 식후 30분", "as_needed": false,
      "max_daily_count": null, "storage": null, "end_date": "2026-12-10", "at_daycare": true }
  ]
}
```

| 필드 | 규칙 |
| --- | --- |
| `daycare_name`, `daycare_class` | 이 아이가 마지막으로 보낸 투약의뢰서의 어린이집·반 이름. 처음이면 `null` (아이 정보에는 저장하지 않음) |
| `times` | 8절 먹는 때 규칙과 같습니다(용법의 시간대 낱말 → 없으면 하루 횟수). 필요할 때 먹는 약은 `[]` |
| `at_daycare` | `times`에 점심이 있으면 `true`(원에서 먹일 약으로 미리 고름). 필요할 때 먹는 약은 `false`(보호자가 고름) |
| `suggested` | 만 7세 미만이고 `at_daycare`인 약이 1개 이상이면 `true`. 화면은 이때 가이드에 '투약의뢰서 만들기'를 보여 줍니다 |
| `dose_text` | 확정한 1회 양·단위 그대로. 크림·연고·로션은 `"적당량"`. 1회 양이 없으면 `null`(보호자가 적음) |
| `form_label` | 물약·가루약·알약·캡슐·연고·크림·로션·안약·귀약·코 스프레이·흡입약·좌약·건조시럽. 모르면 `null` |
| `storage` | 약봉투에 인쇄된 보관 → 용법에 인쇄된 보관(냉장보관 등). 없으면 `null`. 가이드(LLM)의 보관 문장은 쓰지 않습니다 |
| `period` | `start`는 처방일(없으면 의뢰일). `end`는 원에서 먹일 약(없으면 모든 약)의 마지막 날, 복용 기간이 없으면 `null` |

에러: `401`, `404` 없거나 남의 처방, `409` 확정 전 처방 (`"처방을 먼저 확정해 주세요."`), `422` 날짜 형식

### `guide_content` 형식 (`schema_version: "fe-12"`)

가이드 모듈 결과(v0.3)를 화면이 바로 읽는 형식으로 바꾼 것입니다(`app/services/guide/view.py`). 형식을 바꾸면 `schema_version`을 올립니다.

| 키 | 타입 | 내용 |
| --- | --- | --- |
| `schema_version` | 문자열 | `"fe-12"` (fe-4: `ageNotes`·`careAccess`·`careLinks` 추가, fe-5: `checklist`(오늘 체크리스트) 뺌, fe-6: 청소년 가이드 약 카드(`howTo`)도 본인 말투, 모양은 같음, fe-7: 약 카드 `sourceNote` 추가, fe-8: `medTipGroups` 추가, fe-9: `lifeScope` 추가, 병명 모름이면 `title`이 `null`, 위험 신호와 같은 말은 `life`에서 뺌, fe-10: `lifeContext`·`lifeObserve` 추가, fe-11: `lifeSafety` 추가, 질병관리청 원문의 진료·관찰 문장을 `life`에서 `lifeSafety`로 옮김, fe-12: `lifeContext`에 `written`·질병분류기호 추가) |
| `status` | 문자열 | `ok`(LLM 사용) · `fallback`(LLM 실패, 기본 가이드) |
| `title` | 문자열 또는 `null` | 병명(`diagnosis_user_input`). 병명 모름이면 `null`(예전에 '모름'으로 저장된 가이드도 `null`) |
| `lifeScope` | 문자열 | 생활 안내 범위. `disease` 질환 템플릿·질병관리청 병 문서 / `no_data` 병명은 있으나 맞는 검토 자료 없음 / `symptom` 병명 없이 고른 증상 중 질병관리청 증상 문서(열·변비)만 / `unknown` 병명·확인한 기호 모두 없음. 예전 가이드는 저장된 값으로 짐작(기본 가이드는 `no_data`라 하지 않음) |
| `summary` | 문자열 | 이번 처방 요약 |
| `schedule` | 목록 | 먹는 때별 약 `[{"slot": "아침", "items": [["세파클러", "4.2mL", "5일"], ...]}]`. 필요시 약은 넣지 않음 |
| `asNeeded` | 문자열 | 필요시 약 안내 한 줄. 없으면 `""` |
| `howTo` | 목록 | 약별 카드. 아래 표 |
| `life` | 문자열 목록 | 생활 관리 (집에서 돌보기 + 관리 포인트), 최대 8개. 약 이야기는 없음. `danger`와 같은 말은 뺌. 질병관리청 원문의 진료·관찰 문장은 `lifeSafety`에, `lifeObserve`로 보여 주는 관리 포인트는 그쪽에만 있음. 근거가 불확실하다고 원문이 말하는 돌봄과 회복 경과·입원 비율 설명은 넣지 않음 |
| `lifeContext` | 객체 또는 `null` | `lifeScope`가 `disease`가 아닐 때 생활 안내 위에 보이는 '지금 확인된 정보'. 아래 표. `disease`면 병명 없이 질병분류기호만 확인한 처방일 때만 있고 나머지는 `null` |
| `lifeObserve` | 객체 또는 `null` | '아이 상태 살펴보기' 카드 `{title, why, actions}`. 병명을 모르거나 자료가 없거나(`unknown`·`no_data`) 일반 생활 안내 칸이 비었을 때만. `why`는 보호자가 '열'을 고른 때만 있고 아니면 `null`. `actions`는 문자열 목록이고 `danger`와 같은 말은 뺌 |
| `lifeSafety` | 문자열 목록 | '진료가 필요할 때'. 질병관리청 원문의 진료·관찰 문장 그대로(LLM 선택과 상관없이 넣음). `life` 8개와 따로 세고 개수를 자르지 않음(문서당 최대 3개). `danger`와 같은 말은 뺌. 없으면 `[]` |
| `medTips` | 문자열 목록 | 이번 약과 함께 챙길 것 (약 계열·제형 팁) |
| `medTipGroups` | 객체 목록 `{label, medicines, items}` | `medTips`와 같은 문장을 약 계열·제형별로 묶은 것. `label`은 `항생제`·`해열제`·`시럽·물약`·`모든 약` 등(없으면 `null`), `medicines`는 해당하는 약 이름(예전 가이드는 `[]`) |
| `allergyNotice` | 문자열 | 알레르기가 입력된 아이의 약 카드 위 안내. 없으면 `""` |
| `danger` | 문자열 목록 | 병원에 가야 하는 신호. `"바로 응급실: …"`, `"진료 필요: …"` |
| `ageNotes` | 문자열 목록 | 아이 나이에 맞는 공통 주의(해열제 양은 몸무게 기준, 생후 12개월 전 꿀·수면 자세 등). `danger`와 같은 문장(생후 3개월 미만 38℃ 등)은 빼고 보냄. 해열제 몸무게 문장은 처방에 해열제(아세트아미노펜·이부프로펜·덱시부프로펜)가 있을 때만 붙음 |
| `careAccess` | 문자열 목록 | 밤·주말·공휴일 진료 경로 안내(달빛어린이병원·응급의료포털·119). 위험 신호 카드 아래에 보임. 예전 가이드는 `[]` |
| `careLinks` | 객체 목록 `{label, url}` | 진료 안내 밑 바깥 링크. 지금은 응급의료포털 E-Gen(`https://www.e-gen.or.kr/`) 1개(질병관리청 「소아 발열 대처법」이 안내하는 곳). 새 창으로 열고 앱은 위치를 받지 않음. 예전 가이드는 `[]` |
| `disclaimer` | 문자열 | "의료진의 진단·처방을 대신하지 않습니다" 안내 |
| `sources` | 목록 | 근거 `[{"id", "title", "url", "used_for"}]` |
| `detail` | 객체 | 가이드 모듈 원래 결과 전체 (챗봇·근거 화면용) |

**`lifeContext` 항목**

| 키 | 내용 |
| --- | --- |
| `known` | 확인된 정보 `[{"label": "나이", "value": "3세 7개월"}]`. `label`은 `나이`·`처방 약`·`병명`·`질병분류기호`(병명 없이 기호만 확인한 처방, 기호와 공식 병명)·`고른 증상` 중 있는 것만 |
| `unknown` | 확인되지 않은 것의 이름 목록 (`"병명"`, `"증상"`). 특이사항을 적었으면 `"증상"`은 넣지 않음. 없으면 `[]` |
| `written` | 보호자가 특이사항에 적은 글 그대로(`symptom_notes`). 확인된 정보가 아니며 이 글로 병명·증상을 판단하지 않음. 없으면 `null` |
| `symptoms` | 고른 증상마다 `{"symptom", "hasGuide", "hasDoc"}`. `hasGuide`: 그 증상의 질병관리청 문서 안내가 이 가이드에 들어갔는지(기본 가이드는 그 문서의 문장이 실제로 화면에 나갈 때만 `true`). `hasDoc`: 그 증상의 검토된 문서가 있는지(열·변비). `lifeScope`가 `disease`면 확인한 기호로 자료를 골랐으므로 `[]`(고른 증상은 `known`에 있음) |

예전 형식으로 저장된 가이드도 `detail`이 있으면 세 필드를 다시 만들어 보냅니다.

**`howTo[]` 항목**

| 키 | 내용 |
| --- | --- |
| `name`, `how`, `note` | 예전 화면용 (약 이름, 목적+먹이는 법, 주의·약사 확인) |
| `dose`, `perDay`, `days`, `timing`, `asNeeded` | 약별 복용법 표 |
| `purpose`, `steps`, `cautions`, `sideEffects`, `storage`, `pharmacistCheck`, `form`, `route` | 약 카드 자세히 보기 |
| `sourceNote` | 출처 안내. 검수 문서가 없어 식약처 허가 원문 요약으로 설명한 약이면 `"식약처 허가 문서를 쉽게 풀어 쓴 내용이에요."`, 아니면 `null`. 이 이유는 `pharmacistCheck`(경고)에서 빼고 여기로 옮깁니다. 알레르기·연령 금기 같은 다른 이유는 `pharmacistCheck`에 그대로 남습니다. `detail`의 `pharmacist_check`는 바꾸지 않습니다 |

**`detail` (가이드 모듈 v0.3 결과)의 주요 키**: `schema_version`(`"0.3"`), `prescription_id`, `generated_at`, `status`, `child`(`age_text`·`age_months`·`age_band`·`weight_kg`·`allergies`), `diagnosis_label`, `disease_group`, `symptom_notes`, `symptoms`(증상 버튼 값), `life_scope`, `life_symptoms`(증상별 자료 `[{symptom, source}]`), `summary`, `focus_points`, `medications`, `with_this_medicine`, `home_care`, `warning_signs`(`go_to_er`·`see_doctor`), `age_notes`, `care_access`, `care_links`, `basis`, `verification`, `disclaimer`, `sources` (예전에 저장된 가이드에는 `today_checklist`가 남아 있을 수 있지만 화면 형식에는 쓰지 않음)

- FE는 `danger`와 `disclaimer`를 항상 보이도록 표시합니다 (NFR-SAFE-001).
- 용량은 처방 확정값만 씁니다. 체중으로 용량을 계산해 안내하지 않습니다 (NFR-SAFE-002).

## 7. 챗봇

### 14. `POST /prescriptions/{prescription_id}/chat` 챗봇 질문

이 처방의 가이드를 근거로 보호자 질문에 답합니다. 가이드 조회(9번)처럼 주보호자와 부보호자 모두 쓸 수 있고, 연결이 없는 보호자는 `404`입니다. 질문과 답은 30일 동안 저장합니다(14-1번). 답을 만들 때 볼 앞 대화는 저장된 것을 쓰지 않고 FE가 `history`로 함께 보냅니다(최근 3시간 대화만).

```json
// 요청
{
  "message": "약을 먹고 토했는데 다시 먹여도 되나요?",
  "history": [
    { "role": "user", "text": "해열제는 언제 먹여요?" },
    { "role": "assistant", "text": "열이 38도 이상일 때 ..." }
  ]
}

// 응답 200
{ "reply": "...", "category": "medication_use", "needs_professional": false, "sources": [] }
```

| 필드 | 규칙 |
| --- | --- |
| `message` | 1~500자 |
| `history` | 선택, 최대 20개(질문·답 10번), 오래된 것부터. 각 항목 `role`은 `user`·`assistant`, `text`는 1~1000자 |
| `category` | `medication_use`(먹이는 법·시간·보관) · `side_effect` · `home_care` · `dose_change`(양 변경·중단·다른 약 추가) · `diagnosis` · `emergency` · `out_of_scope` · `small_talk`(인사·감사, 오늘 날짜) |
| `needs_professional` | `true`면 화면에서 '의사·약사 상담'을 강조 |
| `sources` | 답에 질병관리청 원문을 인용했을 때 그 문서 `[{"title", "url"}]`, 없으면 빈 목록. 화면은 `reply` 끝 "(출처: … 「제목」 …)"의 제목을 이 주소로 링크함 |

- 확실한 응급 표현이면 LLM을 부르지 않고 정해진 응급 안내를 돌려줍니다 (`app/services/chat/bot.py`).
  - 응급 증상: 경련 중, 숨을 못 쉼, 깨워도 안 깸, 입술이 파래짐 등 → 119·응급실 안내
  - 약 알레르기 신호: 입술·얼굴·혀가 부음, 목이 조임, 숨이 막힘, 침을 못 삼킴 등 → 119·응급실 안내
  - 과다복용: 실수로 많이(두 배·한꺼번에) 먹임, 다른 사람 약을 먹임 등 → **약봉투를 챙겨 처방받은 병원·약국에 먼저 연락**하라는 안내(연락이 어려우면 119)
  - 약이 아닌 위험한 것(쥐약 등)을 먹음 → 119·응급실, 억지로 토하게 하지 않기, 제품 용기 챙기기 안내
  - 자해·자살을 말함 → 자살예방상담전화 109와 119 안내. 이미 시도했다는 말이면 119·응급실을 먼저 안내 (`app/services/chat/crisis.py`)
  - "부으면 어떡해요?"처럼 조건·질문·부정이거나, 알레르기·과다복용이 지난 일이면 확실한 응급으로 보지 않고 LLM이 판단합니다.
- 생후 3개월 미만 아기의 38도 이상 열은 LLM을 부르지 않고 바로 응급실로 가라는 안내를, 변에 피가 섞이거나 검은 변·크게 줄어든 소변은 답 뒤에 진료 안내를 돌려줍니다. 둘 다 `needs_professional`은 `true`입니다 (`app/services/chat/visit.py`).
- 인사·감사만 있거나 오늘 날짜만 묻는 말에는 LLM 없이 정해진 답(`small_talk`)을 돌려줍니다.
- 처방받은 기간이 모두 끝난 처방이면 답 앞에 끝난 날짜와 '남은 약을 다시 쓰려면 의사나 약사에게 확인'을 한 대화에 한 번 붙입니다.
- 집에서 먹이는 약(23번)이 있으면 그 약의 주의점과 22번 확인 결과를 함께 참고합니다. 식약처 DUR은 새로 묻지 않고 받아 둔 결과만 쓰며, 없으면 확인하지 못했다고 답하게 합니다.
- 그 밖에는 LLM을 한 번 부르고, 질문 종류에 따라 서버가 안전 문구를 붙입니다. 용량 변경·진단 질문에는 항상 의사·약사 상담 문구가 붙습니다.
- 생활 안내는 화면의 `life`·`lifeObserve`(행동)·`lifeSafety`를 합쳐(같은 문장은 한 번만) LLM에 넘깁니다. 두 필드가 없는 예전 가이드는 `life`만 씁니다.
- 아이 정보(생년월일·체중·알레르기)는 가이드를 만든 시점이 아니라 지금 DB 값을 씁니다. **같은 아이**의 이전 확정 처방(`CONFIRMED`·`GUIDE_DONE`) 중 이 처방보다 앞선 것을 최근 순으로 최대 3개(처방일·병명·약 이름·성분, 복용량 제외) 참고로 넘깁니다. 처방일이 없으면 올린 날로 비교합니다(`app/repositories/prescription_repository.py` `get_previous_prescriptions`).
- 30초 제한.
- 에러: `401`, `404`, `409` `"가이드를 먼저 만들어 주세요."`, `422` 길이 규칙, `502` `"답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요."` (응급일 수 있는 질문이면 LLM이 실패해도 오류 대신 119 안내를 돌려줌)

### 14-1. `GET /prescriptions/{prescription_id}/chat` 저장된 챗봇 대화

이 처방에 **내가** 물어본 대화를 오래된 것부터 최근 200개까지 돌려줍니다. 주보호자도 부보호자의 대화를 볼 수 없습니다.

```json
// 응답 200
{
  "messages": [
    { "id": 1, "role": "user", "text": "약은 어떻게 보관해요?", "needs_professional": false, "sources": [], "created_at": "2026-12-23T15:00:00+09:00" },
    { "id": 2, "role": "assistant", "text": "...", "needs_professional": false, "sources": [], "created_at": "2026-12-23T15:00:03+09:00" }
  ],
  "keep_days": 30
}
```

- 보관: `CHAT_HISTORY_DAYS`(30일)가 지나면 조회에서 바로 빠지고, 서버가 하루에 한 번 지웁니다(`CHAT_HISTORY_CLEANUP_INTERVAL_SECONDS`).
- 함께 지워지는 때: 처방·아이 삭제, 건강정보 동의 철회, 회원 탈퇴, 부보호자 연결 해제(그 부보호자의 대화만).
- 저장하지 않는 것: 답을 만들지 못한 질문, 109 안내가 필요한 대화, 데모 계정의 대화. 저장이 실패해도 14번은 답을 그대로 돌려줍니다.
- 에러: `401`, `404` 볼 수 없는 처방

### 14-2. `DELETE /children/{child_id}/chat` 챗봇 대화 모두 지우기

이 아이에 대해 **내가** 물어본 대화를 모두 지웁니다(지난 처방에서 물어본 것도). `204`, 지울 것이 없어도 `204`입니다. 에러: `401`, `404` 볼 수 없는 아이

## 8. 복약 알림·복약 체크

### 먹는 때 규칙 (15~18번 공통)

서버의 `app/services/medication_alarms.scheduled_slots` 한 곳에서 정합니다. 처방 응답(5·6·7번 등)의 약마다 `slots`로 내려 주고, 화면(`frontend/src/state/records.jsx`)은 따로 계산하지 않고 그 값을 그대로 씁니다.

| 하루 횟수(`daily_count`) | 먹는 때 |
| --- | --- |
| 1 | 아침 (용법에 '자기 전'·'취침'이 있으면 자기 전) |
| 2 | 아침, 저녁 |
| 3 | 아침, 점심, 저녁 |
| 4 이상 | 아침, 점심, 저녁, 자기 전 |

- 먹는 때가 없는 약: `as_needed: true`, `daily_count`나 `total_days`가 없음, 용법에 '열'·'필요'·'아플'·'통증'이 있음.
- 복용 기간: 시작일 = `prescription_date`(처방전은 처방일, 약봉투는 조제일자 = 약 받은 날), 없으면 올린 날(KST). 종료일 = 시작일 + `total_days` - 1 (종료일 포함).
- 알림 설정(`medication_alarm` 행)은 아침·점심·저녁에만 만듭니다. **자기 전은 알림 설정을 만들지 않지만 복약 체크는 저장합니다.** 정해진 시각의 푸시는 별도 프로세스가 보냅니다(13절 3번).
- 알림·체크는 확정된 처방(`CONFIRMED`·`GUIDE_DONE`)만 대상입니다.

### 15. `GET /children/{child_id}/alarms` 자녀의 복약 알림 설정

확정된 처방마다 알림 설정을 처방 ID 순서로 돌려줍니다. 알림 행이 없는 처방은 기본 시각(아침 08:00, 점심 12:30, 저녁 18:30)으로 알림 행을 만들고, 약이 바뀐 처방은 지금 약 목록에 맞춰 다시 맞춥니다.

- 알림 행은 15번 조회나 16번 변경 중 **먼저 불린 쪽**에서 만듭니다(둘 다 `app/services/medication_alarms.py`의 `_sync_alarms`). 7번 확정은 알림 행을 만들지 않습니다.

```json
// 응답 200
[
  { "prescription_id": 12, "enabled": true, "times": { "아침": "08:00", "저녁": "18:30" },
    "start_date": "2026-11-19", "end_date": "2026-11-23" }
]
```

- `times`는 알림을 보내는 먹는 때만 담습니다. 알림 대상 약이 없으면 `times: {}`, 날짜는 `null`, `enabled: true`.
- `enabled`는 그 처방의 알림이 모두 켜져 있을 때 `true`.
- 에러: `401`, `404`

### 16. `PATCH /prescriptions/{prescription_id}/alarms` 처방의 복약 알림 변경

보낸 항목만 바꾸고, 처방의 모든 약 알림에 같이 적용합니다. 응답 `200`은 15번 목록의 한 항목과 같은 형식입니다.

```json
// 요청 예
{ "enabled": true, "times": { "점심": "13:10" } }
```

| 필드 | 규칙 |
| --- | --- |
| `enabled` | 선택. 알림 켜기·끄기 |
| `times` | 선택. 바꿀 먹는 때만 넣어도 됨. 값은 `HH:MM`(00:00~23:59) |

- 에러: `401`, `404`, `409` `"처방을 먼저 확정해 주세요."`, `422` `"알림을 보낼 수 없는 먹는 때예요: {먹는 때}"`(그 처방에 없는 먹는 때) · `"알림 시각은 08:30처럼 입력해 주세요."` · `"먹는 때마다 다른 시각을 골라 주세요."`(바꾼 뒤 두 먹는 때의 시각이 같음)

### 필요시 약 복용 기록 (N1-N3)

필요할 때 먹는 약(`as_needed: true`)은 먹는 때가 없어 18번 대신 먹일 때마다 한 줄씩 남깁니다. 주보호자와 부보호자가 모두 쓸 수 있습니다.

```json
// N1 목록의 한 항목이자 N2 응답
{ "log_id": 21, "prescription_id": 12, "medication_id": 43, "medication_name": "부루펜시럽",
  "taken_at": "2026-12-22T14:20:00+09:00", "checked_by_label": "주보호자 김보호" }
```

- **N1 `GET /children/{child_id}/as-needed-doses`** — 쿼리 `from`·`to`(선택, 한국 날짜, 양 끝 포함). 먹인 시각 순서. 에러: `401`, `404`, `422` 날짜 형식
- **N2 `POST /prescriptions/{prescription_id}/as-needed-doses`** — 요청 `{ "medication_id": 43 }`. `201`. 먹인 시각은 서버가 받은 때입니다. 하루 최대 횟수를 넘어도 막지 않습니다(실제로 먹인 기록을 남기기 위해). 에러: `400`, `401`, `404`, `409` 확정 전 처방, `422` 이 처방에 없는 약·필요시 약이 아님
- **N3 `DELETE /as-needed-doses/{log_id}`** — 잘못 남긴 기록 지우기. `204`. 에러: `401`, `404`

### 17. `GET /children/{child_id}/doses` 복약 체크 기록 조회

| 쿼리 | 설명 |
| --- | --- |
| `from` | 선택, `YYYY-MM-DD`. 이 날짜부터(포함) |
| `to` | 선택, `YYYY-MM-DD`. 이 날짜까지(포함) |

```json
// 응답 200 (날짜 순)
[
  { "prescription_id": 12, "medication_id": 41, "medication_name": "타이레놀현탁액",
    "dose_date": "2026-11-20", "slot": "아침", "is_taken": true,
    "checked_at": "2026-11-20T08:10:00+09:00", "checked_by_label": "부보호자 김OO" }
]
```

- `checked_by_label`은 먹인 사람입니다. 로그인한 보호자는 `주보호자 이름` 또는 `부보호자 이름`, 복약 돌보미 링크로 체크한 기록은 링크 이름입니다. 연결을 끊었거나 탈퇴해 이름을 보여 줄 수 없으면 `보호자`입니다. 필요시 약 기록(`GET /children/{child_id}/as-needed-doses`)도 같습니다. 로그인하지 않는 복약 돌보미 화면에는 보호자 이름을 보내지 않고 `보호자`로 둡니다. (12/23 추가)
- `is_taken: false`이면 `checked_at`과 `checked_by_label`은 `null`입니다.
- 기록이 없는 먹는 때는 목록에 없습니다(= 기록 없음). `is_taken: false`는 '안 먹임'입니다.
- 에러: `401`, `404`, `422` 날짜 형식

### 18. `PUT /prescriptions/{prescription_id}/doses` 복약 체크 저장

그날 먹인 약을 체크하거나 취소합니다. 같은 약·날짜·먹는 때에 다른 값을 보내면 바꾸고, 이미 같은 값이면 처음 기록(먹인 사람·시각)을 그대로 둡니다. 여러 명이 동시에 저장해도 차례로 처리합니다(#257). 응답 `200`은 저장한 항목들을 17번 형식으로 돌려줍니다.

```json
// 요청
{
  "dose_date": "2026-11-20",
  "items": [
    { "medication_id": 41, "slot": "아침", "is_taken": true },
    { "medication_id": 42, "slot": "아침", "is_taken": false }
  ]
}
```

- `slot`은 그 약의 먹는 때(아침·점심·저녁·자기 전) 중 하나여야 합니다.
- 항목 하나라도 틀리면 아무것도 저장하지 않습니다.
- 에러: `400` 필수값 누락, `401`, `404`, `409` `"처방을 먼저 확정해 주세요."`, `422`:
  - `"체크할 약을 1개 이상 보내 주세요."`
  - `"앞으로 먹일 약은 미리 체크할 수 없어요."` (오늘 KST보다 뒤)
  - `"이 처방에 없는 약이 포함돼 있어요."`
  - `"이 약을 먹이는 때가 아니에요: {약 이름} {먹는 때}"`
  - `"복용 기간이 아닌 날이에요: {약 이름}"`

### 25. 필요할 때 먹는 약 기록

정해진 먹는 때가 없는 약(`as_needed: true`)은 먹인 시각을 한 번씩 남깁니다. 주보호자와 함께 돌보는 보호자 모두 남기고 지울 수 있습니다.

- `GET /children/{child_id}/as-needed-doses?from=&to=`: `[{ "log_id", "prescription_id", "medication_id", "medication_name", "taken_at", "checked_by_label" }]`. 날짜는 한국 날짜, 선택, 양 끝 포함. 먹인 시각 순서입니다.
- `POST /prescriptions/{prescription_id}/as-needed-doses`: 지금 시각으로 남깁니다. `201`은 위 항목 하나입니다.
- `DELETE /as-needed-doses/{log_id}`: 잘못 남긴 기록 지우기, `204`.

```json
// POST 요청
{ "medication_id": 50, "check_limits": true, "confirmed_last_log_id": 7, "confirm_overlap": "n12.h3" }
```

| 요청 키 | 설명 |
| --- | --- |
| `medication_id` | 필수 |
| `check_limits` | 선택, 기본 `false`. `true`면 하루 최대 횟수와 최소 간격을 먼저 확인합니다 (12/24 추가) |
| `confirmed_last_log_id` | 선택. 경고를 보고 '그래도 기록하기'를 눌렀을 때, 경고에 있던 `last_log_id`를 보냅니다. 그사이 기록이 더 생겼으면 다시 `409`입니다 (12/24 추가) |
| `confirm_overlap` | 선택. 같은 성분 경고를 보고 '그래도 기록하기'를 눌렀을 때, 경고에 있던 `confirm_overlap`을 그대로 보냅니다. 그 뒤 겹치는 기록이 새로 생겼으면 다시 `409`입니다 (12/24 추가) |

```json
// 응답 409 — 저장하지 않음 (check_limits가 true일 때만)
{
  "detail": {
    "code": "AS_NEEDED_LIMIT",
    "message": "마지막 기록에서 20분 지났어요. 처방 간격은 4~6시간이에요.",
    "last_log_id": 7,
    "last_taken_at": "2026-12-24T09:10:00+09:00",
    "last_checked_by_label": "주보호자 하늘"
  }
}
```

- 하루 최대 횟수는 약의 `max_daily_count`로, 오늘(KST) 기록만 셉니다.
- 최소 간격은 처방 용법의 `4~6시간` 앞 값, 없으면 가이드의 `min_interval_hours`입니다. 자정을 넘긴 마지막 기록도 봅니다. 둘 다 없으면 간격은 확인하지 않습니다.
- 기록을 막는 것이 아니라 한 번 되묻는 것입니다. 같은 약을 두 보호자가 거의 동시에 남기면 뒤에 누른 쪽이 `409`를 받습니다.
- 하루 최대 횟수와 간격은 약(`medication_id`)마다 셉니다. 같은 성분이 다른 처방이나 집 약에 있어도 합산하지 않고, 아래 '같은 성분 경고'로 따로 알립니다.
- 에러: `401`, `404`(남의 처방·기록), `409` `"처방을 먼저 확정해 주세요."` 또는 위 객체, `422` `"이 처방에 없는 약이 포함돼 있어요."`·`"필요할 때 먹는 약만 이렇게 기록할 수 있어요: {약 이름}"`

#### 같은 성분 경고 (25-1·26-1 공통, 12/24 추가)

`check_limits`가 `true`이고 남기려는 약이 해열 성분(아세트아미노펜, 또는 이부프로펜·덱시부프로펜)이면, 최근 24시간 안에 같은 계열을 먹인 기록이 있는지 확인합니다. 같은 약의 기록도 포함합니다. 24시간은 앱이 정한 알림 기간이며 의학적 한도가 아닙니다. 기록을 막지 않고 한 번 되묻습니다.

| 보는 기록 | 시각 | `source` |
| --- | --- | --- |
| 필요할 때 먹는 처방약 | 먹인 시각 | `prescription` |
| 집 약 | 먹인 시각 | `home` |
| 정해진 때 먹는 처방약의 체크 | 체크한 시각. 복용 날짜가 24시간 전 날짜보다 앞이면 뺍니다 | `scheduled` |

```json
// 응답 409 — 저장하지 않음
{
  "detail": {
    "code": "SAME_INGREDIENT",
    "message": "",
    "overlaps": [
      { "source": "prescription", "name": "세토펜현탁액", "ingredients": ["아세트아미노펜"],
        "taken_at": "2026-12-24T15:10:00+09:00", "checked_by_label": "부보호자 바다", "slot": null, "dose_date": null }
    ],
    "confirm_overlap": "n12"
  }
}
```

- `message`는 처방약의 하루 최대 횟수·간격 사유입니다. 사유가 함께 있으면 `last_log_id`·`last_taken_at`·`last_checked_by_label`도 주며, '그래도 기록하기'에는 두 확인 값을 함께 보냅니다.
- 성분은 허가 품목으로 확인합니다. 바르는 약, 안약, 흡입약 등은 해열제로 보지 않고 좌약은 봅니다. 성분을 확인하지 못한 약의 겹침은 알 수 없어, 확인창에 그 약 이름만 알려 줍니다(26-3번).
- 정해진 때 처방약을 체크할 때(18번)는 이 확인을 하지 않습니다. 돌보미 링크에서는 집 약을 남기지 않습니다.

### 26. 집 약 먹인 기록 (12/24 추가)

처방 없이 쓰는 집 약(23번)은 먹이거나 쓴 시각을 한 번씩 남깁니다. 영양제와 바르는 약도 남깁니다. 주보호자와 함께 돌보는 보호자 모두 남기고 지울 수 있습니다.

- `GET /children/{child_id}/home-medication-doses?from=&to=`: `[{ "log_id", "home_medication_id", "medication_name", "taken_at", "checked_by_label" }]`. 날짜 규칙과 순서는 25번과 같습니다.
- `POST /children/{child_id}/home-medications/{home_medication_id}/doses`: 지금 시각으로 남깁니다. `201`은 위 항목 하나입니다.

```json
// POST 요청 (둘 다 선택)
{ "check_limits": true, "confirm_overlap": "n12" }
```

- `check_limits`의 기본값은 `true`입니다. `true`면 위 '같은 성분 경고'를 확인합니다. 집 약에는 횟수·간격 확인이 없습니다.
- `DELETE /children/{child_id}/home-medication-doses/{log_id}`: 잘못 남긴 기록 지우기, `204`.
- `GET /children/{child_id}/unchecked-home-doses?medication_id=` 또는 `?home_medication_id=` (26-3): 기록하려는 약 하나를 보냅니다. `200`은 `{ "names": ["콜대원키즈"] }`입니다. 최근 24시간에 먹인 집 약 중 허가 품목을 찾지 못한 약을 최근 것부터 이름만 줍니다. 바르는 약은 빼며, 기록하려는 약에 해열 성분이 없으면 빈 목록입니다. 둘 다 보내거나 둘 다 없으면 `422`, 이 아이의 약이 아니면 `404`입니다. 기록을 막지 않고 한 번 더 묻지도 않습니다.
- 에러: `401`, `403`(`POST`만. 23번 적기와 같은 동의 조건), `404`(남의 아이, 이 아이의 약이나 기록이 아님), `409`(위 객체), `422` `"지금 쓰지 않는 약에는 남길 수 없어요."`(그만 쓴 약. 마지막 날이 오늘이면 남길 수 있습니다)

### 22. `GET /children/{child_id}/medication-interactions` 함께 먹는 약 확인 (12/21 추가)

아이가 지금 먹는 처방끼리 같은 성분, 식약처 DUR 병용금기, DUR 효능군 중복을 확인합니다. 함께 돌보는 보호자도 볼 수 있습니다.

| 쿼리 | 설명 |
| --- | --- |
| `dur` | 선택. `wait`(기본)는 식약처 DUR 확인을 기다림. `cached`는 받아 둔 결과만 써서 바로 답하고, 없으면 `dur_checked: false`이고 같은 성분만 확인한 결과 |

```json
// 응답 200
{
  "interactions": [
    {
      "kind": "dur_taboo",
      "a": { "source": "prescription", "prescription_id": 12, "medication_id": 41, "home_medication_id": null, "name": "클래리시드건조시럽", "hospital_name": "○○소아과", "title": "중이염" },
      "b": { "source": "prescription", "prescription_id": 15, "medication_id": 50, "home_medication_id": null, "name": "돔페리돈정", "hospital_name": "○○내과", "title": "장염" },
      "reason": "QTc 연장 효과 증대로 심각한 위험…", "condition": null, "ingredients": [], "effect_name": null
    }
  ],
  "unchecked": [],
  "dur_checked": true,
  "checked_count": 2
}
```

| 키 | 설명 |
| --- | --- |
| `kind` | `dur_taboo` 식약처 DUR 병용금기 / `same_ingredient` 두 처방에 같은 성분(`ingredients`) / `efficacy_duplicate` DUR 효능군(`effect_name`)이 같음. 같은 성분이면 효능군 중복은 따로 주지 않습니다 |
| `reason`·`condition` | DUR 원문 금기 사유·조건. `condition`이 있으면 앱이 판단하지 못한 조건(시간·용량·질환)입니다 |
| `unchecked` | 어떤 약인지 정하지 못해 확인하지 못한 약. '문제없음'이 아닙니다. 비교할 다른 처방·집 약이 없으면 `[]` |
| `dur_checked` | 식약처 DUR API 확인을 마쳤는지. `false`면 같은 성분만 확인한 결과입니다 |

- 대상: 확정한 처방 중 오늘이 복용 기간(복약 알림과 같은 기간) 안인 처방. 필요할 때 먹는 약도 넣습니다.
- 서로 다른 처방의 약끼리만 봅니다. 같은 처방 안 약끼리는 가이드가 봅니다.
- 23번 집에서 함께 먹이는 약도 오늘 먹이는 중이면 넣습니다(12/22). 집 약은 처방 약·다른 집 약과 모두 비교합니다. 약 항목에 `source`(`prescription`·`home`)가 있고, 집 약은 `prescription_id`·`medication_id`·`hospital_name`·`title`이 `null`, `home_medication_id`가 있습니다.
- DUR은 공공데이터포털 '의약품안전사용서비스(DUR)품목정보' API(이용허락범위 제한 없음)를 품목별로 묻고 24시간 저장합니다. 아이 나이에 해당하지 않는 조건(75세 이상 등)과 위급상황 제외 조건은 빼고, 가이드와 같은 규칙입니다.
- 에러: `401`, `404`, `422`(목록) `dur` 값이 다름

### 22-1. `GET /children/{child_id}/allergy-warnings` 지금 쓰는 약의 알레르기 확인 (12/24 추가)

아이가 지금 쓰는 약 중 아이 알레르기에 걸리는 약을 돌려줍니다. 가이드의 약사 확인과 같은 규칙·같은 문장입니다. 함께 돌보는 보호자도 볼 수 있습니다.

```json
// 응답 200
{
  "warnings": [
    { "source": "prescription", "medication_id": 41, "home_medication_id": null, "name": "부루펜시럽", "level": "warning", "reason": "이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요" }
  ],
  "unchecked_allergies": [],
  "checked_count": 2
}
```

| 키 | 설명 |
| --- | --- |
| `level` | `warning` 알레르기에 걸린 약 / `unchecked` 앱이 확인하지 못한 약(첨가제를 모르거나 어떤 약인지 정하지 못함). '문제없음'이 아닙니다 |
| `unchecked_allergies` | 앱 규칙 어디에도 맞지 않아 확인하지 못한 알레르기 입력(예: 우유) |
| `checked_count` | 확인한 약 수. 알레르기를 적지 않았거나 지금 쓰는 약이 없으면 `0` |

- 대상: 22번과 같습니다(오늘이 복용 기간 안인 확정 처방의 약, 필요할 때 먹는 약, 쓰는 중인 집 약).
- 저장하지 않고 요청할 때마다 지금 알레르기로 확인합니다. 식약처 조회가 필요하면 몇 초 걸릴 수 있습니다.
- 에러: `401`, `404`

### 23. `/children/{child_id}/home-medications` 집에서 함께 먹이는 약 (12/22 추가)

처방전 없이 집에서 먹이는 약(영양제·상비약·다른 병원 약)을 적어 22번 확인에 넣습니다. 주보호자와 함께 돌보는 보호자 모두 적고 고칠 수 있습니다. 적기(`POST`)는 처방 등록(5번)과 같은 동의 조건을 마쳐야 하고, 건강정보 동의를 철회하면(C2) 모두 지웁니다.

```json
// POST 요청 (started_on은 선택, 없으면 오늘 KST. item_seq는 19번 약 검색에서 고른 품목기준코드, 선택)
{ "name": "어린이타이레놀현탁액", "item_seq": "199800888", "started_on": "2026-12-20" }

// GET 응답 200 (먹이는 중인 약 먼저) · POST 응답 201 · PATCH 응답 200은 항목 하나
[
  { "home_medication_id": 3, "name": "어린이타이레놀현탁액", "item_seq": "199800888",
    "started_on": "2026-12-20", "ended_on": null, "active": true, "ingredient_known": true, "external": false }
]
```

- `ingredient_known`은 허가 품목을 찾았는지입니다. `false`면 같은 성분 경고를 할 수 없어 화면이 '목록에서 다시 고르기'를 보입니다. `external`은 먹는 약이 아닌지(바르는 약·좌약 등)이며 화면이 '사용했어요'로 씁니다. (12/24 추가)
- `PATCH …/{home_medication_id}`로 사용 기간이나 약 이름을 고칩니다. 시작일이나 이름을 바꿀 때는 적기와 같은 동의 조건을 확인합니다.
  - `{ "started_on": "2026-12-19" }`는 사용 시작일만 바꿉니다. 약 이름과 품목기준코드는 그대로입니다. 시작일이 `null`이거나 오늘(한국 날짜)보다 뒤면 `422`입니다.
  - `{ "ended_on": "2026-12-22" }`는 그만 먹인 날(포함)을 바꿉니다. `null`이면 다시 먹이는 중입니다.
  - 두 날짜를 함께 보내면 새 값끼리 비교하고, 하나만 보내면 나머지 날짜는 저장된 값을 씁니다. 종료일이 있으면 시작일과 같거나 그 뒤여야 합니다. 시작일보다 앞서면 `422`입니다.
  - `{ "name": "…", "item_seq": "…" }`는 약을 다시 고른 것입니다(12/24 추가). `name`을 보내면 `item_seq`도 함께 바뀌고(안 보내면 `null`) 먹인 기록은 남습니다.
- `GET …/tips`: 오늘 쓰는 중인 집 약의 주의점(가이드 화면). `[{ "home_medication_id", "name", "tips": [{ "text", "source_title", "source_url" }], "has_ingredient_tips" }]`. 저장하지 않고 부를 때마다 만들며, 집에서 얼마나 자주 쓰는지 앱이 몰라 횟수·간격 문장은 넣지 않습니다. `has_ingredient_tips`가 `false`면 그 성분의 안내가 없으니 화면이 제품 설명서를 보라고 합니다.
- `DELETE …/{home_medication_id}`: 잘못 적은 약 지우기, `204`. 먹인 기록이 있으면 `409` `{ "code": "HOME_MEDICATION_HAS_DOSES", "message": "먹인 기록이 있는 약은 지울 수 없어요. '오늘까지 썼어요'를 눌러 주세요." }`입니다(12/24 추가).
- `item_seq`가 없으면 이름으로 허가 품목을 찾고, 못 찾으면 22번 `unchecked`에 들어갑니다.
- 에러: `401`, `403`(`POST`와 시작일이나 이름을 바꾸는 `PATCH`. 건강정보 동의 철회, 만 14세 미만 법정대리인 확인 전, 만 14세 이상 본인 동의 전), `404`(남의 아이, 이 아이의 약이 아님), `422`:
  - 이름이 비었거나 200자 초과, `item_seq`에 숫자가 아닌 글자
  - `PATCH`에서 `started_on`에 `null`을 보낸 경우
  - `"사용하기 시작한 날은 오늘이나 그 전이어야 해요."`
  - `"그만 먹인 날은 시작한 날과 같거나 그 뒤여야 해요."`

## 9. 웹 푸시

서버는 VAPID 방식 웹 푸시를 씁니다. 환경변수 `VAPID_PUBLIC_KEY`·`VAPID_PRIVATE_KEY`·`VAPID_SUBJECT`가 하나라도 없으면 P1·P4는 `503` `"알림 설정이 아직 준비되지 않았어요."`입니다.

### P1. `GET /push/vapid-public-key` 공개 키

인증 없이 호출합니다. 응답 `200` `{ "public_key": "BExx..." }`

### P2. `POST /push/subscriptions` 구독 저장

브라우저 `PushSubscription.toJSON()` 모양을 그대로 보냅니다(`expirationTime`은 무시). 성공하면 `204`.

```json
{ "endpoint": "https://fcm.googleapis.com/fcm/send/...", "keys": { "p256dh": "...", "auth": "..." } }
```

- `endpoint`는 512자 이하의 `https` 주소이고, 호스트가 `fcm.googleapis.com`·`push.services.mozilla.com`·`push.apple.com`·`notify.windows.com`(또는 그 하위 도메인)이어야 합니다. 아니면 `422`.
- `keys.p256dh`, `keys.auth`는 1~255자.
- 같은 `endpoint`로 다시 보내면 새로 만들지 않고 보호자·키를 갱신하고 다시 켭니다.
- 에러: `400`, `401`, `422`

### P3. `DELETE /push/subscriptions` 구독 해제

요청 본문 `{ "endpoint": "https://..." }`. 내 구독만 지우고, 없어도 `204`입니다. 에러: `400`, `401`

### P4. `POST /push/test` 나에게 테스트 알림

요청 본문 없음. 내 활성 구독 전체에 테스트 알림을 보냅니다.

```json
// 응답 200
{ "sent": 1, "expired": 0, "failed": 0 }
```

- 푸시 내용은 `{"title": "PillyMate", "body": "..."}` JSON 문자열입니다. 보관 시간(TTL)은 1시간입니다.
- 푸시 서비스가 `404`·`410`으로 답한 구독은 만료로 보고 끕니다(`expired`).
- 에러: `401`, `404` `"알림 받기를 먼저 켜 주세요."`(활성 구독 없음), `503`

## 10. 약 검색

### 19. `GET /drugs/search` 약 검색

S-04 약 카드에서 보호자가 제품을 고를 때 씁니다. 허가정보에서 이름이나 성분으로 찾습니다.

| 쿼리 | 필수 | 설명 |
| --- | --- | --- |
| `q` | O | 약 이름이나 성분 일부, 1~50자. 정리한 뒤 2글자 미만이면 `[]` |
| `limit` | | 1~20, 기본 10 |

```json
// 응답 200
[
  { "item_seq": "197500272", "name": "에이씰린캡슐250밀리그램",
    "official_name": "에이씰린캡슐250밀리그램(아목시실린수화물)", "ingredient": "아목시실린" }
]
```

- `ingredient`는 성분이 여러 개면 `+`로 잇습니다.
- 고른 제품의 `item_seq`를 7번 확정의 약 항목에 넣어 보냅니다.
- 에러: `400` `q` 누락, `401`, `422` 길이·범위

## 11. 내부 모듈 (HTTP 아님)

### OCR `run_ocr(image_bytes, source_type) -> dict` (`ocr/`)

동기 함수입니다. 5번이 별도 스레드에서 부릅니다. CLOVA OCR 요청은 25초 제한이 있습니다.

```json
{
  "prescription_date": "2026-11-19",
  "hospital_name": "행복소아과의원",
  "diagnosis_extracted": "J06",
  "medications": [
    { "name": "타이레놀현탁액", "name_before_correction": null, "name_correction": null,
      "name_on_prescription": "타이레놀현탁액(아세트아미노펜)/100(1)mL/병",
      "insurance_code": "648500030", "dose_per_time": 5.0, "unit": "mL", "unit_source": "inferred",
      "daily_count": 3, "total_days": 3, "max_daily_count": null, "as_needed": false,
      "usage": "식후 30분", "route": "ORAL", "dosage_form": "SYRUP",
      "confidence": 0.93, "confidence_before_correction": 0.93,
      "field_confidence": { "name": 0.98, "insurance_code": 0.99, "dose_per_time": 0.95, "unit": null,
                            "daily_count": 0.97, "max_daily_count": null, "total_days": 0.96, "usage": 0.91 } }
  ]
}
```

| 키 | 설명 |
| --- | --- |
| `name` | 화면용 이름(괄호 속 성분·포장 표기를 뗌). 허가정보 사전으로 오타를 고친 이름 |
| `name_before_correction` | 이름을 고쳤을 때 처음 읽은 이름. 안 고쳤으면 `null` |
| `name_correction` | 이름을 고쳤을 때만 `{rules, code_checked, code_confirmed, matched_items[{name, edi_codes, strength}]}`. 안 고쳤으면 `null` |
| `name_on_prescription` | 처방전 약에만 있음. 괄호 속 성분까지 든 원래 이름. 가이드의 성분 찾기·알레르기 확인에 씀 |
| `unit_source` | `read`(처방전 1회량과 같은 상자 또는 약봉투 단위 칸에서 읽음) · `inferred`(이름·제형으로 짐작) · `null`(단위 없음) |
| `daily_count` | 필요시 약은 `null` |
| `confidence` | 약 한 줄 신뢰도. 이름을 고쳤으면 0.79 이하, 영수증 표는 0.59 이하로 낮춤 |
| `confidence_before_correction` | 이름 보정으로 낮추기 전 값. 안 고쳤으면 `confidence`와 같음 |
| `field_confidence` | 칸별 신뢰도. 8개 키가 항상 있음. 값이 없는 칸과 짐작한 단위는 `null`. 약봉투에서 영수증과 다른 숫자 칸은 0.79 이하. 처방전 총량이 1회량×횟수×일수와 다르면 `dose_per_time`·`daily_count`·`total_days`를 0.79 이하로 낮춤(값은 그대로. 차이가 1% 이내이거나 곱을 정수로 올린 총량이면 낮추지 않음) |
| `pharmacy_info` | 약봉투 약에만 있음. 약국이 인쇄한 `{category, efficacy, looks, caution, storage}` (분류 오타를 고쳤으면 `category_before_correction` 추가). 읽은 칸이 없으면 `null` |

- 모르는 값은 `null`입니다. `diagnosis_extracted`는 기호가 여러 개면 쉼표로 잇습니다.
- 약봉투 1회 양을 일부만 읽었거나 번호와 구분하기 어려우면 `field_confidence.dose_per_time`만 0.79 이하로 낮춥니다. 읽은 값과 약 한 줄의 `confidence`는 그대로입니다.
- 약봉투: 처방일이 없어서 **조제일자(약 받은 날)를 `prescription_date`에 넣습니다**(11/26 결정, `ocr/ocr_result_formatter.py` `format_medicine_bag_result`). 복약안내 쪽 조제일자를 먼저 쓰고, 못 읽었으면 영수증 쪽을 씁니다. 질병분류기호는 항상 `null`, 병원명은 못 읽으면 `null`입니다.
- OCR 원문(마스킹본 포함)과 식별정보는 돌려주지 않습니다 (NFR-SEC-007).
- 실패하면 `OcrError` 하위 예외를 던집니다. `OcrInputError`(사진 형식)는 5번에서 `422`, 나머지는 `502`가 됩니다.
- 결과 약 dict는 `medication.ocr_value_snapshot`에 그대로 저장되어 `name_review`, `low_fields`, `low_confidence`, 약봉투 약효, 가이드가 읽습니다.

### OCR `judge_ocr_confidence(result) -> dict`

`{"level": "OK"|"REVIEW"|"RETAKE", "min_confidence": float|null, "low_confidence_count": int}`. 기준은 5번 표와 같습니다(0.6 미만 또는 약 0개 → `RETAKE`, 0.8 미만 → `REVIEW`).

### 가이드 `generate_guide(child, prescription, medications) -> dict` (`app/services/guide/service.py`)

| 인자 | 서버가 넘기는 값 |
| --- | --- |
| `child` | `{birth_date, weight_kg, allergies}` (이름은 넘기지 않음. 나이는 모듈이 처방일 기준으로 계산) |
| `prescription` | `{prescription_id, prescription_date, hospital_name, diagnosis_user_input, symptom_notes, source_type, diagnosis_extracted, diagnosis_extracted_unchecked}` (`diagnosis_extracted`는 보호자가 확인한 기호만, 확인하지 않았으면 `null`이고 기호는 `diagnosis_extracted_unchecked`에 있음. 둘 다 LLM에 보내지 않음. 생성 근거에는 둘 중 있는 값을 보여 줌) |
| `medications` | 확정된 약 목록. 약마다 `medication_id`, `name`, `name_on_prescription`, `insurance_code`(조회용, 위 7번 규칙), `item_seq`, `picked_ingredient`, 용법·용량 필드, `route`, `dosage_form`, 약봉투 약국 안내 |

- 반환값은 6절 `detail` 형식이고, 서버가 `to_view()`로 `fe-12` 형식으로 바꿔 저장합니다.
- LLM은 환경변수 `LLM_MODEL`로 정하고(기본 `claude-haiku-5-5`) 호출당 25초 제한입니다. 호출이 실패하거나 답 형식이 틀리면(약 목록이 처방과 다름 포함) 1번 더 시도하고, 그래도 안 되면 기본 가이드(`status: "fallback"`)를 만듭니다. SDK 자체 재시도는 끕니다(`max_retries=0`).
- LLM 키는 환경변수 `ANTHROPIC_API_KEY`입니다.

### 용법·용량이 빈 약의 처리

확정 단계에서 `name`·`route`·`dosage_form` 외에는 비워도 됩니다. 어느 모듈도 빈 값을 추정해 채우지 않습니다.

| 빈 값 | 가이드 | 복약 알림·체크 |
| --- | --- | --- |
| `dose_per_time` | 1회 양을 안내하지 않음 | 영향 없음 |
| `daily_count` | 복용 횟수를 안내하지 않음 | 먹는 때가 없어 알림·체크 대상에서 빠짐 |
| `total_days` | 복용 기간을 안내하지 않음 | 알림·체크 대상에서 빠짐 |

### 원본 사진 자동 정리 (`app/services/prescription_image.py`)

서버가 켜져 있는 동안 `PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS`(기본 600초)마다 돕니다.

- 확정했는데 키가 남은 처방 → 사진을 지움
- 확정하지 않은(`OCR_DONE`) 처방 → 올린 지 7일이 지나면 사진과 키만 지움 (처방·약은 그대로)
- 24시간마다 DB 어느 처방도 가리키지 않는 사진(저장한 지 24시간 지난 것)을 지움. 로컬 저장소와 S3 모두
- 여러 서버 프로세스가 함께 돌면 Redis 잠금으로 한 번에 하나만 정리

## 12. 처방 상태와 에러

### 처방 상태

```
(OCR 성공 시 행 생성) OCR_DONE → CONFIRMED → GUIDE_DONE
                                    ↑    │
                                    └────┘ 확정은 여러 번 가능, 가이드 생성 실패 시 CONFIRMED 유지
```

| 상태 | 바뀌는 시점 | 가능한 일 |
| --- | --- | --- |
| `OCR_DONE` | 5번에서 행이 만들어질 때 | 상세 조회(원본 사진 포함), 확정, 삭제 |
| `CONFIRMED` | 7번 확정 | 재확정, 가이드 생성, 알림·복약 체크, 삭제 |
| `GUIDE_DONE` | 8번 가이드 저장 | 가이드 조회, 챗봇, 알림·복약 체크, 삭제. 재확정 불가(`409`) |

`UPLOADED`·`FAILED`는 DB 값 목록에만 있고 쓰지 않습니다.

### 상태 코드

| 코드 | 의미 | 예 |
| --- | --- | --- |
| 200 / 201 / 204 | 성공 | 삭제·구독은 `204`(본문 없음) |
| 400 | 필수값 누락, 탈퇴 비밀번호 불일치, 인증번호 틀림 | 이메일·이미지·약 이름 빠짐, 인증번호·초대 PIN 틀림(남은 횟수 안내) |
| 401 | 로그인·인증 필요 | 토큰 없음·만료, 로그인 실패, 카카오 티켓 만료, 돌보미 PIN 틀림·세션 없음 |
| 403 | 허용되지 않은 동작 | 데모 계정 탈퇴, 동의 없는 아이의 처방·건강기록·집 약 등록, 허용하지 않은 `Origin`, 돌보미가 공유받지 않은 약 체크 |
| 404 | 없거나 남의 데이터 | 다른 보호자의 자녀, 가이드 없음, 데모 로그인 꺼짐, 활성 구독 없음 |
| 409 | 중복·상태 충돌 | 가입된 이메일, 중복 자녀, 확정 전 가이드·병명 고치기·알림·체크, 가이드 없는 챗봇, 가이드 생성 후 재확정 |
| 410 | 만료·사용 불가 | 인증번호 만료·5번 틀림, 만료되거나 쓴 링크(아이 동의·초대·돌보미·의뢰서) |
| 422 | 형식·규칙 위반 | 날짜 형식, 나이 제한, 동의 없음, 약 목록 비어 있음, 파일 형식·용량 오류, PDF 열기 실패, OCR 신뢰도 부족 |
| 429 | 너무 잦은 요청 | 인증번호 1분 안에 다시 요청, 가입 인증번호 1시간에 5번 초과, 돌보미 PIN 5번 틀림 |
| 500 | 처리하지 못한 서버 오류 | |
| 502 | 외부 호출 실패 | OCR 오류, 가이드 실패·60초 초과, 챗봇 실패·30초 초과, 탈퇴 때 카카오 연결 해제 실패 |
| 503 | 서버 설정 없음 | VAPID 키·카카오 관리자 키 미설정, 인증번호 메일 발송 실패·SMTP 미설정 |

### 에러 메시지 문구 (`detail`)

아래는 서버가 돌려주는 문구입니다. `detail`이 문자열인 행은 FE가 그대로 보여 줍니다. `422(목록)` 행은 문구가 목록 항목의 `msg` 안에 `"Value error, "` 앞말과 함께 들어 있고, 화면에 어떻게 보이는지는 1절 "입력 오류 처리"를 따릅니다.

| API | 코드 | 상황 | `detail` |
| --- | --- | --- | --- |
| 공통 | 400 | 필수값 누락 | 필수 항목을 입력해 주세요: {빠진 필드 이름} |
| 공통 | 401 | 토큰 없음·만료 | 로그인이 필요해요. |
| 공통 | 404 | 내 자녀가 아님 | 자녀 정보를 찾을 수 없어요. |
| 공통 | 404 | 내 처방전이 아님 | 처방전을 찾을 수 없어요. |
| 공통 | 500 | 처리하지 못한 오류 | 서버에서 알 수 없는 오류가 발생했어요. |
| 1 회원가입 | 400 | 인증 토큰·약관 동의 누락 | 필수 항목을 입력해 주세요: email_verification_token (또는 agreements, agreements.terms_version 등) |
| 1 회원가입 | 409 | 이미 가입된 이메일 | 이미 가입된 이메일이에요. |
| 1 회원가입 | 422 | 비밀번호 길이 | 비밀번호는 8~64자로 입력해 주세요. |
| 1 회원가입 | 422 | 만 19세 미만 | 만 19세 이상만 가입할 수 있어요. |
| 1 회원가입 | 422 | 약관 버전이 서버의 지금 버전과 다름 | 약관이 바뀌었어요. 새로고침해 주세요. |
| 1 회원가입 | 422 | 인증 토큰이 없는 값·다른 이메일 것·만료·이미 씀 | 이메일 인증을 다시 해 주세요. |
| 1 회원가입 | 422(목록) | 휴대전화 형식 | 휴대전화 번호 형식이 맞지 않아요. (`msg` 안) |
| 1-1 이메일 인증번호 보내기 | 409 | 이미 가입된 이메일 | 이미 가입된 이메일이에요. |
| 1-1 이메일 인증번호 보내기 | 429 | 1분 안에 다시 요청 | 인증번호는 1분에 한 번만 다시 받을 수 있어요. 잠시 뒤 다시 시도해 주세요. |
| 1-1 이메일 인증번호 보내기 | 429 | 1시간에 5번 넘게 요청 | 인증번호를 너무 여러 번 받았어요. 1시간 뒤에 다시 받아 주세요. |
| 1-1 이메일 인증번호 보내기 | 503 | 메일을 보내지 못함 | 인증번호 메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요. |
| 1-2 이메일 인증번호 확인 | 400 | 번호가 맞지 않음 | 인증번호가 맞지 않아요. N번 더 입력할 수 있어요. |
| 1-2 이메일 인증번호 확인 | 410 | 번호가 만료됐거나 없음, 이미 확인함 | 인증번호가 만료됐어요. 인증번호를 다시 받아 주세요. |
| 1-2 이메일 인증번호 확인 | 410 | 5번 틀림 | 인증번호를 5번 틀렸어요. 인증번호를 다시 받아 주세요. |
| 2 로그인 | 401 | 이메일·비밀번호 불일치 | 이메일 또는 비밀번호가 맞지 않아요. |
| A1 데모 로그인 | 404 | 꺼짐·데모 계정 없음 | 데모 로그인을 사용할 수 없어요. |
| A3 탈퇴 | 400 | 비밀번호 불일치 | 비밀번호가 맞지 않아요. |
| A3 탈퇴 | 403 | 데모 계정 | 데모 계정은 탈퇴할 수 없어요. |
| A3 탈퇴 | 502 | 카카오 연결 해제 실패 | 카카오 연결 해제에 실패했어요. 다시 시도해주세요. |
| A3 탈퇴 | 503 | 카카오로 연결된 회원인데 `KAKAO_ADMIN_KEY` 미설정 | 카카오 연결 해제 설정을 확인해주세요. |
| K3, K4, K5 카카오 | 401 | 티켓 쿠키 없음 | 카카오 인증을 다시 진행해주세요. |
| K3, K4, K5 카카오 | 401 | 티켓 만료 | 카카오 인증이 만료되었습니다. |
| K3, K4 카카오 | 401 | 처리 중에 티켓이 만료됐거나 이미 씀 | 이미 사용되었거나 만료된 인증입니다. |
| K3, K4, K5 카카오 | 403 | 허용하지 않은 `Origin` | 허용되지 않은 인증 요청입니다. |
| K3, K4, K5 카카오 | 409 | 같은 티켓을 처리하는 중 | 인증 요청을 처리 중입니다. 잠시 후 다시 시도해주세요. |
| K4, K5 카카오 | 409 | 이미 연결된 카카오 계정 | 이미 연결된 카카오 계정입니다. |
| K4 카카오 연결 | 409 | 이미 카카오가 연결된 회원 | 이미 카카오 계정이 연결된 회원입니다. |
| K4 카카오 연결 | 409 | 동시에 연결함 | 이미 연결된 계정입니다. |
| K6 카카오 웹훅 | 400 | 잘못된 값 | 잘못된 웹훅 요청 |
| K6 카카오 웹훅 | 401 | 키 불일치 | 인증 실패 |
| K6 카카오 웹훅 | 403 | `app_id` 불일치 | 앱 정보 불일치 |
| K6 카카오 웹훅 | 500 | DB 오류 | 카카오 연결 해제 처리 실패 |
| K6 카카오 웹훅 | 503 | 키·앱 번호 미설정 | 카카오 웹훅 설정 오류 |
| I1, I2, I7 초대·아이 바꾸기 | 404 | 내 아이가 아닌 아이가 섞임 | 아이를 찾을 수 없어요. |
| I1, I2, I11 초대 | 409 | 부보호자 5명 | 부보호자는 5명까지 연결할 수 있어요. |
| I1 초대 만들기 | 409 | 대기 중인 초대 5개 | 아직 수락되지 않은 초대가 5개예요. 쓰지 않는 초대를 취소한 뒤 다시 만들어 주세요. |
| I2, I5 링크 바꾸기·취소 | 404 | 수락·취소됐거나 남의 초대 | 아직 수락되지 않은 초대를 찾을 수 없어요. |
| I3 PIN 새로 받기 | 404 | 새로 받을 수 없는 초대 | 이 초대는 PIN을 새로 받을 수 없어요. 링크가 만료됐거나 PIN을 5번 틀렸다면 '링크 바꾸기'로 새로 만들어 주세요. |
| I7, I8, I9 부보호자 관리 | 404 | 연결된 부보호자가 아님 | 연결된 부보호자를 찾을 수 없어요. |
| I10, I11 초대 열기·수락 | 404 | 없는 링크 | 초대 링크를 찾을 수 없어요. 주소를 다시 확인해 주세요. |
| I10, I11 초대 열기·수락 | 410 | 링크 만료 | 만료된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요. |
| I10, I11 초대 열기·수락 | 410 | 이미 사용됨 | 이미 사용된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요. |
| I10, I11 초대 열기·수락 | 410 | 취소됨 | 취소된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요. |
| I10, I11 초대 열기·수락 | 410 | PIN 5번 틀림 | PIN을 5번 틀려서 쓸 수 없는 초대 링크예요. 보호자에게 새 링크를 요청해 주세요. |
| I10, I11 초대 열기·수락 | 410 | 고른 아이가 모두 삭제됨 | 공유할 아이가 더 이상 없어요. 보호자에게 새 링크를 요청해 주세요. |
| I11 초대 수락 | 400 | 내가 만든 링크 | 내 아이의 초대 링크는 수락할 수 없어요. |
| I11 초대 수락 | 400 | PIN 시간 지남 | PIN 시간이 지났어요. 보호자에게 새 PIN을 요청해 주세요. |
| I11 초대 수락 | 400 | PIN 틀림 | PIN이 맞지 않아요. {남은 횟수}번 더 틀리면 이 링크는 쓸 수 없어요. |
| I11 초대 수락 | 409 | 이미 모두 공유받음 | 이미 공유받고 있는 아이들이에요. |
| T1, T2 돌보미 링크 | 404 | 내 아이가 아님 | 아이를 찾을 수 없어요. |
| T1 돌보미 링크 만들기 | 409 | 살아 있는 링크 5개 | 공유 링크는 아이당 최대 5개까지 만들 수 있어요. |
| T1 돌보미 링크 만들기 | 422 | 오늘이 아닌 날짜 | 오늘의 복약 정보만 공유할 수 있어요. |
| T1 돌보미 링크 만들기 | 422 | 이름표가 공백 | 보호자 이름표를 입력해 주세요. |
| T1 돌보미 링크 만들기 | 422 | 필요시 약·이 아이의 약이 아님 | 공유할 수 없는 약이에요. |
| T1 돌보미 링크 만들기 | 422 | 확정 전 처방 | 확정된 처방만 공유할 수 있어요. |
| T1 돌보미 링크 만들기 | 422 | 복용 기간 밖 | 복용 기간이 아닌 약이에요. |
| T1 돌보미 링크 만들기 | 422 | 먹는 때가 아님 | 올바르지 않은 복약 시간대예요. |
| T3 돌보미 링크 끊기 | 404 | 없거나 이미 끊음 | 공유 링크를 찾을 수 없어요. |
| T4, T5, T7 돌보미 | 403 | 허용하지 않은 `Origin` | 허용되지 않은 요청이에요. |
| T4-T7 돌보미 | 404 | 없는 링크·맞지 않는 세션 | 유효하지 않은 공유 링크예요. |
| T4-T7 돌보미 | 410 | 만료·해제 | 만료되거나 해제된 공유 링크예요. |
| T6, T7 돌보미 | 410 | 링크 날짜가 오늘이 아님 | 오늘의 복약 공유 링크를 다시 받아 주세요. |
| T4 돌보미 링크 열기 | 409 | 다른 브라우저에서 인증함 | 이미 인증된 링크예요. 기존 브라우저를 이용하거나 보호자에게 새 링크를 요청해 주세요. |
| T4, T5 돌보미 | 429 | PIN 5번 틀림 | PIN 인증이 잠겼어요. 보호자에게 새 링크를 요청해 주세요. |
| T5 돌보미 PIN | 401 | PIN 틀림 | PIN 번호가 올바르지 않아요. 남은 인증 횟수: {남은 횟수}회 |
| T5 돌보미 PIN | 409 | 이미 쓴 PIN | 이미 사용된 PIN이에요. 기존 브라우저에서 접속하거나 보호자에게 새 링크를 요청해 주세요. |
| T6, T7 돌보미 | 401 | 세션 쿠키 없음 | PIN 인증이 필요해요. |
| T7 돌보미 체크 | 403 | 공유하지 않은 약·먹는 때 | 공유되지 않은 복약 항목이에요. |
| T7 돌보미 체크 | 403 | 다른 사람의 기록 취소 | 다른 분이 먹였다고 남긴 기록은 취소할 수 없어요. |
| T7 돌보미 체크 | 404 | 약이 지워짐 | 약을 찾을 수 없어요. |
| 3, 11 자녀 | 400 | 이름·생년월일 비움 | 필수 항목을 입력해 주세요: name (또는 birth_date) |
| 3 자녀 등록 | 422 | 동의 없음(`false`) | 보호자 동의 3가지에 모두 동의해 주세요. |
| 3, 11 자녀 | 422 | 만 19세 이상 | 만 19세 미만 자녀만 등록할 수 있어요. |
| 3, 11 자녀 | 422 | 미래 생년월일 | 생년월일을 다시 확인해 주세요. |
| 3, 11 자녀 | 422 | 체중 범위 밖 | 체중은 0.5~150kg 사이로 입력해 주세요. |
| 3, 11 자녀 | 409 | 이름·생년월일 같은 아이 | 이미 등록된 아이가 있어요. |
| 11 자녀 수정 | 403 | 건강정보 동의 철회 중 알레르기·특이사항 저장 | 건강정보 처리 동의가 없어 알레르기·특이사항을 저장할 수 없어요. 아이 정보에서 다시 동의해 주세요. |
| C2 동의 철회 | 409 | 철회할 동의 없음 | 철회할 건강정보 동의가 없어요. |
| C3 다시 동의 | 409 | 이미 동의 중 | 이미 건강정보 처리에 동의했어요. |
| C4 아이 동의 링크 | 409 | 만 14세 미만 | 만 14세 미만 아이는 보호자 동의만 있으면 돼요. |
| C4 아이 동의 링크 | 409 | 이미 동의함 | 아이가 이미 동의했어요. |
| C5, C6 아이 동의 | 404 | 없는 링크 | 동의 링크를 찾을 수 없어요. 주소를 다시 확인해 주세요. |
| C5, C6 아이 동의 | 410 | 만료 | 만료된 동의 링크예요. 보호자에게 새 링크를 요청해 주세요. |
| C5, C6 아이 동의 | 410 | 이미 씀 | 이미 동의를 마친 링크예요. |
| C6 아이 동의 | 422 | 한 항목이라도 `false` | 개인정보·건강정보 두 항목에 모두 동의해야 PillyMate를 쓸 수 있어요. |
| C7, C8 법정대리인 확인 | 409 | 확인이 필요 없거나 이미 함 | 법정대리인 확인이 필요하지 않거나 이미 확인했어요. |
| 5 처방전 등록, 21 약봉투 더하기 | 403 | 건강정보 동의 없음 | 건강정보 처리 동의가 없어 처방을 올릴 수 없어요. 아이 정보에서 다시 동의해 주세요. |
| 5 처방전 등록, 21 약봉투 더하기 | 403 | 법정대리인 확인 전 | 법정대리인 확인이 끝나지 않아 처방을 올릴 수 없어요. 가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요. |
| 5 처방전 등록, 21 약봉투 더하기, H2 건강기록, 23 집 약 적기 | 403 | 만 14세 이상 본인 동의 전 | 만 14세 이상 아이는 본인 동의가 필요해요. 아이 정보에서 '아이 동의 받기'를 눌러 주세요. |
| 5 처방전 등록, 21 약봉투 더하기 | 422 | 파일 형식·빈 파일·PDF 헤더 불일치 | jpg, png 사진이나 PDF만 올릴 수 있어요. |
| 5 처방전 등록, 21 약봉투 더하기 | 422 | 원본 파일 10MB 초과 | 10MB 이하 파일만 올릴 수 있어요. |
| 5 처방전 등록, 21 약봉투 더하기 | 422 | PDF 열기·첫 장 변환 실패 | PDF를 열지 못했어요. 비밀번호가 없는 PDF인지 확인해 주세요. |
| 5 처방전 등록 | 422 | 신뢰도 부족 (`code: OCR_LOW_CONFIDENCE`) | 사진이 흐릿해서 약 정보를 정확히 읽지 못했어요. 밝은 곳에서 처방전이나 약봉투 전체가 나오게 다시 찍어 주세요. |
| 5 처방전 등록 | 502 | OCR 실패 | 처방전을 읽지 못했어요. 다시 찍어 주세요. |
| 21 약봉투 더하기 | 409 | 약봉투로 올린 처방 | 약봉투로 올린 처방에는 약봉투를 더할 수 없어요. 처방전으로 올린 처방에서 더해 주세요. |
| 21 약봉투 더하기 | 409 | 확정한 처방 | 확인을 마친 처방에는 약봉투를 더할 수 없어요. |
| 21 약봉투 더하기 | 409 | 이미 더함 | 이 처방에는 약봉투를 이미 더했어요. |
| 21 약봉투 더하기 | 422 | 같은 약이 하나도 없음 | 약봉투의 약을 처방전에서 하나도 찾지 못했어요. 같은 처방으로 받은 약봉투인지 확인해 주세요. |
| 7 처방 확정 | 409 | 가이드 생성 후 재확정 | 가이드를 만든 처방은 수정할 수 없어요. |
| 7 처방 확정 | 422 | 약 목록 비어 있음 | 약을 1개 이상 입력해 주세요. |
| 7 처방 확정 | 422 | `as_needed`인데 `daily_count` 있음 | 필요할 때 먹는 약은 하루 복용 횟수를 비워 주세요. |
| 7 처방 확정 | 422 | 다른 처방의 `medication_id`·중복 | 이 처방에 없는 약이 포함돼 있어요. |
| 7 처방 확정 | 422 | 허가정보에 없는 `item_seq` | 목록에 없는 약이 있어요. 약을 다시 골라 주세요. |
| 7 처방 확정 | 422 | 이름 확인 안 됨 | 약 이름을 확인해 주세요: {이름, …} |
| 7 처방 확정 | 422 | 기호가 있는데 `diagnosis_codes_checked` 없음 | 처방전에 적힌 병이 이번 처방과 맞는지 골라 주세요. |
| 7-1 병명 고치기 | 409 | 확정 전 처방 | 확정한 처방만 병명을 고칠 수 있어요. 처방 확인 화면에서 확정해 주세요. |
| 7-1 병명 고치기 | 502 | 가이드를 다시 만들지 못함 | 가이드를 만들지 못했어요. 다시 시도해 주세요. |
| 8 가이드 생성 | 409 | 확정 전 처방 | 처방을 먼저 확정해 주세요. |
| 8 가이드 생성 | 409 | 만드는 동안 병명이 바뀜 | 가이드를 만드는 동안 병명이 바뀌었어요. 가이드를 다시 만들어 주세요. |
| 8 가이드 생성 | 502 | 가이드 실패·60초 초과 | 가이드를 만들지 못했어요. 다시 시도해 주세요. |
| 9 가이드 조회 | 404 | 가이드 없음 | 아직 만든 가이드가 없어요. |
| H2 건강기록 남기기 | 403 | 건강정보 동의 없음 | 건강정보 처리 동의가 없어 건강기록을 남길 수 없어요. 아이 정보에서 다시 동의해 주세요. |
| H2 건강기록 남기기 | 403 | 법정대리인 확인 전 | 법정대리인 확인이 끝나지 않아 건강기록을 남길 수 없어요. 가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요. |
| H2 건강기록 남기기 | 422 | 오늘보다 뒤 | 다녀온 날은 오늘이거나 지난 날이어야 해요. |
| H3 건강기록 지우기 | 404 | 없거나 남의 기록 | 건강기록을 찾을 수 없어요. |
| R1 의뢰서 만들기 | 400 | 증상·보호자 이름 공백 | 필수 항목을 입력해 주세요: symptom (또는 guardian_name) |
| R1 의뢰서 만들기 | 409 | 이미 먹였다고 체크함 | 이미 먹였다고 체크한 약이에요: {약 이름} {먹는 때} |
| R1 의뢰서 만들기 | 409 | 이미 의뢰한 약 | 이미 보낸 투약의뢰서에 같은 날 같은 때로 들어 있는 약이에요: {약 이름} {먹는 때} |
| R1 의뢰서 만들기 | 422 | 휴대전화 형식 | 휴대전화 번호 형식이 맞지 않아요. |
| R1, R7 의뢰서·확인서 | 422 | 서명이 PNG가 아님 | 서명을 다시 해 주세요. |
| R1 의뢰서 만들기 | 422 | 약 없음 | 맡길 약을 1개 이상 골라 주세요. |
| R1 의뢰서 만들기 | 422 | 지난 날짜 | 지난 날짜로는 투약의뢰서를 만들 수 없어요. |
| R1 의뢰서 만들기 | 422 | 같은 약·먹는 때 두 번 | 같은 약·먹는 때가 두 번 들어 있어요. |
| R1 의뢰서 만들기 | 422 | 이 아이의 약이 아님 | 이 아이의 처방에 없는 약이 포함돼 있어요. |
| R1 의뢰서 만들기 | 422 | 확정 전 처방 | 확정하지 않은 처방의 약은 맡길 수 없어요: {약 이름} |
| R1 의뢰서 만들기 | 422 | 정해진 먹는 때 없음 | 정해진 먹는 때가 없는 약(필요할 때 먹는 약 등)은 넣을 수 없어요: {약 이름} |
| R1 의뢰서 만들기 | 422 | 먹는 때가 아님 | 이 약을 먹이는 때가 아니에요: {약 이름} {먹는 때} |
| R1 의뢰서 만들기 | 422 | 복용 기간 밖 | 복용 기간이 아닌 날이에요: {약 이름} |
| R1 의뢰서 만들기 | 422 | 1회 양 없음 | 1회 용량이 처방에 없어 의뢰서에 넣을 수 없어요: {약 이름} |
| R1 의뢰서 만들기 | 422 | 투약 방법 없음 | 투약 방법이 처방에 없어 의뢰서에 넣을 수 없어요: {약 이름} |
| R3, R4, R5 의뢰서 | 404 | 없거나 남의 의뢰서 | 투약의뢰서를 찾을 수 없어요. |
| R4 링크 새로 만들기 | 409 | 이미 확인서를 받음 | 선생님이 이미 투약확인서를 보내서 새 링크를 만들 수 없어요. |
| R4 링크 새로 만들기 | 409 | 링크 마감 지남 | 투약일 다음 날이 지나 새 링크를 만들 수 없어요. |
| R6, R7 의뢰서 링크 | 404 | 없거나 막힌 링크 | 링크를 찾을 수 없어요. 보호자에게 링크를 다시 받아 주세요. |
| R6, R7 의뢰서 링크 | 410 | 기간 지남 | 링크 사용 기간이 지났어요. 보호자에게 링크를 다시 받아 주세요. |
| R7 투약확인서 | 400 | 선생님 이름 공백 | 필수 항목을 입력해 주세요: teacher_name |
| R7 투약확인서 | 409 | 이미 보냄 | 이미 투약확인서를 보냈어요. |
| R7 투약확인서 | 409 | 투약일 전 | 투약일({월}월 {일}일)부터 결과를 보낼 수 있어요. 지금은 의뢰서만 볼 수 있어요. |
| R7 투약확인서 | 422 | 결과 누락·중복 | 의뢰서의 약마다 결과를 하나씩 골라 주세요. |
| R7 투약확인서 | 422 | 시간·용량 없음 | {약 이름}({먹는 때}) 투약 시간과 용량을 적어 주세요. |
| R7 투약확인서 | 422 | 사유 없음 | {약 이름}({먹는 때}) 미투약 사유를 적어 주세요. (일부 투약이면 '일부 투약 사유') |
| R7 투약확인서 | 422 | 당일에 지금보다 늦은 시간 | {약 이름}({먹는 때}) 투약 시간이 지금보다 늦어요. 실제로 먹인 시간을 적어 주세요. |
| 14 챗봇 | 409 | 가이드 없음 | 가이드를 먼저 만들어 주세요. |
| 14 챗봇 | 502 | 답변 실패·30초 초과 | 답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요. |
| 16 알림 변경 | 409 | 확정 전 처방 | 처방을 먼저 확정해 주세요. |
| 16 알림 변경 | 422 | 알림 없는 먹는 때 | 알림을 보낼 수 없는 먹는 때예요: {먹는 때} |
| 16 알림 변경 | 422 | 시각 형식 | 알림 시각은 08:30처럼 입력해 주세요. |
| 16 알림 변경 | 422 | 같은 시각 두 개 | 먹는 때마다 다른 시각을 골라 주세요. |
| 18 복약 체크 | 409 | 확정 전 처방 | 처방을 먼저 확정해 주세요. |
| 18 복약 체크 | 422 | 항목 없음 | 체크할 약을 1개 이상 보내 주세요. |
| 18 복약 체크 | 422 | 미래 날짜 | 앞으로 먹일 약은 미리 체크할 수 없어요. |
| 18 복약 체크 | 422 | 이 처방에 없는 약 | 이 처방에 없는 약이 포함돼 있어요. |
| 18 복약 체크 | 422 | 먹는 때가 아님 | 이 약을 먹이는 때가 아니에요: {약 이름} {먹는 때} |
| 18 복약 체크 | 422 | 복용 기간 밖 | 복용 기간이 아닌 날이에요: {약 이름} |
| 23 집 약 적기 | 403 | 건강정보 동의 없음 | 건강정보 처리 동의가 없어 집에서 쓰는 약을 적을 수 없어요. 아이 정보에서 다시 동의해 주세요. |
| 23 집 약 적기 | 403 | 법정대리인 확인 전 | 법정대리인 확인이 끝나지 않아 집에서 쓰는 약을 적을 수 없어요. 가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요. |
| 23 집 약 적기 | 422(목록) | 이름이 비었음 | 약 이름을 적어 주세요. (`msg` 안) |
| 23 집 약 적기 | 422(목록) | `item_seq`에 숫자가 아닌 글자 | 품목기준코드는 숫자만 보내 주세요. (`msg` 안) |
| 23 집 약 적기 | 422 | 시작일이 오늘보다 뒤 | 사용하기 시작한 날은 오늘이나 그 전이어야 해요. |
| 23-1 집 약 고치기 | 422 | 그만 먹인 날이 시작일보다 앞 | 그만 먹인 날은 시작한 날과 같거나 그 뒤여야 해요. |
| 23-1 집 약 고치기·지우기 | 404 | 이 아이의 약이 아님 | 집에서 쓰는 약을 찾을 수 없어요. |
| N2 필요시 약 기록 | 409 | 확정 전 처방 | 처방을 먼저 확정해 주세요. |
| N2 필요시 약 기록 | 409 | 하루 최대 횟수·간격 (`code: AS_NEEDED_LIMIT`) | `detail`이 객체. `message`를 보여 줌 |
| N2 필요시 약 기록 | 422 | 이 처방에 없는 약 | 이 처방에 없는 약이 포함돼 있어요. |
| N2 필요시 약 기록 | 422 | 필요시 약이 아님 | 필요할 때 먹는 약만 이렇게 기록할 수 있어요: {약 이름} |
| N3 필요시 약 기록 지우기 | 404 | 없거나 볼 수 없는 기록 | 복용 기록을 찾을 수 없어요. |
| P2 구독 | 422(목록) | 허용하지 않는 푸시 주소 | 지원하지 않는 푸시 주소예요. (`msg` 안) |
| P1, P4 푸시 | 503 | VAPID 키 미설정 | 알림 설정이 아직 준비되지 않았어요. |
| P4 테스트 | 404 | 활성 구독 없음 | 알림 받기를 먼저 켜 주세요. |

## 13. 확인이 필요한 부분

코드를 그대로 적었지만, 팀이 정하거나 고쳐야 할 수 있는 부분입니다.

| # | 내용 | 현재 코드 |
| --- | --- | --- |
| 1 | 7번 확정 응답의 약 형식이 6번 상세와 다름 | 확정은 `dtos/prescriptions.MedicationResponse`, 상세는 `dtos/prescription_registration.RegisteredMedication`(`low_confidence`·`name_review` 등). 약효(`efficacy {label, atc_code, source}`)는 두 응답과 복약 돌보미 화면이 같은 함수(`prescription_query.efficacies_of`)로 찾는다 |
| 2 | (해결) 6번 상세의 `item_seq`·`ingredient` | 상세 응답에도 넣어, 확정한 처방을 다시 확정해도 고른 제품이 지워지지 않음(#246) |
| 3 | (해결) 알림 시각에 맞춘 웹 푸시 자동 발송 | `app/services/push_scheduler.py`가 매분 `medication_alarm`을 보고 보냄. 알림 시각이 30분 넘게 지난 것은 보내지 않음. FE는 P1-P4를 모두 씀(`frontend/src/api/webPush.js`) |
| 4 | 가이드 내용의 키가 camelCase | `guide_content`의 화면용 키(`asNeeded`, `howTo`, `medTips`, `allergyNotice`, `ageNotes`, `careAccess`, `careLinks`)만 camelCase. 공통 규칙(`snake_case`)과 다름 |
| 5 | 등록 API 전체의 OCR 시간 제한 | v1.0은 "30초를 넘으면 502"였지만, 지금은 CLOVA 요청 하나에 25초 제한만 있고 등록 전체 제한은 없음 |
| 6 | 필요시 약의 `max_daily_count` 필수 여부 | v1.0은 "`as_needed: true`면 `max_daily_count` 필수(없으면 400)"였지만, 서버는 검사하지 않음 (FE만 검사) |
| 7 | 확정에서 처방일·병원명을 비울 수 없음 | 처방일(`null`)·병원명(`null` 또는 빈 문자열)은 기존 값을 그대로 둠. 증상(`symptom_notes`)은 `null`이면 유지, 빈 문자열이면 빈 문자열로 저장됨 |
| 9 | 원본 사진 고아 정리 | 로컬 저장소와 S3 모두 24시간마다 정리. S3는 IAM에 `s3:ListBucket`(prefix `prescriptions/`)이 있어야 하고, 없으면 그 차례는 로그만 남김 |
| 10 | 가이드를 만든 뒤 아이 정보를 고치면 가이드와 챗봇이 다른 말을 할 수 있음 | 가이드는 한 번 만들면 다시 만들지 않고 기존 것을 돌려줌(8번). 단, 7-1번으로 병명·증상을 고치면 그때의 아이 정보로 다시 만듦. 챗봇(14번)은 가이드가 아니라 지금 DB의 아이 정보(체중·알레르기·생년월일)를 씀(`app/services/chat/service.py`). 가이드 생성 후 처방 수정 불가(`409`)는 v1.0 부록 A 14번의 팀 결정이라 현행 정책으로 유지. **논의 거리: 아이 정보가 바뀌었을 때 가이드 재생성을 허용할지** |
| 11 | 배포 nginx의 업로드 크기·대기 시간 | `infra/nginx/`의 설정 3개 `location /api/`에 `client_max_body_size 11m`(10MB + multipart 여유, #103)과 `proxy_read_timeout 90s`(서버 가이드 제한 60초, FE 대기 90초)를 넣음. 10MB를 넘는 사진은 5번의 `422`, 가이드 시간 초과는 8번의 `502`로 답함. 실제 서버의 nginx 설정이 저장소와 같은지는 배포 때 확인 |

## 부록 A. v1.0 대비 변경 사항

### 새로 생긴 API

| # | API | v1.0 |
| --- | --- | --- |
| A3 | `DELETE /me` 회원 탈퇴 | 없음 |
| 11, 12 | `PATCH`·`DELETE /children/{child_id}` | 9절 "1차 이후"에 있던 것을 구현 |
| 13 | `DELETE /prescriptions/{prescription_id}` | 9절 "1차 이후"에 있던 것을 구현 |
| K1-K6 | 카카오 로그인·연결·가입·연결 해제 웹훅 | 2차 기능이었음 → 구현 |
| C1-C8 | 자녀 동의·철회·아이 본인 동의·법정대리인 확인 | 없음 |
| I1-I11 | 부보호자 초대·관리 | 없음 |
| T1-T7 | 복약 돌보미 링크 | 없음 |
| 20, R1-R7 | 투약의뢰서 칸 채우기·보내기·투약확인서 | 공유 링크는 선택 기능이었음 → 구현 |
| N1-N3 | 필요시 약 복용 기록 | 없음 |
| 14 | `POST /prescriptions/{prescription_id}/chat` | 9절 "1차는 화면만" → 구현 |
| 15, 16 | 복약 알림 조회·변경 | P 항목 자리만 있었음 |
| 17, 18 | 복약 체크 조회·저장 | 9절 "선택 기능" → 구현 |
| P1~P4 | 웹 푸시 공개 키·구독·해제·테스트 | `/push/tokens` 외 (상세 없음) → 실제 경로로 정리 |
| 19 | `GET /drugs/search` | 없음 |
| 21 | `POST /prescriptions/{prescription_id}/pill-bag` 처방전에 약봉투 더하기 | 없음 (처방 1건 = 문서 1장이었음) |
| H1-H3 | 직접 남긴 건강기록 목록·남기기·삭제 | 없음 (화면에만 있었음) |
| 7-1 | `PUT /prescriptions/{prescription_id}/diagnosis` 확정한 처방의 병명·증상 고치기 | 없음 |
| 22 | `GET /children/{child_id}/medication-interactions` 함께 먹는 약 확인 | 없음 |
| 23, 23-1, 23-2 | 집에서 함께 먹이는 약 목록·적기·고치기·지우기·주의점 | 없음 |

### 기존 API에서 바뀐 것

| # | 항목 | v1.0 | v2.0 |
| --- | --- | --- | --- |
| 0절 | 원본 사진 삭제 | 가이드 생성 시 | **확정 시**. 6번 `image_url`은 `OCR_DONE`일 때만 |
| 1절 | 쿼리 파라미터 | 없음 | 17·19·20·22번, K2·N1·R2·T6에서 씀 |
| 1절 | 상태 코드 | 400·401·404·409·422·502 | + 302·303(카카오), 403·410·429·500·503 |
| 3, 4 | 자녀 | `gender` 없음, 목록은 4개 필드 | `gender`(선택) 추가, 목록도 전체 필드, 이름·생년월일 중복 `409` |
| 3, 11 | 자녀 나이 | 만 18세 미만 | 만 19세 미만 (12/4 결정, 코드 반영) |
| 5, 6 | 약 항목 | `low_confidence`는 5번만 | 5·6번 모두 `low_confidence`, `ocr_corrected_name`, `name_before_correction`, `name_review`, `name_review_reason`, `low_fields`, `unit_inferred` |
| 5 | 사진 형식 오류 | 파일 형식만 | 빈 파일, OCR이 형식을 읽지 못한 경우도 `422` |
| 7 | 요청 | 약 필드만 | 약마다 `item_seq`, `name_checked` 추가 |
| 7 | 에러 | | `422` 중복 `medication_id`, 없는 `item_seq`, 이름 미확인 추가 |
| 7 | 응답 | "6번과 같은 형식" | 약 항목 형식이 다름 (13절 1번) |
| 5, 7 | 병명 | 필수 | 선택. 모르면 `null`로 저장하고 그대로 가이드를 만듦. 증상 버튼(`symptoms`)과 기호 확인(`diagnosis_codes_checked`) 추가 |
| 5, 21 | 올리는 파일 | jpg·png | jpg·png·pdf(첫 장만) |
| 7 | `max_daily_count` | 필요시 약이면 필수(400) | 서버는 검사하지 않음 (13절 6번) |
| 8 | `guide_content` | 최상위 키 5개 고정 | `fe-12` 화면 형식 + `detail`(원래 결과) |
| 8 | 처리 순서 | 가이드 저장 후 사진 삭제 | 생성 전에 남은 사진을 지움 (보통 확정 때 이미 지워짐) |
| 5, 6, 7 | 응답 | 질병분류기호는 `diagnosis_extracted` 문자열만 | `diagnosis_codes`(기호마다 쉬운 병명·공식 병명·이름을 가져온 기호·`known`) 추가. 21번 응답도 6번 형식이라 함께 받음 |
| 10 | 목록 | | `source_type` 추가 |
| 11절 | `run_ocr()` | 기본 필드 | `name_correction`, `unit_source`, `confidence_before_correction`, `field_confidence`, `pharmacy_info` 추가 |
| 11절 | `generate_guide()` 입력 | child `{age_months, weight_kg, allergies, notes}` | child `{birth_date, weight_kg, allergies}`, prescription에 처방일·병원·근거 필드 추가 |

## 부록 B. 아직 없는 기능

성격에 따라 두 가지로 나눴습니다.

### B-1. 실제 미구현

화면이나 흐름에는 자리가 있는데 서버 API·동작이 없는 것입니다.

지금은 없습니다. 예전에 여기 있던 건강기록 저장(H1-H3), 필요시 약 기록(N1-N3), 알림 시각 자동 발송(13절 3번)은 모두 구현했습니다.

### B-2. 설계·정책상 보류

만들지 않기로 했거나, 만들려면 먼저 정책·설계를 정해야 하는 것입니다.

| 기능 | 지금 동작과 결정할 것 | 근거 |
| --- | --- | --- |
| 확인 화면 임시 저장 | 확정 전에 고친 값은 화면 메모리에만 둠. 의료 정보를 브라우저에 남기지 않으려는 의도이며, 서버에 저장하려면 새 설계가 필요함 | `frontend/src/screens/fe2Draft.js` |
| `GET /children/{child_id}` 자녀 상세 | v1.0 9절에 있었지만 만들지 않음. 목록(4번)이 같은 필드를 모두 주므로 대신 씀 | `docs/specifications/PillyMate_API_명세서_v1.0.md:473` |
| 구글 로그인 | 2차 기능 (11/24 결정). 카카오는 구현함(K1-K6) | `docs/specifications/PillyMate_API_명세서_v1.0.md:475` |
| 챗봇 대화 저장 | 30일 저장, 물어본 사람만 봄 (12/23). 답을 만들 때 볼 앞 대화는 FE가 `history`로 보냄 | `app/services/chat/history.py` |