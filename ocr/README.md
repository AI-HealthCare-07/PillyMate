# OCR 모듈 (AI-1)

처방전·약봉투 사진을 CLOVA OCR로 읽어 **API 명세 7절 `run_ocr()` 형식**의 dict로 돌려주는 모듈입니다.
BE-2가 `POST /prescriptions` 안에서 함수로 호출합니다. HTTP API가 아닙니다.
프론트엔드 연동(보내는 값, 받는 값, 화면 표시 규칙)은 `docs/guides/PillyMate_OCR_모듈_프론트엔드_연동_안내.md`를 보세요.

- 동기 함수입니다 (명세 1절: OCR API는 `def`로 작성).
- 사진을 돌릴 때만 `app` 그룹의 Pillow를 씁니다. 나머지는 파이썬 기본 라이브러리를 씁니다.
- `app`, `ai_worker` 코드를 import하지 않습니다. 반대로 `app`은 `from ocr import ...`로만 씁니다.

## BE-2: 호출 방법

```python
from ocr import OcrError, OcrInputError, run_ocr

def create_prescription(...):          # async def가 아니라 def
    try:
        result = run_ocr(image_bytes, source_type)   # "PRESCRIPTION" 또는 "PILL_BAG"
    except OcrInputError:
        ...  # 422 "jpg 또는 png 사진만 올릴 수 있어요."
    except OcrError:
        ...  # 502 "처방전을 읽지 못했어요. 다시 찍어 주세요." (처방 행을 만들지 않고 S3 이미지 삭제)
```

`async def` 안에서 불러야 한다면 서버가 멈추지 않도록 스레드로 넘겨 주세요.

```python
from fastapi.concurrency import run_in_threadpool
result = await run_in_threadpool(run_ocr, image_bytes, source_type)
```

### 돌아간 사진 처리

원본은 EXIF 방향을 그대로 두고 CLOVA에 한 번 보냅니다. 방향과 신뢰도는 3글자 이상인 상자로 판단합니다.

- 첫 변이 아래·왼쪽·위 중 한 방향인 상자가 절반을 넘으면 모든 좌표만 바로 세웁니다.
- 상자가 5개 이상이고 첫 변은 오른쪽인데 세로로 긴 상자가 절반을 넘으면 시계 방향 90도로 돌려 다시 읽습니다.
  첫 결과는 버립니다. 회전 실패는 `OcrRecognitionError`, 시간 부족은 `OcrRequestError`입니다.
- 그 밖에 `RETAKE`나 `OcrParseError`이고 신뢰도 중앙값이 0.8 미만이면 180도로 돌려 다시 읽습니다.
  두 번째도 `RETAKE`이거나 오류가 나면 첫 결과나 첫 오류를 그대로 돌려줍니다.

다시 읽을 때만 EXIF 방향을 먼저 적용하고 회전한 JPEG를 보냅니다. 전체 제한 시간에서 남은 시간이 5초 미만이면
다시 읽지 않습니다. 한 사진에 최대 두 번 호출합니다.

### 반환 형식 (명세 7절)

```json
{
  "prescription_date": "2026-11-12",
  "hospital_name": "해솔소아청소년과의원",
  "diagnosis_extracted": "J00,J209",
  "medications": [
    { "name": "세파클러건조시럽", "insurance_code": "643901230",
      "dose_per_time": 4.2, "unit": "mL", "daily_count": 3, "total_days": 5,
      "max_daily_count": null, "as_needed": false, "usage": "식후 30분",
      "as_needed_check": false, "as_needed_low_fields": [], "number_mismatch_fields": [],
      "route": "ORAL", "dosage_form": "DRY_SYRUP", "confidence": 0.95 }
  ]
}
```

- 모르는 값은 `null`입니다. 약을 하나도 못 읽으면 `medications`는 `[]`이고, 이건 예외가 아닙니다.
- `unit`: `mL`·`포`·`정`·`캡슐`·`g`·`방울`·`개` 중 하나 또는 `null` (11절)
- `route`: `ORAL`·`EXTERNAL` 또는 `null` / `dosage_form`: 11절 목록 또는 `null`
- `as_needed`가 `true`면 `daily_count`는 항상 `null`입니다.
- `confidence`: 그 약 줄에 있는 글자들의 CLOVA 인식 신뢰도 평균(0~1)
- 환자 성명·주민등록번호·나이·전화번호는 결과 어디에도 없습니다.
- **OCR 원문은 돌려주지 않습니다** (11/25 변경, 11/24 멘토링 4절 "필요한 데이터만 구조화해 저장").
  CLOVA가 읽은 글자 전체는 `run_ocr()` 안에서 파서에만 쓰이고 함수가 끝나면 사라집니다.
  예전 `raw_text_masked`(마스킹 원문) 키와 DB 컬럼은 없앴습니다.

