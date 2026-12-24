# PillyMate 1차 MVP ERD 설계서 v1.2

작성: thgPwls98

- **기준 문서:** `PillyMate_API_명세서_v1.0.md` (2026-11-24 제출본). 제출본 이후 추가된 API는 코드(`app/apis/v1/`) 기준
- **기준 코드:** `main` `d867dbd` (PR #98로 dev를 합친 것, `dev` `0c4d605`와 코드 같음) — 모델 `app/models/`, 마이그레이션 `app/core/db/migrations/models/` 0~8번 (v1.2 변경은 5절)
- **반영 코드:** OCR 모듈 `run_ocr()` (`feat/ocr` 브랜치 `7d495da`, 샘플 사진 30장 실측) — 변경 내용은 5절 참고
- **대상 DBMS / ORM:** MySQL 8.0 · Tortoise ORM (`asyncmy`) · `aerich` 마이그레이션
- **테이블 구성:** 핵심 5개 (`GUARDIAN`, `CHILD`, `PRESCRIPTION`, `MEDICATION`, `GUIDE`) + 웹 푸시·복약 3개 (`PUSH_TOKEN`, `MEDICATION_ALARM`, `MEDICATION_DOSE_LOG`) + 집 약 2개 (`HOME_MEDICATION`, `HOME_MEDICATION_DOSE_LOG`, 2.9절)

---

## 1. ERD 다이어그램 (Mermaid)

GitHub, Notion, Mermaid Live Editor에서 자동으로 렌더링됩니다.

```mermaid
erDiagram
    GUARDIAN ||--o{ CHILD : "1:N (CASCADE)"
    GUARDIAN ||--o{ PUSH_TOKEN : "1:N (CASCADE, 웹 푸시)"
    CHILD ||--o{ PRESCRIPTION : "1:N (CASCADE)"
    PRESCRIPTION ||--o{ MEDICATION : "1:N (CASCADE)"
    PRESCRIPTION ||--o| GUIDE : "1:0..1 (CASCADE)"
    PRESCRIPTION ||--o{ CHAT_MESSAGE : "1:N (CASCADE, 챗봇 대화)"
    GUARDIAN ||--o{ CHAT_MESSAGE : "1:N (CASCADE, 물어본 사람)"
    MEDICATION ||--o{ MEDICATION_ALARM : "1:N (CASCADE, 복약 알림)"
    MEDICATION ||--o{ MEDICATION_DOSE_LOG : "1:N (CASCADE, 복약 체크)"
    CHILD ||--o{ HOME_MEDICATION : "1:N (CASCADE, 집 약)"
    HOME_MEDICATION ||--o{ HOME_MEDICATION_DOSE_LOG : "1:N (CASCADE, 집 약 먹인 기록)"

    GUARDIAN {
        bigint guardian_id PK "AUTO_INCREMENT"
        varchar(255) email UK "소문자 정규화, NOT NULL"
        varchar(255) password_hash "bcrypt, NOT NULL"
        varchar(50) name "NOT NULL"
        date birth_date "만 19세 이상, NOT NULL"
        varchar(10) gender "MALE 또는 FEMALE, NULL(이전 가입자)"
        varchar(20) phone_number "숫자만 저장, NULL(이전 가입자)"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    CHILD {
        bigint child_id PK "AUTO_INCREMENT"
        bigint guardian_id FK "IDX, NOT NULL"
        varchar(50) name "NOT NULL"
        date birth_date "만 19세 미만, NOT NULL"
        varchar(10) gender "MALE 또는 FEMALE, NULL(미선택)"
        decimal(5,2) weight_kg "CHECK(0.5~150.0), NULL"
        text allergies "NULL"
        text notes "NULL"
        varchar(50) daycare_class "NULL"
        datetime consent_agreed_at "동의 시각, NOT NULL"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    PRESCRIPTION {
        bigint prescription_id PK "AUTO_INCREMENT"
        bigint child_id FK "IDX(child_id, created_at DESC)"
        varchar(20) source_type "CHECK(PRESCRIPTION, PILL_BAG), NOT NULL"
        varchar(20) status "CHECK(UPLOADED, OCR_DONE, CONFIRMED, GUIDE_DONE, FAILED)"
        date prescription_date "처방전 교부일 / 약봉투 조제일자, NULL"
        varchar(100) hospital_name "NULL"
        varchar(50) diagnosis_extracted "질병분류기호 쉼표 연결(참고용), NULL"
        boolean diagnosis_codes_checked "보호자가 기호를 확인했는지, 기본 false"
        varchar(200) diagnosis_user_input "CHECK(확정/가이드완료 시 NOT NULL & 비공백)"
        text symptom_notes "NULL"
        varchar(512) image_storage_key "저장소 키(처방 확정 후 NULL)"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    MEDICATION {
        bigint medication_id PK "AUTO_INCREMENT"
        bigint prescription_id FK "IDX, NOT NULL"
        varchar(100) name "NOT NULL"
        varchar(20) insurance_code "NULL(약봉투는 항상 NULL)"
        varchar(20) item_seq "S-04에서 고른 제품 품목기준코드, NULL"
        varchar(200) ingredient "고른 제품의 주성분, NULL"
        decimal(8,4) dose_per_time "소수 4자리(예: 0.3333), NULL"
        varchar(10) unit "CHECK(mL, 포, 정, 캡슐, g, 방울, 개), NULL"
        tinyint daily_count "CHECK(as_needed=1이면 NULL), NULL"
        smallint total_days "NULL"
        boolean as_needed "DEFAULT false, NOT NULL"
        tinyint max_daily_count "NULL(필요시 약 확정 시 필수, 앱 검증)"
        varchar(100) usage "NULL"
        varchar(10) route "CHECK(ORAL, EXTERNAL), NULL(확정 시 필수)"
        varchar(20) dosage_form "CHECK(SYRUP 등 10종), NULL(확정 시 필수)"
        decimal(3,2) confidence "0.00~1.00, NULL"
        json ocr_value_snapshot "최초 OCR 불변 스냅샷, NULL"
        boolean is_user_edited "DEFAULT false, NOT NULL"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    GUIDE {
        bigint guide_id PK "AUTO_INCREMENT"
        bigint prescription_id FK, UK "1:0..1 UNIQUE, NOT NULL"
        json guide_content "화면 형식(fe-3) + 원본 detail, NOT NULL"
        datetime created_at "NOT NULL"
    }

    PUSH_TOKEN {
        bigint push_token_id PK "AUTO_INCREMENT"
        bigint guardian_id FK "IDX, NOT NULL"
        varchar(512) token UK "구독 endpoint, COLLATE utf8mb4_bin, NOT NULL"
        varchar(255) p256dh "브라우저 공개 키, NOT NULL"
        varchar(255) auth "브라우저 인증 비밀값, NOT NULL"
        boolean is_active "DEFAULT true, NOT NULL"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    MEDICATION_ALARM {
        bigint alarm_id PK "AUTO_INCREMENT"
        bigint medication_id FK "IDX, NOT NULL"
        time notify_time "복약 알림 시각, NOT NULL"
        date start_date "알림 시작일, NOT NULL"
        date end_date "start_date + total_days - 1, NOT NULL"
        boolean is_enabled "DEFAULT true, NOT NULL"
        datetime created_at "NOT NULL"
    }

    MEDICATION_DOSE_LOG {
        bigint dose_log_id PK "AUTO_INCREMENT"
        bigint medication_id FK "UK(medication_id, dose_date, slot), NOT NULL"
        date dose_date "먹인 날(KST), NOT NULL"
        varchar(10) slot "아침·점심·저녁·자기 전, NOT NULL"
        boolean is_taken "true 먹임 / false 안 먹임, NOT NULL"
        datetime checked_at "마지막 체크·취소 시각, NOT NULL"
    }

    HOME_MEDICATION {
        bigint home_medication_id PK "AUTO_INCREMENT"
        bigint child_id FK "IDX(child_id, started_on), NOT NULL"
        varchar(200) name "NOT NULL"
        varchar(20) item_seq "품목기준코드, NULL"
        date started_on "NOT NULL"
        date ended_on "포함, NULL(쓰는 중)"
        bigint created_by_guardian_id FK "NULL"
        datetime created_at "NOT NULL"
        datetime updated_at "NOT NULL"
    }

    HOME_MEDICATION_DOSE_LOG {
        bigint home_dose_log_id PK "AUTO_INCREMENT"
        bigint home_medication_id FK "IDX(home_medication_id, taken_at), NOT NULL"
        datetime taken_at "먹인 시각, NOT NULL"
        bigint checked_by_guardian_id FK "NULL"
        datetime created_at "NOT NULL"
    }

    CHAT_MESSAGE {
        bigint chat_message_id PK "AUTO_INCREMENT"
        bigint guardian_id FK "물어본 사람, NOT NULL"
        bigint prescription_id FK "NOT NULL"
        boolean is_user "true 질문 / false 챗봇 답, NOT NULL"
        longtext text "NOT NULL"
        boolean needs_professional "DEFAULT false, NOT NULL"
        json sources "인용한 자료, NOT NULL"
        datetime created_at "IDX, 30일 뒤 삭제, NOT NULL"
    }
```

---

## 2. 테이블 상세 명세

### 2.1 `GUARDIAN` (보호자)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `guardian_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 보호자 고유 ID |
| `email` | `VARCHAR(255)` | `UNIQUE` | N | 소문자 정규화 저장 (대소문자 구분 없는 로그인) |
| `password_hash` | `VARCHAR(255)` | - | N | bcrypt 해시값 (원본 8~64자) |
| `name` | `VARCHAR(50)` | - | N | 보호자 이름 |
| `birth_date` | `DATE` | - | N | 생년월일 (가입 시 만 19세 이상 서버 검증) |
| `gender` | `VARCHAR(10)` | - | Y | 성별 `MALE` / `FEMALE` (가입 시 필수, 이전 가입자는 NULL) |
| `phone_number` | `VARCHAR(20)` | - | Y | 휴대전화 번호, 숫자만 저장 (예: `01012345678`, 가입 시 필수, 이전 가입자는 NULL) |
| `created_at` | `DATETIME` | - | N | 생성 일시 (KST) |
| `updated_at` | `DATETIME` | - | N | 수정 일시 (KST) |

### 2.2 `CHILD` (자녀)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `child_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 자녀 고유 ID |
| `guardian_id` | `BIGINT` | `FK (GUARDIAN)`, `INDEX` | N | 보호자 ID (`ON DELETE CASCADE`) |
| `name` | `VARCHAR(50)` | - | N | 자녀 이름 |
| `birth_date` | `DATE` | - | N | 생년월일 (만 19세 미만 미성년자만 허용) |
| `gender` | `VARCHAR(10)` | - | Y | 성별 `MALE` / `FEMALE` (선택, 미선택은 `NULL`. v1.2 추가, 마이그레이션 7) |
| `weight_kg` | `DECIMAL(5,2)` | `CHECK (0.5 ~ 150.0)` | Y | 체중(kg), 가이드 참고용 |
| `allergies` | `TEXT` | - | Y | 알레르기 정보 |
| `notes` | `TEXT` | - | Y | 특이사항 (예: 열성 경련 이력) |
| `daycare_class` | `VARCHAR(50)` | - | Y | 어린이집·유치원 반 이름 (선택, 투약의뢰서에 씀. 마이그레이션 10) |
| `consent_agreed_at` | `DATETIME` | - | N | 보호자 동의 3항목 완료 시각 |
| `created_at` | `DATETIME` | - | N | 생성 일시 |
| `updated_at` | `DATETIME` | - | N | 수정 일시 |

### 2.3 `PRESCRIPTION` (처방전)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `prescription_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 처방전 고유 ID |
| `child_id` | `BIGINT` | `FK (CHILD)`, `INDEX` | N | 자녀 ID (`ON DELETE CASCADE`) |
| `source_type` | `VARCHAR(20)` | `CHECK` | N | `PRESCRIPTION`, `PILL_BAG` (`run_ocr()`에 그대로 넘기는 값) |
| `status` | `VARCHAR(20)` | `CHECK` | N | `UPLOADED`, `OCR_DONE`, `CONFIRMED`, `GUIDE_DONE`, `FAILED` |
| `prescription_date` | `DATE` | - | Y | 처방일. 처방전은 교부일, 약봉투는 처방일이 없어 **조제일자(약 받은 날)**를 OCR이 이 칸에 넣어 줌 (`ocr/ocr_result_formatter.py`). 복약 알림·복약 체크의 복용 시작일로도 씀. 둘 다 없으면 `NULL` |
| `hospital_name` | `VARCHAR(100)` | - | Y | 병원명 |
| `diagnosis_extracted` | `VARCHAR(50)` | - | Y | OCR 추출 질병분류기호 (참고용, 병명 대체 불가). 여러 개면 쉼표로 연결 (예: `J00,J209`). 약봉투는 항상 `NULL` |
| `diagnosis_codes_checked` | `BOOLEAN` | `DEFAULT FALSE` | N | 보호자가 확인 화면에서 기호가 이번 처방과 맞다고('맞아요') 골랐는지. '달라요'면 `false`. `false`면 가이드·챗봇이 기호를 쓰지 않음 |
| `diagnosis_user_input` | `VARCHAR(200)` | `CHECK` | Y | 보호자 입력 병명 (`CONFIRMED`, `GUIDE_DONE` 시 필수·비공백) |
| `symptom_notes` | `TEXT` | - | Y | 증상·특이사항 |
| `image_storage_key` | `VARCHAR(512)` | - | Y | 원본 사진 저장 키. 저장소는 `STORAGE_BACKEND`로 정함(`local` 기본 / `s3`). **처방 확정(7번) 직후** 사진을 지우고 `NULL`로 바꿈 (`app/services/prescription_image.py`) |
| `created_at` | `DATETIME` | - | N | 생성 일시 (7일 경과 시 `image_url: null` 판단 기준) |
| `updated_at` | `DATETIME` | - | N | 수정 일시 |

### 2.4 `MEDICATION` (처방 약품)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `medication_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 약품 고유 ID |
| `prescription_id` | `BIGINT` | `FK (PRESCRIPTION)`, `INDEX` | N | 처방전 ID (`ON DELETE CASCADE`) |
| `name` | `VARCHAR(100)` | - | N | 약품명. 처방전은 인쇄된 그대로 저장 (예: `세파클러건조시럽(내복)/60(1)mL/병`). OCR 결과의 `name`이 `null`인 약은 저장 전에 앱에서 처리 (4절) |
| `insurance_code` | `VARCHAR(20)` | - | Y | 보험코드 (처방전 9자리). 약봉투는 항상 `NULL`. 확정 후에도 최초 OCR 값을 그대로 둠 |
| `item_seq` | `VARCHAR(20)` | - | Y | 보호자가 S-04 약 검색(`GET /drugs/search`)에서 고른 제품의 품목기준코드 (`drug_permit.csv` ITEM_SEQ). 안 고르면 `NULL` (v1.2 추가, 마이그레이션 8) |
| `ingredient` | `VARCHAR(200)` | - | Y | 고른 제품의 주성분 (예: `아목시실린수화물`). 보호자가 보낸 값이 아니라 서버가 허가정보에서 찾아 저장 (v1.2 추가, 마이그레이션 8) |
| `dose_per_time` | `DECIMAL(8,4)` | - | Y | 1회 투약량. 처방전에 `0.3333`, `6.6667`처럼 소수 4자리까지 인쇄되므로 4자리 보존 |
| `unit` | `VARCHAR(10)` | `CHECK` | Y | `mL`, `포`, `정`, `캡슐`, `g`, `방울`, `개`. 목록에 없는 단위(`관`, `분무`, `흡입` 등)는 OCR이 `NULL`로 줌 |
| `daily_count` | `TINYINT` | `CHECK` | Y | 1일 투여횟수 (`as_needed=true`이면 반드시 `NULL`) |
| `total_days` | `SMALLINT` | - | Y | 총 투약일수 |
| `as_needed` | `BOOLEAN` | `DEFAULT FALSE` | N | 필요시 복용 여부 |
| `max_daily_count` | `TINYINT` | - | Y | 필요시 복용 1일 최대 횟수. OCR은 "1일 최대 n회" 문구가 있을 때만 채우고, 없으면 `NULL` → 보호자가 S-04에서 입력. `as_needed=true`인 약은 **확정 시 필수 (앱 검증)** |
| `usage` | `VARCHAR(100)` | - | Y | 용법 (예: 식후 30분) |
| `route` | `VARCHAR(10)` | `CHECK` | Y | `ORAL`, `EXTERNAL` (OCR 시 NULL 허용, 확정 시 필수) |
| `dosage_form` | `VARCHAR(20)` | `CHECK` | Y | `SYRUP`, `DRY_SYRUP`, `POWDER`, `TABLET`, `CAPSULE`, `OINTMENT`, `CREAM`, `EYE_DROP`, `SUPPOSITORY`, `ETC` (확정 시 필수) |
| `confidence` | `DECIMAL(3,2)` | - | Y | OCR 신뢰도 (`0.00` ~ `1.00`). OCR이 이미 소수 2자리로 반올림해서 줌 |
| `ocr_value_snapshot` | `JSON` | - | Y | 최초 OCR 결과 불변 스냅샷 — `run_ocr()`의 약품 dict를 그대로 저장 (보호자 직접 추가 시 `NULL`). 자동 보정 전 이름·보정 전 신뢰도·항목별 신뢰도·약봉투 약국 정보 등 OCR 추가 값도 컬럼을 늘리지 않고 이 안에 둠 (`docs/specifications/API_명세서_반영_예정사항_2026-12-02.md`, `app/services/ocr_snapshot.py`) |
| `is_user_edited` | `BOOLEAN` | `DEFAULT FALSE` | N | `ocr_value_snapshot` 대비 수정 여부 (확정 시마다 재계산) |
| `created_at` | `DATETIME` | - | N | 생성 일시 |
| `updated_at` | `DATETIME` | - | N | 수정 일시 |

### 2.5 `GUIDE` (맞춤형 복약 가이드)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `guide_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 가이드 고유 ID |
| `prescription_id` | `BIGINT` | `FK (PRESCRIPTION)`, `UNIQUE` | N | 처방전 ID (1:0..1 보장, 동시 중복 생성 방지) |
| `guide_content` | `JSON` | - | N | 화면 형식(`schema_version: "fe-3"`: `schedule`·`howTo`·`life`·`danger`·`disclaimer` 등)과 가이드 원본 `detail`. v1.1까지의 "최상위 5개 고정 키"에서 바뀜 (`app/services/guide/view.py`) |
| `created_at` | `DATETIME` | - | N | 생성 일시 |

### 2.6 `PUSH_TOKEN` (웹 푸시 구독 · `/push/*`)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `push_token_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 토큰 고유 ID |
| `guardian_id` | `BIGINT` | `FK (GUARDIAN)`, `INDEX` | N | 보호자 ID (`ON DELETE CASCADE`) |
| `token` | `VARCHAR(512)` | `UNIQUE`, `COLLATE utf8mb4_bin` | N | Web Push 구독 `endpoint` (대소문자 구분). 같은 `endpoint`로 다시 구독하면 갱신 |
| `p256dh` | `VARCHAR(255)` | - | N | 브라우저 공개 키 (메시지 암호화용, v1.2 추가, 마이그레이션 6) |
| `auth` | `VARCHAR(255)` | - | N | 브라우저 인증 비밀값 (v1.2 추가, 마이그레이션 6) |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | N | 구독 활성 상태. 푸시 서비스가 404·410으로 답하면 `false` |
| `created_at` | `DATETIME` | - | N | 등록 일시 |
| `updated_at` | `DATETIME` | - | N | 갱신 일시 |

> **v1.2:** Web Push(VAPID) 방식으로 확정되어 `token`에 구독 `endpoint`를 저장하고 `p256dh`·`auth`를 추가했습니다. 테이블 이름은 그대로 둡니다.

### 2.7 `MEDICATION_ALARM` (복약 알림 스케줄 · `/children/{id}/alarms`, `/prescriptions/{id}/alarms`)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `alarm_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 알림 고유 ID |
| `medication_id` | `BIGINT` | `FK (MEDICATION)`, `INDEX` | N | 약품 ID (`ON DELETE CASCADE`) |
| `notify_time` | `TIME` | - | N | 알림 발송 시각 |
| `start_date` | `DATE` | - | N | 알림 시작일 |
| `end_date` | `DATE` | - | N | 알림 종료일 (`start_date + total_days - 1`, 종료일 포함 기준) |
| `is_enabled` | `BOOLEAN` | `DEFAULT TRUE` | N | 알림 활성화 여부 |
| `created_at` | `DATETIME` | - | N | 생성 일시 |

> **자동 생성 기준 (명세서 7절):** `as_needed = false` 이면서 `daily_count`와 `total_days`가 모두 존재하는 약품만 자동 생성 대상입니다.

> **v1.2 구현 메모 (`app/services/medication_alarms.py`):**
> - 알림 행은 확정된 처방(`CONFIRMED`·`GUIDE_DONE`)을 알림 조회 API(`GET /children/{child_id}/alarms`)로 처음 조회할 때 만듭니다. 처방 확정 API는 알림을 만들지 않습니다.
> - 먹는 때(아침·점심·저녁) 컬럼은 없습니다. 약 하나의 알림 행을 먹는 때 순서대로 만들고, 만든 순서(`alarm_id`)로 먹는 때를 다시 읽습니다. 자기 전은 알림을 보내지 않아 행을 만들지 않습니다.
> - `start_date`는 처방일(없으면 올린 날 KST)입니다.

### 2.8 `MEDICATION_DOSE_LOG` (복약 체크 기록 · `/children/{id}/doses`, `/prescriptions/{id}/doses`, v1.2 추가)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `dose_log_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 기록 고유 ID |
| `medication_id` | `BIGINT` | `FK (MEDICATION)`, `UNIQUE (medication_id, dose_date, slot)` | N | 약품 ID (`ON DELETE CASCADE`) |
| `dose_date` | `DATE` | - | N | 먹인 날 (KST) |
| `slot` | `VARCHAR(10)` | - | N | 먹는 때: `아침`·`점심`·`저녁`·`자기 전`. 약의 하루 횟수·용법으로 정해진 때만 저장 (앱 검증) |
| `is_taken` | `BOOLEAN` | - | N | `true` 먹임 / `false` 안 먹임. 행이 없으면 "기록 없음" |
| `checked_at` | `DATETIME(6)` | `DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE` | N | 마지막으로 체크하거나 취소한 시각 |

> 같은 약·날·먹는 때를 다시 보내면 덮어씁니다 (UNIQUE). 미래 날짜·복용 기간 밖 날짜는 앱에서 막습니다 (`PUT /prescriptions/{prescription_id}/doses`, `app/services/medication_doses.py`). 마이그레이션 5번.

### 2.9 `CHAT_MESSAGE` (챗봇 대화 · `/prescriptions/{id}/chat`, `/children/{id}/chat`, 12/23 추가)
| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `chat_message_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 메시지 고유 ID. 보여 주는 순서 |
| `guardian_id` | `BIGINT` | `FK (GUARDIAN)`, `IDX (guardian_id, prescription_id, chat_message_id)` | N | 물어본 사람 (`ON DELETE CASCADE`). 이 사람만 볼 수 있음 |
| `prescription_id` | `BIGINT` | `FK (PRESCRIPTION)` | N | 어느 처방에 물었는지 (`ON DELETE CASCADE`) |
| `is_user` | `BOOLEAN` | - | N | `true` 보호자 질문 / `false` 챗봇 답 |
| `text` | `LONGTEXT` | - | N | 보호자가 적은 그대로, 또는 화면에 보여 준 답 |
| `needs_professional` | `BOOLEAN` | `DEFAULT FALSE` | N | 답에 '의사·약사 상담' 강조를 보였는지 |
| `sources` | `JSON` | - | N | 답에 원문을 인용한 자료 `[{title, url}]` |
| `created_at` | `DATETIME(6)` | `IDX`, `DEFAULT CURRENT_TIMESTAMP(6)` | N | 저장 시각. 30일이 지나면 서버가 지움 |

> 부보호자 연결을 끊으면 그 부보호자의 대화는 앱에서 지웁니다(`app/services/chat/history.py`). 마이그레이션 26번.

### 2.10 `HOME_MEDICATION`·`HOME_MEDICATION_DOSE_LOG` (집 약과 먹인 기록 · `/children/{id}/home-medications`, `/children/{id}/home-medication-doses`)

`HOME_MEDICATION`은 보호자가 적은 처방 없는 약입니다 (마이그레이션 25번). `HOME_MEDICATION_DOSE_LOG`는 그 약을 먹이거나 쓴 시각을 한 번에 한 줄씩 남깁니다 (마이그레이션 27번).

| 컬럼명 | 타입 | 제약조건 | NULL | 설명 |
| :--- | :--- | :--- | :---: | :--- |
| `home_dose_log_id` | `BIGINT` | `PK`, `AUTO_INCREMENT` | N | 기록 고유 ID |
| `home_medication_id` | `BIGINT` | `FK (HOME_MEDICATION)`, `INDEX (home_medication_id, taken_at)` | N | 집 약 ID (`ON DELETE CASCADE`) |
| `taken_at` | `DATETIME(6)` | - | N | 먹인 시각 |
| `checked_by_guardian_id` | `BIGINT` | `FK (GUARDIAN)` | Y | 남긴 보호자 (`ON DELETE SET NULL`) |
| `created_at` | `DATETIME(6)` | - | N | 만든 시각 |

> 처방 필요시 약의 `medication_as_needed_log`와 따로 둡니다(처방 기록을 읽는 조회에 영향을 주지 않게). 먹인 기록이 있는 집 약은 `DELETE`가 `409`이고, 기록을 지운 뒤 지울 수 있습니다. 아이 삭제와 건강정보 동의 철회 때는 CASCADE로 함께 지워집니다.

---

## 3. 주요 제약조건 및 인덱스 (MySQL 8.0)

### 3.1 복합 인덱스
```sql
-- 자녀별 처방전 최신순 조회 (GET /children/{child_id}/prescriptions)
CREATE INDEX idx_prescription_child_created
    ON prescription (child_id, created_at DESC);
```

### 3.2 핵심 `CHECK` 및 `UNIQUE` 제약조건
```sql
-- PRESCRIPTION: 확정/가이드 완료 상태에서 병명 필수 및 공백 방지
ALTER TABLE prescription
    ADD CONSTRAINT chk_prescription_diagnosis
    CHECK (
        status NOT IN ('CONFIRMED', 'GUIDE_DONE')
        OR (
            diagnosis_user_input IS NOT NULL
            AND CHAR_LENGTH(TRIM(diagnosis_user_input)) > 0
        )
    );

-- MEDICATION: 필요시 복용약은 daily_count가 항상 NULL
-- max_daily_count는 OCR 직후(OCR_DONE)에는 비어 있을 수 있으므로 DB에서 강제하지 않는다.
-- (medication에는 status가 없어 "확정 시에만" 조건을 CHECK로 걸 수 없음 → 4절의 앱 검증)
ALTER TABLE medication
    ADD CONSTRAINT chk_medication_as_needed
    CHECK (
        as_needed = FALSE
        OR daily_count IS NULL
    );

-- MEDICATION_ALARM: 동일 약품·동일 시간·동일 시작일 중복 알림 방지
ALTER TABLE medication_alarm
    ADD CONSTRAINT uq_medication_alarm_schedule
    UNIQUE (medication_id, notify_time, start_date);

-- MEDICATION_DOSE_LOG: 약·날·먹는 때마다 기록 1개 (v1.2, 마이그레이션 5에서 테이블과 함께 생성)
-- UNIQUE KEY (medication_id, dose_date, slot)
```

---

## 4. 운영 및 삭제 정책 메모

1. **연쇄 삭제 (`ON DELETE CASCADE`):** 보호자 또는 자녀 삭제 시 하위 처방전·약품·가이드·알림·복약 체크 기록이 DB에서 함께 삭제되고, 보호자 삭제 시 푸시 구독도 함께 삭제됩니다. v1.2 기준 회원 탈퇴(`DELETE /me`)·자녀 삭제(`DELETE /children/{id}`)·처방 삭제(`DELETE /prescriptions/{id}`)가 이 규칙을 씁니다. 단, S3에 남아 있는 원본 이미지는 DB CASCADE로 지워지지 않으므로 애플리케이션 레벨의 S3 삭제 로직을 반드시 병행해야 합니다.
2. **원본 이미지 수명주기 (v1.2 갱신):** 처방 확정이 저장된 직후 사진을 지우고 `image_storage_key = NULL`로 바꿉니다 (v1.1의 "가이드 생성 시 삭제"에서 바뀜). 확정하지 않은 처방(`OCR_DONE`)은 올린 지 7일이 지나면 서버의 자동 정리 작업이 사진만 지웁니다. 처방·자녀 삭제 뒤 남은 사진(고아 사진)은 24시간마다 정리합니다. 로컬 저장소와 S3 모두 정리하고, S3는 IAM에 `s3:ListBucket`(prefix `prescriptions/`) 권한이 필요합니다 (`app/services/prescription_image.py`).
3. **Tortoise ORM / `aerich` 주의:** MySQL `ENUM` 대신 `VARCHAR` + `CHECK` 제약을 사용하여 추후 코드값 추가 시 마이그레이션 충돌을 최소화했습니다.
4. **확정(`CONFIRMED`) 시 앱에서 검증할 항목:** DB CHECK로 걸 수 없는 "확정 시 필수" 규칙은 확정 API에서 검사합니다.
   - 모든 약품의 `route`, `dosage_form`이 `NULL`이 아님
   - `as_needed = true`인 약품의 `max_daily_count`가 `NULL`이 아님 (OCR은 대부분 비워서 줌 — 샘플 30장의 필요시 약 15개 모두 `NULL`)
5. **OCR 결과 저장 시 주의 (`POST /prescriptions`):**
   - `run_ocr()`의 약품 dict는 `MEDICATION` 컬럼과 키 이름이 같아서 그대로 넣을 수 있고, 같은 dict를 `ocr_value_snapshot`에 저장합니다.
   - `name`이 `null`인 약품은 `name NOT NULL` 때문에 그대로 저장할 수 없습니다. 저장에서 빼거나 보호자 입력으로 넘깁니다 (샘플 30장에서는 0건).
   - `medications`가 `[]`이어도 오류가 아닙니다. 처방전만 `OCR_DONE`으로 저장하고 보호자가 직접 추가합니다.
   - OCR 원문·마스킹 원문은 저장하지 않습니다 (11/25, 11/24 멘토링 4절). 정리된 항목만 `prescription`·`medication`에 남깁니다.

---

## 5. 변경 이력

### v1.2 추가 (2026-12-24) — 집 약 먹인 기록

| 대상 | 전 | 후 | 이유 |
| :--- | :--- | :--- | :--- |
| `HOME_MEDICATION_DOSE_LOG` | 없음 | 테이블 추가 (2.10절) | 집 약을 먹인 시각을 남기고 같은 해열 성분을 알려 주기 (마이그레이션 27) |

### v1.2 추가 (2026-12-07) — 투약의뢰서 (REQ-MED-005)

| 대상 | 전 | 후 | 이유 |
| :--- | :--- | :--- | :--- |
| `CHILD.daycare_class` | 없음 | `VARCHAR(50) NULL` | 투약의뢰서에 적을 반 이름 (마이그레이션 10) |

### v1.2 (2026-12-04) — 12/4 `dev` 코드(마이그레이션 5~8번) 반영

| 대상 | v1.1 | v1.2 | 이유 |
| :--- | :--- | :--- | :--- |
| `MEDICATION_DOSE_LOG` | 없음 | 테이블 추가 (2.8절) | 복약 체크 기능 (11/26, 마이그레이션 5) |
| `PUSH_TOKEN` | `token`, `is_active` (초안) | `token`=구독 `endpoint`, `p256dh`·`auth` 추가 | Web Push(VAPID) 방식 확정 (11/27, 마이그레이션 6) |
| `CHILD.gender` | 없음 | `VARCHAR(10) NULL` | 자녀 성별 선택 입력 (11/30, 마이그레이션 7) |
| `MEDICATION.item_seq`, `MEDICATION.ingredient` | 없음 | `VARCHAR(20) NULL`, `VARCHAR(200) NULL` | S-04 약 검색으로 고른 제품 저장 (11/30, 마이그레이션 8) |
| `GUIDE.guide_content` 설명 | 최상위 5개 고정 키 | 화면 형식(`fe-3`) + 원본 `detail` | 가이드 화면 개편 (컬럼 변경 없음) |
| `PRESCRIPTION.prescription_date` 설명 | 약봉투는 항상 `NULL` | 약봉투는 조제일자 | OCR이 약봉투 조제일자를 이 칸에 넣음 (컬럼 변경 없음, 6절 항목 해결) |
| `PRESCRIPTION.image_storage_key` 설명·4절 | 가이드 생성 시 사진 삭제, S3 Lifecycle 7일 | 확정 직후 삭제, 서버 자동 정리(미확정 7일·고아 24시간) | 사진 보관 기간 단축 (컬럼 변경 없음) |
| `MEDICATION_ALARM` | 초안 | 구현 메모 추가 (2.7절) | 알림 API(`/alarms`) 구현 (컬럼 변경 없음) |
| `MEDICATION.ocr_value_snapshot` 설명 | 12개 키 | OCR 추가 값도 이 JSON 안에 둠 | 컬럼 추가 없이 OCR 보정·신뢰도 값 보관 (12/2 반영 예정 사항) |


### v1.1 (2026-11-24) — OCR 모듈 `run_ocr()` 반영

| 대상 | v1.0 | v1.1 | 이유 |
| :--- | :--- | :--- | :--- |
| `chk_medication_as_needed` | `as_needed=FALSE OR (daily_count IS NULL AND max_daily_count IS NOT NULL)` | `as_needed=FALSE OR daily_count IS NULL` | OCR은 필요시 약의 `max_daily_count`를 대부분 `NULL`로 줘서 v1.0 CHECK로는 OCR 결과 INSERT가 실패함. 필수 검사는 확정 시 앱 검증으로 옮김 |
| `MEDICATION.dose_per_time` | `DECIMAL(7,2)` | `DECIMAL(8,4)` | 처방전 투약량이 `0.3333`처럼 소수 4자리. 2자리로 잘리면 `ocr_value_snapshot`과 값이 달라져 `is_user_edited`가 잘못 `true`가 됨 |
| `PRESCRIPTION.diagnosis_extracted` | `VARCHAR(20)` | `VARCHAR(50)` | 질병분류기호 여러 개를 쉼표로 이어서 줌. 4개 이상이면 20자를 넘을 수 있음 |
| 설명 보강 | - | 2.3·2.4절, 4절 4~5항 | 약봉투에서 항상 `NULL`인 값, 마스킹 표기, 단위 `NULL` 규칙, 앱 검증 항목 |

**샘플 30장 실측 최댓값 (컬럼 크기 확인용):** `name` 38자, `usage` 21자, `hospital_name` 12자, `insurance_code` 9자, `diagnosis_extracted` 10자. 모두 현재 컬럼 크기 안에 들어갑니다.

---

## 6. 팀과 정할 것

- ~~**약봉투 조제일자**~~ (v1.2에서 해결): 별도 컬럼 없이 OCR이 약봉투 조제일자를 `prescription_date`에 넣는 것으로 정리됨 (2.3절).
- **단위 허용 목록:** `관`, `분무`, `흡입`을 `unit` CHECK 목록에 추가할지 결정이 필요합니다. 추가하면 OCR 쪽 허용 목록도 같이 바꿔야 합니다 (BE-2·FE-2·AI-1).
