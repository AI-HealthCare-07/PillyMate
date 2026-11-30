# PillyMate 1차 MVP API 명세서 v1.0 (제출본)

2026-11-24 · 작성: BE-1 강선영 · 기준: BE-2 초안(11/20)과 AI-2 v0.2(11/19)를 통합한 v0.3, 보완 사항 반영, 팀 채택

## 개요

1차 MVP는 **핵심 API 10개**로 로그인 → 자녀 등록 → 처방전 등록·OCR → 처방 확정 → 가이드 생성까지 연결합니다. 인증은 BE-1, 나머지 핵심 API는 BE-2가 구현합니다. 시연에 필요한 추가 API 2개(데모 로그인, 내 정보)는 BE-1이 함께 구현합니다.

## 0. 확정 사항

| 항목 | 결정 | 확정일 |
| --- | --- | --- |
| 회원가입 항목 | 이메일·비밀번호·**이름·성별·생년월일·휴대전화 번호** (여섯 항목 모두 필수). 처음 네 항목(이메일·비밀번호·이름·생년월일)은 11/20에 확정했고, 성별·휴대전화는 가입 화면(S-01)에 맞춰 11/25 추가 | 11/20, 11/25 변경 |
| 오래 걸리는 요청 | **동기 처리** (OCR 최대 30초, 가이드 최대 60초) | 11/20 |
| 자녀 등록 연령 | **만 18세 미만 미성년자**만 등록 가능 (NFR-SEC-004) | 11/24 결정 (근거: 11/17 회의록) |
| 원본 이미지 보관 | **가이드 생성 시 삭제**, 가이드를 만들지 않은 사진은 **7일 뒤 자동 삭제** (NFR-SEC-007) | 11/23 채택 |
| 로그인 방식 | 1차는 이메일·비밀번호 로그인과 데모 로그인. 소셜 로그인(카카오·구글)은 2차 | 11/24 결정 |
| 웹 푸시 알림 | **1차 포함**. 알림 API는 2절 P 항목에 자리를 두고, 상세 명세는 추가 작성 | 11/24 결정 |

## 1. 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 기본 주소 | 로컬 `http://127.0.0.1:8000/api/v1`, 배포 주소는 BE-1이 확정 (HTTPS) |
| 데이터 형식 | JSON (처방전 등록만 `multipart/form-data`), 필드 이름은 DB와 같은 `snake_case` |
| 인증 | 회원가입·로그인·데모 로그인 외 모든 API는 헤더에 `Authorization: Bearer <access_token>` |
| 토큰 | 유효시간 12시간, 리프레시 토큰 없음. 로그아웃은 FE가 토큰을 삭제하는 것으로 처리 |
| 권한 | 내 자녀·내 처방전만 조회·수정. 남의 데이터는 `404` (존재 여부를 알리지 않음) |
| 에러 형식 | `{"detail": "한국어 메시지"}` (FastAPI 기본). 메시지는 "~해요" 말투로 통일. API별 문구는 8절 |
| 입력 오류 코드 | **필수값 누락은 `400`**, 형식·규칙 위반(날짜 형식, 나이 제한, 파일 형식 등)은 `422` (11/24 결정) |
| 날짜·시각 | 날짜 `YYYY-MM-DD`, 일시 ISO 8601 + KST (`2026-11-20T10:30:00+09:00`) |
| ID | 모두 정수 (DB AUTO_INCREMENT) |
| DB | MySQL 8.0 · Tortoise ORM(asyncmy 드라이버) · aerich 마이그레이션 (저장소 기존 세팅 기준) |
| 오래 걸리는 요청 | **동기 처리.** OCR 최대 30초, 가이드 최대 60초. 넘으면 `502` |
| 명세 확인 | 서버 실행 후 `/docs`(Swagger)에서 실제 요청·응답 확인 |

FastAPI는 필수값 누락도 기본으로 422를 보내므로, BE-1이 `RequestValidationError` 공통 예외 처리기를 둡니다. 오류 중 하나라도 `type`이 `missing`이면 `400`과 `{"detail": "필수 항목을 입력해 주세요: email, name"}`처럼 빠진 필드 이름을 담은 문자열로 응답합니다. 그 밖의 자동 검증 오류는 기본 그대로 `422`이며 `detail`이 목록(`[{"loc": [...], "msg": "..."}]`)으로 옵니다. FE는 `detail`이 문자열이면 그대로, 목록이면 "입력 내용을 확인해 주세요."로 보여 줍니다.

### 경로 파라미터

| 이름 | 타입 | 설명 |
| --- | --- | --- |
| `child_id` | 정수 | 로그인한 보호자의 자녀 ID. 남의 자녀면 `404` |
| `prescription_id` | 정수 | 로그인한 보호자 자녀의 처방전 ID. 남의 처방전이면 `404` |

1차 API에는 쿼리 파라미터가 없습니다.

### 동기 처리 구현 메모

| 담당 | 할 일 |
| --- | --- |
| BE-1 | 배포 서버(nginx) 대기 시간 90초 이상 (기본 60초면 가이드 생성 중 연결이 끊김) |
| BE-2 | OCR·가이드 API는 `async def`가 아닌 `def`로 작성. `async def` 안에서 오래 걸리는 호출을 하면 다른 사용자의 요청까지 함께 멈춤. `def`로 쓰면 FastAPI가 별도 스레드에서 처리 |
| FE-1·FE-2 | 요청 타임아웃 90초 이상, 기다리는 동안 로딩 화면 표시(NFR-PERF-001), 생성 중 버튼 비활성화(중복 요청 방지) |

## 2. API 목록