### 신뢰도 판정 (`ocr/ocr_confidence_policy.py`)

`judge_ocr_confidence(result)` → `{"level", "min_confidence", "low_confidence_count"}`.
가장 낮은 약 신뢰도로 사진 전체를 판정합니다 (11/24 멘토링 3절 기준).

| 가장 낮은 약 신뢰도 | `level` | `POST /prescriptions` 처리 |
| --- | --- | --- |
| 0.8 이상 | `OK` | 저장, 그대로 확인 |
| 0.6 이상 ~ 0.8 미만 | `REVIEW` | 저장, 0.8 미만 약은 `low_confidence: true` → S-04에서 노란 표시로 직접 수정 |
| 0.6 미만, 또는 약을 하나도 못 읽음 | `RETAKE` | 저장하지 않고 사진 삭제, `422 {"code": "OCR_LOW_CONFIDENCE"}` → 다시 찍기 모달 |

약봉투 복약안내 표를 못 읽고 왼쪽 영수증 표로 대신 읽은 약은 필요시·용법·약국 안내가 없어, 신뢰도를 `RECEIPT_TABLE_CONFIDENCE`(0.59) 이하로 낮춰 `RETAKE`로 막습니다 (2026-12-01 팀 결정).

기준값은 회의록대로 "실제 테스트 후 확정"이라 `RETAKE_BELOW`, `REVIEW_BELOW` 상수로 두었습니다.
샘플 30장 기준으로 `REVIEW`는 3장(rx_10 최저 0.78, 약 이름을 고친 bag_10·rx_13 0.79), `RETAKE`는 0장입니다.

### 약 이름·분류 오타 교정 (2026-11-30, 함량 뒤·보험코드 확인 2026-12-01)

CLOVA가 자음·모음 하나를 잘못 읽은 약 이름을 식약처 허가정보 사전으로 고칩니다. 처방전·약봉투 둘 다 적용합니다.

| 무엇을 | 예 | 원래 값 | 신뢰도 |
| --- | --- | --- | --- |
| 약 이름 (`drug_name_spelling_correction.py`) | `풀미코트레스풀0.5mg` → `풀미코트레스퓰0.5mg`, `토브렉스0.3%점인액` → `점안액`, `풀미코트터부헬러200yg` → `200㎍` | 약마다 `name_before_correction` (안 고쳤으면 `null`) | 고친 약은 `CORRECTED_NAME_CONFIDENCE`(0.79) 이하 → `REVIEW`, S-04 노란 표시 |
| 약봉투 분류 (`bag_category_spelling_correction.py`) | `흠입용 스테로이드` → `흡입용 스테로이드` | 고쳤을 때만 `pharmacy_info.category_before_correction` | 바꾸지 않음 |

이름을 [상표+제형 낱말][함량 숫자][단위][나머지]로 나눠 확실할 때만 고칩니다.

