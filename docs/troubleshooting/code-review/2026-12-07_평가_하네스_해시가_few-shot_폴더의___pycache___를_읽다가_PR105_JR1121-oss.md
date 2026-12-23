# 평가 하네스 해시가 few-shot 폴더의 `__pycache__`를 읽다가 멈춤

[트러블슈팅 목차](../../troubleshooting.md)

**평가 하네스 해시가 few-shot 폴더의 `__pycache__`를 읽다가 멈춤**
- 지적: `run.py`의 `HARNESS_FILES`가 `few_shot/` 아래를 `glob("*")`로 모아 `__pycache__` 폴더까지 넣었다. 바이트코드를 쓰는 기본 환경에서는 `_harness_sha()`가 `IsADirectoryError`로 멈춘다.
- 해결: 예시 답(`ex*.json`)과 `__init__.py`만 넣는다(`few_shot_files`). `__pycache__`가 있어도 파일만 읽는지 테스트를 더했다. 작성자 환경은 바이트코드를 쓰지 않게 되어 있어(`PYTHONDONTWRITEBYTECODE=1`) 테스트에서 드러나지 않았다.
- thgPwls98 → JR1121-oss · #105
