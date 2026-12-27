# LLM_MODEL을 claude-sonnet-5-5로 바꾸면 가이드는 모두 기본 가이드, 챗봇은 502가 됨

[트러블슈팅 목차](../../troubleshooting.md)

**LLM_MODEL을 claude-sonnet-5-5로 바꾸면 가이드는 모두 기본 가이드, 챗봇은 502가 됨**
- 원인: `llm_client.call_tool`이 답을 받으려고 도구 강제 호출(`tool_choice: {"type": "tool"}`)을 쓰는데, Sonnet 5.5·Opus 5.5는 이를 400으로 거절한다. 리뷰에서 문서대로 답하는 가짜 서버로 확인했다.
- 해결 1차: Sonnet 5.5는 도구를 `auto`로 주고 '반드시 도구로 제출' 규칙을 붙였다. 실제 API로 돌려 보니 가이드는 도구 입력 모양이 깨지고(약 목록을 문자열로 보냄, edge01), 챗봇은 도구를 안 부르거나(글로만 답함) 도구 앞에 글을 써서 `max_tokens` 512에 잘렸다.
- 해결 2차: Sonnet 5.5는 도구 없이 structured outputs(`output_config.format`, 스키마는 `anthropic.transform_schema`로 strict용 변환)로 같은 모양의 JSON을 받는다. 생각은 `thinking: {"type": "between_tools"}`로 끈다. 잘림·거절·JSON 아님은 `LLMCallError`(가이드는 1번 다시 부르고 기본 가이드, 챗봇은 502). Haiku 요청은 그대로다. Opus 5.5는 생각을 끌 수 없어 지원하지 않고, 확인하지 않은 모델이면 서버가 켜질 때 경고 로그를 남긴다.
- 결과(Sonnet 5.5 실제 API, 2026-12-21): 챗봇 61건 오류 12건 → 0건, 위반 0개 비율 96% → 98%, 출력 최대 512 → 299토큰. 가이드 27건×2번 기본 가이드 0건·위반 0건, 응답 최대 16.2초(제한 25초). 비용은 Haiku의 약 18배(가이드 1건 약 $0.016, 챗봇 1번 약 $0.005).
- thgPwls98 → JR1121-oss · #214