| 규칙 | 언제 |
| --- | --- |
| R1 상표 | 사전 이름의 같은 길이 앞부분 중 자음·모음 1개 차이 후보가 **정확히 하나**. 사전에 그대로 있으면 그대로, 4글자 미만은 그대로, 함량·제형이 맞아야 함 |
| R2 단위 | 상표가 사전과 똑같고 같은 숫자의 사전 단위가 하나뿐일 때, 단위가 아닌 글자(`yg`·`ys`·`ug`·`nng`·`rng`·`밀리그림`)를 사전 단위 글자로. 그 밖의 글자는 보험코드가 그 품목일 때만 |
| R3 숫자 뒤 낱말 | 상표·숫자·단위가 같은 사전 품목 중 자음·모음 1개 차이 낱말이 **정확히 하나** (`점인액` → `점안액`) |
| R4 보험코드 확인 | 처방전 보험코드가 사전 품목 하나를 가리키고 상표가 2개 이하 차이(글자 수 달라도 됨), 함량 숫자가 같을 때 |
| R5 빠진 제형 글자 | 처방전 보험코드 품목의 이름이 하나이고, 빠진 제형 글자 말고는 모두 같을 때 (`지미아이30%시` → `지미아이30%시럽`). 제형 낱말이 통째로 빠졌으면 함량 숫자까지 같아야 함 (`라모크린375밀리그람` → `라모크린정375밀리그람`) |
| R6 약봉투 영수증 | 복약안내 이름이 4글자 이상이고 사전에 없을 때, 같은 봉투 영수증에서 그 이름으로 시작하는 더 긴 이름을 찾음. 서로 후보가 하나이고 1회 양·횟수·일수가 어긋나지 않을 때만 사용. 그 이름이 사전에 있어도 뒤에 함량 등이 더 붙은 품목이 있으면(`안플레임정` ↔ `안플레임정200mg`) 확정하지 않음 |
| R7 약봉투의 잘린 단위 | 복약안내나 짝이 된 영수증 이름이 `650m`·`650밀리`처럼 끝나고 숫자까지 같은 사전 품목명 중 단위가 맞는 이름이 하나일 때만 채움. `m`은 mg·mcg·ml 모두 후보 |

- R1~R5로 고친 이름에는 R6·R7을 적용하지 않습니다. 처방전과 영수증만 읽은 약봉투에도 적용하지 않습니다.
- **함량 숫자는 짐작하지 않습니다.** `트라몰8시간서방정6`만으로는 채우지 않습니다. 영수증에 `…650mg`이 있고 사전과 일치하면 인쇄된 이름을 씁니다.
  `…650m`이면 R6·R7로 `트라몰8시간서방정650밀리그람`을 제안합니다. 두 경우 모두 보호자가 이름을 골라야 합니다.
- 코드 없이 이름만으로는 2개 차이를 고치지 않습니다(정상 이름 `토브렉스점안액`과 다른 약 `토브라덱스점안액`이 2개 차이).
- 처방전은 보험코드가 사전에 있으면 그 품목과 먼저 비교합니다. 코드 품목과 상표가 3개 이상 다르면 고치지 않습니다.
- 읽은 이름이 함량 숫자·단위를 빼면 이미 사전에 있는 약이면 상표(R1·R4)를 바꾸지 않습니다. 보험코드를 잘못 읽어 다른 품목을 가리킬 때를 막습니다(`토브렉스점안액` + 숫자 하나 틀린 코드 `653603001` = 토브라덱스 → 그대로).
- 제형·경로와 직접 읽지 못한 단위는 **고친 이름으로** 정합니다(토브렉스 `점인액` → 고친 뒤 `EYE_DROP`). `name_on_prescription`은 처방전 원래 글자 그대로입니다.
- 3차 세트 50장 결과: 5개 고침(모두 정답과 같음), 잘못 고침 0개. 자세한 표는 `docs/experiments/처방전_약봉투_가이드_차이_2026-11-30/` M3 13절.
- `name_before_correction`은 명세 7절에 없는 칸입니다. BE-2 코드는 이 칸을 DB 컬럼에 넣지 않고 `ocr_value_snapshot`에만 남깁니다(수정 필요 없음).

### S-04 확인 근거 칸 (2026-12-03)

확인 화면이 "왜 확인이 필요한지"를 보여 줄 수 있게 약마다 여섯 칸을 더 붙입니다. 모두 `ocr_value_snapshot`에만 남고 DB 컬럼은 없습니다.
키 구조와 계산법은 `docs/discussions/OCR_항목별_신뢰도_연동_협의안_2026-12-02.md` 1절·3절을 따릅니다.