| # | 메서드 | 경로 | 기능 | 인증 | 담당 | 우선순위 | 화면 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | POST | `/auth/signup` | 회원가입 | 불필요 | BE-1 | P0 | S-01 |
| 2 | POST | `/auth/login` | 로그인, 토큰 발급 | 불필요 | BE-1 | P0 | S-01 |
| 3 | POST | `/children` | 자녀 등록 | 필요 | BE-2 | P1 | S-02 |
| 4 | GET | `/children` | 내 자녀 목록 | 필요 | BE-2 | P1 | S-02, S-03 |
| 5 | POST | `/prescriptions` | 처방전 이미지 등록 + OCR | 필요 | BE-2 | P1 | S-03 |
| 6 | GET | `/prescriptions/{prescription_id}` | 처방전 상세 (OCR 결과, 원본 이미지 주소) | 필요 | BE-2 | P1 | S-04 |
| 7 | PUT | `/prescriptions/{prescription_id}/confirm` | 보호자 수정본 확정 + 병명 저장 | 필요 | BE-2 | P1 | S-04 |
| 8 | POST | `/prescriptions/{prescription_id}/guide` | 가이드 생성 | 필요 | BE-2 | P1 | S-05 |
| 9 | GET | `/prescriptions/{prescription_id}/guide` | 가이드 조회 | 필요 | BE-2 | P1 | S-05 |
| 10 | GET | `/children/{child_id}/prescriptions` | 자녀별 처방전 목록 (이력) | 필요 | BE-2 | P2 | S-07 |
| A1 | POST | `/auth/demo-login` | 시연용 데모 계정 로그인 | 불필요 | BE-1 | P1 | S-01 |
| A2 | GET | `/me` | 내 정보 | 필요 | BE-1 | P2 | 공통 |
| P | POST 외 | `/push/tokens` 외 알림 API (P1~P6) | 웹 푸시 알림. 상세 요청·응답은 추가 작성 필요 | 필요 | 담당 협의 | P1 | S-03, S-05 |

가이드는 처방전과 1:1 관계이므로 처방전 경로 아래에 둡니다.

## 3. 인증 API (BE-1)

### 1. `POST /auth/signup` 회원가입

여섯 항목 모두 필수입니다. `gender`는 `MALE` 또는 `FEMALE`이고, `phone_number`는 `010-1234-5678`, `01012345678`, `+821012345678` 형식을 받아 **숫자만(`01012345678`)** 저장합니다.

```json
// 요청
{ "email": "parent@example.com", "password": "pilly1234!", "name": "김보호", "gender": "FEMALE", "birth_date": "1990-05-14", "phone_number": "010-1234-5678" }

// 응답 201
{ "guardian_id": 1, "email": "parent@example.com", "name": "김보호", "birth_date": "1990-05-14", "gender": "FEMALE", "phone_number": "01012345678" }
```

- 비밀번호 8~64자, bcrypt 해시로 저장
- 이메일은 소문자로 바꿔 저장 (대소문자 구분 없이 로그인)
- 만 19세 미만이면 `422` "만 19세 이상만 가입할 수 있어요." (NFR-SEC-005)
- `gender`가 `MALE`·`FEMALE`이 아니거나 `phone_number` 형식이 맞지 않으면 `422`
- 에러: `400` 필수값 누락, `409` 이미 가입된 이메일, `422` 이메일 형식·비밀번호 규칙·날짜 형식·나이 제한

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

- `child_count`가 0이면 FE-1은 처방전 업로드 대신 자녀 등록(S-02)으로 보냅니다.
- 에러: `401` 이메일 또는 비밀번호 불일치 (어느 쪽이 틀렸는지 알려 주지 않음)

### A1. `POST /auth/demo-login` 데모 로그인

요청 본문 없음. 미리 넣어 둔 데모 보호자(DATA-SAMPLE-004)로 로그인하며, 응답은 로그인과 같습니다. 배포 환경에서는 환경변수 `DEMO_LOGIN_ENABLED=false`로 끌 수 있고, 꺼져 있으면 `404`입니다.

### A2. `GET /me` 내 정보

```json
// 응답 200
{ "guardian_id": 1, "email": "parent@example.com", "name": "김보호", "birth_date": "1990-05-14", "gender": "FEMALE", "phone_number": "01012345678", "created_at": "2026-11-20T10:00:00+09:00" }
```

앱을 다시 열었을 때 저장된 토큰이 유효한지 확인하는 데 씁니다. `401`이면 로그인 화면으로 보냅니다.

## 4. 자녀 API (BE-2)

### 3. `POST /children` 자녀 등록

`name`, `birth_date`, `consent_agreed` 필수, 나머지 선택. 체중 단위는 kg입니다.

```json
// 요청
{ "name": "민준", "birth_date": "2021-03-02", "consent_agreed": true, "weight_kg": 18.5, "allergies": "계란", "notes": "열성 경련 이력 있음" }

// 응답 201
{
  "child_id": 3, "name": "민준", "birth_date": "2021-03-02", "weight_kg": 18.5,
  "allergies": "계란", "notes": "열성 경련 이력 있음", "created_at": "2026-11-20T10:30:00+09:00"
}
```

- 미래 생년월일이면 `422`
- `consent_agreed`는 USER-003의 동의 3항목을 모두 체크했을 때만 `true`로 보냅니다. 화면(FE-1)에서 3개 중 하나라도 빠지면 등록 버튼이 비활성화됩니다. 서버는 `true`일 때 동의 시각을 `child.consent_agreed_at`에 저장하고, `false`이면 `422`를 반환합니다.
- 만 18세 이상이면 `422` (자녀 등록 연령: 만 18세 미만 미성년자, 11/24 결정)
- `weight_kg`는 0.5~150
- 에러: `400` 필수값 누락(`consent_agreed` 자체가 없는 경우 포함), `401` 로그인 필요, `422` 날짜 형식 오류·동의 없음(`false`)·나이 제한·체중 범위

### 4. `GET /children` 내 자녀 목록

로그인한 보호자의 자녀만 등록 순서대로 반환합니다. 없으면 `[]`.
11/25 구현: 처방 올리기 화면이 알레르기를 보여 주므로 각 항목은 3번 응답과 같은 값(`allergies`, `notes`, `created_at` 포함)을 돌려줍니다.

```json
// 응답 200
[ { "child_id": 3, "name": "민준", "birth_date": "2021-03-02", "weight_kg": 18.5 } ]
```

에러: `401` 로그인 필요

## 5. 처방전 API (BE-2 + AI-1)

약 항목(`medications`) 필드는 AI-1의 OCR 결과 형식(7절)과 같습니다.

### 5. `POST /prescriptions` 처방전 등록 + OCR

