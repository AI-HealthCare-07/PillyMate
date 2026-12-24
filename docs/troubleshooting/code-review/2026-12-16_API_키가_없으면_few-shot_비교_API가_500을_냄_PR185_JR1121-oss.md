# API 키가 없으면 few-shot 비교 API가 500을 냄

[트러블슈팅 목차](../../troubleshooting.md)

**API 키가 없으면 few-shot 비교 API가 500을 냄**
- 원인: `compare_few_shot`이 두 가이드를 `anyio` task group으로 같이 만드는데, `ANTHROPIC_API_KEY`가 없어 Haiku 호출이 실패하면 task group이 `ExceptionGroup`으로 묶어 던져 500이 났다. 가이드 만들기(`create_guide`)는 같은 실패를 502로 바꾼다.
- 해결: task group을 `try`로 감싸 로그를 남기고 `create_guide`와 같은 502(`MSG_GUIDE_FAILED`)를 준다. Haiku 호출이 실패하면 502이고 저장소에서 약 목록만 읽는지 보는 테스트를 더했다(`test_few_shot_compare_api.py`).
- thgPwls98 → JR1121-oss · #185