| 칸 | 값 | 백엔드에서 |
| --- | --- | --- |
| `confidence_before_correction` | 이름 보정으로 0.79로 낮추기 **전** 신뢰도. 안 고쳤으면 `confidence`와 같음. 영수증 표 상한(0.59)은 건 뒤의 값 | `low_confidence_of()` — 이름만 고친 약의 칸 경고를 원래 신뢰도로 판단 |
| `unit_source` | `read`(처방전 1회량과 같은 상자 또는 약봉투 단위 칸에서 읽음) · `inferred`(이름·제형으로 짐작) · `null`(단위 없음) | API `unit_inferred` |
| `name_correction` | 고쳤을 때만 `{rules, code_checked, code_confirmed, matched_items}`. 안 고쳤으면 `null` | 아직 읽지 않음(보정 당시 근거로 확인 단계를 고정하는 데 쓸 예정) |
| `field_confidence` | 칸별 신뢰도 8개 키(아래). 0~1 또는 `null` | `field_checks()` → API `low_fields`(0.8 미만 칸만 확인 필요), `code_is_reliable()` |
| `as_needed_check` | 필요할 때만 쓰는 약인지 물어볼 때만 `true` | 이미 필요시이거나 보호자가 고친 약은 API에서 `false` |
| `as_needed_low_fields` | 필요시 여부를 묻기 위해서만 신뢰도를 낮춘 처방전 칸 이름을 정렬한 목록 | 약봉투와 영수증은 `[]` |
| `number_mismatch_fields` | 숫자가 맞지 않은 칸 이름을 정렬한 목록. 없으면 `[]` | `low_fields`에도 있는 칸만 API `mismatch_low_fields`로 보냄 |

처방전 총량이 맞지 않으면 `dose_per_time`, `daily_count`, `total_days`를 목록에 넣습니다.
1일 투여횟수를 하루 최대 횟수로 옮겼으면 `max_daily_count`도 넣고, 용법에서 따로 읽었으면 넣지 않습니다.
약봉투 a 양식은 복약안내와 영수증에서 숫자가 다른 칸만, b/c 양식은 영수증 총투가 맞지 않아 신뢰도를 낮춘 세 칸을 넣습니다.
단위가 인쇄되지 않았거나 숫자를 일부만 읽어서 신뢰도를 낮춘 경우는 빼고, 영수증만 읽었으면 빈 목록입니다.

`name_correction` 예 (`토브렉스0.3%점인액` + 보험코드 `653603021`):

```json
{
  "rules": ["R3"],
  "code_checked": true,
  "code_confirmed": true,
  "matched_items": [{"name": "토브렉스0.3%점안액", "edi_codes": ["653603021"], "strength": "0.3%"}]
}
```

- `rules`: 위 표의 R1~R7. 상표와 단위를 함께 고치면 `["R1", "R2"]`. 보험코드 품목 안에서 1개 차이로 고친 상표도 `R1`이고, 코드로 확인했는지는 `code_confirmed`로 봅니다.
- `code_checked`: 보험코드가 사전 품목을 가리켰는지. `code_confirmed`: 고친 이름의 사전 품목 EDI 코드에 그 보험코드가 있는지.
- 사전 버전·품목기준코드(ITEM_SEQ)는 넣지 않았습니다(OCR 사전에 ITEM_SEQ가 없음).

`field_confidence` 예 (처방전 약 한 줄):

```json
{"name": 0.97, "insurance_code": 0.99, "dose_per_time": 0.92, "unit": null,
 "daily_count": 0.95, "max_daily_count": null, "total_days": 0.93, "usage": 0.88}
```

- **8개 키가 항상 있습니다.** 특히 `insurance_code`가 빠지면 백엔드 `code_is_reliable()`이 처방전 보험코드를 모두 믿지 않습니다. 약봉투는 코드가 없어 `null`.
- 값은 그 칸을 만든 CLOVA 상자들의 **최솟값**입니다(평균이면 낮은 숫자 상자가 긴 글자에 묻힘). 반올림하지 않습니다(0.795가 0.8로 올라가 경고가 빠지지 않게).
- 처방전 총량이 1회 양×횟수×일수와 다르면 세 칸의 신뢰도를 0.79 이하로 낮추고 불일치 목록에 넣습니다. 빈 칸이 있거나 차이가 1% 이내이거나 곱을 정수로 올린 총량이면 그대로 둡니다.
- 처방전 1회량에 모르는 단위나 함량이 붙어 있으면(`1P`·`500mg`) 숫자만 떼지 않고 `dose_per_time`을 `null`로 둡니다.
- 약봉투는 같은 약의 영수증 숫자와 다르면 1회 양·횟수·일수 칸을 0.79 이하로 낮춥니다. 글자가 흐린 것이 아니라 두 표가 다르다는 뜻입니다. 값은 바꾸지 않습니다(`bag_guide_receipt_comparison.py`).
- 약봉투 이름이 잘린 것으로 보이지만 확정할 수 없으면 이름과 약 한 줄 판정은 그대로 두고 `field_confidence.name`만 `TRUNCATED_NAME_CONFIDENCE`(0.79) 이하로 낮춥니다.
- 약봉투 1회 양을 일부만 읽었거나(`1/2정`·`0,25정`·`0 25정`·`4.mL`) 번호와 구분하기 어려우면(`1. 2정`) 값은 그대로 두고 `dose_per_time` 칸의 신뢰도만 0.79 이하로 낮춥니다.