`multipart/form-data`

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `child_id` | O | 어느 자녀의 처방인지 |
| `source_type` | O | `PRESCRIPTION`(처방전) 또는 `PILL_BAG`(약봉투) |
| `image` | O | jpg·png, 10MB 이하 |
| `diagnosis_user_input` | | 병명. 여기서 비어 있어도 확정 단계에서 필수 |
| `symptom_notes` | | 증상·특이사항 |

처리 순서 (요청 하나 안에서 끝나며 최대 30초):
1. `child_id`가 내 자녀인지 확인 → 아니면 `404`
2. 형식·용량 검사 → 아니면 `422`
3. S3 저장 (BE-1 `upload_image()`, 키 `prescriptions/{child_id}/{무작위값}.jpg`)
4. AI-1 `run_ocr()` 호출 (OCR 원문은 모듈 안에서만 쓰고 버림)
5. 신뢰도 판정 `judge_ocr_confidence()` — 가장 낮은 약 신뢰도가 0.6 미만이거나 약을 하나도 못 읽으면 저장하지 않음 (아래)
6. 판정을 통과하면 `prescription`(`status = OCR_DONE`)과 `medication` 행 저장. 정리된 항목만 저장하고 OCR 원문·마스킹 원문은 저장하지 않음 (11/25 변경)
7. 6번과 같은 형식에 `ocr_confidence`를 더해 응답 `201`

- OCR이 실패하거나 30초를 넘기면 **처방 행을 만들지 않고**, S3 이미지도 삭제한 뒤 `502`를 응답합니다. FE-2는 "다시 찍기"를 보여 줍니다.
- 신뢰도 판정 (11/24 멘토링 3절 기준, 11/25 반영. 기준값은 실제 촬영 사진으로 다시 확인 필요):

  | 가장 낮은 약 `confidence` | `ocr_confidence.level` | 처리 |
  | --- | --- | --- |
  | 0.8 이상 | `OK` | 저장 → S-04 확인 |
  | 0.6 이상 ~ 0.8 미만 | `REVIEW` | 저장, 0.8 미만 약은 `low_confidence: true` → S-04에서 강조해 직접 수정 |
  | 0.6 미만 또는 약 0개 | (저장 안 함) | 처방 행을 만들지 않고 이미지 삭제 → `422 {"detail": ..., "code": "OCR_LOW_CONFIDENCE"}` → FE-2는 다시 찍기 모달 |

  ```json
  // 응답 201에 추가되는 값
  "ocr_confidence": { "level": "REVIEW", "min_confidence": 0.78, "low_confidence_count": 1 },
  "medications": [{ "...": "6번과 같음", "low_confidence": true }]
  ```
