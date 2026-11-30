# 3차 소아청소년 세트 정답 (사본)

`~/Downloads/PillyMate_OCR_테스트이미지_3차_소아청소년/expected_results/`의 정답 50개를 복사한 것입니다.
CLOVA 응답은 `../clova_responses_pediatric_3rd/`에 있고, 비교는 아래처럼 합니다 (`pytest`에는 들어가지 않음).

```bash
uv run python -m ocr.tools.check_parser_accuracy --responses-dir ocr/tests/clova_responses_pediatric_3rd --expected-dir ocr/tests/expected_results_pediatric_3rd
```

## 원본과 다른 점 (2026-11-30)

필요시 복용약 18개의 `daily_count`를 원본의 최대 횟수(4 또는 3)에서 `null`로 바꿨습니다.

- 이유: API 명세 11절과 `ocr_result_formatter`의 규칙은 "`as_needed`가 `true`면 `daily_count`는 `null`(횟수 대신 `max_daily_count`로 안내)"입니다.
  기존 30장 정답(`../expected_results/`)도 이 규칙을 따릅니다. 원본 정답은 최대 횟수를 `daily_count`에도 적어서,
  그대로 두면 해열제·벤토린이 "하루 4회 정해진 약"으로 저장되는 결과를 정답으로 보게 됩니다.
- `max_daily_count`는 원본 값 그대로입니다.
- 바꾼 약: 처방전 rx3_01·02·09·10·13·16·19·22·24, 약봉투 bag3_01·02·09·10·13·16·19·22·24
  (맥시부펜시럽·어린이부루펜시럽·넬슨이부프로펜정200mg·벤토린에보할러).
- 다운로드 폴더의 원본은 바꾸지 않았습니다.

## 원본 그대로 둔 차이 (파서 규칙과 다름)

- `unit`의 `회`·`앰플`: 명세 11절 허용 단위가 아니라 파서는 `null`을 냅니다.
- 약봉투 `usage`: 원본은 `null`, 파서는 봉투의 복용 시점 체크(`식후 30분` 등)를 넣습니다.
- 외용제 `dose_per_time`: 원본은 `1.0`(단위 `회`), 파서는 `적당량`을 숫자로 바꾸지 않아 `null`입니다.