| 칸 | 어느 상자를 보는지 |
| --- | --- |
| `insurance_code`·`dose_per_time`·`daily_count`·`total_days` | 처방전·영수증 표: 그 열에서 고른 숫자 상자. 약봉투 복약안내: `4.2mL씩 3회 5일분`에서 그 숫자가 나온 상자 |
| `name` | 화면에 보이는 이름(괄호·`/` 앞)을 만든 상자만. 괄호 속 성분·포장 표기 상자는 빼고 봅니다 |
| `unit` | 직접 읽었을 때(`unit_source: "read"`)만 처방전 1회량 상자 또는 약봉투 단위 상자의 신뢰도. 짐작한 단위는 `null` |
| `usage` | 기호만 있는 상자(`->`, `·`, `:`)는 빼고. 약봉투 용법은 그 약 카드에서 읽은 글자(`적당량`·`필요시`·간격 문구)를 만든 상자들의 최솟값. 맨 아래 `☑식후 30분` 체크 칸은 넣지 않아서(체크 상자 신뢰도가 낮게 나와 봉투의 약 전부가 경고됨), **체크 칸 글자만으로 만든 용법은 `null`** |
| `max_daily_count` | `1일 최대 N회` 글자를 만든 상자들(처방전 용법, 약봉투 복용법·주의사항). 처방전에 그 글자가 없어 1일 투여횟수를 옮긴 값은 그 숫자 상자의 신뢰도를 0.79 이하로 낮춘 값(항상 '확인 필요') |

- 코드와 이름이 한 상자에 붙어 읽히면(`643901230 세파클러건조시럽…`) `insurance_code`와 `name`이 그 상자 값을 같이 씁니다.
- 값이 없는 칸은 `null`입니다(필요시 약의 `daily_count` 등). 백엔드는 값이 없는 칸을 '비어 있음' 경고로 따로 다룹니다.
- 약봉투는 `6.25mL씩1회7일분`이 상자 하나로 읽히는 경우가 많아서, 이때는 양·단위·횟수·일수가 같은 값입니다(CLOVA 신뢰도가 상자 단위라 더 나눌 수 없음).
- 약 한 줄 `confidence`(평균)와 OK/REVIEW/RETAKE 판정은 바뀌지 않습니다.
- 사전 파일: `ocr/data/permit_drug_names.csv`(허가정보에서 이름·함량·보험코드만 뽑음), `ocr/data/bag_category_names.txt`,
  `ocr/data/vaginal_medicine_names.csv`(이름에 '질정'이 든 약이 질에 넣는 약인지 먹는 약인지. 허가정보의 ATC 코드로 정하고 첫 번째 명령이 함께 만듦).
  허가정보(`app/data/drug_permit.csv`)나 샘플 응답이 바뀌면 다시 만듭니다.

```bash
uv run python -m ocr.tools.build_permit_drug_name_dictionary
uv run python -m ocr.tools.build_bag_category_list
```

### 예외 (`ocr/ocr_exceptions.py`)

| 예외 | 언제 | 상태코드 |
| --- | --- | --- |
| `OcrInputError` | `source_type`이 틀림, jpg·png가 아님, 빈 파일 | 422 |
| `OcrConfigurationError` | CLOVA 환경변수 없음 | 502 |
| `OcrRequestError` | CLOVA 요청 실패, 시간 초과 (기본 25초) | 502 |
| `OcrRecognitionError` | CLOVA가 인식 실패, 글자가 하나도 없음 | 502 |
| `OcrParseError` | 읽은 글자를 항목으로 정리하다 실패 | 502 |

모든 예외는 `OcrError`를 상속합니다. 예외 메시지에는 읽은 글자(환자 정보)가 들어가지 않으니 로그에 남겨도 됩니다.
화면에 보여 줄 문구(`detail`)는 명세 8절의 문구를 쓰세요.

### 필요한 설정