- 서버 로그에 OCR 원문을 남기지 않습니다.
- 에러: `400` 필수값 누락(`child_id`·`source_type`·`image`), `401` 로그인 필요, `404` 내 자녀가 아님, `422` 파일 형식·용량 오류 또는 신뢰도 부족(`code: OCR_LOW_CONFIDENCE`), `502` OCR 실패·시간 초과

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
  "diagnosis_user_input": null,
  "symptom_notes": null,
  "image_url": "https://...(presigned URL, 10분 유효)",
  "has_guide": false,
  "created_at": "2026-11-20T10:30:00+09:00",
  "medications": [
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
      "is_user_edited": false,
      "efficacy": { "label": "해열진통제", "atc_code": "N02BE01", "source": "mfds_atc" }
    }
  ]
}
```

- `efficacy`는 홈 '오늘 먹을 약' 배지에 쓰는 약효 분류입니다. 확실하지 않으면 `null`이고, FE는 `label`만 보여 줍니다.
  - `source`: `mfds_atc`(식약처 허가정보 ATC 코드로 찾음) · `mfds_ingredient`(ATC가 없어 주성분으로 찾음) ·
    `pharmacy_bag`(약봉투에 약국이 인쇄한 분류, `atc_code`는 `null`. 2026-11-30 추가)
  - 약봉투 약은 인쇄된 분류가 있으면 식약처 조회 없이 그 분류를 씁니다. 보호자가 확정 화면에서 약 이름을 바꾼 약은 쓰지 않습니다.
  - 약국마다 분류 낱말이 달라, 같은 약도 처방전(`mfds_atc`)과 약봉투(`pharmacy_bag`)의 `label`이 다를 수 있습니다 (예: 맥시부펜시럽 `해열진통소염제` / `해열진통제`).
- `diagnosis_extracted`는 처방전의 질병분류기호이며 **참고용**입니다. 병명으로 쓰지 않습니다 (요구사항 v1.4).
- `image_url`은 S-04에서 원본과 대조할 때만 씁니다. 다음 경우에는 presigned URL을 만들지 않고 `null`로 응답합니다.
  - 가이드 생성 후 원본을 지워 `image_storage_key`가 `NULL`인 경우
  - `created_at`으로부터 7일이 지난 경우. 7일 자동 삭제는 S3 Lifecycle Rule(`prescriptions/` 경로, 7일)로 처리하므로 DB의 `image_storage_key`는 남아 있을 수 있습니다. 서버는 키 존재 여부가 아니라 생성일 기준으로 판단합니다.
- `image_url`이 `null`이면 FE-2는 S-04에서 원본 대신 "원본 사진은 보관 기간(7일)이 지나 삭제됐어요." 안내를 보여 줍니다. 확정(7번)과 가이드 생성(8번)은 이미지 없이도 그대로 진행됩니다.
- `confidence`가 0.8 미만인 약은 S-04에서 강조합니다 (5번 신뢰도 판정).
- 환자 성명·주민등록번호는 응답에 포함하지 않습니다. OCR 원문은 마스킹본도 저장하지 않습니다 (11/25 변경).
- 에러: `401` 로그인 필요, `404` 없거나 내 처방전이 아님

### 7. `PUT /prescriptions/{prescription_id}/confirm` 처방 확정

보호자가 고친 최종 약 목록과 병명을 통째로 보냅니다. 서버는 기존 목록을 이 내용으로 바꾸고 `status = CONFIRMED`로 변경합니다. `medication_id`가 없는 항목은 새로 추가하고, 빠진 항목은 삭제합니다.

```json
// 요청
{
  "prescription_date": "2026-11-19",
  "hospital_name": "행복소아과의원",
  "diagnosis_user_input": "목감기, 접촉성 피부염",
  "symptom_notes": "밤에 기침이 심함",
  "medications": [
    { "medication_id": 41, "name": "타이레놀현탁액", "dose_per_time": 5.0, "unit": "mL",
      "daily_count": null, "total_days": 3, "as_needed": true, "max_daily_count": 4,
      "usage": "열날 때", "route": "ORAL", "dosage_form": "SYRUP" },
    { "medication_id": null, "name": "리도멕스크림", "dose_per_time": null, "unit": null,
      "daily_count": 2, "total_days": 7, "as_needed": false, "max_daily_count": null,
      "usage": "하루 2번 바르기", "route": "EXTERNAL", "dosage_form": "CREAM" }
  ]
}
// 응답 200: 6번과 같은 형식, status = "CONFIRMED"
```

검증 규칙:
- 상태가 `OCR_DONE` 또는 `CONFIRMED`일 때만 가능. 이미 가이드가 생성됐으면(`GUIDE_DONE`) `409`
- `diagnosis_user_input` 필수, 없거나 빈 문자열이면 `400` (DB에도 CHECK 제약)
- 약은 1개 이상 (비어 있으면 `422`). 각 약은 `name`·`route`·`dosage_form` 필수 (없으면 `400`)
- `as_needed: true`이면 `max_daily_count` 필수 (없으면 `400`), `daily_count`는 `null` (값이 있으면 `422`)
- `route: "EXTERNAL"`(외용제)이면 `dose_per_time`을 가이드에서 "한 번에 바를 양"으로 안내하지 않음 (NFR-SAFE-004)
- 요청의 `medication_id`가 이 처방의 약이 아니면 `422` (다른 처방의 약은 고칠 수 없음)
- `is_user_edited`는 확정할 때마다 **`ocr_value_snapshot`(최초 OCR 값)과 비교**해 다시 계산합니다. 직전 확정값과 비교하지 않습니다. 재확정에서 OCR 값으로 되돌리면 `false`로 돌아갑니다.
- `ocr_value_snapshot`은 5번에서 OCR 결과로 한 번 저장한 뒤 바꾸지 않습니다. 보호자가 새로 추가한 약(`medication_id: null`)은 스냅숏이 `null`이고 `is_user_edited: true`입니다.
- 약 목록 교체와 상태 변경은 한 트랜잭션으로 처리 (중간에 실패하면 모두 원래대로)
- 에러: `400` 병명 누락·약 필수 필드 누락, `401` 로그인 필요, `404` 없거나 내 처방전이 아님, `409` 이미 가이드가 생성된 처방, `422` 약 목록 비어 있음·값 규칙 위반·다른 처방의 `medication_id`

### 10. `GET /children/{child_id}/prescriptions` 처방전 목록 (P2)

S-07 이력 화면용이며 최신순으로 반환합니다. 없으면 `[]`.

```json
// 응답 200
[
  { "prescription_id": 12, "status": "GUIDE_DONE", "prescription_date": "2026-11-19",
    "diagnosis_user_input": "목감기, 접촉성 피부염", "hospital_name": "행복소아과의원",
    "medication_count": 2, "created_at": "2026-11-20T10:30:00+09:00" }
]
```

에러: `401` 로그인 필요, `404` 내 자녀가 아님

## 6. 가이드 API (BE-2 + AI-2)

### 8. `POST /prescriptions/{prescription_id}/guide` 가이드 생성

요청 본문 없음. 서버가 DB에서 자녀 정보·확정 처방·병명을 조회해 AI-2 모듈에 넘기고, 결과를 저장한 뒤 돌려줍니다. 최대 60초.

```json
// 응답 201 (새로 생성) / 200 (이미 있어 기존 것 반환)
{
  "guide_id": 7,
  "prescription_id": 12,
  "created_at": "2026-11-20T10:31:00+09:00",
  "guide_content": {
    "summary": "...",
    "medications": [ ... ],
    "warning_signs": [ ... ],
    "care_tips": [ ... ],
    "disclaimer": "..."
  }
}
```

처리 순서:
1. 상태가 `CONFIRMED` 또는 `GUIDE_DONE`인지 확인 → 아니면 `409` (확정 전 OCR 결과로는 만들지 않음, NFR-SAFE-003)
2. 이미 가이드가 있으면 새로 만들지 않고 `200`과 기존 가이드 반환
3. AI-2 `generate_guide()` 호출
4. `guide` 저장과 `status = GUIDE_DONE` 변경을 **한 트랜잭션**으로 처리
5. S3 원본 이미지 삭제 (0절 보관 정책)
6. `201`로 응답

- LLM이 실패해도 AI-2 모듈이 기본 가이드를 반환하므로 대개 성공합니다. 모듈 자체가 실패하거나 60초를 넘기면 상태는 `CONFIRMED`를 유지하고 `502`를 응답합니다. FE는 "다시 만들기"(8번 재호출)를 보여 줍니다.
- 같은 처방에 요청이 동시에 두 번 들어오면(버튼을 두 번 누른 경우) `guide.prescription_id`의 UNIQUE 제약으로 하나만 저장됩니다. 저장에 실패한 쪽은 오류 대신 먼저 저장된 가이드를 `200`으로 받습니다.
- 에러: `401` 로그인 필요, `404` 없거나 내 처방전이 아님, `409` 아직 확정되지 않은 처방, `502` LLM 실패·시간 초과

### 9. `GET /prescriptions/{prescription_id}/guide` 가이드 조회

응답 `200`은 8번과 같은 형식입니다. 에러: `401` 로그인 필요, `404` 가이드가 아직 없거나 내 처방전이 아님

### `guide_content` 형식

최상위 키는 아래 5개로 고정이며 (11절), 5개 모두 항상 포함됩니다. 키 이름·순서를 바꾸거나 키를 더하려면 AI-2·FE-1이 함께 합의합니다. 각 키 안의 세부 형식은 AI-2 가이드 JSON 스키마를 따릅니다.

| 키 | 내용 | 비고 |
| --- | --- | --- |
| `summary` | 이번 처방 요약 | |
| `medications` | 약별 복용 안내 (확정된 약 목록 기준) | 용량은 처방 확정값만 사용 (NFR-SAFE-002) |
| `warning_signs` | 바로 병원에 가야 하는 신호 | FE-1은 **항상 보이도록** 표시 (NFR-SAFE-001) |
| `care_tips` | 생활 관리 팁 | |
| `disclaimer` | "의료진의 진단·처방을 대신하지 않습니다"라는 안내 | FE-1은 **항상 보이도록** 표시 (NFR-SAFE-001) |

LLM이 실패해 기본 가이드를 반환할 때도 같은 5개 키를 모두 채웁니다. FE는 키가 없을 때를 따로 처리하지 않고 이 구조를 그대로 파싱합니다.

## 7. 내부 모듈 (HTTP 아님, BE-2가 함수로 호출)

### AI-1 `run_ocr(image_bytes, source_type) -> dict`

```json
{
  "prescription_date": "2026-11-19",
  "hospital_name": "행복소아과의원",
  "diagnosis_extracted": "J06",
  "medications": [
    { "name": "타이레놀현탁액", "name_before_correction": null,
      "name_on_prescription": "타이레놀현탁액(아세트아미노펜)/100(1)mL/병",
      "insurance_code": "648500030", "dose_per_time": 5.0, "unit": "mL",
      "daily_count": 3, "total_days": 3, "max_daily_count": null, "as_needed": false,
      "usage": "식후 30분", "route": "ORAL", "dosage_form": "SYRUP", "confidence": 0.93 }
  ]
}
```

- 모르는 값은 `null`입니다. 약봉투는 병원명·처방일·질병분류기호가 없을 수 있습니다.
- `name_before_correction`: 약 이름 철자를 고쳤을 때 OCR이 읽은 원래 이름. 고치지 않았으면 `null`입니다.
- `name_on_prescription`: 처방전 약에만 붙습니다. 괄호 속 성분과 포장 단위까지 든 처방전의 원래 이름입니다. 약 정보 찾기에서 `name`(화면용, 괄호를 뗌)으로 성분을 모를 때 괄호 속 성분을 읽는 데 씁니다. 약봉투 결과에는 이 칸이 없습니다.
- 필요시 약의 `usage`에는 약봉투 복용법·주의사항에 인쇄된 복용 간격 문구를 그대로 붙입니다 (예: `"필요시 간격 4시간"`, `"필요시 4~6시간 간격"`). 범위를 줄이거나 숫자를 바꿔 쓰지 않고, 효능 칸과 다른 약과의 간격 문장(`"철분제와는 2시간 간격"`)은 넣지 않습니다.
- OCR 원문은 함수 안에서 파서에만 쓰고 밖으로 내보내지 않습니다. 결과에는 식별정보가 들어갈 자리가 없습니다 (NFR-SEC-007).
- 신뢰도 판정은 같은 모듈의 `judge_ocr_confidence(result)`로 합니다 (5번).
- 실패하면 예외를 던집니다. BE-2는 30초 타임아웃 안에서 호출합니다.

### AI-2 `generate_guide(child, prescription, medications) -> dict`

| 인자 | BE-2가 넘기는 값 |
| --- | --- |
| `child` | `{ "age_months", "weight_kg", "allergies", "notes" }` (이름·생년월일은 넘기지 않음) |
| `prescription` | `{ "prescription_id", "diagnosis_user_input", "symptom_notes" }` |
| `medications` | 확정된 약 목록 (7번 요청의 `medications` + `medication_id`) |

- 반환값은 `guide_content` 그대로 저장합니다. 스키마 검증(최상위 5개 키 포함 여부)은 모듈 안에서 끝냅니다.
- 모듈 안에서 LLM 재시도는 1회이며 호출당 25초 제한을 둡니다. 실패하면 기본 가이드를 반환합니다. 전체 60초 안에 끝냅니다.
- LLM 키는 환경변수 `ANTHROPIC_API_KEY`로 설정합니다 (BE-1이 배포 환경에 설정).
- `weight_kg`는 참고용입니다. 가이드에서 체중으로 용량을 계산해 안내하지 않으며, 용량은 처방 확정값만 사용합니다 (NFR-SAFE-002).

### 용법·용량이 빈 약의 폴백 기준 (11/24 리뷰 반영안, 팀 확인 필요)

확정 단계에서 `name` 외 필드는 비워도 되므로, 정기 복용약(`as_needed: false`)도 `dose_per_time`·`daily_count`·`total_days`가 `null`일 수 있습니다. 어느 모듈도 빈 값을 추정해 채우지 않습니다.

| 빈 값 | 가이드 (AI-2) | 웹 푸시 알림 (P1~P6) | 화면 (FE) |
| --- | --- | --- | --- |
| `dose_per_time` | 1회 양을 안내하지 않고 "처방전·약봉투에 적힌 양을 확인해 주세요" | 알림 문구에 양을 넣지 않음 | S-04에서 경고 표시 (확정은 막지 않음) |
| `daily_count` | 복용 횟수를 안내하지 않고 처방전·약봉투 확인 안내 | 이 약은 알림 자동 생성 대상에서 제외 | S-04 경고, S-05에 "알림을 만들 수 없는 약" 표시 |
| `total_days` | 복용 기간을 안내하지 않음 | 이 약은 알림 자동 생성 대상에서 제외 (종료일을 알 수 없음) | S-04 경고 |

- 알림 자동 생성은 `as_needed: false`이면서 `daily_count`와 `total_days`가 모두 있는 약만 대상으로 합니다. 웹 푸시 상세 명세(P1~P6)를 쓸 때 이 기준을 따릅니다.
- 필요시 복용약(`as_needed: true`)은 원래 `daily_count`가 `null`이며 정기 알림 대상이 아닙니다.

## 8. 처방 상태와 에러 코드

처방 상태는 아래 순서로만 바뀝니다.

```
(OCR 성공 시 행 생성) OCR_DONE → CONFIRMED → GUIDE_DONE
                                    ↑    │
                                    └────┘ 가이드 생성 실패 시 CONFIRMED 유지
```

| 상태 | 바뀌는 시점 |
| --- | --- |
| `OCR_DONE` | 5번에서 이미지 저장과 OCR이 끝나고 행이 만들어질 때 |
| `CONFIRMED` | 7번에서 약 목록·병명 확정. 병명이 없으면 이 상태가 될 수 없음 |
| `GUIDE_DONE` | 8번에서 가이드 저장 |

| 코드 | 의미 | 예 |
| --- | --- | --- |
| 400 | 필수값 누락 | 이메일·병명·이미지·약 이름 빠짐 |
| 401 | 로그인 필요 | 토큰 없음·만료 |
| 404 | 없거나 남의 데이터 | 다른 보호자의 자녀 조회 |
| 409 | 중복·상태 충돌 | 가입된 이메일, 확정 전 가이드 요청, 가이드 생성 후 재확정 |
| 422 | 형식·규칙 위반 | 날짜 형식, 나이 제한, 동의 없음, 약 목록 비어 있음, 파일 형식·용량 |
| 502 | 외부 호출 실패 | OCR 30초·가이드 60초 초과, OCR·LLM 오류 |

### 에러 메시지 문구 (`detail`)

FE는 아래 문구를 그대로 보여 줍니다. 자동 검증 `422`(목록)는 FE가 "입력 내용을 확인해 주세요."로 바꿔 보여 줍니다.

| API | 코드 | 상황 | `detail` |
| --- | --- | --- | --- |
| 공통 | 400 | 필수값 누락 | 필수 항목을 입력해 주세요: {빠진 필드 이름} |
| 공통 | 401 | 토큰 없음·만료 | 로그인이 필요해요. |
| 공통 | 502 | 그 밖의 외부 호출 실패 | 잠시 후 다시 시도해 주세요. |
| 1 회원가입 | 409 | 이미 가입된 이메일 | 이미 가입된 이메일이에요. |
| 1 회원가입 | 422 | 비밀번호 길이 | 비밀번호는 8~64자로 입력해 주세요. |
| 1 회원가입 | 422 | 만 19세 미만 | 만 19세 이상만 가입할 수 있어요. |
| 2 로그인 | 401 | 이메일·비밀번호 불일치 | 이메일 또는 비밀번호가 맞지 않아요. |
| A1 데모 로그인 | 404 | 데모 로그인 꺼짐 | 데모 로그인을 사용할 수 없어요. |
| 3 자녀 등록 | 422 | 동의 없음(`false`) | 보호자 동의 3가지에 모두 동의해 주세요. |
| 3 자녀 등록 | 422 | 만 18세 이상 | 만 18세 미만 자녀만 등록할 수 있어요. |
| 3 자녀 등록 | 422 | 미래 생년월일 | 생년월일을 다시 확인해 주세요. |
| 3 자녀 등록 | 422 | 체중 범위 밖 | 체중은 0.5~150kg 사이로 입력해 주세요. |
| 5, 10 | 404 | 내 자녀가 아님 | 자녀 정보를 찾을 수 없어요. |
| 5 처방전 등록 | 422 | 파일 형식 | jpg 또는 png 사진만 올릴 수 있어요. |
| 5 처방전 등록 | 422 | 10MB 초과 | 10MB 이하 사진만 올릴 수 있어요. |
| 5 처방전 등록 | 422 | 신뢰도 0.6 미만·약 0개 (`code: OCR_LOW_CONFIDENCE`) | 사진이 흐릿해서 약 정보를 정확히 읽지 못했어요. 밝은 곳에서 처방전이나 약봉투 전체가 나오게 다시 찍어 주세요. |
| 5 처방전 등록 | 502 | OCR 실패·30초 초과 | 처방전을 읽지 못했어요. 다시 찍어 주세요. |
| 6, 7, 8, 9 | 404 | 없거나 내 처방전이 아님 | 처방전을 찾을 수 없어요. |
| 7 처방 확정 | 409 | 가이드 생성 후 재확정 | 가이드를 만든 처방은 수정할 수 없어요. |
| 7 처방 확정 | 422 | 약 목록 비어 있음 | 약을 1개 이상 입력해 주세요. |
| 7 처방 확정 | 422 | `as_needed`인데 `daily_count` 있음 | 필요할 때 먹는 약은 하루 복용 횟수를 비워 주세요. |
| 7 처방 확정 | 422 | 다른 처방의 `medication_id` | 이 처방에 없는 약이 포함돼 있어요. |
| 8 가이드 생성 | 409 | 확정 전 처방 | 처방을 먼저 확정해 주세요. |
| 8 가이드 생성 | 502 | 가이드 실패·60초 초과 | 가이드를 만들지 못했어요. 다시 시도해 주세요. |
| 9 가이드 조회 | 404 | 가이드 없음 | 아직 만든 가이드가 없어요. |

## 9. 1차 이후 (범위 밖)

| 경로 (안) | 기능 | 비고 |
| --- | --- | --- |
| `GET·PATCH·DELETE /children/{child_id}` | 자녀 상세·수정·삭제 | 요구사항 USER-003. 삭제 시 처방·가이드·S3 이미지 함께 삭제 |
| `DELETE /prescriptions/{prescription_id}` | 이력 삭제 | 요구사항 MED-002 |
| 소셜 로그인 (카카오·구글) | 2차 기능. 1차는 이메일·비밀번호와 데모 로그인 (0절) | 11/24 결정 |
| `POST /prescriptions/{id}/chat` | 챗봇 | 1차는 화면만 |
| 복약 체크, 공유 링크, 투약의뢰서 | 선택 기능 | 요구사항 선택 기능 |

## 10. 이 명세를 위해 필요한 DB 변경

| 변경 | 쓰는 API | 담당 |
| --- | --- | --- |
| `guardian.name`, `guardian.birth_date` 추가 | 1, 2, A1, A2 | BE-2 (스키마) |
| `guardian.gender`, `guardian.phone_number` 추가 (NULL 허용: 이전 가입자·데모 계정) | 1, A2 | BE-1 (마이그레이션 4번) |
| `medication.route`, `medication.dosage_form` 추가 | 5, 6, 7, 8 | BE-2 |
| `medication.ocr_value_snapshot`, `medication.is_user_edited` 추가 | 6, 7 | BE-2 |
| `diagnosis_user_input` 필수 CHECK (`CONFIRMED`·`GUIDE_DONE`일 때) | 7 | BE-2 |
| `child.consent_agreed_at` 추가 | 3 | BE-2 |
| `prescription.image_storage_key` NULL 허용 (원본 삭제 후 비움) | 6, 8 | BE-2 (현 스키마 그대로 가능) |
| `prescription.status`의 `UPLOADED`·`FAILED` | 5, 8 | 1차 흐름에서는 쓰지 않으며, CHECK 목록에만 남김 |
| 데모 보호자·자녀 시드 데이터 | A1 | BE-1(보호자), BE-2(자녀·처방 예시) |
| `prescription.raw_text_masked` 삭제 (OCR 원문 미저장, 마이그레이션 3) | 5 | 11/25 반영 |

DB 변경은 aerich 마이그레이션으로 추가합니다 (`aerich migrate` → `aerich upgrade`, 초기 세팅 BE-1, 이후 변경 BE-2).

## 11. 결정 사항 (채택, 11/23 · 11/24 추가)

| 항목 | 결정 | 담당 |
| --- | --- | --- |
| 기본 주소 | `/api/v1` 붙임 (FE 전체 요청 주소) | 전체 |
| 약 항목 필드 | DB 컬럼 이름 그대로. `name` 외에는 비워도 됨(값이 빈 경우의 처리는 7절 폴백 기준). 단위는 `mL`·`포`·`정`·`캡슐`·`g`·`방울`·`개` | AI-1, BE-2 |
| 용법·용량이 빈 약의 폴백 | 값을 추정하지 않음. 가이드는 "처방전·약봉투의 용법을 확인해 주세요" 안내, 알림은 해당 약 제외 (7절, 11/24 리뷰 반영안·팀 확인 필요) | AI-2, FE-1, 웹 푸시 담당 |
| `route`·`dosage_form` 값 | `route` = `ORAL`·`EXTERNAL`. `dosage_form` = `SYRUP`·`DRY_SYRUP`·`POWDER`·`TABLET`·`CAPSULE`·`OINTMENT`·`CREAM`·`EYE_DROP`·`SUPPOSITORY`·`ETC`. 제형을 고르면 `route`는 자동 결정 | AI-1, BE-2, FE-2 |
| `guide_content` 형식 | AI-2 스키마 기준. `summary`·`medications`·`warning_signs`·`care_tips`·`disclaimer` 고정 | AI-2, FE-1 |
| 상태값 `UPLOADED` | 쓰지 않음. CHECK 목록에는 남김 | BE-2 |
| 병명 입력 위치 | S-04에서만 입력 (요구사항 v1.4). API는 등록·확정 둘 다 받음 | FE-2 |
| 원본 이미지 보관 | 가이드 생성 시 삭제, 가이드를 만들지 않은 사진은 7일 뒤 자동 삭제(S3 Lifecycle Rule). 상세 조회는 `created_at` 7일 경과 시 `image_url: null` (11/24 리뷰 반영) | 전체 (NFR-SEC-007), Lifecycle 설정 BE-1 |
| 자녀 등록 연령 | 만 18세 미만 미성년자만 등록. 14세 기준으로 나누지 않고 전체 같은 동의 흐름 적용 (11/24 결정) | 전체 (NFR-SEC-004) |
| 자녀 등록 동의 | 동의 3항목 모두 필수. 화면에서 3개를 모두 체크해야 `consent_agreed: true`로 전송하고, 서버는 하나의 불리언만 받음. 미동의 `422`, 동의 시각 저장 | BE-2, FE-1 (USER-003) |
| 로그인 방식 | 1차는 이메일·비밀번호와 데모 로그인. 소셜 로그인은 2차 | BE-1, FE-1 |
| 웹 푸시 알림 | 1차 포함 (11/24 결정). 알림 API 상세 명세는 추가 필요 | 전체 |
| 입력 오류 코드 | 필수값 누락 `400`, 형식·규칙 위반 `422` (11/24 결정). 공통 예외 처리기로 구분 | BE-1, BE-2, FE |

### 미정 항목

- 웹 푸시 API(P1~P6)의 요청·응답 상세. 담당자 확정 후 작성합니다.
- 용법·용량이 빈 약의 폴백 기준(7절)은 리뷰 반영안이며, AI-2·FE-1·웹 푸시 담당 확인이 필요합니다.
- 자녀 등록 동의 3항목(USER-003)은 모두 체크해야 `consent_agreed: true`로 전송하는 방식으로 정해졌습니다 (11/24 결정).

## 부록 A. BE-2 초안(11/20) 대비 변경 사항과 이유

BE-2 초안(11/20)을 기준으로 했으며, 아래는 바꾸거나 더한 항목입니다.

| # | 항목 | 초안 | 제출본 | 이유 |
| --- | --- | --- | --- | --- |
| 1 | 기본 주소 | `http://127.0.0.1:8000` + `/auth/signup` | `/api/v1` 추가 | 배포 시 FE와 BE를 같은 도메인에 두고 nginx가 `/api/`로 나눕니다. 나중에 붙이면 FE의 모든 요청 주소를 고쳐야 하므로 지금 붙입니다. 버전(`v1`)이 있으면 2차에서 형식이 바뀌어도 기존 화면이 깨지지 않습니다 |
| 2 | 처방일 필드명 | `prescribed_date` | `prescription_date` | DB 컬럼명이 `prescription_date`입니다. "필드 이름은 DB와 같은 snake_case"라는 공통 규칙에 맞춥니다 |
| 3 | 단위 표기 | `ml` | `mL` | 의약품 표기 관례이며, 처방전·약봉투에도 대부분 `mL`로 적혀 있어 OCR 결과를 그대로 쓸 수 있습니다 |
| 4 | 로그인 응답 | `access_token`, `token_type` | + `expires_in`, `guardian{guardian_id, name, child_count}` | `child_count`가 0이면 FE-1이 자녀 등록(S-02)으로 보낼 수 있습니다 (USER-003). 이름은 화면 상단에 표시합니다. 로그인 직후 추가 호출이 필요 없습니다. 기존 두 필드는 그대로입니다 |
| 5 | 만 19세 확인 | 없음 | 19세 미만이면 `422` | 보호자는 만 19세 이상이어야 합니다 (NFR-SEC-005). 생년월일을 받으므로 서버에서 확인합니다 |
| 6 | 비밀번호 규칙 | "비밀번호 규칙" | 8~64자 | FE-1의 입력 검증과 기준을 맞추기 위해 명시했습니다 |
| 7 | 이메일 | 언급 없음 | 소문자로 저장 | `Mom@a.com`과 `mom@a.com`이 다른 계정이 되는 것을 막습니다 |
| 8 | 추가 API | 없음 | `POST /auth/demo-login`, `GET /me` | 데모 로그인은 시연용 원클릭 로그인(USER-001)입니다. 데모데이에 가입 없이 바로 시연할 수 있습니다. `/me`는 저장된 토큰이 유효한지 확인하는 데 씁니다 |
| 9 | 처방 등록 필드 | `child_id`, `source_type`, `image`, `diagnosis_user_input` | + `symptom_notes` | DB에 `symptom_notes` 컬럼이 있으며 가이드 생성 재료로 씁니다 |
| 10 | OCR 실패 시 S3 이미지 | 언급 없음 | 삭제 | 처방 행을 만들지 않으므로 사진을 가리킬 곳이 없습니다. 삭제하지 않으면 개인정보가 담긴 사진이 S3에 남습니다 |
| 11 | 처방 상세 응답 | 등록 응답 + `image_url` | + `diagnosis_extracted`, `symptom_notes`, `has_guide`, `created_at` | `has_guide`로 FE가 S-04와 S-05 중 어디로 갈지 정합니다. `diagnosis_extracted`는 S-04에서 "처방전에서 읽은 기호"로 참고 표시합니다 (요구사항 v1.4) |
| 12 | 처방 확정 요청 | 병명, 약 목록 | + `prescription_date`, `hospital_name`, `symptom_notes` | OCR이 병원명·처방일을 잘못 읽었을 때 보호자가 S-04에서 고칠 수 있어야 합니다 |
| 13 | 처방 확정 검증 | 병명 누락, 약 목록 비어 있음 | + 약마다 `name`·`route`·`dosage_form` 필수, `as_needed`면 `max_daily_count` 필수 | 외용제는 "한 번에 바를 양"을 숫자로 안내하면 안 되므로(NFR-SAFE-004) `route`가 반드시 있어야 구분할 수 있습니다. 복용약은 하루 최대 횟수가 있어야 안전 안내를 할 수 있습니다 |
| 14 | 다시 확정 | 가이드 생성 후 `409` | `OCR_DONE`·`CONFIRMED`에서 가능, 가이드 생성 후 `409` | 확정 후 가이드를 만들기 전에 틀린 값을 발견하면 고칠 수 있어야 합니다. 초안의 409 규칙은 그대로입니다 |
| 15 | 가이드 생성 실패 | `502` | `502` + 상태 `CONFIRMED` 유지 | FE가 같은 API를 다시 호출하면 되므로 별도 실패 상태나 컬럼이 필요 없습니다 |
| 16 | `guide_content` 예시 | `summary`, `medications`, `care_tips`, `warning_signs`, `disclaimer` | 최상위 5개 키 고정(6절·11절), 세부 형식은 AI-2 스키마 | 내부 형식은 AI-2·FE-1이 정하기로 한 초안의 원칙을 따랐습니다. `warning_signs`·`disclaimer`는 항상 보여야 합니다(NFR-SAFE-001) |
| 17 | 이력 목록 응답 | `prescription_id`, `status`, 병명, 병원명, `created_at` | + `prescription_date`, `medication_count` | 이력 화면(S-07)은 진료 날짜로 찾는 경우가 많습니다. 업로드 날짜(`created_at`)와 진료 날짜는 다를 수 있습니다 |
| 18 | 내부 모듈 | 없음 | AI-1 `run_ocr()`, AI-2 `generate_guide()` 입출력 (7절) | BE-2가 AI 모듈을 함수로 호출하므로 입출력이 정해져야 서로 기다리지 않고 개발할 수 있습니다 |
| 19 | 원본 이미지 보관 | 미정 | 가이드 생성 시 삭제 + 7일 자동 삭제 (0절) | 원본 사진에 아이 이름·주민번호가 그대로 있습니다 (NFR-SEC-007) |