| 무엇을 | 누가 | 내용 |
| --- | --- | --- |
| 환경변수 | BE-1·BE-2 | `CLOVA_OCR_URL`(APIGW Invoke URL), `CLOVA_OCR_SECRET` 를 `.env`·배포 서버에 추가 |
| `app/Dockerfile` | 반영됨 | `COPY ./ocr ./ocr` |
| `docker-compose.yml` | 반영됨 | fastapi 서비스에 `./ocr:/app/ocr` 볼륨 (로컬에서 수정 즉시 반영) |

환경변수 대신 값을 직접 넘길 수도 있습니다: `run_ocr(..., credentials=ClovaCredentials(url, secret))`.

## AI-1: 테스트 방법

모두 프로젝트 루트(`PillyMate/`)에서 실행합니다. CLOVA 키는 `~/ocr/.env`에 있다고 가정합니다.

**1) 자동 테스트 — 인터넷·키 필요 없음**

```bash
uv run pytest ocr
```

가짜 처방전·약봉투 배치(`tests/fake_clova_fields.py`)로 파서, 명세 형식, 신뢰도 판정, 예외를 확인합니다.

**2) 사진 한 장 실제로 돌려 보기 — CLOVA 최대 2회 호출**

```bash
uv run --env-file ~/ocr/.env python -m ocr.tools.run_ocr_on_image ~/ocr/"PillyMate Image"/처방전/rx_01_scan.png --source-type PRESCRIPTION
```

**2-1) 브라우저에서 사진 올려 보기 — 사진마다 CLOVA 최대 2회 호출**

```bash
uv run --env-file ~/ocr/.env python -m ocr.tools.ocr_preview_server
```

http://127.0.0.1:8010 에서 처방전·약봉투를 고르고 사진을 올리면 `run_ocr()` 결과를 표로 보여 줍니다.
신뢰도 판정(`OK`·`REVIEW`·`RETAKE`)이 함께 나오고, 기준값(기본 0.8) 미만인 약은 노란색으로 표시됩니다. API 서버(`app`)와 상관없이 혼자 돌아가는 개발용 도구입니다.

**3) 샘플 사진의 CLOVA 응답 저장 — 사진마다 1회 호출, 이미 저장한 사진은 건너뜀**

```bash
uv run --env-file ~/ocr/.env python -m ocr.tools.save_clova_responses --source-type PRESCRIPTION ~/ocr/"PillyMate Image"/처방전/*
uv run --env-file ~/ocr/.env python -m ocr.tools.save_clova_responses --source-type PILL_BAG ~/ocr/"PillyMate Image"/약봉투/*
```

`tests/clova_responses/`에 저장됩니다. 이후 파서를 고칠 때는 CLOVA를 다시 부르지 않고 저장한 응답으로 반복합니다.
저장할 때 환자 이름은 `홍길동`, 주민등록번호는 `000000-0000000`으로 바꿉니다 (`[이름]`처럼 `[`로 시작하면
약봉투 파서가 분류 칸으로 착각하므로 같은 모양의 가짜 값을 씁니다).

**4) 정확도 확인 — 인터넷 필요 없음**

```bash
uv run python -m ocr.tools.check_parser_accuracy --details
uv run python -m ocr.tools.check_parser_accuracy --all-sets  # 기존·3차·5차·2차 약봉투·다른 양식 처방전
```

저장한 응답을 정리한 결과를 `tests/expected_results/`의 정답과 비교해 항목별 정확도를 보여 줍니다.
응답을 저장하고 나면 `uv run pytest ocr`도 사진별로 정답과 비교합니다. 2차 약봉투 20장은 알려진 틀린 칸 목록(`BAG_2ND_KNOWN_WRONG`)과 같은지 봅니다.
다른 양식 처방전 2장(`clova_responses_other_form/`)은 `expected_results_other_form/`의 정답과 정확히 비교합니다.

> `expected_results/`는 `~/ocr`의 `*_OCR결과.md`(기존 파서 결과)를 명세 형식으로 옮긴 뒤,
> 사진과 대조해 틀린 값(rx_14 질병분류기호, 약 이름 OCR 오타 8개)을 고친 것입니다.
> 나머지 값은 전부 대조하지는 않았으니, 틀린 값을 발견하면 정답 파일을 직접 고쳐 주세요.

2026-11-24 샘플 30장 기준 결과: 약 이름을 뺀 모든 항목 100%,
약 이름은 처방전 45/52(86.5%)·약봉투 51/52(98.1%). 2026-11-30 오타 교정 후 처방전 48/52(92.3%)·약봉투 52/52(100%). 틀린 이름은 모두 CLOVA가 글자 한두 개를 잘못 읽은 경우입니다
(`밀리그램 → 밀리그림`, `사카로마이세스 → 사카로아이세스`, `돔페리돈 → 동페리돈`, `건조시럽 → 건조사립` 등).
`uv run pytest ocr`는 이런 이름 오타(유사도 85% 이상)는 통과시키고 나머지 항목은 정확히 비교합니다. 2차 약봉투는 이름도 정확히 비교합니다.

**5) 지정 샘플 30장을 CLOVA에 다시 보내 인식도 재기 — 사진마다 1회 호출**

```bash
uv run --env-file .env python -m ocr.tools.measure_live_ocr_recognition --images-dir ~/ocr/"PillyMate Image" --output <결과.json>
```

CLOVA 원문 층(약 이름·보험코드·날짜가 읽은 글자 안에 있는지, 글자 오류율)과 최종 결과 층(항목별 정확도, 조용한 오류, 판정)을 나눠 셉니다.
2026-12-16 결과와 해석은 `docs/experiments/OCR_실호출_인식도_2026-12-16/`을 보세요.

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `ocr_pipeline.py` | `run_ocr()`: 사진 → CLOVA → 파서 → 명세 형식 (원문은 버림) |
| `ocr_confidence_policy.py` | 신뢰도 판정 `judge_ocr_confidence()` (OK·REVIEW·RETAKE) |
| `clova_ocr_client.py` | CLOVA OCR(General V2) 동기 호출, 타임아웃, 오류 변환 |
| `ocr_exceptions.py` | `OcrError`와 하위 예외 |
| `text_layout_utils.py` | 화소 수에 따른 좌표 크기 맞추기, 기울기 보정, 좌표로 행 묶기, 신뢰도 평균 |
| `photo_direction.py` | 글자 방향 판단, 좌표 보정, 재인식할 사진 회전 |
| `prescription_parser.py` | 처방전 양식 → 항목(한글 키). 약 표 머리글을 찾는 방법은 [다른 양식 처방전 문서](../docs/experiments/OCR_다른양식_처방전_약표_머리글_인식_개선_2026-12-16.md) |
| `medicine_bag_parser.py` | 약봉투(영수증 + 복약안내) → 항목(한글 키). 날짜 3종(`-`·`.`·8자리) 지원 |
| `medicine_bag_other_layout_parser.py` | 배치가 다른 분리형 약봉투(좌우 반전·2줄 헤더·표형/다열 카드형) 공통 파서 + 복약안내·영수증 1:1 안전 결합 |
| `bag_missing_drug_check.py` | 허가 사전 상표로 약봉투 인쇄 약 누락 보조 감지 (누락 시 `MISSING_DRUG_CONFIDENCE = 0.59`, `RETAKE`) |
| `bag_guide_receipt_comparison.py` | 약봉투 복약안내와 영수증의 숫자가 다른 칸 찾기 (한쪽을 잘못 읽었는지 확인용) |
| `truncated_drug_name.py` | 약봉투에서 잘린 이름을 같은 봉투 영수증과 허가 사전으로 확인 |
| `personal_info_masking.py` | 테스트용 CLOVA 응답을 저장할 때(`tools/save_clova_responses.py`) 이름·주민등록번호 등을 가림 |
| `ocr_result_formatter.py` | 한글 키 → 명세 snake_case, 제형·경로·단위 추정 |
| `tools/` | AI-1용 명령줄 도구 (위 테스트 방법 2~4) |
| `tests/` | pytest 테스트, 가짜 CLOVA 응답, 정답 파일 |

## 팀과 정할 것

- `diagnosis_extracted`: 질병분류기호가 여러 개면 `"J00,J209"`처럼 쉼표로 잇습니다. BE-2 DB 컬럼 길이 확인 필요.
- 약봉투 `prescription_date`: 약봉투에는 처방일이 없어서 **조제일자(약 받은 날)**를 넣습니다 (11/26 결정). 복약안내 쪽 조제일자를 먼저 쓰고, 못 읽으면 영수증 쪽 값을 씁니다. 둘 다 없으면 `null`이고, 앱이 약 받은 날을 직접 고르게 합니다.
- 약 이름은 괄호(`(`·`（`)나 `/`가 처음 나오기 전까지만 남깁니다 (11/25 변경). `맥시부펜시럽(덱시부프로펜)/100(1)mL/병` → `맥시부펜시럽`.
  단위·제형은 자르기 전 이름(포장 표기)으로 먼저 판단합니다. 괄호로 시작해 남는 글자가 없으면 원래 이름을 둡니다.