### 초안에서 가져오지 않은 항목 (AI-2 v0.2 기준)

| v0.2 내용 | 가져오지 않은 이유 |
| --- | --- |
| 처방 등록 경로 `/children/{child_id}/prescriptions` | 처방 API 경로를 `/prescriptions` 한 곳으로 모읍니다 |
| 업로드 형식 heic·pdf, 용량 초과 `413` | 모바일 브라우저는 사진을 jpg로 바꿔 올립니다. 오류 코드 종류도 줄입니다 |
| `FAILED` 상태 + `failed_stage` 컬럼 | OCR 실패는 행을 만들지 않고, 가이드 실패는 `CONFIRMED`를 유지하면 되므로 필요 없습니다 |
| 로그아웃 API | JWT를 서버에 저장하지 않으므로 FE가 토큰을 지우면 끝입니다 |
| 자녀 상세·수정·삭제, 이력 삭제 | 1차 핵심 흐름이 아니므로 9절로 옮겼습니다 |
| 자녀의 `sex`, 동의 일시 객체 | DB에 해당 컬럼이 없습니다. 동의 저장 방식은 11절에서 다룹니다 |
| `route` 한글 값(`내복`, `건조시럽`) | 코드값이 DB CHECK 제약을 걸기 쉽고, 화면 표시는 FE가 바꿀 수 있습니다 |

v0.2의 웹 푸시 API(P1~P6)는 11/24 결정으로 1차에 포함해 2절 목록에 넣었습니다. 상세 요청·응답은 추가 작성이 필요합니다.