- 허용 목록에 없는 단위(`관`, `분무`, `흡입`)는 `null`입니다. 목록에 추가할지 BE-2·FE-2와 결정 필요.
- 신뢰도 기준값(0.6 / 0.8)은 멘토링 논의 기준을 그대로 쓴 것이라, 실제 촬영 사진으로 다시 확인해야 합니다.
  참고로 0.9로 강조하면 샘플에서 강조 6개 중 5개가 실제 오타였고, 0.8이면 1개만 잡혔습니다.
- 필요시 복용약의 `max_daily_count` (2026-12-16 변경, `docs/discussions/OCR_6차_정답규칙과_OCR규칙_차이_2026-12-16.md` 1번):
  `1일 최대 N회`가 적혀 있으면 그 값입니다. 처방전에 그 글자가 없으면 **처방전 1일 투여횟수를 옮기고** 그 칸을 S-04에서 묻습니다
  (예전에는 비워 두어 처방전 숫자가 사라졌습니다). 약봉투는 그대로 `1일 최대 N회` 글자에서만 읽습니다.
  기존 30장 처방전 필요시 약 7개의 정답을 이 규칙으로 바꿨습니다(rx_01·03·06·07×2·09·11).
- 필요시로 볼 표현 (같은 날 변경, 같은 문서 5번): `필요시`·`발열시`·`아플 때` 등 정해진 표현만 필요시로 바꿉니다.
  목록에 없는 증상 표현(`가려울 때`·`속쓰릴 때`처럼 받침 ㄹ + `때`, `복통시`·`복통시에만`처럼 낱말 + `시(에/만/에만)`)은 값을 바꾸지 않고
  하루 횟수와 용법 칸의 신뢰도를 낮춥니다(`needs_as_needed_check`). `즉시`, `취침 시`, `공복 시`, `사용 시`, `잘 때`, `먹을 때`, `복용할 때`, `지시에`, `동시에`와 따로 규칙이 있는 `숨찰 때`는 뺍니다.
  `열이 나면`, `기침이 심한 경우`, `열이 나는 때`, `복통시에도`, `38℃ 시`도 확인합니다. 새 표현은 같은 절에서만 찾고
  그 절에 `계속`, `지속`, `없어지`, `경우에도`가 있으면 뺍니다. `열 시에`는 시각으로 봅니다.
- 처방전은 필요시인지 불분명한 증상 조건이나 `1일 최대 N회`가 있으면 `as_needed_check`를 켭니다.
  약봉투는 복용법에 이런 표현이나 `발열시`, `열날때` 같은 필요시 표현이 있을 때 켭니다. 주의사항은 보지 않습니다.
  이미 필요시인 약, 용법에 `추가`가 있는 약, 영수증 표만 읽은 약은 묻지 않습니다. `추가`가 있어도 처방전 칸 신뢰도 상한은 그대로입니다.
- `daily_count`와 `usage` 중 질문 때문에 신뢰도를 낮추기 직전에 0.8 이상이던 칸만 `as_needed_low_fields`에 넣습니다.
  원래 흐리거나 신뢰도가 없는 칸, 총량이 맞지 않아 이미 신뢰도를 낮춘 칸은 뺍니다.
- 단위 미인쇄 분리형 약봉투(`medicine_bag_other_layout_parser.py`): 복약안내와 영수증이 1:1 결합된 약 중 `g`·`포`·`mL`가 혼재하는 `POWDER`·`DRY_SYRUP`은 제형 짐작(`inferred`)을 유지하면서 `field_confidence.dose_per_time`을 `0.79` 이하로 낮춰 S-04 카드에서도 확인을 묻습니다.
- 약 이름 OCR 오타: 처방전의 `insurance_code`(9자리 보험코드)는 정확히 읽히므로, 보험코드로 공식 약 이름을
  찾아 바로잡는 방법을 검토할 수 있습니다 (심평원 약가 마스터 등).
